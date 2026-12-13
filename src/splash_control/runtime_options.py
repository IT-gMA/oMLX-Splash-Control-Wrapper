"""Reviewed Splash launch-time options, separate from oMLX request settings."""
from __future__ import annotations

from collections.abc import Mapping

# "auto" is the companion's inherit sentinel; Splash's own adaptive activation
# mode is explicit so a model can replace an upstream BF16 choice with it.
RUNTIME_CHOICES = {
    "kv_format": ("auto", "bf16", "int8", "nvfp4"),
    "state_format": ("auto", "fp32", "bf16"),
    "activations": ("auto", "bf16", "engine-auto"),
    "cached_states": ("auto", "exact", "int8"),
    "ane_prefill": ("auto", "yes", "no"),
}
# The experimental architecture name is shared with non-Qwen4 checkpoints.
QWEN4_ARCHITECTURES = frozenset({"qwen4_moe_text"})


def runtime_options(saved: object, overrides: object = None) -> dict[str, str]:
    result: dict[str, str] = {}
    for values in (saved, overrides):
        if values is None:
            continue
        if not isinstance(values, Mapping):
            raise ValueError("runtime options must be an object")
        for key, value in values.items():
            if key not in RUNTIME_CHOICES or value not in RUNTIME_CHOICES[key]:
                raise ValueError(f"unsupported Splash runtime option: {key}")
            if value == "auto":
                result.pop(key, None)
            else:
                result[key] = value
    return result


def validate_runtime_architecture(options: Mapping[str, str], architecture: str | None) -> None:
    if options.get("kv_format") == "nvfp4" and architecture not in QWEN4_ARCHITECTURES:
        raise ValueError("NVFP4 KV cache requires a verified Qwen4 checkpoint")


def model_runtime_options(config: Mapping, model_id: str, overrides: object = None) -> dict[str, str]:
    return runtime_options(config.get("models", {}).get(model_id, {}).get("runtime"), overrides)


def runtime_arguments(options: Mapping[str, str]) -> tuple[tuple[str, ...], tuple[str, ...]]:
    flags: list[str] = []
    for key in RUNTIME_CHOICES:
        if key == "ane_prefill" or key not in options:
            continue
        value = options[key]
        flags.extend(("--" + key.replace("_", "-"), "auto" if value == "engine-auto" else value))
    if options.get("ane_prefill") == "no":
        flags.append("--disable-ane")
    omissions = ("--disable-ane",) if options.get("ane_prefill") == "yes" else ()
    return tuple(flags), omissions
