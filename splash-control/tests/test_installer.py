import json
import os
import plistlib
import stat
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from splash_control.installer import InstallError, apply_install, apply_uninstall, plan_install


class InstallerTests(unittest.TestCase):
    def _fixture_home(self, root: Path) -> Path:
        home = root / "home"
        (home / ".omlx").mkdir(parents=True)
        (home / ".omlx" / "settings.json").write_text(
            json.dumps(
                {
                    "integrations": {"splash_path": "/opt/homebrew/bin/splash"},
                    "server": {"host": "127.0.0.1", "port": 8000},
                }
            )
        )
        fake_splash = root / "splash"
        fake_splash.write_text("#!/bin/sh\nexit 0\n")
        fake_splash.chmod(0o755)
        fake_cli = root / "omlx-cli"
        fake_cli.write_text("#!/bin/sh\nexit 0\n")
        fake_cli.chmod(0o755)
        return home

    def _plan(self, root: Path, home: Path, **kwargs):
        return plan_install(
            home=home,
            python=sys.executable,
            real_splash=root / "splash",
            official_cli=root / "omlx-cli",
            **kwargs,
        )

    def test_dry_run_plan_writes_nothing(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            home = self._fixture_home(root)
            plan = self._plan(root, home)
            self.assertFalse((home / ".omlx" / "splash-control").exists())
            self.assertTrue(plan.actions)

    def test_install_creates_owner_only_companion_files(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            home = self._fixture_home(root)
            manifest = apply_install(self._plan(root, home))
            companion = home / ".omlx" / "splash-control"

            self.assertEqual(stat.S_IMODE(companion.stat().st_mode), 0o700)
            self.assertEqual(
                stat.S_IMODE((companion / "config.json").stat().st_mode), 0o600
            )
            self.assertTrue(os.access(companion / "launcher", os.X_OK))
            self.assertTrue(os.access(companion / "bin" / "omlx-splash", os.X_OK))
            self.assertFalse((companion / "bin" / "omlx").exists())
            self.assertEqual(
                manifest["previous_splash_path"], "/opt/homebrew/bin/splash"
            )
            config = json.loads((companion / "config.json").read_text())
            self.assertEqual(config["real_splash_path"], str(root / "splash"))
            # oMLX settings untouched.
            settings = json.loads((home / ".omlx" / "settings.json").read_text())
            self.assertEqual(
                settings["integrations"]["splash_path"], "/opt/homebrew/bin/splash"
            )

    def test_install_dispatcher_is_opt_in(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            home = self._fixture_home(root)
            apply_install(self._plan(root, home, install_dispatcher=True))
            companion = home / ".omlx" / "splash-control"
            self.assertTrue(os.access(companion / "bin" / "omlx", os.X_OK))

    def test_system_app_requires_bundle_and_plans_fixed_destination(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            home = self._fixture_home(root)
            with self.assertRaisesRegex(InstallError, "requires an app bundle"):
                self._plan(root, home, system_app=True)
            app = root / "Splash-Control.app"
            (app / "Contents" / "MacOS").mkdir(parents=True)
            (app / "Contents" / "Info.plist").write_bytes(
                plistlib.dumps(
                    {"CFBundleIdentifier": "local.splash-control.omlx"}
                )
            )
            executable = app / "Contents" / "MacOS" / "SplashControl"
            executable.write_text("#!/bin/sh\nexit 0\n")
            executable.chmod(0o755)

            plan = self._plan(root, home, system_app=True, app_bundle=app)

            self.assertTrue(plan.system_app)
            self.assertIn(
                "/Applications/Splash Control.app",
                plan.actions[-1],
            )

    def test_uninstall_removes_owned_files_and_preserves_settings(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            home = self._fixture_home(root)
            apply_install(self._plan(root, home))
            companion = home / ".omlx" / "splash-control"
            result = apply_uninstall(home=home)
            self.assertFalse((companion / "launcher").exists())
            self.assertTrue((companion / "config.json").exists())
            self.assertTrue(result["removed"])
            settings = json.loads((home / ".omlx" / "settings.json").read_text())
            self.assertEqual(
                settings["integrations"]["splash_path"], "/opt/homebrew/bin/splash"
            )

    def test_uninstall_remove_data_deletes_companion_home(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            home = self._fixture_home(root)
            apply_install(self._plan(root, home))
            companion = home / ".omlx" / "splash-control"
            apply_uninstall(home=home, remove_data=True)
            self.assertFalse(companion.exists())

    def test_executes_installed_entrypoints_under_spaced_home(self):
        with tempfile.TemporaryDirectory(prefix="Splash rehearsal with spaces ") as temporary:
            root = Path(temporary)
            home = self._fixture_home(root)
            plan = self._plan(root, home, install_dispatcher=True)
            plan.real_splash.write_text("#!/bin/sh\nprintf 'Fake Splash %s\\n' \"$*\"\n")
            plan.official_cli.write_text("#!/bin/sh\nprintf 'Fake oMLX %s\\n' \"$*\"\n")
            settings = home / ".omlx/settings.json"
            before = settings.read_bytes()
            apply_install(plan)
            control = plan.companion_home
            fixture_env = {"PATH": "/usr/bin:/bin", "HOME": str(root / "ignored"),
                           "PYTHONHOME": str(root / "wrong interpreter environment")}
            def shell(command, *args):
                return subprocess.run([str(control / command), *args], env=fixture_env,
                                      check=True, capture_output=True, text=True, timeout=10).stdout
            self.assertIn("Fake Splash --version", shell("launcher", "--version"))
            self.assertIn("usage: omlx-splash", shell("bin/omlx-splash", "serve", "--help"))
            self.assertIn("Splash Control", shell("bin/omlx-splash", "help", "maintenance"))
            self.assertIn("Fake oMLX serve --help", shell("bin/omlx", "serve", "--help"))
            self.assertIn("Fake oMLX -h", shell("bin/omlx", "-h"))
            self.assertEqual(settings.read_bytes(), before)
            apply_uninstall(home=home)
            self.assertEqual(settings.read_bytes(), before)

    def test_uninstall_refuses_registered_launcher_and_ignores_manifest_paths(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            home = self._fixture_home(root)
            plan = self._plan(root, home)
            manifest = apply_install(plan)
            settings = home / ".omlx/settings.json"
            before = settings.read_bytes()
            settings.write_text(json.dumps({"integrations": {"splash_path": str(plan.companion_home / "launcher")}}))
            with self.assertRaisesRegex(InstallError, "restore"):
                apply_uninstall(home=home)
            self.assertTrue((plan.companion_home / "launcher").exists())
            marker = root / "outside.txt"
            marker.write_text("outside")
            manifest["files"].append(str(marker))
            (plan.companion_home / "install-manifest.json").write_text(json.dumps(manifest))
            settings.write_bytes(before)
            apply_uninstall(home=home)
            self.assertEqual(marker.read_text(), "outside")


if __name__ == "__main__":
    unittest.main()
