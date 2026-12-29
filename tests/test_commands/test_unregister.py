"""Tests for ssvd.commands — the unregister handler."""

import unittest
from argparse import Namespace
from pathlib import Path
from ssvd import cache, commands, registry
from ssvd.errors import SsvdError
from tests.harness import HomeRedirectTests
from tests.test_commands.support import make_folder


class UnregisterTests(HomeRedirectTests):
    PREFIX = "ssvd-unreg-"

    def _register_pointer(self, program: str = "testprog", dest: str | None = None) -> Path:
        folder = make_folder(self.home, name=program, dest=dest)
        registry.save_record(program, folder.resolve(), "pointer")
        return folder

    def _unregister(self, program: str = "testprog", purge: bool = False) -> int:
        args = Namespace(program=program, purge=purge)
        return commands.unregister(self.console, args)

    def test_given_registered_program_when_unregistered_then_record_gone_and_reported(self):
        # arrange
        self._register_pointer()
        # act
        code = self._unregister()
        # assert
        self.assertEqual(code, 0)
        self.assertEqual(self.console.stdout.getvalue(), "unregistered testprog\n")
        self.assertFalse((self.home / "configs" / "testprog.json").exists())
        self.assertEqual(registry.list_programs(), [])

    def test_given_pointer_program_when_unregistered_then_source_folder_untouched(self):
        # arrange: the pointer's folder is the user's own tree
        folder = self._register_pointer()
        # act
        self._unregister()
        # assert
        self.assertTrue((folder / "ssvd.toml").is_file())
        self.assertTrue(folder.is_dir())

    def test_given_copy_program_when_unregistered_then_registered_copy_removed(self):
        # arrange
        source = make_folder(self.home)
        registry.save_record("testprog", source.resolve(), "pointer")
        copy = registry.copy_tree(source, "testprog")
        registry.save_record("testprog", copy, "copy")
        # act
        code = self._unregister()
        # assert: the copy-mode source goes with the record
        self.assertEqual(code, 0)
        self.assertFalse((self.home / "registered" / "testprog").exists())
        with self.assertRaises(SsvdError):
            registry.load_record("testprog")

    def test_given_registered_program_when_unregistered_then_dest_untouched(self):
        # arrange
        self._register_pointer()
        dest = self.home / "programs" / "testprog"
        (dest / "b1").mkdir(parents=True)
        # act
        self._unregister()
        # assert: downloads are the user's — only --purge removes them
        self.assertTrue((dest / "b1").is_dir())

    def test_given_cached_digests_when_unregistered_then_program_cache_removed(self):
        # arrange
        self._register_pointer()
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
        self._register_pointer()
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

    def test_given_purge_when_dest_absent_then_no_error_and_only_record_reported(self):
        # arrange
        self._register_pointer()
        # act
        code = self._unregister(purge=True)
        # assert
        self.assertEqual(code, 0)
        self.assertEqual(self.console.stdout.getvalue(), "unregistered testprog\n")

    def test_given_manifest_dest_when_purged_then_manifest_dest_deleted(self):
        # arrange
        custom = self.home / "mydest"
        self._register_pointer(dest=str(custom))
        (custom / "b1").mkdir(parents=True)
        # act
        self._unregister(purge=True)
        # assert
        self.assertFalse(custom.exists())

    def test_given_moved_pointer_when_unregistered_then_still_unregisters(self):
        # arrange: the pointer's folder is gone — the record can still go
        registry.save_record("testprog", self.home / "gone", "pointer")
        dest = self.home / "programs" / "testprog"
        (dest / "b1").mkdir(parents=True)
        # act
        code = self._unregister(purge=True)
        # assert: falls back to the default dest for --purge
        self.assertEqual(code, 0)
        self.assertEqual(registry.list_programs(), [])
        self.assertFalse(dest.exists())

    def test_given_legacy_json_config_when_unregistered_then_error_explains(self):
        # arrange: an old JSON registration is detected, not silently deleted
        configs = self.home / "configs"
        configs.mkdir(parents=True, exist_ok=True)
        (configs / "oldprog.json").write_text(
            '{"program": "oldprog", "versions": {"url": ["https://x/y"]}}\n'
        )
        # act / assert
        with self.assertRaises(SsvdError) as ctx:
            self._unregister(program="oldprog")
        self.assertIn("re-register", str(ctx.exception))
        self.assertEqual(registry.list_programs(), ["oldprog"])

    def test_given_unregistered_program_when_unregistered_then_error_and_nothing_printed(self):
        # arrange / act / assert
        with self.assertRaises(SsvdError) as ctx:
            self._unregister(program="ghost")
        self.assertIn("not registered", str(ctx.exception))
        self.assertEqual(self.console.stdout.getvalue(), "")

    def test_given_unregister_argv_when_run_through_cli_then_exit_0(self):
        # arrange
        self._register_pointer()
        from ssvd import cli
        # act
        code = cli.main(["unregister", "testprog"], console=self.console)
        # assert
        self.assertEqual(code, 0)
        self.assertEqual(registry.list_programs(), [])


if __name__ == "__main__":
    unittest.main()