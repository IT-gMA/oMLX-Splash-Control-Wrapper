# Progress

12 December 2026, Perth. The audited `6cffd6d` work and current GGUF/icon fixes
are integrated into the canonical repository under
`Documents/GHC Conversions/Documents/oMLX Splash Wrapper Implementation`.

## Current checkpoint

- oMLX 0.8.6rc1 and Splash 1.8.0 identified from installed source and executables.
- Managed next-load preferences use exact checkpoint identity and verified staging.
- The optional dispatcher preserves official root help before appending extension help.
- The native app builds and persists fixture policy through the shared CLI.
- The installer and rollback rehearsal passed with fake upstreams and a temporary home.
- The installer supports explicit `--system-app` placement at
  `/Applications/Splash Control.app`; manifest metadata retains that scope for
  safe uninstall.
- The local app bundle is at `.build/package/Splash-Control.app`.
- Approved Splash Control artwork is retained under
  `macos/SplashControl/Resources/AppIcon/`; packaging verifies its checksums and
  registers the ICNS before signing.
- A fresh staged bundle passed plist, ICNS, strict-signature, and temporary-home
  install checks. Native app launch/AX inspection passed; Finder/Dock/Cmd-Tab
  appearance remains unrun; see the
  [app icon report](reports/native-ui/2026-12-12-app-icon.md).
- A shared 70% expert + PLE-on request passed fixture and live 32K launch for
  Qwen4, Inkling and dense Qwen3.8; unsupported fields remain inert rather than
  blocking save or load. Runtime expert-slot/PLE residency counters remain
  unverified.
- Computer Use launched the installed app and completed native Load flows for
  Qwen4, Inkling and dense Qwen3.8. The resulting UI usability evidence and
  follow-up gaps are in
  [reports/native-ui/2026-12-12-computer-use-smoke.md](reports/native-ui/2026-12-12-computer-use-smoke.md).

See [independent verification](reports/verification/2026-12-12-audit.md) for the
test matrix, findings, and remaining limits. The production setup still points
to the real Splash launcher after exact restoration. Permanent Gate E
registration and broader Gate F residency/benchmark validation remain pending.
