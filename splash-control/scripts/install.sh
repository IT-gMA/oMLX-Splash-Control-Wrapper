#!/bin/sh
# Splash Control installer — companion-owned files only.
# Never edits ~/.omlx/settings.json, shell startup files, or PATH.
# Usage: scripts/install.sh [--dry-run] [--install-dispatcher] [--system-app] [--json]
set -eu
ROOT=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
PYTHON=${PYTHON:-python3}
exec env PYTHONPATH="$ROOT/src" "$PYTHON" -m splash_control.installer install "$@"
