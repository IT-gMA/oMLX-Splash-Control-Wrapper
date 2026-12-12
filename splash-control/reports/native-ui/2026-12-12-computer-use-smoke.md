# Splash Control native UI smoke — 2026-12-12

## Method

Computer Use launched the installed application by its macOS identity:

`local.splash-control.omlx`

The native window was observed through Accessibility, and model selection,
inspector tabs, Memory previews, Load confirmation dialogs, Runtime polling,
Refresh and Integration Doctor were operated through the app UI.

The temporary 32K live configuration and smoke prompts were prepared outside
the companion because the current UI does not own those settings. All live
model-load decisions and launch requests were initiated by clicking **Load**
and **Load through oMLX** in Splash Control.

## Native UI result

| Check | Result |
| --- | --- |
| Launch `/Applications/Splash Control.app` | PASS |
| Read model catalog and exact model IDs | PASS |
| Select Qwen4 / Inkling / dense Qwen3.8 rows | PASS |
| Inspect 70% expert residency in Memory | PASS |
| Confirm Inkling PLE resolves to `not_applicable` | PASS |
| Confirm dense Qwen3.8 resolves both features to `not_applicable` | PASS |
| Load each model through the native confirmation dialog | PASS |
| Observe 32K launch receipt and policy in Runtime | PASS |
| Observe healthy memory-pressure state while loaded | PASS |
| Run Doctor in Integration after restoration | PASS |
| Unload from Splash Control UI | NOT AVAILABLE |

## UI-driven launch receipts

| Model | Receipt |
| --- | --- |
| Qwen4 | pid 22187, context 32768, `--expert-memory 12683575296 --ple-memory auto` |
| Inkling | pid 23513, context 32768, `--expert-memory 9631604326`; no PLE flag |
| Dense Qwen3.8 oQ3e | pid 24668, context 32768, empty policy |

Each model returned a visible final answer: Qwen4 `7`, Inkling `1`, and
dense Qwen3.8 `7`.

## UX findings and likely fixes

1. **No native Unload action.** The toolbar exposes Load but no Unload, and no
   loaded-state equivalent is available. Sequential model testing required the
   installed `omlx-splash unload` command. Add a confirmed **Unload** action
   for a selected loaded model, or automatically offer **Switch model** before
   loading another.
2. **Context is read-only in the app.** The Overview/Runtime views report the
   requested or advertised context, but no field can set 32K. Add an explicit
   checkpoint-bound context request with preview, save and restore controls.
3. **The app does not own wrapper activation.** It can report Doctor state and
   load once configured, but it cannot preview/activate/restore
   `integrations.splash_path`. Keep this gated, but add a documented activation
   workflow with backup/rollback.
4. **Runtime is an oversized raw JSON block.** The three-model catalog and
   receipts create a scroll area around 2,900–3,000 points tall and duplicate
   the JSON as AX text. Promote context, policy, memory pressure, current
   model and launch time into a compact summary; keep raw JSON in an
   expandable detail section.
5. **Unsupported controls remain visually enabled.** Inkling's PLE selector
   and dense Qwen3.8's expert/PLE selectors still appear selectable even
   though the resolver correctly returns `not_applicable`. Disable unsupported
   controls and label why, while preserving the saved request state for shared
   policies.
6. **Historical launch receipts can look current after restore.** The Runtime
   tab retained the old 32K `last_launch` while the idle model's advertised
   context returned to its original/default value. Label the receipt with a
   timestamp and “historical, model currently unloaded”.
7. **External unload/restart requires manual Refresh.** Runtime polling updates
   some state while the sidebar model list only reliably changed after
   Refresh. Refresh loaded-state rows automatically on lifecycle completion or
   at a low-rate interval.
8. **Confirmation sheets appear as separate untitled windows.** Human use was
   successful, but a background automation click could initially be consumed
   as focus activation. Give the confirmation a stable accessible window
   title/role and ensure the primary button is exposed directly.

## Restoration verified in the UI

After the final unload, the app's Doctor result showed:

- oMLX healthy at loopback port 8000
- config state OK
- wrapper `configured_on_disk: false`
- wrapper `current_server_verified: false`

The sidebar showed all inference test models idle and MarkItDown loaded.
No target model remained active or queued.
