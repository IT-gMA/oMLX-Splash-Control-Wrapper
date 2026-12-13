import json
import stat
import tempfile
import unittest
from pathlib import Path

from splash_control.config import ConfigError, load_config, save_config, validate_config
from splash_control.launcher import LaunchError, plan_launch
from splash_control.runtime_options import runtime_options, validate_runtime_architecture


def serve_argv() -> list[str]:
    return [
        "serve",
        "--model",
        "omlx/Qwen4-35B-A3B-oQ4e-mtp-dccbbf48:split",
        "--offline",
        "--draft-model",
        "/tmp/draft model \U0001f9e0",
        "--host",
        "127.0.0.1",
        "--port",
        "49152",
        "--no-webui",
        "--idle-release",
        "off",
        "--kv-format",
        "int8",
        "--unknown-future-flag",
        "value with spaces",
    ]


class ConfigTests(unittest.TestCase):
    def test_runtime_auto_clears_only_the_named_override_and_nvfp4_is_qwen4_only(self):
        saved = {"kv_format": "int8", "cached_states": "exact"}
        self.assertEqual(runtime_options(saved, {"kv_format": "auto"}), {"cached_states": "exact"})
        self.assertEqual(saved, {"kv_format": "int8", "cached_states": "exact"})
        with self.assertRaisesRegex(ValueError, "runtime option"):
            runtime_options({"activations": "int8"})
        with self.assertRaisesRegex(ValueError, "Qwen4"):
            validate_runtime_architecture({"kv_format": "nvfp4"}, "qwen3_5_text")
        validate_runtime_architecture({"kv_format": "nvfp4"}, "qwen4_moe_text")
        with self.assertRaisesRegex(ValueError, "Qwen4"):
            validate_runtime_architecture({"kv_format": "nvfp4"}, "qwen4_exp_text")

    def test_saves_atomic_owner_only_config_and_checks_stale_writes(self):
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "runtime" / "config.json"
            document = {
                "schema_version": 1,
                "enabled": True,
                "real_splash_path": "/opt/homebrew/bin/splash",
                "defaults": {"expert_memory": "inherit", "ple": "inherit"},
                "models": {
                    "Exact Model": {
                        "inherit_approved": True,
                        "expert_memory": "70%",
                        "ple": "on",
                    }
                },
            }

            loaded = save_config(path, document)

            self.assertEqual(load_config(path).document, document)
            self.assertEqual(stat.S_IMODE(path.stat().st_mode), 0o600)
            self.assertEqual(stat.S_IMODE(path.parent.stat().st_mode), 0o700)
            path.write_text(json.dumps({**document, "enabled": False}))
            with self.assertRaises(ConfigError):
                save_config(path, document, expected_fingerprint=loaded.fingerprint)

    def test_rejects_unknown_fields_and_invalid_policy(self):
        with self.assertRaises(ConfigError):
            validate_config(
                {
                    "schema_version": 1,
                    "enabled": False,
                    "real_splash_path": "/opt/homebrew/bin/splash",
                    "unexpected": True,
                }
            )

        with self.assertRaises(ConfigError):
            validate_config(
                {
                    "schema_version": 1,
                    "enabled": True,
                    "real_splash_path": "/opt/homebrew/bin/splash",
                    "defaults": {"expert_memory": "96%"},
                }
            )

    def test_legacy_context_is_ignored_when_reading_existing_config(self):
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "config.json"
            original = {"schema_version": 1, "enabled": True, "real_splash_path": "/opt/homebrew/bin/splash",
                        "models": {"Exact Model": {"max_context_window": 32768, "expert_memory": "70%"}}}
            raw = json.dumps(original).encode()
            path.write_bytes(raw)
            loaded = load_config(path)
            self.assertEqual(loaded.document["models"]["Exact Model"], {"expert_memory": "70%"})
            self.assertEqual(path.read_bytes(), raw)
            save_config(path, loaded.document, expected_fingerprint=loaded.fingerprint)
            self.assertNotIn("max_context_window", path.read_text())


class LauncherTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary.name)
        self.real = self.root / "Splash Real"
        self.wrapper = self.root / "Splash Wrapper"
        self.real.write_text("#!/bin/sh\nexit 0\n")
        self.wrapper.write_text("#!/bin/sh\nexit 0\n")
        self.real.chmod(0o700)
        self.wrapper.chmod(0o700)

    def tearDown(self):
        self.temporary.cleanup()

    def test_non_serve_invocation_is_exact_passthrough(self):
        plan = plan_launch(
            self.wrapper,
            ["--version", "Unicode value \u2603"],
            real_splash_path=self.real,
        )

        self.assertEqual(
            plan.argv,
            (str(self.real), "--version", "Unicode value \u2603"),
        )
        self.assertTrue(plan.passthrough)

    def test_appends_only_resolved_memory_arguments_in_order(self):
        upstream = serve_argv()
        additions = ("--expert-memory", "12683575296", "--ple-memory", "auto")

        plan = plan_launch(
            self.wrapper,
            upstream,
            real_splash_path=self.real,
            argument_additions=additions,
        )

        self.assertEqual(plan.argv[1 : 1 + len(upstream)], tuple(upstream))
        self.assertEqual(plan.argv[-4:], additions)
        self.assertEqual(plan.argument_additions, additions)
        self.assertFalse(plan.passthrough)

    def test_upstream_memory_flag_is_independently_authoritative(self):
        upstream = serve_argv() + ["--ple-memory", "off"]

        plan = plan_launch(
            self.wrapper,
            upstream,
            real_splash_path=self.real,
            argument_additions=("--expert-memory", "12G"),
        )

        self.assertEqual(plan.argument_additions, ("--expert-memory", "12G"))
        with self.assertRaises(LaunchError):
            plan_launch(
                self.wrapper,
                upstream,
                real_splash_path=self.real,
                argument_additions=("--ple-memory", "auto"),
            )

    def test_runtime_inherit_is_byte_exact_and_explicit_options_rewrite_only_allowlist(self):
        upstream = serve_argv() + ["--state-format=fp32", "--activations", "bf16", "--disable-ane"]
        inherited = plan_launch(self.wrapper, upstream, real_splash_path=self.real,
                                runtime_overrides={"kv_format": "auto", "ane_prefill": "auto"})
        self.assertEqual(inherited.argv[1:], tuple(upstream))
        explicit = plan_launch(
            self.wrapper, upstream, real_splash_path=self.real,
            runtime_overrides={"kv_format": "bf16", "state_format": "bf16",
                               "activations": "engine-auto", "cached_states": "exact", "ane_prefill": "yes"},
        )
        expected = serve_argv()
        expected[expected.index("--kv-format") + 1] = "bf16"
        self.assertEqual(explicit.argv[1:], tuple(expected + [
            "--state-format", "bf16", "--activations", "auto", "--cached-states", "exact",
        ]))
        disabled = plan_launch(self.wrapper, serve_argv(), real_splash_path=self.real,
                               runtime_overrides={"ane_prefill": "no"})
        self.assertEqual(disabled.argv[-1], "--disable-ane")
        with self.assertRaises(LaunchError):
            plan_launch(self.wrapper, upstream + ["--state-format", "bf16"], real_splash_path=self.real,
                        runtime_overrides={"state_format": "bf16"})

    def test_rejects_missing_protected_flags_and_duplicates(self):
        missing = ["serve", "--model", "omlx/example-12345678"]
        duplicate = serve_argv() + [
            "--expert-memory",
            "auto",
            "--expert-memory=off",
        ]
        with self.assertRaises(LaunchError):
            plan_launch(self.wrapper, missing, real_splash_path=self.real)
        with self.assertRaises(LaunchError):
            plan_launch(self.wrapper, duplicate, real_splash_path=self.real)

    def test_rejects_listen_address_change_and_recursion(self):
        argv = serve_argv()
        host = argv.index("--host")
        argv[host + 1] = "0.0.0.0"
        recursion_argv = serve_argv()
        with self.assertRaises(LaunchError):
            plan_launch(self.wrapper, argv, real_splash_path=self.real)
        with self.assertRaises(LaunchError):
            plan_launch(self.wrapper, recursion_argv, real_splash_path=self.wrapper)


if __name__ == "__main__":
    unittest.main()
