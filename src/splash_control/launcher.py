from __future__ import annotations

import os
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Sequence

_SIZE = re.compile(r"[1-9][0-9]*[KMGTP]", re.ASCII)
_MEMORY_FLAGS = ("--expert-memory", "--ple-memory")
_BOOLEAN_PROTECTED = ("--offline", "--no-webui")
_VALUED_PROTECTED = (
    "--model",
    "--draft-model",
    "--host",
    "--port",
    "--idle-release",
)


class LaunchError(ValueError):
    """Raised when upstream Splash argv cannot be wrapped safely."""


@dataclass(frozen=True)
class LaunchPlan:
    argv: tuple[str, ...]
    argument_additions: tuple[str, ...]
    passthrough: bool

    def to_dict(self) -> dict[str, object]:
        return {
            "argv": list(self.argv),
            "argument_additions": list(self.argument_additions),
            "passthrough": self.passthrough,
        }


def _flag_values(argv: Sequence[str], flag: str) -> list[str]:
    values: list[str] = []
    index = 0
    while index < len(argv):
        token = argv[index]
        if token == flag:
            if index + 1 >= len(argv) or argv[index + 1].startswith("--"):
                raise LaunchError(f"{flag} has no value")
            values.append(argv[index + 1])
            index += 2
            continue
        if token.startswith(flag + "="):
            values.append(token.split("=", 1)[1])
        index += 1
    return values


def require_flag_value(argv: Sequence[str], flag: str) -> str:
    values = _flag_values(argv, flag)
    if not values:
        raise LaunchError(f"protected argument is missing: {flag}")
    if len(values) != 1:
        raise LaunchError(f"protected argument is duplicated: {flag}")
    if not values[0]:
        raise LaunchError(f"protected argument has an empty value: {flag}")
    return values[0]


def _validate_additions(additions: Sequence[str]) -> None:
    if len(additions) % 2:
        raise LaunchError("memory-policy additions must be flag/value pairs")
    seen: set[str] = set()
    for index in range(0, len(additions), 2):
        flag, value = additions[index : index + 2]
        if flag not in _MEMORY_FLAGS or not (value in {"off", "auto"} or (value.isascii() and value.isdecimal() and int(value) > 0) or _SIZE.fullmatch(value)):
            raise LaunchError(f"unsupported launcher addition: {flag}")
        if flag in seen:
            raise LaunchError(f"launcher additions repeat {flag}")
        seen.add(flag)


def _validate_real_binary(real_splash_path: str | Path, launcher_path: str | Path) -> Path:
    real = Path(real_splash_path).expanduser()
    launcher = Path(launcher_path).expanduser()
    if not real.is_absolute():
        raise LaunchError("real Splash path must be absolute")
    if not real.is_file():
        raise LaunchError(f"real Splash executable does not exist: {real}")
    if not os.access(real, os.X_OK):
        raise LaunchError(f"real Splash path is not executable: {real}")
    try:
        if launcher.exists() and os.path.samefile(real, launcher):
            raise LaunchError("launcher recursion: configured Splash path is the wrapper")
    except OSError as exc:
        raise LaunchError("could not compare wrapper and real Splash identities") from exc
    return real


def _validate_serve_argv(argv: Sequence[str], additions: Sequence[str]) -> None:
    if "--" in argv:
        raise LaunchError("Splash serve argv contains an unsupported -- boundary")
    for flag in _BOOLEAN_PROTECTED:
        count = argv.count(flag)
        if count != 1:
            raise LaunchError(f"protected argument must appear exactly once: {flag}")
    model = require_flag_value(argv, "--model")
    require_flag_value(argv, "--draft-model")
    host = require_flag_value(argv, "--host")
    port = require_flag_value(argv, "--port")
    idle_release = require_flag_value(argv, "--idle-release")
    if model.startswith("-") or host != "127.0.0.1" or idle_release != "off":
        raise LaunchError("protected oMLX Splash arguments are not safe to wrap")
    try:
        if not 1 <= int(port) <= 65535:
            raise ValueError
    except ValueError as exc:
        raise LaunchError("Splash port is invalid") from exc
    for index in range(0, len(additions), 2):
        flag = additions[index]
        if _flag_values(argv, flag):
            raise LaunchError(f"upstream argv already owns {flag}")
    for flag in _MEMORY_FLAGS:
        if len(_flag_values(argv, flag)) > 1:
            raise LaunchError(f"upstream argv repeats {flag}")


def plan_launch(
    launcher_path: str | Path,
    upstream_argv: Sequence[str],
    *,
    real_splash_path: str | Path,
    argument_additions: Sequence[str] = (),
) -> LaunchPlan:
    """Plan one exact Splash invocation without executing or rebuilding its argv."""
    if not upstream_argv:
        raise LaunchError("Splash invocation is missing arguments")
    real = _validate_real_binary(real_splash_path, launcher_path)
    command = tuple(upstream_argv)
    additions = tuple(argument_additions)
    if command[0] != "serve":
        if additions:
            raise LaunchError("memory-policy additions cannot accompany non-serve calls")
        return LaunchPlan((str(real), *command), (), True)
    _validate_additions(additions)
    _validate_serve_argv(command[1:], additions)
    return LaunchPlan((str(real), *command, *additions), additions, not bool(additions))


def exec_plan(plan: LaunchPlan, environment: dict[str, str] | None = None) -> None:
    environment = dict(os.environ) if environment is None else dict(environment)
    os.execve(plan.argv[0], list(plan.argv), environment)
