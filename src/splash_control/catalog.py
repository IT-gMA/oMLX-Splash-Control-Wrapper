from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Mapping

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

    def to_dict(self) -> dict[str, Any]:
        return {
            "model_id": self.model_id,
            "model_path": str(self.model_path),
            "display_name": self.display_name,
            "model_format": self.model_format,
            "config_model_type": self.config_model_type,
            "loaded": self.loaded,
            "is_loading": self.is_loading,
            "settings": dict(self.settings),
            "settings_source": self.settings_source,
            "active_profile_name": self.active_profile_name,
        }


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
    if document.get("version") != 3 or not isinstance(document.get("models"), dict):
        raise CatalogError("model_settings.json must use schema version 3 with a models object")
    return document


def load_model_profiles(path: str | Path) -> dict[str, Any]:
    document = _read_json_object(Path(path).expanduser())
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
    effective.update(profile["settings"])
    effective["active_profile_name"] = active_name
    return effective, "omlx_profile", active_name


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
        model_id = row.get("id")
        path_value = row.get("model_path")
        if not isinstance(model_id, str) or not model_id:
            raise CatalogError("oMLX discovery model row has no exact model ID")
        if model_id in catalog:
            raise CatalogError(f"oMLX discovery contains duplicate model ID: {model_id}")
        if not isinstance(path_value, str) or not path_value:
            raise CatalogError(f"oMLX discovery model has no path: {model_id}")
        model_path = Path(path_value).expanduser().resolve()
        if not model_path.is_dir():
            raise CatalogError(f"oMLX discovery model path does not exist: {model_id}")

        row_settings = row.get("settings")
        if isinstance(row_settings, Mapping):
            settings = dict(row_settings)
            source = "omlx_discovery"
            active_name = settings.get("active_profile_name")
        elif settings_document is not None:
            settings, source, active_name = resolve_file_settings(
                model_id, settings_document, profiles_document
            )
        else:
            settings = {}
            source = "omlx_unavailable"
            active_name = None
        if active_name is not None and not isinstance(active_name, str):
            raise CatalogError(f"active profile name is invalid for model: {model_id}")

        catalog[model_id] = ModelCatalogEntry(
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
        )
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
