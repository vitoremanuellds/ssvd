"""Per-version fetch lifecycle: download, verify, install, finalize.

Each selected pair streams its download into ``<dest>/.parts`` with sha256
hashed while writing, stages the verified archive in a temp workspace (where
an optional install script may unpack or enrich it), then finalizes atomically
into ``<dest>/<version>`` (appears only when complete); the verified digest
is recorded best-effort in the per-version cache. Selection lives in
:mod:`ssvd.fetch.selection`.
"""

import errno
import hashlib
import os
import shutil
import subprocess
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

from .. import cache
from ..console import Console
from ..errors import SsvdError
from ..pairs import Pair, safe_version
from ..paths import home, parts_dir, tmp_root
from ..utils import CHUNK_SIZE, best_effort, failed_detail, human_bytes

_TIMEOUT = 60
_USER_AGENT = "ssvd"
_PROGRESS_INTERVAL = 0.25  # seconds between in-place TTY progress updates

#: The fixed install-script names, and the interpreter each runs under.
_INSTALL_SCRIPTS = {
    "install.py": "python3",
    "install.js": "node",
    "install.sh": "bash",
}


def _fetch_one(
    console: Console,
    program: str,
    source: Path,
    pair: Pair,
    dest: Path,
    variables: dict | None,
    force: bool,
) -> None:
    """Download, verify, stage in TMP, install, finalize.

    dest stays clean on any failure: the `.part`, the TMP workspace, and any
    ``dest/<version>`` created during the run are removed; a pre-existing
    dest dir (the --force case) is left untouched. When the source folder
    carries an install script it runs in TMP with the archive staged under
    its URL basename; dest itself belongs to finalize alone.
    """
    version = pair.version
    safe_version(version)
    target = dest / version
    pre_existed = target.is_dir()
    part = parts_dir(dest) / f"{version}.part"
    digest = _download(console, version, pair.url, part)
    _stage(console, version, "verify")
    if pair.sha256 is not None and digest != pair.sha256.lower():
        part.unlink(missing_ok=True)
        raise SsvdError(
            f"sha256 mismatch for '{version}' "
            f"(expected {pair.sha256}, got {digest})"
        )
    tmp = _new_tmp(program, version)
    install = _find_install_script(source)
    staged = part.name if install is None else _archive_name(pair.url, version)
    try:
        shutil.move(str(part), str(tmp / staged))
        if install is not None:
            _stage(console, version, "install")
            _run_install(install, tmp, staged, dest, program, version, variables)
        _stage(console, version, "finalize")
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
        _record_digest(console, program, pair, staged)


def _find_install_script(source: Path) -> tuple[str, Path] | None:
    """The folder's install script as ``(interpreter, path)``, or None.

    Fixed names ``install.py``/``install.js``/``install.sh``, interpreter by
    extension — the same discovery shape as the versions scripts.
    """
    source = source.resolve()
    for name, interpreter in _INSTALL_SCRIPTS.items():
        if (source / name).is_file():
            return interpreter, source / name
    return None


def _run_install(
    install: tuple[str, Path],
    tmp: Path,
    staged: str,
    dest: Path,
    program: str,
    version: str,
    variables: dict | None,
) -> None:
    """Run the install script in TMP; non-zero exit fails with its stderr.

    Environment passes through plus the manifest ``variables`` plus the
    ssvd contract: ``PROGRAM``, ``VERSION``, ``DEST``, ``TMP``, ``ARCHIVE``
    (the staged archive's path), ``SSVD_HOME``. ``DEST`` is information
    only — the script works inside TMP; finalize owns dest. stdout is
    ignored.
    """
    interpreter, script = install
    env = {
        **os.environ,
        **(variables or {}),
        "PROGRAM": program,
        "VERSION": version,
        "DEST": str(dest),
        "TMP": str(tmp),
        "ARCHIVE": str(tmp / staged),
        "SSVD_HOME": str(home()),
    }
    proc = subprocess.run(
        [interpreter, str(script)],
        capture_output=True,
        text=True,
        env=env,
        cwd=str(tmp),
    )
    if proc.returncode != 0:
        raise SsvdError(
            f"install script failed for '{program}/{version}': {failed_detail(proc)}"
        )


def _archive_name(url: str, version: str) -> str:
    """The staged archive's name: the URL's basename, else ``<version>.part``.

    Install scripts switch on the archive's extension, so the staged copy
    carries a real name; a URL without a basename (or only ``.``/``..``)
    falls back to the ``.part`` name. The last path segment is taken
    directly — ``Path`` would drop trailing slashes and report the
    directory's own name.
    """
    tail = urllib.parse.urlsplit(url).path.rsplit("/", 1)[-1]
    if not tail or tail in (".", ".."):
        return f"{version}.part"
    return tail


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


def _finalize(tmp: Path, target: Path, dest: Path, pre_existed: bool) -> None:
    """Make ``dest/<version>`` complete and atomic.

    TMP becomes ``target`` (rename; ``shutil.move`` on cross-device). With
    ``--force`` over a pre-existing dir the old dir is swapped aside only
    at this point — any failure restores it untouched. finalize alone
    writes dest: the install script works inside TMP only.
    """
    if pre_existed:
        return _swap_aside(tmp, target, dest)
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


def _stage(console: Console, version: str, stage: str) -> None:
    """Announce one lifecycle stage on the console, before the phase runs."""
    console.write(f"fetching {version}: {stage}")


def _download(console: Console, version: str, url: str, part: Path) -> str:
    """Stream ``url`` into ``part``, hashing while writing; return the sha256.

    Announces the ``download`` stage and reports progress (see
    :class:`_ProgressReporter`). An existing ``.part`` is replaced; any
    failure discards the partial file. The sha256 check is the caller's
    (the ``verify`` stage).
    """
    part.parent.mkdir(parents=True, exist_ok=True)
    reporter = _ProgressReporter(console, version)
    reporter.start()
    request = urllib.request.Request(url, headers={"User-Agent": _USER_AGENT})
    digest = hashlib.sha256()
    try:
        with urllib.request.urlopen(request, timeout=_TIMEOUT) as response:
            _stream(response, part, digest, reporter)
    except urllib.error.HTTPError as err:
        part.unlink(missing_ok=True)
        raise SsvdError(f"download failed: HTTP {err.code} for {url}") from err
    except (urllib.error.URLError, OSError) as err:
        part.unlink(missing_ok=True)
        raise SsvdError(f"download failed: {err}") from err
    return digest.hexdigest()


def _stream(response, part: Path, digest, reporter: "_ProgressReporter") -> None:
    """Read ``response`` to the end: write + hash each chunk, feed progress."""
    total = _content_length(response)
    received = 0
    with part.open("wb") as out:
        while chunk := response.read(CHUNK_SIZE):
            digest.update(chunk)
            out.write(chunk)
            received += len(chunk)
            reporter.feed(received, total)


def _content_length(response) -> int | None:
    """The response's ``Content-Length`` as an int, or None when absent/bogus."""
    header = response.headers.get("Content-Length")
    return int(header) if header and header.isdigit() else None


class _ProgressReporter:
    """Download progress on the console — the only piece with mutable state.

    TTY: the ``download`` stage line updates in place, throttled to
    ``_PROGRESS_INTERVAL``, percent + sizes when the total is known and
    bytes-only otherwise. Non-TTY: one line per completed 10% milestone
    when the total is known, nothing otherwise.
    """

    def __init__(self, console: Console, version: str) -> None:
        self._console = console
        self._version = version
        self._tty = console.is_tty()
        self._last_update = 0.0
        self._next_milestone = 10

    def start(self) -> None:
        """Announce the ``download`` stage — in place on a TTY, as a line else."""
        if self._tty:
            self._console.progress(f"fetching {self._version}: download")
        else:
            _stage(self._console, self._version, "download")

    def feed(self, received: int, total: int | None) -> None:
        """Report progress after ``received`` bytes; ``total`` may be unknown."""
        if self._tty:
            self._update_in_place(received, total)
        elif total is not None:
            self._update_milestone(received, total)

    def _update_in_place(self, received: int, total: int | None) -> None:
        now = time.monotonic()
        if now - self._last_update < _PROGRESS_INTERVAL:
            return
        self._last_update = now
        self._console.progress(_progress_text(self._version, received, total))

    def _update_milestone(self, received: int, total: int) -> None:
        reached = (received * 100 // total) // 10 * 10
        if reached < self._next_milestone:
            return
        self._console.write(f"fetching {self._version}: download {reached}%")
        self._next_milestone = reached + 10


def _progress_text(version: str, received: int, total: int | None) -> str:
    """One in-place TTY download line: percent + sizes when known, bytes-only else."""
    if total:
        percent = received * 100 / total
        return (
            f"fetching {version}: download {percent:.1f}% "
            f"({human_bytes(received)} / {human_bytes(total)})"
        )
    return f"fetching {version}: download {human_bytes(received)}"


def _new_tmp(program: str, version: str) -> Path:
    """Fresh temp workspace under ``$SSVD_HOME/tmp`` (same filesystem as dest)."""
    root = tmp_root()
    root.mkdir(parents=True, exist_ok=True)
    return Path(tempfile.mkdtemp(prefix=f"{program}-{version}-", dir=root))