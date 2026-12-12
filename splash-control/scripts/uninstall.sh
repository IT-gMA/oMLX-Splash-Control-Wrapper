#!/bin/sh
# Splash Control uninstaller — removes companion-owned files only.
# Leaves ~/.omlx/settings.json untouched; see docs/rollback.md.
# Usage: scripts/uninstall.sh [--remove-data] [--json]
set -eu
ROOT=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
PYTHON=${PYTHON:-python3}
exec env PYTHONPATH="$ROOT/src" "$PYTHON" -m splash_control.installer uninstall "$@"
