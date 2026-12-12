# Splash Control architecture

## Components

```text
SwiftUI app ──argv JSON──▶ omlx-splash CLI ──▶ resolver + metadata + catalog
                              │                      │
                              │                      └─▶ oMLX admin API (loopback)
                              ▼
                    checkpoint-bound policy ──▶ wrapper (launcher)
                              │                      │
                              └──────────────▶ real Splash (execve, argv preserved)
```

- **Canonical core (Python, stdlib only)** — `resolver.py` (pure policy),
  `metadata.py` (bounded safetensors/GGUF header inspection), `catalog.py`
  (exact discovery + settings/profile resolution), `config.py` (schema-v1
  owner-only config), `managed.py` (staged identity and launch records),
  `launcher.py` (pure argv planner), `wrapper.py` (launcher entry point),
  `client.py` (loopback oMLX client), `service.py` (inspection service),
  `cli.py` (`omlx-splash`), `dispatcher.py` (optional `omlx` dispatcher),
  `updates.py` (read-only release checker), `installer.py` (companion-owned
  file installation/rollback), `docs.py` (generated CLI reference).
- **SwiftUI companion** — renders CLI JSON only. It contains no resolver, no
  shell execution, and no HTTP client of its own; every action is an argv
  array to the installed `omlx-splash` binary.
- **Official oMLX** — unchanged server, auth, scheduling, model lifecycle,
  and Splash child supervision. The companion never starts a competing
  server and never kills a Splash child directly.

## Identity and state

Models are keyed by exact oMLX model ID plus a checkpoint fingerprint
(index/config/header statistics), never by display name or substring. The
staged Splash repo ID uses oMLX's pinned `splash_repo_id` algorithm
(`omlx/<slug>-<sha1[:8]>`, optional documented `:variant` suffix).

The companion saves a policy against the exact checkpoint fingerprint. On each
child start, including supervised restarts, the wrapper verifies the staged model
and the installed upstream fingerprints, reads the effective stored settings, and
adds only memory flags that upstream does not own. Unsaved models pass through.
A small launch record captures proposed arguments and forwarded context before
exec. The CLI checks the current model state and the record after a load request.

The pinned oMLX admin API supplies no request identifier to its child launcher.
Per-invocation overrides are available in a dry run. A live load uses the
persistent checkpoint-bound policy so an independent load cannot claim another
caller's temporary settings.

## Ownership boundaries

- Companion-owned: `~/.omlx/splash-control/` (config, launcher, bin, runtime
  state, upstream cache, backups), `~/Applications/Splash Control.app`.
- Read-only upstream: `/Applications/oMLX.app`, `/opt/homebrew/bin/splash`,
  checkpoint files, oMLX settings JSON (read allowlisted fields only).
- The installer never edits `~/.omlx/settings.json` or shell startup files.
  Registering the wrapper (`integrations.splash_path`) and any PATH change
  are separate, explicit, reversible user actions — see `docs/rollback.md`.

## Known upstream limitation

oMLX's planner fixes memory/context reservations *before* the Splash child
launches, so the wrapper cannot increase the reservation or restore a cap
oMLX removed. The companion therefore refuses unsafe fully-resident loads
without a verified fit and reports requested vs effective context honestly
instead of circumventing the guard. Native MLX models are unaffected.
