from __future__ import annotations

import json
import plistlib
import os
import shutil
import shlex
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Mapping, Sequence

from .config import ConfigError, load_config, save_config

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
    system_app: bool
    actions: tuple[str, ...]
    app_bundle: Path | None = None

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
            "system_app": self.system_app,
            "actions": list(self.actions),
            "app_bundle": str(self.app_bundle) if self.app_bundle else None,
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


def _entrypoint(plan: InstallPlan, module: str) -> bytes:
    q = shlex.quote
    return (
        "#!/bin/sh\n"
        "unset PYTHONHOME PYTHONPATH\n"
        "export SPLASH_CONTROL_ENTRYPOINT=\"$0\"\n"
        f"export OMLX_HOME={q(str(plan.home / '.omlx'))}\n"
        f"export SPLASH_CONTROL_HOME={q(str(plan.companion_home))}\n"
        f"export SPLASH_CONTROL_OFFICIAL_OMLX={q(str(plan.official_cli))}\n"
        f"cd {q(str(plan.companion_home / 'payload'))} || exit 1\n"
        f"exec {q(str(plan.python))} -I -B run.py {q(module)} \"$@\"\n"
    ).encode("utf-8")


RUNNER = b"""import runpy
import sys
from pathlib import Path

module = sys.argv.pop(1)
sys.path.insert(0, str(Path(__file__).resolve().parent / 'src'))
runpy.run_module('splash_control.' + module, run_name='__main__')
"""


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
    system_app: bool = False,
    app_bundle: str | Path | None = None,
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
    if not all(p.is_absolute() for p in (resolved_home, resolved_python, resolved_real, resolved_official, resolved_source)):
        raise InstallError("installation paths must be absolute")
    if not _is_executable(resolved_python):
        raise InstallError(f"Python interpreter is not executable: {resolved_python}")
    if not _is_executable(resolved_real):
        raise InstallError(f"real Splash executable is not available: {resolved_real}")
    if install_dispatcher and not _is_executable(resolved_official):
        raise InstallError(f"official oMLX CLI is not available: {resolved_official}")
    if not (resolved_source / "src" / "splash_control" / "cli.py").is_file():
        raise InstallError(f"source tree is incomplete: {resolved_source}")
    if system_app and app_bundle is None:
        raise InstallError("system application installation requires an app bundle")
    companion_home = resolved_home / ".omlx" / "splash-control"
    actions = [
        f"create {companion_home} (0700)",
        f"write {companion_home / 'config.json'} (0600, schema v1)",
        f"write {companion_home / 'launcher'} (0755, absolute interpreter)",
        f"write {companion_home / 'bin' / 'omlx-splash'} (0755)",
    ]
    if install_dispatcher:
        actions.append(f"write {companion_home / 'bin' / 'omlx'} (0755, optional dispatcher)")
    actions.append("copy companion Python modules, compatibility metadata and offline docs into payload/")
    actions.append("create runtime/ and upstream/ directories (0700)")
    actions.append("write install-manifest.json with rollback data")
    app = Path(app_bundle).expanduser() if app_bundle else None
    if app is not None:
        _verify_app(app)
        actions.append(
            f"copy signed companion app to {_app_destination(resolved_home, system_app)}"
        )
    return InstallPlan(
        home=resolved_home,
        companion_home=companion_home,
        python=resolved_python,
        real_splash=resolved_real,
        official_cli=resolved_official,
        source_root=resolved_source,
        install_dispatcher=install_dispatcher,
        system_app=system_app,
        actions=tuple(actions),
        app_bundle=app,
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


def _app_destination(home: Path, system_app: bool = False) -> Path:
    directory = Path("/Applications") if system_app else home / "Applications"
    return directory / "Splash Control.app"


def _verify_app(app: Path) -> None:
    if not app.is_absolute() or app.is_symlink():
        raise InstallError("app bundle must be an absolute directory")
    try:
        info = plistlib.loads((app / "Contents/Info.plist").read_bytes())
    except (OSError, plistlib.InvalidFileException) as exc:
        raise InstallError("could not verify app bundle identity") from exc
    if info.get("CFBundleIdentifier") != "local.splash-control.omlx" or not _is_executable(app / "Contents/MacOS/SplashControl"):
        raise InstallError("app bundle is not Splash Control")


def _validate_layout(home: Path, companion: Path) -> None:
    if companion != home / ".omlx" / "splash-control" or not home.is_absolute():
        raise InstallError("companion home must be the standard directory under the selected home")
    paths = (home / ".omlx", companion, companion / "bin", companion / "runtime", companion / "upstream",
             companion / "payload", companion / "config.json", companion / "install-manifest.json")
    if any(path.is_symlink() for path in paths):
        raise InstallError("installation destinations must not be symbolic links")


def apply_install(plan: InstallPlan) -> dict[str, Any]:
    """Install only into the selected companion directory."""
    companion = plan.companion_home
    _validate_layout(plan.home, companion)
    owned = ("launcher", "bin/omlx-splash", "bin/omlx", "payload", "install-manifest.json")
    if any((companion / name).exists() or (companion / name).is_symlink() for name in owned):
        raise InstallError("installation already exists or contains conflicting files")
    destination_app = _app_destination(plan.home, plan.system_app)
    if plan.app_bundle is not None:
        _verify_app(plan.app_bundle)
        if any(path.is_symlink() for path in (destination_app.parent, destination_app)) or destination_app.exists():
            raise InstallError("existing app or unsafe application directory")
    source = plan.source_root
    if (companion / "config.json").exists():
        existing = load_config(companion / "config.json")
        if Path(existing.document["real_splash_path"]) != plan.real_splash:
            raise InstallError("preserved preferences refer to another Splash executable")

    companion.parent.mkdir(parents=True, exist_ok=True)
    companion.mkdir(exist_ok=True, mode=0o700)
    with tempfile.TemporaryDirectory(prefix=".install-", dir=companion) as temporary:
        stage = Path(temporary)
        payload = stage / "payload"
        modules = payload / "src" / "splash_control"
        modules.mkdir(parents=True)
        for item in sorted((source / "src" / "splash_control").glob("*.py")):
            shutil.copyfile(item, modules / item.name)
        for folder, pattern in (("docs", "*.md"), ("compatibility", "*.json")):
            (payload / folder).mkdir()
            for item in sorted((source / folder).glob(pattern)):
                shutil.copyfile(item, payload / folder / item.name)
        shutil.copyfile(source / "README.md", payload / "README.md")
        (payload / "run.py").write_bytes(RUNNER)
        files = {"launcher": "wrapper", "bin/omlx-splash": "cli"}
        if plan.install_dispatcher:
            files["bin/omlx"] = "dispatcher"
        for name, module in files.items():
            _atomic_write(stage / name, _entrypoint(plan, module), 0o755)
        manifest = {
            "schema_version": SCHEMA_VERSION, "companion_home": str(companion),
            "python": str(plan.python), "real_splash_path": str(plan.real_splash),
            "official_cli_path": str(plan.official_cli), "install_dispatcher": plan.install_dispatcher,
            "system_app": plan.system_app, "app_installed": plan.app_bundle is not None,
            "previous_splash_path": _current_splash_path(plan.home),
            "files": [*files, "payload", "install-manifest.json"],
        }
        _atomic_write(stage / "install-manifest.json", (json.dumps(manifest, indent=2) + "\n").encode())
        for folder in ("runtime", "upstream", "bin"):
            (companion / folder).mkdir(exist_ok=True, mode=0o700)
        config = companion / "config.json"
        if not config.exists():
            save_config(config, _default_config(plan.real_splash))
        placed = []
        app_installed = False
        try:
            if plan.app_bundle is not None:
                destination_app.parent.mkdir(exist_ok=True)
                with tempfile.TemporaryDirectory(prefix=".splash-control-", dir=destination_app.parent) as app_temp:
                    staged_app = Path(app_temp) / "Splash Control.app"
                    shutil.copytree(plan.app_bundle, staged_app, symlinks=True)
                    _verify_app(staged_app)
                    if destination_app.exists() or destination_app.is_symlink():
                        raise InstallError("application destination appeared during installation")
                    os.rename(staged_app, destination_app)
                    app_installed = True
            for name in ["payload", *files, "install-manifest.json"]:
                destination = companion / name
                if destination.exists() or destination.is_symlink():
                    raise InstallError(f"conflicting installation destination: {name}")
                os.rename(stage / name, destination)
                placed.append(name)
        except (InstallError, OSError):
            if app_installed:
                shutil.rmtree(destination_app)
            for name in reversed(placed):
                os.rename(companion / name, stage / name)
            raise
    return manifest


def apply_uninstall(
    *,
    home: str | Path | None = None,
    companion_home: str | Path | None = None,
    remove_data: bool = False,
) -> dict[str, Any]:
    selected = Path(home).expanduser() if home is not None else Path.home()
    companion = Path(companion_home).expanduser() if companion_home else selected / ".omlx" / "splash-control"
    _validate_layout(selected, companion)
    registered = _current_splash_path(selected)
    if registered and Path(registered).expanduser().resolve() == (companion / "launcher").resolve():
        raise InstallError("restore the original Splash launcher before uninstalling")
    manifest_path = companion / "install-manifest.json"
    manifest = _read_json_object(manifest_path)
    if not manifest or manifest.get("companion_home") != str(companion) or manifest.get("schema_version") != SCHEMA_VERSION:
        raise InstallError("a valid companion installation manifest is required")
    uninstall_app = manifest.get("app_installed") is True
    system_app = manifest.get("system_app") is True
    destination_app = _app_destination(selected, system_app)
    if uninstall_app and destination_app.exists():
        if destination_app.parent.is_symlink():
            raise InstallError("application directory must not be a symbolic link")
        _verify_app(destination_app)
    files = ["launcher", "bin/omlx-splash"]
    if manifest.get("install_dispatcher") is True:
        files.append("bin/omlx")
    for name in files:
        if (companion / name).is_dir():
            raise InstallError(f"unexpected directory at installed file: {name}")
    for name in files:
        (companion / name).unlink(missing_ok=True)
    payload = companion / "payload"
    if payload.is_dir():
        shutil.rmtree(payload)
    if uninstall_app and destination_app.exists():
        shutil.rmtree(destination_app)
    manifest_path.unlink()
    removed = [*files, "payload", "install-manifest.json"]
    if uninstall_app:
        removed.append(str(destination_app))
    if remove_data:
        shutil.rmtree(companion)
        removed.append("<companion_home>")
    return {"schema_version": SCHEMA_VERSION, "companion_home": str(companion), "removed": removed,
            "data_removed": remove_data, "previous_splash_path": manifest.get("previous_splash_path")}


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
    install_parser.add_argument("--system-app", action="store_true", help="Install Splash Control.app under /Applications instead of ~/Applications.")
    install_parser.add_argument("--app-bundle", help="Optional packaged Splash Control.app to install under the selected home.")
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
                system_app=args.system_app,
                app_bundle=args.app_bundle,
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
    except (InstallError, ConfigError, OSError) as exc:
        envelope = {"schema_version": SCHEMA_VERSION, "state": "error", "code": "install_failed", "message": str(exc)}
        if getattr(args, "json", False):
            print(json.dumps(envelope, indent=2, sort_keys=True))
        else:
            print(f"Splash Control installer: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
