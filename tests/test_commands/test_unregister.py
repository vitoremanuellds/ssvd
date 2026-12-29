"""Tests for ssvd.commands — the unregister handler."""

import unittest
from argparse import Namespace
from ssvd import cache, commands, registry
from ssvd.errors import SsvdError
from tests.harness import HomeRedirectTests


class UnregisterTests(HomeRedirectTests):
    PREFIX = "ssvd-unreg-"

    def _register(self, program: str = "testprog", **top) -> dict:
        config = {"program": program, "versions": {"url": ["https://x/y"]}, **top}
        registry.save_config(config)
        return config

    def _unregister(self, program: str = "testprog", purge: bool = False) -> int:
        args = Namespace(program=program, purge=purge)
        return commands.unregister(self.console, args)

    def test_given_registered_program_when_unregistered_then_config_gone_and_reported(self):
        # arrange
        self._register()
        # act
        code = self._unregister()
        # assert
        self.assertEqual(code, 0)
        self.assertEqual(self.console.stdout.getvalue(), "unregistered testprog\n")
        self.assertFalse((self.home / "configs" / "testprog.json").exists())
        self.assertEqual(registry.list_programs(), [])

    def test_given_registered_program_when_unregistered_then_dest_untouched(self):
        # arrange
        self._register()
        dest = self.home / "programs" / "testprog"
        (dest / "b1").mkdir(parents=True)
        # act
        self._unregister()
        # assert: downloads are the user's — only --purge removes them
        self.assertTrue((dest / "b1").is_dir())

    def test_given_cached_digests_when_unregistered_then_program_cache_removed(self):
        # arrange
        self._register()
        cache.save_digest(
            "testprog",
            "b1",
            {"version": "b1", "sha256": "ab" * 32, "archive": "b1.part", "url": "u"},
        )
        # act
        self._unregister()
        # assert
        self.assertFalse((self.home / "cache" / "testprog").exists())

    def test_given_purge_when_dest_present_then_dest_deleted_and_reported(self):
        # arrange
        self._register()
        dest = self.home / "programs" / "testprog"
        (dest / "b1").mkdir(parents=True)
        # act
        code = self._unregister(purge=True)
        # assert
        self.assertEqual(code, 0)
        self.assertEqual(
            self.console.stdout.getvalue(), f"unregistered testprog\npurged {dest}\n"
        )
        self.assertFalse(dest.exists())

    def test_given_purge_when_dest_absent_then_no_error_and_only_config_reported(self):
        # arrange
        self._register()
        # act
        code = self._unregister(purge=True)
        # assert
        self.assertEqual(code, 0)
        self.assertEqual(self.console.stdout.getvalue(), "unregistered testprog\n")

    def test_given_custom_dest_when_purged_then_config_dest_deleted(self):
        # arrange
        custom = self.home / "mydest"
        self._register(dest=str(custom))
        (custom / "b1").mkdir(parents=True)
        # act
        self._unregister(purge=True)
        # assert
        self.assertFalse(custom.exists())

    def test_given_unregistered_program_when_unregistered_then_error_and_nothing_printed(self):
        # arrange / act / assert
        with self.assertRaises(SsvdError) as ctx:
            self._unregister(program="ghost")
        self.assertIn("not registered", str(ctx.exception))
        self.assertEqual(self.console.stdout.getvalue(), "")

    def test_given_unregister_argv_when_run_through_cli_then_exit_0(self):
        # arrange
        self._register()
        from ssvd import cli
        # act
        code = cli.main(["unregister", "testprog"], console=self.console)
        # assert
        self.assertEqual(code, 0)
        self.assertEqual(registry.list_programs(), [])


if __name__ == "__main__":
    unittest.main()
