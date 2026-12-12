# Splash model discovery and loading

12 December 2026 · Follow-up to the [implementation handover](session-implementation-2026-12-12.md).

## What changed

Splash Control now discovers compatibility from the running oMLX server rather
than a fixed list of checkpoints or model families. The native sidebar is one
searchable list of the models oMLX positively confirms can use Splash,
including eligible models with no saved Splash assignment. Incompatible
models, draft-only helpers, targets missing a required DFlash2 draft, virtual
utilities, and unverified rows are hidden from the sidebar but remain visible
in oMLX Admin and in the complete CLI catalog; hiding a row never unloads it,
and a hidden loaded model still blocks a competing Load and can be unloaded
from the detail area. Overview shows the saved engine and the compatibility
verdict separately, including the required draft repository when oMLX
supplies one.

Discovery uses the exact model ID and the `splash` verdict in oMLX's
`GET /admin/api/models` response. Native DFlash compatibility by itself does
not make a model eligible for Splash. A helper badge does not override a
positive Splash target verdict, since oMLX can also badge a checkpoint that
another model references as a helper. Offline or unusable compatibility data
is shown as unverified. When oMLX discovers a new checkpoint, refresh Splash
Control to see its verdict. New families use the same path once the installed
oMLX and Splash versions support them; a release announcement alone does not
change local eligibility.

## How Load and Reload work

The first discovery update still required a saved Splash assignment to enable
Load. That incorrectly disabled the button for
`Ternary-Bonsai-2.5-27B-PQ2_0`: oMLX had marked it eligible and could already
route the GGUF checkpoint to Splash.

The app and CLI now require a positive live Splash verdict to Load or Reload,
regardless of whether a saved assignment exists. The route is handled as follows:

| Model state | What Splash Control does |
| --- | --- |
| Eligible and assigned to Splash | Uses the existing oMLX route. |
| Eligible GGUF with no saved assignment | Uses oMLX's automatic Splash route without saving an assignment. |
| Eligible but needs an explicit Splash assignment | Asks before saving the selection through oMLX. The CLI equivalent is `serve --assign-splash`. |
| Incompatible, unverified, missing its draft, or a draft-only checkpoint | Does not request a load. |

When consent is given, the companion sends only `external_engine: splash` to
the official per-model settings endpoint. The assignment persists in oMLX,
which owns any active-profile reconciliation. The companion does not write
oMLX's model settings file directly or download drafts.

A first load without a custom memory policy binds the exact checkpoint
fingerprint and passes through oMLX's launch arguments without adding
memory-policy flags. An existing saved policy still requires a matching
fingerprint and verified capabilities. Splash compatibility does not imply
support for MoE or PLE controls. The wrapper still requires a fresh launch
receipt and oMLX's loaded status before reporting a successful new load.
Unload remains available for already-loaded models even if their compatibility
changes. Context, sampling, and child supervision remain with oMLX.

## Verification and installed state

- The live catalog reported **6 eligible targets and 3 draft helpers**.
- In the installed app, Bonsai's Load button enabled with **No saved
  assignment**. Load completed and produced a fresh wrapper receipt with no
  added arguments. The model was then unloaded through the official oMLX
  route; its engine assignment remained unset, MarkItDown stayed loaded, and
  oMLX reported healthy.
- **98 Python tests and 8 Swift tests** passed. The test suite covers the
  unassigned GGUF route, consent for explicit assignment, and rejection when
  live eligibility is missing or negative. Explicit assignment was exercised
  in tests, not by changing a live model's settings.
- The installed app passed strict signature verification and the
  temporary-home install and rollback rehearsal passed. The pre-load-fix
  app and payload are backed up locally under
  `~/.omlx/splash-control/backups/eligible-load-upgrade.4gGWjf`.

See the [integration contracts](contracts.md), [CLI reference](cli.md), and
[rollback guide](rollback.md) for operational details. The live smoke test
verified routing and lifecycle, not inference performance or memory residency.
