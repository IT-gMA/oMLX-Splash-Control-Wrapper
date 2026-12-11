# Session Handover

## Safe Resume Point

Work in the dedicated implementation repository only. Read `IMPLEMENTATION_PLAN.md`, `PROGRESS.md`, `DECISIONS.md`, `docs/contracts.md`, and `docs/compatibility.md` before continuing.

## What Is Already Proven

- Installed pair: oMLX `0.8.6rc1` / Splash `1.8.0`; official launcher remains `/opt/homebrew/bin/splash`.
- Resolver, safetensors/GGUF metadata, exact model identity, and profile catalog adapters pass 24 tests.
- Qwen4 exact stores resolve to `18,119,393,280` expert bytes and `12,800,286,722` PLE bytes; 70% plus PLE auto produces exact Splash byte arguments.
- Inkling is MoE supported / PLE unsupported. Dense Bonsai is non-applicable despite custom GGUF quantization IDs.
- Unknown quantized store types remain `unknown`; no neighboring-offset byte estimates are allowed.

## Immediate Next Work

Implement companion config validation and atomic owner-only persistence, then the `launcher` argv planner/exec boundary. Add fake official Splash tests for passthrough, protected arguments, duplicate/upstream memory flags, Unicode/path spaces, and exact exit/signal behavior. Do not enable or install the wrapper.

## Approval Boundaries

Do not install dependencies, activate a wrapper, edit shell startup files, edit live oMLX config, load/unload a model, restart the server, or update upstream software without explicit user approval.
