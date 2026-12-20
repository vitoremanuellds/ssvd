"""Shared test harness — hermetic per-class ``SSVD_HOME`` redirect.

The base class saves the previous ``SSVD_HOME``, points it at a fresh temp
dir (``self.home``, a ``Path``), provides ``self.console`` (a ``Console``
over three fresh ``StringIO`` streams), and removes the temp dir + restores
the environment in ``tearDown``. Subclasses set ``PREFIX`` for their own
mkdtemp namespace, or override ``setUp``/``tearDown`` calling ``super()``
for extra setup.
"""

import os
import shutil
import tempfile
import unittest
from io import StringIO
from pathlib import Path

from ssvd.console import Console


class HomeRedirectTests(unittest.TestCase):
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