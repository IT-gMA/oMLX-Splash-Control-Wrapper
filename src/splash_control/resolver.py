from __future__ import annotations

import re
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from typing import Any, Mapping, Sequence

from .catalog import uses_splash_route
from .metadata import CheckpointMetadata

_PERCENT = re.compile(r"^(\d+(?:\.\d+)?)%$")
_SIZE = re.compile(r"^(\d+(?:\.\d+)?)(GiB|GB|MiB|MB|KiB|KB|TiB|TB|G|M|K|T|B)?$", re.IGNORECASE)
_FACTORS = {
    "K": 1024,
    "KB": 1000,
    "KIB": 1024,
    "M": 1024**2,
    "MB": 1000**2,
    "MIB": 1024**2,
    "G": 1024**3,
    "GB": 1000**3,
    "GIB": 1024**3,
    "T": 1024**4,
    "TB": 1000**4,
    "TIB": 1024**4,
    "B": 1,
}
_MISSING = object()


class ResolutionError(ValueError):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code


@dataclass(frozen=True)
class FeatureResolution:
    capability: str
    requested: str | None
    effective: str
    source: str
    arguments: tuple[str, ...] = ()
    resident_bytes: int | None = None
    nonresident_bytes: int | None = None
    resident_percent: str | None = None
    resident_fraction_basis_points: int | None = None
    memory_fit: str = "not_applicable"
    warnings: tuple[str, ...] = ()
    reason_codes: tuple[str, ...] = ()

    def to_dict(self) -> dict[str, Any]:
        return {
            "capability": self.capability,
            "requested": self.requested,
            "effective": self.effective,
            "source": self.source,
            "arguments": list(self.arguments),
            "resident_bytes": self.resident_bytes,
            "nonresident_bytes": self.nonresident_bytes,
            "resident_percent": self.resident_percent,
            "resident_fraction_basis_points": self.resident_fraction_basis_points,
            "memory_fit": self.memory_fit,
            "warnings": list(self.warnings),
            "reason_codes": list(self.reason_codes),
        }


@dataclass(frozen=True)
class PolicyResolution:
    model_id: str
    checkpoint_fingerprint: str
    model_format: str
    expert: FeatureResolution
    ple: FeatureResolution
    argument_additions: tuple[str, ...]
    warnings: tuple[str, ...]
    reason_codes: tuple[str, ...]
    compatibility_state: str = "resolved"
    schema_version: int = 1

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": self.schema_version,
            "model_id": self.model_id,
            "checkpoint_fingerprint": self.checkpoint_fingerprint,
            "model_format": self.model_format,
            "expert": self.expert.to_dict(),
            "ple": self.ple.to_dict(),
            "argument_additions": list(self.argument_additions),
            "warnings": list(self.warnings),
            "reason_codes": list(self.reason_codes),
            "compatibility_state": self.compatibility_state,
        }


def parse_residency(value: str) -> tuple[str, int | Decimal]:
    """Parse a Splash residency policy without floating-point arithmetic."""
    text = value.strip()
    lowered = text.lower()
    if lowered in {"inherit", "auto", "off"}:
        return lowered, 0

    percent_match = _PERCENT.fullmatch(text)
    if percent_match:
        percent = Decimal(percent_match.group(1))
        if not Decimal(5) <= percent <= Decimal(95):
            raise ValueError("resident percentage must be between 5% and 95%")
        return "percent", int(percent) if percent == percent.to_integral() else percent

    size_match = _SIZE.fullmatch(text)
    if not size_match:
        raise ValueError(f"invalid residency value: {value!r}")
    try:
        amount = Decimal(size_match.group(1))
    except InvalidOperation as exc:
        raise ValueError(f"invalid residency value: {value!r}") from exc
    if amount <= 0:
        raise ValueError("resident memory must be greater than zero")
    unit = (size_match.group(2) or "B").upper()
    return "bytes", int(amount * _FACTORS[unit])


def resolve_expert_memory(requested_bytes: int, expert_bytes: int) -> tuple[str, int | None]:
    """Resolve fixed routed-expert residency; only strictly over 95% is full resident."""
    if requested_bytes <= 0:
        raise ValueError("requested resident memory must be greater than zero")
    if expert_bytes <= 0:
        raise ValueError("routed-expert byte count must be greater than zero")
    if requested_bytes * 100 > expert_bytes * 95:
        return "off", None
    return "stream", requested_bytes


def _find_upstream_value(argv: Sequence[str], flag: str, field: str) -> str | None:
    values: list[str] = []
    index = 0
    while index < len(argv):
        token = argv[index]
        if token == flag:
            if index + 1 >= len(argv):
                raise ResolutionError(f"{field}_upstream_missing_value", f"{flag} has no value")
            values.append(argv[index + 1])
            index += 2
            continue
        if token.startswith(flag + "="):
            values.append(token.split("=", 1)[1])
        index += 1
    if len(values) > 1:
        raise ResolutionError(f"{field}_upstream_duplicate", f"upstream argv repeats {flag}")
    return values[0] if values else None


def _percent_text(value: Decimal | int) -> str:
    decimal = Decimal(value)
    return format(decimal.normalize(), "f")


def _ordered_unique(items: Sequence[str]) -> tuple[str, ...]:
    return tuple(dict.fromkeys(items))


def _config_parts(companion_config: Mapping[str, Any] | None) -> tuple[Mapping[str, Any], Mapping[str, Any]]:
    if companion_config is None:
        return {}, {}
    schema_version = companion_config.get("schema_version", 1)
    if schema_version != 1:
        raise ResolutionError("companion_schema_unsupported", f"unsupported companion schema {schema_version}")
    defaults = companion_config.get("defaults", {})
    models = companion_config.get("models", {})
    if not isinstance(defaults, Mapping) or not isinstance(models, Mapping):
        raise ResolutionError("companion_config_invalid", "companion defaults/models must be JSON objects")
    return defaults, models


def _selected_policy(
    overrides: Mapping[str, Any],
    model_config: Mapping[str, Any],
    defaults: Mapping[str, Any],
    key: str,
) -> tuple[Any, str | None]:
    if key in overrides and overrides[key] not in (None, "inherit"):
        return overrides[key], "session_override"
    if key in model_config and model_config[key] not in (None, "inherit"):
        return model_config[key], "companion_model"
    if key in defaults and defaults[key] not in (None, "inherit"):
        return defaults[key], "companion_default"
    return _MISSING, None


def _not_applicable_feature(capability: str, reason: str, code: str) -> FeatureResolution:
    return FeatureResolution(
        capability=capability,
        requested=None,
        effective="not_applicable",
        source="capability",
        warnings=(reason,),
        reason_codes=(code,),
    )


def _upstream_ple_resolution(
    metadata: CheckpointMetadata,
    selected: Any,
    upstream_value: str,
    explicit: bool,
) -> FeatureResolution:
    if explicit:
        candidate = "auto" if selected in (True, "on", "auto") else "off"
        if candidate != upstream_value:
            raise ResolutionError(
                "ple_upstream_conflict",
                "explicit PLE policy conflicts with upstream argv",
            )
    fully_resident = upstream_value == "off"
    return FeatureResolution(
        capability=metadata.ple.state,
        requested=upstream_value,
        effective=upstream_value,
        source="upstream_argv",
        resident_bytes=metadata.ple_table_bytes if fully_resident else None,
        nonresident_bytes=0 if fully_resident else None,
        memory_fit="unknown" if fully_resident else "managed",
    )


def _inherited_ple_request(
    capability: str,
    model_settings: Mapping[str, Any],
    companion_model: Mapping[str, Any],
) -> tuple[str, str] | FeatureResolution:
    inherited = model_settings.get("qwen4_ple_ssd_offload", _MISSING)
    if inherited is _MISSING:
        return "on", "omlx_model"
    if inherited is True:
        return "on", "omlx_model"
    if inherited is not True and inherited is not False:
        raise ResolutionError("ple_setting_invalid", "qwen4_ple_ssd_offload must be bool")
    if companion_model.get("inherit_approved") is True:
        return "off", "omlx_model"
    return FeatureResolution(
        capability=capability,
        requested="off",
        effective="upstream_default",
        source="migration_guard",
        warnings=("Inherited false PLE setting was not activated without per-model approval.",),
        reason_codes=("migration_opt_in_required_ple",),
    )


def _normalize_ple_request(requested: Any) -> str:
    if isinstance(requested, bool):
        requested = "on" if requested else "off"
    if not isinstance(requested, str) or requested.lower() not in {"on", "auto", "off"}:
        raise ResolutionError("ple_policy_invalid", f"invalid PLE policy: {requested!r}")
    return requested.lower()


def _resolve_ple_feature(
    metadata: CheckpointMetadata,
    model_settings: Mapping[str, Any],
    companion_model: Mapping[str, Any],
    selected: Any,
    selected_source: str | None,
    upstream_value: str | None,
    explicit: bool,
) -> FeatureResolution:
    capability = metadata.ple.state
    if upstream_value is not None:
        return _upstream_ple_resolution(metadata, selected, upstream_value, explicit)

    if capability == "unsupported":
        return _not_applicable_feature(
            capability,
            "PLE policy is not applicable to this confirmed checkpoint.",
            "ple_not_applicable",
        )

    request: tuple[Any, str] | FeatureResolution
    if selected is _MISSING:
        request = _inherited_ple_request(capability, model_settings, companion_model)
        if isinstance(request, FeatureResolution):
            return request
    else:
        request = selected, selected_source or "companion"
    requested = _normalize_ple_request(request[0])
    source = request[1]
    if capability == "unknown":
        if explicit:
            raise ResolutionError(
                "ple_capability_unknown", "PLE capability is unknown for this checkpoint"
            )
        return FeatureResolution(
            capability=capability,
            requested=requested,
            effective="unknown",
            source=source,
            warnings=("PLE capability could not be verified; no flag was added.",),
            reason_codes=("ple_capability_unknown",),
        )

    effective = "auto" if requested in {"on", "auto"} else "off"
    fully_resident = effective == "off"
    return FeatureResolution(
        capability=capability,
        requested=requested,
        effective=effective,
        source=source,
        arguments=("--ple-memory", effective),
        resident_bytes=metadata.ple_table_bytes if fully_resident else None,
        nonresident_bytes=0 if fully_resident else None,
        memory_fit="unknown" if fully_resident else "managed",
    )


def _resolve_expert_request(
    requested: str,
    expert_bytes: int,
) -> tuple[str, int | None, int | None, str | None, int | None, str]:
    kind, parsed = parse_residency(requested)
    if kind == "auto":
        return "auto", None, None, None, None, "auto"
    if kind == "off":
        return "off", expert_bytes, 0, "100", 10000, "off"
    if kind == "percent":
        percent = Decimal(parsed)
        resident = int(Decimal(expert_bytes) * percent / Decimal(100))
        return (
            "stream",
            resident,
            expert_bytes - resident,
            _percent_text(percent),
            int(percent * 100),
            str(resident),
        )
    resident = int(parsed)
    effective, _ = resolve_expert_memory(resident, expert_bytes)
    if effective == "off":
        return "off", expert_bytes, 0, "100", 10000, "off"
    basis_points = resident * 10000 // expert_bytes
    percent = Decimal(resident) * Decimal(100) / Decimal(expert_bytes)
    return (
        "stream",
        resident,
        expert_bytes - resident,
        format(percent.quantize(Decimal("0.000001")), "f").rstrip("0").rstrip("."),
        basis_points,
        str(resident),
    )


def _upstream_expert_values(
    metadata: CheckpointMetadata,
    upstream_value: str,
) -> tuple[str, int | None, int | None] | None:
    lowered = upstream_value.lower()
    if lowered == "auto":
        return "auto", None, None
    if lowered == "off":
        return "off", metadata.routed_expert_bytes, 0
    if metadata.routed_expert_bytes is None:
        return None
    try:
        kind, parsed = parse_residency(upstream_value)
        if kind != "bytes":
            raise ValueError("upstream expert-memory must be an exact byte value")
        effective, resident = resolve_expert_memory(
            int(parsed), metadata.routed_expert_bytes
        )
        if effective == "off":
            return "off", metadata.routed_expert_bytes, 0
        return "stream", resident, metadata.routed_expert_bytes - int(resident or 0)
    except ValueError as exc:
        raise ResolutionError("expert_upstream_invalid", str(exc)) from exc


def _upstream_expert_resolution(
    metadata: CheckpointMetadata,
    upstream_value: str,
    explicit: bool,
) -> FeatureResolution:
    if explicit:
        raise ResolutionError(
            "expert_upstream_conflict",
            "explicit expert policy conflicts with upstream argv",
        )
    capability = metadata.moe.state
    if capability == "unknown":
        return FeatureResolution(
            capability=capability,
            requested=upstream_value,
            effective="upstream",
            source="upstream_argv",
            warnings=("Upstream owns the expert-memory flag, but capability is unknown.",),
            reason_codes=("expert_capability_unknown",),
        )
    values = _upstream_expert_values(metadata, upstream_value)
    if values is None:
        return FeatureResolution(
            capability=capability,
            requested=upstream_value,
            effective="upstream",
            source="upstream_argv",
        )
    effective, resident, nonresident = values
    return FeatureResolution(
        capability=capability,
        requested=upstream_value,
        effective=effective,
        source="upstream_argv",
        resident_bytes=resident,
        nonresident_bytes=nonresident,
        memory_fit="unknown" if effective == "off" else "managed",
    )


def _inherited_expert_request(
    capability: str,
    model_settings: Mapping[str, Any],
    companion_model: Mapping[str, Any],
) -> tuple[str, str] | FeatureResolution:
    inherited = model_settings.get("moe_expert_offload_enabled", _MISSING)
    if inherited is _MISSING:
        return "auto", "omlx_model"
    if inherited is not True and inherited is not False:
        raise ResolutionError(
            "expert_setting_invalid", "moe_expert_offload_enabled must be bool"
        )
    if inherited is False:
        if companion_model.get("inherit_approved") is True:
            return "off", "omlx_model"
        return FeatureResolution(
            capability=capability,
            requested="off",
            effective="upstream_default",
            source="migration_guard",
            warnings=(
                "Inherited false MoE setting was not activated without per-model approval.",
            ),
            reason_codes=("migration_opt_in_required_expert",),
        )

    fraction = model_settings.get("moe_expert_offload_resident_fraction")
    if fraction is None:
        return "auto", "omlx_model"
    try:
        percent = Decimal(str(fraction)) * Decimal(100)
    except (InvalidOperation, TypeError, ValueError) as exc:
        raise ResolutionError("expert_fraction_invalid", "invalid resident fraction") from exc
    if not Decimal(5) <= percent <= Decimal(95):
        raise ResolutionError(
            "expert_fraction_invalid",
            "oMLX resident fraction must map to 5% through 95%",
        )
    return f"{_percent_text(percent)}%", "omlx_model"


def _resolve_expert_feature(
    metadata: CheckpointMetadata,
    model_settings: Mapping[str, Any],
    companion_model: Mapping[str, Any],
    selected: Any,
    selected_source: str | None,
    upstream_value: str | None,
    explicit: bool,
) -> FeatureResolution:
    capability = metadata.moe.state
    if upstream_value is not None:
        return _upstream_expert_resolution(metadata, upstream_value, explicit)

    if capability == "unsupported":
        return _not_applicable_feature(
            capability,
            "MoE expert streaming is not applicable to this confirmed checkpoint.",
            "expert_not_applicable",
        )

    request: tuple[Any, str] | FeatureResolution
    if selected is _MISSING:
        request = _inherited_expert_request(capability, model_settings, companion_model)
        if isinstance(request, FeatureResolution):
            return request
    else:
        request = selected, selected_source or "companion"
    requested, source = request
    if capability == "unknown":
        if explicit:
            raise ResolutionError(
                "expert_capability_unknown", "routed-expert capability is unknown"
            )
        return FeatureResolution(
            capability=capability,
            requested=str(requested),
            effective="unknown",
            source=source,
            warnings=("Routed-expert capability could not be verified; no flag was added.",),
            reason_codes=("expert_capability_unknown",),
        )
    if metadata.routed_expert_bytes is None or metadata.routed_expert_bytes <= 0:
        raise ResolutionError("expert_bytes_unknown", "routed-expert byte count is unavailable")
    if not isinstance(requested, str):
        raise ResolutionError("expert_policy_invalid", f"invalid expert policy: {requested!r}")

    try:
        resolution = _resolve_expert_request(requested, metadata.routed_expert_bytes)
    except ValueError as exc:
        raise ResolutionError("expert_policy_invalid", str(exc)) from exc
    effective, resident, nonresident, percent, basis_points, argument_value = resolution
    return FeatureResolution(
        capability=capability,
        requested=requested,
        effective=effective,
        source=source,
        arguments=("--expert-memory", argument_value),
        resident_bytes=resident,
        nonresident_bytes=nonresident,
        resident_percent=percent,
        resident_fraction_basis_points=basis_points,
        memory_fit="unknown" if effective == "off" else "managed",
    )


def resolve_policy(
    *,
    model_id: str,
    metadata: CheckpointMetadata,
    model_settings: Mapping[str, Any],
    companion_config: Mapping[str, Any] | None = None,
    overrides: Mapping[str, Any] | None = None,
    global_settings: Mapping[str, Any] | None = None,
    upstream_argv: Sequence[str] = (),
) -> PolicyResolution:
    """Resolve PLE and routed-expert policy without reading files or launching processes."""
    del global_settings
    override_values = overrides or {}
    defaults, configured_models = _config_parts(companion_config)
    model_entry = configured_models.get(model_id, {})
    if not isinstance(model_entry, Mapping):
        raise ResolutionError("companion_config_invalid", "companion model entry must be an object")

    splash_route = uses_splash_route(metadata.format, model_settings)
    explicit_expert = "expert_memory" in override_values and override_values["expert_memory"] is not None
    explicit_ple = "ple" in override_values and override_values["ple"] is not None
    if not splash_route and (explicit_expert or explicit_ple):
        raise ResolutionError("engine_not_splash", "the selected model is not configured for Splash")

    expert_selected, expert_source = _selected_policy(
        override_values, model_entry, defaults, "expert_memory"
    )
    ple_selected, ple_source = _selected_policy(override_values, model_entry, defaults, "ple")
    expert_upstream = _find_upstream_value(upstream_argv, "--expert-memory", "expert")
    ple_upstream = _find_upstream_value(upstream_argv, "--ple-memory", "ple")

    if not splash_route:
        not_splash_expert = FeatureResolution(
            capability=metadata.moe.state,
            requested=None,
            effective="not_applicable",
            source="engine",
            reason_codes=("engine_not_splash",),
        )
        not_splash_ple = FeatureResolution(
            capability=metadata.ple.state,
            requested=None,
            effective="not_applicable",
            source="engine",
            reason_codes=("engine_not_splash",),
        )
        return PolicyResolution(
            model_id,
            metadata.fingerprint,
            metadata.format,
            not_splash_expert,
            not_splash_ple,
            (),
            ("The model is not configured for the Splash external engine.",),
            ("engine_not_splash",),
        )

    if set(model_entry) == {"checkpoint_fingerprint"} and not (explicit_expert or explicit_ple):
        return PolicyResolution(
            model_id, metadata.fingerprint, metadata.format,
            FeatureResolution(metadata.moe.state, None, "inherit", "upstream"),
            FeatureResolution(metadata.ple.state, None, "inherit", "upstream"),
            (), (), (),
        )

    expert = _resolve_expert_feature(
        metadata,
        model_settings,
        model_entry,
        expert_selected,
        expert_source,
        expert_upstream,
        explicit=explicit_expert,
    )
    ple = _resolve_ple_feature(
        metadata,
        model_settings,
        model_entry,
        ple_selected,
        ple_source,
        ple_upstream,
        explicit=explicit_ple,
    )
    additions = expert.arguments + ple.arguments
    warnings = _ordered_unique((*expert.warnings, *ple.warnings))
    reason_codes = _ordered_unique((*expert.reason_codes, *ple.reason_codes))
    return PolicyResolution(
        model_id=model_id,
        checkpoint_fingerprint=metadata.fingerprint,
        model_format=metadata.format,
        expert=expert,
        ple=ple,
        argument_additions=additions,
        warnings=warnings,
        reason_codes=reason_codes,
    )
