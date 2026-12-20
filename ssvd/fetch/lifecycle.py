"""Per-version fetch lifecycle: download, verify, hooks, finalize.

Each selected pair streams its download into ``<dest>/.parts`` with sha256
hashed while writing, runs the root hooks in a temp workspace, then
finalizes atomically into ``<dest>/<version>`` (appears only when complete);
the verified digest is recorded best-effort in the per-version cache.
Selection lives in :mod:`ssvd.fetch.selection`.
"""

import errno
import hashlib
import os
import shutil
import subprocess
import tempfile
import urllib.error
import urllib.request
from pathlib import Path

from .. import cache
from ..console import Console
from ..errors import SsvdError
from ..pairs import Pair, safe_version
from ..paths import home, parts_dir, tmp_root
from ..utils import CHUNK_SIZE, best_effort, failed_detail

_TIMEOUT = 60
_USER_AGENT = "ssvd"


def _fetch_one(console: Console, config: dict, program: str, pair: Pair, dest: Path, force: bool) -> None:
    """Download, verify, seed TMP, run root hooks, finalize.

    dest stays clean on any failure: the `.part`, the TMP workspace, and any
    ``dest/<version>`` created during the run are removed; a pre-existing
    dest dir (the --force case) is left untouched.
    """
    version = pair.version
    safe_version(version)
    target = dest / version
    pre_existed = target.is_dir()
    part = parts_dir(dest) / f"{version}.part"
    _download(pair.url, part, pair.sha256, version)
    tmp = _new_tmp(program, version)
    try:
        shutil.move(str(part), str(tmp / part.name))
        archive = tmp / part.name
        _run_hooks(config, "before", program, version, pair, archive, dest, tmp)
        _run_hooks(config, "after", program, version, pair, archive, dest, tmp)
        dest.mkdir(parents=True, exist_ok=True)
        _finalize(tmp, target, dest, pre_existed)
        shutil.rmtree(tmp, ignore_errors=True)  # gone already if renamed in
    except BaseException:
        part.unlink(missing_ok=True)
        shutil.rmtree(tmp, ignore_errors=True)
        if not pre_existed:
            shutil.rmtree(target, ignore_errors=True)
        raise
    if pair.sha256 is not None:
        _record_digest(console, program, pair, part.name)


def _record_digest(console: Console, program: str, pair: Pair, archive_name: str) -> None:
    """Record the verified digest so ``check`` can re-verify the stored archive.

    Best-effort: a cache-write failure warns on stderr but does not fail the
    fetch — ``dest/<version>`` is already finalized, and rolling it back over
    housekeeping metadata would be worse.
    """
    record = {
        "version": pair.version,
        "sha256": pair.sha256,
        "archive": archive_name,
        "url": pair.url,
    }
    best_effort(
        console,
        f"could not record digest for '{program}/{pair.version}'",
        lambda: cache.save_digest(program, pair.version, record),
    )


def _run_hooks(
    config: dict,
    phase: str,
    program: str,
    version: str,
    pair: Pair,
    archive: Path,
    dest: Path,
    tmp: Path,
) -> None:
    """Run one root hook phase (``before``/``after``), one command at a time.

    Each command runs via ``bash -c`` in TMP with the hook env (spec §4.1);
    placeholders are substituted into the command string first. Fail-fast:
    the first non-zero exit raises with the command's stderr (the pattern
    ``scripts.py`` uses for the versions step).
    """
    tag = pair.tags[0] if pair.tags else ""
    env = {
        "PROGRAM": program,
        "VERSION": version,
        "TAG": tag,
        "ARCHIVE": str(archive),
        "DEST": str(dest),
        "TMP": str(tmp),
        "SSVD_HOME": str(home()),
    }
    placeholders = {
        "archive": str(archive),
        "dest": str(dest),
        "version": version,
        "program": program,
        "tmp": str(tmp),
    }
    for command in config.get(phase) or []:
        substituted = command
        for name, value in placeholders.items():
            substituted = substituted.replace("{" + name + "}", value)
        proc = subprocess.run(
            ["bash", "-c", substituted],
            capture_output=True,
            text=True,
            env={**os.environ, **env},
            cwd=str(tmp),
        )
        if proc.returncode != 0:
            raise SsvdError(f"{phase} hook failed: {failed_detail(proc)}")


def _finalize(tmp: Path, target: Path, dest: Path, pre_existed: bool) -> None:
    """Make ``dest/<version>`` complete and atomic.

    ``after`` produced ``target`` itself → keep it, TMP is discarded by the
    caller. Otherwise TMP becomes ``target`` (rename; ``shutil.move`` on
    cross-device). With ``--force`` over a pre-existing dir the old dir is
    swapped aside only at this point — any failure restores it untouched.
    """
    if pre_existed:
        return _swap_aside(tmp, target, dest)
    if target.is_dir():
        return  # `after` produced it; the caller discards TMP
    _move_into(tmp, target)


def _swap_aside(tmp: Path, target: Path, dest: Path) -> None:
    """--force finalize: the old dir goes aside only now — any failure restores it."""
    aside = dest / f".{target.name}.old"
    shutil.rmtree(aside, ignore_errors=True)  # stale from a crashed run, if any
    os.rename(str(target), str(aside))
    try:
        _move_into(tmp, target)
    except BaseException:
        if target.exists():
            shutil.rmtree(target, ignore_errors=True)
        os.rename(str(aside), str(target))  # restore the old dir
        raise
    shutil.rmtree(aside, ignore_errors=True)


def _move_into(src: Path, target: Path) -> None:
    """Rename ``src`` to ``target``; fall back to a move across devices."""
    try:
        os.rename(str(src), str(target))
    except OSError as err:
        if err.errno != errno.EXDEV:
            raise
        shutil.move(str(src), str(target))


def _download(url: str, part: Path, sha256: str | None, version: str) -> None:
    """Stream ``url`` into ``part``, hashing while writing; verify sha256 after.

    An existing ``.part`` is replaced. Any failure discards the partial file.
    """
    part.parent.mkdir(parents=True, exist_ok=True)
    request = urllib.request.Request(url, headers={"User-Agent": _USER_AGENT})
    digest = hashlib.sha256()
    try:
        with urllib.request.urlopen(request, timeout=_TIMEOUT) as response:
            with part.open("wb") as out:
                while chunk := response.read(CHUNK_SIZE):
                    digest.update(chunk)
                    out.write(chunk)
    except urllib.error.HTTPError as err:
        part.unlink(missing_ok=True)
        raise SsvdError(f"download failed: HTTP {err.code} for {url}") from err
    except (urllib.error.URLError, OSError) as err:
        part.unlink(missing_ok=True)
        raise SsvdError(f"download failed: {err}") from err
    if sha256 is not None and digest.hexdigest() != sha256.lower():
        part.unlink(missing_ok=True)
        raise SsvdError(
            f"sha256 mismatch for '{version}' "
            f"(expected {sha256}, got {digest.hexdigest()})"
        )


def _new_tmp(program: str, version: str) -> Path:
    """Fresh temp workspace under ``$SSVD_HOME/tmp`` (same filesystem as dest)."""
    root = tmp_root()
    root.mkdir(parents=True, exist_ok=True)
    return Path(tempfile.mkdtemp(prefix=f"{program}-{version}-", dir=root))