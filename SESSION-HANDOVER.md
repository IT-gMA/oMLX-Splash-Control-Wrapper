# Session handover

Continue in the canonical `oMLX Splash Wrapper Implementation` repository.
Preserve concurrent user changes. The lifecycle and context follow-up started
from `d0d12da` and the interrupted edits in that checkout.

The app now offers oMLX-backed Unload and refuses to start another inference
model while one is loaded or starting. Configure context and sampling in oMLX
and send supported overrides to its OpenAI-compatible API. The wrapper adds
only MoE and PLE arguments. Its optional activation changes only
`integrations.splash_path`.

Run the Python and Swift suites, the CLI docs drift check, and the signed app
and temporary-home rehearsal in the [developer guide](docs/developer-guide.md).
The updated native bundle and Python payload are paired. Updating the live
install and the targeted live smoke are complete; their evidence remains
separate from the isolated fixture and dry-run results below.

## 12 December 2026 continuation

- Integrated the verified lifecycle/context patch into the canonical checkout.
- Native Load auto-activates the installed wrapper without changing
  `model_settings.json` or owning context.
- Requested Context display, controls, receipt fields and CLI output were
  removed.
- Native Unload and Stop & Unload are available for loaded models.
- A one-time stale-failure refresh handles the specific oMLX 409 condition.
- Final installed-app Qwen4 GUI evidence preserved `max_context_window:
  800768`; oMLX runtime status reported 800,768, Splash launched in `auto`
  context mode, and only expert/PLE flags were forwarded.
- The final app rebuild is installed under `/Applications`; strict signing and
  the temporary-home upgrade rehearsal passed. The live upgrade backup is
  `~/.omlx/splash-control/backups/final-upgrade-20261212-182857`.
- The final native GUI smoke loaded and unloaded Qwen4. It left Qwen4 Idle at
  saved/runtime context 800,768, zero active/waiting requests, and only virtual
  MarkItDown loaded. The installed companion config contains no legacy context
  field.
- The final toolbar polish removed the independent spinner container. The
  selected model's rightmost Load/Unload action now morphs in place to a small
  progress indicator with a smooth transition. The app-only upgrade backup is
  `~/.omlx/splash-control/backups/spinner-upgrade-20261212-184803`.
