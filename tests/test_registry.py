"""Tests for ssvd.registry — schema validation and atomic storage."""

import os
import shutil
import tempfile
import unittest
from pathlib import Path

from ssvd import registry
from ssvd.errors import SsvdError
from ssvd.registry import validate_config


def _valid_config(**overrides) -> dict:
    config = {
        "program": "llama.cpp",
        "versions": {"use": "bash", "url": ["https://example.com/releases"]},
    }
    config.update(overrides)
    return config


class ValidateConfigTests(unittest.TestCase):
    def test_given_minimal_valid_config_when_validated_then_no_error(self):
        # arrange / act
        validate_config(_valid_config())
        # assert: no exception

    def test_given_full_valid_config_when_validated_then_no_error(self):
        # arrange
        config = _valid_config(
            dest="~/dl/llama.cpp",
            before=["mkdir -p {dest}"],
            after=["unzip -o {archive} -d {tmp}"],
            variables={"REPO": "ggml-org/llama.cpp"},
        )
        config["versions"]["before"] = ["export REPO=x"]
        config["versions"]["after"] = ["transform()"]
        config["versions"]["url"] = ["https://a", "https://b"]
        # act
        validate_config(config)
        # assert: no exception

    def test_given_url_only_when_validated_then_ok(self):
        # arrange
        config = _valid_config()
        del config["versions"]["use"]
        # act / assert
        validate_config(config)

    def test_given_after_only_when_validated_then_ok(self):
        # arrange
        config = _valid_config()
        config["versions"] = {"after": ["transform()"]}
        # act / assert
        validate_config(config)

    def test_given_bare_string_url_when_validated_then_error(self):
        # arrange
        config = _valid_config()
        config["versions"]["url"] = "https://example.com/releases"
        # act / assert
        with self.assertRaises(SsvdError) as ctx:
            validate_config(config)
        self.assertIn("list", str(ctx.exception))

    def test_given_no_url_no_after_when_validated_then_error(self):
        # arrange
        config = _valid_config()
        config["versions"] = {"use": "bash"}
        # act / assert
        with self.assertRaises(SsvdError):
            validate_config(config)

    def test_given_missing_versions_when_validated_then_error(self):
        # arrange
        config = {"program": "x"}
        # act / assert
        with self.assertRaises(SsvdError):
            validate_config(config)

    def test_given_missing_program_when_validated_then_error(self):
        # arrange
        config = _valid_config()
        del config["program"]
        # act / assert
        with self.assertRaises(SsvdError):
            validate_config(config)

    def test_given_program_with_dotdot_when_validated_then_error(self):
        # arrange
        config = _valid_config(program="a..b")
        # act / assert
        with self.assertRaises(SsvdError):
            validate_config(config)

    def test_given_program_with_slash_when_validated_then_error(self):
        # arrange
        config = _valid_config(program="a/b")
        # act / assert
        with self.assertRaises(SsvdError):
            validate_config(config)

    def test_given_program_with_spaces_when_validated_then_error(self):
        # arrange
        config = _valid_config(program="my prog")
        # act / assert
        with self.assertRaises(SsvdError):
            validate_config(config)

    def test_given_valid_program_chars_when_validated_then_ok(self):
        # arrange
        for name in ("llama.cpp", "gh-2.0", "tool_v1", "a.b.c"):
            with self.subTest(name=name):
                validate_config(_valid_config(program=name))

    def test_given_unknown_use_when_validated_then_error(self):
        # arrange
        config = _valid_config()
        config["versions"]["use"] = "ruby"
        # act / assert
        with self.assertRaises(SsvdError):
            validate_config(config)

    def test_given_unknown_top_key_when_validated_then_error(self):
        # arrange
        config = _valid_config(extra=1)
        # act / assert
        with self.assertRaises(SsvdError) as ctx:
            validate_config(config)
        self.assertIn("extra", str(ctx.exception))

    def test_given_unknown_versions_key_when_validated_then_error(self):
        # arrange
        config = _valid_config()
        config["versions"]["timeout"] = 5
        # act / assert
        with self.assertRaises(SsvdError):
            validate_config(config)

    def test_given_before_not_list_when_validated_then_error(self):
        # arrange
        config = _valid_config()
        config["versions"]["before"] = "export X=1"
        # act / assert
        with self.assertRaises(SsvdError):
            validate_config(config)

    def test_given_url_with_empty_string_when_validated_then_error(self):
        # arrange
        config = _valid_config()
        config["versions"]["url"] = ["https://a", ""]
        # act / assert
        with self.assertRaises(SsvdError):
            validate_config(config)

    def test_given_variables_not_string_map_when_validated_then_error(self):
        # arrange
        config = _valid_config(variables={"REPO": 42})
        # act / assert
        with self.assertRaises(SsvdError):
            validate_config(config)

    def test_given_dest_not_string_when_validated_then_error(self):
        # arrange
        config = _valid_config(dest=["a"])
        # act / assert
        with self.assertRaises(SsvdError):
            validate_config(config)

    def test_given_root_hook_not_list_when_validated_then_error(self):
        # arrange
        config = _valid_config(before="mkdir x")
        # act / assert
        with self.assertRaises(SsvdError):
            validate_config(config)

    def test_given_config_not_object_when_validated_then_error(self):
        # arrange / act / assert
        with self.assertRaises(SsvdError):
            validate_config(["not", "an", "object"])


class StorageTests(unittest.TestCase):
    def setUp(self):
        self._prev = os.environ.get("SSVD_HOME")
        self.tmp = tempfile.mkdtemp(prefix="ssvd-registry-")
        os.environ["SSVD_HOME"] = self.tmp

    def tearDown(self):
        if self._prev is None:
            os.environ.pop("SSVD_HOME", None)
        else:
            os.environ["SSVD_HOME"] = self._prev
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_given_config_when_saved_then_load_round_trips(self):
        # arrange
        config = _valid_config()
        # act
        path = registry.save_config(config)
        loaded = registry.load_config("llama.cpp")
        # assert
        self.assertEqual(path, Path(self.tmp) / "configs" / "llama.cpp.json")
        self.assertEqual(loaded, config)

    def test_given_fresh_home_when_saved_then_configs_dir_created(self):
        # arrange
        config = _valid_config()
        # act
        registry.save_config(config)
        # assert
        self.assertTrue((Path(self.tmp) / "configs").is_dir())

    def test_given_existing_config_when_saved_again_then_replaced(self):
        # arrange
        registry.save_config(_valid_config())
        updated = _valid_config(dest="~/dl")
        # act
        registry.save_config(updated)
        # assert
        self.assertEqual(registry.load_config("llama.cpp"), updated)

    def test_given_config_when_saved_then_no_temp_files_left(self):
        # arrange
        config = _valid_config()
        # act
        registry.save_config(config)
        # assert
        names = sorted(p.name for p in (Path(self.tmp) / "configs").iterdir())
        self.assertEqual(names, ["llama.cpp.json"])

    def test_given_invalid_config_when_saved_then_error_and_nothing_written(self):
        # arrange
        config = _valid_config(program="bad name")
        # act / assert
        with self.assertRaises(SsvdError):
            registry.save_config(config)
        self.assertFalse((Path(self.tmp) / "configs" / "bad name.json").exists())

    def test_given_unregistered_program_when_loaded_then_error(self):
        # arrange / act / assert
        with self.assertRaises(SsvdError) as ctx:
            registry.load_config("ghost")
        self.assertIn("not registered", str(ctx.exception))

    def test_given_malformed_json_when_loaded_then_error(self):
        # arrange
        configs = Path(self.tmp) / "configs"
        configs.mkdir(parents=True)
        (configs / "broken.json").write_text("{not json")
        # act / assert
        with self.assertRaises(SsvdError):
            registry.load_config("broken")

    def test_given_json_array_config_when_loaded_then_error(self):
        # arrange
        configs = Path(self.tmp) / "configs"
        configs.mkdir(parents=True)
        (configs / "arr.json").write_text("[]")
        # act / assert
        with self.assertRaises(SsvdError):
            registry.load_config("arr")

    def test_given_several_configs_when_listed_then_sorted_names(self):
        # arrange
        for name in ("zeta", "alpha", "llama.cpp"):
            registry.save_config(_valid_config(program=name))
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
        configs = Path(self.tmp) / "configs"
        configs.mkdir(parents=True)
        (configs / "notes.txt").write_text("ignore me")
        registry.save_config(_valid_config(program="real"))
        # act / assert
        self.assertEqual(registry.list_programs(), ["real"])


if __name__ == "__main__":
    unittest.main()