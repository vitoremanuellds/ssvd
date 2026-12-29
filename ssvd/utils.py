"""Shared generic helpers — domain-agnostic utilities used across ssvd.

No domain types and no Console import live here: ``best_effort`` takes a
duck-typed console (anything with ``error(message)``). Domain helpers belong
with the Pair contract in ``pairs.py``.
"""

import hashlib
import os
import tempfile
from collections.abc import Callable
from pathlib import Path
from typing import TextIO

#: Chunk size for streamed file operations (64 KiB).
CHUNK_SIZE = 64 * 1024

_HUMAN_UNITS = ("B", "KiB", "MiB", "GiB", "TiB")


def human_bytes(count: int) -> str:
    """Human-readable byte size — 1024-based, one decimal above bytes.

    ``512`` → ``"512 B"``, ``1536`` → ``"1.5 KiB"``, ``1048576`` → ``"1.0 MiB"``.
    """
    size = float(count)
    for unit in _HUMAN_UNITS:
        if size < 1024 or unit == _HUMAN_UNITS[-1]:
            return f"{size:.0f} {unit}" if unit == "B" else f"{size:.1f} {unit}"
        size /= 1024
    raise AssertionError("unreachable")


def coalesce(*values: object, default: object = None) -> object:
    """First truthy value, else ``default`` — the ``a or b or c`` idiom, named."""
    for value in values:
        if value:
            return value
    return default


def failed_detail(proc) -> str:
    """Best explanation of a failed subprocess: stderr, else stdout, else exit code."""
    return coalesce(
        proc.stderr.strip(),
        proc.stdout.strip(),
        default=f"exit code {proc.returncode}",
    )


def atomic_write(directory: Path, target: str, write_fn: Callable[[TextIO], None]) -> Path:
    """Write via a temp file in ``directory``, then ``os.replace`` onto ``target``.

    ``write_fn`` receives the open text-mode handle and writes the content; the
    helper owns temp naming (``.tmp-*`` in the directory), flush + fsync, the
    replace, and temp cleanup on any failure. ``directory`` is created as
    needed. Returns the stored path.
    """
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / target
    fd, tmp_name = tempfile.mkstemp(dir=directory, prefix=".tmp-", suffix=path.suffix)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            write_fn(handle)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp_name, path)
    except BaseException:
        Path(tmp_name).unlink(missing_ok=True)
        raise
    return path


def sha256_file(path: Path) -> str:
    """Stream the file's sha256 in chunks — no whole-file memory load."""
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        while chunk := handle.read(CHUNK_SIZE):
            digest.update(chunk)
    return digest.hexdigest()


def best_effort(console, description: str, fn: Callable[[], object]) -> object:
    """Run ``fn``; an ``OSError`` warns on the console instead of propagating.

    ``console`` is duck-typed (any object with ``error(message)``) — this
    module never imports Console. The warning reads ``warning: <description>:
    <err>``; Console's own ``ssvd:`` prefix lands in front of it. Any other
    exception propagates untouched.
    """
    try:
        return fn()
    except OSError as err:
        console.error(f"warning: {description}: {err}")