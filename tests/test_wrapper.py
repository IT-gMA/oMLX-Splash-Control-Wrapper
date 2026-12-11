import json
import struct
import tempfile
import unittest
from pathlib import Path

from splash_control.config import save_config
from splash_control.metadata import inspect_checkpoint
from splash_control.state import StateError, list_pending, new_pending_launch, save_pending
from splash_control.wrapper import WrapperError, prepare_wrapper_launch


def write_safetensors(path: Path) -> None:
    payload = b"x" * 2
    header = json.dumps(
        {
            "language_model.model.layers.0.mlp.switch_mlp.gate_proj.weight": {
                "dtype": "BF16",
                "shape": [1],
                "data_offsets": [0, len(payload)],
            }
        },
        separators=(",", ":"),
    ).encode()
    header += b" " * ((-len(header)) % 8)
    path.write_bytes(struct.pack("<Q", len(header)) + header + payload)


def serve_argv(model_id: str) -> list[str]:
    return [
        "serve",
        "--model",
        f"omlx/{model_id}-deadbeef:split",
        "--offline",
        "--draft-model",
        "/tmp/draft",
        "--host",
        "127.0.0.1",
        "--port",
        "49152",
        "--no-webui",
        "--idle-release",
        "off",
    ]


class WrapperTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary.name)
        self.home = self.root / "home"
        self.runtime = self.home / "runtime"
        self.wrapper = self.root / "wrapper"
        self.real = self.root / "real splash"
        self.wrapper.write_text("#!/bin/sh\nexit 0\n")
        self.real.write_text("#!/bin/sh\nexit 0\n")
        self.wrapper.chmod(0o700)
        self.real.chmod(0o700)
        self.checkpoint = self.root / "checkpoint"
        self.checkpoint.mkdir()
        write_safetensors(self.checkpoint / "model.safetensors")
        (self.checkpoint / "config.json").write_text(
            json.dumps(
                {
                    "model_type": "qwen4_moe",
                    "text_config": {"model_type": "qwen4_moe_text"},
                }
            )
        )
        self.model_id = "Exact Model"
        from splash_control.catalog import splash_repo_id

        self.staged = splash_repo_id(self.model_id)
        save_config(
            self.home / "config.json",
            {
                "schema_version": 1,
                "enabled": True,
                "real_splash_path": str(self.real),
                "defaults": {},
                "models": {},
            },
        )

    def tearDown(self):
        self.temporary.cleanup()

    def argv(self) -> list[str]:
        argv = serve_argv(self.model_id)
        model_index = argv.index("--model")
        argv[model_index + 1] = self.staged + ":split"
        return argv

    def pending(self):
        metadata = inspect_checkpoint(self.checkpoint, model_id=self.model_id)
        return new_pending_launch(
            model_id=self.model_id,
            checkpoint_path=self.checkpoint,
            checkpoint_fingerprint=metadata.fingerprint,
            argument_additions=("--expert-memory", "1234", "--ple-memory", "auto"),
        )

    def test_claims_verified_pending_launch_and_preserves_argv(self):
        record = self.pending()
        save_pending(self.runtime, record)
        upstream = self.argv()

        decision = prepare_wrapper_launch(
            launcher_path=self.wrapper,
            upstream_argv=upstream,
            config_path=self.home / "config.json",
            state_root=self.runtime,
            launcher_pid=321,
        )

        self.assertEqual(decision.reason, "managed_pending_launch")
        self.assertEqual(decision.plan.argv[1 : 1 + len(upstream)], tuple(upstream))
        self.assertEqual(decision.plan.argv[-4:], record.argument_additions)
        claimed = list_pending(self.runtime)
        self.assertEqual(claimed[0].status, "claimed")
        self.assertEqual(claimed[0].launcher_pid, 321)

    def test_unmanaged_and_non_serve_launches_pass_through(self):
        unmanaged = prepare_wrapper_launch(
            launcher_path=self.wrapper,
            upstream_argv=self.argv(),
            config_path=self.home / "config.json",
            state_root=self.runtime,
            launcher_pid=321,
        )
        version = prepare_wrapper_launch(
            launcher_path=self.wrapper,
            upstream_argv=["--version"],
            config_path=self.home / "config.json",
            state_root=self.runtime,
            launcher_pid=321,
        )

        self.assertEqual(unmanaged.reason, "unmanaged_passthrough")
        self.assertEqual(unmanaged.plan.argument_additions, ())
        self.assertEqual(version.reason, "non_serve_passthrough")
        self.assertEqual(version.plan.argv, (str(self.real), "--version"))

    def test_refuses_changed_checkpoint_before_claim(self):
        record = self.pending()
        save_pending(self.runtime, record)
        (self.checkpoint / "config.json").write_text(
            json.dumps(
                {
                    "model_type": "qwen4_moe",
                    "text_config": {"model_type": "qwen4_moe_text"},
                    "changed": True,
                }
            )
        )

        upstream = self.argv()
        with self.assertRaises(WrapperError):
            prepare_wrapper_launch(
                launcher_path=self.wrapper,
                upstream_argv=upstream,
                config_path=self.home / "config.json",
                state_root=self.runtime,
                launcher_pid=321,
            )
        self.assertEqual(list_pending(self.runtime)[0].status, "pending")

    def test_refuses_ambiguous_pending_records(self):
        save_pending(self.runtime, self.pending())
        save_pending(self.runtime, self.pending())

        upstream = self.argv()
        with self.assertRaises(StateError):
            prepare_wrapper_launch(
                launcher_path=self.wrapper,
                upstream_argv=upstream,
                config_path=self.home / "config.json",
                state_root=self.runtime,
                launcher_pid=321,
            )


if __name__ == "__main__":
    unittest.main()
