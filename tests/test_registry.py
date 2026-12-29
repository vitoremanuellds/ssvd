"""Tests for ssvd.registry.storage — record-directory listing and deletion."""

import unittest
from pathlib import Path

from ssvd import registry
from ssvd.errors import SsvdError
from tests.harness import HomeRedirectTests


class StorageTests(HomeRedirectTests):
    PREFIX = "ssvd-registry-"

    def _write_config(self, program: str) -> Path:
        """Drop a record file directly — storage writes records, not these."""
        configs = self.home / "configs"
        configs.mkdir(parents=True, exist_ok=True)
        path = configs / f"{program}.json"
        path.write_text(f'{{"program": "{program}"}}\n', encoding="utf-8")
        return path

    def test_given_several_configs_when_listed_then_sorted_names(self):
        # arrange
        for name in ("zeta", "alpha", "llama.cpp"):
            self._write_config(name)
        # act
        programs = registry.list_programs()
        # assert
        self.assertEqual(programs, ["alpha", "llama.cpp", "zeta"])

    def test_given_fresh_home_when_listed_then_empty(self):
        # arrange / act
        programs = registry.list_programs()
        # assert
        self.assertEqual(programs, [])

    def test_given_non_json_files_in_configs_when_listed_then_ignored(self):
        # arrange
        path = self._write_config("real")
        path.parent.joinpath("notes.txt").write_text("ignore me")
        # act / assert
        self.assertEqual(registry.list_programs(), ["real"])

    def test_given_existing_config_when_removed_then_file_gone_and_path_returned(self):
        # arrange
        path = self._write_config("testprog")
        # act
        removed = registry.remove_config("testprog")
        # assert
        self.assertEqual(removed, path)
        self.assertFalse(path.exists())

    def test_given_unregistered_program_when_removed_then_error(self):
        # arrange / act / assert
        with self.assertRaises(SsvdError) as ctx:
            registry.remove_config("ghost")
        self.assertIn("not registered", str(ctx.exception))


if __name__ == "__main__":
    unittest.main()