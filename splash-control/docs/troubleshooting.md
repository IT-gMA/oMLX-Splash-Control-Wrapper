# Splash Control troubleshooting

Start with `omlx-splash doctor --json` and `omlx-splash status --json`.
Neither loads a model nor writes state.

## Server offline / discovery unavailable

- `status` exits `4` (`server_unavailable`) when oMLX is not reachable on its
  configured loopback endpoint. Start oMLX normally; the companion never
  starts it for you.
- `inspect` falls back to exact local settings files and labels
  `catalog_source: offline_files` with a warning. Live discovery
  (`omlx_discovery`) is preferred whenever the server answers.

## Authentication

- The client reads the bearer key in-process from oMLX settings and sends it
  only to the loopback endpoint. It is never persisted by the companion,
  printed, or included in JSON output.
- If admin routes reject the credential, treat the live path as unavailable:
  use dry-run/inspect previews and load models from the official dashboard.
  Never disable auth or widen the listen address to work around it.

## Wrapper not active

Live `serve` fails closed with `wrapper_not_installed` /
`wrapper_not_active` until `~/.omlx/splash-control/launcher` exists and
`integrations.splash_path` points at it. That registration is a separate,
explicit step — see `docs/rollback.md`. Dry-run and inspect work without it.

## Unsupported or unknown checkpoint

- Confirmed dense/non-MoE or non-PLE checkpoints report `not_applicable`
  and receive no flags. That is correct behavior, not an error.
- Unknown capability (unrecognized architecture or tensor layout) fails
  closed for explicit overrides with a clear reason code. Do not guess a
  denominator from filename or parameter count.

## Migration warnings

“Inherited false … was not activated without per-model approval” means the
stored native setting was inert under Splash. Approve inheritance per model
in the companion config (`inherit_approved: true`) only after reviewing the
dry-run preview, or pass an explicit per-invocation override.

## Memory pressure / context reduction

- Fully resident (`off`) loads require a verified fit; otherwise the load is
  refused with `memory_preflight_unavailable`. Lower the resident fraction.
- If oMLX plans a much smaller context than requested, stop and decide.
  The wrapper cannot restore a cap oMLX removed, and must not circumvent it.
- Watch swap (`sysctl vm.swapusage`) during first live loads. Rapid swap
  growth is a stop condition, not a tuning opportunity.

## PATH / dispatcher conflicts

- Canonical `omlx-splash` always works without the optional dispatcher.
- If `omlx --help` does not show the extension section, the dispatcher is
  not first on PATH (or a shell alias/function shadows it). Doctor reports
  resolution; fix PATH manually — the companion never rewrites shell files.
- If upstream ever ships its own `splash-*` command, official wins and the
  colliding alias is disabled automatically in help output.

## Version mismatch

Unknown oMLX/Splash versions are not auto-validated. Run
`omlx-splash update --check --json`, then follow `docs/maintenance.md`.
Until revalidated, expect safe passthrough for unmanaged loads and blocked
explicit overrides.
