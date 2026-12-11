from __future__ import annotations

import os
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Sequence

from .config import ConfigError, load_config
from .launcher import LaunchPlan, exec_plan, plan_launch, require_flag_value
from .metadata import MetadataError, inspect_checkpoint
from .state import MissingPendingError, StateError, claim_pending, find_pending


class WrapperError(RuntimeError):
    """Raised when a managed wrapper invocation cannot be safely correlated."""


@dataclass(frozen=True)
class WrapperDecision:
    plan: LaunchPlan
    reason: str

    def to_dict(self) -> dict[str, object]:
        return {
            "plan": self.plan.to_dict(),
            "reason": self.reason,
        }


def prepare_wrapper_launch(
    *,
    launcher_path: str | Path,
    upstream_argv: Sequence[str],
    config_path: str | Path,
    state_root: str | Path,
    launcher_pid: int,
) -> WrapperDecision:
    loaded = load_config(config_path)
    real_path = loaded.document["real_splash_path"]
    command = tuple(upstream_argv)
    if not command or command[0] != "serve" or loaded.document["enabled"] is not True:
        plan = plan_launch(
            launcher_path,
            command,
            real_splash_path=real_path,
        )
        reason = "non_serve_passthrough" if command and command[0] != "serve" else "disabled_passthrough"
        return WrapperDecision(plan, reason)

    staged = require_flag_value(command[1:], "--model")
    try:
        pending = find_pending(state_root, staged)
    except MissingPendingError:
        return WrapperDecision(
            plan_launch(launcher_path, command, real_splash_path=real_path),
            "unmanaged_passthrough",
        )

    checkpoint = inspect_checkpoint(
        pending.checkpoint_path,
        model_id=pending.model_id,
    )
    if checkpoint.fingerprint != pending.checkpoint_fingerprint:
        raise WrapperError("pending checkpoint fingerprint changed")
    plan = plan_launch(
        launcher_path,
        command,
        real_splash_path=real_path,
        argument_additions=pending.argument_additions,
    )
    claim_pending(
        state_root,
        pending,
        checkpoint_fingerprint=checkpoint.fingerprint,
        launcher_pid=launcher_pid,
    )
    return WrapperDecision(plan, "managed_pending_launch")


def main(argv: Sequence[str] | None = None) -> int:
    arguments = list(sys.argv[1:] if argv is None else argv)
    root = Path(
        os.environ.get("SPLASH_CONTROL_HOME", Path.home() / ".omlx" / "splash-control")
    ).expanduser()
    try:
        decision = prepare_wrapper_launch(
            launcher_path=sys.argv[0],
            upstream_argv=arguments,
            config_path=root / "config.json",
            state_root=root / "runtime",
            launcher_pid=os.getpid(),
        )
        exec_plan(decision.plan)
    except (StateError, WrapperError, ValueError, OSError) as exc:
        print(f"Splash Control wrapper refused this invocation: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
