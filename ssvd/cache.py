"""Per-version digest cache — what fetch verified, recorded for ``check``.

One JSON record per version at ``cache/<program>/<version>.json``
(``{version, sha256, archive, url}``), written atomically after a successful
fetch finalize. ``check`` re-reads the record and re-hashes the archive;
``unregister`` removes the whole program directory as housekeeping.
"""

import json
import os
import shutil
import tempfile
from pathlib import Path

from .errors import SsvdError
from .paths import cache_root


def program_dir(program: str) -> Path:
    """Cache directory for a program: ``<home>/cache/<program>``."""
    return cache_root() / program


def digest_path(program: str, version: str) -> Path:
    """Digest record file for one version: ``<program_dir>/<version>.json``."""
    return program_dir(program) / f"{version}.json"


def save_digest(program: str, version: str, record: dict) -> Path:
    """Store ``record`` atomically at the version's digest path.

    ``cache/<program>/`` is created as needed; temp file in the directory +
    ``os.replace`` (the registry storage pattern). Returns the stored path.
    """
    directory = program_dir(program)
    directory.mkdir(parents=True, exist_ok=True)
    target = digest_path(program, version)
    fd, tmp_name = tempfile.mkstemp(dir=directory, prefix=".tmp-", suffix=".json")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(record, handle, indent=2)
            handle.write("\n")
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp_name, target)
    except BaseException:
        Path(tmp_name).unlink(missing_ok=True)
        raise
    return target


def load_digest(program: str, version: str) -> dict | None:
    """Read the digest record; missing → ``None``, malformed → :class:`SsvdError`."""
    path = digest_path(program, version)
    if not path.is_file():
        return None
    try:
        record = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as err:
        raise SsvdError(
            f"digest cache for '{program}/{version}' is not valid JSON: {err.msg}"
        ) from err
    if not isinstance(record, dict):
        raise SsvdError(f"digest cache for '{program}/{version}' is not a JSON object")
    return record


def remove_program(program: str) -> None:
    """Remove the program's whole cache directory; absent is fine."""
    shutil.rmtree(program_dir(program), ignore_errors=True)