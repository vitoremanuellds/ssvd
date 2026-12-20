"""Digest records — the per-version evidence ``check`` re-verifies against.

One JSON record per version at ``cache/<program>/<version>.json``
(``{version, sha256, archive, url}``), written atomically after a successful
fetch finalize; ``check`` re-reads the record and re-hashes the archive.
"""

import json
from pathlib import Path
from typing import TextIO

from ..errors import SsvdError
from ..paths import program_dir
from ..utils import atomic_write


def digest_path(program: str, version: str) -> Path:
    """Digest record file for one version: ``<program_dir>/<version>.json``."""
    return program_dir(program) / f"{version}.json"


def save_digest(program: str, version: str, record: dict) -> Path:
    """Store ``record`` atomically at the version's digest path.

    Storage goes through :func:`ssvd.utils.atomic_write` (``cache/<program>/``
    created as needed). Returns the stored path.
    """

    def write(handle: TextIO) -> None:
        json.dump(record, handle, indent=2)
        handle.write("\n")

    return atomic_write(program_dir(program), f"{version}.json", write)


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