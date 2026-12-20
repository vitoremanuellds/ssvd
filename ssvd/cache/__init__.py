"""Per-program cache — digest records for ``check`` and the versions stream.

Two concerns, one module each: :mod:`ssvd.cache.digests` (per-version digest
records) and :mod:`ssvd.cache.versions` (the cached pair stream), both living
under ``cache/<program>/``. ``remove_program`` is the package's housekeeping
op — ``unregister`` wipes the whole program directory with it. The public API
is re-exported here so every ``ssvd.cache`` call site keeps working (the
``ssvd.registry`` pattern).
"""

import shutil

from ..paths import program_dir
from .digests import digest_path, load_digest, save_digest
from .versions import cache_age, load_versions, save_versions, versions_path

__all__ = [
    "program_dir",
    "remove_program",
    "digest_path",
    "save_digest",
    "load_digest",
    "versions_path",
    "save_versions",
    "load_versions",
    "cache_age",
]


def remove_program(program: str) -> None:
    """Remove the program's whole cache directory; absent is fine."""
    shutil.rmtree(program_dir(program), ignore_errors=True)