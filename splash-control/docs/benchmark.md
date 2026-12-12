# Splash Control benchmark methodology

Status: **not run**. No benchmark numbers are claimed by this document.
Live benchmarking requires explicit approval, an idle machine, and the
guardrails below.

## Principles

- Same checkpoint/revision, prompts, generation parameters, concurrency,
  KV/activation settings, draft model, software versions, and cache state
  for baseline vs companion runs.
- Separate cold TTFT/prefill from warm prefix reuse. Report decode tok/s,
  total latency, actual output token counts, planned context, peak memory,
  and swap delta.
- At least 3 repetitions when feasible; report median and range, plus
  thermal/power conditions. Never clear the global cache to manufacture a
  cold result; use unique prompts or documented isolated runs.
- Record expert-store and PLE counters from Splash runtime status/logs.
  Header-math estimates are not measurements.

## Suggested matrix (after fit checks)

| Case | Policy | Purpose |
| --- | --- | --- |
| Baseline | Upstream passthrough | Reference behavior |
| Inherited | Qwen4 70% resident + PLE auto | Default migration path |
| Explicit | 85% / 95% resident | Residency sensitivity |
| Dense control | Qwen3.8 passthrough | No-injection verification |

Start with short prompts. Progress to 8K → 32K → 128K context only if each
step is stable. No 524288-token stress test without specific approval.

## Stop conditions

Stop immediately on: memory-pressure warnings, rapid swap growth, capacity
errors, inference instability, or a large silent context reduction.
A short smoke completion never proves full-context operation.
