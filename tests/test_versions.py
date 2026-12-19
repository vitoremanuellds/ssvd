"""End-to-end tests for ssvd.versions over a local http fixture."""

import http.server
import json
import threading
import unittest
from io import StringIO

from ssvd.console import Console
from ssvd.errors import SsvdError
from ssvd.versions import run_versions_step

ROUTES: dict[str, bytes] = {}


def _jsonl(pairs: list[dict]) -> bytes:
    return ("\n".join(json.dumps(p) for p in pairs) + "\n").encode()


PAIRS_A = [
    {"version": "b1", "url": "https://example.com/b1.tar.gz", "sha256": "a" * 64},
    {"version": "b2", "url": "https://example.com/b2.tar.gz"},
]
PAIRS_B = [
    {"version": "b2", "url": "https://other.example.com/b2.tar.gz"},
    {"version": "b3", "url": "https://example.com/b3.tar.gz"},
]


class _Handler(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        body = ROUTES.get(self.path)
        if body is None:
            self.send_error(404)
            return
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


def _config(**versions) -> dict:
    return {"program": "testprog", "versions": versions}


class VersionsStepTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        ROUTES.clear()
        ROUTES["/a"] = _jsonl(PAIRS_A)
        ROUTES["/b"] = _jsonl(PAIRS_B)
        ROUTES["/ggml-org/llama.cpp/releases"] = _jsonl(PAIRS_A)
        ROUTES["/testprog"] = _jsonl(PAIRS_A)
        cls.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
        cls.base = f"http://127.0.0.1:{cls.server.server_address[1]}"
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()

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


if __name__ == "__main__":
    unittest.main()