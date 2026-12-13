from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Mapping

PUBLIC_SETTINGS = ("external_engine", "active_profile_name", "qwen4_ple_ssd_offload",
                   "moe_expert_offload_enabled", "moe_expert_offload_resident_fraction")

MAX_SETTINGS_BYTES = 8 * 1024 * 1024


class CatalogError(ValueError):
    """Raised when an oMLX model catalog or settings record is invalid."""


@dataclass(frozen=True)
class ModelCatalogEntry:
    model_id: str
    model_path: Path
    display_name: str
    model_format: str | None
    config_model_type: str | None
    loaded: bool
    is_loading: bool
    settings: dict[str, Any]
    settings_source: str
    active_profile_name: str | None
    splash_eligibility: dict[str, str]

    def to_dict(self) -> dict[str, Any]:
        return {
            "model_id": self.model_id,
            "model_path": str(self.model_path),
            "display_name": self.display_name,
            "model_format": self.model_format,
            "config_model_type": self.config_model_type,
            "loaded": self.loaded,
            "is_loading": self.is_loading,
            "settings": {key: self.settings[key] for key in PUBLIC_SETTINGS if key in self.settings},
            "settings_source": self.settings_source,
            "active_profile_name": self.active_profile_name,
            "splash_eligibility": self.splash_eligibility,
        }


def is_virtual_model(row: Mapping[str, Any]) -> bool:
    return (row.get("virtual") is True or row.get("source_type") == "builtin"
            or str(row.get("model_path", "")).startswith("builtin://"))


def uses_splash_route(model_format: str | None, settings: Mapping[str, Any]) -> bool:
    engine = settings.get("external_engine")
    # oMLX routes GGUF to its default external engine (Splash) when unset.
    return engine == "splash" or (model_format == "gguf" and engine in (None, ""))


def library_metadata(row: Mapping[str, Any], eligibility: str) -> dict[str, str | None]:
    """Project the library format and architecture that oMLX discovered."""
    raw_format = row.get("model_format")
    format_name = raw_format.lower() if isinstance(raw_format, str) else None
    if format_name in {"mlx", "gguf"}:
        library_format = format_name.upper()
    elif eligibility == "eligible" and (
        format_name == "safetensors" or ("model_format" in row and raw_format is None)
    ):
        # oMLX uses an explicit null for its native checkpoint lane.
        library_format = "MLX"
    else:
        library_format = None

    raw_architecture = row.get("config_model_type")
    architecture = raw_architecture.replace("-", "_").lower() if isinstance(raw_architecture, str) else ""
    if not re.fullmatch(r"[a-z][a-z0-9_]*", architecture):
        architecture_name = None
    elif match := re.fullmatch(r"qwen(\d+)(?:_(\d+))?(?:_.*)?", architecture):
        major, minor = match.groups()
        architecture_name = f"Qwen{major}.{minor}" if minor else f"Qwen{major}"
    elif match := re.fullmatch(r"inkling(\d+)(?:_.*)?", architecture):
        architecture_name = f"Inkling {match[1]}"
    else:
        architecture_name = architecture.replace("_", " ").title()
    return {"library_format": library_format, "architecture": architecture_name}


def splash_eligibility(row: Mapping[str, Any]) -> dict[str, str]:
    """Project oMLX's compatibility verdict separately from engine assignment."""
    if is_virtual_model(row):
        return {"state": "ineligible", "reason": "Built-in utilities are not Splash targets."}

    engines = row.get("external_engines")
    options = [
        engine for engine in engines
        if isinstance(engine, dict) and engine.get("id") == "splash"
    ] if isinstance(engines, list) else []
    verdict = {"state": "unknown", "reason": "oMLX did not report Splash compatibility."}
    if len(options) == 1:
        splash = options[0]
        if splash.get("compatible") is True:
            return {"state": "eligible", "reason": "oMLX reports this checkpoint can use Splash."}
        if splash.get("compatible") is False:
            reason = splash.get("reason")
            reason = reason.strip() if isinstance(reason, str) else ""
            draft_repo = splash.get("draft_repo")
            if isinstance(draft_repo, str) and draft_repo.strip():
                return {
                    "state": "draft_required",
                    "reason": reason or "oMLX could not find the required DFlash2 draft.",
                    "draft_repo": draft_repo.strip(),
                }
            verdict = {
                "state": "ineligible",
                "reason": reason or "oMLX reports this model is not compatible with Splash.",
            }
    elif not options and isinstance(engines, list) and all(
        isinstance(engine, dict) and isinstance(engine.get("id"), str) for engine in engines
    ):
        verdict = {"state": "ineligible", "reason": "oMLX does not offer Splash for this model."}

    # oMLX can also badge a normal target referenced by another model as a helper.
    if row.get("is_helper") is True:
        return {"state": "helper", "reason": "oMLX identifies this checkpoint as a draft helper."}
    return verdict


def _read_json_object(path: Path) -> dict[str, Any]:
    try:
        size = path.stat().st_size
    except OSError as exc:
        raise CatalogError(f"could not stat catalog file: {path}") from exc
    if size > MAX_SETTINGS_BYTES:
        raise CatalogError(f"catalog file exceeds {MAX_SETTINGS_BYTES} bytes: {path}")
    try:
        value = json.loads(path.read_bytes())
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise CatalogError(f"could not parse catalog file: {path}") from exc
    if not isinstance(value, dict):
        raise CatalogError(f"catalog file must contain a JSON object: {path}")
    return value


def load_model_settings(path: str | Path) -> dict[str, Any]:
    document = _read_json_object(Path(path).expanduser())
    version = document.get("version")
    if type(version) is not int or version not in {3, 4} or not isinstance(document.get("models"), dict):
        raise CatalogError("model_settings.json must use schema version 3 or 4 with a models object")
    return document


def load_model_profiles(path: str | Path) -> dict[str, Any]:
    file = Path(path).expanduser()
    if not file.exists():
        return {"profiles": {}}
    document = _read_json_object(file)
    if not isinstance(document.get("profiles"), dict):
        raise CatalogError("model_profiles.json must contain a profiles object")
    return document


def resolve_file_settings(
    model_id: str,
    settings_document: Mapping[str, Any],
    profiles_document: Mapping[str, Any] | None = None,
) -> tuple[dict[str, Any], str, str | None]:
    models = settings_document.get("models")
    if not isinstance(models, Mapping) or model_id not in models:
        raise CatalogError(f"model is absent from verified oMLX settings: {model_id}")
    base = models[model_id]
    if not isinstance(base, Mapping):
        raise CatalogError(f"model settings must be an object: {model_id}")
    effective = dict(base)
    active_name = effective.get("active_profile_name")
    if active_name is None:
        return effective, "omlx_model", None
    if not isinstance(active_name, str) or not active_name:
        raise CatalogError(f"active profile name is invalid for model: {model_id}")
    if profiles_document is None:
        raise CatalogError(f"active profile data is required for model: {model_id}")
    profiles = profiles_document.get("profiles")
    if not isinstance(profiles, Mapping):
        raise CatalogError("model profile registry is invalid")
    model_profiles = profiles.get(model_id)
    if not isinstance(model_profiles, Mapping) or active_name not in model_profiles:
        raise CatalogError(f"active profile {active_name!r} is missing for model: {model_id}")
    profile = model_profiles[active_name]
    if not isinstance(profile, Mapping) or not isinstance(profile.get("settings"), Mapping):
        raise CatalogError(f"active profile {active_name!r} is malformed")
    # Pinned oMLX applies and sanitizes the overlay before persisting the model settings.
    # The profile record can change independently, so replaying it changes live policy.
    return effective, "omlx_profile", active_name


def _catalog_identity(row: Mapping[str, Any]) -> tuple[str, Path]:
    model_id = row.get("id")
    path_value = row.get("model_path")
    if not isinstance(model_id, str) or not model_id:
        raise CatalogError("oMLX discovery model row has no exact model ID")
    if not isinstance(path_value, str) or not path_value:
        raise CatalogError(f"oMLX discovery model has no path: {model_id}")
    # Do not require the directory to exist here: live discovery can list
    # stale rows (e.g. removed utility models). Existence is enforced when
    # a checkpoint is actually inspected, so one stale row must not fail
    # the entire catalog.
    return model_id, Path(path_value).expanduser().resolve()


def _catalog_settings(
    row: Mapping[str, Any],
    model_id: str,
    settings_document: Mapping[str, Any] | None,
    profiles_document: Mapping[str, Any] | None,
) -> tuple[dict[str, Any], str, str | None]:
    row_settings = row.get("settings")
    if isinstance(row_settings, Mapping):
        settings: dict[str, Any] = dict(row_settings)
        source = "omlx_discovery"
        active_name = settings.get("active_profile_name")
    elif settings_document is not None:
        try:
            settings, source, active_name = resolve_file_settings(
                model_id, settings_document, profiles_document
            )
        except CatalogError:
            # Discovery can list cache-only rows with no saved settings
            # (e.g. HF-cache draft models). Keep the row discoverable with
            # empty settings instead of failing the entire live catalog;
            # policy resolution then treats engine/settings as unknown.
            settings, source, active_name = {}, "omlx_unavailable", None
    else:
        settings, source, active_name = {}, "omlx_unavailable", None
    if active_name is not None and not isinstance(active_name, str):
        raise CatalogError(f"active profile name is invalid for model: {model_id}")
    return settings, source, active_name


def _catalog_entry(
    row: Mapping[str, Any],
    settings_document: Mapping[str, Any] | None,
    profiles_document: Mapping[str, Any] | None,
) -> ModelCatalogEntry:
    model_id, model_path = _catalog_identity(row)
    settings, source, active_name = _catalog_settings(
        row, model_id, settings_document, profiles_document
    )
    return ModelCatalogEntry(
        model_id=model_id,
        model_path=model_path,
        display_name=str(row.get("display_name") or model_id),
        model_format=(str(row["model_format"]) if row.get("model_format") is not None else None),
        config_model_type=(
            str(row["config_model_type"])
            if row.get("config_model_type") is not None
            else None
        ),
        loaded=bool(row.get("loaded", False)),
        is_loading=bool(row.get("is_loading", False)),
        settings=settings,
        settings_source=source,
        active_profile_name=active_name,
        splash_eligibility=splash_eligibility(row),
    )


def parse_catalog_document(
    document: Mapping[str, Any],
    *,
    settings_document: Mapping[str, Any] | None = None,
    profiles_document: Mapping[str, Any] | None = None,
) -> dict[str, ModelCatalogEntry]:
    rows = document.get("models")
    if not isinstance(rows, list):
        raise CatalogError("oMLX discovery document must contain a models list")
    catalog: dict[str, ModelCatalogEntry] = {}
    for row in rows:
        if not isinstance(row, Mapping):
            raise CatalogError("oMLX discovery model row must be an object")
        entry = _catalog_entry(row, settings_document, profiles_document)
        if entry.model_id in catalog:
            raise CatalogError(
                f"oMLX discovery contains duplicate model ID: {entry.model_id}"
            )
        catalog[entry.model_id] = entry
    return catalog


def splash_repo_id(model_id: str) -> str:
    slug = re.sub(r"[^A-Za-z0-9._]+", "-", model_id)
    slug = re.sub(r"\.{2,}", ".", slug).strip("-.")[:87].strip("-.")
    digest = hashlib.sha1(model_id.encode("utf-8")).hexdigest()[:8]
    return f"omlx/{slug or 'model'}-{digest}"


def verify_staged_model_argument(argument: str, model_id: str) -> None:
    expected = splash_repo_id(model_id)
    staged, separator, variant = argument.partition(":")
    if staged != expected:
        raise CatalogError(
            f"staged model identity {argument!r} does not match exact model ID {model_id!r}"
        )
    if separator and not variant:
        raise CatalogError("staged model variant is empty")
