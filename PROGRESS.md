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
- The approved white Liquid Glass icon replacement v2 is now the source icon
  and is installed at `/Applications/Splash Control.app`; the previous bundle
  is retained at
  `~/.omlx/splash-control/backups/white-icon-upgrade-20261212-185510`.
- A fresh staged bundle passed plist, ICNS, strict-signature, and temporary-home
  install checks. Native app launch/AX inspection passed; Finder/Dock/Cmd-Tab
  appearance remains unrun; see the
  [app icon report](reports/native-ui/2026-12-12-app-icon.md).
- A shared 70% expert + PLE-on request passed fixture and live 32K launch for
  Qwen4, Inkling and dense Qwen3.8; unsupported fields remain inert rather than
  blocking save or load. Runtime expert-slot/PLE residency counters remain
  unverified.
- The corrected installed app removed all context reporting and control from
  Splash Control. GUI Load auto-activates the wrapper without changing
  `model_settings.json`; a stale oMLX load failure is refreshed and retried
  once. GUI Unload passed for Qwen4.
- Final signed `/Applications/Splash Control.app` verification preserved oMLX
  `max_context_window: 800768`, oMLX runtime status reported 800,768, native
  Splash received `auto` context, and the wrapper appended only expert/PLE
  flags.
- The final live upgrade was backed up at
  `~/.omlx/splash-control/backups/final-upgrade-20261212-182857`. The installed
  companion config no longer contains the ignored legacy Inkling 32K field;
  all three offload policies were preserved.
- Computer Use launched the installed app and completed native Load flows for
  Qwen4, Inkling and dense Qwen3.8. The resulting UI usability evidence and
  follow-up gaps are in
  [reports/native-ui/2026-12-12-computer-use-smoke.md](reports/native-ui/2026-12-12-computer-use-smoke.md).

See [independent verification](reports/verification/2026-12-12-audit.md) for
the original test matrix, findings, and remaining limits. The production
setup now registers `~/.omlx/splash-control/launcher`; direct Splash remains
the recorded rollback path. Broader Gate F actual-residency and benchmark
validation remain pending.

## 13 December 2026 Settings handover

- Completed the interrupted Settings work started in the previous session.
- General settings now use compact native macOS tab/panel styling with no
  clipped Lifecycle copy or oversized horizontal padding.
- Added a Connection tab showing the detected oMLX endpoint, effective endpoint,
  reachability, and lifecycle authorization.
- Added owner-only loopback endpoint override/reset, atomic JSON persistence,
  host/port validation, malformed-override diagnostics, and mismatch gating for
  Load/Unload actions.
- Native capture passed for the General and Connection tabs at 540×528 points;
  the live probe showed `127.0.0.1:8000` reachable and lifecycle-allowed.
- Added focused Python override/reset tests and retained the Swift gateway
  lifecycle test coverage.
- Final 105-test Python suite and 27-test Swift suite passed.
- Generated CLI docs were synchronized and diff checked.
- Live push completed at 13 December 2026, 14:44.
- Replaced `/Applications/Splash Control.app` and refreshed the installed
  companion payload under `~/.omlx/splash-control/payload`.
- Backed up the previous app and payload at
  `~/.omlx/splash-control/backups/live-settings-push-20261213-144408`.
- Confirmed the live app process, strict ad hoc signature, General Settings
  render, installed CLI connection report, and `127.0.0.1:8000` reachability.
- Confirmed `integrations.splash_path` remains
  `~/.omlx/splash-control/launcher`; no oMLX settings or PATH configuration
  were changed by the push.

## oMLX rc2 and per-model Splash launch overrides

- Installed official oMLX 0.8.6rc2 and verified its app, server, and reviewed
  launcher fingerprints. Splash remains the Homebrew 1.8.1 engine.
- Added checkpoint-bound KV format, state format, activation precision,
  cached-state precision, and ANE prefill controls. Auto inherits upstream.
  These options apply to the next model launch, not to requests sent to an
  already-loaded child. Forced INT8 activations are not offered by Splash 1.8.1.
- Two one-model Qwen4 load/inference/unload cycles passed. See the
  [compatibility matrix](docs/compatibility.md) for the exact combinations and
  evidence limits. Gate F remains open.
- The previous oMLX bundle, settings snapshots, and wrapper files are backed
  up locally under `~/.omlx/splash-control/backups/omlx-rc2.wUAifj`.
- Verified the five controls in the installed wrapper's Memory tab.

## Model lifecycle and context follow-up

- The native app morphs the selected model's rightmost Load/Unload icon into
  its progress indicator inside the existing toolbar pill. There is no
  independent leading spinner container.
- The API guard refuses to load with another real model loaded or loading. The
  app offers model-specific Stop & Unload and refreshes its view afterward.
- Context and sampling are configured in oMLX. Splash Control reports offload
  settings and the wrapper adds only MoE and PLE arguments.
- Legacy companion context values are ignored. Explicit registration changes
  only `integrations.splash_path`.
- The current package passed 93 Python tests plus 10 subtests, six Swift
  tests, generated-docs and diff checks, strict app signature verification,
  and the temporary-home install/rollback rehearsal.
- The spinner-specific app upgrade is backed up at
  `~/.omlx/splash-control/backups/spinner-upgrade-20261212-184803`.
- The `/Applications` app and installed Python payload now match this revision.
  A final native Qwen4 Load/Unload smoke left oMLX healthy, Qwen4 Idle, no
  active or waiting requests, and virtual MarkItDown available.
- [Lifecycle and context verification](reports/verification/2026-12-12-lifecycle-tweaks.md)
  records the fixture and package results.
- The public [README](README.md) now documents project scope, requirements,
  installation, safety boundaries, commands, and limitations. The
  [session implementation report](docs/session-implementation-2026-12-12.md)
  records the complete lifecycle, context-ownership, UI, icon, verification,
  and rollback work from this session.
