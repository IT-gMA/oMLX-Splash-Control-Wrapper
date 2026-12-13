import unittest
from unittest.mock import patch

from splash_control import contracts


class EngineContractTests(unittest.TestCase):
    def test_only_reviewed_pair_with_matching_hashes_is_accepted(self):
        for version, matches_payload, allowed in (
            ("1.8.0", True, True),
            ("1.8.1", True, True),
            ("1.8.1", False, False),
            ("1.8.2", True, False),
        ):
            with self.subTest(version=version, matches_payload=matches_payload):
                with (
                    patch("pathlib.Path.is_file", return_value=True),
                    patch("splash_control.contracts.os.path.samefile", return_value=True),
                    patch("splash_control.updates.installed_versions",
                          return_value={"omlx": "0.8.6rc1", "splash": version}),
                    patch.object(contracts, "matches", return_value=matches_payload) as matches,
                ):
                    if not allowed:
                        with self.assertRaises(ValueError):
                            contracts.verify_engine(contracts.SPLASH)
                        continue
                    contracts.verify_engine(contracts.SPLASH)
                    binary = contracts.SPLASH_PAYLOAD / "engine/splash"
                    digest = contracts.SPLASH_RELEASE_DIGEST_OVERRIDES[version].get(binary, contracts.DIGESTS[binary])
                    matches.assert_any_call(binary, digest)
