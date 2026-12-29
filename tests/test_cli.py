"""Tests for ssvd.cli — command surface, exit codes, and the launcher."""

import contextlib
import io
import os
import subprocess
import unittest
from pathlib import Path

from ssvd import cli
from ssvd.console import Console
from tests.harness import HomeRedirectTests

REPO_ROOT = Path(__file__).resolve().parent.parent
LAUNCHER = REPO_ROOT / "bin" / "ssvd"

COMMANDS = {
    "register": ["register", "prog", "prog-folder"],
    "update": ["update"],
    "unregister": ["unregister", "prog"],
    "list": ["list"],
    "fetch": ["fetch", "prog"],
    "current": ["current", "prog"],
    "check": ["check", "prog", "v1"],
}


class CliTests(HomeRedirectTests):
    PREFIX = "ssvd-cli-"

    def _run(self, argv):
        """Run main() with fake streams; returns (exit, stdout, stderr)."""
        out, err = io.StringIO(), io.StringIO()
        console = Console(stdin=io.StringIO(), stdout=out, stderr=err)
        code = cli.main(argv, console=console)
        return code, out.getvalue(), err.getvalue()

    def test_given_each_command_when_parsed_then_registered(self):
        # arrange
        parser = cli.build_parser()
        # act / assert
        for name, argv in COMMANDS.items():
            with self.subTest(command=name):
                args = parser.parse_args(argv)
                self.assertEqual(args.command, name)

    def test_given_unregistered_program_when_run_then_exit_1_not_registered(self):
        # arrange: every command has a real handler; an unregistered program
        # is the shared refusal for the program-scoped ones
        # act / assert
        for name in ("unregister", "current", "check"):
            with self.subTest(command=name):
                code, out, err = self._run(COMMANDS[name])
                self.assertEqual(code, 1)
                self.assertEqual(out, "")
                self.assertEqual(err, "ssvd: program 'prog' is not registered\n")

    def test_given_register_without_program_when_parsed_then_program_is_none(self):
        # arrange
        parser = cli.build_parser()
        # act
        args = parser.parse_args(["register", "folder"])
        # assert
        self.assertIsNone(args.program)
        self.assertEqual(args.path, "folder")
        self.assertFalse(args.copy)

    def test_given_register_with_program_when_parsed_then_both_set(self):
        # arrange
        parser = cli.build_parser()
        # act
        args = parser.parse_args(["register", "prog", "folder", "--copy"])
        # assert
        self.assertEqual((args.program, args.path), ("prog", "folder"))
        self.assertTrue(args.copy)

    def test_given_fetch_args_when_parsed_then_name_index_and_flags(self):
        # arrange
        parser = cli.build_parser()
        # act
        args = parser.parse_args(
            ["fetch", "prog", "b5123", "--all", "--force", "--refresh"]
        )
        # assert
        self.assertEqual((args.program, args.version), ("prog", "b5123"))
        self.assertTrue(args.all)
        self.assertTrue(args.force)
        self.assertTrue(args.refresh)

    def test_given_update_without_program_when_parsed_then_program_is_none(self):
        # arrange
        parser = cli.build_parser()
        # act
        args = parser.parse_args(["update"])
        # assert
        self.assertIsNone(args.program)

    def test_given_update_with_program_when_parsed_then_program_set(self):
        # arrange
        parser = cli.build_parser()
        # act
        args = parser.parse_args(["update", "prog"])
        # assert
        self.assertEqual(args.program, "prog")

    def test_given_list_refresh_when_parsed_then_flag_set(self):
        # arrange
        parser = cli.build_parser()
        # act
        args = parser.parse_args(["list", "prog", "--refresh"])
        # assert
        self.assertTrue(args.refresh)

    def test_given_list_query_flags_when_parsed_then_tag_list_and_search_set(self):
        # arrange
        parser = cli.build_parser()
        # act
        args = parser.parse_args(
            ["list", "prog", "--tag", "cuda,rocm", "--tag", "x64", "--search", "b10"]
        )
        # assert: repeated --tag appends; one group per flag
        self.assertEqual(args.tag, ["cuda,rocm", "x64"])
        self.assertEqual(args.search, "b10")

    def test_given_list_without_query_flags_when_parsed_then_defaults_none(self):
        # arrange
        parser = cli.build_parser()
        # act
        args = parser.parse_args(["list", "prog"])
        # assert
        self.assertIsNone(args.tag)
        self.assertIsNone(args.search)

    def test_given_cached_flag_when_parsed_then_usage_error(self):
        # arrange: --cached was removed when cached became the default
        parser = cli.build_parser()
        # act / assert
        with self.assertRaises(SystemExit) as ctx:
            parser.parse_args(["list", "--cached", "prog"])
        self.assertEqual(ctx.exception.code, 2)

    def test_given_unregister_with_purge_when_parsed_then_flag_set(self):
        # arrange
        parser = cli.build_parser()
        # act
        args = parser.parse_args(["unregister", "prog", "--purge"])
        # assert
        self.assertTrue(args.purge)

    def test_given_unknown_command_when_run_then_usage_error_exit_2(self):
        # arrange
        err = io.StringIO()
        # act / assert
        with contextlib.redirect_stderr(err):
            with self.assertRaises(SystemExit) as ctx:
                cli.main(["bogus"])
        self.assertEqual(ctx.exception.code, 2)

    def test_given_help_when_run_then_all_commands_listed_exit_0(self):
        # arrange
        out = io.StringIO()
        # act / assert
        with contextlib.redirect_stdout(out):
            with self.assertRaises(SystemExit) as ctx:
                cli.main(["--help"])
        self.assertEqual(ctx.exception.code, 0)
        for name in COMMANDS:
            self.assertIn(name, out.getvalue())

    def test_given_unregistered_program_when_current_then_exit_1_nothing_created(self):
        # arrange / act
        code, _, _ = self._run(["current", "llama.cpp"])
        # assert
        self.assertEqual(code, 1)
        self.assertEqual(list(self.home.iterdir()), [])

    def test_given_other_cwd_when_launcher_run_then_cli_executes(self):
        # arrange
        env = {**os.environ, "SSVD_HOME": str(self.home)}
        # act
        proc = subprocess.run(
            [str(LAUNCHER), "fetch", "llama.cpp"],
            capture_output=True,
            text=True,
            cwd=str(self.home),
            env=env,
        )
        # assert: fetch is wired — an unregistered program fails loudly, exit 1
        self.assertEqual(proc.returncode, 1)
        self.assertEqual(proc.stderr, "ssvd: program 'llama.cpp' is not registered\n")


if __name__ == "__main__":
    unittest.main()