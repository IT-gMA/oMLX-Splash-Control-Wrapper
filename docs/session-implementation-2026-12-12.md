# Splash Control implementation session report

**Date:** 12 December 2026  
**Repository:** [IT-gMA/oMLX-Splash-Control-Wrapper](https://github.com/IT-gMA/oMLX-Splash-Control-Wrapper)  
**Validated pairing:** oMLX `0.8.6rc1` + Splash `1.8.0`

## Executive summary

This session completed the lifecycle, ownership, native UI, and icon work that
turned Splash Control from an installed policy/inspection companion into an
end-to-end oMLX-backed Load and Unload controller for supported Splash
models.

The resulting wrapper is deliberately narrow:

- oMLX owns the inference server, model lifecycle, request cancellation,
  context, sampling, profiles, and child supervision.
- Splash Control owns exact checkpoint policy resolution, companion
  configuration, safe wrapper activation, and the native/CLI user experience.
- The wrapper forwards oMLX's existing Splash launch arguments unchanged and
  adds only verified expert-memory and PLE-memory arguments.
- The only oMLX global setting changed by registration is
  `integrations.splash_path`; `model_settings.json` is not written.

The final live Qwen4 smoke preserved oMLX's `max_context_window: 800768`,
reported 800,768 at the oMLX runtime status endpoint, and launched Splash with
native `auto` context plus the saved MoE/PLE policy. Splash Control no longer
displays or controls requested context.

## Session baseline

The session continued from the `d0d12da` lifecycle baseline and the prior
rate-limited handover. The canonical checkout already contained the audited
resolver, bounded safetensors/GGUF inspector, Python CLI, SwiftUI app,
installer, rollback rehearsal, and native icon packaging.

The remaining requirements were to:

1. make Load auto-activate the wrapper safely;
2. make the native app unload through oMLX;
3. refuse a load while another inference model is loaded or loading;
4. offer a direct Stop & Unload recovery action;
5. keep context and sampling entirely owned by oMLX;
6. limit wrapper argument changes to MoE expert and PLE offload;
7. fit the progress indicator inside the selected toolbar action;
8. replace the app icon with the approved white Liquid Glass v2 artwork.

## Implemented changes

### 1. Transactional wrapper activation

The new activation layer in `src/splash_control/activation.py` implements a
reversible registration workflow:

1. verify that the installed launcher exists and is executable;
2. verify exact model identity, Splash assignment, checkpoint-bound policy,
   and compatible capability/memory fit;
3. refuse activation if another real inference model is loaded or loading;
4. wait for a genuinely idle request and memory-pressure state;
5. stop oMLX through its official lifecycle CLI if necessary;
6. re-read the stopped `settings.json`;
7. back up the single live file under owner-only companion storage;
8. update only `integrations.splash_path`;
9. restart oMLX and wait for health;
10. verify that the launcher path remained registered;
11. on failure, restore the prior field and restart the original server state.

The normal installed Load path now calls this activation step automatically
only when the wrapper is not already registered. A successful load keeps the
wrapper registered.

### 2. Load rollback and concurrency protection

The activation record stores the previous Splash path and a hash of the
backed-up settings file. Rollback refuses to proceed if:

- the active settings file changed away from the activation result;
- the backup path is a symlink or its hash no longer matches;
- another process changed the launcher path while activation was in progress;
- oMLX no longer reports the model lifecycle state expected by the operation.

A companion-wide lifecycle lock serializes local Load and Unload operations.
Independent external oMLX clients retain their own lifecycle access, but the
companion rechecks catalog state immediately before and during its managed
operations.

### 3. Native Unload and Stop & Unload

Splash Control now uses the official oMLX admin unload route. It never kills a
Splash child directly.

The CLI supports:

```sh
omlx-splash unload --model MODEL_ID --json
omlx-splash unload --model MODEL_ID --stop-active --json
```

The first form refuses active requests. The second form is explicit permission
for oMLX to cancel that exact model's active requests and finish teardown.

The native UI:

- shows **Unload** for a loaded selected model;
- shows a blocker panel when another real model is loaded or loading;
- offers **Stop & Unload...** for the blocking model;
- waits briefly for oMLX to complete asynchronous teardown;
- refreshes model state after the operation;
- excludes virtual built-in utilities such as MarkItDown from the
  inference-model contention check.

### 4. Load refusal when oMLX is occupied

The Python operation layer now raises a structured load-blocked condition when
another non-virtual model is loaded or loading. The CLI exposes the blocker
identities in a stable error object; the SwiftUI model translates that state
into model-specific unload actions rather than a generic failure.

The check is repeated:

- before wrapper activation;
- inside the companion lifecycle lock;
- immediately before the official oMLX load request.

This protects the intended "one target model at a time" workflow without
changing oMLX's independent client behavior.

### 5. Context and sampling remain owned by oMLX

The previous temporary 32K companion-managed context path was removed.
Splash Control now:

- has no context picker or Requested Context display;
- has no context field in companion policy configuration;
- does not accept `--max-context-window`;
- does not write `max_context_window` to `model_settings.json`;
- does not include context values from old receipts in public status;
- forwards any `--max-context` already supplied by oMLX without changing it;
- adds no context argument when oMLX supplies none.

For the final Qwen4 GUI smoke:

- oMLX's saved context remained `800768`;
- oMLX runtime status continued to report `800768`;
- the wrapper did not receive a companion-managed cap;
- Splash's native child context resolved to `auto`;
- the wrapper appended only `--expert-memory 12683575296 --ple-memory auto`.

Fixture coverage also verified pass-through behavior for an upstream cap of
449,536, a lower 32,768 cap, and the absence of an explicit cap. In every case,
the oMLX model settings file remained byte-for-byte unchanged.

Context, generation defaults, sampling, thinking controls, and per-request
parameters should therefore be configured in oMLX or passed through its
OpenAI-compatible API.

### 6. Bounded stale-failure recovery

One installed oMLX state exposed a specific 409 failure where a model remained
unavailable after a previous load failure. The companion now refreshes the
official model catalog once and retries the load once only when:

- the response status is 409; and
- the detail explicitly contains the matching
  `unavailable after a previous load failure` condition.

All other 409 responses remain visible errors. This avoids a broad retry loop
that could duplicate lifecycle work.

### 7. Toolbar lifecycle animation

The independent leading spinner was removed. The rightmost selected-model
action now morphs in place:

- Play icon to progress indicator while loading;
- Eject icon to progress indicator while unloading;
- fixed 18 x 18 action-icon container;
- smooth opacity and scale transition;
- lifecycle state scoped to the selected model/action.

This keeps the animation inside the existing toolbar pill instead of
consuming a separate top-level container.

### 8. Approved white Liquid Glass icon

The approved `Splash-Control-White-Icon-v2` package was checksum-verified and
integrated through the existing custom macOS app bundle path.

Replaced resources:

- `macos/SplashControl/Resources/AppIcon/SplashControl-1024.png`;
- `macos/SplashControl/Resources/AppIcon/SplashControl.icns`;
- ten standard and Retina iconset PNGs;
- `SHA256SUMS.txt`.

The production ICNS hash is:

```text
c5b430def3860b4e8de7ba926490f8ead2cfcbc22339b9569a8279d184a94478
```

The package script verifies the source checksums, copies the ICNS into
`Contents/Resources/`, registers `CFBundleIconFile`, and signs the complete
bundle. The installed `/Applications/Splash Control.app` resource matches the
approved hash, and the app relaunched successfully.

## Affected source areas

### Python

- `src/splash_control/activation.py`
  - transactional wrapper registration, backup, restart, verification, and
    rollback;
- `src/splash_control/operations.py`
  - contended-load detection, lifecycle lock, Load, Reload, Unload, and
    stale-409 recovery;
- `src/splash_control/client.py`
  - model reload endpoint support, unload response handling, and normalized
    admin API errors;
- `src/splash_control/cli.py`
  - `--auto-activate`, `--stop-active`, structured blocked-load responses,
    and context-free public output;
- `src/splash_control/config.py`
  - removal/migration of the ignored companion context field;
- `src/splash_control/catalog.py` and `managed.py`
  - suppress legacy context data from public projections and launch records.

### Native macOS app

- `DashboardModel.swift`
  - scoped lifecycle state, blocking models, unload, refresh, and structured
    error handling;
- `ContentView.swift`
  - Load/Unload action morph, blocker panel, Stop & Unload confirmation, and
    removal of companion context UI;
- `Models.swift`
  - no public requested-context projection; virtual-model metadata;
- `CoreBridge.swift`
  - exact CLI commands for auto-activation and explicit active unload.

### Tests and verification

- `tests/test_activation.py`
  - single-key backup/rollback and concurrency refusal;
- `tests/test_cli_dispatcher.py`
  - live-load blocking, activation, stale 409, and unload behavior;
- `tests/test_client_service.py`
  - exact admin lifecycle and status behavior;
- `tests/test_config_launcher.py` and `tests/test_wrapper.py`
  - companion context migration and oMLX launch-argument preservation;
- `CoreBridgeTests.swift`
  - argv fidelity, no dry-run during live load, no context flag, Stop &
    Unload, and scoped lifecycle progress;
- `reports/verification/2026-12-12-lifecycle-tweaks.md`
  - lifecycle/context test matrix and final installed-app evidence;
- `reports/native-ui/2026-12-12-app-icon.md`
  - white icon package, package, install, Finder, and signing evidence.

## Commit record

The main implementation work is preserved in:

| Commit | Purpose |
| --- | --- |
| `c887d96` | Preserve oMLX context, add seamless activation, native unload, model contention guard, and rollback coverage. |
| `5c1520e` | Move lifecycle progress into the selected Load/Unload action slot. |
| `0f6f171` | Install the approved white Liquid Glass app icon resources. |

The README and this session report are the final documentation pass for those
changes.

## Verification

### Automated

- 93 Python tests passed with 10 focused subtests;
- 6 Swift tests passed;
- generated `docs/cli.md` drift check passed;
- `git diff --check` passed;
- app plist validation passed;
- strict ad hoc signature verification passed;
- temporary-home install and rollback rehearsal passed;
- approved icon package checksums passed;
- ICNS extraction and 1024 x 1024 RGBA validation passed.

### Live native smoke

- Splash Control launched from `/Applications/Splash Control.app`;
- the app discovered live oMLX model rows;
- a Qwen4 GUI Load completed with the wrapper registered;
- the action remained in the existing rightmost toolbar pill;
- native GUI Stop & Unload released Qwen4;
- MarkItDown remained available as a virtual utility;
- oMLX returned healthy status with zero active and waiting requests after the
  unload;
- oMLX retained its model context and all unrelated model settings.

### Separate evidence from fixture and live modes

Fixture and mock tests prove failure handling, branch coverage, and deterministic
state transitions. The live native smoke proves the installed baseline pair and
exact tested hardware can perform the intended lifecycle. Neither set is a
claim that future oMLX/Splash versions are compatible.

## Installed state and rollback checkpoints

The validated local installation currently registers:

```text
~/.omlx/splash-control/launcher
```

as `integrations.splash_path`. The original launcher remains recoverable from
the install manifest and activation backups.

Relevant session backups:

```text
~/.omlx/splash-control/backups/final-upgrade-20261212-182857
~/.omlx/splash-control/backups/spinner-upgrade-20261212-184803
~/.omlx/splash-control/backups/white-icon-upgrade-20261212-185510
```

The white-icon backup contains the complete previous signed app bundle:

```text
white-icon-upgrade-20261212-185510/Splash-Control.previous.app
```

For wrapper rollback, restore only the prior launcher field after an idle stop,
restart oMLX, verify health, and then uninstall companion-owned files. For the
icon-only rollback, quit Splash Control and atomically restore the backed-up
application bundle. Detailed procedures are in [rollback.md](rollback.md).

## Safety invariants

1. Never fork or patch upstream oMLX or Splash.
2. Never start a second inference server.
3. Never pass model IDs or paths through a shell.
4. Never emit secrets, API keys, auth headers, or full private settings.
5. Never guess or duplicate an upstream-owned expert/PLE argument.
6. Never change per-model oMLX configuration during wrapper activation.
7. Never change or display a companion-owned context value.
8. Never unload a different model implicitly; the UI identifies and confirms
   the exact target.
9. Never restore a full settings file over concurrent changes; rollback edits
   the single registered launcher field.
10. Never report a forwarded flag as measured runtime residency.

## Remaining work

- Verify actual Splash routed-expert and PLE runtime residency counters.
- Benchmark throughput, latency, cache behavior, and memory pressure with the
  final managed policies.
- Confirm Finder/Dock/Command-Tab appearance at native icon scale if desired.
- Validate future oMLX and Splash releases through the documented maintenance
  workflow before changing the compatibility matrix.
- Consider packaging and notarization only if general distribution becomes a
  project goal.

The current verified behavior is complete for the requested lifecycle and
ownership corrections; the remaining items are evidence and distribution
work, not missing functionality from this session's scope.
