from __future__ import annotations

import argparse
import json
import os
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Sequence

from .activation import _atomic_json
from .client import ClientError, OMLXClient, OMLXEndpoint
from .config import ConfigError, LoadedConfig, load_config
from .service import InspectionError, ModelInspection, inspect_model
from . import operations
from .catalog import CatalogError
from .metadata import MetadataError
from .resolver import ResolutionError
from .runtime_options import RUNTIME_CHOICES, model_runtime_options, runtime_arguments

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
        "Request a model load through oMLX with its checkpoint-bound saved policy.",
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
        self.endpoint_path = self.companion_home / "endpoint.json"
        self.state_root = self.companion_home / "runtime"
        self._use_configured_endpoint = False

    def configured_client(self, *, timeout: float = 10.0) -> OMLXClient:
        return OMLXClient.from_settings(
            self.omlx_home / "settings.json", timeout=timeout
        )

    def endpoint_override(self) -> OMLXEndpoint | None:
        if self.endpoint_path.is_symlink():
            raise ClientError("the companion endpoint override must not be a symlink")
        try:
            with self.endpoint_path.open("rb") as stream:
                raw = stream.read(1025)
        except FileNotFoundError:
            return None
        except OSError as exc:
            raise ClientError("the companion endpoint override could not be read") from exc
        try:
            value = json.loads(raw) if len(raw) <= 1024 else None
        except (UnicodeDecodeError, json.JSONDecodeError):
            value = None
        if not isinstance(value, dict) or value.keys() != {"host", "port"}:
            raise ClientError("the companion endpoint override is invalid; use the configured endpoint")
        return OMLXEndpoint.local_http(value["host"], value["port"])

    def client(self, *, timeout: float = 10.0) -> OMLXClient:
        override = None if self._use_configured_endpoint else self.endpoint_override()
        try:
            configured = self.configured_client(timeout=timeout)
        except ClientError:
            if override is None:
                raise
            configured = None
        if override is None or (configured and override.base_url == configured.endpoint.base_url):
            assert configured is not None
            return configured
        # An alternate loopback address can be a different process. Never send
        # the configured oMLX API key to an address that oMLX did not configure.
        return OMLXClient(override, timeout)

    def require_managed_connection(self) -> None:
        override = self.endpoint_override()
        if override is not None:
            configured = self.configured_client()
            if override.base_url != configured.endpoint.base_url:
                raise CLIError(
                    "endpoint_read_only",
                    "Lifecycle actions require the configured oMLX endpoint. Use the configured endpoint in Settings.",
                    EXIT_STATE,
                )
        # Lifecycle operations must keep targeting the configured installation,
        # even if a separate Settings process changes the override mid-command.
        self._use_configured_endpoint = True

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
        help="Resident routed-expert bytes: 5%%–95%%, a size such as 12G (binary GiB), auto, off, or inherit. Exactly 95%% streams. A fixed size above 95%% requests full residency.",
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
    for key, choices in RUNTIME_CHOICES.items():
        parser.add_argument(
            "--" + key.replace("_", "-"), choices=choices,
            help="Inherit oMLX by default; explicit values apply on the next Splash launch."
            if key != "activations"
            else "auto inherits oMLX; engine-auto lets Splash use INT8 where supported (never forces INT8).",
        )


def _configure_command(parser: argparse.ArgumentParser, name: str) -> None:
    if name == "serve":
        _add_model(parser)
        _add_policy(parser)
        parser.add_argument(
            "--dry-run", action="store_true", help="Resolve only; no state or load writes."
        )
        parser.add_argument("--reload", action="store_true", help="Explicitly unload an idle model before applying its saved policy.")
        parser.add_argument("--assign-splash", action="store_true",
                            help="Allow oMLX to save Splash as this model's engine if needed (may affect its active profile).")
        parser.add_argument(
            "--auto-activate",
            action="store_true",
            help="Back up settings, activate the wrapper, restart idle oMLX, and roll back on load failure.",
        )
        parser.add_argument(
            "--timeout",
            type=float,
            default=300.0,
            help="Maximum seconds to wait for the official oMLX load request.",
        )
    elif name in {"inspect", "unload"}:
        _add_model(parser)
        if name == "unload":
            parser.add_argument("--stop-active", action="store_true",
                                help="Allow oMLX to stop this model’s active requests before unloading it.")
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
    if name == "serve":
        parser.epilog = ("Preview memory overrides with --dry-run. Save policy for live loads with omlx-splash policy. "
                         "70% targets 70% of routed-expert bytes before store overhead. See omlx-splash help maintenance.")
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
    catalog = subparsers.add_parser("catalog", help="List models from oMLX or offline settings.")
    _add_json(catalog)
    connection = subparsers.add_parser("connection", help="Probe or override the companion's local oMLX address.")
    connection.add_argument("--host", help="Loopback address: 127.0.0.1, localhost, or ::1.")
    connection.add_argument("--port", type=int, help="Local HTTP port (1–65535); use with --host.")
    connection.add_argument("--reset", action="store_true", help="Remove the override and follow oMLX settings.")
    _add_json(connection)
    sampling = subparsers.add_parser(
        "sampling", help="Preview explicit sampling overrides for one exact model in live oMLX."
    )
    _add_model(sampling)
    _add_json(sampling)
    preferences = subparsers.add_parser("policy", help="Read or save a checkpoint-bound next-load policy.")
    _add_model(preferences)
    _add_policy(preferences)
    _add_json(preferences)
    edit = preferences.add_mutually_exclusive_group()
    edit.add_argument("--save", action="store_true", help="Save for the next load.")
    edit.add_argument("--reset", action="store_true", help="Remove the companion override.")
    preferences.add_argument("--approve-inheritance", action="store_true", help="Apply stored oMLX memory preferences including explicit off values.")
    preferences.add_argument("--expected-fingerprint", help="Companion configuration fingerprint from a policy read.")
    help_parser = subparsers.add_parser(
        "help", help="Show an offline documentation topic."
    )
    help_parser.add_argument("topic", nargs="?", default="overview")
    return parser


def extension_help_lines(program: str = "omlx", unavailable: frozenset[str] = frozenset()) -> tuple[str, ...]:
    lines = ["Splash Control extensions (companion, not upstream oMLX):"]
    for command in COMMANDS:
        name = f"omlx-splash {command.name}" if command.dispatcher_name in unavailable else command.dispatcher_name
        lines.append(f"  {name:<18} {command.summary}")
    lines.extend(
        [
            "",
            "Examples:",
            f"  {program} splash-serve --model MODEL_ID --dry-run" if "splash-serve" not in unavailable else "  omlx-splash serve --model MODEL_ID --dry-run",
            f"  {program} splash-doctor" if "splash-doctor" not in unavailable else "  omlx-splash doctor",
            "  omlx-splash help maintenance",
        ]
    )
    return tuple(lines)


def _runtime_overrides(namespace: argparse.Namespace) -> dict[str, str]:
    return {key: value for key in RUNTIME_CHOICES if (value := getattr(namespace, key, None)) is not None}


def _overrides(namespace: argparse.Namespace) -> dict[str, Any]:
    values: dict[str, Any] = {}
    if namespace.expert_memory != "inherit":
        values["expert_memory"] = namespace.expert_memory
    if namespace.ple != "inherit":
        values["ple"] = namespace.ple
    runtime = _runtime_overrides(namespace)
    if runtime:
        values["runtime"] = runtime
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
    flags, omissions = runtime_arguments(result.runtime_overrides)
    return "\n".join(
        [
            f"Model: {result.entry.model_id}",
            f"Catalog: {result.catalog_source}",
            f"Format: {metadata.format} ({metadata.architecture or 'unknown'})",
            f"MoE: {metadata.moe.state}; PLE: {metadata.ple.state}",
            f"Expert: {policy.expert.effective} from {policy.expert.source}",
            f"PLE: {policy.ple.effective} from {policy.ple.source}",
            f"Splash additions: {additions}",
            f"Splash runtime override flags: {' '.join(flags) or '(none)'}",
            *[f"Omit inherited flag: {flag}" for flag in omissions],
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


def _serve_command(namespace: argparse.Namespace, context: CLIContext) -> tuple[Any, str]:
    if namespace.dry_run:
        return _inspect_command(namespace, context)
    context.require_managed_connection()
    overrides = _overrides(namespace)
    if "runtime" in overrides:
        loaded = context.config(required=True)
        assert loaded is not None
        if (model_runtime_options(loaded.document, namespace.model, overrides["runtime"])
                != model_runtime_options(loaded.document, namespace.model)):
            raise CLIError(
                "runtime_requires_saved_policy",
                "oMLX cannot apply transient per-request Splash options; dry-run or save the policy first.",
                EXIT_STATE,
            )
    activation: dict[str, Any] | None = None
    if namespace.auto_activate:
        activation = operations.activate_for_load(
            context,
            namespace.model,
            namespace.timeout,
            assign_splash=namespace.assign_splash,
        )
    else:
        _require_live_wrapper(context)
    try:
        result = operations.checked_load(
            context, namespace.model, overrides, namespace.timeout,
            reload=namespace.reload, assign_splash=namespace.assign_splash,
        )
    except (ValueError, RuntimeError, OSError) as exc:
        if activation is not None and activation.get("changed"):
            try:
                operations.rollback_activation(context, activation, namespace.timeout)
            except (ValueError, RuntimeError, OSError) as rollback_error:
                raise CLIError("rollback_required",
                               f"{exc} The wrapper remains registered. Automatic rollback: {rollback_error}",
                               EXIT_STATE) from exc
        raise
    if activation is not None:
        result["activation"] = activation
    return result, "ok"


def _status_command(namespace: argparse.Namespace, context: CLIContext) -> tuple[Any, str]:
    try:
        client = context.client()
        discovery = client.models()
        document = {
            "endpoint": client.endpoint.to_dict(),
            "status": operations.public_server_status(client.status()),
            "models": [operations.public_row(row) for row in discovery["models"] if isinstance(row, dict)],
        }
        if namespace.model:
            matches = [row for row in document["models"] if row.get("id") == namespace.model]
            if not matches:
                raise CLIError("model_missing", f"exact model ID was not discovered: {namespace.model}", EXIT_USAGE)
            document["model"] = matches[0]
            document["last_launch"] = operations.receipt(context, namespace.model)
            try:
                activity = client.activity()
                document["memory_pressure"] = operations.public_pressure(activity.get("memory_pressure"))
                active = next((row for row in activity.get("models", []) if row.get("id") == namespace.model), {})
                document["activity"] = {key: active.get(key) for key in ("active_requests", "waiting_requests")}
            except ClientError:
                document["runtime_detail"] = "unavailable"
    except ClientError as exc:
        raise CLIError("server_unavailable", str(exc), EXIT_SERVER) from exc
    return document, "ok"


def _unload_command(namespace: argparse.Namespace, context: CLIContext) -> tuple[Any, str]:
    context.require_managed_connection()
    return operations.checked_unload(context, namespace.model, stop_active=namespace.stop_active), "ok"


def _connection_command(context: CLIContext, namespace: argparse.Namespace) -> dict[str, Any]:
    host, port = namespace.host, namespace.port
    if (host is None) != (port is None) or (namespace.reset and host is not None):
        raise CLIError("invalid_endpoint_options", "pass both --host and --port, or use --reset", EXIT_USAGE)
    if namespace.reset:
        context.endpoint_path.unlink(missing_ok=True)
    elif host is not None:
        override = OMLXEndpoint.local_http(host, port)
        context.companion_home.mkdir(parents=True, exist_ok=True, mode=0o700)
        _atomic_json(context.endpoint_path, {"host": host, "port": port})
    endpoint_path = getattr(context, "endpoint_path", None)
    override_present = bool(
        endpoint_path is not None
        and (endpoint_path.exists() or endpoint_path.is_symlink())
    )
    report: dict[str, Any] = {
        "schema_version": 1, "state": "unavailable", "endpoint": None,
        "configured_endpoint": None, "override": None,
        "override_present": override_present, "override_error": None,
        "lifecycle_allowed": False,
    }
    try:
        configured = context.configured_client(timeout=2.0)
        report["configured_endpoint"] = configured.endpoint.to_dict()
    except ClientError:
        configured = None
    try:
        override = context.endpoint_override()
        if override:
            address = override.to_dict()
            report["override"] = {"host": address["host"], "port": address["port"]}
            report["override_present"] = True
    except ClientError as exc:
        report["override_present"] = True
        report["override_error"] = str(exc)
        return report
    matches_configured = configured is not None and (
        override is None or override.base_url == configured.endpoint.base_url
    )
    report["lifecycle_allowed"] = matches_configured
    if matches_configured:
        client = configured
    elif override is not None:
        client = OMLXClient(override, timeout=2.0)
    else:
        return report
    assert client is not None
    try:
        health = client.health()
    except ClientError:
        health = None
    reachable = isinstance(health, dict) and health.get("status") == "healthy"
    report["state"] = "reachable" if reachable else "unreachable"
    report["endpoint"] = client.endpoint.to_dict()
    return report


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
    try:
        registered = operations.registration(context)
    except InspectionError:
        registered = None
    checks["wrapper_activation"] = {"configured_on_disk": registered, "current_server_verified": False}
    from .updates import installed_versions
    checks["installed_versions"] = installed_versions()
    from .dispatcher import official_cli_path
    from .contracts import verified_commands
    import shutil
    official = official_cli_path()
    checks["official_cli"] = {"path": str(official), "resolved_from_path": shutil.which("omlx"),
                              "registered_commands_verified": verified_commands(official) is not None}
    document = {"schema_version": 1, "checks": checks}
    return document, "ok"


def _topic_text(_: CLIContext, topic: str) -> str:
    if topic in COMMAND_BY_NAME:
        return build_command_parser(
            topic, f"omlx-splash {topic}"
        ).format_help()
    aliases = {"overview": "README.md", "maintenance": "docs/maintenance.md"}
    if topic not in {"overview", "maintenance", "user-guide", "developer-guide", "architecture", "contracts", "compatibility", "cli", "benchmark", "security", "rollback", "troubleshooting"}:
        raise CLIError("unknown_topic", "unknown offline help topic", EXIT_USAGE)
    path = aliases.get(topic, f"docs/{topic}.md")
    root = Path(__file__).resolve().parents[2]
    target = (root / path).resolve()
    try:
        target.relative_to(root)
        return target.read_text()
    except (ValueError, OSError) as exc:
        raise CLIError("help_topic_missing", f"offline help topic is unavailable: {topic}", EXIT_USAGE) from exc


def _dispatch(namespace: argparse.Namespace, context: CLIContext) -> tuple[Any, str]:
    if namespace.command == "catalog":
        return operations.catalog(context), "ok"
    if namespace.command == "connection":
        return _connection_command(context, namespace), "ok"
    if namespace.command == "sampling":
        return operations.sampling_preview(context, namespace.model), "ok"
    if namespace.command == "policy":
        if namespace.save or namespace.reset:
            result = operations.save_preferences(
                context,
                namespace.model,
                namespace.expert_memory,
                namespace.ple,
                namespace.approve_inheritance,
                namespace.expected_fingerprint,
                namespace.reset,
                _runtime_overrides(namespace),
            )
        else:
            loaded = context.config()
            result = {"model_id": namespace.model, "fingerprint": loaded.fingerprint if loaded else None,
                      "preferences": loaded.document.get("models", {}).get(namespace.model, {}) if loaded else {}}
        return result, "ok"
    if namespace.command == "inspect":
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
    except operations.LoadBlockedError as exc:
        if getattr(namespace, "json", False):
            _emit({"schema_version": 1, "state": "error", "code": "other_models_present",
                   "message": str(exc), "models": exc.models}, as_json=True)
        else:
            print(f"Splash Control: {exc}", file=sys.stderr)
        return EXIT_STATE
    except CLIError as exc:
        envelope = {"schema_version": 1, "state": "error", "code": exc.code, "message": str(exc)}
        if getattr(namespace, "json", False):
            print(json.dumps(envelope, indent=2, sort_keys=True))
        else:
            print(f"Splash Control: {exc}", file=sys.stderr)
        return exc.exit_code
    except (ValueError, RuntimeError, OSError) as exc:
        envelope = {"schema_version": 1, "state": "error", "code": "operation_failed", "message": str(exc)}
        if getattr(namespace, "json", False):
            print(json.dumps(envelope, indent=2, sort_keys=True))
        else:
            print(f"Splash Control: {exc}", file=sys.stderr)
        if isinstance(exc, ClientError):
            return EXIT_SERVER
        if isinstance(exc, ConfigError):
            return EXIT_CONFIG
        if isinstance(exc, (InspectionError, ResolutionError, MetadataError, CatalogError)):
            return EXIT_COMPATIBILITY
        return EXIT_STATE


if __name__ == "__main__":
    raise SystemExit(main())
