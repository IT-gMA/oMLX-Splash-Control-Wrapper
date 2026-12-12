import hashlib
import json
import os
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from splash_control import activation


class ActivationTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.omlx = self.root / ".omlx"
        self.control = self.omlx / "splash-control"
        self.control.mkdir(parents=True)
        launcher = self.control / "launcher"
        launcher.write_text("#!/bin/sh\nexit 0\n")
        launcher.chmod(0o700)
        self.context = SimpleNamespace(
            omlx_home=self.omlx,
            companion_home=self.control,
            client=lambda **_: None,
        )
        self.settings_raw = json.dumps(
            {
                "integrations": {"splash_path": "/opt/homebrew/bin/splash"},
                "server": {"host": "127.0.0.1", "port": 8000},
            }
        ).encode()
        self.model_settings_raw = json.dumps(
            {
                "version": 3,
                "models": {
                    "Exact Model": {
                        "external_engine": "splash",
                        "max_context_window": 524288,
                    }
                },
            }
        ).encode()
        (self.omlx / "settings.json").write_bytes(self.settings_raw)
        (self.omlx / "model_settings.json").write_bytes(self.model_settings_raw)

    def test_activation_changes_only_splash_path(self):
        with patch.object(activation, "_server_running", return_value=True), patch.object(
            activation, "_require_idle"
        ), patch.object(activation, "_run_lifecycle") as lifecycle, patch.object(
            activation, "_wait_health"
        ):
            result = activation.activate_for_load(
                self.context, "Exact Model", 30
            )

        settings = json.loads((self.omlx / "settings.json").read_bytes())
        model_settings = json.loads(
            (self.omlx / "model_settings.json").read_bytes()
        )
        self.assertTrue(result["changed"])
        self.assertEqual(
            settings["integrations"]["splash_path"],
            str(self.control / "launcher"),
        )
        self.assertEqual(
            model_settings["models"]["Exact Model"]["max_context_window"],
            524288,
        )
        self.assertEqual(
            [call.args[0] for call in lifecycle.call_args_list],
            ["stop", "start"],
        )
        backup = Path(result["backup"])
        self.assertEqual((backup / "settings.json").read_bytes(), self.settings_raw)
        self.assertFalse((backup / "model_settings.json").exists())
        self.assertEqual((self.omlx / "model_settings.json").read_bytes(), self.model_settings_raw)

    def test_already_registered_launcher_is_a_noop_and_leaves_context_untouched(self):
        settings = json.loads(self.settings_raw)
        settings["integrations"]["splash_path"] = str(self.control / "launcher")
        model_settings = json.loads(self.model_settings_raw)
        model_settings["models"]["Exact Model"]["max_context_window"] = 32_768
        (self.omlx / "settings.json").write_text(json.dumps(settings))
        (self.omlx / "model_settings.json").write_text(
            json.dumps(model_settings)
        )

        with patch.object(activation, "_run_lifecycle") as lifecycle:
            result = activation.activate_for_load(
                self.context, "Exact Model", 30
            )

        self.assertFalse(result["changed"])
        self.assertEqual(json.loads((self.omlx / "model_settings.json").read_bytes()), model_settings)
        lifecycle.assert_not_called()

    def test_rollback_restores_original_hashes(self):
        with patch.object(activation, "_server_running", return_value=True), patch.object(
            activation, "_require_idle"
        ), patch.object(activation, "_run_lifecycle"), patch.object(
            activation, "_wait_health"
        ):
            result = activation.activate_for_load(
                self.context, "Exact Model", 30
            )
            live = json.loads((self.omlx / "settings.json").read_bytes())
            live["server"]["port"] = 8001
            (self.omlx / "settings.json").write_text(json.dumps(live))
            activation.rollback_activation(self.context, result, 30)

        settings = json.loads((self.omlx / "settings.json").read_bytes())
        model_settings = json.loads(
            (self.omlx / "model_settings.json").read_bytes()
        )
        self.assertEqual(
            settings["integrations"]["splash_path"],
            "/opt/homebrew/bin/splash",
        )
        self.assertEqual(
            model_settings["models"]["Exact Model"]["max_context_window"],
            524288,
        )
        self.assertEqual(
            (Path(result["backup"]) / "settings.json").read_bytes(),
            self.settings_raw,
        )
        self.assertEqual((self.omlx / "model_settings.json").read_bytes(), self.model_settings_raw)
        self.assertEqual(settings["server"]["port"], 8001)
        manifest = json.loads(
            (Path(result["backup"]) / "manifest.json").read_text()
        )
        self.assertEqual(
            manifest["hashes"]["settings.json"],
            hashlib.sha256(self.settings_raw).hexdigest(),
        )


if __name__ == "__main__":
    unittest.main()
