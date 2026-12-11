# Progress

Last updated: 2026-12-12

## Current Phase

Phases 0–5 (discovery, resolver/metadata/catalog, launcher/wrapper, CLI/dispatcher/updates, SwiftUI companion, installer rehearsal, docs) are implemented and tested offline. Phase 6 live activation/validation and Phase 7 release packaging remain approval-gated and have not been attempted.

## Verified Environment

- Canonical repository: `/Users/naga/Documents/GHC Conversions/Documents/oMLX Splash Wrapper Implementation`
- oMLX app: `/Applications/oMLX.app`, version `0.8.6rc1`, build `4147`
- oMLX CLI: `/Applications/oMLX.app/Contents/MacOS/omlx-cli`
- Splash: `/opt/homebrew/bin/splash`, version `1.8.0`
- oMLX server: loopback `127.0.0.1:8000` (running, read-only checks only)
- Python `3.13.14`, Swift `6.4.2`, Xcode `27.2`
- Current `splash_path`: `/opt/homebrew/bin/splash` (unchanged)

## Implemented

- Pure policy resolver with precedence, upstream-flag authority, migration opt-in, PLE independence, capability fail-closed behavior, and exact integer/Decimal residency math (`src/splash_control/resolver.py`).
- Bounded safetensors + GGUF inspection: exact routed-expert/PLE tensor extents, ggml type geometry, split shards, HF symlink safety, unknown types excluded with warnings (`metadata.py`).
- Exact catalog: live discovery preferred, offline settings/profile fallback, pinned `splash_repo_id`, duplicate-ID rejection (`catalog.py`, `service.py`).
- Schema-v1 companion config with atomic owner-only writes and fingerprint checks (`config.py`).
- Argv-preserving launcher + wrapper with protected-flag validation, recursion refusal, fingerprint-bound one-time pending claims (`launcher.py`, `wrapper.py`, `state.py`).
- Loopback-only oMLX client: bearer in memory only, bounded JSON, redirects refused (`client.py`).
- Canonical CLI `omlx-splash` (`serve`/`inspect`/`status`/`unload`/`doctor`/`update`/`help`), generated help, dry-run without writes, live serve gated on wrapper identity + live discovery + verified claim (`cli.py`).
- Optional `omlx` dispatcher: exact upstream forwarding, root `--help`/`-h` augmentation only on upstream success, reserved `splash-*` aliases (`dispatcher.py`).
- Read-only upstream release checker with stable/prerelease separation and offline cache (`updates.py`).
- Native SwiftUI companion: model library, memory inspector, runtime/launch/integration tabs; argv-array JSON bridge, no duplicate resolver (`macos/SplashControl/`).
- Reversible installer/uninstaller writing only `~/.omlx/splash-control/` (`installer.py`, `scripts/`).
- Generated CLI reference with drift check (`docs.py` → `docs/cli.md`) and full offline docs set.

## Live Read-Only Evidence (2026-12-12)

- `status --json`: 14 discovered models, 5 Splash-assigned; endpoint `127.0.0.1:8000`, bearer auth (key never printed).
- `inspect Qwen4-35B-A3B-oQ4e-mtp`: catalog `omlx_discovery`; expert store `18,119,393,280` B, PLE table `12,800,286,722` B; inherited 70% → `--expert-memory 12683575296 --ple-memory auto`; no warnings.
- `inspect Inkling-2-Mini-oQ4e-mtp`: MoE supported, PLE unsupported; inherited false values migration-guarded, no flags injected.
- `inspect Qwen3.8-27B-oQ4e-mtp` (dense): both features `not_applicable`, no flags, no misleading migration warnings.

## Tests

- Python: `PYTHONPATH=src python3 -m pytest tests -q` — 66 passed (resolver, metadata, catalog, config/launcher, state, wrapper, client/service, CLI/dispatcher, updates, installer).
- Swift: `swift test` in `macos/SplashControl` — 3 passed.
- Docs drift: `PYTHONPATH=src python3 -m splash_control.docs --check` — up to date.
- Installer rehearsal: temporary-HOME fixtures only (owner-only modes, settings untouched, uninstall removes owned files).

## Live Boundaries

No dependency installation, wrapper activation, settings edit, server restart, model load/unload, shell startup edit, upstream update, or companion install has occurred. Those remain approval-gated (see `SESSION-HANDOVER.md`).

## Next (approval-gated)

1. Package `Splash Control.app` (bundle ID, signing/notarization decisions) and install to `~/Applications`.
2. Register wrapper via `integrations.splash_path` during an idle window; verify doctor + baseline load.
3. Live-validate Qwen4 inherited 70%/PLE-auto, then Inkling/Qwen3.8 controls; record runtime residency/context evidence.
4. Optional dispatcher PATH activation; benchmarks per `docs/benchmark.md`.
