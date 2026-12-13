from __future__ import annotations

import json
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any
from urllib.parse import quote, urlsplit

MAX_SETTINGS_BYTES = 8 * 1024 * 1024
MAX_RESPONSE_BYTES = 8 * 1024 * 1024
_LOOPBACK_HOSTS = {"127.0.0.1", "localhost", "::1"}


class ClientError(RuntimeError):
    def __init__(
        self,
        message: str,
        *,
        status: int | None = None,
        detail: str | None = None,
    ):
        super().__init__(message)
        self.status = status
        self.detail = detail


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):  # type: ignore[no-untyped-def]
        return None


@dataclass(frozen=True)
class OMLXEndpoint:
    base_url: str
    api_key: str = field(repr=False)

    @classmethod
    def local_http(cls, host: str, port: int, api_key: str = "") -> "OMLXEndpoint":
        if not isinstance(host, str) or host not in _LOOPBACK_HOSTS:
            raise ClientError("oMLX endpoint is not loopback-only; use 127.0.0.1, localhost, or ::1")
        if type(port) is not int or not 1 <= port <= 65535:
            raise ClientError("oMLX endpoint port must be between 1 and 65535")
        authority = "[::1]" if host == "::1" else host
        return cls(f"http://{authority}:{port}", api_key)

    def to_dict(self) -> dict[str, Any]:
        parsed = urlsplit(self.base_url)
        return {
            "host": parsed.hostname,
            "port": parsed.port,
            "scheme": parsed.scheme,
            "authentication": "bearer" if self.api_key else "none",
        }


class OMLXClient:
    def __init__(self, endpoint: OMLXEndpoint, timeout: float = 10.0):
        parsed = urlsplit(endpoint.base_url)
        if parsed.scheme not in {"http", "https"} or parsed.hostname not in _LOOPBACK_HOSTS or parsed.username or parsed.password or parsed.path or parsed.query or parsed.fragment:
            raise ClientError("invalid loopback endpoint")
        self.endpoint = endpoint
        self.timeout = timeout
        self.opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), _NoRedirect())

    @classmethod
    def from_settings(cls, path: str | Path, *, timeout: float = 10.0) -> "OMLXClient":
        settings_path = Path(path).expanduser()
        try:
            raw = settings_path.read_bytes()
        except OSError as exc:
            raise ClientError(f"could not read oMLX settings: {settings_path}") from exc
        if len(raw) > MAX_SETTINGS_BYTES:
            raise ClientError("oMLX settings file is too large")
        try:
            settings = json.loads(raw)
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise ClientError("oMLX settings file is not valid JSON") from exc
        if not isinstance(settings, dict):
            raise ClientError("oMLX settings file must contain an object")
        server = settings.get("server")
        tls = settings.get("tls")
        auth = settings.get("auth")
        if not isinstance(server, dict) or not isinstance(tls, dict):
            raise ClientError("oMLX server settings are unavailable")
        configured_hosts = server.get("host")
        hosts = configured_hosts.split(",") if isinstance(configured_hosts, str) else []
        # oMLX keeps its local HTTP listener on IPv4 loopback when public TLS is enabled.
        host = "127.0.0.1" if tls.get("enabled") is True else next(
            (value.strip() for value in hosts if value.strip() in _LOOPBACK_HOSTS), None
        )
        port = server.get("port")
        api_key = auth.get("api_key") if isinstance(auth, dict) else None
        if not isinstance(api_key, str):
            api_key = ""
        return cls(OMLXEndpoint.local_http(host, port, api_key), timeout)

    def _request(
        self, method: str, path: str, *, payload: dict[str, Any] | None = None
    ) -> Any:
        headers = {"Accept": "application/json"}
        if self.endpoint.api_key:
            headers["Authorization"] = f"Bearer {self.endpoint.api_key}"
        data = None
        if payload is not None:
            headers["Content-Type"] = "application/json"
            data = json.dumps(payload).encode()
        request = urllib.request.Request(
            f"{self.endpoint.base_url}{path}", data=data, headers=headers, method=method
        )
        try:
            with self.opener.open(request, timeout=self.timeout) as response:
                raw = response.read(MAX_RESPONSE_BYTES + 1)
                status = response.status
        except urllib.error.HTTPError as exc:
            status = exc.code
            detail = None
            try:
                raw = exc.read(MAX_RESPONSE_BYTES + 1)
                if len(raw) <= MAX_RESPONSE_BYTES:
                    value = json.loads(raw)
                    if isinstance(value, dict) and isinstance(value.get("detail"), str):
                        detail = value["detail"]
            except (OSError, UnicodeDecodeError, json.JSONDecodeError):
                pass
            finally:
                exc.close()
            message = f"oMLX returned HTTP {status} for {method} {path.split('?', 1)[0]}"
            if detail:
                message += f": {detail}"
            raise ClientError(
                message,
                status=status,
                detail=detail,
            ) from exc
        except OSError as exc:
            raise ClientError("oMLX endpoint is unavailable") from exc
        if len(raw) > MAX_RESPONSE_BYTES:
            raise ClientError("oMLX response exceeds the 8 MiB limit", status=status)
        if not raw:
            return None
        try:
            return json.loads(raw)
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise ClientError("oMLX response is not valid JSON", status=status) from exc

    def health(self) -> Any:
        return self._request("GET", "/health")

    def status(self) -> Any:
        return self._request("GET", "/api/status")

    def models(self) -> dict[str, Any]:
        value = self._request("GET", "/admin/api/models")
        if not isinstance(value, dict) or not isinstance(value.get("models"), list):
            raise ClientError("oMLX discovery response has an invalid schema")
        return value

    def activity(self) -> dict:
        document = self._request("GET", "/admin/api/activity")
        activity = document.get("active_models") if isinstance(document, dict) else None
        if not isinstance(activity, dict):
            raise ClientError("oMLX activity response has an invalid schema")
        return activity

    def load_model(self, model_id: str) -> Any:
        return self._request(
            "POST", f"/admin/api/models/{quote(model_id, safe='')}/load", payload={}
        )

    def assign_splash(self, model_id: str) -> None:
        result = self._request(
            "PUT", f"/admin/api/models/{quote(model_id, safe='')}/settings",
            payload={"external_engine": "splash"},
        )
        settings = result.get("settings") if isinstance(result, dict) else None
        if (
            not isinstance(settings, dict)
            or result.get("success") is not True
            or result.get("model_id") != model_id
            or settings.get("external_engine") != "splash"
        ):
            raise ClientError("oMLX did not confirm the Splash assignment for the selected model")

    def reload_models(self) -> Any:
        return self._request("POST", "/admin/api/reload", payload={})

    def unload_model(self, model_id: str) -> Any:
        return self._request(
            "POST", f"/admin/api/models/{quote(model_id, safe='')}/unload", payload={}
        )
