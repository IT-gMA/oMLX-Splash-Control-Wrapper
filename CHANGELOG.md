# Changelog

## 0.1.0 - In Development

- Established Phase 0 compatibility baseline for oMLX `0.8.6rc1` and Splash `1.8.0`.
- Added deterministic policy precedence, PLE/MoE capability resolution, exact integer residency calculations, and stable JSON.
- Added bounded safetensors and GGUF metadata inspection with exact Qwen4, Inkling, PLE, cache-symlink, and fail-closed unknown-quant behavior.
- Added exact oMLX stage identity and active-profile catalog adapters.
- Added atomic owner-only companion settings and managed launch validation against exact staged checkpoint links. Saved policies persist across supervised starts.
- Added canonical `omlx-splash` CLI (`serve`/`inspect`/`status`/`unload`/`doctor`/`update`/`help`), optional `omlx splash-*` dispatcher with root-help augmentation, and read-only upstream release checker.
- Added native SwiftUI companion (`macos/SplashControl`) consuming CLI JSON via argv arrays; builds as a local signed arm64 app and passes four Swift tests.
- Added the approved white Liquid Glass Splash Control macOS application icon, registered through the custom SwiftPM bundle before signing and preserved by installation rehearsal.
- Added explicit `--system-app` installation support for `/Applications/Splash Control.app`, with manifest-bound uninstall scope.
- Reworked the public README and added a dated implementation report covering
  the session's lifecycle, oMLX ownership, native UI, rollback, icon, and
  verification changes.
- Confirmed unsupported expert/PLE capabilities now keep shared explicit policies as inert, fingerprint-bound preferences instead of rejecting save or load.
- Rehearsed installation and rollback of the copied Python payload, app bundle and dispatcher under a temporary home with spaces in its path.
- Refined the Main, Settings, and Help SwiftUI surfaces with native grouped
  alignment, explicit state/feedback placement, typed offline Help content, and
  fixture-backed minimum/wide light/dark render evidence.
- Added **⌘S** as a shared Main-window sidebar toggle, synchronized with the
  native sidebar toolbar control.
- Added Overview actions for copying the exact oMLX ID and opening the saved
  model folder in the Mac's default file viewer, plus a guarded Hugging Face
  repository link in the model header.
- Added generated CLI reference (`docs/cli.md` via `splash_control.docs --check`) and the full offline documentation set.
- Hardened live discovery: cache-only/stale discovery rows no longer fail the whole catalog; unsupported capabilities report `not_applicable` instead of migration warnings.
- Gate E live activation and Gate F inference validation are pending.
