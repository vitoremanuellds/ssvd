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

from ssvd import cache, commands, registry
from ssvd.console import Console
from ssvd.errors import SsvdError
from ssvd.pairs import Pair

ROUTES: dict[str, bytes] = {}

PAIRS = [
    {"version": "b1", "url": "https://example.com/b1.tar.gz"},
    {"version": "b2", "url": "https://example.com/b2.tar.gz"},
]

PAIRS_RICH = [
    {
        "version": "v1.9",
        "url": "https://example.com/v1.9.tar.gz",
        "date": "2026-01-01",
        "tags": ["stable"],
    },
    {
        "version": "v1.10",
        "url": "https://example.com/v1.10.tar.gz",
        "date": "2026-01-02",
        "tags": ["rc", "nightly"],
    },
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
        ROUTES["/rich"] = _jsonl(PAIRS_RICH)
        ROUTES["/empty"] = b""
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


    def test_given_registered_when_smoke_tested_then_versions_cache_seeded(self):
        # arrange
        config = self._url_config()
        # act
        code = self._register(config)
        # assert: list --cached works immediately after registering
        self.assertEqual(code, 0)
        self.assertEqual(
            [p.version for p in cache.load_versions("testprog")], ["b1", "b2"]
        )


class ListTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        ROUTES.clear()
        ROUTES["/a"] = _jsonl(PAIRS)
        ROUTES["/rich"] = _jsonl(PAIRS_RICH)
        ROUTES["/empty"] = b""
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
        self.tmp = tempfile.mkdtemp(prefix="ssvd-list-")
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

    def _register(self, program: str = "testprog", **top) -> dict:
        config = {
            "program": program,
            "versions": {"url": [f"{self.base}/a"]},
            **top,
        }
        registry.save_config(config)
        return config

    def _list(self, program: str | None = "testprog", page_size=None) -> int:
        args = Namespace(program=program, page_size=page_size, cached=False)
        return commands.list_versions(self.console, args)

    def _list_cached(self, program: str | None = "testprog", page_size=None) -> int:
        args = Namespace(program=program, page_size=page_size, cached=True)
        return commands.list_versions(self.console, args)

    # --- list <program> -----------------------------------------------------

    def test_given_registered_program_when_listed_then_newest_first_numbered(self):
        # arrange
        self._register()
        # act
        code = self._list()
        # assert: non-TTY console prints everything; natural order b2 > b1
        self.assertEqual(code, 0)
        self.assertEqual(self.console.stdout.getvalue(), "1. b2\n2. b1\n")

    def test_given_version_in_dest_when_listed_then_checkmark(self):
        # arrange
        self._register()
        (Path(self.tmp) / "programs" / "testprog" / "b1").mkdir(parents=True)
        # act
        self._list()
        # assert
        self.assertEqual(self.console.stdout.getvalue(), "1. b2\n2. b1  ✓\n")

    def test_given_custom_dest_when_listed_then_checkmark_uses_config_dest(self):
        # arrange
        custom = Path(self.tmp) / "mydest"
        self._register(dest=str(custom))
        (custom / "b2").mkdir(parents=True)
        # act
        self._list()
        # assert
        self.assertEqual(self.console.stdout.getvalue(), "1. b2  ✓\n2. b1\n")

    def test_given_date_and_tags_when_listed_then_shown_in_line(self):
        # arrange
        registry.save_config(
            {"program": "testprog", "versions": {"url": [f"{self.base}/rich"]}}
        )
        # act
        self._list()
        # assert: v1.10 > v1.9 naturally; date and tags rendered
        self.assertEqual(
            self.console.stdout.getvalue(),
            "1. v1.10  2026-01-02  rc,nightly\n2. v1.9  2026-01-01  stable\n",
        )

    def test_given_empty_pair_stream_when_listed_then_nothing_printed(self):
        # arrange
        registry.save_config(
            {"program": "testprog", "versions": {"url": [f"{self.base}/empty"]}}
        )
        # act
        code = self._list()
        # assert
        self.assertEqual(code, 0)
        self.assertEqual(self.console.stdout.getvalue(), "")

    def test_given_unregistered_program_when_listed_then_error(self):
        # arrange / act / assert
        with self.assertRaises(SsvdError) as ctx:
            self._list(program="ghost")
        self.assertIn("not registered", str(ctx.exception))

    def test_given_dead_source_when_listed_then_error_and_nothing_printed(self):
        # arrange
        registry.save_config(
            {"program": "testprog", "versions": {"url": [f"{self.base}/missing"]}}
        )
        # act / assert
        with self.assertRaises(SsvdError):
            self._list()
        self.assertEqual(self.console.stdout.getvalue(), "")

    # --- list (no program) ---------------------------------------------------

    def test_given_no_program_when_listed_then_dest_based_one_liners(self):
        # arrange: two programs; testprog has one version dir (b1), other none
        self._register("testprog")
        registry.save_config(
            {"program": "otherprog", "versions": {"url": ["https://x/y"]}}
        )
        (Path(self.tmp) / "programs" / "testprog" / "b1").mkdir(parents=True)
        # act
        code = self._list(program=None)
        # assert
        self.assertEqual(code, 0)
        out = self.console.stdout.getvalue()
        self.assertIn("1. otherprog  0  -\n", out)
        self.assertIn("2. testprog  1  b1\n", out)

    def test_given_no_programs_when_listed_without_program_then_nothing(self):
        # arrange / act
        code = self._list(program=None)
        # assert
        self.assertEqual(code, 0)
        self.assertEqual(self.console.stdout.getvalue(), "")

    def test_given_no_program_when_listed_then_no_network(self):
        # arrange: program points at a dead url; no-arg mode must not fetch it
        registry.save_config(
            {"program": "testprog", "versions": {"url": [f"{self.base}/missing"]}}
        )
        # act
        code = self._list(program=None)
        # assert
        self.assertEqual(code, 0)
        self.assertIn("testprog  0  -", self.console.stdout.getvalue())

    # --- versions cache: --cached and refresh ----------------------------------

    def test_given_registered_program_when_listed_then_versions_cache_written(self):
        # arrange
        self._register()
        # act
        self._list()
        # assert
        cached = cache.load_versions("testprog")
        self.assertEqual([p.version for p in cached], ["b1", "b2"])

    def test_given_stale_cache_when_listed_again_then_cache_refreshed(self):
        # arrange: cache corrupted behind the tool's back
        self._register()
        self._list()
        cache.versions_path("testprog").write_text("corrupt\n", encoding="utf-8")
        # act
        self._list()
        # assert: the successful run overwrote the corrupt file
        self.assertEqual(
            [p.version for p in cache.load_versions("testprog")], ["b1", "b2"]
        )

    def test_given_cached_stream_when_source_dies_then_plain_list_fails_cache_survives(self):
        # arrange: cached from a live run, then the config points at a 404
        self._register()
        self._list()
        registry.save_config(
            {"program": "testprog", "versions": {"url": [f"{self.base}/missing"]}}
        )
        # act: plain list fails against the dead source
        with self.assertRaises(SsvdError):
            self._list()
        # assert: cache untouched, and --cached still serves it
        self.assertEqual(
            [p.version for p in cache.load_versions("testprog")], ["b1", "b2"]
        )
        code = self._list_cached()
        self.assertEqual(code, 0)
        self.assertIn("1. b2", self.console.stdout.getvalue())

    def test_given_cached_stream_when_listed_cached_then_age_line_and_rows(self):
        # arrange
        self._register()
        self._list()
        self.console.stdout.truncate(0)
        self.console.stdout.seek(0)
        # act
        code = self._list_cached()
        # assert: no versions step ran; age line first, then the usual rows
        self.assertEqual(code, 0)
        self.assertEqual(
            self.console.stdout.getvalue(),
            "cached a few seconds ago\n1. b2\n2. b1\n",
        )

    def test_given_dead_source_when_listed_cached_then_served_without_network(self):
        # arrange: config points at a 404; cache seeded directly (no live run)
        registry.save_config(
            {"program": "testprog", "versions": {"url": [f"{self.base}/missing"]}}
        )
        cache.save_versions(
            "testprog",
            [
                Pair(version="b1", url="https://example.com/b1"),
                Pair(version="b2", url="https://example.com/b2"),
            ],
        )
        # act
        code = self._list_cached()
        # assert
        self.assertEqual(code, 0)
        self.assertEqual(
            self.console.stdout.getvalue(),
            "cached a few seconds ago\n1. b2\n2. b1\n",
        )

    def test_given_version_in_dest_when_listed_cached_then_checkmark(self):
        # arrange
        self._register()
        self._list()
        (Path(self.tmp) / "programs" / "testprog" / "b1").mkdir(parents=True)
        # act
        self._list_cached()
        # assert: ✓ is a local dest check, works identically from cache
        self.assertIn("2. b1  ✓", self.console.stdout.getvalue())

    def test_given_no_cache_when_listed_cached_then_error_with_advice(self):
        # arrange
        self._register()
        # act / assert
        with self.assertRaises(SsvdError) as ctx:
            self._list_cached()
        message = str(ctx.exception)
        self.assertIn("no cached versions for testprog", message)
        self.assertIn("run ssvd list testprog first", message)

    def test_given_malformed_cache_when_listed_cached_then_error(self):
        # arrange
        self._register()
        cache.save_versions("testprog", [Pair(version="b1", url="u")])
        cache.versions_path("testprog").write_text("{not jsonl\n", encoding="utf-8")
        # act / assert
        with self.assertRaises(SsvdError):
            self._list_cached()

    def test_given_unregistered_program_when_listed_cached_then_error(self):
        # arrange / act / assert
        with self.assertRaises(SsvdError) as ctx:
            self._list_cached(program="ghost")
        self.assertIn("not registered", str(ctx.exception))

    def test_given_no_program_when_listed_cached_then_flag_ignored_dest_based(self):
        # arrange
        self._register()
        # act
        code = self._list_cached(program=None)
        # assert: dest-based one-liners, no age line, cache not involved
        self.assertEqual(code, 0)
        self.assertEqual(self.console.stdout.getvalue(), "1. testprog  0  -\n")

    def test_given_cache_write_failure_when_listed_then_warning_and_rows_printed(self):
        # arrange
        self._register()
        original = cache.save_versions

        def boom(program, pairs):
            raise OSError("disk full")

        cache.save_versions = boom
        try:
            # act
            code = self._list()
        finally:
            cache.save_versions = original
        # assert: the listing succeeded; only the cache write warned
        self.assertEqual(code, 0)
        self.assertEqual(self.console.stdout.getvalue(), "1. b2\n2. b1\n")
        self.assertIn(
            "warning: could not cache versions for 'testprog'",
            self.console.stderr.getvalue(),
        )

    # --- page size / cli integration ------------------------------------------

    def test_given_negative_page_size_when_run_through_cli_then_exit_2(self):
        # arrange
        self._register()
        # act / assert: argparse rejects it as a usage error
        from ssvd import cli

        with self.assertRaises(SystemExit) as ctx:
            cli.main(["list", "testprog", "--page-size", "-1"], console=self.console)
        self.assertEqual(ctx.exception.code, 2)

    def test_given_list_argv_when_run_through_cli_then_exit_0(self):
        # arrange
        self._register()
        from ssvd import cli
        # act
        code = cli.main(["list", "testprog", "--page-size", "0"], console=self.console)
        # assert
        self.assertEqual(code, 0)
        self.assertEqual(self.console.stdout.getvalue(), "1. b2\n2. b1\n")

    def test_given_list_cached_argv_when_run_through_cli_then_exit_0(self):
        # arrange
        self._register()
        self._list()
        self.console.stdout.truncate(0)
        self.console.stdout.seek(0)
        from ssvd import cli
        # act
        code = cli.main(["list", "--cached", "testprog"], console=self.console)
        # assert
        self.assertEqual(code, 0)
        self.assertTrue(self.console.stdout.getvalue().startswith("cached "))


class FetchCommandTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        ROUTES.clear()
        cls.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
        cls.base = f"http://127.0.0.1:{cls.server.server_address[1]}"
        cls.blob = b"fetch-payload" * 32
        ROUTES["/f/b1"] = cls.blob
        ROUTES["/f/b2"] = cls.blob
        ROUTES["/f/a"] = _jsonl(
            [
                {"version": "b1", "url": f"{cls.base}/f/b1"},
                {"version": "b2", "url": f"{cls.base}/f/b2"},
            ]
        )
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()

    def setUp(self):
        self._prev = os.environ.get("SSVD_HOME")
        self.tmp = tempfile.mkdtemp(prefix="ssvd-fetchcmd-")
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

    def _register(self, program: str = "testprog") -> None:
        registry.save_config(
            {"program": program, "versions": {"url": [f"{self.base}/f/a"]}}
        )

    # --- cli integration ------------------------------------------------------

    def test_given_fetch_argv_when_run_through_cli_then_exit_0_and_line_printed(self):
        # arrange
        self._register()
        from ssvd import cli
        # act
        code = cli.main(["fetch", "testprog", "b1"], console=self.console)
        # assert
        self.assertEqual(code, 0)
        self.assertEqual(self.console.stdout.getvalue(), "fetched b1\n")
        dest = Path(self.tmp) / "programs" / "testprog"
        self.assertEqual((dest / "b1" / "b1.part").read_bytes(), self.blob)

    def test_given_unregistered_program_when_fetched_through_cli_then_exit_1(self):
        # arrange
        from ssvd import cli
        # act
        code = cli.main(["fetch", "ghost"], console=self.console)
        # assert
        self.assertEqual(code, 1)
        self.assertIn("not registered", self.console.stderr.getvalue())

    # --- listing never shows .parts -------------------------------------------

    def test_given_fetched_version_when_listed_then_parts_not_shown(self):
        # arrange
        self._register()
        from ssvd import cli
        cli.main(["fetch", "testprog", "b1"], console=self.console)
        # act: a fresh console so the fetch line does not accumulate
        self.console = Console(
            stdin=StringIO(), stdout=StringIO(), stderr=StringIO()
        )
        code = cli.main(["list", "testprog", "--page-size", "0"], console=self.console)
        # assert: .parts exists in dest but is not a version
        self.assertEqual(code, 0)
        self.assertTrue((Path(self.tmp) / "programs" / "testprog" / ".parts").is_dir())
        self.assertEqual(self.console.stdout.getvalue(), "1. b2\n2. b1  ✓\n")

    def test_given_fetched_version_when_listed_without_program_then_count_excludes_parts(self):
        # arrange
        self._register()
        from ssvd import cli
        cli.main(["fetch", "testprog", "b1"], console=self.console)
        # act
        code = cli.main(["list"], console=self.console)
        # assert
        self.assertEqual(code, 0)
        self.assertIn("testprog  1  b1", self.console.stdout.getvalue())


class UnregisterTests(unittest.TestCase):
    def setUp(self):
        self._prev = os.environ.get("SSVD_HOME")
        self.tmp = tempfile.mkdtemp(prefix="ssvd-unreg-")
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

    def _register(self, program: str = "testprog", **top) -> dict:
        config = {"program": program, "versions": {"url": ["https://x/y"]}, **top}
        registry.save_config(config)
        return config

    def _unregister(self, program: str = "testprog", purge: bool = False) -> int:
        args = Namespace(program=program, purge=purge)
        return commands.unregister(self.console, args)

    def test_given_registered_program_when_unregistered_then_config_gone_and_reported(self):
        # arrange
        self._register()
        # act
        code = self._unregister()
        # assert
        self.assertEqual(code, 0)
        self.assertEqual(self.console.stdout.getvalue(), "unregistered testprog\n")
        self.assertFalse((Path(self.tmp) / "configs" / "testprog.json").exists())
        self.assertEqual(registry.list_programs(), [])

    def test_given_registered_program_when_unregistered_then_dest_untouched(self):
        # arrange
        self._register()
        dest = Path(self.tmp) / "programs" / "testprog"
        (dest / "b1").mkdir(parents=True)
        # act
        self._unregister()
        # assert: downloads are the user's — only --purge removes them
        self.assertTrue((dest / "b1").is_dir())

    def test_given_cached_digests_when_unregistered_then_program_cache_removed(self):
        # arrange
        self._register()
        cache.save_digest(
            "testprog",
            "b1",
            {"version": "b1", "sha256": "ab" * 32, "archive": "b1.part", "url": "u"},
        )
        # act
        self._unregister()
        # assert
        self.assertFalse((Path(self.tmp) / "cache" / "testprog").exists())

    def test_given_purge_when_dest_present_then_dest_deleted_and_reported(self):
        # arrange
        self._register()
        dest = Path(self.tmp) / "programs" / "testprog"
        (dest / "b1").mkdir(parents=True)
        # act
        code = self._unregister(purge=True)
        # assert
        self.assertEqual(code, 0)
        self.assertEqual(
            self.console.stdout.getvalue(), f"unregistered testprog\npurged {dest}\n"
        )
        self.assertFalse(dest.exists())

    def test_given_purge_when_dest_absent_then_no_error_and_only_config_reported(self):
        # arrange
        self._register()
        # act
        code = self._unregister(purge=True)
        # assert
        self.assertEqual(code, 0)
        self.assertEqual(self.console.stdout.getvalue(), "unregistered testprog\n")

    def test_given_custom_dest_when_purged_then_config_dest_deleted(self):
        # arrange
        custom = Path(self.tmp) / "mydest"
        self._register(dest=str(custom))
        (custom / "b1").mkdir(parents=True)
        # act
        self._unregister(purge=True)
        # assert
        self.assertFalse(custom.exists())

    def test_given_unregistered_program_when_unregistered_then_error_and_nothing_printed(self):
        # arrange / act / assert
        with self.assertRaises(SsvdError) as ctx:
            self._unregister(program="ghost")
        self.assertIn("not registered", str(ctx.exception))
        self.assertEqual(self.console.stdout.getvalue(), "")

    def test_given_unregister_argv_when_run_through_cli_then_exit_0(self):
        # arrange
        self._register()
        from ssvd import cli
        # act
        code = cli.main(["unregister", "testprog"], console=self.console)
        # assert
        self.assertEqual(code, 0)
        self.assertEqual(registry.list_programs(), [])


class CurrentTests(unittest.TestCase):
    def setUp(self):
        self._prev = os.environ.get("SSVD_HOME")
        self.tmp = tempfile.mkdtemp(prefix="ssvd-current-")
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

    def _register(self, program: str = "testprog", **top) -> dict:
        config = {"program": program, "versions": {"url": ["https://x/y"]}, **top}
        registry.save_config(config)
        return config

    def _current(self, program: str = "testprog") -> int:
        return commands.current(self.console, Namespace(program=program))

    def test_given_version_dirs_when_current_then_newest_first_one_per_line(self):
        # arrange
        self._register()
        dest = Path(self.tmp) / "programs" / "testprog"
        for name in ("b1", "b2", "b10"):
            (dest / name).mkdir(parents=True)
        # act
        code = self._current()
        # assert: natural order — b10 > b2 > b1 (same ordering as list indexes)
        self.assertEqual(code, 0)
        self.assertEqual(self.console.stdout.getvalue(), "b10\nb2\nb1\n")

    def test_given_dot_entries_when_current_then_skipped(self):
        # arrange
        self._register()
        dest = Path(self.tmp) / "programs" / "testprog"
        (dest / "b1").mkdir(parents=True)
        (dest / ".parts").mkdir()
        # act
        self._current()
        # assert
        self.assertEqual(self.console.stdout.getvalue(), "b1\n")

    def test_given_plain_files_when_current_then_dirs_only(self):
        # arrange
        self._register()
        dest = Path(self.tmp) / "programs" / "testprog"
        dest.mkdir(parents=True)
        (dest / "notes.txt").write_text("x")
        (dest / "b1").mkdir()
        # act
        self._current()
        # assert
        self.assertEqual(self.console.stdout.getvalue(), "b1\n")

    def test_given_missing_dest_when_current_then_nothing_printed_exit_0(self):
        # arrange: registered, but dest never created
        self._register()
        # act
        code = self._current()
        # assert
        self.assertEqual(code, 0)
        self.assertEqual(self.console.stdout.getvalue(), "")

    def test_given_custom_dest_when_current_then_config_dest_listed(self):
        # arrange
        custom = Path(self.tmp) / "mydest"
        self._register(dest=str(custom))
        (custom / "b2").mkdir(parents=True)
        # act
        self._current()
        # assert
        self.assertEqual(self.console.stdout.getvalue(), "b2\n")

    def test_given_unregistered_program_when_current_then_error(self):
        # arrange / act / assert
        with self.assertRaises(SsvdError) as ctx:
            self._current(program="ghost")
        self.assertIn("not registered", str(ctx.exception))

    def test_given_current_argv_when_run_through_cli_then_exit_0(self):
        # arrange
        self._register()
        (Path(self.tmp) / "programs" / "testprog" / "b1").mkdir(parents=True)
        from ssvd import cli
        # act
        code = cli.main(["current", "testprog"], console=self.console)
        # assert
        self.assertEqual(code, 0)
        self.assertEqual(self.console.stdout.getvalue(), "b1\n")


if __name__ == "__main__":
    unittest.main()