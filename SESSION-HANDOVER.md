# Session handover

Use `Splash-Control-Review` for the reviewed code. Its history starts from
Copilot checkpoint `5f13cba`. See [verification and readiness](reports/verification/2026-12-12-audit.md),
[contracts](docs/contracts.md), [compatibility](docs/compatibility.md), and
[rollback](docs/rollback.md).

The next approval concerns the real install and wrapper registration. Prepare
the exact manifest and an idle window. The later Qwen4 load needs a separate
decision on memory headroom, the requested 524,288-token context, and a short
smoke test. The isolated rehearsal covers executable paths and rollback, and
the native fixture covers safe offline controls.
