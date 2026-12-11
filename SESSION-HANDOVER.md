# Session Handover

## Safe Resume Point

Work in the dedicated implementation repository only. Read `IMPLEMENTATION_PLAN.md`, `PROGRESS.md`, `DECISIONS.md`, `docs/contracts.md`, and `docs/compatibility.md` before continuing.

## What Is Proven (2026-12-12)

- Installed pair: oMLX `0.8.6rc1` / Splash `1.8.0`; official launcher remains `/opt/homebrew/bin/splash`; server running read-only on `127.0.0.1:8000`.
- Full offline implementation exists: resolver, bounded safetensors/GGUF metadata, exact catalog, config, launcher/wrapper/state, loopback client, `omlx-splash` CLI, `omlx` dispatcher, release checker, SwiftUI companion, installer/uninstaller, generated CLI docs, and the full documentation set.
- Tests: Python 66 passed; Swift 3 passed; docs drift check clean; installer rehearsed in temporary HOME fixtures.
- Live read-only: `status` discovers 14 models (5 Splash); Qwen4 inspect resolves inherited 70% to `--expert-memory 12683575296 --ple-memory auto` with exact stores (expert `18,119,393,280` B, PLE `12,800,286,722` B); Inkling MoE-only with migration guard; Qwen3.8 dense `not_applicable`.
- Unknown quantized store types remain `unknown`; no neighboring-offset byte estimates are allowed.

## Not Done (approval-gated)

- No live wrapper activation: `integrations.splash_path` still points at the real Splash binary. No settings edits, server restarts, model loads/unloads, shell/PATH changes, dependency installs, upstream updates, or app installation have occurred.
- `Splash Control.app` is a Swift package build, not yet a packaged/signed `.app` in `~/Applications`.
- No runtime residency/context proof and no benchmarks. See `docs/benchmark.md`.

## Immediate Next Work (with approval)

1. Package and install the SwiftUI app; verify it against the installed CLI path.
2. During an idle window: back up settings, register the wrapper launcher, restart oMLX normally, verify doctor/baseline.
3. Live-validate Qwen4 (inherited 70%, PLE auto), then Inkling and Qwen3.8 controls; capture Splash runtime evidence and context.
4. Optionally activate the dispatcher on PATH; run benchmarks only under `docs/benchmark.md` guardrails.

## Approval Boundaries

Do not install dependencies, activate a wrapper, edit shell startup files, edit live oMLX config, load/unload a model, restart the server, or update upstream software without explicit user approval. Rollback procedure: `docs/rollback.md`.
