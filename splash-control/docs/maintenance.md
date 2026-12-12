# Splash Control maintenance guide

Companion version `0.1.0` · Tested pair: oMLX `0.8.6rc1` (commit `9f86abb`) +
Splash `1.8.0` (commit `9075511`) · Apple Silicon macOS.

Splash Control depends on **two independently evolving upstreams**. A new
oMLX can change its launcher, settings schema, staged identity, CLI, or
memory planner; a new Splash can change flags, units, tensor loaders, or
telemetry. Never assume a nearby version is compatible.

## Read-only release check

```sh
omlx-splash update --check --json
omlx-splash update --check --offline --json   # labelled cache only, no network
omlx-splash update --check --include-prereleases --json
```

The checker queries only the two official public GitHub release endpoints,
filters drafts, and reports installed / last-tested / latest stable / latest
prerelease separately per project. It never installs, restarts, downloads
models, or sends local configuration. A partial failure (one upstream
unreachable) is reported per-project, not as a global failure. A new release
is **untested** until the steps below pass.

## Upgrade procedure (manual, approval-gated)

1. Record current state: companion commit, `omlx-splash doctor --json`,
   config schema, active model/request state, backup provenance. Preserve
   uncommitted work; no destructive resets.
2. Run the release check. Fetch release notes for both candidates, including
   intervening releases when skipping versions. Fetch source at exact
   tags/commits into a read-only reference area — never over the installed
   app. Fetching source is not installing it.
3. Diff contracts: oMLX CLI parser/help collisions, settings schema and
   profile merge, `splash_path` probe and argv composition, staged repo ID,
   admin routes/auth, context/memory accounting; Splash `serve --help`,
   `--expert-memory`/`--ple-memory` names and units, supported checkpoint
   layouts, planner, `/status` semantics. Check oMLX discussion #5128 and
   issue #6308 for actual resolution status.
4. If upstream now forwards a memory flag, upstream wins per-field; the
   wrapper must never duplicate it. If upstream adds a colliding
   `splash-*` command, official ownership wins: disable that dispatcher
   alias, keep canonical `omlx-splash`, and report via doctor.
5. Add contract fixtures for the new pair, update `compatibility/`, the CLI
   registry/help, and docs. Keep the old tested pair working where feasible.
6. Validate: full Python suite, Swift build/test, fake-CLI help tests,
   release-checker mocks, installer rehearsal in a temporary HOME. Label
   fixture results as fixtures — never as live validation.
7. Only with explicit approval: install the candidate upstream through its
   official mechanism during an idle window, re-run doctor, capture baseline
   vs candidate evidence, and keep the rollback path (`docs/rollback.md`)
   ready before any live model load.

## Reusable maintenance prompt

```text
You are maintaining Splash Control for oMLX. Read docs/maintenance.md,
docs/contracts.md, and docs/compatibility.md first. Run
`omlx-splash update --check --json`, then fetch official release notes and
source at exact tags for oMLX and Splash. Diff CLI, settings schema, staged
identity, argv, admin API, and Splash flags/units against the tested pair.
Do not install or activate anything. Propose minimal companion changes with
fixtures and tests, update compatibility records, and wait for approval
before any live change.
```

Offline copy: this file ships in the repository and is available via
`omlx-splash help maintenance` when the companion is installed from this
source tree. No network is required to read it.
