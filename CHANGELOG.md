# Changelog

## 0.1.0 - In Development

- Established Phase 0 compatibility baseline for oMLX `0.8.6rc1` and Splash `1.8.0`.
- Added deterministic policy precedence, PLE/MoE capability resolution, exact integer residency calculations, and stable JSON.
- Added bounded safetensors and GGUF metadata inspection with exact Qwen4, Inkling, PLE, cache-symlink, and fail-closed unknown-quant behavior.
- Added exact oMLX stage identity and active-profile catalog adapters.
- Added companion config (schema v1, atomic owner-only writes), argv-preserving launcher/wrapper with one-time pending-launch claims, loopback oMLX client, and inspection service.
- Added canonical `omlx-splash` CLI (`serve`/`inspect`/`status`/`unload`/`doctor`/`update`/`help`), optional `omlx splash-*` dispatcher with root-help augmentation, and read-only upstream release checker.
- Added native SwiftUI companion (`macos/SplashControl`) consuming CLI JSON via argv arrays; builds and passes 3 Swift tests.
- Added reversible installer/uninstaller (`scripts/install.sh`, `scripts/uninstall.sh`) writing only companion-owned files, rehearsed against temporary HOME fixtures.
- Added generated CLI reference (`docs/cli.md` via `splash_control.docs --check`) and the full offline documentation set.
- Hardened live discovery: cache-only/stale discovery rows no longer fail the whole catalog; unsupported capabilities report `not_applicable` instead of migration warnings.
- No live installation, wrapper activation, settings edit, server restart, model load, shell change, or upstream update performed. Those remain approval-gated.
