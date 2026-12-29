"""Tests for ssvd.fetch — selection, download, verify (step 1), hooks, finalize."""

import hashlib
import http.server
import threading
import unittest
from io import StringIO
from pathlib import Path
from unittest import mock

from ssvd import cache, fetch
from ssvd.console import Console
from ssvd.pairs import Pair
from ssvd.errors import SsvdError
from ssvd.paths import program_dest, tmp_root
from tests.harness import HomeRedirectTests, _jsonl, start_server, stop_server

B1 = b"payload-b1" * 64
B2 = b"payload-b2" * 64
SHA_B1 = hashlib.sha256(B1).hexdigest()
SHA_B2 = hashlib.sha256(B2).hexdigest()


class _TTYConsole(Console):
    """Console whose streams are fakes but which reports itself a TTY."""

    def is_tty(self) -> bool:
        return True


class FetchTests(HomeRedirectTests):
    PREFIX = "ssvd-fetch-"

    @classmethod
    def setUpClass(cls):
        cls.server, cls.base = start_server({"/b1": B1, "/b2": B2})
        cls.server.routes["/pairs"] = _jsonl(
            [
                {"version": "b1", "url": f"{cls.base}/b1", "sha256": SHA_B1},
                {"version": "b2", "url": f"{cls.base}/b2", "sha256": SHA_B2},
            ]
        )
        cls.server.routes["/pairs-empty"] = b""

    @classmethod
    def tearDownClass(cls):
        stop_server(cls.server)

    def setUp(self):
        super().setUp()
        self.dest = program_dest("prog")

    def _config(self, stream: str = "/pairs") -> dict:
        return {"program": "prog", "versions": {"url": [f"{self.base}{stream}"]}}

    def _fetch(self, version=None, **kwargs) -> int:
        # Default to the live path so selection/lifecycle tests do not
        # depend on a pre-seeded cache; cached behavior is covered by
        # the explicit refresh=False tests below.
        kwargs.setdefault("refresh", True)
        return fetch.fetch_program(
            self.console,
            self._config(kwargs.pop("stream", "/pairs")),
            "prog",
            self.dest,
            version=version,
            **kwargs,
        )

    def _set_route(self, path: str, body: bytes):
        self.server.routes[path] = body

    def _stages(self, version: str) -> str:
        """The full non-TTY output for one finalized version (no known size)."""
        return (
            f"fetching {version}: download\n"
            f"fetching {version}: verify\n"
            f"fetching {version}: hooks/before\n"
            f"fetching {version}: hooks/after\n"
            f"fetching {version}: finalize\n"
            f"fetched {version}\n"
        )

    # --- selection ----------------------------------------------------------

    def test_given_name_when_fetched_then_version_finalized_and_line_printed(self):
        # arrange
        # act
        code = self._fetch("b1")
        # assert
        self.assertEqual(code, 0)
        self.assertEqual(self.console.stdout.getvalue(), self._stages("b1"))
        self.assertEqual((self.dest / "b1" / "b1.part").read_bytes(), B1)

    def test_given_index_when_fetched_then_newest_first_index_resolves(self):
        # arrange: newest-first is b2=1, b1=2
        # act
        self._fetch("1")
        self._fetch("2")
        # assert
        self.assertTrue((self.dest / "b2").is_dir())
        self.assertTrue((self.dest / "b1").is_dir())
        self.assertEqual(
            self.console.stdout.getvalue(),
            self._stages("b2") + self._stages("b1"),
        )

    def test_given_index_out_of_range_when_fetched_then_error(self):
        # arrange / act / assert
        with self.assertRaises(SsvdError) as ctx:
            self._fetch("3")
        self.assertIn("out of range (1-2)", str(ctx.exception))
        self.assertFalse(self.dest.exists())

    def test_given_unknown_name_when_fetched_then_error(self):
        # arrange / act / assert
        with self.assertRaises(SsvdError) as ctx:
            self._fetch("b9")
        self.assertIn("unknown version 'b9'", str(ctx.exception))
        self.assertFalse(self.dest.exists())

    def test_given_no_version_non_tty_when_fetched_then_list_printed_and_error(self):
        # arrange
        # act
        with self.assertRaises(SsvdError) as ctx:
            self._fetch()
        # assert
        self.assertIn("pass version for 'prog'", str(ctx.exception))
        self.assertIn("interactive picker needs a terminal", str(ctx.exception))
        self.assertEqual(self.console.stdout.getvalue(), "1. b2\n2. b1\n")
        self.assertFalse(self.dest.exists())

    def test_given_picker_when_number_chosen_then_that_version_fetched(self):
        # arrange
        console = _TTYConsole(stdin=StringIO("1\n"), stdout=StringIO(), stderr=StringIO())
        # act
        fetch.fetch_program(
            console, self._config(), "prog", self.dest, version=None, refresh=True
        )
        # assert: index 1 = newest = b2
        self.assertTrue((self.dest / "b2").is_dir())
        self.assertEqual(console.stdout.getvalue().count("fetched b2"), 1)

    def test_given_picker_when_cancelled_then_error_and_nothing_changed(self):
        # arrange
        console = _TTYConsole(stdin=StringIO("q\n"), stdout=StringIO(), stderr=StringIO())
        # act / assert
        with self.assertRaises(SsvdError) as ctx:
            fetch.fetch_program(
                console, self._config(), "prog", self.dest, refresh=True
            )
        self.assertIn("cancelled", str(ctx.exception))
        self.assertFalse(self.dest.exists())

    def test_given_all_when_fetched_then_every_missing_version_finalized(self):
        # act
        code = self._fetch(fetch_all=True)
        # assert: newest-first
        self.assertEqual(code, 0)
        self.assertEqual(
            self.console.stdout.getvalue(), self._stages("b2") + self._stages("b1")
        )
        self.assertTrue((self.dest / "b1").is_dir())
        self.assertTrue((self.dest / "b2").is_dir())

    def test_given_all_twice_when_second_runs_then_nothing_fetched(self):
        # arrange
        self._fetch(fetch_all=True)
        first_output = self.console.stdout.getvalue()
        hits_after_first = dict(self.server.hits)
        # act
        code = self._fetch(fetch_all=True)
        # assert: no artifact re-downloaded, no new output
        self.assertEqual(code, 0)
        self.assertEqual(self.console.stdout.getvalue(), first_output)
        for path in ("/b1", "/b2"):
            self.assertEqual(self.server.hits.get(path), hits_after_first.get(path))

    def test_given_all_force_when_existing_then_every_version_refetched(self):
        # arrange
        self._fetch(fetch_all=True)
        first_output = self.console.stdout.getvalue()
        hits_after_first = dict(self.server.hits)
        # act
        code = self._fetch(fetch_all=True, force=True)
        # assert: every version re-downloaded despite being present
        self.assertEqual(code, 0)
        self.assertEqual(
            self.console.stdout.getvalue(),
            first_output + self._stages("b2") + self._stages("b1"),
        )
        self.assertEqual(self.server.hits["/b2"], hits_after_first["/b2"] + 1)
        self.assertEqual(self.server.hits["/b1"], hits_after_first["/b1"] + 1)

    def test_given_all_with_version_when_fetched_then_error(self):
        # arrange / act / assert
        with self.assertRaises(SsvdError) as ctx:
            self._fetch("b1", fetch_all=True)
        self.assertIn("mutually exclusive", str(ctx.exception))
        self.assertFalse(self.dest.exists())

    def test_given_existing_dest_without_force_when_fetched_then_error_no_download(self):
        # arrange
        (self.dest / "b1").mkdir(parents=True)

        def artifact_hits():
            return {p: self.server.hits.get(p, 0) for p in ("/b1", "/b2")}

        hits_before = artifact_hits()
        # act / assert: the versions step still runs live, but no artifact downloads
        with self.assertRaises(SsvdError) as ctx:
            self._fetch("b1")
        self.assertIn("already fetched; use --force", str(ctx.exception))
        self.assertEqual(artifact_hits(), hits_before)

    def test_given_unsafe_version_when_fetched_then_error_nothing_written(self):
        # arrange
        self._set_route(
            "/pairs-unsafe",
            _jsonl([{"version": "../evil", "url": f"{self.base}/b1"}]),
        )
        # act / assert
        with self.assertRaises(SsvdError) as ctx:
            self._fetch("../evil", stream="/pairs-unsafe")
        self.assertIn("unsafe version", str(ctx.exception))
        self.assertFalse(self.dest.exists())

    def test_given_empty_pair_stream_when_fetched_then_error(self):
        # arrange / act / assert
        with self.assertRaises(SsvdError) as ctx:
            self._fetch(stream="/pairs-empty")
        self.assertIn("no versions", str(ctx.exception))
        self.assertFalse(self.dest.exists())

    # --- download and verify --------------------------------------------------

    def test_given_sha256_mismatch_when_fetched_then_error_and_part_discarded(self):
        # arrange: pair claims the wrong digest
        self._set_route(
            "/pairs-badsha",
            _jsonl(
                [
                    {
                        "version": "b1",
                        "url": f"{self.base}/b1",
                        "sha256": "0" * 64,
                    }
                ]
            ),
        )
        # act / assert
        with self.assertRaises(SsvdError) as ctx:
            self._fetch("b1", stream="/pairs-badsha")
        self.assertIn("sha256 mismatch", str(ctx.exception))
        self.assertFalse((self.dest / "b1").exists())
        self.assertEqual(list((self.dest / ".parts").iterdir()), [])

    def test_given_sha256_match_when_fetched_then_verified(self):
        # arrange: /pairs already carries the correct digests
        # act
        code = self._fetch("b2")
        # assert
        self.assertEqual(code, 0)
        self.assertEqual((self.dest / "b2" / "b2.part").read_bytes(), B2)

    def test_given_dead_url_when_fetched_then_error_and_part_discarded(self):
        # arrange
        self._set_route(
            "/pairs-dead",
            _jsonl([{"version": "b1", "url": f"{self.base}/missing"}]),
        )
        # act / assert
        with self.assertRaises(SsvdError) as ctx:
            self._fetch("b1", stream="/pairs-dead")
        self.assertIn("download failed", str(ctx.exception))
        self.assertFalse((self.dest / "b1").exists())
        self.assertEqual(list((self.dest / ".parts").iterdir()), [])

    def test_given_part_already_present_when_redownloaded_then_replaced(self):
        # arrange: a stale .part from an earlier failed run
        parts = self.dest / ".parts"
        parts.mkdir(parents=True)
        (parts / "b1.part").write_bytes(b"stale")
        # act
        code = self._fetch("b1")
        # assert: replaced by the fresh download, finalized
        self.assertEqual(code, 0)
        self.assertEqual((self.dest / "b1" / "b1.part").read_bytes(), B1)
        self.assertFalse((parts / "b1.part").exists())

    def test_given_unknown_size_when_fetched_tty_then_bytes_only_in_place(self):
        # arrange: the fixture server sends no Content-Length; TTY console
        console = _TTYConsole(stdin=StringIO(), stdout=StringIO(), stderr=StringIO())
        # act
        fetch.fetch_program(
            console, self._config(), "prog", self.dest, version="b1", refresh=True
        )
        # assert: in-place download line, terminated by the verify line,
        # no percent milestones
        out = console.stdout.getvalue()
        self.assertTrue(out.startswith("\rfetching b1: download"))
        self.assertIn("\nfetching b1: verify\n", out)
        self.assertNotIn("download 100%", out)

    def test_given_download_when_verified_then_tmp_cleaned_up(self):
        # arrange / act
        self._fetch("b1")
        # assert: no temp workspaces left under $SSVD_HOME/tmp
        root = tmp_root()
        leftovers = list(root.iterdir()) if root.is_dir() else []
        self.assertEqual(leftovers, [])

    # --- hooks ----------------------------------------------------------------

    def _fetch_with_hooks(self, version="b1", stream="/pairs", **hook_lists) -> int:
        config = self._config(stream)
        config.update(hook_lists)
        return fetch.fetch_program(
            self.console, config, "prog", self.dest, version=version, refresh=True
        )

    def test_given_root_hooks_when_fetched_then_env_and_placeholders_visible(self):
        # arrange
        before = [
            "echo \"$PROGRAM\" > {tmp}/info.txt",
            "echo \"$VERSION\" >> {tmp}/info.txt",
            "echo \"$TAG\" >> {tmp}/info.txt",
            "echo \"$SSVD_HOME\" >> {tmp}/info.txt",
            "echo {program}-{version} >> {tmp}/info.txt",
        ]
        after = [
            "cp {archive} {tmp}/copy",
            "echo \"$DEST\" > {tmp}/dest.txt",
            "echo \"$TMP\" >> {tmp}/dest.txt",
        ]
        # act
        code = self._fetch_with_hooks(before=before, after=after)
        # assert: placeholders substituted, env set, hook output finalized
        self.assertEqual(code, 0)
        final = self.dest / "b1"
        self.assertEqual(
            (final / "info.txt").read_text(), f"prog\nb1\n\n{self.home}\nprog-b1\n"
        )
        dest_lines = (final / "dest.txt").read_text().splitlines()
        self.assertEqual(dest_lines[0], str(self.dest))
        self.assertEqual(Path(dest_lines[1]).parent, tmp_root())
        self.assertEqual((final / "copy").read_bytes(), B1)

    def test_given_tagged_pair_when_fetched_then_tag_env_is_first_tag(self):
        # arrange
        self._set_route(
            "/pairs-tags",
            _jsonl([{"version": "b1", "url": f"{self.base}/b1", "tags": ["stable", "nightly"]}]),
        )
        # act
        self._fetch_with_hooks(
            stream="/pairs-tags", before=["echo \"$TAG\" > {tmp}/tag.txt"]
        )
        # assert
        self.assertEqual((self.dest / "b1" / "tag.txt").read_text(), "stable\n")

    def test_given_before_hook_fails_when_fetched_then_error_and_after_not_run(self):
        # arrange / act / assert
        with self.assertRaises(SsvdError) as ctx:
            self._fetch_with_hooks(
                before=["exit 3"], after=["touch {tmp}/marker"]
            )
        self.assertIn("before hook failed", str(ctx.exception))
        self.assertIn("exit code 3", str(ctx.exception))
        self.assertFalse((self.dest / "b1").exists())

    def test_given_after_hook_fails_when_fetched_then_error_and_dest_clean(self):
        # arrange / act / assert
        with self.assertRaises(SsvdError) as ctx:
            self._fetch_with_hooks(after=["exit 3"])
        self.assertIn("after hook failed", str(ctx.exception))
        self.assertFalse((self.dest / "b1").exists())
        self.assertEqual(list((self.dest / ".parts").iterdir()), [])
        self.assertEqual(list(tmp_root().iterdir()), [])

    def test_given_all_fail_fast_when_second_fails_then_first_stays_finalized(self):
        # arrange: b2 fine, b1 dead; newest-first fetches b2 before b1 fails
        self._set_route(
            "/pairs-failfast",
            _jsonl(
                [
                    {"version": "b1", "url": f"{self.base}/missing"},
                    {"version": "b2", "url": f"{self.base}/b2"},
                ]
            ),
        )
        # act / assert
        with self.assertRaises(SsvdError):
            self._fetch(fetch_all=True, stream="/pairs-failfast")
        self.assertTrue((self.dest / "b2").is_dir())
        self.assertFalse((self.dest / "b1").exists())
        # b1's download stage line printed before its download failed
        self.assertEqual(
            self.console.stdout.getvalue(),
            self._stages("b2") + "fetching b1: download\n",
        )

    # --- finalize and --force --------------------------------------------------

    def test_given_after_produced_dest_version_when_finalized_then_kept(self):
        # arrange: the after hook builds dest/<version> itself
        after = [
            "mkdir -p {dest}/{version}",
            "echo built > {dest}/{version}/built",
        ]
        # act
        code = self._fetch_with_hooks(after=after)
        # assert: the produced dir is kept; the TMP artifact never lands there
        self.assertEqual(code, 0)
        self.assertEqual((self.dest / "b1" / "built").read_text(), "built\n")
        self.assertFalse((self.dest / "b1" / "b1.part").exists())
        self.assertEqual(list(tmp_root().iterdir()), [])

    def test_given_force_over_existing_when_fetched_then_old_dir_replaced(self):
        # arrange
        (self.dest / "b1").mkdir(parents=True)
        (self.dest / "b1" / "sentinel.txt").write_text("old")
        # act
        code = self._fetch("b1", force=True)
        # assert
        self.assertEqual(code, 0)
        self.assertFalse((self.dest / "b1" / "sentinel.txt").exists())
        self.assertEqual((self.dest / "b1" / "b1.part").read_bytes(), B1)

    def test_given_force_over_existing_when_hook_fails_then_old_untouched(self):
        # arrange
        (self.dest / "b1").mkdir(parents=True)
        (self.dest / "b1" / "sentinel.txt").write_text("old")
        # act / assert
        with self.assertRaises(SsvdError):
            self._fetch_with_hooks(after=["exit 3"])
        self.assertEqual((self.dest / "b1" / "sentinel.txt").read_text(), "old")
        self.assertEqual([p.name for p in self.dest.iterdir()], ["b1"])

    # --- digest recording ------------------------------------------------------

    def test_given_digest_pair_when_fetched_then_record_written(self):
        # arrange: /pairs carries sha256 digests
        # act
        self._fetch("b1")
        # assert
        self.assertEqual(
            cache.load_digest("prog", "b1"),
            {
                "version": "b1",
                "sha256": SHA_B1,
                "archive": "b1.part",
                "url": f"{self.base}/b1",
            },
        )

    def test_given_pair_without_digest_when_fetched_then_no_record_written(self):
        # arrange
        self._set_route(
            "/pairs-nodigest",
            _jsonl([{"version": "b1", "url": f"{self.base}/b1"}]),
        )
        # act
        code = self._fetch("b1", stream="/pairs-nodigest")
        # assert
        self.assertEqual(code, 0)
        self.assertTrue((self.dest / "b1").is_dir())
        self.assertIsNone(cache.load_digest("prog", "b1"))

    def test_given_existing_record_when_refetched_with_force_then_record_overwritten(self):
        # arrange
        self._fetch("b1")
        cache.save_digest(
            "prog",
            "b1",
            {"version": "b1", "sha256": "0" * 64, "archive": "stale", "url": "stale"},
        )
        # act
        self._fetch("b1", force=True)
        # assert
        record = cache.load_digest("prog", "b1")
        self.assertEqual(record["sha256"], SHA_B1)
        self.assertEqual(record["archive"], "b1.part")

    def test_given_failed_fetch_when_digest_pair_then_no_record_written(self):
        # arrange: pair claims the wrong digest
        self._set_route(
            "/pairs-badsha2",
            _jsonl(
                [{"version": "b1", "url": f"{self.base}/b1", "sha256": "0" * 64}]
            ),
        )
        # act / assert
        with self.assertRaises(SsvdError):
            self._fetch("b1", stream="/pairs-badsha2")
        self.assertIsNone(cache.load_digest("prog", "b1"))

    def test_given_no_cache_when_fetched_then_error_with_advice(self):
        # arrange: nothing cached for prog
        # act / assert
        with self.assertRaises(SsvdError) as ctx:
            self._fetch("b1", refresh=False)
        self.assertIn("no cached versions for prog", str(ctx.exception))
        self.assertIn("run ssvd update prog first", str(ctx.exception))

    def test_given_cached_stream_when_fetched_then_version_finalized(self):
        # arrange: cache seeded directly, source never consulted
        cache.save_versions(
            "prog",
            [
                Pair(version="b1", url=f"{self.base}/b1", sha256=SHA_B1),
                Pair(version="b2", url=f"{self.base}/b2", sha256=SHA_B2),
            ],
        )
        # act
        code = self._fetch("b1", refresh=False)
        # assert
        self.assertEqual(code, 0)
        self.assertEqual(self.console.stdout.getvalue(), self._stages("b1"))
        self.assertEqual((self.dest / "b1" / "b1.part").read_bytes(), B1)

    def test_given_refresh_when_fetched_then_versions_cache_written(self):
        # arrange / act
        code = self._fetch("b1")  # refresh by default
        # assert: live run seeded the versions cache as emitted
        self.assertEqual(code, 0)
        self.assertEqual(
            [p.version for p in cache.load_versions("prog")], ["b1", "b2"]
        )

    def test_given_cache_write_failure_when_fetched_then_fetch_succeeds_with_warning(self):
        # arrange
        # act
        with mock.patch.object(
            cache, "save_digest", side_effect=OSError("disk full")
        ):
            code = self._fetch("b1")
        # assert: dest finalized, warning on stderr, fetch not failed
        self.assertEqual(code, 0)
        self.assertTrue((self.dest / "b1").is_dir())
        self.assertIn("warning: could not record digest", self.console.stderr.getvalue())


class _LengthHandler(http.server.BaseHTTPRequestHandler):
    """Fixture handler that announces Content-Length (the shared one omits it)."""

    def do_GET(self):
        server = self.server
        server.hits[self.path] = server.hits.get(self.path, 0) + 1
        body = server.routes.get(self.path)
        if body is None:
            self.send_error(404)
            return
        self.send_response(200)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


#: 150 KiB — arrives in 64 KiB chunks: 40%, then 80%, then 100% milestones.
BIG_BODY = b"x" * (150 * 1024)


class ProgressTests(HomeRedirectTests):
    PREFIX = "ssvd-progress-"

    @classmethod
    def setUpClass(cls):
        cls.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), _LengthHandler)
        cls.server.routes = {"/big": BIG_BODY}
        cls.server.hits = {}
        cls.base = f"http://127.0.0.1:{cls.server.server_address[1]}"
        cls.server.routes["/pairs"] = _jsonl(
            [{"version": "b1", "url": f"{cls.base}/big"}]
        )
        thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()

    def setUp(self):
        super().setUp()
        self.dest = program_dest("prog")

    def _fetch(self, console):
        config = {"program": "prog", "versions": {"url": [f"{self.base}/pairs"]}}
        return fetch.fetch_program(
            console, config, "prog", self.dest, version="b1", refresh=True
        )

    def test_given_content_length_when_fetched_non_tty_then_milestone_lines(self):
        # arrange / act
        code = self._fetch(self.console)
        # assert: stage lines with 40%/80%/100% milestones from 64 KiB chunks
        self.assertEqual(code, 0)
        self.assertEqual(
            self.console.stdout.getvalue(),
            "fetching b1: download\n"
            "fetching b1: download 40%\n"
            "fetching b1: download 80%\n"
            "fetching b1: download 100%\n"
            "fetching b1: verify\n"
            "fetching b1: hooks/before\n"
            "fetching b1: hooks/after\n"
            "fetching b1: finalize\n"
            "fetched b1\n",
        )

    def test_given_content_length_when_fetched_tty_then_in_place_percent_line(self):
        # arrange
        console = _TTYConsole(stdin=StringIO(), stdout=StringIO(), stderr=StringIO())
        # act
        code = self._fetch(console)
        # assert: in-place line carrying the known total; verify line ends it
        out = console.stdout.getvalue()
        self.assertEqual(code, 0)
        self.assertTrue(out.startswith("\rfetching b1: download"))
        self.assertIn("/ 150.0 KiB)", out)
        self.assertIn("\nfetching b1: verify\n", out)


if __name__ == "__main__":
    unittest.main()