from __future__ import annotations

import argparse
import json
import os
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Sequence

from .client import ClientError, OMLXClient
from .config import ConfigError, LoadedConfig, load_config
from .service import InspectionError, ModelInspection, inspect_model
from .state import StateError, discard_pending, list_pending, new_pending_launch, save_pending

EXIT_OK = 0
EXIT_GENERIC = 1
EXIT_USAGE = 2
EXIT_COMPATIBILITY = 3
EXIT_SERVER = 4
EXIT_STATE = 5
EXIT_CONFIG = 6


class CLIError(RuntimeError):
    def __init__(self, code: str, message: str, exit_code: int):
        super().__init__(message)
        self.code = code
        self.exit_code = exit_code


@dataclass(frozen=True)
class CommandSpec:
    name: str
    description: str
    dispatcher_name: str
    summary: str
    exit_codes: tuple[tuple[int, str], ...] = ()

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "description": self.description,
            "dispatcher_name": self.dispatcher_name,
            "summary": self.summary,
            "exit_codes": [list(item) for item in self.exit_codes],
        }


COMMANDS = (
    CommandSpec(
        "serve",
        "Load one exact model through the existing oMLX Splash lifecycle.",
        "splash-serve",
        "Resolve policy, record a one-time load correlation, and request oMLX load.",
    ),
    CommandSpec(
        "inspect",
        "Inspect exact checkpoint capabilities and resolved policy without loading.",
        "splash-inspect",
        "Read checkpoint headers and settings only.",
    ),
    CommandSpec(
        "status",
        "Show read-only oMLX model and runtime status.",
        "splash-status",
        "Report model discovery and public server status without inference.",
    ),
    CommandSpec(
        "unload",
        "Request safe model unload through oMLX.",
        "splash-unload",
        "Use the official management route; never kill a child directly.",
    ),
    CommandSpec(
        "doctor",
        "Check local installation, binary, configuration, and compatibility state.",
        "splash-doctor",
        "Perform local checks; no upstream network request.",
    ),
    CommandSpec(
        "update",
        "Check public upstream release metadata without installing software.",
        "splash-update",
        "Network access is explicit and disabled by --offline.",
    ),
)
COMMAND_BY_NAME = {command.name: command for command in COMMANDS}


class CLIContext:
    def __init__(self) -> None:
        self.omlx_home = Path(os.environ.get("OMLX_HOME", Path.home() / ".omlx")).expanduser()
        self.companion_home = Path(
            os.environ.get("SPLASH_CONTROL_HOME", self.omlx_home / "splash-control")
        ).expanduser()
        self.config_path = self.companion_home / "config.json"
        self.state_root = self.companion_home / "runtime"

    def client(self, *, timeout: float = 10.0) -> OMLXClient:
        return OMLXClient.from_settings(
            self.omlx_home / "settings.json", timeout=timeout
        )

    def global_settings(self) -> dict[str, Any]:
        path = self.omlx_home / "settings.json"
        try:
            raw = path.read_bytes()
        except OSError as exc:
            raise CLIError("settings_unavailable", f"could not read {path}", EXIT_CONFIG) from exc
        if len(raw) > 8 * 1024 * 1024:
            raise CLIError("settings_invalid", "oMLX settings exceed size limit", EXIT_CONFIG)
        try:
            value = json.loads(raw)
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise CLIError("settings_invalid", "oMLX settings are invalid JSON", EXIT_CONFIG) from exc
        if not isinstance(value, dict):
            raise CLIError("settings_invalid", "oMLX settings must be an object", EXIT_CONFIG)
        return value

    def config(self, *, required: bool = False) -> LoadedConfig | None:
        try:
            return load_config(self.config_path)
        except ConfigError as exc:
            if required:
                raise CLIError("config_invalid", str(exc), EXIT_CONFIG) from exc
            if not self.config_path.exists():
                return None
            raise CLIError("config_invalid", str(exc), EXIT_CONFIG) from exc


def _add_json(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--json", action="store_true", help="Emit the stable JSON envelope.")


def _add_model(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--model", required=True, help="Exact installed oMLX model ID.")


def _add_policy(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--moe-ssd-offload",
        dest="expert_memory",
        default="inherit",
        metavar="VALUE",
        help="Routed experts: 5%%-95%%, binary/decimal size, auto, off, or inherit.",
    )
    group = parser.add_mutually_exclusive_group()
    group.add_argument(
        "--ple-ssd-offload",
        dest="ple",
        action="store_const",
        const="on",
        help="Stream the entire supported N-gram table with automatic row cache.",
    )
    group.add_argument(
        "--no-ple-ssd-offload",
        dest="ple",
        action="store_const",
        const="off",
        help="Request a fully resident PLE table after safety checks.",
    )
    parser.set_defaults(ple="inherit")


def _configure_command(parser: argparse.ArgumentParser, name: str) -> None:
    if name == "serve":
        _add_model(parser)
        _add_policy(parser)
        parser.add_argument(
            "--dry-run", action="store_true", help="Resolve only; no state or load writes."
        )
        parser.add_argument(
            "--timeout",
            type=float,
            default=300.0,
            help="Maximum seconds to wait for the official oMLX load request.",
        )
    elif name in {"inspect", "unload"}:
        _add_model(parser)
    elif name == "status":
        parser.add_argument("--model", help="Optional exact model ID.")
    elif name == "update":
        parser.add_argument("--check", action="store_true", help="Check official release metadata.")
        parser.add_argument(
            "--offline", action="store_true", help="Use only labelled cached metadata."
        )
        parser.add_argument(
            "--include-prereleases",
            action="store_true",
            help="Select latest prerelease candidates separately from stable releases.",
        )
    if name != "help":
        _add_json(parser)


def build_command_parser(name: str, program: str) -> argparse.ArgumentParser:
    spec = COMMAND_BY_NAME[name]
    parser = argparse.ArgumentParser(prog=program, description=spec.description)
    _configure_command(parser, name)
    return parser


def build_parser(program: str = "omlx-splash") -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog=program,
        description="Splash Control: exact policy control and diagnostics for official oMLX Splash.",
    )
    parser.add_argument("--version", action="version", version="splash-control 0.1.0")
    subparsers = parser.add_subparsers(dest="command", required=True)
    for command in COMMANDS:
        child = subparsers.add_parser(command.name, help=command.description)
        _configure_command(child, command.name)
    help_parser = subparsers.add_parser(
        "help", help="Show an offline documentation topic."
    )
    help_parser.add_argument("topic", nargs="?", default="overview")
    return parser


def extension_help_lines(program: str = "omlx") -> tuple[str, ...]:
    lines = ["Splash Control extensions (companion, not upstream oMLX):"]
    for command in COMMANDS:
        lines.append(f"  {command.dispatcher_name:<15} {command.summary}")
    lines.extend(
        [
            "",
            "Examples:",
            f"  {program} splash-serve --model Qwen4-35B-A3B-oQ4e-mtp --dry-run",
            f"  {program} splash-doctor",
            "  omlx-splash help maintenance",
        ]
    )
    return tuple(lines)


def _overrides(namespace: argparse.Namespace) -> dict[str, Any]:
    values: dict[str, Any] = {}
    if namespace.expert_memory != "inherit":
        values["expert_memory"] = namespace.expert_memory
    if namespace.ple != "inherit":
        values["ple"] = namespace.ple
    return values


def _inspection(
    namespace: argparse.Namespace,
    context: CLIContext,
    *,
    require_live_discovery: bool = False,
) -> ModelInspection:
    loaded = context.config()
    companion = loaded.document if loaded is not None else None
    try:
        client = context.client()
    except ClientError:
        client = None
    return inspect_model(
        namespace.model,
        home=context.omlx_home,
        client=client,
        companion_config=companion,
        overrides=_overrides(namespace) if hasattr(namespace, "expert_memory") else None,
        require_live_discovery=require_live_discovery,
    )


def _human_inspection(result: ModelInspection) -> str:
    metadata = result.metadata
    policy = result.policy
    additions = " ".join(policy.argument_additions) or "(none)"
    return "\n".join(
        [
            f"Model: {result.entry.model_id}",
            f"Catalog: {result.catalog_source}",
            f"Format: {metadata.format} ({metadata.architecture or 'unknown'})",
            f"MoE: {metadata.moe.state}; PLE: {metadata.ple.state}",
            f"Expert: {policy.expert.effective} from {policy.expert.source}",
            f"PLE: {policy.ple.effective} from {policy.ple.source}",
            f"Splash additions: {additions}",
            *[f"Warning: {warning}" for warning in result.warnings + policy.warnings],
        ]
    )


def _emit(value: Any, *, as_json: bool) -> None:
    if as_json:
        print(json.dumps(value, indent=2, sort_keys=True))
    else:
        print(value if isinstance(value, str) else json.dumps(value, indent=2, sort_keys=True))


def _inspect_command(namespace: argparse.Namespace, context: CLIContext) -> tuple[Any, str]:
    result = _inspection(namespace, context)
    document = result.to_dict()
    return document if namespace.json else _human_inspection(result), "ok"


def _require_live_wrapper(context: CLIContext) -> None:
    launcher = context.companion_home / "launcher"
    if not launcher.is_file() or not os.access(launcher, os.X_OK):
        raise CLIError(
            "wrapper_not_installed",
            "the Splash Control launcher is not installed or executable",
            EXIT_STATE,
        )
    settings = context.global_settings()
    integrations = settings.get("integrations")
    active = integrations.get("splash_path") if isinstance(integrations, dict) else None
    if not isinstance(active, str) or Path(active).expanduser().resolve() != launcher.resolve():
        raise CLIError(
            "wrapper_not_active",
            "oMLX integrations.splash_path is not the companion launcher",
            EXIT_STATE,
        )


def _validate_live_policy(namespace: argparse.Namespace, result: ModelInspection) -> None:
    if result.entry.settings.get("external_engine") != "splash":
        raise CLIError(
            "engine_not_splash",
            "the exact model is not assigned to the Splash external engine",
            EXIT_COMPATIBILITY,
        )
    for feature in (result.policy.expert, result.policy.ple):
        if feature.effective == "off" and feature.memory_fit != "verified":
            raise CLIError(
                "memory_preflight_unavailable",
                "fully resident policy requires verified memory fit before a live load",
                EXIT_COMPATIBILITY,
            )
    if (
        namespace.expert_memory != "inherit"
        and "expert_not_applicable" in result.policy.reason_codes
    ):
        raise CLIError(
            "expert_not_applicable",
            "explicit expert residency is unsupported for this checkpoint",
            EXIT_COMPATIBILITY,
        )


def _serve_command(namespace: argparse.Namespace, context: CLIContext) -> tuple[Any, str]:
    if namespace.dry_run:
        return _inspect_command(namespace, context)
    if namespace.timeout <= 0:
        raise CLIError("timeout_invalid", "--timeout must be greater than zero", EXIT_USAGE)
    loaded = context.config(required=True)
    assert loaded is not None
    if loaded.document["enabled"] is not True:
        raise CLIError("companion_disabled", "Splash Control wrapper is not enabled", EXIT_CONFIG)
    _require_live_wrapper(context)
    result = _inspection(namespace, context, require_live_discovery=True)
    _validate_live_policy(namespace, result)
    if result.entry.loaded or result.entry.is_loading:
        raise CLIError(
            "model_busy",
            "model is already loaded or loading; explicit unload/reload is required",
            EXIT_STATE,
        )
    record = new_pending_launch(
        model_id=result.entry.model_id,
        checkpoint_path=result.entry.model_path,
        checkpoint_fingerprint=result.metadata.fingerprint,
        argument_additions=result.policy.argument_additions,
    )
    save_pending(context.state_root, record)
    try:
        client = context.client(timeout=namespace.timeout)
        response = client.load_model(result.entry.model_id)
    except ClientError as exc:
        discard_pending(context.state_root, record)
        raise CLIError("load_failed", str(exc), EXIT_SERVER) from exc
    claimed = [item for item in list_pending(context.state_root) if item.generation == record.generation]
    if not claimed or claimed[0].status != "claimed":
        discard_pending(context.state_root, record)
        raise CLIError(
            "wrapper_not_claimed",
            "oMLX load completed without a verified Splash Control wrapper claim",
            EXIT_STATE,
        )
    document = {
        "schema_version": 1,
        "state": "loaded_with_verified_wrapper_claim",
        "model_id": result.entry.model_id,
        "generation": record.generation,
        "checkpoint_fingerprint": result.metadata.fingerprint,
        "policy": result.policy.to_dict(),
        "load_response": response,
    }
    if namespace.json:
        return document, "ok"
    return "\n".join(
        [
            f"Loaded: {result.entry.model_id}",
            f"Generation: {record.generation}",
            "Wrapper claim: verified",
            f"Splash additions: {' '.join(result.policy.argument_additions) or '(none)'}",
        ]
    ), "ok"


def _status_command(namespace: argparse.Namespace, context: CLIContext) -> tuple[Any, str]:
    try:
        client = context.client()
        discovery = client.models()
        document = {
            "endpoint": client.endpoint.to_dict(),
            "status": client.status(),
            "models": discovery["models"],
        }
        if namespace.model:
            matches = [row for row in discovery["models"] if row.get("id") == namespace.model]
            if not matches:
                raise CLIError("model_missing", f"exact model ID was not discovered: {namespace.model}", EXIT_USAGE)
            document["model"] = matches[0]
    except ClientError as exc:
        raise CLIError("server_unavailable", str(exc), EXIT_SERVER) from exc
    return document, "ok"


def _unload_command(namespace: argparse.Namespace, context: CLIContext) -> tuple[Any, str]:
    try:
        client = context.client()
        response = client.unload_model(namespace.model)
    except ClientError as exc:
        raise CLIError("unload_failed", str(exc), EXIT_SERVER) from exc
    try:
        for record in list_pending(context.state_root):
            if record.model_id == namespace.model:
                discard_pending(context.state_root, record)
    except StateError as exc:
        raise CLIError("state_cleanup_failed", str(exc), EXIT_STATE) from exc
    document = {"model_id": namespace.model, "state": "unload_requested", "response": response}
    return document, "ok"


def _doctor_command(_: argparse.Namespace, context: CLIContext) -> tuple[Any, str]:
    checks: dict[str, Any] = {}
    try:
        loaded = context.config(required=True)
        assert loaded is not None
        checks["config"] = {"state": "ok", "fingerprint": loaded.fingerprint}
    except CLIError as exc:
        checks["config"] = {"state": "error", "error": str(exc)}
    try:
        endpoint = context.client()
        endpoint.health()
        checks["omlx"] = {"state": "ok", **endpoint.endpoint.to_dict()}
    except ClientError as exc:
        checks["omlx"] = {"state": "offline", "error": str(exc)}
    checks["wrapper_activation"] = {
        "state": "not_verified",
        "reason": "Live activation is approval-gated and is not performed by doctor.",
    }
    document = {"schema_version": 1, "checks": checks}
    return document, "ok"


def _topic_text(_: CLIContext, topic: str) -> str:
    if topic in COMMAND_BY_NAME:
        return build_command_parser(
            topic, f"omlx-splash {topic}"
        ).format_help()
    aliases = {"overview": "README.md", "maintenance": "docs/maintenance.md"}
    path = aliases.get(topic, f"docs/{topic}.md")
    root = Path(__file__).resolve().parents[2]
    target = (root / path).resolve()
    try:
        target.relative_to(root)
        return target.read_text()
    except (ValueError, OSError) as exc:
        raise CLIError("help_topic_missing", f"offline help topic is unavailable: {topic}", EXIT_USAGE) from exc


def _dispatch(namespace: argparse.Namespace, context: CLIContext) -> tuple[Any, str]:
    if namespace.command in {"inspect"}:
        return _inspect_command(namespace, context)
    if namespace.command == "serve":
        return _serve_command(namespace, context)
    if namespace.command == "status":
        return _status_command(namespace, context)
    if namespace.command == "unload":
        return _unload_command(namespace, context)
    if namespace.command == "doctor":
        return _doctor_command(namespace, context)
    if namespace.command == "help":
        return _topic_text(context, namespace.topic), "ok"
    if namespace.command == "update":
        from .updates import run_update_check

        result = run_update_check(
            cache_dir=context.companion_home / "upstream",
            offline=namespace.offline,
            include_prereleases=namespace.include_prereleases,
        )
        return result, "ok"
    raise CLIError("unknown_command", f"unknown command: {namespace.command}", EXIT_USAGE)


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    namespace = parser.parse_args(list(argv) if argv is not None else None)
    context = CLIContext()
    try:
        value, _ = _dispatch(namespace, context)
        if namespace.command == "help":
            print(value)
        else:
            _emit(value, as_json=getattr(namespace, "json", False))
        return EXIT_OK
    except CLIError as exc:
        envelope = {"schema_version": 1, "state": "error", "code": exc.code, "message": str(exc)}
        if getattr(namespace, "json", False):
            print(json.dumps(envelope, indent=2, sort_keys=True))
        else:
            print(f"Splash Control: {exc}", file=sys.stderr)
        return exc.exit_code
    except (InspectionError, ConfigError, StateError, ClientError) as exc:
        envelope = {"schema_version": 1, "state": "error", "code": "operation_failed", "message": str(exc)}
        if getattr(namespace, "json", False):
            print(json.dumps(envelope, indent=2, sort_keys=True))
        else:
            print(f"Splash Control: {exc}", file=sys.stderr)
        return EXIT_GENERIC


if __name__ == "__main__":
    raise SystemExit(main())
