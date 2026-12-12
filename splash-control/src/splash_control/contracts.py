"""Reviewed executable and parser identities for this local build."""
from __future__ import annotations

import hashlib
import os
from pathlib import Path

APP = Path("/Applications/oMLX.app")
OFFICIAL = APP / "Contents/MacOS/omlx-cli"
PARSER = APP / "Contents/Resources/omlx/cli.py"
ENGINE = APP / "Contents/Resources/omlx/engine/splash.py"
SPLASH = Path("/opt/homebrew/bin/splash")
SPLASH_PAYLOAD = Path("/opt/homebrew/opt/splash/libexec")
DIGESTS = {
    OFFICIAL: "c19718e4b03c441fb2d01c9d6e21c393130ca4508db028e74fe2246f9b64b1ff",
    PARSER: "0718f813f88399ba0fcd977d555130eaa253c0f6ba7eac5698997cdfad4a39c6",
    ENGINE: "29890764be451013797613fbd5c54c56c59df7a3f7f62ccfce8e6cbe45d641e3",
    SPLASH_PAYLOAD / "engine/splash": "b7612798225aeab512b86d2a73c84e724dbbb2dcbb4086df0786674891644aa0",
    SPLASH_PAYLOAD / "install/launcher.py": "c49a45e588ae44272f6bdaa9090826a60f28d32f3a1b0b2b3ea76fdddff6126b",
    SPLASH_PAYLOAD / "release.json": "db1874a28612a6962a58ba65548923655409fbc90a809cf6c1d4549217e405fe",
    SPLASH: "fd244925e609ca224d2f129ba1ef8a7e7ccabab90fcdb9ca7d218e2dc4e5d972",
}
OFFICIAL_COMMANDS = frozenset({"start", "stop", "restart", "serve", "launch", "diagnose", "cluster"})


def matches(path: Path, digest: str) -> bool:
    try:
        with path.open("rb") as stream:
            return hashlib.file_digest(stream, "sha256").hexdigest() == digest
    except OSError:
        return False


def verified_commands(official: Path) -> frozenset[str] | None:
    try:
        same = official.samefile(OFFICIAL)
    except OSError:
        same = False
    if same and all(matches(path, DIGESTS[path]) for path in (OFFICIAL, PARSER)):
        return OFFICIAL_COMMANDS
    return None


def verify_engine(real: Path) -> None:
    from .updates import installed_versions
    if not real.is_file() or not SPLASH.is_file() or not os.path.samefile(real, SPLASH):
        raise ValueError("real Splash differs from the reviewed installation")
    if installed_versions() != {"omlx": "0.8.6rc1", "splash": "1.8.0"}:
        raise ValueError("installed upstream version pair requires compatibility review")
    if not all(matches(path, DIGESTS[path]) for path in set(DIGESTS) - {PARSER, OFFICIAL}):
        raise ValueError("installed integration or executable changed since compatibility review")
