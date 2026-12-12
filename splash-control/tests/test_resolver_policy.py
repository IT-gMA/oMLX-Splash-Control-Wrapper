import json
import unittest
from dataclasses import replace

from splash_control.metadata import Capability, CheckpointMetadata
from splash_control.resolver import ResolutionError, resolve_policy


EXPERT_BYTES = 18_119_393_280
PLE_BYTES = 12_800_286_722


def metadata(moe: str = "supported", ple: str = "supported") -> CheckpointMetadata:
    expert_bytes = EXPERT_BYTES if moe == "supported" else None
    ple_bytes = PLE_BYTES if ple == "supported" else None
    return CheckpointMetadata(
        model_id="Qwen4-test",
        checkpoint_path="/fixture/Qwen4-test",
        format="safetensors",
        architecture="qwen4_moe_text",
        checkpoint_bytes=35_215_477_491,
        tensor_bytes=35_215_020_666,
        routed_expert_bytes=expert_bytes,
        ple_table_bytes=ple_bytes,
        ple_tensor_count=385 if ple_bytes is not None else 0,
        expert_tensor_count=360 if expert_bytes is not None else 0,
        tensor_count=3260,
        shard_count=7,
        fingerprint="fixture-fingerprint",
        moe=Capability(moe, "fixture"),
        ple=Capability(ple, "fixture"),
    )


class ResolverPolicyTests(unittest.TestCase):
    def test_inherits_target_ple_and_exact_percent_residency(self):
        resolved = resolve_policy(
            model_id="Qwen4-test",
            metadata=metadata(),
            model_settings={
                "external_engine": "splash",
                "qwen4_ple_ssd_offload": True,
                "moe_expert_offload_enabled": True,
                "moe_expert_offload_resident_fraction": 0.7,
            },
        )

        self.assertEqual(resolved.ple.effective, "auto")
        self.assertEqual(resolved.expert.effective, "stream")
        self.assertEqual(
            resolved.expert.resident_bytes, EXPERT_BYTES * 70 // 100
        )
        self.assertEqual(
            resolved.argument_additions,
            ("--expert-memory", str(EXPERT_BYTES * 70 // 100), "--ple-memory", "auto"),
        )
        self.assertEqual(resolved.expert.source, "omlx_model")
        self.assertEqual(resolved.ple.source, "omlx_model")

    def test_legacy_false_values_are_not_activated_without_opt_in(self):
        resolved = resolve_policy(
            model_id="Qwen4-test",
            metadata=metadata(),
            model_settings={
                "external_engine": "splash",
                "qwen4_ple_ssd_offload": False,
                "moe_expert_offload_enabled": False,
                "moe_expert_offload_resident_fraction": 0.5,
            },
        )

        self.assertEqual(resolved.argument_additions, ())
        self.assertIn("migration_opt_in_required_expert", resolved.reason_codes)
        self.assertIn("migration_opt_in_required_ple", resolved.reason_codes)

    def test_approved_false_inheritance_resolves_to_full_resident_flags(self):
        resolved = resolve_policy(
            model_id="Qwen4-test",
            metadata=metadata(),
            model_settings={
                "external_engine": "splash",
                "qwen4_ple_ssd_offload": False,
                "moe_expert_offload_enabled": False,
            },
            companion_config={
                "schema_version": 1,
                "models": {"Qwen4-test": {"inherit_approved": True}},
            },
        )

        self.assertEqual(resolved.ple.effective, "off")
        self.assertEqual(resolved.expert.effective, "off")
        self.assertIn("--expert-memory", resolved.argument_additions)
        self.assertIn("--ple-memory", resolved.argument_additions)
        self.assertEqual(resolved.expert.memory_fit, "unknown")

    def test_unsupported_capability_reports_not_applicable_not_migration(self):
        resolved = resolve_policy(
            model_id="Dense-test",
            metadata=metadata(moe="unsupported", ple="unsupported"),
            model_settings={
                "external_engine": "splash",
                "qwen4_ple_ssd_offload": False,
                "moe_expert_offload_enabled": False,
            },
        )

        self.assertEqual(resolved.expert.effective, "not_applicable")
        self.assertEqual(resolved.ple.effective, "not_applicable")
        self.assertNotIn("migration_opt_in_required_expert", resolved.reason_codes)
        self.assertNotIn("migration_opt_in_required_ple", resolved.reason_codes)
        self.assertEqual(resolved.argument_additions, ())

    def test_explicit_ple_on_non_ple_model_is_ignored_clearly(self):
        resolved = resolve_policy(
            model_id="Dense-test",
            metadata=metadata(moe="unsupported", ple="unsupported"),
            model_settings={"external_engine": "splash"},
            overrides={"ple": "on", "expert_memory": "auto"},
        )

        self.assertEqual(resolved.argument_additions, ())
        self.assertIn("ple_not_applicable", resolved.reason_codes)
        self.assertIn("expert_not_applicable", resolved.reason_codes)

    def test_same_70_percent_and_ple_request_ignores_unsupported_features(self):
        inkling = replace(
            metadata(ple="unsupported"),
            model_id="Inkling-2-Mini-oQ4e-mtp",
            architecture="inkling2_loop_text",
            routed_expert_bytes=13_759_434_752,
        )
        dense = replace(
            metadata(moe="unsupported", ple="unsupported"),
            model_id="Qwen3.8-27B-oQ3e-mtp",
            architecture="qwen3_5",
        )
        cases = (
            (
                "Qwen4-35B-A3B-oQ4e-mtp",
                metadata(),
                ("--expert-memory", "12683575296", "--ple-memory", "auto"),
            ),
            (
                "Inkling-2-Mini-oQ4e-mtp",
                inkling,
                ("--expert-memory", "9631604326"),
            ),
            (
                "Qwen3.8-27B-oQ3e-mtp",
                dense,
                (),
            ),
        )

        for model, checkpoint, expected in cases:
            with self.subTest(model=model):
                resolved = resolve_policy(
                    model_id=model,
                    metadata=replace(checkpoint, model_id=model),
                    model_settings={
                        "external_engine": "splash",
                        "max_context_window": 32_768,
                    },
                    overrides={"expert_memory": "70%", "ple": "on"},
                )
                self.assertEqual(resolved.argument_additions, expected)

    def test_explicit_unknown_capability_fails_closed(self):
        unknown_metadata = metadata(moe="unknown", ple="unknown")
        with self.assertRaises(ResolutionError) as caught:
            resolve_policy(
                model_id="Future-test",
                metadata=unknown_metadata,
                model_settings={"external_engine": "splash"},
                overrides={"expert_memory": "70%"},
            )
        self.assertEqual(caught.exception.code, "expert_capability_unknown")

    def test_upstream_memory_flag_is_authoritative(self):
        supported_metadata = metadata()
        with self.assertRaises(ResolutionError) as caught:
            resolve_policy(
                model_id="Qwen4-test",
                metadata=supported_metadata,
                model_settings={"external_engine": "splash"},
                overrides={"expert_memory": "70%"},
                upstream_argv=["splash", "serve", "--expert-memory", "12G"],
            )
        self.assertEqual(caught.exception.code, "expert_upstream_conflict")

    def test_missing_inherited_setting_preserves_splash_auto_default(self):
        resolved = resolve_policy(
            model_id="Qwen4-test",
            metadata=metadata(),
            model_settings={"external_engine": "splash"},
        )

        self.assertEqual(resolved.expert.effective, "auto")
        self.assertEqual(resolved.ple.effective, "auto")
        self.assertIn("--expert-memory", resolved.argument_additions)
        self.assertIn("--ple-memory", resolved.argument_additions)

    def test_resolution_has_stable_json_shape(self):
        resolved = resolve_policy(
            model_id="Qwen4-test",
            metadata=metadata(),
            model_settings={"external_engine": "splash"},
            overrides={"expert_memory": "70%", "ple": "on"},
        )
        document = resolved.to_dict()
        serialized = json.dumps(document, sort_keys=True)

        self.assertIn('"schema_version": 1', serialized)
        self.assertIn('"argument_additions"', serialized)
        self.assertIn('"checkpoint_fingerprint"', serialized)
        self.assertIn('"warnings"', serialized)


if __name__ == "__main__":
    unittest.main()
