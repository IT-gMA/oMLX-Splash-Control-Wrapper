# Splash Control developer guide

## Repository map

```text
src/splash_control/   canonical Python core (stdlib only, Python ≥3.11)
macos/SplashControl/  SwiftUI companion (Swift tools 6.0, macOS 14+)
tests/                Python unit/integration tests (unittest style, pytest-compatible)
scripts/              install.sh / uninstall.sh (thin wrappers over installer.py)
docs/                 user, architecture, contracts, compatibility, maintenance, …
compatibility/        machine-readable tested-pair record
reports/              verification evidence
```

## Bootstrap and test

No dependencies to install. Use the system Python 3:

```sh
PYTHONPATH=src python3 -m pytest tests -q
cd macos/SplashControl && swift test
PYTHONPATH=src python3 -m splash_control.docs --check
```

Live read-only checks (no writes, no loads):

```sh
PYTHONPATH=src python3 -m splash_control.cli status --json
PYTHONPATH=src python3 -m splash_control.cli inspect --model <ExactID> --json
PYTHONPATH=src python3 -m splash_control.cli serve --model <ExactID> --dry-run --json
```

## Rules

- The resolver is pure: no file I/O, no processes, no clock. All I/O lives in
  `service.py`, `client.py`, `wrapper.py`, and `cli.py`.
- Never invent upstream flags, tensor schemas, or API shapes. Verify against
  the pinned oMLX `v0.8.6rc1` / Splash `1.8.0` sources and the installed
  binaries; record evidence in `docs/contracts.md` and `docs/upstream/`.
- Unknown capability fails closed. Unsupported features get no flags.
- Integer/Decimal math only for residency; no float thresholds.
- CLI help and `docs/cli.md` are generated from one registry
  (`cli.COMMANDS` + argparse). Regenerate docs with
  `PYTHONPATH=src python3 -m splash_control.docs` after parser changes.
- Swift must not duplicate policy logic. New behavior lands in Python first,
  then surfaces through JSON.

## Adding support

1. Add fixtures first (synthetic safetensors/GGUF headers, fake argv, mock
   admin responses). Never commit real checkpoints or live settings.
2. Extend `metadata.py` mappings only with loader-verified tensor patterns.
3. Extend the resolver with explicit reason codes and warnings.
4. Add CLI flags through the registry; regenerate `docs/cli.md`.
5. Update `docs/compatibility.md`, `compatibility/*.json`, and `PROGRESS.md`.

## Installer rehearsal

```sh
scripts/install.sh --dry-run --json
HOME=/tmp/sc-fixture-home scripts/install.sh --json   # isolated rehearsal
scripts/uninstall.sh --json                          # removes owned files only
```

The installer writes only under `~/.omlx/splash-control/`. It never edits
oMLX settings or PATH. Live activation is a separate manual step
(`docs/rollback.md`).
