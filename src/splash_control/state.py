from __future__ import annotations

import json
import os
import tempfile
import time
import uuid
from dataclasses import dataclass, replace
from fcntl import LOCK_EX, flock
from pathlib import Path
from typing import Any, cast

from .catalog import splash_repo_id

SCHEMA_VERSION = 1
DEFAULT_TTL_SECONDS = 300
MAX_STATE_BYTES = 256 * 1024


class StateError(RuntimeError):
    """Raised when a launcher state record is stale or malformed."""


class MissingPendingError(StateError):
    """No unexpired pending record matches an exact staged model."""


@dataclass(frozen=True)
class PendingLaunch:
    generation: str
    model_id: str
    staged_model: str
    checkpoint_path: str
    checkpoint_fingerprint: str
    argument_additions: tuple[str, ...]
    created_at: float
    expires_at: float
    status: str = "pending"
    launcher_pid: int | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": SCHEMA_VERSION,
            "generation": self.generation,
            "model_id": self.model_id,
            "staged_model": self.staged_model,
            "checkpoint_path": self.checkpoint_path,
            "checkpoint_fingerprint": self.checkpoint_fingerprint,
            "argument_additions": list(self.argument_additions),
            "created_at": self.created_at,
            "expires_at": self.expires_at,
            "status": self.status,
            "launcher_pid": self.launcher_pid,
        }

    @classmethod
    def from_dict(cls, value: Any) -> "PendingLaunch":
        if not isinstance(value, dict) or value.get("schema_version") != SCHEMA_VERSION:
            raise StateError("unsupported pending launch record")
        required_strings = (
            "generation",
            "model_id",
            "staged_model",
            "checkpoint_path",
            "checkpoint_fingerprint",
            "status",
        )
        if any(not isinstance(value.get(key), str) or not value[key] for key in required_strings):
            raise StateError("pending launch record is malformed")
        additions = value.get("argument_additions")
        created_at = value.get("created_at")
        expires_at = value.get("expires_at")
        pid = value.get("launcher_pid")
        if not isinstance(additions, list) or not all(isinstance(item, str) for item in additions):
            raise StateError("pending launch arguments are malformed")
        if (
            isinstance(created_at, bool)
            or not isinstance(created_at, (int, float))
            or isinstance(expires_at, bool)
            or not isinstance(expires_at, (int, float))
        ):
            raise StateError("pending launch timestamps are invalid")
        if pid is not None and (isinstance(pid, bool) or not isinstance(pid, int) or pid <= 0):
            raise StateError("pending launch PID is invalid")
        try:
            uuid.UUID(value["generation"])
        except (ValueError, AttributeError) as exc:
            raise StateError("pending launch generation is invalid") from exc
        return cls(
            generation=value["generation"],
            model_id=value["model_id"],
            staged_model=value["staged_model"],
            checkpoint_path=value["checkpoint_path"],
            checkpoint_fingerprint=value["checkpoint_fingerprint"],
            argument_additions=tuple(additions),
            created_at=float(created_at),
            expires_at=float(expires_at),
            status=value["status"],
            launcher_pid=pid,
        )


def new_pending_launch(
    *,
    model_id: str,
    checkpoint_path: str | Path,
    checkpoint_fingerprint: str,
    argument_additions: tuple[str, ...],
    now: float | None = None,
    ttl_seconds: int = DEFAULT_TTL_SECONDS,
) -> PendingLaunch:
    if ttl_seconds <= 0:
        raise StateError("pending launch TTL must be positive")
    timestamp = time.time() if now is None else now
    return PendingLaunch(
        generation=str(uuid.uuid4()),
        model_id=model_id,
        staged_model=splash_repo_id(model_id),
        checkpoint_path=str(Path(checkpoint_path).expanduser().resolve()),
        checkpoint_fingerprint=checkpoint_fingerprint,
        argument_additions=argument_additions,
        created_at=timestamp,
        expires_at=timestamp + ttl_seconds,
    )


def _prepare_directory(root: Path) -> None:
    root.mkdir(parents=True, exist_ok=True, mode=0o700)
    os.chmod(root, 0o700)


def _atomic_write(path: Path, document: dict[str, Any]) -> None:
    raw = (json.dumps(document, sort_keys=True, separators=(",", ":")) + "\n").encode()
    if len(raw) > MAX_STATE_BYTES:
        raise StateError("pending launch record exceeds size limit")
    descriptor, temporary_name = tempfile.mkstemp(prefix=f".{path.name}.", dir=path.parent)
    temporary = Path(temporary_name)
    try:
        os.fchmod(descriptor, 0o600)
        with os.fdopen(descriptor, "wb") as stream:
            stream.write(raw)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)


def _locked(root: Path):
    _prepare_directory(root)
    descriptor = os.open(root / "pending.lock", os.O_CREAT | os.O_RDWR, 0o600)
    os.fchmod(descriptor, 0o600)
    flock(descriptor, LOCK_EX)
    return descriptor


def save_pending(root: str | Path, record: PendingLaunch) -> Path:
    directory = Path(root).expanduser()
    descriptor = _locked(directory)
    try:
        path = directory / f"pending-{record.generation}.json"
        _atomic_write(path, record.to_dict())
        return path
    finally:
        os.close(descriptor)


def _read(path: Path) -> PendingLaunch:
    if path.stat().st_size > MAX_STATE_BYTES:
        raise StateError("pending launch record exceeds size limit")
    try:
        return PendingLaunch.from_dict(json.loads(path.read_bytes()))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise StateError(f"could not read pending launch record: {path.name}") from exc


def list_pending(root: str | Path, *, now: float | None = None) -> tuple[PendingLaunch, ...]:
    directory = Path(root).expanduser()
    if not directory.is_dir():
        return ()
    timestamp = time.time() if now is None else now
    records: list[PendingLaunch] = []
    for path in sorted(directory.glob("pending-*.json")):
        record = _read(path)
        if record.expires_at >= timestamp:
            records.append(record)
    return tuple(records)


def find_pending(
    root: str | Path,
    staged_model_argument: str,
    *,
    now: float | None = None,
) -> PendingLaunch:
    staged = staged_model_argument.partition(":")[0]
    matches = [
        record
        for record in list_pending(root, now=now)
        if record.staged_model == staged and record.status == "pending"
    ]
    if not matches:
        raise MissingPendingError("no exact pending launch record matches this staged model")
    if len(matches) != 1:
        raise StateError("multiple pending launch records match this staged model")
    return matches[0]


def claim_pending(
    root: str | Path,
    record: PendingLaunch,
    *,
    checkpoint_fingerprint: str,
    launcher_pid: int,
) -> PendingLaunch:
    if launcher_pid <= 0:
        raise StateError("launcher PID must be positive")
    if checkpoint_fingerprint != record.checkpoint_fingerprint:
        raise StateError("pending launch checkpoint fingerprint changed")
    directory = Path(root).expanduser()
    descriptor = _locked(directory)
    try:
        path = directory / f"pending-{record.generation}.json"
        current = _read(path)
        if current != record or current.status != "pending":
            raise StateError("pending launch record changed before claim")
        if current.expires_at < time.time():
            raise StateError("pending launch record expired before claim")
        claimed = cast(
            PendingLaunch,
            replace(current, status="claimed", launcher_pid=launcher_pid),
        )
        _atomic_write(path, claimed.to_dict())
        return claimed
    finally:
        os.close(descriptor)


def discard_pending(root: str | Path, record: PendingLaunch) -> None:
    directory = Path(root).expanduser()
    descriptor = _locked(directory)
    try:
        path = directory / f"pending-{record.generation}.json"
        if not path.exists():
            return
        current = _read(path)
        if current.generation != record.generation:
            raise StateError("pending launch generation changed before removal")
        path.unlink()
    finally:
        os.close(descriptor)
