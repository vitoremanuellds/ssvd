"""Tests for ssvd.registry.records — {program, source, mode} registration records."""

import json
import unittest

from ssvd.errors import SsvdError
from ssvd.registry.records import (
    copy_tree,
    load_record,
    remove_copy,
    save_record,
    source_dir,
)
from ssvd.paths import configs_dir, registered_dir
from tests.harness import HomeRedirectTests


class RecordTests(HomeRedirectTests):
    PREFIX = "ssvd-records-"

    # --- save / load ----------------------------------------------------------

    def test_given_valid_record_when_saved_then_readable_json_on_disk(self):
        # arrange
        source = self.home / "src"
        source.mkdir()
        # act
        path = save_record("prog", source, "pointer")
        # assert
        self.assertEqual(path, configs_dir() / "prog.json")
        stored = json.loads(path.read_text(encoding="utf-8"))
        self.assertEqual(stored, {"program": "prog", "source": str(source), "mode": "pointer"})
        self.assertEqual(load_record("prog")["mode"], "pointer")

    def test_given_bad_mode_when_saved_then_error(self):
        # arrange / act / assert
        with self.assertRaises(SsvdError) as ctx:
            save_record("prog", self.home, "symlink")
        self.assertIn("mode", str(ctx.exception))

    def test_given_unregistered_program_when_loaded_then_error(self):
        # arrange / act / assert
        with self.assertRaises(SsvdError) as ctx:
            load_record("ghost")
        self.assertIn("not registered", str(ctx.exception))

    def test_given_legacy_config_when_loaded_then_error_advises_re_register(self):
        # arrange: the old JSON config shape, same file location
        configs_dir().mkdir(parents=True, exist_ok=True)
        (configs_dir() / "old.json").write_text(
            json.dumps({"program": "old", "versions": {"url": ["u"]}}),
            encoding="utf-8",
        )
        # act / assert
        with self.assertRaises(SsvdError) as ctx:
            load_record("old")
        self.assertIn("re-register", str(ctx.exception))

    def test_given_record_with_unknown_key_when_loaded_then_error(self):
        # arrange
        configs_dir().mkdir(parents=True, exist_ok=True)
        (configs_dir() / "odd.json").write_text(
            json.dumps({"program": "odd", "source": "s", "mode": "copy", "extra": 1}),
            encoding="utf-8",
        )
        # act / assert
        with self.assertRaises(SsvdError) as ctx:
            load_record("odd")
        self.assertIn("extra", str(ctx.exception))

    def test_given_record_with_bad_mode_when_loaded_then_error(self):
        # arrange
        configs_dir().mkdir(parents=True, exist_ok=True)
        (configs_dir() / "bad.json").write_text(
            json.dumps({"program": "bad", "source": "s", "mode": "whatever"}),
            encoding="utf-8",
        )
        # act / assert
        with self.assertRaises(SsvdError):
            load_record("bad")

    # --- source_dir -------------------------------------------------------------

    def test_given_present_source_when_resolved_then_path_returned(self):
        # arrange
        source = self.home / "src"
        source.mkdir()
        # act
        self.assertEqual(source_dir({"source": str(source)}, "prog"), source)

    def test_given_missing_source_when_resolved_then_error_names_path(self):
        # arrange / act / assert
        gone = self.home / "gone"
        with self.assertRaises(SsvdError) as ctx:
            source_dir({"source": str(gone)}, "prog")
        self.assertIn(str(gone), str(ctx.exception))
        self.assertIn("re-register", str(ctx.exception))

    # --- copy_tree / remove_copy ---------------------------------------------------

    def test_given_source_tree_when_copied_then_full_tree_under_registered(self):
        # arrange
        source = self.home / "src"
        (source / "nested").mkdir(parents=True)
        (source / "ssvd.toml").write_text('program = "prog"\n')
        (source / "nested" / "versions.py").write_text("pass\n")
        # act
        target = copy_tree(source, "prog")
        # assert
        self.assertEqual(target, registered_dir() / "prog")
        self.assertTrue((target / "ssvd.toml").is_file())
        self.assertTrue((target / "nested" / "versions.py").is_file())

    def test_given_stale_copy_when_copied_again_then_replaced_not_merged(self):
        # arrange
        source = self.home / "src"
        source.mkdir()
        (source / "ssvd.toml").write_text("x = 1\n")
        copy_tree(source, "prog")
        stale = registered_dir() / "prog" / "stale.txt"
        stale.write_text("old")
        # act
        copy_tree(source, "prog")
        # assert: the second copy replaced the tree wholesale
        self.assertFalse(stale.exists())

    def test_given_copy_when_removed_then_registered_tree_gone(self):
        # arrange
        source = self.home / "src"
        source.mkdir()
        copy_tree(source, "prog")
        # act
        remove_copy("prog")
        # assert
        self.assertFalse((registered_dir() / "prog").exists())

    def test_given_missing_copy_when_removed_then_no_error(self):
        # arrange / act / assert: idempotent housekeeping
        remove_copy("ghost")


if __name__ == "__main__":
    unittest.main()