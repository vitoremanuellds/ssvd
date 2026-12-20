"""Tests for ssvd.paths — $SSVD_HOME redirect and ~-expansion."""

import os
import shutil
import tempfile
import unittest
from pathlib import Path

from ssvd import paths


class PathsTests(unittest.TestCase):
    def setUp(self):
        self._prev = os.environ.get("SSVD_HOME")
        os.environ.pop("SSVD_HOME", None)

    def tearDown(self):
        if self._prev is None:
            os.environ.pop("SSVD_HOME", None)
        else:
            os.environ["SSVD_HOME"] = self._prev

    def test_given_no_ssvd_home_when_home_then_default_dot_ssvd(self):
        # arrange / act
        home = paths.home()
        # assert
        self.assertEqual(home, Path.home() / ".ssvd")

    def test_given_ssvd_home_set_when_home_then_that_path(self):
        # arrange
        tmp = tempfile.mkdtemp(prefix="ssvd-paths-")
        os.environ["SSVD_HOME"] = tmp
        # act
        home = paths.home()
        # assert
        self.assertEqual(home, Path(tmp))
        shutil.rmtree(tmp, ignore_errors=True)

    def test_given_tilde_in_ssvd_home_when_home_then_expanded(self):
        # arrange
        os.environ["SSVD_HOME"] = "~/ssvd-tilde-test"
        # act
        home = paths.home()
        # assert
        self.assertEqual(home, Path.home() / "ssvd-tilde-test")

    def test_given_ssvd_home_when_configs_dir_then_under_home(self):
        # arrange
        tmp = tempfile.mkdtemp(prefix="ssvd-paths-")
        os.environ["SSVD_HOME"] = tmp
        # act
        configs = paths.configs_dir()
        # assert
        self.assertEqual(configs, Path(tmp) / "configs")
        shutil.rmtree(tmp, ignore_errors=True)

    def test_given_program_when_program_dest_then_under_home_programs(self):
        # arrange
        tmp = tempfile.mkdtemp(prefix="ssvd-paths-")
        os.environ["SSVD_HOME"] = tmp
        # act
        dest = paths.program_dest("llama.cpp")
        # assert
        self.assertEqual(dest, Path(tmp) / "programs" / "llama.cpp")
        shutil.rmtree(tmp, ignore_errors=True)

    def test_given_program_when_program_dir_then_under_home_cache(self):
        # arrange
        tmp = tempfile.mkdtemp(prefix="ssvd-paths-")
        os.environ["SSVD_HOME"] = tmp
        # act
        directory = paths.program_dir("llama.cpp")
        # assert
        self.assertEqual(directory, Path(tmp) / "cache" / "llama.cpp")
        shutil.rmtree(tmp, ignore_errors=True)

    def test_given_tilde_path_when_expand_then_expanded(self):
        # arrange / act
        expanded = paths.expand("~/.cache/tool")
        # assert
        self.assertEqual(expanded, Path.home() / ".cache" / "tool")

    def test_given_fresh_home_when_helpers_called_then_nothing_created(self):
        # arrange
        tmp = tempfile.mkdtemp(prefix="ssvd-paths-")
        os.environ["SSVD_HOME"] = tmp
        # act
        paths.configs_dir()
        paths.program_dest("llama.cpp")
        paths.program_dir("llama.cpp")
        # assert
        self.assertEqual(list(Path(tmp).iterdir()), [])
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()