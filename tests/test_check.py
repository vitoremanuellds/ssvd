"""Tests for ssvd.check — digest re-verification of stored archives."""

import hashlib
import os
import shutil
import tempfile
import unittest
from io import StringIO
from pathlib import Path

from ssvd import cache, check
from ssvd.console import Console
from ssvd.errors import SsvdError

PAYLOAD = b"payload-bytes" * 32
SHA = hashlib.sha256(PAYLOAD).hexdigest()


class CheckTests(unittest.TestCase):
    def setUp(self):
        self._prev = os.environ.get("SSVD_HOME")
        self.home = Path(tempfile.mkdtemp(prefix="ssvd-check-test-"))
        os.environ["SSVD_HOME"] = str(self.home)
        self.console = Console(
            stdin=StringIO(), stdout=StringIO(), stderr=StringIO()
        )
        self.dest = self.home / "programs" / "prog"
        self._store("b1", PAYLOAD)

    def tearDown(self):
        shutil.rmtree(self.home, ignore_errors=True)
        if self._prev is None:
            os.environ.pop("SSVD_HOME", None)
        else:
            os.environ["SSVD_HOME"] = self._prev

    def _store(self, version: str, payload: bytes) -> Path:
        """A finalized version dir holding its archive, plus the digest record."""
        target = self.dest / version
        target.mkdir(parents=True, exist_ok=True)
        (target / f"{version}.part").write_bytes(payload)
        cache.save_digest(
            "prog",
            version,
            {
                "version": version,
                "sha256": hashlib.sha256(payload).hexdigest(),
                "archive": f"{version}.part",
                "url": f"http://example.com/{version}.zip",
            },
        )
        return target

    def _check(self, version: str = "b1") -> int:
        return check.check_version(self.console, "prog", version, self.dest)

    def test_given_untouched_archive_when_checked_then_ok_printed(self):
        # arrange
        # act
        code = self._check()
        # assert
        self.assertEqual(code, 0)
        self.assertEqual(self.console.stdout.getvalue(), "ok b1\n")

    def test_given_corrupted_archive_when_checked_then_mismatch_error(self):
        # arrange
        (self.dest / "b1" / "b1.part").write_bytes(b"corrupted")
        # act / assert
        with self.assertRaises(SsvdError) as ctx:
            self._check()
        message = str(ctx.exception)
        self.assertIn("sha256 mismatch", message)
        self.assertIn(SHA, message)  # the stored digest is named in the message

    def test_given_version_not_in_dest_when_checked_then_error(self):
        # arrange / act / assert
        with self.assertRaises(SsvdError) as ctx:
            self._check("b9")
        self.assertIn("not in dest", str(ctx.exception))

    def test_given_no_stored_digest_when_checked_then_error_with_advice(self):
        # arrange: version dir exists but its digest record is gone
        cache.remove_program("prog")
        # act / assert
        with self.assertRaises(SsvdError) as ctx:
            self._check()
        self.assertIn("no stored digest", str(ctx.exception))
        self.assertIn("re-fetch", str(ctx.exception))

    def test_given_incomplete_record_when_checked_then_error(self):
        # arrange
        self._store("b1", PAYLOAD)
        cache.save_digest("prog", "b1", {"version": "b1"})
        # act / assert
        with self.assertRaises(SsvdError) as ctx:
            self._check()
        self.assertIn("incomplete", str(ctx.exception))

    def test_given_archive_consumed_by_hook_when_checked_then_error(self):
        # arrange: the after hook moved the artifact out; only other files remain
        target = self.dest / "b1"
        (target / "b1.part").unlink()
        (target / "extracted.txt").write_text("contents")
        # act / assert
        with self.assertRaises(SsvdError) as ctx:
            self._check()
        self.assertIn("not found in dest/b1", str(ctx.exception))

    def test_given_unsafe_version_when_checked_then_error(self):
        # arrange / act / assert
        with self.assertRaises(SsvdError) as ctx:
            self._check("../evil")
        self.assertIn("unsafe version", str(ctx.exception))

    def test_given_uppercase_stored_digest_when_checked_then_case_insensitive(self):
        # arrange
        cache.save_digest(
            "prog",
            "b1",
            {
                "version": "b1",
                "sha256": SHA.upper(),
                "archive": "b1.part",
                "url": "http://example.com/b1.zip",
            },
        )
        # act
        code = self._check()
        # assert
        self.assertEqual(code, 0)
        self.assertEqual(self.console.stdout.getvalue(), "ok b1\n")


if __name__ == "__main__":
    unittest.main()