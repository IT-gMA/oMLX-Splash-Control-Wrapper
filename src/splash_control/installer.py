from __future__ import annotations

import json
import os
import shutil
import stat
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Mapping, Sequence

from .config import save_config, validate_config

SCHEMA_VERSION = 1
DEFAULT_REAL_SPLASH = "/opt/homebrew/bin/splash"
DEFAULT_OFFICIAL_CLI = "/Applications/oMLX.app/Contents/MacOS/omlx-cli"


class InstallError(RuntimeError):
    """Raised when installation or rollback cannot proceed safely."""


@dataclass(frozen=True)
class InstallPlan:
    home: Path
    companion_home: Path
    python: Path
    real_splash: Path
    official_cli: Path
    source_root: Path
    install_dispatcher: bool
    actions: tuple[str, ...]

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": SCHEMA_VERSION,
            "home": str(self.home),
            "companion_home": str(self.companion_home),
            "python": str(self.python),
            "real_splash": str(self.real_splash),
            "official_cli": str(self.official_cli),
            "source_root": str(self.source_root),
            "install_dispatcher": self.install_dispatcher,
            "actions": list(self.actions),
        }


def _is_executable(path: Path) -> bool:
    return path.is_file() and os.access(path, os.X_OK)


def _atomic_write(path: Path, data: bytes, mode: int = 0o600) -> None:
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    descriptor, temporary_name = tempfile.mkstemp(prefix=f".{path.name}.", dir=path.parent)
    temporary = Path(temporary_name)
    try:
        os.fchmod(descriptor, mode)
        with os.fdopen(descriptor, "wb") as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
        directory_fd = os.open(path.parent, os.O_RDONLY)
        try:
            os.fsync(directory_fd)
        finally:
            os.close(directory_fd)
    finally:
        temporary.unlink(missing_ok=True)


def _launcher_script(python: Path, source_root: Path) -> bytes:
    return (
        "#!/bin/sh\n"
        f"PYTHONPATH={source_root / 'src'} exec {python} -m splash_control.wrapper \"$@\"\n"
    ).encode("utf-8")


def _cli_script(python: Path, source_root: Path, module: str) -> bytes:
    return (
        "#!/bin/sh\n"
        f"PYTHONPATH={source_root / 'src'} exec {python} -m splash_control.{module} \"$@\"\n"
    ).encode("utf-8")


def _default_config(real_splash: Path) -> dict[str, Any]:
    return {
        "schema_version": 1,
        "enabled": True,
        "real_splash_path": str(real_splash),
        "defaults": {"expert_memory": "inherit", "ple": "inherit"},
        "models": {},
    }


def plan_install(
    *,
    home: str | Path | None = None,
    python: str | Path | None = None,
    real_splash: str | Path | None = None,
    official_cli: str | Path | None = None,
    source_root: str | Path | None = None,
    install_dispatcher: bool = False,
) -> InstallPlan:
    resolved_home = Path(home).expanduser() if home is not None else Path.home()
    resolved_python = Path(python).expanduser() if python is not None else Path(sys.executable)
    resolved_real = (
        Path(real_splash).expanduser() if real_splash is not None else Path(DEFAULT_REAL_SPLASH)
    )
    resolved_official = (
        Path(official_cli).expanduser()
        if official_cli is not None
        else Path(DEFAULT_OFFICIAL_CLI)
    )
    resolved_source = (
        Path(source_root).expanduser()
        if source_root is not None
        else Path(__file__).resolve().parents[2]
    )
    if not _is_executable(resolved_python):
        raise InstallError(f"Python interpreter is not executable: {resolved_python}")
    if not _is_executable(resolved_real):
        raise InstallError(f"real Splash executable is not available: {resolved_real}")
    if install_dispatcher and not _is_executable(resolved_official):
        raise InstallError(f"official oMLX CLI is not available: {resolved_official}")
    if not (resolved_source / "src" / "splash_control" / "cli.py").is_file():
        raise InstallError(f"source tree is incomplete: {resolved_source}")
    companion_home = resolved_home / ".omlx" / "splash-control"
    actions = [
        f"create {companion_home} (0700)",
        f"write {companion_home / 'config.json'} (0600, schema v1)",
        f"write {companion_home / 'launcher'} (0755, absolute interpreter)",
        f"write {companion_home / 'bin' / 'omlx-splash'} (0755)",
    ]
    if install_dispatcher:
        actions.append(f"write {companion_home / 'bin' / 'omlx'} (0755, optional dispatcher)")
    actions.append("create runtime/ and upstream/ directories (0700)")
    actions.append("write install-manifest.json with rollback data")
    return InstallPlan(
        home=resolved_home,
        companion_home=companion_home,
        python=resolved_python,
        real_splash=resolved_real,
        official_cli=resolved_official,
        source_root=resolved_source,
        install_dispatcher=install_dispatcher,
        actions=tuple(actions),
    )


def _read_json_object(path: Path) -> dict[str, Any] | None:
    try:
        value = json.loads(path.read_bytes())
    except (OSError, UnicodeDecodeError, json.JSONDecodeError):
        return None
    return value if isinstance(value, dict) else None


def _current_splash_path(home: Path) -> str | None:
    settings = _read_json_object(home / ".omlx" / "settings.json")
    if settings is None:
        return None
    integrations = settings.get("integrations")
    if isinstance(integrations, Mapping):
        value = integrations.get("splash_path")
        if isinstance(value, str):
            return value
    return None


def apply_install(plan: InstallPlan) -> dict[str, Any]:
    """Install companion-owned files only. Never edits oMLX settings or PATH."""
    companion = plan.companion_home
    companion.mkdir(parents=True, exist_ok=True, mode=0o700)
    os.chmod(companion, 0o700)
    (companion / "runtime").mkdir(exist_ok=True, mode=0o700)
    (companion / "upstream").mkdir(exist_ok=True, mode=0o700)
    (companion / "bin").mkdir(exist_ok=True, mode=0o700)
    for directory in ("runtime", "upstream", "bin"):
        os.chmod(companion / directory, 0o700)

    config_path = companion / "config.json"
    if config_path.exists():
        # Preserve an existing valid config; only fill in the real path if absent.
        try:
            from .config import load_config

            existing = load_config(config_path).document
            if existing.get("real_splash_path") != str(plan.real_splash):
                existing["real_splash_path"] = str(plan.real_splash)
                save_config(config_path, existing)
        except Exception:
            save_config(config_path, _default_config(plan.real_splash))
    else:
        save_config(config_path, _default_config(plan.real_splash))

    _atomic_write(companion / "launcher", _launcher_script(plan.python, plan.source_root), 0o755)
    _atomic_write(
        companion / "bin" / "omlx-splash",
        _cli_script(plan.python, plan.source_root, "cli"),
        0o755,
    )
    if plan.install_dispatcher:
        _atomic_write(
            companion / "bin" / "omlx",
            _cli_script(plan.python, plan.source_root, "dispatcher"),
            0o755,
        )

    manifest: dict[str, Any] = {
        "schema_version": SCHEMA_VERSION,
        "companion_home": str(companion),
        "python": str(plan.python),
        "real_splash_path": str(plan.real_splash),
        "official_cli_path": str(plan.official_cli),
        "source_root": str(plan.source_root),
        "install_dispatcher": plan.install_dispatcher,
        "previous_splash_path": _current_splash_path(plan.home),
        "files": [
            "config.json",
            "launcher",
            "bin/omlx-splash",
            *(["bin/omlx"] if plan.install_dispatcher else []),
            "install-manifest.json",
        ],
    }
    _atomic_write(
        companion / "install-manifest.json",
        (json.dumps(manifest, indent=2, sort_keys=True) + "\n").encode("utf-8"),
        0o600,
    )
    return manifest


def _remove_owned(companion: Path, relative: str) -> None:
    target = companion / relative
    try:
        target.unlink()
    except FileNotFoundError:
        pass
    except IsADirectoryError:
        shutil.rmtree(target)


def apply_uninstall(
    *,
    home: str | Path | None = None,
    companion_home: str | Path | None = None,
    remove_data: bool = False,
) -> dict[str, Any]:
    resolved_home = Path(home).expanduser() if home is not None else Path.home()
    companion = (
        Path(companion_home).expanduser()
        if companion_home is not None
        else resolved_home / ".omlx" / "splash-control"
    )
    manifest = _read_json_object(companion / "install-manifest.json") or {}
    files = manifest.get("files")
    if not isinstance(files, list) or not files:
        files = ["config.json", "launcher", "bin/omlx-splash", "bin/omlx", "install-manifest.json"]
    removed: list[str] = []
    for relative in files:
        if not isinstance(relative, str):
            continue
        _remove_owned(companion, relative)
        removed.append(relative)
    if remove_data:
        shutil.rmtree(companion, ignore_errors=True)
        removed.append("<companion_home>")
    return {
        "schema_version": SCHEMA_VERSION,
        "companion_home": str(companion),
        "removed": removed,
        "data_removed": remove_data,
        "previous_splash_path": manifest.get("previous_splash_path"),
        "note": "oMLX settings.json was not modified; restore integrations.splash_path manually if it was changed.",
    }


def _emit(value: Any, *, as_json: bool) -> None:
    if as_json:
        print(json.dumps(value, indent=2, sort_keys=True))
    else:
        print(value if isinstance(value, str) else json.dumps(value, indent=2, sort_keys=True))


def main(argv: Sequence[str] | None = None) -> int:
    import argparse

    parser = argparse.ArgumentParser(prog="splash-control-installer", description="Splash Control installer (companion-owned files only).")
    subparsers = parser.add_subparsers(dest="command", required=True)
    install_parser = subparsers.add_parser("install", help="Install companion files under ~/.omlx/splash-control.")
    install_parser.add_argument("--home", help="Home directory (default: $HOME).")
    install_parser.add_argument("--python", help="Absolute Python interpreter path.")
    install_parser.add_argument("--real-splash", help="Absolute real Splash path.")
    install_parser.add_argument("--official-cli", help="Absolute official oMLX CLI path.")
    install_parser.add_argument("--source-root", help="Companion source root.")
    install_parser.add_argument("--install-dispatcher", action="store_true", help="Also install the optional omlx dispatcher into companion bin/.")
    install_parser.add_argument("--dry-run", action="store_true", help="Print the plan only; write nothing.")
    install_parser.add_argument("--json", action="store_true", help="Emit JSON.")
    uninstall_parser = subparsers.add_parser("uninstall", help="Remove companion-owned files.")
    uninstall_parser.add_argument("--home", help="Home directory (default: $HOME).")
    uninstall_parser.add_argument("--companion-home", help="Companion home override.")
    uninstall_parser.add_argument("--remove-data", action="store_true", help="Remove the entire companion home directory.")
    uninstall_parser.add_argument("--json", action="store_true", help="Emit JSON.")
    args = parser.parse_args(list(argv) if argv is not None else None)
    try:
        if args.command == "install":
            plan = plan_install(
                home=args.home,
                python=args.python,
                real_splash=args.real_splash,
                official_cli=args.official_cli,
                source_root=args.source_root,
                install_dispatcher=args.install_dispatcher,
            )
            if args.dry_run:
                _emit(plan.to_dict(), as_json=args.json)
                return 0
            manifest = apply_install(plan)
            _emit(manifest, as_json=args.json)
            return 0
        result = apply_uninstall(
            home=args.home,
            companion_home=args.companion_home,
            remove_data=args.remove_data,
        )
        _emit(result, as_json=args.json)
        return 0
    except InstallError as exc:
        envelope = {"schema_version": SCHEMA_VERSION, "state": "error", "code": "install_failed", "message": str(exc)}
        if getattr(args, "json", False):
            print(json.dumps(envelope, indent=2, sort_keys=True))
        else:
            print(f"Splash Control installer: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
