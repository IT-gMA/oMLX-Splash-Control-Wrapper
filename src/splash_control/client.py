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
    def __init__(self, message: str, *, status: int | None = None):
        super().__init__(message)
        self.status = status


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):  # type: ignore[no-untyped-def]
        return None


@dataclass(frozen=True)
class OMLXEndpoint:
    base_url: str
    api_key: str = field(repr=False)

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
        host = server.get("host")
        tls_enabled = tls.get("enabled") is True
        port = tls.get("port") if tls_enabled else server.get("port")
        if not isinstance(host, str) or host not in _LOOPBACK_HOSTS:
            raise ClientError("oMLX endpoint is not loopback-only")
        if isinstance(port, bool) or not isinstance(port, int) or not 1 <= port <= 65535:
            raise ClientError("oMLX endpoint port is invalid")
        api_key = auth.get("api_key") if isinstance(auth, dict) else None
        if not isinstance(api_key, str):
            api_key = ""
        scheme = "https" if tls_enabled else "http"
        authority = "[::1]" if host == "::1" else host
        return cls(OMLXEndpoint(f"{scheme}://{authority}:{port}", api_key), timeout)

    def _request(self, method: str, path: str, *, mutation: bool = False) -> Any:
        headers = {"Accept": "application/json"}
        if self.endpoint.api_key:
            headers["Authorization"] = f"Bearer {self.endpoint.api_key}"
        data = b"{}" if mutation else None
        if mutation:
            headers["Content-Type"] = "application/json"
        request = urllib.request.Request(
            f"{self.endpoint.base_url}{path}", data=data, headers=headers, method=method
        )
        try:
            with self.opener.open(request, timeout=self.timeout) as response:
                raw = response.read(MAX_RESPONSE_BYTES + 1)
                status = response.status
        except urllib.error.HTTPError as exc:
            status = exc.code
            exc.close()
            raise ClientError(
                f"oMLX returned HTTP {status} for {method} {path.split('?', 1)[0]}",
                status=status,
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

    def models_status(self) -> dict:
        document = self._request("GET", "/v1/models/status")
        if not isinstance(document, dict) or not isinstance(document.get("models"), list):
            raise ClientError("oMLX model status has an invalid schema")
        return document

    def load_model(self, model_id: str) -> Any:
        return self._request(
            "POST", f"/admin/api/models/{quote(model_id, safe='')}/load", mutation=True
        )

    def unload_model(self, model_id: str) -> Any:
        return self._request(
            "POST", f"/admin/api/models/{quote(model_id, safe='')}/unload", mutation=True
        )
