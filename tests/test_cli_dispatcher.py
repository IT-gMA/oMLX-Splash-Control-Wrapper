import contextlib
import io
import os
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from splash_control import cli
from splash_control.config import save_config
from splash_control.dispatcher import main as dispatcher_main
from splash_control.state import claim_pending, list_pending


class FakeInspection:
    def to_dict(self):
        return {"schema_version": 1, "state": "dry_run", "policy": {}}


class CLITests(unittest.TestCase):
    def test_generated_help_needs_no_model_or_service(self):
        parser = cli.build_parser()
        for command in cli.COMMANDS:
            output = io.StringIO()
            with contextlib.redirect_stdout(output), self.assertRaises(SystemExit) as caught:
                parser.parse_args([command.name, "--help"])
            self.assertEqual(caught.exception.code, 0)
            self.assertIn("usage:", output.getvalue().lower())

    def test_dry_run_json_writes_no_state(self):
        with tempfile.TemporaryDirectory() as temporary:
            environment = {
                "OMLX_HOME": str(Path(temporary) / "omlx"),
                "SPLASH_CONTROL_HOME": str(Path(temporary) / "control"),
            }
            stdout = io.StringIO()
            with patch.dict(os.environ, environment), patch(
                "splash_control.cli._inspection", return_value=FakeInspection()
            ), contextlib.redirect_stdout(stdout):
                code = cli.main(
                    ["serve", "--model", "Exact Model", "--dry-run", "--json"]
                )

            self.assertEqual(code, 0)
            self.assertIn('"state": "dry_run"', stdout.getvalue())
            self.assertFalse((Path(temporary) / "control" / "runtime").exists())

    def test_every_reserved_extension_is_discoverable(self):
        help_text = "\n".join(cli.extension_help_lines())
        for command in cli.COMMANDS:
            self.assertIn(command.dispatcher_name, help_text)
            self.assertIn(command.name, {item.name for item in cli.COMMANDS})

    def test_status_supplies_the_model_library_for_swiftui(self):
        endpoint = SimpleNamespace(to_dict=lambda: {"host": "127.0.0.1"})
        client = SimpleNamespace(
            endpoint=endpoint,
            status=lambda: {"models": []},
            models=lambda: {"models": [{"id": "Exact Model", "loaded": False}]},
        )
        context = SimpleNamespace(client=lambda: client)
        namespace = SimpleNamespace(model=None, json=True)

        document, _ = cli._status_command(namespace, context)

        self.assertEqual(document["models"][0]["id"], "Exact Model")


class CLILiveServeTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary.name)
        self.omlx = self.root / ".omlx"
        self.control = self.omlx / "splash-control"
        self.control.mkdir(parents=True)
        self.launcher = self.control / "launcher"
        self.launcher.write_text("#!/bin/sh\nexit 0\n")
        self.launcher.chmod(0o700)
        save_config(
            self.control / "config.json",
            {
                "schema_version": 1,
                "enabled": True,
                "real_splash_path": "/opt/homebrew/bin/splash",
                "defaults": {},
                "models": {},
            },
        )
        (self.omlx / "settings.json").write_text(
            '{"integrations":{"splash_path":"%s"}}' % self.launcher
        )
        self.environment = {
            "OMLX_HOME": str(self.omlx),
            "SPLASH_CONTROL_HOME": str(self.control),
        }
        self.namespace = cli.build_parser().parse_args(
            ["serve", "--model", "Exact Model", "--json", "--timeout", "5"]
        )

    def tearDown(self):
        self.temporary.cleanup()

    def result(self):
        feature = SimpleNamespace(effective="stream", memory_fit="managed")
        ple = SimpleNamespace(effective="auto", memory_fit="managed")
        policy = SimpleNamespace(
            argument_additions=("--expert-memory", "1234", "--ple-memory", "auto"),
            reason_codes=(),
            expert=feature,
            ple=ple,
            to_dict=lambda: {"state": "resolved"},
        )
        return SimpleNamespace(
            entry=SimpleNamespace(
                model_id="Exact Model",
                model_path=self.root / "checkpoint",
                loaded=False,
                is_loading=False,
                settings={"external_engine": "splash"},
            ),
            metadata=SimpleNamespace(fingerprint="fingerprint"),
            policy=policy,
        )

    def test_missing_or_wrong_wrapper_path_blocks_before_state(self):
        self.launcher.unlink()
        with patch.dict(os.environ, self.environment), patch(
            "splash_control.cli._inspection", return_value=self.result()
        ):
            with self.assertRaises(cli.CLIError) as caught:
                cli._serve_command(self.namespace, cli.CLIContext())

        self.assertEqual(caught.exception.code, "wrapper_not_installed")
        self.assertFalse((self.control / "runtime").exists())

    def test_verified_claim_is_required_before_live_success(self):
        checkpoint = self.root / "checkpoint"
        checkpoint.mkdir()

        class ClaimingClient:
            def __init__(inner):
                inner.runtime = self.control / "runtime"

            def load_model(inner, model_id):
                record = list_pending(inner.runtime)[0]
                claim_pending(
                    inner.runtime,
                    record,
                    checkpoint_fingerprint=record.checkpoint_fingerprint,
                    launcher_pid=123,
                )
                return {"loaded": model_id}

        result = self.result()
        with patch.dict(os.environ, self.environment), patch(
            "splash_control.cli._inspection", return_value=result
        ):
            context = cli.CLIContext()
            with patch.object(context, "client", return_value=ClaimingClient()):
                value, _ = cli._serve_command(self.namespace, context)

        self.assertEqual(value["state"], "loaded_with_verified_wrapper_claim")
        self.assertEqual(list_pending(self.control / "runtime")[0].status, "claimed")

    def test_unclaimed_load_removes_pending_state_and_fails(self):
        checkpoint = self.root / "checkpoint"
        checkpoint.mkdir()

        class NonClaimingClient:
            def load_model(self, model_id):
                return {"loaded": model_id}

        with patch.dict(os.environ, self.environment), patch(
            "splash_control.cli._inspection", return_value=self.result()
        ):
            context = cli.CLIContext()
            with patch.object(context, "client", return_value=NonClaimingClient()):
                with self.assertRaises(cli.CLIError) as caught:
                    cli._serve_command(self.namespace, context)

        self.assertEqual(caught.exception.code, "wrapper_not_claimed")
        self.assertEqual(list_pending(self.control / "runtime"), ())


class DispatcherTests(unittest.TestCase):
    def make_official(self, directory: Path, code: int) -> Path:
        path = directory / "Official CLI With Spaces"
        path.write_text(
            "#!/bin/sh\n"
            f"printf 'official sentinel %s\\n' \"$*\"\n"
            f"exit {code}\n"
        )
        path.chmod(0o700)
        return path

    def test_root_help_preserves_successful_output_then_appends_once(self):
        with tempfile.TemporaryDirectory() as temporary:
            official = self.make_official(Path(temporary), 0)
            output = io.StringIO()
            with patch.dict(
                os.environ, {"SPLASH_CONTROL_OFFICIAL_OMLX": str(official)}
            ), contextlib.redirect_stdout(output):
                code = dispatcher_main(["--help"])

            rendered = output.getvalue()
            self.assertEqual(code, 0)
            self.assertIn("official sentinel --help", rendered)
            self.assertEqual(rendered.count("Splash Control extensions"), 1)

    def test_root_help_preserves_failure_without_extension(self):
        with tempfile.TemporaryDirectory() as temporary:
            official = self.make_official(Path(temporary), 7)
            output = io.StringIO()
            with patch.dict(
                os.environ, {"SPLASH_CONTROL_OFFICIAL_OMLX": str(official)}
            ), contextlib.redirect_stdout(output):
                code = dispatcher_main(["-h"])

            self.assertEqual(code, 7)
            self.assertNotIn("Splash Control extensions", output.getvalue())

    def test_ordinary_command_execs_exact_official_argv(self):
        captured = []
        with patch.dict(
            os.environ,
            {"SPLASH_CONTROL_OFFICIAL_OMLX": "/tmp/Official CLI With Spaces"},
        ), patch(
            "splash_control.dispatcher.os.execve",
            side_effect=lambda path, argv, env: (captured.append((path, argv, env)), (_ for _ in ()).throw(RuntimeError()))[1],
        ):
            with self.assertRaises(RuntimeError):
                dispatcher_main(["serve", "argument with spaces", "\u2603"])

        self.assertEqual(
            captured[0][1],
            ["/tmp/Official CLI With Spaces", "serve", "argument with spaces", "\u2603"],
        )

    def test_reserved_alias_routes_only_the_first_argument(self):
        with patch("splash_control.dispatcher.cli_main", return_value=12) as canonical:
            code = dispatcher_main(["splash-serve", "--model", "Exact Model", "--dry-run"])

        self.assertEqual(code, 12)
        canonical.assert_called_once_with(["serve", "--model", "Exact Model", "--dry-run"])

    def test_dispatcher_subcommand_help_uses_extension_program_name(self):
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            code = dispatcher_main(["splash-serve", "--help"])

        self.assertEqual(code, 0)
        self.assertIn("usage: omlx splash-serve", output.getvalue())
        self.assertIn("--moe-ssd-offload", output.getvalue())


if __name__ == "__main__":
    unittest.main()
