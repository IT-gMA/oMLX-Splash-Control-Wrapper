from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path
from typing import Sequence

from .contracts import verified_commands
from .cli import (
    COMMANDS,
    build_command_parser,
    extension_help_lines,
    main as cli_main,
)

DEFAULT_OFFICIAL_CLI = Path("/Applications/oMLX.app/Contents/MacOS/omlx-cli")
_ALIASES = {command.dispatcher_name: command.name for command in COMMANDS}


def official_cli_path() -> Path:
    value = os.environ.get("SPLASH_CONTROL_OFFICIAL_OMLX")
    return Path(value).expanduser() if value else DEFAULT_OFFICIAL_CLI


def _exit_code(returncode: int) -> int:
    return 128 - returncode if returncode < 0 else returncode


def _has_fileno(stream: object) -> bool:
    try:
        stream.fileno()  # type: ignore[attr-defined]
        return True
    except (AttributeError, OSError, ValueError):
        return False


def _root_help(official: Path, arguments: Sequence[str]) -> int:
    inherited = all(_has_fileno(stream) for stream in (sys.stdin, sys.stdout, sys.stderr))
    try:
        if inherited:
            completed = subprocess.run(
                [str(official), *arguments],
                check=False,
                env=os.environ,
                timeout=15,
                stdin=sys.stdin,
                stdout=sys.stdout,
                stderr=sys.stderr,
            )
        else:
            completed = subprocess.run(
                [str(official), *arguments],
                check=False,
                env=os.environ,
                timeout=15,
                capture_output=True,
                text=True,
            )
            sys.stdout.write(completed.stdout)
            sys.stderr.write(completed.stderr)
    except subprocess.TimeoutExpired:
        print("official oMLX help timed out", file=sys.stderr)
        return 124
    except OSError:
        print(f"oMLX official CLI is unavailable: {official}", file=sys.stderr)
        return 127
    if completed.returncode != 0:
        return _exit_code(completed.returncode)
    try:
        print()
        owned = verified_commands(official)
        unavailable = frozenset(_ALIASES) if owned is None else owned
        print("\n".join(extension_help_lines("omlx", unavailable)), flush=True)
    except BrokenPipeError:
        try:
            sys.stdout.close()
        except BrokenPipeError:
            pass
        return 0
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    arguments = list(sys.argv[1:] if argv is None else argv)
    official = official_cli_path()
    if not official.is_absolute():
        print("official oMLX CLI path must be absolute", file=sys.stderr)
        return 126
    entrypoint = Path(os.environ.get("SPLASH_CONTROL_ENTRYPOINT", sys.argv[0]))
    if official.is_file() and entrypoint.is_file() and official.samefile(entrypoint):
        print("official CLI resolves to the dispatcher", file=sys.stderr)
        return 126
    if arguments in (["--help"], ["-h"]):
        return _root_help(official, arguments)
    if arguments and arguments[0] in _ALIASES and (owned := verified_commands(official)) is not None and arguments[0] not in owned:
        alias = arguments[0]
        remainder = arguments[1:]
        if remainder in (["--help"], ["-h"]):
            parser = build_command_parser(_ALIASES[alias], f"omlx {alias}")
            try:
                parser.parse_args(remainder)
            except SystemExit as exc:
                return int(exc.code or 0)
        return cli_main([_ALIASES[alias], *remainder])
    try:
        os.execve(str(official), [str(official), *arguments], os.environ.copy())
    except FileNotFoundError:
        print("official oMLX executable is missing", file=sys.stderr)
    except PermissionError:
        print("official oMLX executable is not executable", file=sys.stderr)
        return 126
    return 127


if __name__ == "__main__":
    raise SystemExit(main())
