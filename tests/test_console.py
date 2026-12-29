"""Tests for ssvd.console — the IO seam."""

import io
import unittest

from ssvd.console import Console


class _FakeTTY(io.StringIO):
    """A StringIO that reports itself as a TTY."""

    def isatty(self) -> bool:
        return True


class ConsoleTests(unittest.TestCase):
    def test_given_console_when_write_then_one_line_goes_to_stdout(self):
        # arrange
        out, err = io.StringIO(), io.StringIO()
        console = Console(stdin=io.StringIO(), stdout=out, stderr=err)
        # act
        console.write("hello")
        # assert
        self.assertEqual(out.getvalue(), "hello\n")
        self.assertEqual(err.getvalue(), "")

    def test_given_progress_when_called_then_carriage_return_line_without_newline(self):
        # arrange
        out = io.StringIO()
        console = Console(stdin=io.StringIO(), stdout=out, stderr=io.StringIO())
        # act
        console.progress("download 42%")
        # assert
        self.assertEqual(out.getvalue(), "\rdownload 42%")

    def test_given_open_progress_when_write_then_newline_ends_the_progress_line(self):
        # arrange
        out = io.StringIO()
        console = Console(stdin=io.StringIO(), stdout=out, stderr=io.StringIO())
        console.progress("download 42%")
        # act
        console.write("verify")
        # assert
        self.assertEqual(out.getvalue(), "\rdownload 42%\nverify\n")

    def test_given_plain_writes_when_called_then_no_stray_newlines(self):
        # arrange
        out = io.StringIO()
        console = Console(stdin=io.StringIO(), stdout=out, stderr=io.StringIO())
        # act
        console.write("one")
        console.write("two")
        # assert
        self.assertEqual(out.getvalue(), "one\ntwo\n")

    def test_given_message_when_error_then_prefixed_line_goes_to_stderr(self):
        # arrange
        out, err = io.StringIO(), io.StringIO()
        console = Console(stdin=io.StringIO(), stdout=out, stderr=err)
        # act
        console.error("boom")
        # assert
        self.assertEqual(err.getvalue(), "ssvd: boom\n")
        self.assertEqual(out.getvalue(), "")

    def test_given_streams_when_is_tty_then_true_only_if_both_are_tty(self):
        # arrange
        both = lambda: Console(stdin=_FakeTTY(), stdout=_FakeTTY())
        stdin_only = Console(stdin=_FakeTTY(), stdout=io.StringIO())
        # act / assert
        self.assertTrue(both().is_tty())
        self.assertFalse(stdin_only.is_tty())

    def test_given_no_streams_when_constructed_then_real_streams_used(self):
        # arrange / act
        console = Console()
        # assert
        import sys

        self.assertIs(console.stdin, sys.stdin)
        self.assertIs(console.stdout, sys.stdout)
        self.assertIs(console.stderr, sys.stderr)


if __name__ == "__main__":
    unittest.main()