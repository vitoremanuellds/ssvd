"""Tests for ssvd.commands — the list handler."""

import unittest
from argparse import Namespace
from io import StringIO
from ssvd import cache, commands, registry
from ssvd.errors import SsvdError
from ssvd.pairs import Pair
from tests.test_commands.support import PAIRS, PAIRS_RICH, _TTYConsole
from tests.harness import HomeRedirectTests, _jsonl, start_server, stop_server


class ListTests(HomeRedirectTests):
    PREFIX = "ssvd-list-"

    @classmethod
    def setUpClass(cls):
        cls.server, cls.base = start_server(
            {"/a": _jsonl(PAIRS), "/rich": _jsonl(PAIRS_RICH), "/empty": b""}
        )

    @classmethod
    def tearDownClass(cls):
        stop_server(cls.server)

    def _register(self, program: str = "testprog", **top) -> dict:
        config = {
            "program": program,
            "versions": {"url": [f"{self.base}/a"]},
            **top,
        }
        registry.save_config(config)
        return config

    def _list(
        self,
        program: str | None = "testprog",
        page_size=None,
        refresh=False,
        tag=None,
        search=None,
    ) -> int:
        args = Namespace(
            program=program,
            page_size=page_size,
            refresh=refresh,
            tag=tag,
            search=search,
        )
        return commands.list_versions(self.console, args)

    def _seed_cache(self) -> None:
        """Populate the versions cache from the live /a stream, then clear output."""
        self._list(refresh=True)
        self.console.stdout.truncate(0)
        self.console.stdout.seek(0)

    # --- list <program> -----------------------------------------------------

    def test_given_registered_program_when_listed_then_newest_first_numbered(self):
        # arrange: cache seeded from the live stream; default list is cached
        self._register()
        self._seed_cache()
        # act
        code = self._list()
        # assert: age line first, then natural order b2 > b1
        self.assertEqual(code, 0)
        self.assertEqual(
            self.console.stdout.getvalue(), "cached a few seconds ago\n1. b2\n2. b1\n"
        )

    def test_given_version_in_dest_when_listed_then_checkmark(self):
        # arrange
        self._register()
        self._seed_cache()
        (self.home / "programs" / "testprog" / "b1").mkdir(parents=True)
        # act
        self._list()
        # assert
        self.assertEqual(
            self.console.stdout.getvalue(),
            "cached a few seconds ago\n1. b2\n2. b1  ✓\n",
        )

    def test_given_custom_dest_when_listed_then_checkmark_uses_config_dest(self):
        # arrange
        custom = self.home / "mydest"
        self._register(dest=str(custom))
        self._seed_cache()
        (custom / "b2").mkdir(parents=True)
        # act
        self._list()
        # assert
        self.assertEqual(
            self.console.stdout.getvalue(),
            "cached a few seconds ago\n1. b2  ✓\n2. b1\n",
        )

    def test_given_date_and_tags_when_listed_then_shown_in_line(self):
        # arrange: rich stream seeded live, then served from cache
        registry.save_config(
            {"program": "testprog", "versions": {"url": [f"{self.base}/rich"]}}
        )
        self._seed_cache()
        # act
        self._list()
        # assert: v1.10 > v1.9 naturally; date and tags rendered
        self.assertEqual(
            self.console.stdout.getvalue(),
            "cached a few seconds ago\n"
            "1. v1.10  2026-01-02  rc,nightly\n2. v1.9  2026-01-01  stable\n",
        )

    def test_given_empty_pair_stream_when_listed_then_nothing_printed(self):
        # arrange
        registry.save_config(
            {"program": "testprog", "versions": {"url": [f"{self.base}/empty"]}}
        )
        # act: --refresh is the live path that can see the empty stream
        code = self._list(refresh=True)
        # assert
        self.assertEqual(code, 0)
        self.assertEqual(self.console.stdout.getvalue(), "")

    def test_given_unregistered_program_when_listed_then_error(self):
        # arrange / act / assert
        with self.assertRaises(SsvdError) as ctx:
            self._list(program="ghost")
        self.assertIn("not registered", str(ctx.exception))

    def test_given_dead_source_when_listed_then_error_and_nothing_printed(self):
        # arrange
        registry.save_config(
            {"program": "testprog", "versions": {"url": [f"{self.base}/missing"]}}
        )
        # act / assert: only --refresh touches the dead source
        with self.assertRaises(SsvdError):
            self._list(refresh=True)
        self.assertEqual(self.console.stdout.getvalue(), "")

    # --- list (no program) ---------------------------------------------------

    def test_given_no_program_when_listed_then_dest_based_one_liners(self):
        # arrange: two programs; testprog has one version dir (b1), other none
        self._register("testprog")
        registry.save_config(
            {"program": "otherprog", "versions": {"url": ["https://x/y"]}}
        )
        (self.home / "programs" / "testprog" / "b1").mkdir(parents=True)
        # act
        code = self._list(program=None)
        # assert
        self.assertEqual(code, 0)
        out = self.console.stdout.getvalue()
        self.assertIn("1. otherprog  0  -\n", out)
        self.assertIn("2. testprog  1  b1\n", out)

    def test_given_no_programs_when_listed_without_program_then_nothing(self):
        # arrange / act
        code = self._list(program=None)
        # assert
        self.assertEqual(code, 0)
        self.assertEqual(self.console.stdout.getvalue(), "")

    def test_given_no_program_when_listed_then_no_network(self):
        # arrange: program points at a dead url; no-arg mode must not fetch it
        registry.save_config(
            {"program": "testprog", "versions": {"url": [f"{self.base}/missing"]}}
        )
        # act
        code = self._list(program=None)
        # assert
        self.assertEqual(code, 0)
        self.assertIn("testprog  0  -", self.console.stdout.getvalue())

    # --- versions cache: cached by default, --refresh live ---------------------

    def test_given_registered_program_when_listed_with_refresh_then_versions_cache_written(self):
        # arrange
        self._register()
        # act
        self._list(refresh=True)
        # assert
        cached = cache.load_versions("testprog")
        self.assertEqual([p.version for p in cached], ["b1", "b2"])

    def test_given_stale_cache_when_refreshed_then_cache_replaced(self):
        # arrange: cache corrupted behind the tool's back
        self._register()
        self._list(refresh=True)
        cache.versions_path("testprog").write_text("corrupt\n", encoding="utf-8")
        # act
        self._list(refresh=True)
        # assert: the successful run overwrote the corrupt file
        self.assertEqual(
            [p.version for p in cache.load_versions("testprog")], ["b1", "b2"]
        )

    def test_given_cached_stream_when_source_dies_then_plain_list_served_from_cache(self):
        # arrange: cached from a live run, then the config points at a 404
        self._register()
        self._list(refresh=True)
        registry.save_config(
            {"program": "testprog", "versions": {"url": [f"{self.base}/missing"]}}
        )
        # act: plain list is cached, so the dead source does not matter
        code = self._list()
        # assert: cache untouched and served with the age line
        self.assertEqual(code, 0)
        self.assertEqual(
            [p.version for p in cache.load_versions("testprog")], ["b1", "b2"]
        )
        self.assertIn("1. b2", self.console.stdout.getvalue())

    def test_given_cached_stream_when_listed_then_age_line_and_rows(self):
        # arrange
        self._register()
        self._seed_cache()
        # act: default list — no versions step ran
        code = self._list()
        # assert: age line first, then the usual rows
        self.assertEqual(code, 0)
        self.assertEqual(
            self.console.stdout.getvalue(),
            "cached a few seconds ago\n1. b2\n2. b1\n",
        )

    def test_given_dead_source_when_listed_then_served_without_network(self):
        # arrange: config points at a 404; cache seeded directly (no live run)
        registry.save_config(
            {"program": "testprog", "versions": {"url": [f"{self.base}/missing"]}}
        )
        cache.save_versions(
            "testprog",
            [
                Pair(version="b1", url="https://example.com/b1"),
                Pair(version="b2", url="https://example.com/b2"),
            ],
        )
        # act
        code = self._list()
        # assert
        self.assertEqual(code, 0)
        self.assertEqual(
            self.console.stdout.getvalue(),
            "cached a few seconds ago\n1. b2\n2. b1\n",
        )

    def test_given_no_cache_when_listed_then_error_with_advice(self):
        # arrange
        self._register()
        # act / assert
        with self.assertRaises(SsvdError) as ctx:
            self._list()
        message = str(ctx.exception)
        self.assertIn("no cached versions for testprog", message)
        self.assertIn("run ssvd update testprog first", message)

    def test_given_malformed_cache_when_listed_then_error(self):
        # arrange
        self._register()
        cache.save_versions("testprog", [Pair(version="b1", url="u")])
        cache.versions_path("testprog").write_text("{not jsonl\n", encoding="utf-8")
        # act / assert
        with self.assertRaises(SsvdError):
            self._list()

    def test_given_cache_write_failure_when_listed_then_warning_and_rows_printed(self):
        # arrange
        self._register()
        original = cache.save_versions

        def boom(program, pairs):
            raise OSError("disk full")

        cache.save_versions = boom
        try:
            # act: --refresh is the path that seeds the cache
            code = self._list(refresh=True)
        finally:
            cache.save_versions = original
        # assert: the listing succeeded; only the cache write warned
        self.assertEqual(code, 0)
        self.assertEqual(self.console.stdout.getvalue(), "1. b2\n2. b1\n")
        self.assertIn(
            "warning: could not cache versions for 'testprog'",
            self.console.stderr.getvalue(),
        )

    # --- page size / cli integration ------------------------------------------

    def test_given_negative_page_size_when_run_through_cli_then_exit_2(self):
        # arrange
        self._register()
        # act / assert: argparse rejects it as a usage error
        from ssvd import cli

        with self.assertRaises(SystemExit) as ctx:
            cli.main(["list", "testprog", "--page-size", "-1"], console=self.console)
        self.assertEqual(ctx.exception.code, 2)

    def test_given_list_argv_when_run_through_cli_then_exit_0(self):
        # arrange
        self._register()
        from ssvd import cli
        # act: --refresh goes live (no cache yet)
        code = cli.main(
            ["list", "testprog", "--page-size", "0", "--refresh"], console=self.console
        )
        # assert
        self.assertEqual(code, 0)
        self.assertEqual(self.console.stdout.getvalue(), "1. b2\n2. b1\n")

    def test_given_list_argv_when_run_through_cli_then_cached_by_default(self):
        # arrange: cache seeded via --refresh, then output cleared
        self._register()
        self._seed_cache()
        from ssvd import cli
        # act
        code = cli.main(["list", "testprog"], console=self.console)
        # assert
        self.assertEqual(code, 0)
        self.assertTrue(self.console.stdout.getvalue().startswith("cached "))

    # --- query flags: --tag / --search ---------------------------------------

    def _register_rich(self) -> None:
        """Register against the tagged /rich stream and seed the cache."""
        registry.save_config(
            {"program": "testprog", "versions": {"url": [f"{self.base}/rich"]}}
        )
        self._seed_cache()

    def test_given_search_flag_when_listed_then_only_matching_versions_shown(self):
        # arrange: rich stream — v1.10 (rc,nightly) and v1.9 (stable)
        self._register_rich()
        # act
        code = self._list(search="v1.10")
        # assert
        self.assertEqual(code, 0)
        self.assertEqual(
            self.console.stdout.getvalue(),
            "cached a few seconds ago\n1. v1.10  2026-01-02  rc,nightly\n",
        )

    def test_given_search_flag_is_case_insensitive_when_listed_then_matches(self):
        # arrange
        self._register_rich()
        # act
        code = self._list(search="V1.9")
        # assert
        self.assertEqual(code, 0)
        self.assertIn("1. v1.9  2026-01-01  stable", self.console.stdout.getvalue())

    def test_given_tag_group_when_listed_then_or_within_the_group(self):
        # arrange: --tag stable,nightly matches v1.9 (stable) or v1.10 (nightly)
        self._register_rich()
        # act
        code = self._list(tag=["stable,nightly"])
        # assert
        self.assertEqual(code, 0)
        out = self.console.stdout.getvalue()
        self.assertIn("1. v1.10", out)
        self.assertIn("2. v1.9", out)

    def test_given_tag_group_substring_when_listed_then_matches_whole_tag(self):
        # arrange: 'rc' is a substring of the tag 'rc'
        self._register_rich()
        # act
        code = self._list(tag=["rc"])
        # assert
        self.assertEqual(code, 0)
        self.assertIn("1. v1.10", self.console.stdout.getvalue())
        self.assertNotIn("v1.9", self.console.stdout.getvalue())

    def test_given_repeated_tag_flags_when_listed_then_groups_are_anded(self):
        # arrange: no pair is both stable and rc
        self._register_rich()
        # act / assert
        with self.assertRaises(SsvdError) as ctx:
            self._list(tag=["stable", "rc"])
        self.assertIn("no versions match for 'testprog'", str(ctx.exception))

    def test_given_tag_and_search_combined_when_listed_then_both_apply(self):
        # arrange
        self._register_rich()
        # act: 'rc' excludes v1.9; search v1.10 keeps one row
        code = self._list(tag=["rc"], search="v1.10")
        # assert
        self.assertEqual(code, 0)
        self.assertIn("1. v1.10", self.console.stdout.getvalue())
        self.assertNotIn("v1.9", self.console.stdout.getvalue())

    def test_given_query_matching_nothing_when_listed_then_error(self):
        # arrange
        self._register_rich()
        # act / assert
        with self.assertRaises(SsvdError) as ctx:
            self._list(search="zzz")
        self.assertIn("no versions match for 'testprog'", str(ctx.exception))

    def test_given_no_query_when_stream_empty_then_empty_listing_not_error(self):
        # arrange: unchanged behavior — an empty stream lists nothing
        registry.save_config(
            {"program": "testprog", "versions": {"url": [f"{self.base}/empty"]}}
        )
        # act
        code = self._list(refresh=True)
        # assert
        self.assertEqual(code, 0)
        self.assertEqual(self.console.stdout.getvalue(), "")

    def test_given_query_when_refresh_listed_then_fresh_stream_filtered(self):
        # arrange: --refresh is the live path; filter applies to it too
        self._register()
        # act
        code = self._list(refresh=True, search="b2")
        # assert
        self.assertEqual(code, 0)
        self.assertEqual(self.console.stdout.getvalue(), "1. b2\n")

    # --- interactive bare list (TTY) ------------------------------------------

    def _tty_console(self, stdin_text: str = "") -> None:
        self.console = _TTYConsole(
            stdin=StringIO(stdin_text), stdout=StringIO(), stderr=StringIO()
        )

    def test_given_tty_when_listed_without_program_then_picker_shows_programs(self):
        # arrange: two programs; picker input 'q' cancels
        self._register("testprog")
        registry.save_config(
            {"program": "otherprog", "versions": {"url": ["https://x/y"]}}
        )
        self._tty_console("q\n")
        # act
        code = commands.list_versions(self.console, Namespace(
            program=None, page_size=None, refresh=False, tag=None, search=None
        ))
        # assert: picker printed both programs, cancel exits 0
        self.assertEqual(code, 0)
        out = self.console.stdout.getvalue()
        self.assertIn("1. otherprog", out)
        self.assertIn("2. testprog", out)

    def test_given_tty_pick_when_listed_without_program_then_versions_listed(self):
        # arrange: testprog has a seeded cache; picking it lists b2, b1
        self._register("testprog")
        self._list(refresh=True)  # seed via the live path
        self._register("otherprog")  # no cache — picking it would error
        self._tty_console("2\n")  # programs sorted: otherprog, testprog
        # act
        code = commands.list_versions(self.console, Namespace(
            program=None, page_size=None, refresh=False, tag=None, search=None
        ))
        # assert: the picked program's cached versions
        self.assertEqual(code, 0)
        out = self.console.stdout.getvalue()
        self.assertIn("cached ", out)
        self.assertIn("1. b2", out)
        self.assertIn("2. b1", out)
        self.assertNotIn("otherprog  ", out.split("choice:")[-1])

    def test_given_tty_pick_when_refresh_given_then_versions_step_runs(self):
        # arrange: --refresh honored on the picked program
        self._register("testprog")
        self._tty_console("1\n")  # only one program
        # act
        code = commands.list_versions(self.console, Namespace(
            program=None, page_size=None, refresh=True, tag=None, search=None
        ))
        # assert: live listing (no age line) and the cache got seeded
        self.assertEqual(code, 0)
        self.assertEqual(self.console.stdout.getvalue().split("choice:")[-1].strip(),
                         "1. b2\n2. b1")
        self.assertEqual(
            [p.version for p in cache.load_versions("testprog")], ["b1", "b2"]
        )

    def test_given_tty_when_no_programs_then_registration_hint(self):
        # arrange / act
        self._tty_console()
        code = commands.list_versions(self.console, Namespace(
            program=None, page_size=None, refresh=False, tag=None, search=None
        ))
        # assert
        self.assertEqual(code, 0)
        self.assertEqual(
            self.console.stdout.getvalue(),
            "no programs registered; run 'ssvd register <name> <config.json>'\n",
        )


if __name__ == "__main__":
    unittest.main()
