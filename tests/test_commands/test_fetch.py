"""Tests for ssvd.commands — the fetch command (CLI integration)."""

import unittest
from io import StringIO
from ssvd import registry
from ssvd.console import Console
from tests.harness import HomeRedirectTests, _jsonl, start_server, stop_server


class FetchCommandTests(HomeRedirectTests):
    PREFIX = "ssvd-fetchcmd-"

    @classmethod
    def setUpClass(cls):
        cls.blob = b"fetch-payload" * 32
        cls.server, cls.base = start_server({"/f/b1": cls.blob, "/f/b2": cls.blob})
        cls.server.routes["/f/a"] = _jsonl(
            [
                {"version": "b1", "url": f"{cls.base}/f/b1"},
                {"version": "b2", "url": f"{cls.base}/f/b2"},
            ]
        )

    @classmethod
    def tearDownClass(cls):
        stop_server(cls.server)

    def _register(self, program: str = "testprog") -> None:
        from tests.test_commands.support import make_folder

        folder = make_folder(
            self.home,
            name=program,
            pairs=[
                {"version": "b1", "url": f"{self.base}/f/b1"},
                {"version": "b2", "url": f"{self.base}/f/b2"},
            ],
        )
        registry.save_record(program, folder.resolve(), "pointer")

    # --- cli integration ------------------------------------------------------

    def test_given_fetch_argv_when_run_through_cli_then_exit_0_and_line_printed(self):
        # arrange
        self._register()
        from ssvd import cli
        # act: --refresh goes live (no cache yet)
        code = cli.main(["fetch", "testprog", "b1", "--refresh"], console=self.console)
        # assert
        self.assertEqual(code, 0)
        self.assertEqual(
            self.console.stdout.getvalue(),
            "fetching b1: download\n"
            "fetching b1: verify\n"
            "fetching b1: finalize\n"
            "fetched b1\n",
        )
        dest = self.home / "programs" / "testprog"
        self.assertEqual((dest / "b1" / "b1.part").read_bytes(), self.blob)

    def test_given_unregistered_program_when_fetched_through_cli_then_exit_1(self):
        # arrange
        from ssvd import cli
        # act
        code = cli.main(["fetch", "ghost"], console=self.console)
        # assert
        self.assertEqual(code, 1)
        self.assertIn("not registered", self.console.stderr.getvalue())

    # --- query flags -----------------------------------------------------------

    def _register_tagged(self) -> None:
        from tests.test_commands.support import make_folder

        folder = make_folder(
            self.home,
            name="tagged",
            pairs=[
                {"version": "b1", "url": f"{self.base}/f/b1", "tags": ["stable"]},
                {
                    "version": "b2",
                    "url": f"{self.base}/f/b2",
                    "tags": ["cuda13-portable"],
                },
            ],
        )
        registry.save_record("tagged", folder.resolve(), "pointer")

    def test_given_search_query_when_fetch_all_then_only_matching_versions_fetched(self):
        # arrange
        self._register_tagged()
        from ssvd import cli
        # act
        code = cli.main(
            ["fetch", "tagged", "--all", "--search", "b2", "--refresh"],
            console=self.console,
        )
        # assert: b2 fetched, b1 never touched
        self.assertEqual(code, 0)
        self.assertIn("fetched b2", self.console.stdout.getvalue())
        self.assertNotIn("fetched b1", self.console.stdout.getvalue())
        dest = self.home / "programs" / "tagged"
        self.assertTrue((dest / "b2").is_dir())
        self.assertFalse((dest / "b1").exists())

    def test_given_tag_query_when_fetch_all_then_only_tagged_versions_fetched(self):
        # arrange
        self._register_tagged()
        from ssvd import cli
        # act
        code = cli.main(
            ["fetch", "tagged", "--all", "--tag", "cuda", "--refresh"],
            console=self.console,
        )
        # assert: the tag substring 'cuda' matches cuda13-portable only
        self.assertEqual(code, 0)
        self.assertIn("fetched b2", self.console.stdout.getvalue())
        self.assertFalse((self.home / "programs" / "tagged" / "b1").exists())

    def test_given_filtered_stream_when_fetch_by_index_then_index_refers_to_matches(self):
        # arrange
        self._register_tagged()
        from ssvd import cli
        # act: the filtered stream is [b2], so index 1 is b2 (not b1)
        code = cli.main(
            ["fetch", "tagged", "1", "--tag", "cuda", "--refresh"],
            console=self.console,
        )
        # assert
        self.assertEqual(code, 0)
        self.assertIn("fetched b2", self.console.stdout.getvalue())
        self.assertFalse((self.home / "programs" / "tagged" / "b1").exists())

    def test_given_explicit_version_filtered_out_when_fetch_then_unknown_version_error(self):
        # arrange
        self._register_tagged()
        from ssvd import cli
        # act: b1 exists but does not match the query
        code = cli.main(
            ["fetch", "tagged", "b1", "--tag", "cuda", "--refresh"],
            console=self.console,
        )
        # assert
        self.assertEqual(code, 1)
        self.assertIn("unknown version 'b1'", self.console.stderr.getvalue())
        self.assertFalse((self.home / "programs" / "tagged" / "b1").exists())

    def test_given_query_matching_nothing_when_fetch_then_no_versions_match_error(self):
        # arrange
        self._register_tagged()
        from ssvd import cli
        # act
        code = cli.main(
            ["fetch", "tagged", "--all", "--search", "zzz", "--refresh"],
            console=self.console,
        )
        # assert: same refusal message as list
        self.assertEqual(code, 1)
        self.assertIn(
            "no versions match for 'tagged'", self.console.stderr.getvalue()
        )

    def test_given_empty_tag_group_when_fetch_then_usage_style_error(self):
        # arrange
        self._register_tagged()
        from ssvd import cli
        # act: --tag with no tokens is a refusal, not a passthrough
        code = cli.main(
            ["fetch", "tagged", "--tag", ",,", "--refresh"],
            console=self.console,
        )
        # assert
        self.assertEqual(code, 1)
        self.assertIn("empty --tag group", self.console.stderr.getvalue())

    # --- listing never shows .parts -------------------------------------------

    def test_given_fetched_version_when_listed_then_parts_not_shown(self):
        # arrange
        self._register()
        from ssvd import cli
        cli.main(["fetch", "testprog", "b1", "--refresh"], console=self.console)
        # act: a fresh console so the fetch line does not accumulate;
        # the --refresh fetch seeded the cache, so plain list is offline
        self.console = Console(
            stdin=StringIO(), stdout=StringIO(), stderr=StringIO()
        )
        code = cli.main(["list", "testprog", "--page-size", "0"], console=self.console)
        # assert: .parts exists in dest but is not a version
        self.assertEqual(code, 0)
        self.assertTrue((self.home / "programs" / "testprog" / ".parts").is_dir())
        self.assertEqual(
            self.console.stdout.getvalue(),
            "cached a few seconds ago\n1. b2\n2. b1  ✓\n",
        )

    # --- program picker (no program arg) --------------------------------------

    def _tty_console(self, stdin_text: str = "") -> None:
        from tests.test_commands.support import _TTYConsole

        self.console = _TTYConsole(
            stdin=StringIO(stdin_text), stdout=StringIO(), stderr=StringIO()
        )

    def test_given_tty_pick_when_fetch_without_program_then_picked_program_fetched(self):
        # arrange: two registered programs; '2' picks testprog (sorted first is otherprog)
        self._register()
        self._register("otherprog")
        self._tty_console("2\n")
        from ssvd import cli
        # act: --all skips version selection entirely
        code = cli.main(["fetch", "--all", "--refresh"], console=self.console)
        # assert: the picked program's versions fetched; the other untouched
        self.assertEqual(code, 0)
        out = self.console.stdout.getvalue()
        self.assertIn("fetched b1", out)
        self.assertIn("fetched b2", out)
        dest = self.home / "programs" / "testprog"
        self.assertTrue((dest / "b1").is_dir())
        self.assertTrue((dest / "b2").is_dir())
        self.assertFalse((self.home / "programs" / "otherprog").exists())

    def test_given_tty_cancel_when_fetch_without_program_then_exit_0_silently(self):
        # arrange
        self._register()
        self._tty_console("q\n")
        from ssvd import cli
        # act
        code = cli.main(["fetch"], console=self.console)
        # assert: cancel exits 0 with no fetch and no error
        self.assertEqual(code, 0)
        self.assertIn("1. testprog", self.console.stdout.getvalue())
        self.assertEqual(self.console.stderr.getvalue(), "")
        self.assertFalse((self.home / "programs" / "testprog").exists())

    def test_given_non_tty_when_fetch_without_program_then_list_printed_and_exit_1(self):
        # arrange: default console is non-TTY (StringIO streams)
        self._register()
        self._register("otherprog")
        from ssvd import cli
        # act
        code = cli.main(["fetch"], console=self.console)
        # assert: numbered program list, then the usage-hint error
        self.assertEqual(code, 1)
        out = self.console.stdout.getvalue()
        self.assertIn("1. otherprog", out)
        self.assertIn("2. testprog", out)
        self.assertIn(
            "pass program for 'fetch' (interactive picker needs a terminal)",
            self.console.stderr.getvalue(),
        )

    def test_given_no_programs_when_fetch_without_program_then_register_advice_exit_1(self):
        # arrange: nothing registered
        from ssvd import cli
        # act
        code = cli.main(["fetch"], console=self.console)
        # assert
        self.assertEqual(code, 1)
        self.assertIn(
            "no programs registered; run 'ssvd register <name> <folder>'",
            self.console.stderr.getvalue(),
        )

    def test_given_fetched_version_when_listed_without_program_then_count_excludes_parts(self):
        # arrange
        self._register()
        from ssvd import cli
        cli.main(["fetch", "testprog", "b1", "--refresh"], console=self.console)
        # act
        code = cli.main(["list"], console=self.console)
        # assert
        self.assertEqual(code, 0)
        self.assertIn("testprog  1  b1", self.console.stdout.getvalue())


if __name__ == "__main__":
    unittest.main()