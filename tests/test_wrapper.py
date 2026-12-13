import json
import struct
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from splash_control.catalog import splash_repo_id
from splash_control.launcher import LaunchError
from splash_control.managed import receipt_path, saved_launch
from splash_control.metadata import inspect_checkpoint


class WrapperTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        root = Path(directory.name)
        self.home = root / ".omlx"
        self.hub = self.home / "splash/hub"
        self.runtime = self.home / "splash-control/runtime"
        self.real = root / "Fake Splash"
        self.real.write_text("#!/bin/sh\nexit 0\n")
        self.real.chmod(0o700)
        self.launcher = root / "wrapper"
        self.model = "Exact Model"
        self.checkpoint = root / "models" / self.model
        self.checkpoint.mkdir(parents=True)
        encoded = json.dumps({
            "language_model.model.layers.0.mlp.switch_mlp.gate_proj.weight": {"dtype": "BF16", "shape": [50], "data_offsets": [0, 100]},
            "language_model.model.ngram_embedding.weight": {"dtype": "BF16", "shape": [100], "data_offsets": [100, 300]},
        }).encode()
        (self.checkpoint / "model.safetensors").write_bytes(struct.pack("<Q", len(encoded)) + encoded + bytes(300))
        self.config = self.checkpoint / "config.json"
        self.config.write_text(json.dumps({"text_config": {"model_type": "qwen4_moe_text"}}))
        self.staged = splash_repo_id(self.model)
        repo = self.hub / ("models--" + self.staged.replace("/", "--"))
        (repo / "refs").mkdir(parents=True)
        revision = "a" * 40
        (repo / "refs/main").write_text(revision)
        self.snapshot = repo / "snapshots" / revision
        self.snapshot.mkdir(parents=True)
        for path in self.checkpoint.iterdir():
            (self.snapshot / path.name).symlink_to(path)
        (self.home / "settings.json").write_text(json.dumps({"model": {"model_dirs": [str(self.checkpoint.parent)]}}))
        (self.home / "model_settings.json").write_text(json.dumps({"version": 3, "models": {self.model: {
            "external_engine": "splash", "max_context_window": 8192,
            "moe_expert_offload_enabled": True, "moe_expert_offload_resident_fraction": 0.7,
            "qwen4_ple_ssd_offload": True,
        }}}))
        self.preferences = {"enabled": True, "real_splash_path": str(self.real), "models": {self.model: {
            "inherit_approved": True, "checkpoint_fingerprint": inspect_checkpoint(self.checkpoint).fingerprint,
        }}}
        self.arguments = ("serve", "--model", self.staged, "--offline", "--draft-model", "/tmp/draft",
                          "--host", "127.0.0.1", "--port", "49152", "--no-webui", "--idle-release", "off",
                          "--max-context", "8192", "--max-memory", "5000")
        contract = patch("splash_control.managed.verify_engine")
        contract.start()
        self.addCleanup(contract.stop)

    def plan(self, *args):
        return saved_launch(self.launcher, args or self.arguments, self.preferences, self.home, self.runtime, str(self.hub))

    def test_saved_policy_applies_to_each_supervised_start_and_keeps_argv(self):
        for _ in range(2):
            plan = self.plan()
            self.assertEqual(plan.argv[1:-4], self.arguments)
            self.assertEqual(plan.argument_additions, ("--expert-memory", "70", "--ple-memory", "auto"))
        receipt = json.loads(receipt_path(self.runtime, self.model).read_bytes())
        self.assertEqual(receipt["phase"], "before_exec")

    def test_upstream_policy_takes_independent_precedence(self):
        plan = self.plan(*self.arguments, "--ple-memory", "off")
        self.assertEqual(plan.argument_additions, ("--expert-memory", "70"))

    def test_saved_runtime_uses_rc2_settings_and_records_effective_launch_overrides(self):
        path = self.home / "model_settings.json"
        settings = json.loads(path.read_bytes())
        settings["version"] = 4
        path.write_text(json.dumps(settings))
        requested = {"kv_format": "nvfp4", "ane_prefill": "yes"}
        self.preferences["models"][self.model]["runtime"] = requested
        plan = self.plan(*self.arguments, "--kv-format=int8", "--disable-ane")
        self.assertEqual(plan.argv[1 : 1 + len(self.arguments)], self.arguments)
        self.assertNotIn("--disable-ane", plan.argv)
        receipt = json.loads(receipt_path(self.runtime, self.model).read_bytes())
        self.assertEqual(receipt["runtime_overrides"], requested)
        self.assertEqual(receipt["runtime_arguments"], ["--kv-format", "nvfp4"])
        self.assertEqual(receipt["runtime_omissions"], ["--disable-ane"])
        self.assertEqual(json.loads(path.read_bytes()), settings)

    def test_unmanaged_launch_and_non_serve_preserve_arguments(self):
        self.preferences["models"].clear()
        self.assertEqual(self.plan("serve", "--help").argv, (str(self.real), "serve", "--help"))
        self.assertEqual(self.plan("--version").argument_additions, ())

    def test_context_flags_pass_through_without_a_companion_override(self):
        settings_path = self.home / "model_settings.json"
        settings = json.loads(settings_path.read_bytes())
        settings["models"][self.model]["max_context_window"] = 449_536
        original = json.dumps(settings)
        settings_path.write_text(original)
        cap_index = self.arguments.index("--max-context")
        remaining = self.arguments[:cap_index] + self.arguments[cap_index + 2:]
        for upstream in (remaining, remaining + ("--max-context", "449536"),
                         remaining + ("--max-context=32768",)):
            with self.subTest(upstream=upstream):
                plan = self.plan(*upstream)
                self.assertEqual(plan.argv[1:], upstream + ("--expert-memory", "70", "--ple-memory", "auto"))
                receipt = json.loads(receipt_path(self.runtime, self.model).read_bytes())
                self.assertNotIn("requested_context", receipt)
                self.assertNotIn("forwarded_context", receipt)
                self.assertEqual(settings_path.read_text(), original)

    def test_refuses_changed_checkpoint_and_mismatched_staging(self):
        original = self.config.read_bytes()
        self.config.write_bytes(original + b"\n")
        with self.assertRaisesRegex(LaunchError, "checkpoint changed"):
            self.plan()
        part = self.snapshot / "model.safetensors"
        part.unlink()
        part.write_bytes(b"wrong weights")
        with self.assertRaisesRegex(LaunchError, "shard identity"):
            self.plan()

    def test_full_residency_requires_fit(self):
        self.preferences["models"][self.model]["expert_memory"] = "off"
        with self.assertRaisesRegex(LaunchError, "memory-fit"):
            self.plan()

    def test_safetensors_cannot_implicitly_route_to_splash(self):
        (self.home / "model_settings.json").write_text('{"version": 3, "models": {}}')
        with self.assertRaisesRegex(LaunchError, "no longer routes to Splash"):
            self.plan()

    def test_generated_split_gguf_uses_exact_source_and_stage_links(self):
        root = self.checkpoint.parent.parent
        source = self.checkpoint / "gguf"
        generated = root / "generated" / self.model
        split = generated / "split"
        source.mkdir()
        split.mkdir(parents=True)

        def part(name: str, tensor: str) -> None:
            tensor_name = tensor.encode()
            body = bytearray(b"GGUF")
            body.extend(struct.pack("<IQQ", 3, 1, 1))
            encoded_key = b"general.architecture"
            body.extend(struct.pack("<Q", len(encoded_key)) + encoded_key)
            body.extend(struct.pack("<I", 8))
            body.extend(struct.pack("<Q", len(b"qwen4exp")) + b"qwen4exp")
            body.extend(struct.pack("<Q", len(tensor_name)) + tensor_name)
            body.extend(struct.pack("<I", 1))
            body.extend(struct.pack("<QIQ", 32, 8, 0))
            body.extend(b"\0" * ((-len(body)) % 32))
            body.extend(b"x" * 34)
            (source / name).write_bytes(body)

        names = ["model-00001-of-00002.gguf", "model-00002-of-00002.gguf"]
        tensors = [
            "blk.0.ffn_gate_exps.weight",
            "per_layer_token_embd.weight",
        ]
        for name, tensor in zip(names, tensors, strict=True):
            part(name, tensor)
            (split / name).symlink_to(source / name)
        generated_config = generated / "config.json"
        generated_config.write_text(
            json.dumps(
                {
                    "text_config": {"model_type": "qwen4_exp_text"},
                    "omlx_gguf": {
                        "parts": [f"split/{name}" for name in names],
                        "directory": str(source),
                        "source_parts": names,
                    },
                }
            )
        )
        for path in sorted(self.snapshot.iterdir(), reverse=True):
            path.unlink()
        (self.snapshot / "config.json").symlink_to(generated_config)
        (self.snapshot / "split").mkdir()
        for name in names:
            (self.snapshot / "split" / name).symlink_to(source / name)
        self.preferences["models"][self.model]["checkpoint_fingerprint"] = (
            inspect_checkpoint(generated).fingerprint
        )
        staged = f"{self.staged}:split"
        arguments = tuple(staged if item == self.staged else item for item in self.arguments)

        plan = self.plan(*arguments)

        self.assertEqual(
            plan.argument_additions,
            ("--expert-memory", "23", "--ple-memory", "auto"),
        )
        settings = self.home / "model_settings.json"
        fingerprint = self.preferences["models"][self.model]["checkpoint_fingerprint"]
        self.preferences["models"][self.model] = {"checkpoint_fingerprint": fingerprint}
        for record in ({}, {self.model: {"external_engine": None}}, None):
            with self.subTest(saved_settings=record):
                if record is None:
                    settings.unlink()
                else:
                    settings.write_text(json.dumps({"version": 3, "models": record}))
                plan = self.plan(*arguments)
                self.assertEqual(plan.argv[1:], arguments)
                receipt = json.loads(receipt_path(self.runtime, self.model).read_bytes())
                self.assertEqual(receipt["checkpoint_fingerprint"], fingerprint)
                self.assertEqual(receipt["policy"], [])
        settings.write_text(json.dumps({
            "version": 3, "models": {self.model: {"external_engine": "transformers"}},
        }))
        with self.assertRaisesRegex(LaunchError, "no longer routes to Splash"):
            self.plan(*arguments)

        staged_part = self.snapshot / "split" / names[0]
        staged_part.unlink()
        staged_part.symlink_to(source / names[1])
        with self.assertRaisesRegex(LaunchError, "shard identity"):
            self.plan(*arguments)
