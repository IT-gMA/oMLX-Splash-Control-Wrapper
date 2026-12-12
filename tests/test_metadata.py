import json
import struct
import tempfile
import unittest
from pathlib import Path

from splash_control.metadata import (
    MetadataError,
    inspect_checkpoint,
    validate_checkpoint_provenance,
)


def write_safetensors(path: Path, tensors: dict[str, tuple[str, list[int], bytes]]) -> None:
    header = {}
    offset = 0
    payload = bytearray()
    for name, (dtype, shape, data) in tensors.items():
        size = len(data)
        header[name] = {
            "dtype": dtype,
            "shape": shape,
            "data_offsets": [offset, offset + size],
        }
        payload.extend(data)
        offset += size
    encoded = json.dumps(header, separators=(",", ":")).encode()
    encoded += b" " * ((-len(encoded)) % 8)
    path.write_bytes(struct.pack("<Q", len(encoded)) + encoded + payload)


def write_gguf_string(stream, value: str) -> None:
    encoded = value.encode("utf-8")
    stream.extend(struct.pack("<Q", len(encoded)))
    stream.extend(encoded)


def write_gguf(path: Path, tensors: list[tuple[str, int, list[int], bytes]]) -> None:
    body = bytearray()
    body.extend(b"GGUF")
    body.extend(struct.pack("<IQQ", 3, len(tensors), 1))
    write_gguf_string(body, "general.architecture")
    body.extend(struct.pack("<I", 8))
    write_gguf_string(body, "qwen4exp")
    offset = 0
    for name, tensor_type, shape, data in tensors:
        write_gguf_string(body, name)
        body.extend(struct.pack("<I", len(shape)))
        body.extend(struct.pack("<" + "Q" * len(shape), *shape))
        body.extend(struct.pack("<IQ", tensor_type, offset))
        offset += len(data)
    body.extend(b"\0" * ((-len(body)) % 32))
    for _, _, _, data in tensors:
        body.extend(data)
    path.write_bytes(body)


class MetadataTests(unittest.TestCase):
    def test_inspects_exact_qwen4_stores_from_sharded_headers(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            first = {
                "language_model.model.layers.0.mlp.switch_mlp.gate_proj.weight": (
                    "U32",
                    [256, 8, 2],
                    b"a" * 11,
                ),
                "language_model.model.layers.0.mlp.switch_mlp.gate_proj.scales": (
                    "BF16",
                    [256, 8],
                    b"b" * 13,
                ),
                "language_model.model.layers.0.mlp.shared_expert.gate_proj.weight": (
                    "U32",
                    [8, 2],
                    b"x" * 17,
                ),
                "language_model.model.layers.0.mlp.gate.weight": (
                    "BF16",
                    [8, 256],
                    b"r" * 19,
                ),
            }
            second = {
                "language_model.model.layers.0.mlp.switch_mlp.down_proj.biases": (
                    "BF16",
                    [256, 8],
                    b"c" * 7,
                ),
                "language_model.model.layers.1.ple.ple_embedding.ngram_embedding.shards.0.weight": (
                    "U32",
                    [10, 4],
                    b"p" * 23,
                ),
                "language_model.model.layers.1.ple.ple_embedding.ngram_embedding.shards.0.scales": (
                    "BF16",
                    [10, 1],
                    b"q" * 29,
                ),
                "language_model.model.layers.1.ple.ple_embedding.layer_multipliers": (
                    "F32",
                    [4],
                    b"z" * 31,
                ),
            }
            write_safetensors(root / "model-00001-of-00002.safetensors", first)
            write_safetensors(root / "model-00002-of-00002.safetensors", second)
            (root / "model.safetensors.index.json").write_text(
                json.dumps(
                    {
                        "metadata": {"total_size": 150},
                        "weight_map": {
                            name: "model-00001-of-00002.safetensors"
                            for name in first
                        }
                        | {
                            name: "model-00002-of-00002.safetensors"
                            for name in second
                        },
                    }
                )
            )
            (root / "config.json").write_text(
                json.dumps(
                    {
                        "model_type": "qwen4_moe",
                        "text_config": {
                            "model_type": "qwen4_moe_text",
                            "num_hidden_layers": 40,
                            "num_experts": 256,
                            "ple_layer_ids": [1],
                        },
                        "quantization": {
                            "bits": 4,
                            "group_size": 64,
                            "mode": "affine",
                        },
                    }
                )
            )

            metadata = inspect_checkpoint(root, model_id="Qwen4-test")

            self.assertEqual(metadata.moe.state, "supported")
            self.assertEqual(metadata.ple.state, "supported")
            self.assertEqual(metadata.routed_expert_bytes, 11 + 13 + 7)
            self.assertEqual(metadata.ple_table_bytes, 23 + 29)
            self.assertEqual(metadata.shard_count, 2)
            self.assertEqual(metadata.tensor_count, 8)
            self.assertTrue(metadata.fingerprint)

    def test_inspects_inkling_mixed_expert_storage_without_ple(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            tensors = {
                "model.layers.0.mlp.experts.w13.weight": (
                    "U8",
                    [128, 72],
                    b"a" * 101,
                ),
                "model.layers.0.mlp.experts.w13.global_scale": (
                    "F32",
                    [128],
                    b"b" * 17,
                ),
                "model.layers.20.mlp.experts.w2.biases": (
                    "BF16",
                    [128, 8],
                    b"c" * 41,
                ),
                "model.layers.20.mlp.gate.weight": (
                    "BF16",
                    [128, 1],
                    b"r" * 59,
                ),
            }
            write_safetensors(root / "model.safetensors", tensors)
            (root / "config.json").write_text(
                json.dumps(
                    {
                        "model_type": "inkling2_loop",
                        "text_config": {
                            "model_type": "inkling2_loop_text",
                            "num_hidden_layers": 24,
                            "n_routed_experts": 128,
                        },
                        "quantization": {
                            "bits": 4,
                            "group_size": 16,
                            "mode": "nvfp4",
                        },
                    }
                )
            )

            metadata = inspect_checkpoint(root, model_id="Inkling-test")

            self.assertEqual(metadata.moe.state, "supported")
            self.assertEqual(metadata.routed_expert_bytes, 101 + 17 + 41)
            self.assertEqual(metadata.ple.state, "unsupported")
            self.assertIsNone(metadata.ple_table_bytes)

    def test_inspects_qwen_gguf_expert_and_ple_bytes(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            gguf = root / "Qwen4.gguf"
            write_gguf(
                gguf,
                [
                    ("blk.0.ffn_gate_exps.weight", 8, [32], b"e" * 34),
                    ("blk.0.ffn_gate_inp.weight", 1, [1], b"r" * 2),
                    ("per_layer_token_embd.weight", 1, [32], b"p" * 64),
                ],
            )
            (root / "config.json").write_text(
                json.dumps(
                    {
                        "model_type": "qwen4_exp",
                        "text_config": {
                            "model_type": "qwen4_exp_text",
                            "num_hidden_layers": 40,
                            "num_experts": 256,
                        },
                        "omlx_gguf": {
                            "parts": [gguf.name],
                            "directory": str(root),
                        },
                    }
                )
            )

            metadata = inspect_checkpoint(root, model_id="Qwen4-GGUF")

            self.assertEqual(metadata.format, "gguf")
            self.assertEqual(metadata.moe.state, "supported")
            self.assertEqual(metadata.routed_expert_bytes, 34)
            self.assertEqual(metadata.ple.state, "supported")
            self.assertEqual(metadata.ple_table_bytes, 64)

    def test_unknown_gguf_store_type_fails_closed(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            gguf = root / "Future.gguf"
            write_gguf(
                gguf,
                [("blk.0.ffn_gate_exps.weight", 142, [32], b"x" * 17)],
            )
            (root / "config.json").write_text(
                json.dumps(
                    {
                        "model_type": "qwen4_exp",
                        "text_config": {"model_type": "qwen4_exp_text"},
                        "omlx_gguf": {"parts": [gguf.name], "directory": str(root)},
                    }
                )
            )

            metadata = inspect_checkpoint(root)

            self.assertEqual(metadata.moe.state, "unknown")
            self.assertIsNone(metadata.routed_expert_bytes)
            self.assertEqual(metadata.tensor_count, 1)
            self.assertIn("unverified quantization", metadata.warnings[0])

    def test_reads_hugging_face_snapshot_symlink_within_model_root(self):
        with tempfile.TemporaryDirectory() as temporary:
            repository = Path(temporary) / "models--example--model"
            snapshot = repository / "snapshots" / "revision"
            blobs = repository / "blobs"
            generated = Path(temporary) / "generated"
            snapshot.mkdir(parents=True)
            blobs.mkdir()
            generated.mkdir()
            blob = blobs / "tensor-hash"
            write_gguf(blob, [("token_embd.weight", 1, [1], b"x" * 2)])
            (snapshot / "model.gguf").symlink_to(blob)
            (generated / "config.json").write_text(
                json.dumps(
                    {
                        "model_type": "qwen3_5_text",
                        "omlx_gguf": {
                            "parts": ["model.gguf"],
                            "directory": str(snapshot),
                        },
                    }
                )
            )

            metadata = inspect_checkpoint(generated)

            self.assertEqual(metadata.format, "gguf")
            self.assertEqual(metadata.tensor_count, 1)
            self.assertEqual(metadata.moe.state, "unsupported")

    def test_reads_generated_split_gguf_from_exact_original_sources(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source = root / "models" / "model"
            generated = root / "generated" / "model"
            split = generated / "split"
            split.mkdir(parents=True)
            source.mkdir(parents=True)
            names = ["model-00001-of-00002.gguf", "model-00002-of-00002.gguf"]
            for index, name in enumerate(names):
                part = source / name
                write_gguf(part, [(f"tensor.{index}", 1, [1], bytes([index + 1]) * 2)])
                (split / name).symlink_to(part)
            (generated / "config.json").write_text(
                json.dumps(
                    {
                        "model_type": "qwen3_5_text",
                        "omlx_gguf": {
                            "source": str(source / names[0]),
                            "parts": [f"split/{name}" for name in names],
                            "directory": str(source),
                            "source_parts": names,
                        },
                    }
                )
            )

            metadata = inspect_checkpoint(generated)
            validate_checkpoint_provenance(generated, [root / "models"])

            self.assertEqual(metadata.format, "gguf")
            self.assertEqual(metadata.tensor_count, 2)
            self.assertEqual(metadata.shard_count, 2)

    def test_rejects_generated_gguf_link_mismatch_and_escaping_source(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source = root / "models" / "model"
            generated = root / "generated" / "model"
            source.mkdir(parents=True)
            (generated / "split").mkdir(parents=True)
            first = source / "first.gguf"
            second = source / "second.gguf"
            write_gguf(first, [("first", 1, [1], b"x" * 2)])
            write_gguf(second, [("second", 1, [1], b"y" * 2)])
            (generated / "split/first.gguf").symlink_to(second)
            (generated / "split/second.gguf").symlink_to(second)
            config = {
                "model_type": "qwen3_5_text",
                "omlx_gguf": {
                    "parts": ["split/first.gguf", "split/second.gguf"],
                    "directory": str(source),
                    "source_parts": ["first.gguf", "second.gguf"],
                },
            }
            (generated / "config.json").write_text(json.dumps(config))

            with self.assertRaisesRegex(MetadataError, "does not link"):
                inspect_checkpoint(generated)

            config["omlx_gguf"]["source_parts"][0] = "../outside.gguf"
            (generated / "config.json").write_text(json.dumps(config))
            with self.assertRaisesRegex(MetadataError, "unsafe GGUF part path"):
                inspect_checkpoint(generated)

    def test_rejects_out_of_range_safetensors_header(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            (root / "config.json").write_text(
                json.dumps(
                    {
                        "model_type": "qwen4_moe",
                        "text_config": {"model_type": "qwen4_moe_text"},
                    }
                )
            )
            (root / "model.safetensors").write_bytes(
                struct.pack("<Q", 64 * 1024 * 1024 + 1) + b"short"
            )

            with self.assertRaises(MetadataError):
                inspect_checkpoint(root, max_header_bytes=64 * 1024 * 1024)

    def test_unknown_architecture_does_not_guess_streaming_support(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            (root / "config.json").write_text(
                json.dumps(
                    {
                        "model_type": "future_moe",
                        "text_config": {"model_type": "future_moe_text"},
                    }
                )
            )
            write_safetensors(
                root / "model.safetensors",
                {"weights": ("BF16", [1], b"x" * 9)},
            )

            metadata = inspect_checkpoint(root)

            self.assertEqual(metadata.moe.state, "unknown")
            self.assertEqual(metadata.ple.state, "unknown")
            self.assertIsNone(metadata.routed_expert_bytes)
            self.assertIsNone(metadata.ple_table_bytes)


if __name__ == "__main__":
    unittest.main()
