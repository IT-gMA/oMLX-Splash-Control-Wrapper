# Splash Control 32K policy matrix — 2026-12-12

## Test request

Use the same explicit policy for all Splash models:

- Context request: 32,768 tokens
- Expert policy: 70% resident routed-expert bytes
- PLE policy: SSD offload / automatic row cache

The same request must omit unsupported fields without throwing.

## Fixture result

| Exact model | Capabilities | Expected forwarded flags | Fixture status |
| --- | --- | --- | --- |
| `Qwen4-35B-A3B-oQ4e-mtp` | MoE + PLE | `--expert-memory 12683575296 --ple-memory auto` | PASS |
| `Inkling-2-Mini-oQ4e-mtp` | MoE, no PLE | `--expert-memory 9631604326`; no PLE flag | PASS |
| `Qwen3.8-27B-oQ3e-mtp` | Dense, no PLE | No expert or PLE flags | PASS |

The exact three-model matrix is exercised in
`tests/test_resolver_policy.py`, with `external_engine: splash` and
`max_context_window: 32768`. Additional operation tests verify that identical
unsupported policy values can be saved with the checkpoint fingerprint and
carried through the live-load decision without a compatibility error.
The full fixture suite executed 80 Python tests (78 passed, 2 loopback skips);
all 4 Swift tests and the signed-app installation rehearsal also passed.

Unknown capability remains fail-closed. This exception applies only to a
confirmed unsupported feature on a model assigned to Splash.

## Live evidence

An approved 32K window was executed through the installed wrapper. oMLX was
idle before activation, all three target models were unloaded, and exact
`settings.json` / `model_settings.json` backups were restored byte-for-byte
after the test.

| Check | Status |
| --- | --- |
| Canonical staged app/package | PASS |
| Shared 32K policy dry-run fixture | PASS |
| Real oMLX child launch | PASS |
| Actual forwarded context | PASS — 32,768 for all three |
| Actual expert/PLE argv receipt | PASS — capability-specific receipt shown below |
| Runtime expert residency counters | NOT RUN — Splash child status counters were not exposed through a verified companion API |
| PLE runtime backing/row-cache counters | NOT RUN — launch receipt and argv semantics only |
| Inference completion | PASS — all three returned a visible final answer |
| Swap and memory observations | PASS — `pressure_level: ok`; no swap growth during the model test sequence |

| Exact model | Actual launch receipt | Completion | Result |
| --- | --- | --- | --- |
| `Qwen4-35B-A3B-oQ4e-mtp` | `--expert-memory 12683575296 --ple-memory auto`, context 32768, budget 26,489,158,062 | `7` | 28 completion tokens in 580.1 ms; `pressure_level: ok` |
| `Inkling-2-Mini-oQ4e-mtp` | `--expert-memory 9631604326`, context 32768, budget 20,943,970,219; no PLE flag | `1` | 45 completion tokens in 2,064.6 ms; `pressure_level: ok` |
| `Qwen3.8-27B-oQ3e-mtp` | No expert or PLE flags, context 32768, budget 19,953,363,391 | `7` | 36 completion tokens in 730.4 ms; `pressure_level: ok` |

The Qwen4 parent/server argv normalized the PLE `auto` value away when
constructing the native worker command. The wrapper launch receipt still
records `--ple-memory auto`, and Splash's parser defines `auto` as its
automatic/default row-cache policy. This proves launch intent and forwarded
semantics, not runtime PLE page residency.

## Restoration

- Restored `integrations.splash_path` to `/opt/homebrew/bin/splash`.
- Restored Qwen4 context to 524,288.
- Restored Inkling context to 465,920.
- Restored dense Qwen3.8 to its original unset context.
- Verified both restored files against the original SHA-256 values.
- Restarted oMLX; no test model was loaded, active, or queued.
- Final swap usage was 348.06 MiB, below the 356.06 MiB pre-test baseline.

The signed Splash Control app remains installed in `/Applications`; the
companion payload and saved per-model policies remain under
`~/.omlx/splash-control/`. Native Finder/Dock/Cmd-Tab and app-window inspection
were not performed by Computer Use because macOS TCC had not granted the hidden
`Copilot Computer Use.app` helper identity.
