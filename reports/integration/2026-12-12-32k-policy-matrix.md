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

| Check | Status |
| --- | --- |
| Canonical staged app/package | PASS |
| Shared 32K policy dry-run fixture | PASS |
| Real oMLX child launch | NOT RUN |
| Actual forwarded context | NOT RUN |
| Actual expert/PLE argv receipt | NOT RUN |
| Runtime expert residency | NOT RUN |
| PLE backing/row cache | NOT RUN |
| Inference completion | NOT RUN |
| Swap and memory observations | NOT RUN |

The installed `/Applications` app and live wrapper were not changed because
the system Applications write was denied by the active sandbox. Therefore the
table above is fixture/dry-run evidence only and must not be presented as live
residency or inference evidence.
