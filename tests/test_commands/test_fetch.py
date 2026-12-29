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