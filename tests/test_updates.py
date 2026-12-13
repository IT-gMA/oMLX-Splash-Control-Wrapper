import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from splash_control.updates import UpdateError, _tested_record, run_update_check


OMLX_RELEASES = [
    {
        "tag_name": "v0.9.0rc1",
        "draft": False,
        "prerelease": False,
        "published_at": "2026-12-10T00:00:00Z",
        "html_url": "https://example.invalid/omlx-rc",
    },
    {
        "tag_name": "v0.8.5",
        "draft": False,
        "prerelease": False,
        "published_at": "2026-12-01T00:00:00Z",
        "html_url": "https://example.invalid/omlx-stable",
    },
    {
        "tag_name": "v9.0.0",
        "draft": True,
        "prerelease": False,
        "published_at": "2026-12-11T00:00:00Z",
        "html_url": "https://example.invalid/draft",
    },
]
SPLASH_RELEASES = [
    {
        "tag_name": "1.8.1",
        "draft": False,
        "prerelease": False,
        "published_at": "2026-12-09T00:00:00Z",
        "html_url": "https://example.invalid/splash-stable",
    }
]


class UpdateTests(unittest.TestCase):
    def fetch(self, url: str) -> bytes:
        rows = OMLX_RELEASES if "/jundot/omlx/" in url else SPLASH_RELEASES
        return json.dumps(rows).encode()

    def test_separates_stable_prerelease_and_filters_drafts(self):
        with tempfile.TemporaryDirectory() as temporary, patch(
            "splash_control.updates.installed_versions",
            return_value={"omlx": "v0.8.6rc1", "splash": "1.8.0"},
        ):
            result = run_update_check(
                cache_dir=Path(temporary) / "cache",
                offline=False,
                include_prereleases=True,
                fetcher=self.fetch,
            )

            omlx = result["projects"]["omlx"]
            self.assertEqual(omlx["latest_stable"]["tag"], "v0.8.5")
            self.assertEqual(omlx["latest_prerelease"]["tag"], "v0.9.0rc1")
            self.assertEqual(omlx["compatibility"], "fixture-tested")
            self.assertEqual(result["projects"]["splash"]["compatibility"], "fixture-tested")
            self.assertNotIn("v9.0.0", json.dumps(result))
            self.assertTrue((Path(temporary) / "cache" / "release-cache.json").is_file())

    def test_offline_uses_labelled_cache_without_fetch(self):
        with tempfile.TemporaryDirectory() as temporary, patch(
            "splash_control.updates.installed_versions",
            return_value={"omlx": "v0.8.6rc1", "splash": "1.8.0"},
        ):
            cache = Path(temporary) / "cache"
            run_update_check(
                cache_dir=cache,
                offline=False,
                include_prereleases=False,
                fetcher=self.fetch,
            )

            result = run_update_check(
                cache_dir=cache,
                offline=True,
                include_prereleases=False,
                fetcher=lambda url: (_ for _ in ()).throw(AssertionError("network used")),
            )

            self.assertEqual(result["mode"], "offline_cache")
            self.assertEqual(result["projects"]["splash"]["status"], "ok")
            self.assertEqual(result["projects"]["splash"]["latest_stable"]["tag"], "1.8.1")

    def test_reports_reviewed_splash_1_8_1(self):
        with tempfile.TemporaryDirectory() as temporary, patch(
            "splash_control.updates.installed_versions",
            return_value={"omlx": "0.8.6rc1", "splash": "1.8.1"},
        ):
            result = run_update_check(
                cache_dir=temporary, offline=True, include_prereleases=False
            )
        self.assertEqual(result["projects"]["splash"]["tested"], "1.8.1")

    def test_selects_pair_specific_record_for_rc2_and_rollback(self):
        rc2 = _tested_record({"omlx": "v0.8.6rc2", "splash": "1.8.1"})
        rc1 = _tested_record({"omlx": "0.8.6rc1", "splash": "1.8.1"})
        self.assertEqual(rc2["omlx"]["installed_tag"], "v0.8.6rc2")
        self.assertEqual(rc1["omlx"]["tested_tag"], "v0.8.6rc1")

    def test_partial_failure_preserves_other_project_result(self):
        with tempfile.TemporaryDirectory() as temporary, patch(
            "splash_control.updates.installed_versions",
            return_value={"omlx": "new", "splash": "1.8.0"},
        ):
            def fetch(url: str) -> bytes:
                if "/incoai/splash/" in url:
                    raise UpdateError("rate limited")
                return self.fetch(url)

            result = run_update_check(
                cache_dir=Path(temporary) / "cache",
                offline=False,
                include_prereleases=False,
                fetcher=fetch,
            )

            self.assertEqual(result["projects"]["omlx"]["status"], "ok")
            self.assertEqual(result["projects"]["splash"]["status"], "error")
            self.assertIn("rate limited", result["projects"]["splash"]["error"])
            self.assertEqual(result["projects"]["omlx"]["compatibility"], "untested")

    def test_offline_without_cache_is_explicit_error(self):
        with tempfile.TemporaryDirectory() as temporary, patch(
            "splash_control.updates.installed_versions",
            return_value={"omlx": None, "splash": None},
        ):
            result = run_update_check(
                cache_dir=Path(temporary) / "missing",
                offline=True,
                include_prereleases=False,
            )

            self.assertEqual(result["projects"]["omlx"]["status"], "error")
            self.assertEqual(result["projects"]["splash"]["status"], "error")


if __name__ == "__main__":
    unittest.main()
