import json
import os
import stat
import sys
import tempfile
import unittest
from pathlib import Path

from splash_control.installer import apply_install, apply_uninstall, plan_install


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

    def test_uninstall_removes_owned_files_and_preserves_settings(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            home = self._fixture_home(root)
            apply_install(self._plan(root, home))
            companion = home / ".omlx" / "splash-control"
            result = apply_uninstall(home=home)
            self.assertFalse((companion / "launcher").exists())
            self.assertFalse((companion / "config.json").exists())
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


if __name__ == "__main__":
    unittest.main()
