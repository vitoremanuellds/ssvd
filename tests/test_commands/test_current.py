"""Tests for ssvd.commands — the current handler."""

import unittest
from argparse import Namespace
from ssvd import commands, registry
from ssvd.errors import SsvdError
from tests.harness import HomeRedirectTests


class CurrentTests(HomeRedirectTests):
    PREFIX = "ssvd-current-"

    def _register(self, program: str = "testprog", **top) -> dict:
        config = {"program": program, "versions": {"url": ["https://x/y"]}, **top}
        registry.save_config(config)
        return config

    def _current(self, program: str = "testprog") -> int:
        return commands.current(self.console, Namespace(program=program))

    def test_given_version_dirs_when_current_then_newest_first_one_per_line(self):
        # arrange
        self._register()
        dest = self.home / "programs" / "testprog"
        for name in ("b1", "b2", "b10"):
            (dest / name).mkdir(parents=True)
        # act
        code = self._current()
        # assert: natural order — b10 > b2 > b1 (same ordering as list indexes)
        self.assertEqual(code, 0)
        self.assertEqual(self.console.stdout.getvalue(), "b10\nb2\nb1\n")

    def test_given_dot_entries_when_current_then_skipped(self):
        # arrange
        self._register()
        dest = self.home / "programs" / "testprog"
        (dest / "b1").mkdir(parents=True)
        (dest / ".parts").mkdir()
        # act
        self._current()
        # assert
        self.assertEqual(self.console.stdout.getvalue(), "b1\n")

    def test_given_plain_files_when_current_then_dirs_only(self):
        # arrange
        self._register()
        dest = self.home / "programs" / "testprog"
        dest.mkdir(parents=True)
        (dest / "notes.txt").write_text("x")
        (dest / "b1").mkdir()
        # act
        self._current()
        # assert
        self.assertEqual(self.console.stdout.getvalue(), "b1\n")

    def test_given_missing_dest_when_current_then_nothing_printed_exit_0(self):
        # arrange: registered, but dest never created
        self._register()
        # act
        code = self._current()
        # assert
        self.assertEqual(code, 0)
        self.assertEqual(self.console.stdout.getvalue(), "")

    def test_given_custom_dest_when_current_then_config_dest_listed(self):
        # arrange
        custom = self.home / "mydest"
        self._register(dest=str(custom))
        (custom / "b2").mkdir(parents=True)
        # act
        self._current()
        # assert
        self.assertEqual(self.console.stdout.getvalue(), "b2\n")

    def test_given_unregistered_program_when_current_then_error(self):
        # arrange / act / assert
        with self.assertRaises(SsvdError) as ctx:
            self._current(program="ghost")
        self.assertIn("not registered", str(ctx.exception))

    def test_given_current_argv_when_run_through_cli_then_exit_0(self):
        # arrange
        self._register()
        (self.home / "programs" / "testprog" / "b1").mkdir(parents=True)
        from ssvd import cli
        # act
        code = cli.main(["current", "testprog"], console=self.console)
        # assert
        self.assertEqual(code, 0)
        self.assertEqual(self.console.stdout.getvalue(), "b1\n")


if __name__ == "__main__":
    unittest.main()
