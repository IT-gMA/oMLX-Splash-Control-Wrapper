from __future__ import annotations

import hashlib
import json
import os
import tempfile
from contextlib import contextmanager
from dataclasses import dataclass
from fcntl import LOCK_EX, flock
from pathlib import Path
from typing import Any, Iterator, Mapping

from .resolver import parse_residency
from .runtime_options import runtime_options

MAX_CONFIG_BYTES = 1024 * 1024
_ALLOWED_TOP_LEVEL = {
    "schema_version",
    "enabled",
    "real_splash_path",
    "defaults",
    "models",
}
_ALLOWED_POLICY_KEYS = {"expert_memory", "ple"}
_ALLOWED_MODEL_KEYS = _ALLOWED_POLICY_KEYS | {
    "inherit_approved",
    "checkpoint_fingerprint",
    "runtime",
}
_PLE_VALUES = {"inherit", "on", "auto", "off"}


class ConfigError(ValueError):
    """Raised when companion configuration cannot be safely read or written."""


@dataclass(frozen=True)
class LoadedConfig:
    document: dict[str, Any]
    fingerprint: str
    path: Path


def _validate_policy(key: str, value: Any) -> None:
    if key == "expert_memory":
        if not isinstance(value, str):
            raise ConfigError("expert_memory must be a string")
        try:
            parse_residency(value)
        except ValueError as exc:
            raise ConfigError(f"invalid expert_memory: {exc}") from exc
        return
    if key == "ple":
        if not isinstance(value, str) or value.lower() not in _PLE_VALUES:
            raise ConfigError("ple must be inherit, on, auto, or off")


def _validate_defaults(defaults: Any) -> Mapping[str, Any]:
    if not isinstance(defaults, Mapping):
        raise ConfigError("defaults must be a JSON object")
    for key, policy in defaults.items():
        if key not in _ALLOWED_POLICY_KEYS:
            raise ConfigError(f"unsupported default policy: {key}")
        _validate_policy(key, policy)
    return defaults


def _validate_model(model_id: Any, model: Any) -> None:
    if not isinstance(model_id, str) or not model_id:
        raise ConfigError("companion model IDs must be nonempty strings")
    if not isinstance(model, Mapping):
        raise ConfigError(f"companion model entry must be an object: {model_id}")
    unknown = set(model) - _ALLOWED_MODEL_KEYS
    if unknown:
        raise ConfigError(
            f"unsupported fields for model {model_id!r}: {sorted(unknown)!r}"
        )
    approved = model.get("inherit_approved", False)
    if not isinstance(approved, bool):
        raise ConfigError("inherit_approved must be a boolean")
    for key, policy in model.items():
        if key == "checkpoint_fingerprint":
            if not isinstance(policy, str) or len(policy) != 64 or any(c not in "0123456789abcdef" for c in policy):
                raise ConfigError("invalid checkpoint fingerprint")
        elif key == "runtime":
            if not isinstance(policy, Mapping):
                raise ConfigError("runtime options must be an object")
            try:
                runtime_options(policy)
            except ValueError as exc:
                raise ConfigError(str(exc)) from exc
        elif key != "inherit_approved":
            _validate_policy(key, policy)


def _validate_models(models: Any) -> Mapping[str, Any]:
    if not isinstance(models, Mapping):
        raise ConfigError("models must be a JSON object")
    for model_id, model in models.items():
        _validate_model(model_id, model)
    return models


def validate_config(value: Any) -> dict[str, Any]:
    if not isinstance(value, Mapping):
        raise ConfigError("companion config must be a JSON object")
    unknown = set(value) - _ALLOWED_TOP_LEVEL
    if unknown:
        raise ConfigError(f"unsupported companion config fields: {sorted(unknown)!r}")
    if type(value.get("schema_version")) is not int or value["schema_version"] != 1:
        raise ConfigError("unsupported companion config schema")
    if not isinstance(value.get("enabled"), bool):
        raise ConfigError("enabled must be a boolean")
    real_path = value.get("real_splash_path")
    if not isinstance(real_path, str) or not Path(real_path).is_absolute():
        raise ConfigError("real_splash_path must be absolute")
    _validate_defaults(value.get("defaults", {}))
    # Early companion builds saved a context cap here. oMLX owns that setting.
    document = json.loads(json.dumps(value, sort_keys=True))
    models = document.get("models")
    if isinstance(models, dict):
        for entry in models.values():
            if isinstance(entry, dict):
                entry.pop("max_context_window", None)
    _validate_models(document.get("models", {}))
    return document


def _fingerprint(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def load_config(path: str | Path) -> LoadedConfig:
    config_path = Path(path).expanduser()
    if config_path.is_symlink():
        raise ConfigError("companion config must not be a symlink")
    try:
        raw = config_path.read_bytes()
    except OSError as exc:
        raise ConfigError(f"could not read companion config: {config_path}") from exc
    if len(raw) > MAX_CONFIG_BYTES:
        raise ConfigError("companion config exceeds 1 MiB")
    try:
        value = json.loads(raw)
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ConfigError("companion config is not valid JSON") from exc
    return LoadedConfig(validate_config(value), _fingerprint(raw), config_path)


@contextmanager
def _exclusive_lock(path: Path) -> Iterator[None]:
    lock_path = path.with_name(path.name + ".lock")
    descriptor = os.open(lock_path, os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
    os.fchmod(descriptor, 0o600)
    try:
        flock(descriptor, LOCK_EX)
        yield
    finally:
        os.close(descriptor)


def save_config(
    path: str | Path,
    value: Any,
    *,
    expected_fingerprint: str | None = None,
) -> LoadedConfig:
    config_path = Path(path).expanduser()
    if config_path.is_symlink():
        raise ConfigError("companion config must not be a symlink")
    document = validate_config(value)
    raw = (json.dumps(document, indent=2, sort_keys=True) + "\n").encode("utf-8")
    parent = config_path.parent
    parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    os.chmod(parent, 0o700)
    with _exclusive_lock(config_path):
        if expected_fingerprint is not None:
            try:
                current = config_path.read_bytes()
            except FileNotFoundError as exc:
                raise ConfigError("companion config disappeared before save") from exc
            if _fingerprint(current) != expected_fingerprint:
                raise ConfigError("companion config changed since it was read")
        descriptor, temporary_name = tempfile.mkstemp(
            prefix=f".{config_path.name}.", dir=parent
        )
        temporary = Path(temporary_name)
        try:
            os.fchmod(descriptor, 0o600)
            with os.fdopen(descriptor, "wb") as stream:
                stream.write(raw)
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(temporary, config_path)
            directory_fd = os.open(parent, os.O_RDONLY)
            try:
                os.fsync(directory_fd)
            finally:
                os.close(directory_fd)
        finally:
            temporary.unlink(missing_ok=True)
    return LoadedConfig(document, _fingerprint(raw), config_path)
