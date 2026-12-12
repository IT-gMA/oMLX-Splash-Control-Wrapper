import json
import tempfile
import unittest
from pathlib import Path

from splash_control.catalog import (
    CatalogError,
    load_model_profiles,
    load_model_settings,
    parse_catalog_document,
    resolve_file_settings,
    splash_repo_id,
    verify_staged_model_argument,
)


class CatalogTests(unittest.TestCase):
    def test_computes_exact_pinned_staged_identity(self):
        model_id = "Qwen4-35B-A3B-oQ4e-mtp"

        self.assertEqual(
            splash_repo_id(model_id),
            "omlx/Qwen4-35B-A3B-oQ4e-mtp-dccbbf48",
        )
        verify_staged_model_argument(
            "omlx/Qwen4-35B-A3B-oQ4e-mtp-dccbbf48:mtp",
            model_id,
        )
        with self.assertRaises(CatalogError):
            verify_staged_model_argument("Qwen4-35B-A3B-oQ4e-mtp", model_id)

    def test_staged_identity_preserves_exact_hash_and_truncated_slug_rules(self):
        first = splash_repo_id("a/b")
        second = splash_repo_id("a-b")
        sanitized = splash_repo_id("/" * 100)
        truncated = splash_repo_id("a" * 86 + "/tail")

        self.assertNotEqual(first, second)
        self.assertRegex(sanitized, r"^omlx/model-[0-9a-f]{8}$")
        self.assertNotIn("--", truncated.rsplit("-", 1)[0])

    def test_resolves_already_applied_profile_without_replaying_saved_template(self):
        settings = {
            "version": 3,
            "models": {
                "Exact Model": {
                    "external_engine": "splash",
                    "max_context_window": 8192,
                    "moe_expert_offload_resident_fraction": 0.25,
                    "active_profile_name": "profile-one",
                }
            },
        }
        profiles = {
            "version": 1,
            "profiles": {
                "Exact Model": {
                    "profile-one": {
                        "settings": {
                            "max_context_window": 32768,
                            "moe_expert_offload_resident_fraction": 0.7,
                        }
                    }
                }
            },
        }

        effective, source, active = resolve_file_settings(
            "Exact Model", settings, profiles
        )

        self.assertEqual(source, "omlx_profile")
        self.assertEqual(active, "profile-one")
        self.assertEqual(effective["max_context_window"], 8192)
        self.assertEqual(effective["moe_expert_offload_resident_fraction"], 0.25)
        self.assertEqual(effective["external_engine"], "splash")

    def test_discovery_settings_are_authoritative(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary) / "Exact Model"
            root.mkdir()
            catalog = parse_catalog_document(
                {
                    "models": [
                        {
                            "id": "Exact Model",
                            "model_path": str(root),
                            "display_name": "Display Name",
                            "model_format": "safetensors",
                            "config_model_type": "qwen4_moe_text",
                            "loaded": True,
                            "settings": {
                                "external_engine": "splash",
                                "active_profile_name": None,
                            },
                        }
                    ]
                }
            )

            self.assertEqual(catalog["Exact Model"].settings_source, "omlx_discovery")
            self.assertEqual(catalog["Exact Model"].model_path, root.resolve())
            self.assertTrue(catalog["Exact Model"].loaded)

    def test_discovery_row_without_saved_settings_stays_discoverable(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            catalog = parse_catalog_document(
                {
                    "models": [
                        {
                            "id": "Cache Only Model",
                            "model_path": str(root),
                            "settings": None,
                        }
                    ]
                },
                settings_document={"version": 3, "models": {}},
                profiles_document={"profiles": {}},
            )

            entry = catalog["Cache Only Model"]
            self.assertEqual(entry.settings, {})
            self.assertEqual(entry.settings_source, "omlx_unavailable")

    def test_discovery_row_with_missing_path_stays_discoverable(self):
        with tempfile.TemporaryDirectory() as temporary:
            missing = Path(temporary) / "Removed Model"
            catalog = parse_catalog_document(
                {
                    "models": [
                        {
                            "id": "Removed Model",
                            "model_path": str(missing),
                            "settings": {},
                        }
                    ]
                }
            )

            self.assertEqual(catalog["Removed Model"].model_path, missing.resolve())

    def test_rejects_duplicate_discovery_ids(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            row = {"id": "Exact Model", "model_path": str(root), "settings": {}}
            with self.assertRaises(CatalogError):
                parse_catalog_document({"models": [row, row]})

    def test_loads_only_verified_settings_schemas(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            settings_path = root / "model_settings.json"
            profiles_path = root / "model_profiles.json"
            settings_path.write_text(json.dumps({"version": 3, "models": {}}))
            profiles_path.write_text(json.dumps({"version": 1, "profiles": {}}))

            self.assertEqual(load_model_settings(settings_path)["models"], {})
            self.assertEqual(load_model_profiles(profiles_path)["profiles"], {})
            settings_path.write_text(json.dumps({"version": 2, "models": {}}))
            with self.assertRaises(CatalogError):
                load_model_settings(settings_path)


if __name__ == "__main__":
    unittest.main()
