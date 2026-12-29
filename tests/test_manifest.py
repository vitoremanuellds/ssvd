"""Tests for ssvd.registry.manifest — ssvd.toml loading and validation."""

import unittest

from ssvd.errors import SsvdError
from ssvd.registry.manifest import (
    MANIFEST_NAME,
    load_manifest,
    validate_manifest,
    validate_program_name,
)
from tests.harness import HomeRedirectTests


class ManifestTests(HomeRedirectTests):
    PREFIX = "ssvd-manifest-"

    def _write(self, text: str):
        folder = self.home / "prog"
        folder.mkdir(exist_ok=True)
        (folder / MANIFEST_NAME).write_text(text, encoding="utf-8")
        return folder

    def test_given_minimal_manifest_when_loaded_then_program_returned(self):
        # arrange
        folder = self._write('program = "tool"\n')
        # act
        manifest = load_manifest(folder)
        # assert
        self.assertEqual(manifest, {"program": "tool"})

    def test_given_full_manifest_when_loaded_then_all_fields_returned(self):
        # arrange
        folder = self._write(
            'program = "tool"\n'
            'dest = "~/downloads/tool"\n'
            "[variables]\n"
            'REPO = "acme/tool"\n'
            'TOKEN = "abc"\n'
        )
        # act
        manifest = load_manifest(folder)
        # assert
        self.assertEqual(manifest["dest"], "~/downloads/tool")
        self.assertEqual(manifest["variables"], {"REPO": "acme/tool", "TOKEN": "abc"})

    def test_given_missing_manifest_when_loaded_then_error_names_file(self):
        # arrange: folder without ssvd.toml
        folder = self.home / "empty"
        folder.mkdir()
        # act / assert
        with self.assertRaises(SsvdError) as ctx:
            load_manifest(folder)
        self.assertIn(MANIFEST_NAME, str(ctx.exception))

    def test_given_invalid_toml_when_loaded_then_error_names_path(self):
        # arrange
        folder = self._write("program = = broken\n")
        # act / assert
        with self.assertRaises(SsvdError) as ctx:
            load_manifest(folder)
        self.assertIn("not valid TOML", str(ctx.exception))

    def test_given_missing_program_when_validated_then_error(self):
        # arrange / act / assert
        with self.assertRaises(SsvdError) as ctx:
            validate_manifest({"dest": "~/x"})
        self.assertIn("program", str(ctx.exception))

    def test_given_unknown_key_when_validated_then_error_names_it(self):
        # arrange / act / assert
        with self.assertRaises(SsvdError) as ctx:
            validate_manifest({"program": "tool", "verisons": "typo"})
        self.assertIn("verisons", str(ctx.exception))

    def test_given_non_string_variables_when_validated_then_error(self):
        # arrange / act / assert
        with self.assertRaises(SsvdError):
            validate_manifest({"program": "tool", "variables": {"N": 3}})

    def test_given_non_string_dest_when_validated_then_error(self):
        # arrange / act / assert
        with self.assertRaises(SsvdError):
            validate_manifest({"program": "tool", "dest": 7})

    def test_given_manifest_not_object_when_validated_then_error(self):
        # arrange / act / assert
        with self.assertRaises(SsvdError):
            validate_manifest([])


class ProgramNameTests(unittest.TestCase):
    def test_given_safe_names_when_validated_then_all_accepted(self):
        # arrange / act / assert
        for name in ("llama.cpp-full", "tool_1", "x", "a.b-c"):
            validate_program_name(name)

    def test_given_unsafe_names_when_validated_then_error(self):
        # arrange / act / assert
        for name in ("", "../etc", "a/b", "a\\b", "with space", "tool:name"):
            with self.subTest(name=name):
                with self.assertRaises(SsvdError):
                    validate_program_name(name)


if __name__ == "__main__":
    unittest.main()