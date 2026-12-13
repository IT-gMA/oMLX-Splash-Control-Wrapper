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
OMLX_RELEASE_DIGEST_OVERRIDES = {
    "0.8.6rc1": {},
    "0.8.6rc2": {
        PARSER: "f64388df88b4500013d18fe2fc5a86152f4e204f06ef3829782fdb61efc19ebe",
        ENGINE: "9f320d465694465c9abb829e88bd5940a41d8c654cbf3b96693baa4772e6c543",
    },
}
SPLASH_RELEASE_DIGEST_OVERRIDES = {
    "1.8.0": {},
    "1.8.1": {
        SPLASH_PAYLOAD / "engine/splash": "20faf2951ef28181b8043a471e5a4e6f3731b0e42222c4366584fef1142156ce",
        SPLASH_PAYLOAD / "install/launcher.py": "87002f59fbdf94d71d0e3c2014471453d20f2ba0d981d7337fc7047d25f63660",
        SPLASH_PAYLOAD / "release.json": "6fea6a5d9967d3870cab5044ec38e384fcf8053fbfc63fabd574478db2557343",
    },
}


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
    if same and matches(OFFICIAL, DIGESTS[OFFICIAL]) and any(
        matches(PARSER, overrides.get(PARSER, DIGESTS[PARSER]))
        for overrides in OMLX_RELEASE_DIGEST_OVERRIDES.values()
    ):
        return OFFICIAL_COMMANDS
    return None


def verify_engine(real: Path) -> None:
    from .updates import installed_versions
    if not real.is_file() or not SPLASH.is_file() or not os.path.samefile(real, SPLASH):
        raise ValueError("real Splash differs from the reviewed installation")
    versions = installed_versions()
    omlx = versions.get("omlx")
    splash = versions.get("splash")
    omlx_overrides = OMLX_RELEASE_DIGEST_OVERRIDES.get(omlx)
    splash_overrides = SPLASH_RELEASE_DIGEST_OVERRIDES.get(splash)
    if omlx_overrides is None or splash_overrides is None or (omlx == "0.8.6rc2" and splash != "1.8.1"):
        raise ValueError("installed upstream version pair requires compatibility review")
    reviewed = {**DIGESTS, **omlx_overrides, **splash_overrides}
    if not all(matches(path, digest) for path, digest in reviewed.items() if path not in {PARSER, OFFICIAL}):
        raise ValueError("installed integration or executable changed since compatibility review")
