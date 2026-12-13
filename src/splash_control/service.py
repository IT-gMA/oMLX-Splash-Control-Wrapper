from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Mapping, Sequence

from .catalog import (
    CatalogError,
    ModelCatalogEntry,
    load_model_profiles,
    load_model_settings,
    parse_catalog_document,
    resolve_file_settings,
    uses_splash_route,
)
from .client import ClientError, OMLXClient
from .metadata import (
    CheckpointMetadata,
    MetadataError,
    inspect_checkpoint,
    validate_checkpoint_provenance,
)
from .resolver import PolicyResolution, resolve_policy
from .runtime_options import QWEN4_ARCHITECTURES, model_runtime_options, runtime_arguments, validate_runtime_architecture

MAX_GLOBAL_SETTINGS_BYTES = 8 * 1024 * 1024


class InspectionError(RuntimeError):
    """Raised when a model cannot be resolved from exact local or live state."""


@dataclass(frozen=True)
class ModelInspection:
    entry: ModelCatalogEntry
    metadata: CheckpointMetadata
    policy: PolicyResolution
    catalog_source: str
    warnings: tuple[str, ...] = ()
    runtime_overrides: dict[str, str] = field(default_factory=dict)
    runtime_nvfp4_supported: bool = False

    def to_dict(self) -> dict[str, Any]:
        flags, omissions = runtime_arguments(self.runtime_overrides)
        return {
            "model": self.entry.to_dict(),
            "metadata": self.metadata.to_dict(),
            "policy": self.policy.to_dict(),
            "catalog_source": self.catalog_source,
            "warnings": list(self.warnings),
            "runtime_overrides": self.runtime_overrides,
            "runtime_arguments": list(flags),
            "runtime_omissions": list(omissions),
            "runtime_nvfp4_supported": self.runtime_nvfp4_supported,
        }


def _load_global_settings(path: Path) -> dict[str, Any]:
    try:
        raw = path.read_bytes()
    except OSError as exc:
        raise InspectionError(f"could not read oMLX settings: {path}") from exc
    if len(raw) > MAX_GLOBAL_SETTINGS_BYTES:
        raise InspectionError("oMLX settings file is too large")
    try:
        value = json.loads(raw)
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise InspectionError("oMLX settings file is not valid JSON") from exc
    if not isinstance(value, dict):
        raise InspectionError("oMLX settings file must contain an object")
    return value


def _model_roots(global_settings: Mapping[str, Any]) -> list[Path]:
    model = global_settings.get("model")
    if not isinstance(model, Mapping):
        return []
    values: list[Any] = []
    directories = model.get("model_dirs")
    if isinstance(directories, list):
        values.extend(directories)
    directory = model.get("model_dir")
    if directory is not None:
        values.append(directory)
    roots: list[Path] = []
    for value in values:
        if not isinstance(value, str) or not value:
            continue
        candidate = Path(value).expanduser().resolve()
        if candidate.is_dir() and candidate not in roots:
            roots.append(candidate)
    return roots


def _find_exact_model(model_id: str, roots: Sequence[Path]) -> Path:
    matches: set[Path] = set()
    for root in roots:
        for current, directories, files in os.walk(root):
            directories[:] = [name for name in directories if not name.startswith(".")]
            if Path(current).name == model_id and "config.json" in files:
                matches.add(Path(current).resolve())
    if not matches:
        raise InspectionError(f"exact model ID is absent from verified model roots: {model_id}")
    if len(matches) != 1:
        raise InspectionError(f"exact model ID is ambiguous across model roots: {model_id}")
    return next(iter(matches))


def _offline_catalog(
    model_id: str,
    global_settings: Mapping[str, Any],
    settings_document: Mapping[str, Any],
    profiles_document: Mapping[str, Any],
) -> dict[str, ModelCatalogEntry]:
    model_path = _find_exact_model(model_id, _model_roots(global_settings))
    settings, _, active = resolve_file_settings(
        model_id, settings_document, profiles_document
    )
    row = {
        "id": model_id,
        "model_path": str(model_path),
        "display_name": model_id,
        "settings": settings,
    }
    row["settings"]["active_profile_name"] = active
    return parse_catalog_document({"models": [row]})


def inspect_model(
    model_id: str,
    *,
    home: str | Path | None = None,
    client: OMLXClient | None = None,
    companion_config: Mapping[str, Any] | None = None,
    overrides: Mapping[str, Any] | None = None,
    upstream_argv: Sequence[str] = (),
    require_live_discovery: bool = False,
) -> ModelInspection:
    """Resolve one exact model without launching a process or writing state."""
    omlx_home = Path(home).expanduser() if home is not None else Path.home() / ".omlx"
    settings_path = omlx_home / "model_settings.json"
    settings_document = load_model_settings(settings_path) if settings_path.exists() else {"models": {}}
    profiles_document = load_model_profiles(omlx_home / "model_profiles.json")
    global_settings = _load_global_settings(omlx_home / "settings.json")
    warnings: list[str] = []
    catalog_source = "offline_files"
    try:
        if client is None:
            raise ClientError("live oMLX discovery was not requested")
        discovery = client.models()
        catalog = parse_catalog_document(
            discovery,
            settings_document=settings_document,
            profiles_document=profiles_document,
        )
        catalog_source = "omlx_discovery"
    except (ClientError, CatalogError) as exc:
        if require_live_discovery:
            raise InspectionError(f"live model discovery failed: {exc}") from exc
        warnings.append(f"Live oMLX discovery unavailable; used exact local settings ({exc}).")
        try:
            catalog = _offline_catalog(
                model_id, global_settings, settings_document, profiles_document
            )
        except (CatalogError, InspectionError) as local_exc:
            raise InspectionError(str(local_exc)) from local_exc

    if model_id not in catalog:
        raise InspectionError(f"exact model ID was not discovered: {model_id}")
    entry = catalog[model_id]
    try:
        validate_checkpoint_provenance(entry.model_path, _model_roots(global_settings))
    except MetadataError as exc:
        raise InspectionError(str(exc)) from exc
    metadata = inspect_checkpoint(entry.model_path, model_id=model_id)
    model_settings = entry.settings
    if entry.splash_eligibility["state"] == "eligible":
        # Preview a Splash launch without claiming or changing the saved route.
        model_settings = {**model_settings, "external_engine": "splash"}
        models = (companion_config or {}).get("models", {})
        if model_id not in models and not overrides:
            companion_config = {"models": {model_id: {"checkpoint_fingerprint": metadata.fingerprint}}}
    runtime = model_runtime_options(companion_config or {}, model_id, (overrides or {}).get("runtime"))
    splash_route = uses_splash_route(metadata.format, model_settings)
    if runtime and not splash_route:
        raise InspectionError("runtime overrides require an eligible Splash model")
    validate_runtime_architecture(runtime, metadata.architecture)
    policy = resolve_policy(
        model_id=model_id,
        metadata=metadata,
        model_settings=model_settings,
        companion_config=companion_config,
        overrides=overrides,
        global_settings=global_settings.get("integrations")
        if isinstance(global_settings.get("integrations"), Mapping)
        else None,
        upstream_argv=upstream_argv,
    )
    return ModelInspection(
        entry=entry,
        metadata=metadata,
        policy=policy,
        catalog_source=catalog_source,
        warnings=tuple(warnings),
        runtime_overrides=runtime,
        runtime_nvfp4_supported=splash_route and metadata.architecture in QWEN4_ARCHITECTURES,
    )
