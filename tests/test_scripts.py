"""Tests for ssvd.scripts — one-shot script execution."""

import unittest
from pathlib import Path

from ssvd.errors import SsvdError
from ssvd.scripts import run_script


class RunScriptTests(unittest.TestCase):
    def test_given_bash_script_when_run_then_stdout_returned(self):
        # arrange / act
        out = run_script("bash", "echo hello", {})
        # assert
        self.assertEqual(out.strip(), "hello")

    def test_given_python_script_when_run_then_stdout_returned(self):
        # arrange / act
        out = run_script("python", "print('hello')", {})
        # assert
        self.assertEqual(out.strip(), "hello")

    def test_given_js_script_when_run_then_stdout_returned(self):
        # arrange / act
        out = run_script("js", "console.log('hello');", {})
        # assert
        self.assertEqual(out.strip(), "hello")

    def test_given_env_extra_when_run_then_injected_into_script(self):
        # arrange / act
        out = run_script(
            "python",
            "import os; print(os.environ['SSVD_PROGRAM'], os.environ['MY_VAR'])",
            {"SSVD_PROGRAM": "llama.cpp", "MY_VAR": "42"},
        )
        # assert
        self.assertEqual(out.strip(), "llama.cpp 42")

    def test_given_script_when_run_then_workdir_provided_and_cleaned(self):
        # arrange
        script = (
            "import os\n"
            "print(os.environ['SSVD_WORKDIR'])\n"
            "open(os.path.join(os.environ['SSVD_WORKDIR'], 'f'), 'w').write('x')\n"
        )
        # act
        workdir = run_script("python", script, {}).strip()
        # assert
        self.assertFalse(Path(workdir).exists())

    def test_given_script_when_run_then_workdir_writable(self):
        # arrange
        script = (
            "import os\n"
            "p = os.path.join(os.environ['SSVD_WORKDIR'], 'f')\n"
            "open(p, 'w').write('x')\n"
            "print(open(p).read())\n"
        )
        # act / assert
        self.assertEqual(run_script("python", script, {}).strip(), "x")

    def test_given_failing_script_when_run_then_error_with_stderr(self):
        # arrange / act / assert
        with self.assertRaises(SsvdError) as ctx:
            run_script("bash", "echo boom >&2; exit 3", {})
        self.assertIn("boom", str(ctx.exception))

    def test_given_python_code_with_bash_use_when_run_then_syntax_error_before_running(self):
        # arrange: the wrong-use bug — Python transform under use: bash.
        # The sentinel proves the script never executes.
        script = "import os\nopen(os.environ['SSVD_WORKDIR'] + '/sentinel', 'w')\nprint(open(os.environ['SSVD_WORKDIR'] + '/sentinel').read())\n"
        # act / assert
        with self.assertRaises(SsvdError) as ctx:
            run_script("bash", script, {})
        message = str(ctx.exception)
        self.assertIn("not valid bash", message)
        self.assertIn("use", message)

    def test_given_bash_code_with_python_use_when_run_then_syntax_error(self):
        # arrange / act / assert
        with self.assertRaises(SsvdError) as ctx:
            run_script("python", "echo hello\n", {})
        self.assertIn("not valid python", str(ctx.exception))

    def test_given_unknown_use_when_run_then_error(self):
        # arrange / act / assert
        with self.assertRaises(SsvdError):
            run_script("ruby", "puts 1", {})

    def test_given_empty_script_when_run_then_empty_stdout(self):
        # arrange / act / assert
        self.assertEqual(run_script("bash", "", {}), "")


if __name__ == "__main__":
    unittest.main()