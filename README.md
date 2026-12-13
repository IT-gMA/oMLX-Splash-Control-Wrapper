# Splash Control for oMLX

[Repository](https://github.com/IT-gMA/oMLX-Splash-Control-Wrapper) |
macOS companion | Python 3.11+ | SwiftUI | no runtime dependencies

Splash Control is an independent companion for oMLX's Splash external-engine
integration. It adds checkpoint-aware MoE expert residency and PLE/N-gram table
offload controls without replacing oMLX, modifying Splash, starting a second
server, or taking ownership of model context and sampling settings.

The official oMLX server remains the inference provider. Splash Control
resolves supported memory policies, preserves the launch contract supplied by
oMLX, and appends only verified `--expert-memory` and/or `--ple-memory`
arguments before the existing Splash child starts.

## Project purpose

oMLX can discover and supervise Splash models, but the tested upstream
integration does not forward Splash's expert-store and PLE offload controls.
Splash Control fills that narrow gap through an opt-in wrapper and exposes
the same canonical policy engine through:

- a native SwiftUI macOS app;
- the `omlx-splash` command-line interface;
- an optional user-local `omlx splash-*` dispatcher;
- read-only diagnostics and an on-demand upstream release checker.

## Scope and non-goals

### Splash Control owns

- checkpoint identity and bounded metadata inspection;
- routed-expert and PLE capability detection;
- deterministic, checkpoint-bound MoE/PLE policy resolution;
- companion configuration under `~/.omlx/splash-control/`;
- wrapper installation, activation preview, backup, and rollback;
- model load and unload requests through official oMLX management routes;
- native UI, CLI diagnostics, launch receipts, and offline documentation.

### oMLX continues to own

- public OpenAI-compatible endpoints and authentication;
- model profiles, discovery, load/unload scheduling, and concurrency;
- request routing and cancellation;
- context window and generation/sampling configuration;
- Splash child supervision and the existing private loopback lifecycle;
- the model settings in `~/.omlx/model_settings.json`.

### Explicit non-goals

- no fork or patch of oMLX or Splash;
- no competing inference server;
- no direct process killing of Splash children;
- no automatic model downloads or upstream upgrades;
- no companion-managed context, KV cache, sampling, or request parameters;
- no shell interpretation of model IDs, paths, or policy arguments;
- no release of credentials or full private configuration in diagnostics.

## Current implementation status

The maintained baseline is:

| Component | Verified baseline |
| --- | --- |
| oMLX | `0.8.6rc1` / `9f86abb` |
| Splash | `1.8.0` / `9075511` |
| macOS | Apple Silicon; developed and exercised on macOS 27 |
| Companion | `0.1.0` |
| Python | 3.11+ |
| Native app target | macOS 14+ |

The native wrapper registration, guarded Load, Unload, blocked-model recovery,
oMLX-owned context preservation, and white Liquid Glass app icon have been
exercised on the validated local installation. Runtime expert-slot and PLE
residency counters plus broader performance benchmarks remain separate Gate F
work; a successfully forwarded flag is not presented as measured residency.

See [compatibility](docs/compatibility.md) before targeting another upstream
pair and [the 12 December implementation report](docs/session-implementation-2026-12-12.md)
for the latest implementation and live-verification details.

## Features

- **Exact model identity:** oMLX IDs plus bounded checkpoint fingerprints;
  display names and substring matching are never used as identity.
- **Supported checkpoint metadata:** bounded safetensors and GGUF header
  inspection without executing model code or loading full weights.
- **MoE expert residency:** inherit, `5%` to `95%`, fixed binary/decimal size,
  `auto`, or fully resident with a verified memory-fit requirement.
- **PLE SSD offload:** supported tables use automatic host row-cache sizing;
  fully resident PLE is an explicit, checked choice.
- **Fail-closed capability handling:** unknown capability never receives a
  guessed flag; confirmed unsupported features are inert and documented.
- **Native lifecycle control:** Load, Reload, Unload, and Stop & Unload through
  official oMLX APIs, with a local operation lock.
- **Contended-load UX:** a target load is refused while another real inference
  model is loaded or loading; the app offers a model-specific Stop & Unload
  action. Virtual built-in utilities do not block inference switching.
- **Safe wrapper activation:** explicit registration changes only
  `integrations.splash_path`, backs up settings, uses the official lifecycle
  CLI, and restores the previous single field on failure.
- **Stable JSON interface:** the native app invokes the installed CLI using
  argument arrays; it does not duplicate the resolver or run a shell.
- **Offline documentation and diagnostics:** generated CLI help, doctor
  checks, policy previews, launch receipts, and bounded runtime status.
- **Read-only upstream update check:** release metadata is queried only on
  demand; Splash Control does not install or upgrade upstream software.
- **Reversible installation:** the companion-owned payload, launcher, CLI,
  app, backups, and optional dispatcher are tracked by an install manifest.

## Architecture

```text
SwiftUI app
    │ argv + JSON
    ▼
omlx-splash CLI ── policy/catalog ──▶ resolver + bounded metadata
    │                                      │
    │ official loopback admin lifecycle    │ exact checkpoint
    ▼                                      ▼
oMLX ── preserved argv ──▶ companion launcher ──▶ real Splash
                                     │
                            verified MoE/PLE additions only
```

The Python core is the canonical implementation. It has no third-party runtime
dependencies. The native app renders CLI JSON and never maintains a second
copy of the resolver, HTTP client, or policy rules.

See [architecture](docs/architecture.md) and
[integration contracts](docs/contracts.md) for the detailed boundaries.

## Requirements

### Runtime

- Apple Silicon Mac;
- a supported oMLX installation and its official `omlx-cli`;
- a supported Splash executable;
- Python 3.11 or newer;
- access to the installed model checkpoints and oMLX loopback endpoint.

The default validated paths are discovered from the installer and may be
overridden during planning:

```sh
/Applications/oMLX.app/Contents/MacOS/omlx-cli
/opt/homebrew/bin/splash
~/.omlx
```

### Build only

- Apple Swift toolchain / Xcode Command Line Tools;
- the existing `scripts/package-app.sh` packaging path;
- no Python package installation is required.

## Install

Clone the repository:

```sh
git clone https://github.com/IT-gMA/oMLX-Splash-Control-Wrapper.git
cd oMLX-Splash-Control-Wrapper
```

Preview the fresh installation before writing:

```sh
./scripts/install.sh --dry-run --json
```

Build the signed local app:

```sh
./scripts/package-app.sh
```

Install the companion-owned payload and place the app in `/Applications`:

```sh
./scripts/install.sh \
  --system-app \
  --app-bundle "$PWD/.build/package/Splash-Control.app" \
  --json
```

The installer writes under `~/.omlx/splash-control/` and the selected
application directory. It refuses conflicting existing companion-owned files,
records the previous Splash launcher, and does not edit oMLX settings or shell
startup files during installation.

To install the optional `omlx splash-*` dispatcher, use
`--install-dispatcher`. Adding its directory to `PATH` remains a separate user
action.

For the exact install, app-swap, activation, uninstall, and rollback procedure,
see [installation and rollback](docs/rollback.md).

## Native app

Open **Splash Control.app** and select an exact oMLX model from the searchable
library.

- **Model library:** one searchable list of the checkpoints the running oMLX
  server positively confirms can use Splash, including eligible models with no
  saved Splash assignment. Incompatible models, draft-only helpers, targets
  missing a required DFlash2 draft, virtual utilities, and unverified rows stay
  hidden here but remain visible in oMLX Admin; hiding a row never unloads it,
  and a hidden loaded model still blocks a competing Load and can be unloaded
  from the detail area. Load requires live Splash eligibility. oMLX routes
  eligible GGUF models with no saved assignment automatically; when an explicit
  assignment is needed, Load asks before saving it through oMLX. The app does
  not download drafts.
  After oMLX discovers a newly added checkpoint, refresh the model library.
- **Overview:** exact ID, engine, format, architecture, checkpoint path, and
  capability evidence.
- **Memory:** save checkpoint-bound MoE and PLE policies.
- **Runtime:** read-only status, pressure, lifecycle, and launch evidence.
- **Launch CLI:** inspect and copy the resolved argument-safe command.
- **Integration:** local Doctor checks and explicit update checks.

Open **Settings** with **⌘,** to choose the model sort order, refresh on launch,
Runtime polling interval, last-tab restoration, or routine Load confirmation.
Press **⌘⌥H** to open the in-app Help. The
[user guide](docs/user-guide.md#settings-and-keyboard-shortcuts) describes the
defaults and which actions still require confirmation.

The toolbar exposes the lifecycle action for the selected model:

- idle model confirmed eligible by oMLX: **Load**;
- loaded model: **Unload**;
- another model loaded or loading: a blocker panel with **Stop & Unload**.

The selected action morphs into a compact progress indicator while oMLX is
processing the load or unload. First load without a saved memory policy binds
the exact checkpoint and preserves the upstream memory arguments. Context and sampling are intentionally absent
from this UI; configure them in oMLX.

## CLI quick start

Dry-run and inspect before a live load:

```sh
omlx-splash catalog --json
omlx-splash inspect --model MODEL_ID --json
omlx-splash serve --model MODEL_ID --dry-run --json
omlx-splash doctor --json
```

Read the current checkpoint-bound policy:

```sh
omlx-splash policy --model MODEL_ID --json
```

Save a 70% expert-resident + PLE-streaming policy using the returned config
fingerprint:

```sh
omlx-splash policy \
  --model MODEL_ID \
  --moe-ssd-offload 70% \
  --ple-ssd-offload \
  --expected-fingerprint FINGERPRINT \
  --save \
  --json
```

Activate the wrapper only if necessary, then load through oMLX:

```sh
omlx-splash serve --model MODEL_ID --auto-activate --json
```

Unload an idle model, or explicitly stop its active requests first:

```sh
omlx-splash unload --model MODEL_ID --json
omlx-splash unload --model MODEL_ID --stop-active --json
```

The generated command reference is [docs/cli.md](docs/cli.md). Installed
offline help is available through `omlx-splash help overview`.

## Policy semantics

**Percentage means resident, not offloaded.**

- `70%` keeps 70% of the verified routed-expert bytes resident and streams the
  remainder through Splash's SSD-backed store.
- `PLE enabled` uses `--ple-memory auto` for the complete supported N-gram
  table with Splash-managed host row caching.
- `off` for either store means fully resident, not disabled inference.
- A fixed expert request strictly above 95% resolves to fully resident only
  after a memory-fit check; exactly 95% remains streaming.
- MoE and PLE are independent. Unsupported PLE on an otherwise supported MoE
  model is omitted without blocking the valid expert policy.
- Unknown tensor geometry or an unverified store layout fails closed.

Saved preferences apply on the next load. They are bound to the exact
checkpoint fingerprint and are never written into oMLX's per-model settings.

## Safety and rollback

Key safety properties:

- loopback-only oMLX traffic; redirects are not followed;
- bearer credentials remain in-process and are never written to companion
  state, argv, JSON, or logs;
- config and backups use owner-only permissions;
- symlink and path-boundary checks protect companion and checkpoint files;
- `execve`-style argv execution prevents shell interpolation;
- all protected upstream Splash arguments are preserved;
- wrapper registration edits one oMLX global setting and no per-model file;
- failed activation/load restores only the previous launcher field;
- uninstall refuses to remove an installed launcher while it is registered.

Rollback restores the prior `integrations.splash_path`, restarts oMLX through
the normal lifecycle, verifies the original executable, and then removes only
companion-owned files. See [rollback](docs/rollback.md) and
[security](docs/security.md).

## Development

No Python dependencies need to be installed:

```sh
PYTHONPATH=src python3 -m unittest discover -s tests -q
PYTHONPATH=src python3 -m splash_control.docs --check
swift test --package-path macos/SplashControl --disable-sandbox
```

Build and rehearse installation:

```sh
./scripts/package-app.sh
PYTHONPATH=src python3 scripts/rehearse.py \
  "$PWD/.build/package/Splash-Control.app"
```

Implementation rules:

1. Add behavior and its fixture to the Python core first.
2. Keep policy resolution pure and deterministic.
3. Keep Swift as a JSON consumer, not a second resolver.
4. Treat upstream flags, API schemas, and tensor layouts as verified
   contracts, not assumptions.
5. Regenerate `docs/cli.md` after CLI parser changes.
6. Preserve oMLX-owned context, sampling, and lifecycle state.

See [developer guide](docs/developer-guide.md),
[contracts](docs/contracts.md), and
[implementation specification](IMPLEMENTATION_PLAN.md).

## Documentation

- [User guide](docs/user-guide.md)
- [Developer guide](docs/developer-guide.md)
- [Architecture](docs/architecture.md)
- [CLI reference](docs/cli.md)
- [Compatibility matrix](docs/compatibility.md)
- [Integration contracts](docs/contracts.md)
- [Maintenance](docs/maintenance.md)
- [Security](docs/security.md)
- [Troubleshooting](docs/troubleshooting.md)
- [Installation and rollback](docs/rollback.md)
- [Session implementation report](docs/session-implementation-2026-12-12.md)
- [Progress](PROGRESS.md)
- [Verification reports](reports/verification/)

## Known limits

- Only the documented oMLX `0.8.6rc1` / Splash `1.8.0` pairing is
  compatibility-validated. New upstream pairs require the maintenance workflow.
- Actual routed-expert/PLE runtime residency counters are not yet exposed
  reliably by the tested child status path, so the project reports
  `runtime_residency_verified: false`.
- The project does not add context controls or compensate for an upstream
  planner limitation. oMLX owns that behavior.
- The app is locally signed, arm64, and intended as an explicit companion
  installation rather than a notarized general-distribution package.
