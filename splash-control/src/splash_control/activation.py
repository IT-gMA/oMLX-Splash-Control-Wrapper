"""Safe, reversible activation of the installed Splash wrapper."""
from __future__ import annotations

import hashlib
import json
import os
import subprocess
import tempfile
import time
import uuid
from pathlib import Path
from typing import Any

from .client import ClientError

MAX_SETTINGS_BYTES = 8 * 1024 * 1024
DEFAULT_OFFICIAL_CLI = Path("/Applications/oMLX.app/Contents/MacOS/omlx-cli")


class ActivationError(RuntimeError):
    """Raised when oMLX activation or rollback cannot complete safely."""


def _read_json(path: Path, label: str) -> dict[str, Any]:
    try:
        raw = path.read_bytes()
    except OSError as exc:
        raise ActivationError(f"could not read {label}: {path}") from exc
    if len(raw) > MAX_SETTINGS_BYTES:
        raise ActivationError(f"{label} exceeds {MAX_SETTINGS_BYTES} bytes")
    try:
        value = json.loads(raw)
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ActivationError(f"{label} is not valid JSON: {path}") from exc
    if not isinstance(value, dict):
        raise ActivationError(f"{label} must be a JSON object")
    return value


def _atomic_json(path: Path, value: dict[str, Any]) -> None:
    raw = (json.dumps(value, indent=2, ensure_ascii=False) + "\n").encode()
    fd, temporary_name = tempfile.mkstemp(prefix=f".{path.name}.", dir=path.parent)
    temporary = Path(temporary_name)
    os.fchmod(fd, 0o600)
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(raw)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)


def _official_cli() -> Path:
    value = os.environ.get("SPLASH_CONTROL_OFFICIAL_OMLX")
    path = Path(value).expanduser() if value else DEFAULT_OFFICIAL_CLI
    if not path.is_absolute() or not path.is_file() or not os.access(path, os.X_OK):
        raise ActivationError(f"official oMLX lifecycle CLI is unavailable: {path}")
    return path


def _run_lifecycle(action: str, timeout: float) -> None:
    executable = _official_cli()
    seconds = str(max(1, int(min(timeout, 1800))))
    try:
        result = subprocess.run(
            [str(executable), action, "--timeout", seconds],
            capture_output=True,
            text=True,
            timeout=timeout + 30,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise ActivationError(f"oMLX {action} did not complete") from exc
    if result.returncode != 0:
        detail = (
            result.stderr.strip()
            or result.stdout.strip()
            or f"exit {result.returncode}"
        )
        raise ActivationError(f"oMLX {action} failed: {detail[:500]}")


def _server_running(context: Any) -> bool:
    try:
        context.client(timeout=3).health()
        return True
    except ClientError:
        return False


def _wait_health(context: Any, timeout: float, *, online: bool) -> None:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        running = _server_running(context)
        if running is online:
            return
        time.sleep(0.25)
    state = "available" if online else "stopped"
    raise ActivationError(f"oMLX did not become {state}")


def _require_idle(context: Any) -> None:
    client = context.client(timeout=10)
    try:
        status = client.status()
        activity = client.activity()
    except ClientError as exc:
        raise ActivationError(f"could not verify idle oMLX state: {exc}") from exc
    if status.get("models_loading") != 0 or status.get("models_loaded") != 0:
        raise ActivationError("oMLX has an inference model loaded or loading")
    rows = activity.get("models", [])
    if any(
        isinstance(row, dict) and row.get("is_loading") is True
        for row in rows
    ):
        raise ActivationError("oMLX is loading a model")
    for key in ("total_active_requests", "total_waiting_requests"):
        if type(activity.get(key)) is not int or activity[key] != 0:
            raise ActivationError(
                "oMLX has active or queued work, or activity is unknown"
            )
    pressure = activity.get("memory_pressure") or {}
    if pressure.get("enabled") and pressure.get("pressure_level") not in {
        "ok",
        "normal",
    }:
        raise ActivationError("oMLX reports memory pressure")


def _backup(
    context: Any,
    settings_raw: bytes,
    original: dict[str, Any],
) -> Path:
    backups = context.companion_home / "backups"
    backups.mkdir(parents=True, exist_ok=True, mode=0o700)
    os.chmod(backups, 0o700)
    target = backups / (
        f"activation-{time.strftime('%Y%m%d-%H%M%S')}-{uuid.uuid4().hex[:8]}"
    )
    target.mkdir(mode=0o700)
    descriptor = os.open(target / "settings.json", os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(descriptor, "wb") as stream:
        stream.write(settings_raw)
    manifest = {
        "schema_version": 1,
        "created_at": time.time(),
        "original": original,
        "hashes": {
            "settings.json": hashlib.sha256(settings_raw).hexdigest(),
        },
    }
    _atomic_json(target / "manifest.json", manifest)
    return target


def activate_for_load(
    context: Any,
    model_id: str,
    timeout: float,
) -> dict[str, Any]:
    launcher = context.companion_home / "launcher"
    if not launcher.is_file() or not os.access(launcher, os.X_OK):
        raise ActivationError("the installed wrapper launcher is unavailable")
    settings_path = context.omlx_home / "settings.json"
    settings = _read_json(settings_path, "oMLX settings")
    integrations = settings.get("integrations")
    if not isinstance(integrations, dict):
        raise ActivationError("oMLX integration settings are unavailable")
    current_path = integrations.get("splash_path")
    target_path = str(launcher)
    if (
        isinstance(current_path, str)
        and Path(current_path).expanduser().resolve() == launcher.resolve()
    ):
        return {
            "schema_version": 1,
            "state": "already_active",
            "changed": False,
            "splash_path": target_path,
        }
    server_running = _server_running(context)
    if server_running:
        _require_idle(context)
    changed = False
    stopped = False
    try:
        if server_running:
            _run_lifecycle("stop", timeout)
            stopped = True
            _wait_health(context, timeout, online=False)
        # oMLX can persist changes as it stops. Apply the single-key edit to
        # the latest file, rather than writing the pre-stop snapshot back.
        settings_raw = settings_path.read_bytes()
        settings = _read_json(settings_path, "stopped oMLX settings")
        integrations = settings.get("integrations")
        if not isinstance(integrations, dict) or integrations.get("splash_path") != current_path:
            raise ActivationError("oMLX integration settings changed during activation")
        original = {"splash_path": current_path, "present": "splash_path" in integrations,
                    "model_id": model_id, "server_was_running": server_running}
        backup = _backup(context, settings_raw, original)
        integrations["splash_path"] = target_path
        _atomic_json(settings_path, settings)
        changed = True
        _run_lifecycle("start", timeout)
        _wait_health(context, timeout, online=True)
        verified_settings = _read_json(settings_path, "activated oMLX settings")
        active_path = (verified_settings.get("integrations") or {}).get(
            "splash_path"
        )
        if (
            not isinstance(active_path, str)
            or Path(active_path).expanduser().resolve() != launcher.resolve()
        ):
            raise ActivationError("oMLX did not retain the requested activation")
    except (ActivationError, OSError):
        try:
            if changed:
                rollback_activation(context, {"changed": True, "backup": str(backup),
                                              "splash_path": target_path}, timeout)
            elif stopped:
                _run_lifecycle("start", timeout)
                _wait_health(context, timeout, online=True)
        except (ActivationError, OSError) as rollback_exc:
            raise ActivationError(
                f"activation failed and automatic restore could not be verified: {rollback_exc}"
            ) from rollback_exc
        raise
    return {
        "schema_version": 1,
        "state": "activated",
        "changed": True,
        "model_id": model_id,
        "backup": str(backup),
        "splash_path": target_path,
    }


def rollback_activation(
    context: Any, activation: dict[str, Any], timeout: float
) -> None:
    if not activation.get("changed") or not activation.get("backup"):
        return
    backup = Path(activation["backup"]).expanduser()
    manifest_path = backup / "manifest.json"
    if manifest_path.is_symlink():
        raise ActivationError("activation rollback manifest must not be a symlink")
    manifest = _read_json(manifest_path, "activation manifest")
    hashes = manifest.get("hashes")
    if not isinstance(hashes, dict):
        raise ActivationError("activation manifest has no hashes")
    backup_settings = backup / "settings.json"
    if backup_settings.is_symlink() or hashlib.sha256(backup_settings.read_bytes()).hexdigest() != hashes.get("settings.json"):
        raise ActivationError("activation backup is missing or changed")
    original = manifest.get("original")
    if not isinstance(original, dict):
        raise ActivationError("activation manifest has no original field state")
    current_settings = _read_json(
        context.omlx_home / "settings.json", "current oMLX settings"
    )
    current_path = (current_settings.get("integrations") or {}).get("splash_path")
    if current_path != activation.get("splash_path"):
        raise ActivationError(
            "oMLX splash_path changed after activation; refusing rollback"
        )
    running = _server_running(context)
    if running:
        # A failed load may still be finishing, or an external client may
        # have acquired a model. Never unload a model on automatic rollback.
        _require_idle(context)
        _run_lifecycle("stop", timeout)
        _wait_health(context, timeout, online=False)
    try:
        settings_path = context.omlx_home / "settings.json"
        fresh_settings = _read_json(settings_path, "stopped oMLX settings")
        current_integrations = fresh_settings.get("integrations")
        if not isinstance(current_integrations, dict) or current_integrations.get("splash_path") != activation.get("splash_path"):
            raise ActivationError("oMLX splash_path changed before rollback")
        if original.get("present", "splash_path" in original):
            current_integrations["splash_path"] = original.get("splash_path")
        else:
            current_integrations.pop("splash_path", None)
        _atomic_json(settings_path, fresh_settings)
        if original.get("server_was_running", True):
            _run_lifecycle("start", timeout)
            _wait_health(context, timeout, online=True)
    except (ActivationError, OSError) as exc:
        raise ActivationError(f"automatic activation rollback failed: {exc}") from exc
