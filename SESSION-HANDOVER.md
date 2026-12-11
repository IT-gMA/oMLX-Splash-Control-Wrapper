# Session Handover

## Safe Resume Point

Work in the dedicated implementation repository only. Read `IMPLEMENTATION_PLAN.md`, `PROGRESS.md`, `DECISIONS.md`, `docs/contracts.md`, and `docs/compatibility.md` before continuing.

## What Is Already Proven

- Installed pair: oMLX `0.8.6rc1` / Splash `1.8.0`.
- Official launcher remains `/opt/homebrew/bin/splash` and no live state was changed.
- oMLX `v0.8.6rc1` does not forward Splash `--expert-memory` or `--ple-memory`.
- Qwen4 target settings are external engine Splash, PLE true, MoE offload true, resident 0.7, context 524288, no active profile.
- A first resolver slice exists and 3 tests pass.

## Immediate Next Work

Implement the full pure resolution record in `splash_control.resolver`: precedence, PLE applicability, inherited/explicit/saved sources, argument additions, warnings, reason codes, and stable JSON. Add synthetic fixtures before reading live model metadata broadly.

Then implement `splash_control.metadata` with bounded safetensors and GGUF header parsing. The Qwen4 target is MLX safetensors with a 256-expert `qwen4_moe_text` layout and a PLE table split into shards. Do not load weight bodies solely for inspection.

## Approval Boundaries

Do not install dependencies, activate a wrapper, edit shell startup files, edit live oMLX config, load/unload a model, restart the server, or update upstream software without explicit user approval.
