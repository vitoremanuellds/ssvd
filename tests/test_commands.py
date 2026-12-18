"""Tests for ssvd.commands — the register handler."""

import http.server
import json
import os
import shutil
import tempfile
import threading
import unittest
from argparse import Namespace
from io import StringIO
from pathlib import Path

from ssvd import commands, registry
from ssvd.console import Console
from ssvd.errors import SsvdError

ROUTES: dict[str, bytes] = {}

PAIRS = [
    {"version": "b1", "url": "https://example.com/b1.tar.gz"},
    {"version": "b2", "url": "https://example.com/b2.tar.gz"},
]


def _jsonl(pairs: list[dict]) -> bytes:
    return ("\n".join(json.dumps(p) for p in pairs) + "\n").encode()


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


class RegisterTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        ROUTES.clear()
        ROUTES["/a"] = _jsonl(PAIRS)
        cls.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
        cls.base = f"http://127.0.0.1:{cls.server.server_address[1]}"
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()

    def setUp(self):
        self._prev = os.environ.get("SSVD_HOME")
        self.tmp = tempfile.mkdtemp(prefix="ssvd-commands-")
        os.environ["SSVD_HOME"] = self.tmp
        self.console = Console(
            stdin=StringIO(), stdout=StringIO(), stderr=StringIO()
        )

    def tearDown(self):
        if self._prev is None:
            os.environ.pop("SSVD_HOME", None)
        else:
            os.environ["SSVD_HOME"] = self._prev
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _write_config(self, config: dict) -> str:
        path = Path(self.tmp) / "cfg.json"
        path.write_text(json.dumps(config))
        return str(path)

    def _register(self, config: dict, program: str | None = None) -> int:
        args = Namespace(program=program, config=self._write_config(config))
        return commands.register(self.console, args)

    def _url_config(self, **extra) -> dict:
        config = {"program": "testprog", "versions": {"url": [f"{self.base}/a"]}}
        config.update(extra)
        return config

    # --- success path -------------------------------------------------------

    def test_given_valid_config_file_when_registered_then_stored_and_count_printed(self):
        # arrange
        config = self._url_config()
        # act
        code = self._register(config)
        # assert
        self.assertEqual(code, 0)
        self.assertEqual(self.console.stdout.getvalue(), "found 2 versions\n")
        self.assertEqual(registry.load_config("testprog"), config)
        self.assertTrue((Path(self.tmp) / "configs" / "testprog.json").is_file())

    def test_given_no_program_argument_when_registered_then_config_field_used(self):
        # arrange
        config = self._url_config()
        # act
        self._register(config, program=None)
        # assert
        self.assertIn("testprog", registry.list_programs())

    def test_given_cli_program_argument_when_registered_then_field_rewritten(self):
        # arrange
        config = self._url_config()
        # act
        code = self._register(config, program="renamed")
        # assert
        self.assertEqual(code, 0)
        stored = registry.load_config("renamed")
        self.assertEqual(stored["program"], "renamed")
        self.assertFalse((Path(self.tmp) / "configs" / "testprog.json").exists())

    # --- refusals -----------------------------------------------------------

    def test_given_no_program_anywhere_when_registered_then_error(self):
        # arrange
        config = self._url_config()
        del config["program"]
        # act / assert
        with self.assertRaises(SsvdError):
            self._register(config, program=None)

    def test_given_already_registered_when_registered_again_then_error_and_unchanged(self):
        # arrange
        registry.save_config(self._url_config())
        config = self._url_config(dest="~/elsewhere")
        # act / assert
        with self.assertRaises(SsvdError) as ctx:
            self._register(config)
        self.assertIn("already registered", str(ctx.exception))
        self.assertNotIn("dest", registry.load_config("testprog"))

    def test_given_missing_config_file_when_registered_then_error(self):
        # arrange / act / assert
        with self.assertRaises(SsvdError) as ctx:
            commands.register(
                self.console, Namespace(program=None, config=str(Path(self.tmp) / "nope.json"))
            )
        self.assertIn("not found", str(ctx.exception))

    def test_given_malformed_json_config_when_registered_then_error(self):
        # arrange
        path = Path(self.tmp) / "cfg.json"
        path.write_text("{not json")
        # act / assert
        with self.assertRaises(SsvdError):
            commands.register(self.console, Namespace(program=None, config=str(path)))

    def test_given_config_not_object_when_registered_then_error(self):
        # arrange
        path = Path(self.tmp) / "cfg.json"
        path.write_text("[]")
        # act / assert
        with self.assertRaises(SsvdError):
            commands.register(self.console, Namespace(program=None, config=str(path)))

    def test_given_invalid_schema_when_registered_then_error_and_nothing_stored(self):
        # arrange
        config = self._url_config()
        config["versions"]["use"] = "ruby"
        # act / assert
        with self.assertRaises(SsvdError):
            self._register(config)
        self.assertEqual(registry.list_programs(), [])

    def test_given_broken_source_when_registered_then_error_and_nothing_stored(self):
        # arrange: url points at a 404
        config = {
            "program": "testprog",
            "versions": {"url": [f"{self.base}/missing"]},
        }
        # act / assert
        with self.assertRaises(SsvdError):
            self._register(config)
        self.assertEqual(registry.list_programs(), [])

    def test_given_root_hooks_in_config_when_registered_then_hooks_not_executed(self):
        # arrange: a root 'before' hook would create a marker file if it ran
        marker = Path(self.tmp) / "hook-ran"
        config = self._url_config(before=[f"touch {marker}"])
        # act
        self._register(config)
        # assert
        self.assertFalse(marker.exists())
        self.assertEqual(self.console.stdout.getvalue(), "found 2 versions\n")

    # --- integration through cli -------------------------------------------

    def test_given_register_argv_when_run_through_cli_then_exit_0(self):
        # arrange
        from ssvd import cli

        config_path = self._write_config(self._url_config())
        # act
        code = cli.main(["register", config_path], console=self.console)
        # assert
        self.assertEqual(code, 0)
        self.assertEqual(self.console.stdout.getvalue(), "found 2 versions\n")


if __name__ == "__main__":
    unittest.main()