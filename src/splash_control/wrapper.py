from __future__ import annotations

import os
import sys
from pathlib import Path
from typing import Sequence

from .config import load_config
from .launcher import exec_plan
from .managed import saved_launch


def main(argv: Sequence[str] | None = None) -> int:
    arguments = list(sys.argv[1:] if argv is None else argv)
    root = Path(
        os.environ.get("SPLASH_CONTROL_HOME", Path.home() / ".omlx" / "splash-control")
    ).expanduser()
    try:
        config = load_config(root / "config.json")
        home = Path(os.environ.get("OMLX_HOME", Path.home() / ".omlx"))
        entrypoint = Path(os.environ.get("SPLASH_CONTROL_ENTRYPOINT", sys.argv[0]))
        plan = saved_launch(entrypoint, tuple(arguments), config.document, home,
                            root / "runtime", os.environ.get("HF_HUB_CACHE"))
        exec_plan(plan)
    except (ValueError, OSError, RuntimeError) as exc:
        print(f"Splash Control wrapper refused this invocation: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
