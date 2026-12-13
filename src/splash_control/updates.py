from __future__ import annotations

import json
import os
import plistlib
import re
import subprocess
import tempfile
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

MAX_RESPONSE_BYTES = 4 * 1024 * 1024
MAX_CACHE_BYTES = 1024 * 1024
SCHEMA_VERSION = 1
_REPOSITORIES = {"omlx": "jundot/omlx", "splash": "incoai/splash"}


class UpdateError(RuntimeError):
    pass


def _repo_root() -> Path:
    return Path(__file__).resolve().parents[2]


def _now() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def _tested_record(installed: dict[str, str | None]) -> dict[str, Any]:
    splash = "1.8.0" if installed.get("splash") == "1.8.0" else "1.8.1"
    omlx = "0.8.6rc1"
    if installed.get("omlx") in {"0.8.6rc2", "v0.8.6rc2"} and splash == "1.8.1":
        omlx = "0.8.6rc2"
    compatibility = _repo_root() / "compatibility" / f"omlx-{omlx}-splash-{splash}.json"
    try:
        value = json.loads(compatibility.read_bytes())
    except (OSError, UnicodeDecodeError, json.JSONDecodeError):
        return {}
    return value.get("projects", {}) if isinstance(value, dict) else {}


def installed_versions() -> dict[str, str | None]:
    omlx = None
    try:
        with Path("/Applications/oMLX.app/Contents/Info.plist").open("rb") as stream:
            info = plistlib.load(stream)
        candidate = info.get("CFBundleShortVersionString")
        omlx = candidate if isinstance(candidate, str) else None
    except (OSError, plistlib.InvalidFileException):
        pass

    splash = None
    try:
        completed = subprocess.run(
            ["/opt/homebrew/bin/splash", "--version"],
            check=False,
            capture_output=True,
            text=True,
            timeout=5,
        )
        match = re.search(r"\b\d+\.\d+\.\d+(?:rc\d+)?\b", completed.stdout + completed.stderr)
        if completed.returncode == 0 and match:
            splash = match.group(0)
    except (OSError, subprocess.SubprocessError):
        pass
    return {"omlx": omlx, "splash": splash}


def _fetch_json(url: str) -> bytes:
    request = urllib.request.Request(
        url,
        headers={"Accept": "application/vnd.github+json", "User-Agent": "Splash-Control/0.1"},
    )
    try:
        with urllib.request.urlopen(request, timeout=10) as response:
            raw = response.read(MAX_RESPONSE_BYTES + 1)
    except urllib.error.HTTPError as exc:
        status = exc.code
        exc.close()
        raise UpdateError(f"GitHub returned HTTP {status}") from exc
    except OSError as exc:
        raise UpdateError("GitHub release metadata is unavailable") from exc
    if len(raw) > MAX_RESPONSE_BYTES:
        raise UpdateError("GitHub release response exceeds the size limit")
    return raw


def _release_rows(raw: bytes) -> list[dict[str, Any]]:
    try:
        value = json.loads(raw)
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise UpdateError("GitHub release response is invalid JSON") from exc
    if not isinstance(value, list):
        raise UpdateError("GitHub release response is not a list")
    rows: list[dict[str, Any]] = []
    for item in value:
        if not isinstance(item, dict) or item.get("draft") is True:
            continue
        tag = item.get("tag_name")
        if not isinstance(tag, str) or not tag:
            continue
        rows.append(
            {
                "tag": tag,
                "published_at": item.get("published_at"),
                "url": item.get("html_url"),
                "prerelease": item.get("prerelease") is True or bool(re.search(r"(?:rc|alpha|beta|dev|preview)[.-]?\d*", tag, re.I)),
                "immutable_commit": None,
            }
        )
    return rows


def _select_latest(rows: list[dict[str, Any]], *, prerelease: bool) -> dict[str, Any] | None:
    candidates = [row for row in rows if row["prerelease"] is prerelease]
    candidates.sort(key=lambda row: row.get("published_at") or "", reverse=True)
    return candidates[0] if candidates else None


def _save_cache(path: Path, document: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    os.chmod(path.parent, 0o700)
    raw = (json.dumps(document, indent=2, sort_keys=True) + "\n").encode()
    if len(raw) > MAX_CACHE_BYTES:
        raise UpdateError("release metadata cache exceeds size limit")
    descriptor, temporary_name = tempfile.mkstemp(prefix=".release-cache.", dir=path.parent)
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


def _load_cache(path: Path) -> dict[str, Any] | None:
    try:
        raw = path.read_bytes()
    except FileNotFoundError:
        return None
    except OSError as exc:
        raise UpdateError("could not read release metadata cache") from exc
    if len(raw) > MAX_CACHE_BYTES:
        raise UpdateError("release metadata cache exceeds size limit")
    try:
        value = json.loads(raw)
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise UpdateError("release metadata cache is invalid") from exc
    return value if isinstance(value, dict) else None


def _project_result(
    name: str,
    *,
    rows: list[dict[str, Any]] | None,
    installed: str | None,
    tested: dict[str, Any],
    error: str | None,
    retrieval_time: str | None,
) -> dict[str, Any]:
    stable = _select_latest(rows or [], prerelease=False)
    prerelease = _select_latest(rows or [], prerelease=True)
    tested_tag = tested.get("tested_tag") if isinstance(tested, dict) else None
    normalized = installed[1:] if installed and installed.startswith("v") else installed
    normalized_tested = tested_tag[1:] if isinstance(tested_tag, str) and tested_tag.startswith("v") else tested_tag
    compatibility = "fixture-tested" if normalized and normalized == normalized_tested else "untested"
    return {
        "repository": _REPOSITORIES[name],
        "installed": installed,
        "tested": tested_tag,
        "latest_stable": stable,
        "latest_prerelease": prerelease,
        "compatibility": compatibility,
        "retrieval_time": retrieval_time,
        "status": "error" if error else "ok",
        "error": error,
        "next_action": (
            "Review official release source and run the compatibility gate."
            if compatibility != "runtime-tested"
            else "No upstream change is installed by this check."
        ),
    }


def _project_source(
    name: str,
    repository: str,
    *,
    offline: bool,
    cached: dict[str, Any] | None,
    retrieval_time: str | None,
    fetch: Callable[[str], bytes],
) -> tuple[list[dict[str, Any]] | None, str | None, str | None, dict[str, Any] | None]:
    if offline:
        project = cached.get("projects", {}).get(name) if cached else None
        if not isinstance(project, dict) or not isinstance(project.get("rows"), list):
            return None, "No valid cached release metadata is available.", None, None
        return project["rows"], None, project.get("retrieval_time"), None
    try:
        url = f"https://api.github.com/repos/{repository}/releases?per_page=100"
        rows = _release_rows(fetch(url))
        return rows, None, retrieval_time, {
            "rows": rows,
            "retrieval_time": retrieval_time,
        }
    except (UpdateError, TypeError, ValueError) as exc:
        return None, str(exc), retrieval_time, None


def run_update_check(
    *,
    cache_dir: str | Path,
    offline: bool,
    include_prereleases: bool,
    fetcher: Callable[[str], bytes] | None = None,
) -> dict[str, Any]:
    cache_path = Path(cache_dir).expanduser() / "release-cache.json"
    installed = installed_versions()
    tested = _tested_record(installed)
    cached = _load_cache(cache_path) if offline else None
    retrieval_time = _now() if not offline else None
    fetch = fetcher or _fetch_json
    projects: dict[str, Any] = {}
    cache_projects: dict[str, Any] = {}

    for name, repository in _REPOSITORIES.items():
        rows, error, timestamp, cache_entry = _project_source(
            name,
            repository,
            offline=offline,
            cached=cached,
            retrieval_time=retrieval_time,
            fetch=fetch,
        )
        if cache_entry is not None:
            cache_projects[name] = cache_entry
        projects[name] = _project_result(
            name,
            rows=rows,
            installed=installed.get(name),
            tested=tested.get(name, {}),
            error=error,
            retrieval_time=timestamp,
        )

    if not offline:
        _save_cache(
            cache_path,
            {
                "schema_version": SCHEMA_VERSION,
                "projects": cache_projects,
                "retrieval_time": retrieval_time,
            },
        )
    for project in projects.values():
        project["candidate"] = (
            project["latest_prerelease"] or project["latest_stable"]
            if include_prereleases else project["latest_stable"]
        )
    return {
        "schema_version": SCHEMA_VERSION,
        "mode": "offline_cache" if offline else "live_public_metadata",
        "retrieval_time": retrieval_time,
        "include_prereleases": include_prereleases,
        "projects": projects,
    }
