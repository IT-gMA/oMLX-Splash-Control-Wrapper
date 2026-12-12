# Splash Control lifecycle and context follow-up

12 December 2026, Perth. Verified in the canonical `oMLX Splash Wrapper
Implementation` checkout from the `d0d12da` lifecycle baseline, with the
audited lifecycle patch integrated into the canonical working tree.

| Check | Result |
| --- | --- |
| Python | 93 passed with 10 subtests. Mock HTTP, activation, blocking, stale-409, context-projection and lifecycle checks ran. |
| Swift | Six tests passed, including target-scoped lifecycle progress. |
| Fixture native app | A loaded native model blocked Load. Stop & Unload cleared the blocker without starting the target. A second explicit confirmation loaded the target through the fixture CLI. The toolbar Unload released it. MarkItDown stayed available throughout. |
| Spinner | Visually inspected during the live Qwen4 load. The Play icon morphed into the progress indicator inside the existing rightmost action pill; the independent leading container was absent. The model was then unloaded and returned to Idle. |
| Context projection | Requested Context and context controls are absent. Status, inspection and launch output suppress context, including fields from older launch records. Wrapper tests preserved a 449,536 upstream cap, a lower cap and the absence of a cap without editing oMLX settings. |
| Package and rollback | The final ad hoc signed arm64 app passed strict signature verification. The temporary-home rehearsal exercised installed commands and rollback. |
| Live inference | PASS as a targeted Qwen4 lifecycle smoke, separate from fixture and dry-run evidence. Actual routed-expert/PLE runtime residency counters were not exposed and remain unverified. |
| Final native GUI load | PASS on the installed `/Applications` app. With the wrapper already registered, one GUI Load confirmation loaded Qwen4. |
| Auto-activation from direct Splash | PASS in the preceding installed-app run with the same Python payload: one GUI Load activated the wrapper and restarted idle oMLX. |
| Context ownership | PASS. oMLX retained `max_context_window: 800768`, `/v1/models/status` reported 800,768, the Splash parent omitted `--max-context`, and native Splash received `auto`. |
| Stale-failure recovery | PASS by focused unit test; the live UI also surfaced the prior 409 and the final revision refreshed `/admin/api/reload` once before retrying. |
| Native GUI unload | PASS. The selected Qwen4 model changed from Loaded to Idle/unloaded through the app's Stop & Unload confirmation. |
| Spinner upgrade | PASS. The final signed app was installed from `/Applications` with a reversible app-only backup at `~/.omlx/splash-control/backups/spinner-upgrade-20261212-184803`. |

Normal GUI loads use the existing registration. Explicit CLI registration
changes only the Splash launcher path and can restart an idle server. The
wrapper's managed arguments stay limited to expert memory and PLE. A brief
confirmation poll handles a queued unload, and the UI can refresh the catalog
after the poll expires. The guard serializes companion operations locally.
Independent oMLX clients retain their own lifecycle access.

## Final installed-app verification

The final installed revision was driven with Computer Use after a reversible
same-manifest app upgrade. The wrapper was already registered for this last
smoke; auto-activation from direct Splash had passed separately with the same
installed Python payload. Qwen4's saved oMLX setting remained 800,768 before,
during and after the load. The installed Python payload and offline docs
already matched the canonical source byte-for-byte and were left in place.
The upgrade backup is:

```text
~/.omlx/splash-control/backups/final-upgrade-20261212-182857
```

The runtime launch receipt contained only:

```text
--expert-memory 12683575296 --ple-memory auto
```

The Splash parent command did not contain `--max-context`; its native child
received `auto`, while oMLX `/v1/models/status` continued to report 800,768.
The GUI showed no context row and changed its toolbar action from Load to
Unload. Stop & Unload returned the model to Idle, left MarkItDown available,
and did not alter per-model context. Final oMLX state was healthy, loaded
count zero, active requests zero and waiting requests zero. The companion
configuration retained all model offload policies but no longer contained the
ignored Inkling `max_context_window` field.

The source-only fix for the earlier 409 is bounded: only an oMLX response
whose detail says that the model is unavailable after a previous load failure
causes one model-catalog refresh and one retry. All other 409 conditions remain
visible errors.

## Requested Context display removal

The rebuilt Overview displayed routed experts and PLE capabilities for an
isolated model whose oMLX setting was 449,536 tokens. The Requested Context row
and its value were absent. The CLI suppresses context fields in status,
inspection, and load output, including fields from older launch records.

The launcher tests verified that the original launch arguments passed through
with an oMLX context cap of 449,536, a lower cap of 32,768, and no cap. In all cases
only the expert and PLE flags were appended and the oMLX model settings file
remained byte-for-byte intact. The final Python suite passed 93 tests plus 10
subtests. All six Swift tests, generated-docs and diff checks, strict bundle
signature verification, and the temporary-home install and rollback rehearsal
passed.
