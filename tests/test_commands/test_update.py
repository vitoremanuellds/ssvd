"""Tests for ssvd.commands — the update handler."""

import unittest
from argparse import Namespace
from ssvd import cache, commands, registry
from ssvd.errors import SsvdError
from tests.test_commands.support import PAIRS
from tests.harness import HomeRedirectTests, _jsonl, start_server, stop_server


class UpdateTests(HomeRedirectTests):
    PREFIX = "ssvd-update-"

    @classmethod
    def setUpClass(cls):
        cls.server, cls.base = start_server({"/a": _jsonl(PAIRS)})

    @classmethod
    def tearDownClass(cls):
        stop_server(cls.server)

    def _register(self, program: str = "testprog", url: str | None = None) -> None:
        registry.save_config(
            {
                "program": program,
                "versions": {"url": [url or f"{self.base}/a"]},
            }
        )

    def _update(self, program: str | None = "testprog") -> int:
        return commands.update(self.console, Namespace(program=program))

    def test_given_registered_program_when_updated_then_cache_written_and_reported(self):
        # arrange
        self._register()
        # act
        code = self._update()
        # assert
        self.assertEqual(code, 0)
        self.assertEqual(
            self.console.stdout.getvalue(), "updated testprog: 2 versions\n"
        )
        self.assertEqual(
            [p.version for p in cache.load_versions("testprog")], ["b1", "b2"]
        )

    def test_given_no_program_when_updated_then_every_program_refreshed(self):
        # arrange
        self._register("testprog")
        self._register("otherprog")
        # act
        code = self._update(None)
        # assert
        self.assertEqual(code, 0)
        self.assertEqual(
            self.console.stdout.getvalue(),
            "updated otherprog: 2 versions\nupdated testprog: 2 versions\n",
        )
        for program in ("otherprog", "testprog"):
            self.assertEqual(
                [p.version for p in cache.load_versions(program)], ["b1", "b2"]
            )

    def test_given_one_dead_source_when_updated_all_then_others_still_updated(self):
        # arrange: good program first alphabetically, bad one second
        self._register("aaa-good")
        self._register("zzz-bad", url=f"{self.base}/missing")
        # act
        code = self._update(None)
        # assert: exit 1, good program refreshed, bad one uncached
        self.assertEqual(code, 1)
        self.assertIn("updated aaa-good: 2 versions\n", self.console.stdout.getvalue())
        self.assertIn("ssvd:", self.console.stderr.getvalue())
        self.assertEqual(
            [p.version for p in cache.load_versions("aaa-good")], ["b1", "b2"]
        )
        with self.assertRaises(SsvdError):
            cache.load_versions("zzz-bad")

    def test_given_dead_source_when_updated_then_error_and_no_cache(self):
        # arrange
        self._register(url=f"{self.base}/missing")
        # act / assert
        with self.assertRaises(SsvdError):
            self._update()
        with self.assertRaises(SsvdError):
            cache.load_versions("testprog")

    def test_given_dead_source_when_reupdated_then_previous_cache_survives(self):
        # arrange: seed a good cache, then point the config at a 404
        self._register()
        self._update()
        self._register(url=f"{self.base}/missing")
        # act / assert
        with self.assertRaises(SsvdError):
            self._update()
        self.assertEqual(
            [p.version for p in cache.load_versions("testprog")], ["b1", "b2"]
        )

    def test_given_unregistered_program_when_updated_then_error(self):
        # arrange / act / assert
        with self.assertRaises(SsvdError) as ctx:
            self._update("ghost")
        self.assertIn("not registered", str(ctx.exception))

    def test_given_no_programs_when_updated_then_exit_0_and_nothing_printed(self):
        # arrange / act
        code = self._update(None)
        # assert
        self.assertEqual(code, 0)
        self.assertEqual(self.console.stdout.getvalue(), "")

    def test_given_update_argv_when_run_through_cli_then_exit_0(self):
        # arrange
        self._register()
        from ssvd import cli
        # act
        code = cli.main(["update", "testprog"], console=self.console)
        # assert
        self.assertEqual(code, 0)
        self.assertEqual(
            self.console.stdout.getvalue(), "updated testprog: 2 versions\n"
        )


if __name__ == "__main__":
    unittest.main()
