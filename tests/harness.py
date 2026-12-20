"""Shared test harness — hermetic ``SSVD_HOME`` redirect + HTTP fixture."""

import http.server
import json
import os
import shutil
import tempfile
import threading
import unittest
from io import StringIO
from pathlib import Path

from ssvd.console import Console


class HomeRedirectTests(unittest.TestCase):
    """Hermetic per-class ``SSVD_HOME`` redirect.

    Saves the previous ``SSVD_HOME``, points it at a fresh temp dir
    (``self.home``, a ``Path``), provides ``self.console`` (a ``Console``
    over three fresh ``StringIO`` streams), and removes the temp dir +
    restores the environment in ``tearDown``. Subclasses set ``PREFIX``
    for their own mkdtemp namespace, or override ``setUp``/``tearDown``
    calling ``super()`` for extra setup.
    """

    #: mkdtemp prefix; subclasses override with their own namespace.
    PREFIX = "ssvd-test-"

    def setUp(self):
        self._prev = os.environ.get("SSVD_HOME")
        self.home = Path(tempfile.mkdtemp(prefix=self.PREFIX))
        os.environ["SSVD_HOME"] = str(self.home)
        self.console = Console(
            stdin=StringIO(), stdout=StringIO(), stderr=StringIO()
        )

    def tearDown(self):
        shutil.rmtree(self.home, ignore_errors=True)
        if self._prev is None:
            os.environ.pop("SSVD_HOME", None)
        else:
            os.environ["SSVD_HOME"] = self._prev


# --- HTTP fixture ------------------------------------------------------------


class _Handler(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        server = self.server
        server.hits[self.path] = server.hits.get(self.path, 0) + 1
        body = server.routes.get(self.path)
        if body is None:
            self.send_error(404)
            return
        self.send_response(200)
        self.send_header("Content-Type", "application/octet-stream")
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


def start_server(
    routes: dict[str, bytes],
) -> tuple[http.server.ThreadingHTTPServer, str]:
    """Start a localhost fixture server on an ephemeral port.

    Returns ``(server, base_url)``. The handler reads ``server.routes``
    per request (mutate it to add routes that depend on ``base_url``) and
    counts requests per path in ``server.hits``. The serve thread is a
    daemon; ``stop_server`` shuts the loop down.
    """
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
    server.routes = routes
    server.hits = {}
    base = f"http://127.0.0.1:{server.server_address[1]}"
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    return server, base


def stop_server(server: http.server.ThreadingHTTPServer) -> None:
    server.shutdown()
    server.server_close()


def _jsonl(pairs: list[dict]) -> bytes:
    return ("\n".join(json.dumps(p) for p in pairs) + "\n").encode()
