"""The ``register`` command: smoke-test a program folder, then link or copy it in.

All-or-nothing: the record is written only after the folder's versions
script runs cleanly and emits at least one pair. Folders register as
pointers by default (the checkout stays the source of truth); ``--copy``
and archive inputs copy or extract into ``registered/<program>/``.
"""

import shutil
import tempfile
from argparse import Namespace
from pathlib import Path

from ..console import Console
from ..errors import SsvdError
from ..paths import tmp_root
from ..registry import (
    ARCHIVE_SUFFIXES,
    copy_tree,
    extract_archive,
    list_programs,
    load_manifest,
    save_record,
    validate_program_name,
)
from ..versions import run_versions_script

from .common import seed_cache


def register(console: Console, args: Namespace) -> int:
    """Register a program folder, a ``--copy`` of it, or an archive of one.

    The CLI ``program`` argument wins over the manifest's ``program``
    field; neither present is an error. A duplicate program is refused.
    """
    path = Path(args.path).expanduser()
    if _is_archive(path):
        return _register_archive(console, args, path)
    if not path.is_dir():
        raise SsvdError(
            f"register needs a program folder or a "
            f"{'/'.join(ARCHIVE_SUFFIXES)} archive: {path}"
        )
    manifest = load_manifest(path)
    program = _program_name(args.program, manifest)
    _check_free(program)
    pairs = run_versions_script(path, program, console, manifest.get("variables"))
    _require_pairs(program, pairs)
    if args.copy:
        source, mode = copy_tree(path, program), "copy"
    else:
        source, mode = path.resolve(), "pointer"
    save_record(program, source, mode)
    seed_cache(console, program, pairs)
    console.write(f"found {len(pairs)} versions")
    return 0


def _register_archive(console: Console, args: Namespace, path: Path) -> int:
    """Extract into a staging workspace, then register it as a copy."""
    staging = Path(tempfile.mkdtemp(prefix="ssvd-register-", dir=_staging_root()))
    try:
        root = extract_archive(path, staging)
        manifest = load_manifest(root)
        program = _program_name(args.program, manifest)
        _check_free(program)
        pairs = run_versions_script(
            root, program, console, manifest.get("variables")
        )
        _require_pairs(program, pairs)
        save_record(program, copy_tree(root, program), "copy")
        seed_cache(console, program, pairs)
        console.write(f"found {len(pairs)} versions")
        return 0
    finally:
        shutil.rmtree(staging, ignore_errors=True)


def _staging_root() -> Path:
    """``$SSVD_HOME/tmp``, created on demand (mkdtemp needs an existing dir)."""
    root = tmp_root()
    root.mkdir(parents=True, exist_ok=True)
    return root


def _is_archive(path: Path) -> bool:
    return path.name.lower().endswith(ARCHIVE_SUFFIXES)


def _program_name(cli_program: str | None, manifest: dict) -> str:
    """CLI argument wins; otherwise the manifest's field (already validated)."""
    if cli_program:
        validate_program_name(cli_program)
        return cli_program
    return manifest["program"]


def _check_free(program: str) -> None:
    if program in list_programs():
        raise SsvdError(
            f"program '{program}' is already registered; unregister it first"
        )


def _require_pairs(program: str, pairs: list) -> None:
    if not pairs:
        raise SsvdError(f"versions script for '{program}' found no versions")