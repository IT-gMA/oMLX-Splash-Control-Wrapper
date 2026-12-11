# Progress

Last updated: 2026-12-11

## Current Phase

Phase 0 discovery and Phase 1 canonical policy, metadata, and catalog work are complete as a deterministic slice. Live activation is not approved and has not been attempted.

## Verified Environment

- Canonical repository: `/Users/naga/Documents/GHC Conversions/Documents/oMLX Splash Wrapper Implementation`
- oMLX app: `/Applications/oMLX.app`, version `0.8.6rc1`, build `4147`
- oMLX CLI: `/Applications/oMLX.app/Contents/MacOS/omlx-cli`
- Splash: `/opt/homebrew/bin/splash`, version `1.8.0`
- oMLX server: loopback `127.0.0.1:8000`
- Python `3.13.14`, Swift `6.4.2`, Xcode `27.2`
- Current `splash_path`: `/opt/homebrew/bin/splash` (unchanged)

## Phase 1 Evidence

- Exact binary/decimal residency parsing and strict integer `>95%` transition are implemented.
- Policy precedence, upstream argument authority, migration opt-in, PLE independence, and capability fail-closed behavior are implemented in `src/splash_control/resolver.py`.
- Bounded safetensors multi-shard inspection sums actual routed-expert and PLE tensor extents, including scales, biases, and NVFP4 global scales.
- Bounded GGUF v2/v3 inspection validates descriptor limits, official ggml type IDs/block geometry, alignment, duplicate names, overlaps, split parts, and Hugging Face snapshot-to-blob symlinks.
- Unknown GGUF quantization types are marked `unknown` for matching stores and excluded from exact tensor totals with an explicit warning; they are never guessed from neighboring offsets.
- Exact staged model IDs and active profile overlays are implemented in `src/splash_control/catalog.py`.

## Live Read-Only Dry Run

- `Qwen4-35B-A3B-oQ4e-mtp`: exact routed-expert store `18,119,393,280` bytes; PLE table `12,800,286,722` bytes; inherited 70% resolves to `--expert-memory 12683575296 --ple-memory auto`.
- `Inkling-2-Mini-oQ4e-mtp`: routed-expert store `13,759,434,752` bytes; PLE unsupported; inherited false values remain migration-guarded with no injected flags.
- `Ternary-Bonsai-2.5-27B-PQ2_0`: generated GGUF folder inspected without reading weights; dense architecture correctly reports MoE and PLE unsupported. Its 402 tensors with custom type `142` are explicitly excluded from exact tensor totals.

## Tests

`PYTHONPATH=src python3 -m unittest discover -s tests -v`: 24 tests passed.

Coverage includes resolver units, policy precedence, profile/catalog identity, safetensors stores, GGUF Q8_0 geometry, unknown store types, split/cache path safety, and bounded malformed headers.

## Live Boundaries

No dependency installation, wrapper activation, settings edit, server restart, model load/unload, shell startup edit, upstream update, or companion install has occurred. Those remain approval-gated.

## Next

1. Add companion configuration validation and atomic owner-only persistence.
2. Implement the exact argv-preserving launcher and fake-binary tests.
3. Add temporary resolution state and redacted launcher logging without enabling live activation.
