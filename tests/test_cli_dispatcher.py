import contextlib
import io
import json
import os
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from splash_control import cli, operations
from splash_control.client import ClientError, OMLXEndpoint
from splash_control.config import save_config
from splash_control.dispatcher import main as dispatcher_main
from splash_control.managed import write_receipt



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

    def test_catalog_projects_live_splash_eligibility_without_inferring_from_names_or_assignment(self):
        splash = {"id": "splash", "compatible": True}
        rows = [
            {"id": "New checkpoint from a future family", "external_engines": [{"id": "other", "compatible": False}, splash]},
            {"id": "Target needs its draft", "external_engines": [
                {"id": "splash", "compatible": False, "reason": "Draft missing", "draft_repo": "org/draft-v2"},
            ]},
            {"id": "Supported-looking DFlash2 name", "is_helper": True, "external_engines": []},
            {"id": "Target also used as another engine's draft", "is_helper": True, "external_engines": [splash]},
            {"id": "Native DFlash only", "dflash_compatible": True, "external_engines": [
                {"id": "splash", "compatible": False, "reason": "Unsupported format"},
            ]},
            {"id": "Utility", "source_type": "builtin", "external_engines": []},
            {"id": "Other engine only", "external_engines": [{"id": "other", "compatible": True}]},
            {"id": "Old schema", "settings": {"external_engine": "splash", "temperature": 0.5}},
            {"id": "Malformed verdict", "external_engines": [{"id": "splash", "compatible": "true"}]},
        ]
        client = SimpleNamespace(models=lambda: {"models": rows})
        result = operations.catalog(SimpleNamespace(client=lambda: client))
        models = {model["id"]: model for model in result["models"]}

        self.assertEqual(result["source"], "omlx_discovery")
        self.assertEqual(
            [model["splash_eligibility"]["state"] for model in models.values()],
            ["eligible", "draft_required", "helper", "eligible", "ineligible", "ineligible", "ineligible", "unknown", "unknown"],
        )
        self.assertEqual(models[rows[0]["id"]]["settings"], {"external_engine": None})
        self.assertEqual(models["Target needs its draft"]["splash_eligibility"], {
            "state": "draft_required", "reason": "Draft missing", "draft_repo": "org/draft-v2",
        })
        self.assertEqual(models["Native DFlash only"]["splash_eligibility"]["reason"], "Unsupported format")
        self.assertEqual(models["Old schema"]["settings"], {"external_engine": "splash"})
        self.assertNotIn("external_engines", models[rows[0]["id"]])

    def test_offline_catalog_keeps_assignment_but_cannot_verify_eligibility(self):
        def offline():
            raise ClientError("unavailable")

        with tempfile.TemporaryDirectory() as temporary:
            home = Path(temporary)
            (home / "model_settings.json").write_text(json.dumps({
                "version": 3, "models": {"Saved Splash model": {"external_engine": "splash"}},
            }))
            result = operations.catalog(SimpleNamespace(client=offline, omlx_home=home))

        self.assertEqual(result["source"], "offline_settings")
        self.assertEqual(result["models"][0]["settings"], {"external_engine": "splash"})
        self.assertEqual(result["models"][0]["splash_eligibility"]["state"], "unknown")

    def test_catalog_projects_discovered_format_and_family_without_using_names(self):
        splash = {"id": "splash", "compatible": True}
        rows = [
            {"id": "arbitrary-a", "model_format": None, "config_model_type": "qwen4_moe",
             "external_engines": [splash]},
            {"id": "arbitrary-b", "model_format": "gguf", "config_model_type": "qwen3_5",
             "external_engines": [splash]},
            {"id": "arbitrary-c", "model_format": None, "config_model_type": "inkling2_loop",
             "external_engines": [splash]},
            {"id": "bogus-Qwen4-MLX", "external_engines": [splash]},
        ]
        client = SimpleNamespace(models=lambda: {"models": rows})
        result = operations.catalog(SimpleNamespace(client=lambda: client))
        self.assertEqual(
            [(row["library_format"], row["architecture"]) for row in result["models"]],
            [("MLX", "Qwen4"), ("GGUF", "Qwen3.5"), ("MLX", "Inkling 2"), (None, None)],
        )

    def test_sampling_preview_exposes_only_explicit_allowlisted_exact_model_values(self):
        model = "Exact Model"
        client = SimpleNamespace(models=lambda: {"models": [
            {"id": "eXaCt MoDeL", "settings": {"temperature": 0.9}},
            {"id": model, "settings": {
                "temperature": 0, "top_k": 20, "force_sampling": False,
                "min_p": float("nan"), "api_key": "secret", "max_context_window": 449_536,
            }},
            {"id": "Empty Model"},
        ]})
        context = SimpleNamespace(client=lambda: client)
        namespace = cli.build_parser().parse_args(["sampling", "--model", model, "--json"])
        document, state = cli._dispatch(namespace, context)
        self.assertEqual(state, "ok")
        self.assertEqual(document, {"schema_version": 1, "model_id": model,
                                    "sampling": {"temperature": 0, "top_k": 20, "force_sampling": False}})
        self.assertEqual(operations.sampling_preview(context, "Empty Model")["sampling"], {})
        with self.assertRaises(ValueError):
            operations.sampling_preview(context, "EXACT MODEL")

    def test_connection_uses_configured_endpoint_and_verifies_health(self):
        configured_endpoint = OMLXEndpoint.local_http("127.0.0.1", 8420, "secret")
        endpoint = configured_endpoint.to_dict()
        namespace = cli.build_parser().parse_args(["connection", "--json"])
        for response, state in [({"status": "healthy"}, "reachable"), (None, "unreachable")]:
            with self.subTest(state=state):
                client = SimpleNamespace(endpoint=configured_endpoint, health=lambda: response)
                context = SimpleNamespace(
                    configured_client=lambda *, timeout: client,
                    endpoint_override=lambda: None,
                )
                self.assertEqual(cli._connection_command(context, namespace), {
                    "schema_version": 1,
                    "state": state,
                    "endpoint": endpoint,
                    "configured_endpoint": endpoint,
                    "override": None,
                    "override_present": False,
                    "override_error": None,
                    "lifecycle_allowed": True,
                })

        def unavailable(**_kwargs):
            raise ClientError("settings unavailable")

        self.assertEqual(
            cli._connection_command(
                SimpleNamespace(configured_client=unavailable, endpoint_override=lambda: None),
                namespace,
            ),
            {
                "schema_version": 1,
                "state": "unavailable",
                "endpoint": None,
                "configured_endpoint": None,
                "override": None,
                "override_present": False,
                "override_error": None,
                "lifecycle_allowed": False,
            },
        )

    def test_connection_override_persists_but_disables_lifecycle_actions(self):
        with tempfile.TemporaryDirectory() as temporary:
            with patch.dict(os.environ, {
                "OMLX_HOME": str(Path(temporary) / "omlx"),
                "SPLASH_CONTROL_HOME": str(Path(temporary) / "control"),
            }):
                context = cli.CLIContext()
                configured = SimpleNamespace(
                    endpoint=OMLXEndpoint.local_http("127.0.0.1", 8000, "secret"),
                    health=lambda: {"status": "healthy"},
                )
                override = OMLXEndpoint.local_http("localhost", 9123)
                probe = SimpleNamespace(endpoint=override, health=lambda: {"status": "healthy"})
                apply = cli.build_parser().parse_args([
                    "connection", "--host", "localhost", "--port", "9123", "--json",
                ])
                with patch.object(context, "configured_client", return_value=configured), patch(
                    "splash_control.cli.OMLXClient", return_value=probe
                ):
                    report = cli._connection_command(context, apply)

                self.assertEqual(json.loads(context.endpoint_path.read_text()), {
                    "host": "localhost",
                    "port": 9123,
                })
                self.assertEqual(context.endpoint_path.stat().st_mode & 0o777, 0o600)
                self.assertEqual(report["override"], {"host": "localhost", "port": 9123})
                self.assertTrue(report["override_present"])
                self.assertIsNone(report["override_error"])
                self.assertEqual(report["endpoint"], override.to_dict())
                self.assertTrue(report["configured_endpoint"])
                self.assertFalse(report["lifecycle_allowed"])
                self.assertEqual(report["state"], "reachable")

                context.endpoint_path.write_text("{}")
                probe = cli.build_parser().parse_args(["connection", "--json"])
                with patch.object(context, "configured_client", return_value=configured):
                    invalid = cli._connection_command(context, namespace=probe)
                self.assertTrue(invalid["override_present"])
                self.assertIn("invalid", invalid["override_error"])
                self.assertFalse(invalid["lifecycle_allowed"])

                reset = cli.build_parser().parse_args(["connection", "--reset", "--json"])
                with patch.object(context, "configured_client", return_value=configured):
                    restored = cli._connection_command(context, reset)
                self.assertFalse(context.endpoint_path.exists())
                self.assertFalse(restored["override_present"])
                self.assertIsNone(restored["override_error"])
                self.assertTrue(restored["lifecycle_allowed"])
                self.assertEqual(restored["endpoint"], configured.endpoint.to_dict())

    def test_status_supplies_models_without_context_settings_or_legacy_receipt_values(self):
        model = "Exact Model"
        client = SimpleNamespace(
            endpoint=SimpleNamespace(to_dict=lambda: {"host": "127.0.0.1"}),
            status=lambda: {"models": []},
            models=lambda: {"models": [{"id": model, "loaded": False, "settings": {
                "external_engine": "splash", "max_context_window": 449_536, "temperature": 0.5,
            }}]},
            activity=lambda: {"models": [{"id": model, "active_requests": 0}]},
        )
        with tempfile.TemporaryDirectory() as temporary:
            state_root = Path(temporary)
            write_receipt(state_root, model, {
                "phase": "before_exec", "requested_context": 449_536, "forwarded_context": 32_768,
            })
            context = SimpleNamespace(client=lambda: client, state_root=state_root)
            namespace = SimpleNamespace(model=model, json=True)
            document, _ = cli._status_command(namespace, context)

        self.assertEqual(document["models"][0]["id"], model)
        self.assertEqual(document["model"]["settings"], {"external_engine": "splash"})
        self.assertEqual(document["last_launch"]["phase"], "before_exec")
        self.assertEqual(document["activity"]["active_requests"], 0)
        self.assertNotIn("context", json.dumps(document))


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
        feature = SimpleNamespace(effective="stream", memory_fit="managed", arguments=("--expert-memory", "1234"))
        ple = SimpleNamespace(effective="auto", memory_fit="managed", arguments=("--ple-memory", "auto"))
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
                model_format="safetensors",
                settings={"external_engine": "splash"},
                splash_eligibility={"state": "eligible", "reason": "oMLX confirmed"},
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

    def test_auto_activate_prepares_wrapper_before_live_load(self):
        namespace = cli.build_parser().parse_args(
            [
                "serve",
                "--model",
                "Exact Model",
                "--auto-activate",
                "--json",
            ]
        )
        activation = {
            "state": "activated",
            "changed": True,
        }
        with patch.object(cli.operations, "activate_for_load", return_value=activation) as activate, patch.object(
            cli.operations,
            "checked_load",
            return_value={"state": "loaded"},
        ) as load:
            result, state = cli._serve_command(namespace, cli.CLIContext())

        activate.assert_called_once()
        load.assert_called_once()
        self.assertEqual(state, "ok")
        self.assertEqual(result["activation"], activation)

    def test_context_overrides_are_rejected_by_the_cli(self):
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as error:
            cli.build_parser().parse_args(["serve", "--model", "Exact Model", "--max-context-window", "32768"])
        self.assertEqual(error.exception.code, 2)

    def test_load_failure_rolls_back_new_activation(self):
        namespace = cli.build_parser().parse_args(
            [
                "serve",
                "--model",
                "Exact Model",
                "--auto-activate",
                "--json",
            ]
        )
        activation = {"state": "activated", "changed": True}
        with patch.object(
            cli.operations, "activate_for_load", return_value=activation
        ), patch.object(
            cli.operations,
            "checked_load",
            side_effect=ValueError("load failed"),
        ), patch.object(cli.operations, "rollback_activation") as rollback:
            with self.assertRaisesRegex(ValueError, "load failed"):
                cli._serve_command(namespace, cli.CLIContext())

        rollback.assert_called_once()

    def test_load_refuses_stale_policy_before_request(self):
        context = cli.CLIContext()
        context.companion_home = self.control
        context.config_path = self.control / "config.json"
        context.omlx_home = self.omlx
        context.state_root = self.control / "runtime"
        loaded = context.config(required=True)
        loaded.document["models"]["Exact Model"] = {"checkpoint_fingerprint": "a" * 64}
        save_config(context.config_path, loaded.document)
        with patch("splash_control.operations.verify_engine"), patch(
            "splash_control.operations.inspect_model", return_value=self.result()
        ), patch.object(context, "client") as client:
            with self.assertRaisesRegex(ValueError, "save the policy"):
                operations.checked_load(context, "Exact Model", {}, 5)
            client.return_value.load_model.assert_not_called()

    def test_first_load_follows_eligibility_and_requires_consent_only_for_saved_assignment(self):
        for model_format, verdict, consent, actions in (
            ("gguf", "eligible", False, ["load"]),
            ("safetensors", "eligible", True, ["assign", "load"]),
            ("safetensors", "eligible", False, []),
            ("gguf", "draft_required", True, []),
            ("gguf", "unknown", True, []),
        ):
            with self.subTest(model_format=model_format, verdict=verdict, consent=consent):
                context = cli.CLIContext()
                context.companion_home = self.control
                context.config_path = self.control / "config.json"
                context.omlx_home = self.omlx
                context.state_root = self.control / "runtime"
                document = context.config(required=True).document
                document["models"] = {}
                save_config(context.config_path, document)
                result = self.result()
                result.entry.model_format = model_format
                result.entry.settings = {}
                result.entry.splash_eligibility = {"state": verdict, "reason": verdict}
                result.metadata.fingerprint = "a" * 64
                result.policy.argument_additions = ()
                posts = []
                exact_id = "Exact Model"

                def assign(model):
                    self.assertEqual(model, exact_id)
                    posts.append("assign")
                    result.entry.settings["external_engine"] = "splash"

                client = SimpleNamespace(
                    models=lambda: {"models": [{"id": exact_id, "loaded": "load" in posts}]},
                    activity=lambda: {"total_active_requests": 0, "total_waiting_requests": 0},
                    assign_splash=assign,
                    load_model=lambda model: posts.append("load"),
                )
                receipt = {"recorded_at": float("inf"), "checkpoint_fingerprint": "a" * 64, "policy": []}
                with patch.object(context, "client", return_value=client), patch(
                    "splash_control.operations.verify_engine"
                ), patch("splash_control.operations.inspect_model", return_value=result), patch(
                    "splash_control.operations.receipt", return_value=receipt
                ):
                    if actions:
                        answer = operations.checked_load(context, exact_id, {}, 5, assign_splash=consent)
                        self.assertEqual(answer["state"], "loaded")
                    else:
                        with self.assertRaisesRegex(ValueError, "eligibility|assignment"):
                            operations.checked_load(context, exact_id, {}, 5, assign_splash=consent)
                self.assertEqual(posts, actions)
                self.assertEqual(context.config(required=True).document["models"], (
                    {exact_id: {"checkpoint_fingerprint": "a" * 64}} if actions else {}
                ))

    def test_live_load_ignores_same_explicit_policy_for_unsupported_features(self):
        from splash_control import operations
        context = cli.CLIContext()
        context.companion_home = self.control
        context.config_path = self.control / "config.json"
        context.omlx_home = self.omlx
        context.state_root = self.control / "runtime"
        loaded = context.config(required=True)
        loaded.document["models"]["Exact Model"] = {
            "checkpoint_fingerprint": "a" * 64,
        }
        save_config(context.config_path, loaded.document)
        result = self.result()
        result.metadata.fingerprint = "a" * 64
        result.entry.loaded = True
        result.metadata.moe = SimpleNamespace(state="unsupported")
        result.metadata.ple = SimpleNamespace(state="unsupported")
        result.policy = SimpleNamespace(
            argument_additions=(),
            reason_codes=("expert_not_applicable", "ple_not_applicable"),
            expert=SimpleNamespace(effective="not_applicable", memory_fit="managed", arguments=()),
            ple=SimpleNamespace(effective="not_applicable", memory_fit="managed", arguments=()),
            to_dict=lambda: {"state": "not_applicable"},
        )
        requested = SimpleNamespace(argument_additions=())
        with patch("splash_control.operations.verify_engine"), patch(
            "splash_control.operations.inspect_model", return_value=result
        ), patch("splash_control.operations.resolve_policy", return_value=requested), patch.object(
            context, "client"
        ):
            answer = operations.checked_load(
                context,
                "Exact Model",
                {"expert_memory": "70%", "ple": "on"},
                5,
            )

        self.assertEqual(answer["state"], "already_loaded")

    def test_save_policy_accepts_unsupported_flags_when_capability_is_confirmed(self):
        from splash_control import operations
        context = cli.CLIContext()
        context.companion_home = self.control
        context.config_path = self.control / "config.json"
        context.omlx_home = self.omlx
        loaded = context.config(required=True)
        result = self.result()
        result.metadata.fingerprint = "a" * 64
        result.metadata.moe = SimpleNamespace(state="unsupported")
        result.metadata.ple = SimpleNamespace(state="unsupported")
        with patch("splash_control.operations.inspect_model", return_value=result), patch.object(
            context, "client"
        ):
            answer = operations.save_preferences(
                context,
                "Exact Model",
                "70%",
                "on",
                False,
                loaded.fingerprint,
                False,
            )

        saved = context.config(required=True).document["models"]["Exact Model"]
        self.assertEqual(answer["state"], "saved_for_next_load")
        self.assertEqual(saved["expert_memory"], "70%")
        self.assertEqual(saved["ple"], "on")
        self.assertNotIn("max_context_window", saved)
        self.assertEqual(saved["checkpoint_fingerprint"], "a" * 64)

    def test_managed_reload_returns_offload_evidence_without_context_settings(self):
        from splash_control import operations
        state = {"loaded": True, "posts": []}
        result = self.result()
        result.entry.loaded = True
        result.entry.settings["max_context_window"] = 449_536
        context = cli.CLIContext()
        context.companion_home = self.control
        context.config_path = self.control / "config.json"
        context.omlx_home = self.omlx
        context.state_root = self.control / "runtime"
        loaded = context.config(required=True)
        loaded.document["models"]["Exact Model"] = {"checkpoint_fingerprint": "a" * 64}
        result.metadata.fingerprint = "a" * 64
        save_config(context.config_path, loaded.document)
        def unload(model):
            state["posts"].append(("unload", model))
            state["loaded"] = False
            return {"status": "ok"}
        def load(model):
            state["posts"].append(("load", model))
            state["loaded"] = True
        client = SimpleNamespace(
            activity=lambda: {"total_active_requests": 0, "total_waiting_requests": 0},
            models=lambda: {"models": [{"id": "Exact Model", "loaded": state["loaded"], "is_loading": False}]},
            load_model=load, unload_model=unload,
        )
        evidence = {"recorded_at": float("inf"), "checkpoint_fingerprint": "a" * 64,
                    "policy": list(result.policy.argument_additions)}
        with patch.object(context, "client", return_value=client), patch(
            "splash_control.operations.verify_engine"
        ), patch("splash_control.operations.inspect_model", return_value=result), patch(
            "splash_control.operations.receipt", return_value=evidence
        ):
            answer = operations.checked_load(context, "Exact Model", {}, 5, reload=True)
        self.assertEqual(state["posts"], [("unload", "Exact Model"), ("load", "Exact Model")])
        self.assertEqual(answer["state"], "loaded")
        self.assertEqual(answer["requested_arguments"], list(result.policy.argument_additions))
        self.assertNotIn("context", json.dumps(answer))
        self.assertFalse(answer["runtime_residency_verified"])

    def test_previous_load_failure_refreshes_catalog_once_then_retries(self):
        from splash_control.client import ClientError
        from splash_control import operations

        state = {"loads": 0, "reloads": 0}
        result = self.result()
        context = cli.CLIContext()
        context.companion_home = self.control
        context.config_path = self.control / "config.json"
        context.omlx_home = self.omlx
        context.state_root = self.control / "runtime"
        loaded = context.config(required=True)
        loaded.document["models"]["Exact Model"] = {
            "checkpoint_fingerprint": "a" * 64,
        }
        save_config(context.config_path, loaded.document)
        result.metadata.fingerprint = "a" * 64

        def load_model(_):
            state["loads"] += 1
            if state["loads"] == 1:
                raise ClientError(
                    "conflict",
                    status=409,
                    detail="Model is unavailable after a previous load failure",
                )

        client = SimpleNamespace(
            activity=lambda: {
                "total_active_requests": 0,
                "total_waiting_requests": 0,
                "models": [],
            },
            models=lambda: {
                "models": [
                    {
                        "id": "Exact Model",
                        "loaded": state["loads"] > 1,
                        "is_loading": False,
                    }
                ]
            },
            models_status=lambda: {"models": []},
            load_model=load_model,
            reload_models=lambda: state.__setitem__(
                "reloads", state["reloads"] + 1
            ),
        )
        evidence = {
            "recorded_at": float("inf"),
            "checkpoint_fingerprint": "a" * 64,
            "policy": list(result.policy.argument_additions),
        }
        with patch.object(context, "client", return_value=client), patch(
            "splash_control.operations.verify_engine"
        ), patch(
            "splash_control.operations.inspect_model", return_value=result
        ), patch(
            "splash_control.operations.receipt", return_value=evidence
        ):
            answer = operations.checked_load(
                context, "Exact Model", {}, 5
            )

        self.assertEqual(answer["state"], "loaded")
        self.assertEqual(state, {"loads": 2, "reloads": 1})

    def test_refuses_other_loaded_or_loading_models_before_posting(self):
        from splash_control import operations

        for row in ({"id": "Native Model", "loaded": True}, {"id": "Loading Model", "is_loading": True}):
            with self.subTest(row=row), patch.dict(os.environ, self.environment), patch(
                "splash_control.operations.verify_engine"
            ), patch.object(cli.CLIContext, "client") as client, contextlib.redirect_stdout(io.StringIO()) as out:
                client.return_value.models.return_value = {"models": [row, {"id": "MarkItDown", "virtual": True, "loaded": True}]}
                self.assertEqual(cli.main(["serve", "--model", "Exact Model", "--json"]), cli.EXIT_STATE)
                response = json.loads(out.getvalue())
                self.assertEqual(response["code"], "other_models_present")
                self.assertEqual([model["id"] for model in response["models"]], [row["id"]])
                client.return_value.load_model.assert_not_called()
                client.return_value.unload_model.assert_not_called()

    def test_auto_activate_never_restarts_while_another_inference_model_is_loaded(self):
        with patch.dict(os.environ, self.environment), patch(
            "splash_control.operations.verify_engine"
        ), patch.object(cli.CLIContext, "client") as client, patch(
            "splash_control.operations.activate_runtime"
        ) as activate, contextlib.redirect_stdout(io.StringIO()) as out:
            client.return_value.models.return_value = {"models": [{"id": "Busy", "loaded": True}]}
            code = cli.main(["serve", "--model", "Exact Model", "--auto-activate", "--json"])
            self.assertEqual(code, cli.EXIT_STATE)
            self.assertEqual(json.loads(out.getvalue())["code"], "other_models_present")
            activate.assert_not_called()
            client.return_value.load_model.assert_not_called()

    def test_explicit_unload_uses_exact_route_and_waits_for_deferred_teardown(self):
        start = {"id": "Native Model", "loaded": True, "is_loading": False}
        end = {**start, "loaded": False}
        with patch.dict(os.environ, self.environment), patch.object(cli.CLIContext, "client") as client, contextlib.redirect_stdout(io.StringIO()) as out:
            client.return_value.models.side_effect = [{"models": [row]} for row in (start, start, end)]
            client.return_value.unload_model.return_value = {"status": "unloading"}
            self.assertEqual(cli.main(["unload", "--model", "Native Model", "--stop-active", "--json"]), 0)
            self.assertEqual(json.loads(out.getvalue())["state"], "unloaded")
            client.return_value.unload_model.assert_called_once_with("Native Model")
            client.return_value.load_model.assert_not_called()

    def test_busy_unload_never_posts(self):
        from splash_control import operations
        context = SimpleNamespace(state_root=self.control / "runtime")
        client = SimpleNamespace(
            models=lambda: {"models": [{"id": "Exact", "loaded": True, "is_loading": False}]},
            activity=lambda: {"total_active_requests": 1, "total_waiting_requests": 0},
            unload_model=lambda _: self.fail("must not send a destructive unload while busy"),
        )
        context.client = lambda: client
        with self.assertRaisesRegex(ValueError, "active or queued"):
            operations.checked_unload(context, "Exact")


class DispatcherTests(unittest.TestCase):
    def setUp(self):
        contract = patch("splash_control.dispatcher.verified_commands", return_value=frozenset())
        self.addCleanup(contract.stop)
        self.contract = contract.start()

    def test_collision_and_unknown_binary_forward_upstream(self):
        for known in (None, frozenset({"splash-serve"})):
            self.contract.return_value = known
            with patch("splash_control.dispatcher.os.execve") as upstream:
                dispatcher_main(["splash-serve", "--help"])
                self.assertEqual(upstream.call_args.args[1][1:], ["splash-serve", "--help"])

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
