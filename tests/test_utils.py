"""Tests for ssvd.utils — shared generic helpers."""

import hashlib
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from ssvd import utils


class HumanBytesTests(unittest.TestCase):
    def test_given_small_count_when_formatted_then_bytes_without_decimal(self):
        # arrange / act / assert
        self.assertEqual(utils.human_bytes(0), "0 B")
        self.assertEqual(utils.human_bytes(512), "512 B")

    def test_given_kib_when_formatted_then_one_decimal(self):
        # arrange / act / assert
        self.assertEqual(utils.human_bytes(1024), "1.0 KiB")
        self.assertEqual(utils.human_bytes(1536), "1.5 KiB")

    def test_given_mib_and_gib_when_formatted_then_scaled(self):
        # arrange / act / assert
        self.assertEqual(utils.human_bytes(1048576), "1.0 MiB")
        self.assertEqual(utils.human_bytes(5 * 1024**3), "5.0 GiB")

    def test_given_huge_count_when_formatted_then_capped_at_tib(self):
        # arrange / act / assert
        self.assertEqual(utils.human_bytes(2 * 1024**4), "2.0 TiB")
        self.assertEqual(utils.human_bytes(10 * 1024**5), "10240.0 TiB")


class CoalesceTests(unittest.TestCase):
    def test_given_mixed_values_when_coalesced_then_first_truthy_wins(self):
        # arrange
        # act
        result = utils.coalesce("", None, "b", "c")
        # assert
        self.assertEqual(result, "b")

    def test_given_all_falsy_when_coalesced_then_default_returned(self):
        # arrange
        # act
        result = utils.coalesce("", None, 0, default="fallback")
        # assert
        self.assertEqual(result, "fallback")

    def test_given_all_falsy_and_no_default_when_coalesced_then_none(self):
        # arrange
        # act / assert
        self.assertIsNone(utils.coalesce("", 0))


class FailedDetailTests(unittest.TestCase):
    def _proc(self, returncode: int = 1, stdout: str = "", stderr: str = ""):
        return subprocess.CompletedProcess(
            args=[], returncode=returncode, stdout=stdout, stderr=stderr
        )

    def test_given_stderr_when_failed_detail_then_stderr_used_first(self):
        # arrange
        proc = self._proc(stderr="  boom  ", stdout="ignored")
        # act
        detail = utils.failed_detail(proc)
        # assert
        self.assertEqual(detail, "boom")

    def test_given_blank_stderr_when_failed_detail_then_stdout_used(self):
        # arrange
        proc = self._proc(stdout="chatter", stderr="   ")
        # act
        detail = utils.failed_detail(proc)
        # assert
        self.assertEqual(detail, "chatter")

    def test_given_quiet_failure_when_failed_detail_then_exit_code_named(self):
        # arrange
        proc = self._proc(returncode=3)
        # act
        detail = utils.failed_detail(proc)
        # assert
        self.assertEqual(detail, "exit code 3")


class AtomicWriteTests(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp(prefix="ssvd-utils-test-"))

    def tearDown(self):
        shutil.rmtree(self.dir, ignore_errors=True)

    def test_given_content_when_written_then_round_trips_at_target(self):
        # arrange
        def write(handle):
            handle.write("payload\n")

        # act
        path = utils.atomic_write(self.dir, "record.json", write)
        # assert
        self.assertEqual(path, self.dir / "record.json")
        self.assertEqual(path.read_text(encoding="utf-8"), "payload\n")

    def test_given_missing_directory_when_written_then_created(self):
        # arrange
        nested = self.dir / "sub" / "deep"
        # act
        path = utils.atomic_write(nested, "x.txt", lambda handle: handle.write("x"))
        # assert
        self.assertTrue(path.is_file())
        self.assertEqual(path.read_text(encoding="utf-8"), "x")

    def test_given_existing_target_when_rewritten_then_replaced(self):
        # arrange
        utils.atomic_write(self.dir, "record.json", lambda handle: handle.write("old"))
        # act
        utils.atomic_write(self.dir, "record.json", lambda handle: handle.write("new"))
        # assert
        self.assertEqual(
            (self.dir / "record.json").read_text(encoding="utf-8"), "new"
        )

    def test_given_write_failure_when_called_then_error_propagates_and_temp_removed(self):
        # arrange
        def write(handle):
            handle.write("partial")
            raise OSError("disk on fire")

        # act / assert
        with self.assertRaises(OSError):
            utils.atomic_write(self.dir, "record.json", write)
        self.assertEqual(list(self.dir.iterdir()), [])


class Sha256FileTests(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp(prefix="ssvd-utils-test-"))

    def tearDown(self):
        shutil.rmtree(self.dir, ignore_errors=True)

    def test_given_known_content_when_hashed_then_known_digest(self):
        # arrange: larger than one chunk, so the streaming loop is exercised
        payload = b"x" * (utils.CHUNK_SIZE + 10) + b"tail"
        path = self.dir / "blob.bin"
        path.write_bytes(payload)
        # act
        digest = utils.sha256_file(path)
        # assert
        self.assertEqual(digest, hashlib.sha256(payload).hexdigest())


class BestEffortTests(unittest.TestCase):
    class FakeConsole:
        """Duck-typed console — proves utils never needs the real Console."""

        def __init__(self):
            self.messages: list[str] = []

        def error(self, message: str) -> None:
            self.messages.append(message)

    def test_given_succeeding_fn_when_best_effort_then_result_returned_quietly(self):
        # arrange
        console = self.FakeConsole()
        # act
        result = utils.best_effort(console, "could not do the thing", lambda: 42)
        # assert
        self.assertEqual(result, 42)
        self.assertEqual(console.messages, [])

    def test_given_oserror_when_best_effort_then_warning_and_swallowed(self):
        # arrange
        console = self.FakeConsole()

        def boom():
            raise OSError("permission denied")

        # act
        result = utils.best_effort(console, "could not cache versions", boom)
        # assert
        self.assertIsNone(result)
        self.assertEqual(len(console.messages), 1)
        self.assertTrue(
            console.messages[0].startswith("warning: could not cache versions: ")
        )
        self.assertIn("permission denied", console.messages[0])

    def test_given_non_oserror_when_best_effort_then_propagates_unwarned(self):
        # arrange
        console = self.FakeConsole()

        def boom():
            raise ValueError("not an OSError")

        # act / assert
        with self.assertRaises(ValueError):
            utils.best_effort(console, "desc", boom)
        self.assertEqual(console.messages, [])


if __name__ == "__main__":
    unittest.main()