"""Tests for ssvd.versions — the direct script runner."""

import unittest
from io import StringIO

from pathlib import Path

from ssvd.console import Console
from ssvd.errors import SsvdError
from ssvd.versions import run_versions_script
from tests.harness import HomeRedirectTests


class VersionsScriptTests(HomeRedirectTests):
    """The direct runner: a program folder's versions.* script, end to end."""

    PREFIX = "ssvd-vscript-"

    def _folder(self, name: str = "versions.py", body: str = "") -> Path:
        folder = self.home / "src"
        folder.mkdir(exist_ok=True)
        (folder / name).write_text(body)
        return folder

    def _run(self, folder: Path, variables: dict | None = None):
        return run_versions_script(folder, "prog", self.console, variables)

    def test_given_python_script_when_run_then_pairs_returned(self):
        # arrange
        folder = self._folder(body=(
            "print('{\"version\": \"b1\", \"url\": \"u1\"}')\n"
            "print('{\"version\": \"b2\", \"url\": \"u2\"}')\n"
        ))
        # act
        pairs = self._run(folder)
        # assert
        self.assertEqual([p.version for p in pairs], ["b1", "b2"])
        self.assertEqual(pairs[1].url, "u2")

    def test_given_bash_script_when_run_then_pairs_returned(self):
        # arrange
        folder = self._folder("versions.sh", """echo '{"version": "b1", "url": "u1"}'""")
        # act
        pairs = self._run(folder)
        # assert
        self.assertEqual([p.version for p in pairs], ["b1"])

    def test_given_js_script_when_run_then_pairs_returned(self):
        # arrange
        folder = self._folder(
            "versions.js",
            "console.log(JSON.stringify({version: \"b1\", url: \"u1\"}));\n",
        )
        # act
        pairs = self._run(folder)
        # assert
        self.assertEqual([p.version for p in pairs], ["b1"])

    def test_given_variables_when_run_then_visible_in_script_env(self):
        # arrange: the script echoes a variable as the pair's url
        folder = self._folder(body=(
            "import os, json\n"
            "print(json.dumps({\"version\": \"b1\", \"url\": os.environ[\"REPO\"]}))\n"
        ))
        # act
        pairs = self._run(folder, {"REPO": "acme/tool"})
        # assert
        self.assertEqual(pairs[0].url, "acme/tool")

    def test_given_failing_script_when_run_then_error_carries_stderr(self):
        # arrange
        folder = self._folder(body=(
            "import sys\nprint('boom', file=sys.stderr)\nraise SystemExit(3)\n"
        ))
        # act / assert
        with self.assertRaises(SsvdError) as ctx:
            self._run(folder)
        self.assertIn("boom", str(ctx.exception))

    def test_given_garbage_output_when_run_then_error(self):
        # arrange
        folder = self._folder(body="print('not json')\n")
        # act / assert
        with self.assertRaises(SsvdError):
            self._run(folder)

    def test_given_duplicate_versions_when_run_then_first_wins_with_warning(self):
        # arrange
        folder = self._folder(body=(
            "print('{\"version\": \"b1\", \"url\": \"first\"}')\n"
            "print('{\"version\": \"b1\", \"url\": \"second\"}')\n"
            "print('{\"version\": \"b2\", \"url\": \"u2\"}')\n"
        ))
        # act
        pairs = self._run(folder)
        # assert
        self.assertEqual([p.version for p in pairs], ["b1", "b2"])
        self.assertEqual(pairs[0].url, "first")
        self.assertIn("duplicate version 'b1'", self.console.stderr.getvalue())

    def test_given_folder_without_versions_script_when_run_then_error(self):
        # arrange
        folder = self._folder()
        folder.joinpath("versions.py").unlink()
        # act / assert
        with self.assertRaises(SsvdError) as ctx:
            self._run(folder)
        self.assertIn("versions.py", str(ctx.exception))

    def test_given_relative_folder_when_run_then_still_resolved(self):
        # arrange: cwd differs; the runner must resolve the source itself
        import os
        folder = self._folder(body="print('{\"version\": \"b1\", \"url\": \"u\"}')\n")
        os.chdir(self.home)
        # act
        pairs = run_versions_script(Path("src"), "prog", self.console)
        # assert
        self.assertEqual([p.version for p in pairs], ["b1"])

    def test_given_script_output_on_stderr_when_run_then_stderr_ignored(self):
        # arrange: the script logs noise; only stdout is the pair stream
        folder = self._folder(body=(
            "import sys\n"
            "print('fetching...', file=sys.stderr)\n"
            "print('{\"version\": \"b1\", \"url\": \"u\"}')\n"
        ))
        # act
        pairs = self._run(folder)
        # assert
        self.assertEqual([p.version for p in pairs], ["b1"])


if __name__ == "__main__":
    unittest.main()