# Splash Control user guide

Splash Control is a native macOS companion for oMLX's Splash external engine.
It does not replace oMLX, start a second inference server, or change the
public oMLX endpoint. It resolves PLE (N-gram table) and routed-expert memory
policy, then hands the verified flags to the official oMLX → Splash lifecycle.

Tested pair: oMLX `0.8.6rc1` + Splash `1.8.0` on Apple Silicon macOS.
Companion version: `0.1.0`.

## Main window

Click the **Doctor** stethoscope to open a read-only report on the companion
configuration, local oMLX connection, wrapper registration, installed versions,
and official CLI. Registration on disk does not prove the running oMLX server
uses the wrapper. Use **Run Again** to refresh the report.

The sidebar sorts by model name (A–Z or Z–A) and can filter by checkpoint
format and model architecture. Loading a model does not move it. Right-click
a row to request Load or Unload, inspect saved oMLX sampling overrides,
refresh that model’s information, or copy its run command.
Long variant-bearing names wrap in the sidebar, while the exact oMLX ID remains
available in the Overview table, copy paths, and accessibility text.
Press **⌘S** to hide or show the sidebar; the native toolbar control and View
menu command use the same state.

Splash Control reads the local gateway port from oMLX’s settings rather than
assuming port 8000, and uses oMLX’s loopback HTTP listener when public TLS is
enabled. It follows oMLX’s discovered model paths; changing the model directory
in oMLX does not require configuring a second directory in Splash Control.
When the gateway is down, use the connection controls to open oMLX or start
its gateway. The library refreshes once it reconnects.

- **Sidebar** — one searchable list of the models the running oMLX server
  positively confirms can use Splash, including eligible models with no saved
  Splash assignment. Incompatible models, draft helpers, targets missing a
  required draft, virtual utilities, and unverified rows are hidden here but
  remain visible in oMLX Admin; hiding a row never unloads it. Exact oMLX
  model IDs are shown; display names are never used as identity.
- **Overview** — exact ID, engine, format, architecture, checkpoint path,
  capability evidence (routed experts / PLE table), and exact byte counts from
  bounded checkpoint-header inspection. Use the copy icon beside **Exact ID**
  to copy the oMLX model ID, or the folder icon beside **Path** to open the
  saved model folder in Finder.

The model header replaces the redundant ID subtitle with **View on Hugging
Face** when oMLX provides a valid qualified `owner/repository` display name.
Opening it uses the Mac's default browser. Local or unqualified display names
remain explicitly unavailable rather than producing a guessed URL.
- **Memory** — aligned per-field policy controls, followed by requested versus
  resolved evidence and a separate Preview/Save/Reset/Apply action area.
- **Runtime** — read-only oMLX status JSON, refreshed at the interval in Settings
  only while the tab is visible and the app is active. Missing metrics stay
  “unknown”, never zero.
- **Launch CLI** — the resolved `omlx-splash serve` command as separate argv
  values (no shell interpolation), with copy and dry-run actions.
- **Integration** — local doctor checks and model refresh. Upstream release
  checking is a separate explicit CLI action (`omlx-splash update --check`).

Opening the app does not load any models. **Load** requests the official oMLX
load route and normally asks first. If another inference model is loaded or
loading, the app lists the blocking model. **Stop & Unload** asks oMLX to cancel that model’s
active requests and release it. Wait for the unload to finish, then use **Load**
again. The toolbar also offers **Unload** for the selected loaded model.
Built-in utilities such as MarkItDown are excluded from the inference-model check.

## Settings and keyboard shortcuts

Open **Splash Control → Settings** with **⌘,**. These preferences persist on
this Mac and do not edit oMLX settings.

| Setting | Default | What it does |
| --- | --- | --- |
| Sort models by name | A to Z | Sorts the library by name; choose A to Z or Z to A. |
| Refresh library automatically on launch | On | Loads the live catalog at startup. When off, use **Refresh** or **⌘R** to populate the library. |
| Runtime polling interval | 5 seconds | Choose 2, 5, 10, or 30 seconds. Runtime polls only while its tab is visible and the app is active. |
| Reopen the last inspector tab | Off | Returns to the last tab used in a previous session instead of opening Overview. |
| Confirm before loading a model | On | Turn off to skip routine Load confirmation. Unsaved Memory edits and a required saved Splash engine assignment still prompt. Unload and **Apply & Reload** still require confirmation. |

The **Connection** tab shows the address detected from oMLX, the effective Splash Control address, reachability, and whether lifecycle actions are allowed. It can temporarily override only the companion's loopback HTTP address. The override accepts `localhost`, `127.0.0.1`, or `::1` with a port from 1 to 65535. It never changes oMLX's listener configuration. An address that differs from the detected oMLX gateway keeps Load and Unload actions disabled. **Use Automatic** removes the override and follows oMLX settings again.

Connection status and the read-only Check/Copy actions are grouped separately
from Apply Override and Use Automatic. Invalid input, connection progress, and
action errors appear beside the section that produced them.

Press **⌘S** to toggle the model sidebar, **⌘⌥H** to open Splash Control Help,
**⌘,** for Settings, or **⌘R** to refresh. Help remains an offline split-view
reference with semantic article sections, selectable command examples,
body-text search, and a clear no-results recovery action.

## Memory policy

Percent means **resident**, not offloaded.

### Routed experts (MoE)

- **Inherit** — use the effective oMLX per-model setting. A stored native
  `false` is *not* silently activated: it was inert under Splash, so the
  companion requires per-model opt-in (`inherit_approved`) before resolving
  it to fully resident. Until then the model passes through unchanged with a
  migration warning.
- **Percentage (5–95%)** — that fraction of the *actual routed-expert tensor
  bytes* stays resident; the rest streams from SSD. The denominator is the
  sum of routed-expert tensor extents (weights, scales, biases, global
  scales), never total checkpoint size.
- **Fixed size** — binary units (`G`/`GiB` = 2³⁰, `M`/`MiB` = 2²⁰) or decimal
  (`GB` = 10⁹) are accepted and never conflated. A fixed request **strictly
  above 95%** of routed-expert bytes resolves to fully resident (`off`) only
  after a memory-fit check; exactly 95% stays streaming.
- **Auto** — delegate to Splash (`--expert-memory auto`).
- **All resident** — `--expert-memory off`. Live loads are blocked until
  memory fit is verified.

### N-gram table (PLE)

- **Inherit / Enabled** — the entire supported table is SSD-backed with an
  automatic in-memory row cache (`--ple-memory auto`). This is not zero RAM:
  the row cache, working buffers, and macOS file cache still use memory.
- **Disabled** — fully resident table (`--ple-memory off`), subject to fit.
- Models without a verified PLE table never receive PLE flags. Unknown
  capability fails closed: no flag is invented.

Expert and PLE policies are independent. If a future oMLX forwards either
flag itself, the upstream value wins for that field and the companion never
duplicates it.

Confirmed unsupported fields are intentionally inert. The same saved policy
can request 70% expert residency plus PLE SSD offload for several Splash
models: a non-PLE MoE model keeps the expert flag and omits PLE, while a
dense model omits both. Saving and loading those checkpoint-bound preferences
records `expert_not_applicable` / `ple_not_applicable` warnings instead of
failing. Unknown capability remains fail-closed.

## Precedence

Protected upstream arguments → explicit dry-run override (CLI/GUI) → saved
companion model override → effective oMLX model/profile settings → global
Splash values already in the actual launch argv → Splash defaults.

Saved companion preferences live in `~/.omlx/splash-control/config.json`
(owner-only). They never rewrite oMLX's own settings files. **Save** applies
on next load only; changing policy for a loaded model requires an explicit
unload/reload through oMLX.

## Dry run first

Always preview before a live load:

```sh
omlx-splash serve --model Qwen4-35B-A3B-oQ4e-mtp --dry-run --json
omlx-splash inspect --model Qwen4-35B-A3B-oQ4e-mtp --json
omlx-splash status --json
omlx-splash doctor --json
```

Dry run reads checkpoint headers and settings only. It writes no state and
loads nothing.

## What the app cannot do

- Set context and default sampling under the model’s Sampling Parameters in
  oMLX. Send supported per-request parameters to oMLX through its OpenAI-compatible
  API. Splash Control preserves the launch arguments supplied by oMLX.
- It cannot add controls to the official oMLX dashboard. Native Memory Saving
  controls remain greyed out while an external engine serves the model —
  that is expected; Splash Control owns those controls instead.
- The preview estimates resident bytes from checkpoint headers. Check Splash
  runtime status and logs for measured residency and hit rates.

## Save a policy before a real load

In Memory, choose the desired expert and PLE modes, then select **Save for next
load**. Edit and review the two settings independently. The opt-in for stored
oMLX memory preferences controls whether existing off settings can request full
residency. **Reset companion override** removes the saved record for the selected
checkpoint. **Apply & Reload** saves the record, checks the local integration and
current activity, and asks oMLX to reload when safe.

For the CLI, use the exact model ID and the configuration fingerprint printed by
`omlx-splash policy --model MODEL_ID --json`. Pass that value as
`--expected-fingerprint` with `--save` or `--reset`. Use
`--approve-inheritance` to opt in to an existing oMLX off setting.

For CLI unload, use `omlx-splash unload --model MODEL_ID` for an idle model.
Pass `--stop-active` to let oMLX cancel requests for that exact model first.
When oMLX queues teardown, the companion waits briefly and reports
`unload_requested` if the model is still loaded.

The native Load action and explicit CLI `serve --auto-activate` register the
companion launcher automatically when oMLX is idle. The activation changes
only `integrations.splash_path` and restarts oMLX through its official lifecycle
CLI. Context and all other model settings remain owned by oMLX. A successful
load keeps the wrapper registered; a failed load rolls the launcher path back.
