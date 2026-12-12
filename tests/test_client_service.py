import json
import struct
import tempfile
import threading
import unittest
from io import BytesIO
from email.message import Message
from unittest.mock import patch
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from splash_control.client import ClientError, OMLXClient, OMLXEndpoint, _NoRedirect
from splash_control.service import inspect_model


class RecordingHandler(BaseHTTPRequestHandler):
    requests = []
    model_document = {"models": []}
    redirect = False

    def do_GET(self):
        self.__class__.requests.append(("GET", self.path, self.headers.get("Authorization")))
        if self.__class__.redirect:
            self.send_response(302)
            self.send_header("Location", "http://127.0.0.1:1/secret-leak")
            self.end_headers()
            return
        body = json.dumps(self.__class__.model_document).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self):
        length = int(self.headers.get("Content-Length", "0"))
        body = self.rfile.read(length)
        self.__class__.requests.append(
            ("POST", self.path, self.headers.get("Authorization"), body)
        )
        payload = b'{"accepted":true}'
        self.send_response(202)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    def log_message(self, format, *args):
        return


def write_safetensors(path: Path) -> None:
    payload = b"xx"
    header = json.dumps(
        {
            "weight": {
                "dtype": "BF16",
                "shape": [1],
                "data_offsets": [0, len(payload)],
            }
        },
        separators=(",", ":"),
    ).encode()
    header += b" " * ((-len(header)) % 8)
    path.write_bytes(struct.pack("<Q", len(header)) + header + payload)


def write_gguf(path: Path) -> None:
    key = b"general.architecture"
    architecture = b"qwen35"
    tensor = b"token_embd.weight"
    body = bytearray(b"GGUF")
    body.extend(struct.pack("<IQQ", 3, 1, 1))
    body.extend(struct.pack("<Q", len(key)) + key + struct.pack("<I", 8))
    body.extend(struct.pack("<Q", len(architecture)) + architecture)
    body.extend(struct.pack("<Q", len(tensor)) + tensor)
    body.extend(struct.pack("<I", 1))
    body.extend(struct.pack("<QIQ", 1, 1, 0))
    body.extend(b"\0" * ((-len(body)) % 32))
    body.extend(b"xx")
    path.write_bytes(body)


class ClientTests(unittest.TestCase):
    def setUp(self):
        RecordingHandler.requests = []
        RecordingHandler.redirect = False
        RecordingHandler.model_document = {"models": []}
        try:
            self.server = ThreadingHTTPServer(("127.0.0.1", 0), RecordingHandler)
        except PermissionError as exc:
            self.skipTest(f"host sandbox denied a test socket: {exc}")
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        host, port = self.server.server_address
        self.client = OMLXClient(
            OMLXEndpoint(f"http://{host}:{port}", "secret-token"), timeout=2
        )

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=2)

    def test_discovery_and_mutation_keep_key_out_of_rendered_endpoint(self):
        self.client.models()
        response = self.client.load_model("Exact Model/\u2603")

        self.assertTrue(response["accepted"])
        self.assertEqual(RecordingHandler.requests[0][2], "Bearer secret-token")
        self.assertIn("Exact%20Model%2F", RecordingHandler.requests[1][1])
        self.assertNotIn("secret-token", repr(self.client.endpoint))
        self.assertNotIn("secret-token", json.dumps(self.client.endpoint.to_dict()))

    def test_refuses_redirects_and_non_loopback_settings(self):
        RecordingHandler.redirect = True
        with self.assertRaises(ClientError) as caught:
            self.client.models()
        self.assertEqual(caught.exception.status, 302)
        self.assertEqual(len(RecordingHandler.requests), 1)

        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "settings.json"
            path.write_text(
                json.dumps(
                    {
                        "server": {"host": "0.0.0.0", "port": 8000},
                        "tls": {"enabled": False, "port": 8001},
                        "auth": {"api_key": "secret"},
                    }
                )
            )
            with self.assertRaises(ClientError):
                OMLXClient.from_settings(path)


class TransportTests(unittest.TestCase):
    def test_configured_local_http_port_is_used_even_with_public_tls(self):
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "settings.json"
            for host, tls, expected in (
                ("::1", {"enabled": False}, "http://[::1]:8172"),
                ("0.0.0.0", {"enabled": True, "port": 8443}, "http://127.0.0.1:8172"),
                ("192.0.2.10, localhost", {"enabled": False}, "http://localhost:8172"),
            ):
                with self.subTest(host=host, tls=tls):
                    path.write_text(json.dumps({"server": {"host": host, "port": 8172}, "tls": tls}))
                    self.assertEqual(OMLXClient.from_settings(path).endpoint.base_url, expected)

    def test_request_encodes_exact_id_and_keeps_bearer_out_of_projection(self):
        from urllib.request import ProxyHandler
        client = OMLXClient(OMLXEndpoint("http://[::1]:8000", "fixture-token"))
        response = BytesIO(b'{"accepted":true}')
        response.status = 202
        with patch.object(client.opener, "open", return_value=response) as transport:
            self.assertTrue(client.load_model("Exact Model / snow")["accepted"])
        request = transport.call_args.args[0]
        self.assertTrue(request.full_url.endswith("Exact%20Model%20%2F%20snow/load"))
        self.assertEqual(request.method, "POST")
        self.assertEqual(request.get_header("Authorization"), "Bearer fixture-token")
        self.assertNotIn("fixture-token", repr(client.endpoint))
        self.assertFalse(any(isinstance(h, ProxyHandler) for h in client.opener.handlers))

    def test_redirect_is_not_followed(self):
        from urllib.error import HTTPError
        from urllib.request import HTTPHandler, build_opener
        from urllib.response import addinfourl

        class RedirectFixture(HTTPHandler):
            def http_open(self, request):
                headers = Message()
                headers["Location"] = "http://127.0.0.1:8000/redirected"
                headers["Content-Type"] = "application/json"
                if request.selector == "/redirected":
                    raise AssertionError("redirect was followed")
                response = addinfourl(BytesIO(b""), headers, request.full_url, 302)
                response.msg = "redirect"
                return response

        with self.assertRaises(HTTPError) as error:
            build_opener(RedirectFixture(), _NoRedirect()).open("http://127.0.0.1:8000/admin/api/models")
        self.assertEqual(error.exception.code, 302)

    def test_http_error_preserves_oMLX_detail_without_credentials(self):
        from urllib.error import HTTPError

        client = OMLXClient(
            OMLXEndpoint("http://127.0.0.1:8000", "fixture-token")
        )
        payload = BytesIO(
            b'{"detail":"Model is unavailable after a previous load failure"}'
        )
        error = HTTPError(
            "http://127.0.0.1:8000/admin/api/models/Exact/load",
            409,
            "Conflict",
            Message(),
            payload,
        )
        with patch.object(client.opener, "open", side_effect=error):
            with self.assertRaises(ClientError) as caught:
                client.load_model("Exact")

        self.assertEqual(caught.exception.status, 409)
        self.assertIn("previous load failure", caught.exception.detail)
        self.assertNotIn("fixture-token", str(caught.exception))

    def test_reload_models_uses_admin_route_with_mutation_body(self):
        client = OMLXClient(
            OMLXEndpoint("http://127.0.0.1:8000", "fixture-token")
        )
        response = BytesIO(b'{"status":"ok"}')
        response.status = 200
        with patch.object(client.opener, "open", return_value=response) as transport:
            client.reload_models()

        request = transport.call_args.args[0]
        self.assertTrue(request.full_url.endswith("/admin/api/reload"))
        self.assertEqual(request.method, "POST")
        self.assertEqual(request.data, b"{}")

    def test_assign_splash_updates_only_the_exact_models_engine(self):
        client = OMLXClient(OMLXEndpoint("http://127.0.0.1:8000", "fixture-token"))
        model_id = "Vendor/Exact Model"
        result = {
            "success": True,
            "model_id": model_id,
            "settings": {"external_engine": "splash", "unrelated": "private-value"},
        }
        response = BytesIO(json.dumps(result).encode())
        response.status = 200
        with patch.object(client.opener, "open", return_value=response) as transport:
            self.assertIsNone(client.assign_splash(model_id))

        request = transport.call_args.args[0]
        self.assertTrue(request.full_url.endswith("/admin/api/models/Vendor%2FExact%20Model/settings"))
        self.assertEqual(request.method, "PUT")
        self.assertEqual(request.get_header("Content-type"), "application/json")
        self.assertEqual(json.loads(request.data), {"external_engine": "splash"})

        for unexpected in (
            {**result, "model_id": "Exact Model"},
            {**result, "success": 1},
            {**result, "settings": {"external_engine": "transformers", "unrelated": "private-value"}},
        ):
            with self.subTest(unexpected=unexpected), patch.object(client, "_request", return_value=unexpected):
                with self.assertRaises(ClientError) as caught:
                    client.assign_splash(model_id)
                self.assertNotIn("private-value", str(caught.exception))

    def test_activity_uses_nested_pinned_schema(self):
        client = OMLXClient(OMLXEndpoint("http://127.0.0.1:8000", ""))
        with patch.object(client, "_request", return_value={"active_models": {"total_active_requests": 0}}):
            self.assertEqual(client.activity()["total_active_requests"], 0)


class OfflineClientError:
    def models(self):
        raise ClientError("offline")


class FakeDiscovery:
    def __init__(self, document):
        self.document = document

    def models(self):
        return self.document


class ServiceTests(unittest.TestCase):
    def make_home(self, root: Path, model_id: str) -> tuple[Path, Path]:
        omlx_home = root / ".omlx"
        model = root / "models" / "owner" / model_id
        model.mkdir(parents=True)
        omlx_home.mkdir()
        write_safetensors(model / "model.safetensors")
        (model / "config.json").write_text(
            json.dumps(
                {
                    "model_type": "qwen3_5",
                    "text_config": {"model_type": "qwen3_5_text"},
                }
            )
        )
        (omlx_home / "settings.json").write_text(
            json.dumps(
                {
                    "server": {"host": "127.0.0.1", "port": 8000},
                    "tls": {"enabled": False, "port": 8001},
                    "auth": {"api_key": "not-rendered"},
                    "model": {
                        "model_dirs": [str(root / "models")],
                        "model_dir": str(root / "models"),
                    },
                    "integrations": {},
                }
            )
        )
        (omlx_home / "model_settings.json").write_text(
            json.dumps(
                {
                    "version": 3,
                    "models": {
                        model_id: {
                            "external_engine": "splash",
                            "active_profile_name": "profile-one",
                            "max_context_window": 8192,
                        }
                    },
                }
            )
        )
        (omlx_home / "model_profiles.json").write_text(
            json.dumps(
                {
                    "version": 1,
                    "profiles": {
                        model_id: {
                            "profile-one": {
                                "settings": {"max_context_window": 32768}
                            }
                        }
                    },
                }
            )
        )
        return omlx_home, model

    def test_live_discovery_preferred_with_profile_settings(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            model_id = "Exact Model"
            home, model = self.make_home(root, model_id)
            client = FakeDiscovery(
                {"models": [{"id": model_id, "model_path": str(model)}]}
            )

            result = inspect_model(model_id, home=home, client=client)

            self.assertEqual(result.catalog_source, "omlx_discovery")
            self.assertEqual(result.entry.settings_source, "omlx_profile")
            self.assertEqual(result.entry.settings["max_context_window"], 8192)
            self.assertNotIn("max_context_window", result.entry.to_dict()["settings"])
            self.assertEqual(result.metadata.moe.state, "unsupported")

    def test_offline_exact_model_fallback_has_no_live_requirement(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            model_id = "Exact Model"
            home, model = self.make_home(root, model_id)

            result = inspect_model(model_id, home=home, client=OfflineClientError())

            self.assertEqual(result.catalog_source, "offline_files")
            self.assertEqual(result.entry.model_path, model.resolve())
            self.assertTrue(result.warnings)

    def test_live_generated_gguf_uses_verified_source_inside_model_root(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            model_id = "Exact Model"
            home, model = self.make_home(root, model_id)
            source = model / "model.gguf"
            generated = home / "gguf" / model_id
            generated.mkdir(parents=True)
            write_gguf(source)
            (generated / "model.gguf").symlink_to(source)
            (generated / "config.json").write_text(
                json.dumps(
                    {
                        "model_type": "qwen3_5_text",
                        "omlx_gguf": {
                            "parts": ["model.gguf"],
                            "directory": str(model),
                            "source_parts": ["model.gguf"],
                        },
                    }
                )
            )
            client = FakeDiscovery(
                {"models": [{"id": model_id, "model_path": str(generated)}]}
            )

            result = inspect_model(model_id, home=home, client=client)

            self.assertEqual(result.entry.model_path, generated.resolve())
            self.assertEqual(result.metadata.format, "gguf")
            self.assertEqual(result.metadata.moe.state, "unsupported")


if __name__ == "__main__":
    unittest.main()
