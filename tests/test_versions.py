"""Tests for ssvd.versions — the direct script runner and the legacy step."""

import unittest
from io import StringIO

from pathlib import Path

from ssvd.console import Console
from ssvd.errors import SsvdError
from ssvd.versions import run_versions_script, run_versions_step
from tests.harness import HomeRedirectTests, _jsonl, start_server, stop_server

PAIRS_A = [
    {"version": "b1", "url": "https://example.com/b1.tar.gz", "sha256": "a" * 64},
    {"version": "b2", "url": "https://example.com/b2.tar.gz"},
]
PAIRS_B = [
    {"version": "b2", "url": "https://other.example.com/b2.tar.gz"},
    {"version": "b3", "url": "https://example.com/b3.tar.gz"},
]


def _config(**versions) -> dict:
    return {"program": "testprog", "versions": versions}


class VersionsStepTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server, cls.base = start_server(
            {
                "/a": _jsonl(PAIRS_A),
                "/b": _jsonl(PAIRS_B),
                "/ggml-org/llama.cpp/releases": _jsonl(PAIRS_A),
                "/testprog": _jsonl(PAIRS_A),
            }
        )

    @classmethod
    def tearDownClass(cls):
        stop_server(cls.server)

    def setUp(self):
        self.console = Console(
            stdin=StringIO(), stdout=StringIO(), stderr=StringIO()
        )

    def _run(self, config: dict):
        return run_versions_step(config, self.console)

    # --- url-only -----------------------------------------------------------

    def test_given_url_only_when_run_then_pairs_parsed_from_stdout(self):
        # arrange
        config = _config(use="bash", url=[f"{self.base}/a"])
        # act
        pairs = self._run(config)
        # assert
        self.assertEqual([p.version for p in pairs], ["b1", "b2"])
        self.assertEqual(pairs[0].sha256, "a" * 64)

    def test_given_url_only_multi_when_run_then_streams_concatenate_in_order(self):
        # arrange
        config = _config(use="bash", url=[f"{self.base}/a", f"{self.base}/b"])
        # act
        pairs = self._run(config)
        # assert: b2 duplicate dropped (first wins), warning on stderr
        self.assertEqual([p.version for p in pairs], ["b1", "b2", "b3"])
        self.assertIn("duplicate version 'b2'", self.console.stderr.getvalue())

    def test_given_url_only_python_when_run_then_pairs_parsed(self):
        # arrange
        config = _config(use="python", url=[f"{self.base}/a"])
        # act / assert
        self.assertEqual([p.version for p in self._run(config)], ["b1", "b2"])

    def test_given_url_only_js_when_run_then_pairs_parsed(self):
        # arrange
        config = _config(use="js", url=[f"{self.base}/a"])
        # act / assert
        self.assertEqual([p.version for p in self._run(config)], ["b1", "b2"])

    def test_given_builtin_program_placeholder_when_run_then_resolved(self):
        # arrange: {program} resolves to "testprog"; route /testprog serves PAIRS_A
        config = _config(use="bash", url=[f"{self.base}/{{program}}"])
        # act / assert
        self.assertEqual([p.version for p in self._run(config)], ["b1", "b2"])

    # --- url + after --------------------------------------------------------

    def test_given_python_after_when_run_then_transforms_pairs(self):
        # arrange
        after = [
            "import os, sys",
            "for i in range(1, int(os.environ['RESULT_COUNT']) + 1):",
            "    sys.stdout.write(open(os.environ[f'RESULT_FILE_{i}']).read())",
        ]
        config = _config(use="python", url=[f"{self.base}/a"], after=after)
        # act
        pairs = self._run(config)
        # assert
        self.assertEqual([p.version for p in pairs], ["b1", "b2"])

    def test_given_bash_after_when_run_then_transforms_pairs(self):
        # arrange
        after = [
            'for i in $(seq 1 "$RESULT_COUNT"); do',
            '  name="RESULT_FILE_$i"',
            '  cat "${!name}"',
            "done",
        ]
        config = _config(use="bash", url=[f"{self.base}/a"], after=after)
        # act / assert
        self.assertEqual([p.version for p in self._run(config)], ["b1", "b2"])

    def test_given_js_after_when_run_then_transforms_pairs(self):
        # arrange
        after = [
            "for (let i = 1; i <= Number(process.env.RESULT_COUNT); i++) {",
            '  process.stdout.write(require("fs").readFileSync(',
            '    process.env["RESULT_FILE_" + i]));',
            "}",
        ]
        config = _config(use="js", url=[f"{self.base}/a"], after=after)
        # act / assert
        self.assertEqual([p.version for p in self._run(config)], ["b1", "b2"])

    def test_given_before_var_when_run_then_url_template_resolved(self):
        # arrange: python before defines REPO; url templates {REPO}
        config = _config(
            use="python",
            before=["REPO = 'ggml-org/llama.cpp'"],
            url=[f"{self.base}/{{REPO}}/releases"],
        )
        # act
        pairs = self._run(config)
        # assert: fetched the resolved path
        self.assertEqual([p.version for p in pairs], ["b1", "b2"])

    def test_given_bash_before_var_when_run_then_url_template_resolved(self):
        # arrange
        config = _config(
            use="bash",
            before=["export REPO=ggml-org/llama.cpp"],
            url=[f"{self.base}/{{REPO}}/releases"],
        )
        # act / assert
        self.assertEqual([p.version for p in self._run(config)], ["b1", "b2"])

    def test_given_js_before_var_when_run_then_url_template_resolved(self):
        # arrange
        config = _config(
            use="js",
            before=["const REPO = 'ggml-org/llama.cpp';"],
            url=[f"{self.base}/{{REPO}}/releases"],
        )
        # act / assert
        self.assertEqual([p.version for p in self._run(config)], ["b1", "b2"])

    def test_given_variables_map_when_run_then_url_template_resolved(self):
        # arrange
        config = _config(
            use="bash",
            url=[f"{self.base}/{{REPO}}/releases"],
            variables={"REPO": "ggml-org/llama.cpp"},
        )
        # act / assert
        self.assertEqual([p.version for p in self._run(config)], ["b1", "b2"])

    def test_given_root_variables_when_run_then_url_template_resolved(self):
        # arrange: root-level 'variables' — the schema-legal placement
        config = {
            "program": "testprog",
            "versions": {"use": "bash", "url": [f"{self.base}/{{REPO}}/releases"]},
            "variables": {"REPO": "ggml-org/llama.cpp"},
        }
        # act / assert
        self.assertEqual([p.version for p in self._run(config)], ["b1", "b2"])

    def test_given_multi_url_when_run_then_result_file_numbering_separated(self):
        # arrange: after writes a marker per RESULT_FILE_i
        after = [
            "import os, sys",
            "for i in range(1, int(os.environ['RESULT_COUNT']) + 1):",
            "    body = open(os.environ[f'RESULT_FILE_{i}']).read()",
            "    for line in body.splitlines():",
            "        pair = json.loads(line)",
            "        pair['url'] = f\"source{i}:\" + pair['url']",
            "        print(json.dumps(pair))",
        ]
        # note: 'json' must be imported by the after code itself
        after.insert(0, "import json")
        config = _config(use="python", url=[f"{self.base}/a", f"{self.base}/b"], after=after)
        # act
        pairs = self._run(config)
        # assert: first source (b1, b2) wins over second source's b2
        self.assertEqual([p.version for p in pairs], ["b1", "b2", "b3"])
        self.assertEqual(pairs[0].url, "source1:https://example.com/b1.tar.gz")
        self.assertEqual(pairs[1].url, "source1:https://example.com/b2.tar.gz")
        self.assertEqual(pairs[2].url, "source2:https://example.com/b3.tar.gz")

    # --- after-only ---------------------------------------------------------

    def test_given_after_only_when_run_then_transform_without_urls(self):
        # arrange
        after = [
            "import os, sys",
            "assert os.environ['RESULT_COUNT'] == '0'",
            "print('{\"version\": \"v1\", \"url\": \"u1\"}')",
        ]
        config = _config(use="python", after=after)
        # act
        pairs = self._run(config)
        # assert
        self.assertEqual(pairs[0].version, "v1")

    # --- failure modes ------------------------------------------------------

    def test_given_bare_string_url_when_run_then_error(self):
        # arrange
        config = _config(use="bash", url=f"{self.base}/a")
        # act / assert
        with self.assertRaises(SsvdError):
            self._run(config)

    def test_given_no_url_no_after_when_run_then_error(self):
        # arrange
        config = _config(use="bash", before=["export X=1"])
        # act / assert
        with self.assertRaises(SsvdError):
            self._run(config)

    def test_given_no_versions_step_when_run_then_error(self):
        # arrange
        config = {"program": "testprog"}
        # act / assert
        with self.assertRaises(SsvdError):
            self._run(config)

    def test_given_unknown_use_when_run_then_error(self):
        # arrange
        config = _config(use="ruby", url=[f"{self.base}/a"])
        # act / assert
        with self.assertRaises(SsvdError):
            self._run(config)

    def test_given_fetch_failure_when_run_then_error(self):
        # arrange
        config = _config(use="bash", url=[f"{self.base}/missing"])
        # act / assert
        with self.assertRaises(SsvdError):
            self._run(config)

    def test_given_unresolved_placeholder_when_run_then_error(self):
        # arrange
        config = _config(use="bash", url=["http://{NOWHERE}/x"])
        # act / assert
        with self.assertRaises(SsvdError):
            self._run(config)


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