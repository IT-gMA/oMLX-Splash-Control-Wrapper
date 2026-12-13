"""Public projections and lifecycle operations shared by the CLI and native app."""
from __future__ import annotations

import json
import math
import os
import time
from contextlib import contextmanager
from fcntl import flock, LOCK_EX, LOCK_NB
from pathlib import Path

from .catalog import is_virtual_model, library_metadata, load_model_settings, splash_eligibility, uses_splash_route
from .client import ClientError
from .activation import activate_for_load as activate_runtime, rollback_activation
from .config import save_config
from .contracts import verify_engine
from .managed import receipt_path
from .resolver import resolve_policy
from .runtime_options import model_runtime_options
from .service import _load_global_settings, inspect_model


def public_row(row: dict) -> dict:
    allowed = ("id", "display_name", "loaded", "is_loading", "model_format", "config_model_type", "actual_size")
    settings = row.get("settings")
    if not isinstance(settings, dict):
        settings = {}
    eligibility = splash_eligibility(row)
    return {**{key: row[key] for key in allowed if key in row},
            **library_metadata(row, eligibility["state"]),
            "virtual": is_virtual_model(row),
            "splash_eligibility": eligibility,
            "settings": {"external_engine": settings.get("external_engine")}}


def sampling_preview(context, model_id: str) -> dict:
    """Show only explicit oMLX per-model sampling settings, never mutate them."""
    rows = context.client().models()["models"]
    matches = [row for row in rows if isinstance(row, dict) and row.get("id") == model_id]
    if len(matches) != 1 or is_virtual_model(matches[0]):
        raise ValueError(f"exact model ID is not uniquely available for sampling preview: {model_id}")
    settings = matches[0].get("settings")
    sampling = {}
    if isinstance(settings, dict):
        for key in ("temperature", "top_p", "top_k", "min_p", "repetition_penalty",
                    "presence_penalty", "max_tokens"):
            value = settings.get(key)
            if type(value) is int or (type(value) is float and math.isfinite(value)):
                sampling[key] = value
        if type(settings.get("force_sampling")) is bool:
            sampling["force_sampling"] = settings["force_sampling"]
    return {"schema_version": 1, "model_id": model_id, "sampling": sampling}


def public_server_status(status) -> dict:
    allowed = ("status", "version", "uptime_seconds", "models_loaded", "models_loading", "active_requests",
               "waiting_requests", "model_memory_used", "model_memory_max", "avg_prefill_tps", "avg_generation_tps")
    return {key: status.get(key) for key in allowed} if isinstance(status, dict) else {}


def public_pressure(pressure) -> dict:
    allowed = ("pressure_level", "current_bytes", "soft_bytes", "hard_bytes")
    return {key: pressure.get(key) for key in allowed} if isinstance(pressure, dict) else {}


class LoadBlockedError(ValueError):
    """Another inference model must be unloaded before starting a load."""

    def __init__(self, models: list[dict]):
        self.models = models
        names = ", ".join(row["id"] for row in models)
        super().__init__(f"oMLX has another model loaded or loading: {names}. Unload it before retrying.")


def assert_no_other_models(client, target: str) -> None:
    blockers = [
        public_row(row) for row in client.models()["models"]
        if isinstance(row, dict) and isinstance(row.get("id"), str)
        and row["id"] != target and not is_virtual_model(row)
        and (row.get("loaded") is True or row.get("is_loading") is True)
    ]
    if blockers:
        raise LoadBlockedError(blockers)


def catalog(context) -> dict:
    try:
        rows = context.client().models()["models"]
        models = [public_row(row) for row in rows if isinstance(row, dict) and isinstance(row.get("id"), str)]
        return {"schema_version": 1, "source": "omlx_discovery", "models": models}
    except ClientError:
        rows = load_model_settings(context.omlx_home / "model_settings.json")["models"]
        return {"schema_version": 1, "source": "offline_settings", "models": [
            public_row({"id": key, "display_name": key, "loaded": None, "settings": value})
            for key, value in rows.items() if isinstance(value, dict)]}


def registration(context) -> bool:
    global_config = _load_global_settings(context.omlx_home / "settings.json")
    configured = global_config.get("integrations", {}).get("splash_path")
    launcher = context.companion_home / "launcher"
    return isinstance(configured, str) and launcher.is_file() and Path(configured).is_file() and launcher.samefile(configured)


def _require_eligible(verdict):
    if verdict["state"] != "eligible":
        raise ValueError(f"Splash eligibility is not confirmed: {verdict['reason']}")


def _load_target(context, client, model, loaded, assign_splash):
    result = inspect_model(model, home=context.omlx_home, client=client,
                           companion_config=loaded.document, require_live_discovery=True)
    _require_eligible(result.entry.splash_eligibility)
    if not uses_splash_route(result.entry.model_format, result.entry.settings) and not assign_splash:
        raise ValueError("the model needs a saved Splash assignment; confirm with --assign-splash")
    selected = loaded.document.get("models", {}).get(model)
    if selected is not None and selected.get("checkpoint_fingerprint") != result.metadata.fingerprint:
        raise ValueError("checkpoint changed or was never bound; inspect and save the policy again")
    if result.entry.is_loading:
        raise ValueError("oMLX is already loading this model")
    if any(f.arguments and f.memory_fit == "unknown" for f in (result.policy.expert, result.policy.ple)):
        raise ValueError("fully resident policy requires a verified fit")
    return result


def activate_for_load(context, model, timeout, *, assign_splash=False):
    loaded = context.config(required=True)
    if not loaded.document.get("enabled"):
        raise ValueError("the companion is disabled")
    verify_engine(Path(loaded.document["real_splash_path"]))
    client = context.client(timeout=timeout)
    with lifecycle_lock(context):
        assert_no_other_models(client, model)
        _load_target(context, client, model, loaded, assign_splash)
        return activate_runtime(context, model, timeout)


def receipt(context, model):
    path = receipt_path(context.state_root, model)
    if not path.is_file():
        return None
    if path.stat().st_size > 32_768:
        raise ValueError("launch observation exceeds limit")
    value = json.loads(path.read_bytes())
    allowed = ("phase", "recorded_at", "checkpoint_fingerprint", "policy", "runtime_overrides",
               "runtime_arguments", "runtime_omissions",
               "forwarded_budget_bytes", "pid")
    return {key: value.get(key) for key in allowed}


def assert_idle(client):
    status = client.activity()
    if any(row.get("is_loading") is True for row in status.get("models", []) if isinstance(row, dict)):
        raise ValueError("oMLX is already loading a model")
    for key in ("total_active_requests", "total_waiting_requests"):
        if type(status.get(key)) is not int or status[key] != 0:
            raise ValueError("oMLX has active or queued work, or activity is unknown")
    pressure = status.get("memory_pressure") or {}
    if pressure.get("enabled") and pressure.get("pressure_level") not in ("ok", "normal"):
        raise ValueError("oMLX reports memory pressure")


@contextmanager
def lifecycle_lock(context):
    context.state_root.mkdir(mode=0o700, parents=True, exist_ok=True)
    path = context.state_root / "model-lifecycle.lock"
    fd = os.open(path, os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
    try:
        try:
            flock(fd, LOCK_EX | LOCK_NB)
        except BlockingIOError as exc:
            raise ValueError("another companion load or unload is in progress") from exc
        yield
    finally:
        os.close(fd)


def checked_load(context, model, overrides, timeout, *, reload=False, assign_splash=False):
    if not math.isfinite(timeout) or not 0 < timeout <= 1800:
        raise ValueError("timeout must be positive and at most 1800 seconds")
    loaded = context.config(required=True)
    if not loaded.document.get("enabled") or not registration(context):
        raise ValueError("enable and register the installed wrapper before a live load")
    verify_engine(Path(loaded.document["real_splash_path"]))
    client = context.client(timeout=timeout)
    with lifecycle_lock(context):
        assert_no_other_models(client, model)
        result = _load_target(context, client, model, loaded, assign_splash)
        needs_assignment = not uses_splash_route(result.entry.model_format, result.entry.settings)
        runtime = model_runtime_options(loaded.document, model)
        if overrides:
            requested = resolve_policy(model_id=model, metadata=result.metadata,
                                       model_settings={**result.entry.settings, "external_engine": "splash"},
                                       companion_config=loaded.document, overrides=overrides)
            if (requested.argument_additions != result.policy.argument_additions
                    or model_runtime_options(loaded.document, model, overrides.get("runtime")) != runtime):
                raise ValueError("this oMLX load API cannot bind a transient override to one child; dry-run or save the policy first")
        if result.entry.loaded and not reload:
            if needs_assignment:
                raise ValueError("unload the model before changing its oMLX engine")
            return {"state": "already_loaded", "model_id": model, "policy_verified": False}
        assert_idle(client)
        if result.entry.loaded and reload:
            _request_unload(client, model)
            rows = [r for r in client.models()["models"] if r.get("id") == model]
            if len(rows) != 1 or rows[0].get("loaded") is not False or rows[0].get("is_loading") is not False:
                raise ValueError("unload is pending; no replacement load was requested")
            assert_idle(client)
        assert_no_other_models(client, model)
        choices = loaded.document.setdefault("models", {})
        if model not in choices:
            choices[model] = {"checkpoint_fingerprint": result.metadata.fingerprint}
            loaded = save_config(context.config_path, loaded.document, expected_fingerprint=loaded.fingerprint)
        if needs_assignment:
            client.assign_splash(model)
            assigned = _load_target(context, client, model, loaded, False)
            if assigned.entry.loaded or assigned.policy.argument_additions != result.policy.argument_additions:
                raise ValueError("model loading state or Splash policy changed after assignment; inspect and retry")
        started = time.time()
        try:
            client.load_model(model)
        except ClientError as exc:
            detail = exc.detail or str(exc)
            if (
                exc.status == 409
                and "unavailable after a previous load failure" in detail
            ):
                assert_idle(client)
                client.reload_models()
                assert_no_other_models(client, model)
                refreshed = _load_target(context, client, model, loaded, False)
                if refreshed.policy.argument_additions != result.policy.argument_additions:
                    raise ValueError("Splash policy changed during refresh; inspect and retry") from exc
                client.load_model(model)
            else:
                raise
        event = receipt(context, model)
        actual = [r for r in client.models()["models"] if r.get("id") == model and r.get("loaded") is True]
        if (not actual or not event or event["checkpoint_fingerprint"] != result.metadata.fingerprint
                or not isinstance(event["recorded_at"], (int, float)) or event["recorded_at"] < started
                or event["policy"] != list(result.policy.argument_additions)
                or (event.get("runtime_overrides") or {}) != runtime):
            raise ValueError("load returned without fresh wrapper and catalog evidence; inspect the dashboard")
        return {"schema_version": 1, "state": "loaded", "model_id": model, "launch": event,
                "requested_arguments": list(result.policy.argument_additions),
                "runtime_overrides": runtime,
                "runtime_residency_verified": False}


def _request_unload(client, model):
    result = client.unload_model(model)
    if isinstance(result, dict) and result.get("status") == "unloading":
        raise ValueError("oMLX queued the unload after activity changed; check the dashboard")


def checked_unload(context, model, *, stop_active=False):
    client = context.client()
    with lifecycle_lock(context):
        rows = [r for r in client.models()["models"] if r.get("id") == model]
        if len(rows) != 1 or is_virtual_model(rows[0]) or rows[0].get("is_loading") or type(rows[0].get("loaded")) is not bool:
            raise ValueError("this model cannot be unloaded while its state is unavailable or loading")
        if not rows[0]["loaded"]:
            return {"state": "already_unloaded", "model_id": model}
        if not stop_active:
            assert_idle(client)
        # The exact admin route owns request cancellation and deferred teardown.
        client.unload_model(model)
        deadline = time.monotonic() + 5
        while True:
            rows = [r for r in client.models()["models"] if r.get("id") == model]
            if len(rows) == 1 and rows[0].get("loaded") is False and rows[0].get("is_loading") is False:
                return {"state": "unloaded", "model_id": model}
            if time.monotonic() >= deadline:
                return {"state": "unload_requested", "model_id": model}
            time.sleep(0.25)


def save_preferences(
    context,
    model,
    expert,
    ple,
    inherit,
    fingerprint,
    reset,
    runtime_overrides=None,
):
    loaded = context.config(required=True)
    if loaded.fingerprint != fingerprint:
        raise ValueError("companion settings have changed; refresh before saving")
    choices = loaded.document.setdefault("models", {})
    if reset:
        choices.pop(model, None)
    else:
        runtime = model_runtime_options(loaded.document, model, runtime_overrides)
        proposed = {
            "expert_memory": expert,
            "ple": ple,
            "inherit_approved": inherit,
        }
        if runtime:
            proposed["runtime"] = runtime
        choices[model] = proposed
        result = inspect_model(model, home=context.omlx_home, client=context.client(),
                               companion_config=loaded.document, require_live_discovery=True)
        _require_eligible(result.entry.splash_eligibility)
        if expert != "inherit" and result.metadata.moe.state == "unknown":
            raise ValueError("expert policy is unavailable for this checkpoint")
        if ple != "inherit" and result.metadata.ple.state == "unknown":
            raise ValueError("PLE policy is unavailable for this checkpoint")
        proposed["checkpoint_fingerprint"] = result.metadata.fingerprint
    updated = save_config(context.config_path, loaded.document, expected_fingerprint=fingerprint)
    return {"schema_version": 1, "state": "saved_for_next_load", "fingerprint": updated.fingerprint}
