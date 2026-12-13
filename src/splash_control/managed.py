"""Resolve saved policies at actual child start, including supervisor restarts."""
from __future__ import annotations

import hashlib
import json
import os
import re
import tempfile
import time
from pathlib import Path

from .catalog import (
    CatalogError,
    load_model_profiles,
    load_model_settings,
    resolve_file_settings,
    splash_repo_id,
    uses_splash_route,
)
from .contracts import verify_engine
from .launcher import LaunchError, LaunchPlan, _validate_real_binary, plan_launch, require_flag_value
from .metadata import MetadataError, inspect_checkpoint, validate_checkpoint_provenance
from .resolver import resolve_policy
from .runtime_options import runtime_arguments, runtime_options, validate_runtime_architecture
from .service import _load_global_settings, _model_roots


def direct_plan(real: str, launcher: Path, arguments: tuple[str, ...]) -> LaunchPlan:
    binary = _validate_real_binary(real, launcher)
    return LaunchPlan((str(binary), *arguments), (), True)


def staged_checkpoint(hub: Path, staged: str, roots: list[Path]) -> Path:
    base, separator, variant = staged.partition(":")
    if separator and variant != "split":
        raise LaunchError("unknown staged variant")
    repo = hub / ("models--" + base.replace("/", "--"))
    with (repo / "refs/main").open("rb") as stream:
        revision = stream.read(42).strip().decode("ascii")
    if not re.fullmatch(r"[a-f0-9]{40}", revision):
        raise LaunchError("invalid staged checkpoint revision")
    snapshot = repo / "snapshots" / revision
    if not snapshot.resolve().is_relative_to(hub.resolve()):
        raise LaunchError("staged snapshot escapes the oMLX hub")
    config = snapshot / "config.json"
    if not config.is_symlink():
        raise LaunchError("staged config has no upstream source link")
    checkpoint = config.resolve(strict=True).parent
    try:
        validate_checkpoint_provenance(checkpoint, roots)
    except MetadataError as exc:
        raise LaunchError(str(exc)) from exc
    # oMLX stages the original relative shard links even when it also writes a flattened index.
    shards = list(checkpoint.rglob("*.safetensors")) + list(checkpoint.rglob("*.gguf"))
    if not shards:
        raise LaunchError("staged checkpoint has no source shards to verify")
    for shard in shards:
        if not (snapshot / shard.relative_to(checkpoint)).samefile(shard):
            raise LaunchError("staged shard identity differs from the source")
    return checkpoint


def receipt_path(runtime: Path, model: str) -> Path:
    return runtime / ("launch-" + hashlib.sha256(model.encode()).hexdigest() + ".json")


def write_receipt(runtime: Path, model: str, value: dict) -> None:
    runtime.mkdir(mode=0o700, parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=runtime)
    try:
        with os.fdopen(fd, "w") as stream:
            json.dump(value, stream)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(tmp, receipt_path(runtime, model))
    finally:
        Path(tmp).unlink(missing_ok=True)


def forwarded_int(arguments: tuple[str, ...], flag: str) -> int | None:
    if not any(token.split("=", 1)[0] == flag for token in arguments):
        return None
    value = require_flag_value(arguments, flag)
    if not value.isascii() or not value.isdecimal() or int(value) <= 0:
        raise LaunchError(f"unrecognized upstream value for {flag}")
    return int(value)


def saved_launch(launcher: Path, arguments: tuple[str, ...], document: dict, home: Path,
                 runtime: Path, hub: str | None) -> LaunchPlan:
    real = document["real_splash_path"]
    if arguments[:1] != ("serve",) or not document.get("enabled"):
        return direct_plan(real, launcher, arguments)
    models = document.get("models", {})
    if not models or not any(arg == "--model" or arg.startswith("--model=") for arg in arguments):
        return direct_plan(real, launcher, arguments)
    staged = require_flag_value(arguments[1:], "--model")
    ids = [model for model in models if splash_repo_id(model) == staged.partition(":")[0]]
    if not ids:
        return direct_plan(real, launcher, arguments)
    if len(ids) != 1 or not hub:
        raise LaunchError("managed model has ambiguous or missing staging information")
    model = ids[0]
    options = models[model]
    if not options:
        return direct_plan(real, launcher, arguments)
    if Path(hub).resolve() != (home / "splash/hub").resolve():
        raise LaunchError("Splash hub does not match the oMLX staging directory")
    settings_path = home / "settings.json"
    global_settings = _load_global_settings(settings_path)
    checkpoint = staged_checkpoint(Path(hub), staged, _model_roots(global_settings))
    metadata = inspect_checkpoint(checkpoint, model_id=model)
    if options.get("checkpoint_fingerprint") != metadata.fingerprint:
        raise LaunchError("checkpoint changed or was never bound; inspect and save the policy again")
    try:
        settings = load_model_settings(home / "model_settings.json")
    except CatalogError as exc:
        if not isinstance(exc.__cause__, FileNotFoundError):
            raise
        settings = {"models": {}}
    entry = {}
    if model in settings["models"]:
        entry, _, _ = resolve_file_settings(
            model, settings, load_model_profiles(home / "model_profiles.json")
        )
    if not uses_splash_route(metadata.format, entry):
        raise LaunchError("managed model no longer routes to Splash")
    verify_engine(Path(real))
    policy = resolve_policy(model_id=model, metadata=metadata, model_settings=entry,
                            companion_config=document, upstream_argv=arguments)
    if any(feature.arguments and feature.memory_fit == "unknown" for feature in (policy.expert, policy.ple)):
        raise LaunchError("full residency needs a verified memory-fit assessment")
    if any(feature.requested and feature.capability == "unknown" for feature in (policy.expert, policy.ple)):
        raise LaunchError("managed policy has an unverified capability")
    runtime_overrides = runtime_options(options.get("runtime"))
    validate_runtime_architecture(runtime_overrides, metadata.architecture)
    plan = plan_launch(launcher, arguments, real_splash_path=real, argument_additions=policy.argument_additions,
                       runtime_overrides=runtime_overrides)
    budget = forwarded_int(arguments, "--max-memory")
    draft = Path(require_flag_value(arguments, "--draft-model"))
    if policy.argument_additions:
        known_weight_bytes = metadata.tensor_bytes
        if policy.expert.resident_bytes is not None and "--expert-memory" in policy.argument_additions:
            known_weight_bytes -= (metadata.routed_expert_bytes or 0) - policy.expert.resident_bytes
        if "--ple-memory" in policy.argument_additions and policy.ple.effective == "auto":
            known_weight_bytes -= metadata.ple_table_bytes or 0
        # Only rule out clearly impossible requests. Splash's planner owns row cache,
        # expert slot overhead, scratch and KV, and reports actual fit after launch.
        if budget is not None and known_weight_bytes >= budget and policy.expert.effective != "auto":
            raise LaunchError("known checkpoint weights exceed the upstream budget")
        if not draft.is_absolute():
            raise LaunchError("upstream draft path is not absolute")
    flags, omissions = runtime_arguments(runtime_overrides)
    write_receipt(runtime, model, {"schema_version": 1, "phase": "before_exec", "recorded_at": time.time(),
            "checkpoint_fingerprint": metadata.fingerprint, "policy": list(plan.argument_additions),
            "runtime_overrides": runtime_overrides,
            "runtime_arguments": list(flags), "runtime_omissions": list(omissions),
            "forwarded_budget_bytes": budget, "pid": os.getpid()})
    return plan
