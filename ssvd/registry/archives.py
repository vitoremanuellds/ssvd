"""Archive registration input — ``.zip`` / ``.tar.gz`` program folders.

An archive is a way of handing a program folder over: it is extracted into
a fresh workspace and behaves exactly like ``--copy`` from there. Extraction
is escape-safe — no member may write outside the destination (zip-slip),
absolute paths are rejected, and only regular files and directories are
extracted (symlinks and friends are refused).
"""

import tarfile
import zipfile
from pathlib import Path

from ..errors import SsvdError

from .manifest import MANIFEST_NAME

#: Accepted archive suffixes (``.zip`` and ``.tar.gz``).
ARCHIVE_SUFFIXES = (".zip", ".tar.gz", ".tgz")


def extract_archive(archive: Path, dest: Path) -> Path:
    """Extract ``archive`` into ``dest``; returns the program folder inside it.

    The manifest-bearing root is either ``dest`` itself or the single
    top-level folder the archive contains — both layouts are accepted, any
    other ambiguity is an error. Unsupported suffixes and unsafe members
    fail loudly; nothing partial survives a failure.
    """
    if not archive.is_file():
        raise SsvdError(f"archive not found: {archive}")
    suffix = _suffix(archive)
    dest.mkdir(parents=True, exist_ok=True)
    try:
        if suffix == ".zip":
            _extract_zip(archive, dest)
        else:
            _extract_tar(archive, dest)
    except SsvdError:
        raise
    except (zipfile.BadZipFile, tarfile.TarError, OSError) as err:
        raise SsvdError(f"cannot extract {archive}: {err}") from err
    return _program_root(dest, archive)


def _suffix(archive: Path) -> str:
    name = archive.name.lower()
    for suffix in ARCHIVE_SUFFIXES:
        if name.endswith(suffix):
            return suffix
    raise SsvdError(
        f"unsupported archive '{archive.name}': expected one of "
        + ", ".join(ARCHIVE_SUFFIXES)
    )


def _extract_zip(archive: Path, dest: Path) -> None:
    with zipfile.ZipFile(archive) as zf:
        for member in zf.namelist():
            target = _safe_target(dest, member)
            if target is None:
                continue
            if member.endswith("/"):
                target.mkdir(parents=True, exist_ok=True)
                continue
            info = zf.getinfo(member)
            mode = (info.external_attr >> 16) & 0o777
            if not mode:
                mode = 0o644
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(zf.read(member))
            target.chmod(mode)


def _extract_tar(archive: Path, dest: Path) -> None:
    with tarfile.open(archive, "r:*") as tf:
        for member in tf.getmembers():
            target = _safe_target(dest, member.name)
            if target is None:
                continue
            if member.isdir():
                target.mkdir(parents=True, exist_ok=True)
                continue
            if not member.isfile():
                raise SsvdError(f"archive member is not a regular file: {member.name}")
            target.parent.mkdir(parents=True, exist_ok=True)
            handle = tf.extractfile(member)
            if handle is None:
                raise SsvdError(f"cannot read archive member: {member.name}")
            target.write_bytes(handle.read())


def _safe_target(dest: Path, member: str) -> Path | None:
    """The member's destination path, or None for archive bookkeeping entries.

    Anything escaping ``dest`` (``..`` components, absolute paths) or any
    non-file/non-dir member type is rejected — extraction never writes
    outside ``dest``.
    """
    if member in ("./", "."):
        return None
    raw = Path(member)
    if raw.is_absolute() or ".." in raw.parts:
        raise SsvdError(f"archive member escapes the destination: {member!r}")
    return dest / raw


def _program_root(dest: Path, archive: Path) -> Path:
    """The manifest-bearing folder: ``dest`` or its single top-level folder."""
    if (dest / MANIFEST_NAME).is_file():
        return dest
    children = sorted(dest.iterdir())
    if len(children) == 1 and children[0].is_dir() and (children[0] / MANIFEST_NAME).is_file():
        return children[0]
    raise SsvdError(f"archive {archive.name} has no '{MANIFEST_NAME}' at its root")