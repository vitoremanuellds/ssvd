"""Tests for ssvd.glue — versions-step script assembly."""

import unittest

from ssvd.errors import SsvdError
from ssvd.glue import RESULT_LIMIT, assemble

class AssembleTests(unittest.TestCase):
    def test_given_unknown_use_when_assembled_then_error(self):
        # arrange / act / assert
        with self.assertRaises(SsvdError):
            assemble("ruby", [], None)

    def test_given_python_use_when_assembled_then_all_three_parts_present(self):
        # arrange / act
        script = assemble("python", ["MARKER_BEFORE = 1"], ["MARKER_AFTER = 2"])
        # assert
        self.assertIn("MARKER_BEFORE = 1", script)
        self.assertIn("MARKER_AFTER = 2", script)
        self.assertIn("_svd_fetch", script)
        self.assertLess(script.index("MARKER_BEFORE"), script.index("_svd_fetch"))
        self.assertLess(script.index("_svd_fetch"), script.index("MARKER_AFTER"))

    def test_given_bash_use_when_assembled_then_all_three_parts_present(self):
        # arrange / act
        script = assemble("bash", ["MARKER_BEFORE=1"], ["MARKER_AFTER"])
        # assert
        self.assertIn("MARKER_BEFORE=1", script)
        self.assertIn("MARKER_AFTER", script)
        self.assertIn("_svd_fetch", script)

    def test_given_js_use_when_assembled_then_all_three_parts_present(self):
        # arrange / act
        script = assemble("js", ["MARKER_BEFORE();"], ["MARKER_AFTER();"])
        # assert
        self.assertIn("MARKER_BEFORE();", script)
        self.assertIn("MARKER_AFTER();", script)
        self.assertIn("_svd_fetch", script)

    def test_given_bash_use_when_assembled_then_fetch_chain_curl_wget_python3(self):
        # arrange / act
        script = assemble("bash", [], None)
        # assert
        self.assertIn("command -v curl", script)
        self.assertIn("command -v wget", script)
        self.assertIn("urllib.request", script)

    def test_given_bash_use_when_assembled_then_indirect_name_lookup(self):
        # arrange / act
        script = assemble("bash", [], None)
        # assert
        self.assertIn("${!_name+x}", script)

    def test_given_python_use_when_assembled_then_globals_lookup(self):
        # arrange / act
        script = assemble("python", [], None)
        # assert
        self.assertIn("globals()", script)

    def test_given_js_use_when_assembled_then_direct_eval_lookup(self):
        # arrange / act
        script = assemble("js", [], None)
        # assert
        self.assertIn("eval(name)", script)

    def test_given_any_use_when_assembled_then_result_files_and_count(self):
        # arrange / act / assert
        for use in ("bash", "python", "js"):
            with self.subTest(use=use):
                script = assemble(use, [], ["transform()"])
                self.assertIn("RESULT_COUNT", script)
                self.assertIn("result_", script)

    def test_given_any_use_when_assembled_then_result_size_guard(self):
        # arrange / act / assert
        for use in ("bash", "python", "js"):
            with self.subTest(use=use):
                script = assemble(use, [], ["transform()"])
                self.assertIn(str(RESULT_LIMIT), script)
                self.assertIn("RESULT omitted", script)

    def test_given_url_only_when_assembled_then_prints_bodies(self):
        # arrange / act / assert
        markers = {
            "bash": 'cat "$_svd_f"',
            "python": "for _svd_path in _svd_paths:",
            "js": "process.stdout.write(body.toString",
        }
        for use, marker in markers.items():
            with self.subTest(use=use):
                script = assemble(use, [], None)
                self.assertIn(marker, script)

    def test_given_transform_mode_when_assembled_then_no_url_only_tail(self):
        # arrange / act / assert
        markers = {
            "bash": "exit 0",
            "python": "raise SystemExit(0)",
            "js": "process.stdout.write(body.toString",
        }
        for use, marker in markers.items():
            with self.subTest(use=use):
                script = assemble(use, [], ["do_transform()"])
                self.assertNotIn(marker, script)

    def test_given_empty_before_when_assembled_then_no_empty_noise(self):
        # arrange / act
        script = assemble("python", [], ["x = 1"])
        # assert
        self.assertIn("x = 1", script)
        self.assertIn("_svd_fetch", script)


if __name__ == "__main__":
    unittest.main()