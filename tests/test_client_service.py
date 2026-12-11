import json
import struct
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from splash_control.client import ClientError, OMLXClient, OMLXEndpoint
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


class ClientTests(unittest.TestCase):
    def setUp(self):
        RecordingHandler.requests = []
        RecordingHandler.redirect = False
        RecordingHandler.model_document = {"models": []}
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), RecordingHandler)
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
            self.assertEqual(result.entry.settings["max_context_window"], 32768)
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


if __name__ == "__main__":
    unittest.main()
