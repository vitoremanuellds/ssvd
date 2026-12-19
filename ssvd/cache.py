"""Per-program cache — digest records for ``check`` and the versions stream.

One JSON record per version at ``cache/<program>/<version>.json``
(``{version, sha256, archive, url}``), written atomically after a successful
fetch finalize; ``check`` re-reads the record and re-hashes the archive. The
cached pair stream lives beside them at ``cache/<program>/versions.jsonl``
(strict JSONL, the pairs contract), refreshed after successful versions-step
runs and served by ``list --cached`` without the network.
``unregister`` removes the whole program directory as housekeeping.
"""

import json
import os
import shutil
import tempfile
import time
from pathlib import Path

from .errors import SsvdError
from .pairs import Pair, parse_pairs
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


def versions_path(program: str) -> Path:
    """Cached versions-stream file: ``<program_dir>/versions.jsonl``."""
    return program_dir(program) / "versions.jsonl"


def save_versions(program: str, pairs: list[Pair]) -> Path:
    """Store the pair stream atomically as strict JSONL.

    ``cache/<program>/`` is created as needed; temp file in the directory +
    ``os.replace`` (the same pattern as :func:`save_digest`). Returns the
    stored path.
    """
    directory = program_dir(program)
    directory.mkdir(parents=True, exist_ok=True)
    target = versions_path(program)
    fd, tmp_name = tempfile.mkstemp(dir=directory, prefix=".tmp-", suffix=".jsonl")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            for pair in pairs:
                handle.write(json.dumps(_pair_fields(pair)) + "\n")
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp_name, target)
    except BaseException:
        Path(tmp_name).unlink(missing_ok=True)
        raise
    return target


def load_versions(program: str) -> list[Pair]:
    """Read the cached pair stream; missing or malformed → :class:`SsvdError`."""
    path = versions_path(program)
    if not path.is_file():
        raise SsvdError(_no_cache_message(program))
    return parse_pairs(path.read_text(encoding="utf-8"))


def cache_age(program: str) -> str:
    """Age phrase of the cached stream from its mtime ('3 hours', '1 day')."""
    path = versions_path(program)
    if not path.is_file():
        raise SsvdError(_no_cache_message(program))
    seconds = max(0, int(time.time() - path.stat().st_mtime))
    if seconds < 60:
        return "a few seconds"
    if seconds < 3600:
        return _count(seconds // 60, "minute")
    if seconds < 86400:
        return _count(seconds // 3600, "hour")
    return _count(seconds // 86400, "day")


def _no_cache_message(program: str) -> str:
    return f"no cached versions for {program}; run ssvd list {program} first"


def _count(count: int, unit: str) -> str:
    return f"{count} {unit}" if count == 1 else f"{count} {unit}s"


def _pair_fields(pair: Pair) -> dict:
    """Pair → JSONL fields; empty/None extras omitted (pairs contract)."""
    fields = {"version": pair.version, "url": pair.url}
    if pair.sha256:
        fields["sha256"] = pair.sha256
    if pair.tags:
        fields["tags"] = pair.tags
    if pair.date:
        fields["date"] = pair.date
    return fields


def remove_program(program: str) -> None:
    """Remove the program's whole cache directory; absent is fine."""
    shutil.rmtree(program_dir(program), ignore_errors=True)