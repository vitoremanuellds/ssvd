"""Tests for ssvd.commands — the register handler (program folders)."""

import json
import unittest
import zipfile
from argparse import Namespace
from pathlib import Path
from ssvd import cache, commands, paths, registry
from ssvd.errors import SsvdError
from tests.test_commands.support import PAIRS, make_folder
from tests.harness import HomeRedirectTests


class RegisterTests(HomeRedirectTests):
    PREFIX = "ssvd-commands-"

    def _register(self, folder, program: str | None = None, copy: bool = False) -> int:
        args = Namespace(program=program, path=str(folder), copy=copy)
        return commands.register(self.console, args)

    # --- success path -------------------------------------------------------

    def test_given_program_folder_when_registered_then_pointer_record_and_count_printed(self):
        # arrange
        folder = make_folder(self.home)
        # act
        code = self._register(folder)
        # assert
        self.assertEqual(code, 0)
        self.assertEqual(self.console.stdout.getvalue(), "found 2 versions\n")
        record = registry.load_record("prog")
        self.assertEqual(record, {"program": "prog", "source": str(folder.resolve()), "mode": "pointer"})
        self.assertTrue((self.home / "configs" / "prog.json").is_file())

    def test_given_registered_folder_when_registered_then_versions_cache_seeded(self):
        # arrange
        folder = make_folder(self.home)
        # act
        code = self._register(folder)
        # assert: the versions cache is seeded immediately at register
        self.assertEqual(code, 0)
        self.assertEqual([p.version for p in cache.load_versions("prog")], ["b1", "b2"])

    def test_given_no_program_argument_when_registered_then_manifest_field_used(self):
        # arrange
        folder = make_folder(self.home)
        # act
        self._register(folder, program=None)
        # assert
        self.assertIn("prog", registry.list_programs())

    def test_given_cli_program_argument_when_registered_then_field_ignored(self):
        # arrange: CLI name wins; the manifest's program field is irrelevant
        folder = make_folder(self.home)
        # act
        code = self._register(folder, program="renamed")
        # assert
        self.assertEqual(code, 0)
        self.assertEqual(registry.load_record("renamed")["mode"], "pointer")
        self.assertFalse((self.home / "configs" / "prog.json").exists())

    def test_given_copy_flag_when_registered_then_folder_copied_into_registered(self):
        # arrange
        folder = make_folder(self.home)
        # act
        code = self._register(folder, copy=True)
        # assert: source folder untouched, copy lives under registered/
        self.assertEqual(code, 0)
        record = registry.load_record("prog")
        self.assertEqual(record["mode"], "copy")
        self.assertEqual(
            Path(record["source"]), self.home / "registered" / "prog"
        )
        self.assertTrue((Path(record["source"]) / "ssvd.toml").is_file())
        self.assertTrue((folder / "ssvd.toml").is_file())

    def test_given_archive_when_registered_then_extracted_and_registered_as_copy(self):
        # arrange
        folder = make_folder(self.home)
        archive = self.home / "prog.zip"
        with zipfile.ZipFile(archive, "w") as zf:
            for file in sorted(folder.rglob("*")):
                if file.is_file():
                    zf.write(file, arcname=f"prog/{file.relative_to(folder)}")
        # act
        code = self._register(archive)
        # assert
        self.assertEqual(code, 0)
        self.assertEqual(self.console.stdout.getvalue(), "found 2 versions\n")
        record = registry.load_record("prog")
        self.assertEqual(record["mode"], "copy")
        self.assertEqual(Path(record["source"]), self.home / "registered" / "prog")

    # --- refusals -----------------------------------------------------------

    def test_given_no_program_anywhere_when_registered_then_error(self):
        # arrange
        folder = make_folder(self.home)
        (folder / "ssvd.toml").write_text("")
        # act / assert
        with self.assertRaises(SsvdError):
            self._register(folder, program=None)

    def test_given_already_registered_when_registered_again_then_error(self):
        # arrange
        registry.save_record("prog", self.home, "pointer")
        folder = make_folder(self.home)
        # act / assert
        with self.assertRaises(SsvdError) as ctx:
            self._register(folder)
        self.assertIn("already registered", str(ctx.exception))
        self.assertEqual(registry.list_programs(), ["prog"])

    def test_given_missing_path_when_registered_then_error(self):
        # arrange / act / assert
        with self.assertRaises(SsvdError) as ctx:
            self._register(self.home / "nope")
        self.assertIn("program folder", str(ctx.exception))

    def test_given_json_path_when_registered_then_error_not_a_folder(self):
        # arrange
        path = self.home / "old.json"
        path.write_text(json.dumps({"program": "prog"}))
        # act / assert: the old format is gone — no JSON registration path
        with self.assertRaises(SsvdError):
            self._register(path)

    def test_given_malformed_manifest_when_registered_then_error_and_nothing_stored(self):
        # arrange
        folder = make_folder(self.home)
        (folder / "ssvd.toml").write_text("program = = broken")
        # act / assert
        with self.assertRaises(SsvdError):
            self._register(folder)
        self.assertEqual(registry.list_programs(), [])

    def test_given_unknown_manifest_key_when_registered_then_error(self):
        # arrange
        folder = make_folder(self.home)
        (folder / "ssvd.toml").write_text('program = "prog"\nverisons = "typo"\n')
        # act / assert
        with self.assertRaises(SsvdError):
            self._register(folder)
        self.assertEqual(registry.list_programs(), [])

    def test_given_missing_manifest_when_registered_then_error(self):
        # arrange
        folder = self.home / "empty-folder"
        folder.mkdir()
        # act / assert
        with self.assertRaises(SsvdError) as ctx:
            self._register(folder)
        self.assertIn("ssvd.toml", str(ctx.exception))

    def test_given_missing_versions_script_when_registered_then_error_and_nothing_stored(self):
        # arrange
        folder = self.home / "noscript"
        folder.mkdir()
        (folder / "ssvd.toml").write_text('program = "prog"\n')
        # act / assert
        with self.assertRaises(SsvdError):
            self._register(folder)
        self.assertEqual(registry.list_programs(), [])

    def test_given_failing_versions_script_when_registered_then_error_and_nothing_stored(self):
        # arrange: the script dies with stderr, the old glue-contract style
        folder = make_folder(self.home)
        (folder / "versions.py").write_text("import sys\nprint('boom', file=sys.stderr)\nraise SystemExit(1)\n")
        # act / assert
        with self.assertRaises(SsvdError) as ctx:
            self._register(folder)
        self.assertIn("boom", str(ctx.exception))
        self.assertEqual(registry.list_programs(), [])

    def test_given_empty_pair_stream_when_registered_then_error_and_nothing_stored(self):
        # arrange
        folder = make_folder(self.home, pairs=[])
        # act / assert
        with self.assertRaises(SsvdError):
            self._register(folder)
        self.assertEqual(registry.list_programs(), [])

    # --- integration through cli -------------------------------------------

    def test_given_register_argv_when_run_through_cli_then_exit_0(self):
        # arrange
        from ssvd import cli

        folder = make_folder(self.home)
        # act
        code = cli.main(["register", str(folder)], console=self.console)
        # assert
        self.assertEqual(code, 0)
        self.assertEqual(self.console.stdout.getvalue(), "found 2 versions\n")

    def test_given_register_argv_with_copy_when_run_through_cli_then_copy_mode(self):
        # arrange
        from ssvd import cli

        folder = make_folder(self.home)
        # act
        code = cli.main(["register", str(folder), "--copy"], console=self.console)
        # assert
        self.assertEqual(code, 0)
        self.assertEqual(registry.load_record("prog")["mode"], "copy")


if __name__ == "__main__":
    unittest.main()