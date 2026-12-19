"""Tests for ssvd.cache — digest record storage, loading, and removal."""

import os
import shutil
import tempfile
import unittest
from pathlib import Path

from ssvd import cache
from ssvd.errors import SsvdError
from ssvd.pairs import Pair

RECORD = {
    "version": "b1",
    "sha256": "ab" * 32,
    "archive": "b1.part",
    "url": "http://example.com/b1.zip",
}


class CacheTests(unittest.TestCase):
    def setUp(self):
        self._prev = os.environ.get("SSVD_HOME")
        self.home = Path(tempfile.mkdtemp(prefix="ssvd-cache-test-"))
        os.environ["SSVD_HOME"] = str(self.home)

    def tearDown(self):
        shutil.rmtree(self.home, ignore_errors=True)
        if self._prev is None:
            os.environ.pop("SSVD_HOME", None)
        else:
            os.environ["SSVD_HOME"] = self._prev

    def test_given_no_cache_dir_when_save_then_record_round_trips(self):
        # arrange
        record = dict(RECORD)
        # act
        path = cache.save_digest("prog", "b1", record)
        loaded = cache.load_digest("prog", "b1")
        # assert
        self.assertEqual(path, self.home / "cache" / "prog" / "b1.json")
        self.assertEqual(loaded, record)

    def test_given_stored_record_when_load_then_value_matches_exactly(self):
        # arrange
        cache.save_digest("prog", "b1", dict(RECORD))
        # act
        loaded = cache.load_digest("prog", "b1")
        # assert
        self.assertEqual(loaded["sha256"], "ab" * 32)
        self.assertEqual(loaded["archive"], "b1.part")
        self.assertEqual(loaded["url"], "http://example.com/b1.zip")

    def test_given_no_record_when_load_then_none(self):
        # arrange: cache directory does not exist at all
        # act
        loaded = cache.load_digest("prog", "b1")
        # assert
        self.assertIsNone(loaded)

    def test_given_malformed_record_when_load_then_error(self):
        # arrange
        directory = cache.program_dir("prog")
        directory.mkdir(parents=True)
        (directory / "b1.json").write_text("{not json", encoding="utf-8")
        # act / assert
        with self.assertRaises(SsvdError) as ctx:
            cache.load_digest("prog", "b1")
        self.assertIn("not valid JSON", str(ctx.exception))

    def test_given_non_object_record_when_load_then_error(self):
        # arrange
        directory = cache.program_dir("prog")
        directory.mkdir(parents=True)
        (directory / "b1.json").write_text("[1, 2]", encoding="utf-8")
        # act / assert
        with self.assertRaises(SsvdError) as ctx:
            cache.load_digest("prog", "b1")
        self.assertIn("not a JSON object", str(ctx.exception))

    def test_given_existing_record_when_save_again_then_replaced_without_temp_files(self):
        # arrange
        cache.save_digest("prog", "b1", dict(RECORD))
        changed = {**RECORD, "url": "http://example.com/b1-new.zip"}
        # act
        cache.save_digest("prog", "b1", changed)
        # assert
        self.assertEqual(cache.load_digest("prog", "b1"), changed)
        leftovers = [p.name for p in cache.program_dir("prog").iterdir() if p.name.startswith(".")]
        self.assertEqual(leftovers, [])

    def test_given_cache_dir_when_remove_program_then_dir_gone(self):
        # arrange
        cache.save_digest("prog", "b1", dict(RECORD))
        cache.save_digest("prog", "b2", dict(RECORD, version="b2"))
        # act
        cache.remove_program("prog")
        # assert
        self.assertFalse(cache.program_dir("prog").exists())

    def test_given_absent_cache_dir_when_remove_program_then_no_error(self):
        # arrange: nothing was ever cached for this program
        # act / assert
        cache.remove_program("prog")  # must not raise

    def test_given_home_redirected_when_paths_built_then_under_home(self):
        # arrange
        # act / assert
        self.assertEqual(cache.program_dir("prog"), self.home / "cache" / "prog")
        self.assertEqual(
            cache.digest_path("prog", "b1"), self.home / "cache" / "prog" / "b1.json"
        )


class VersionsCacheTests(unittest.TestCase):
    def setUp(self):
        self._prev = os.environ.get("SSVD_HOME")
        self.home = Path(tempfile.mkdtemp(prefix="ssvd-versions-cache-test-"))
        os.environ["SSVD_HOME"] = str(self.home)

    def tearDown(self):
        shutil.rmtree(self.home, ignore_errors=True)
        if self._prev is None:
            os.environ.pop("SSVD_HOME", None)
        else:
            os.environ["SSVD_HOME"] = self._prev

    def test_given_pairs_when_save_then_round_trip_preserves_fields(self):
        # arrange
        pairs = [
            Pair(version="b1", url="http://example.com/b1.tar.gz"),
            Pair(
                version="b2",
                url="http://example.com/b2.tar.gz",
                sha256="ab" * 32,
                tags=["stable"],
                date="2026-01-01",
            ),
        ]
        # act
        path = cache.save_versions("prog", pairs)
        loaded = cache.load_versions("prog")
        # assert
        self.assertEqual(
            path, self.home / "cache" / "prog" / "versions.jsonl"
        )
        self.assertEqual(
            [(p.version, p.url, p.sha256, p.tags, p.date) for p in loaded],
            [
                ("b1", "http://example.com/b1.tar.gz", None, [], None),
                (
                    "b2",
                    "http://example.com/b2.tar.gz",
                    "ab" * 32,
                    ["stable"],
                    "2026-01-01",
                ),
            ],
        )

    def test_given_stream_when_saved_then_no_temp_files_leftover(self):
        # arrange
        pairs = [Pair(version="b1", url="http://example.com/b1.tar.gz")]
        # act
        cache.save_versions("prog", pairs)
        # assert
        leftovers = [
            p.name for p in cache.program_dir("prog").iterdir() if p.name.startswith(".")
        ]
        self.assertEqual(leftovers, [])

    def test_given_stream_when_saved_again_then_replaced_atomically(self):
        # arrange
        cache.save_versions("prog", [Pair(version="b1", url="http://example.com/b1")])
        # act
        cache.save_versions(
            "prog", [Pair(version="b2", url="http://example.com/b2")]
        )
        # assert
        loaded = cache.load_versions("prog")
        self.assertEqual([p.version for p in loaded], ["b2"])

    def test_given_no_versions_cache_when_load_then_error_with_advice(self):
        # arrange: nothing cached for this program
        # act / assert
        with self.assertRaises(SsvdError) as ctx:
            cache.load_versions("prog")
        message = str(ctx.exception)
        self.assertIn("no cached versions for prog", message)
        self.assertIn("run ssvd list prog first", message)

    def test_given_truncated_stream_when_load_then_error(self):
        # arrange
        directory = cache.program_dir("prog")
        directory.mkdir(parents=True)
        (directory / "versions.jsonl").write_text("{not jsonl\n", encoding="utf-8")
        # act / assert
        with self.assertRaises(SsvdError):
            cache.load_versions("prog")

    def test_given_fresh_stream_when_age_then_seconds_phrase(self):
        # arrange
        cache.save_versions("prog", [Pair(version="b1", url="http://example.com/b1")])
        # act / assert
        self.assertEqual(cache.cache_age("prog"), "a few seconds")

    def test_given_old_stream_when_age_then_plural_unit_phrase(self):
        # arrange
        cache.save_versions("prog", [Pair(version="b1", url="http://example.com/b1")])
        old = os.path.getmtime(cache.versions_path("prog")) - 3 * 3600
        os.utime(cache.versions_path("prog"), (old, old))
        # act / assert
        self.assertEqual(cache.cache_age("prog"), "3 hours")

    def test_given_exactly_one_day_old_stream_when_age_then_singular(self):
        # arrange
        cache.save_versions("prog", [Pair(version="b1", url="http://example.com/b1")])
        old = os.path.getmtime(cache.versions_path("prog")) - 86400
        os.utime(cache.versions_path("prog"), (old, old))
        # act / assert
        self.assertEqual(cache.cache_age("prog"), "1 day")

    def test_given_no_versions_cache_when_age_then_error(self):
        # arrange / act / assert
        with self.assertRaises(SsvdError):
            cache.cache_age("prog")


if __name__ == "__main__":
    unittest.main()