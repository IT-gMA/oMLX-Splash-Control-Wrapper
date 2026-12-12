"""Install, run and roll back the bundle and CLI in a temporary home."""
from __future__ import annotations

import json
import os
import plistlib
import subprocess
import sys
import tempfile
from pathlib import Path

from splash_control.installer import InstallError, apply_install, apply_uninstall, plan_install


def main() -> None:
    source = Path(__file__).resolve().parents[1]
    bundle = Path(sys.argv[1]).resolve()
    scratch = source / ".build"
    scratch.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=scratch, prefix="rehearsal with spaces ") as directory:
        home = Path(directory)
        omlx = home / ".omlx"
        omlx.mkdir()
        settings_path = omlx / "settings.json"
        splash = home / "Original Splash"
        cli = home / "Official oMLX"
        for executable in (splash, cli):
            executable.write_text("#!/bin/sh\nprintf '%s\\n' \"$0\" \"$@\"\n")
            executable.chmod(0o700)
        settings = {"integrations": {"splash_path": str(splash)}, "unrelated": {"preserved": True}}
        original = json.dumps(settings).encode()
        settings_path.write_bytes(original)
        plan = plan_install(home=home, real_splash=splash, official_cli=cli,
                            app_bundle=bundle, install_dispatcher=True)
        assert not plan.companion_home.exists()
        manifest = apply_install(plan)
        assert settings_path.read_bytes() == original
        assert manifest["previous_splash_path"] == str(splash)
        installed_app = home / "Applications/Splash Control.app"
        subprocess.run(["/usr/bin/codesign", "--verify", "--strict", str(installed_app)], check=True)
        info = plistlib.loads((installed_app / "Contents/Info.plist").read_bytes())
        assert info["CFBundleIdentifier"] == "local.splash-control.omlx"
        assert info["CFBundleIconFile"] == "SplashControl.icns"
        assert (installed_app / "Contents/Resources/SplashControl.icns").is_file()

        def execute(name: str, *args: str) -> str:
            env = {"PATH": "/usr/bin:/bin", "HOME": str(home), "PYTHONHOME": str(home / "invalid")}
            return subprocess.check_output([str(plan.companion_home / name), *args],
                                           env=env, text=True, timeout=20)

        assert execute("launcher", "--version").splitlines() == [str(splash), "--version"]
        assert "usage: omlx-splash serve" in execute("bin/omlx-splash", "serve", "--help")
        assert "maintenance" in execute("bin/omlx-splash", "help", "maintenance").lower()
        assert execute("bin/omlx", "serve", "space ☃", "", "--").splitlines() == [
            str(cli), "serve", "space ☃", "", "--",
        ]
        for root_flag in ("-h", "--help"):
            text = execute("bin/omlx", root_flag)
            assert text.startswith(f"{cli}\n{root_flag}\n")
            assert text.count("Splash Control extensions") == 1

        # Rehearse the one-key activation/rollback change against synthetic settings.
        settings["integrations"]["splash_path"] = str(plan.companion_home / "launcher")
        settings_path.write_text(json.dumps(settings))
        try:
            apply_uninstall(home=home)
        except InstallError:
            pass
        else:
            raise AssertionError("uninstall removed a registered launcher")
        settings_path.write_bytes(original)
        result = apply_uninstall(home=home)
        assert not installed_app.exists()
        assert not (plan.companion_home / "launcher").exists()
        assert (plan.companion_home / "config.json").is_file()
        assert settings_path.read_bytes() == original
        assert result["previous_splash_path"] == str(splash)
        print("PASS: signed app copy, installed entrypoints, registered-uninstall guard, restore and uninstall")


if __name__ == "__main__":
    main()
