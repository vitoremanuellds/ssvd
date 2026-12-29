"""Helpers shared by more than one command module.

One home for what the command families genuinely share: registration
resolution (record → source folder → manifest), dest resolution,
version-dir listing, and best-effort versions-cache seeding.
Command-private helpers stay in their own module.
"""

from pathlib import Path

from .. import cache
from ..console import Console
from ..pairs import Pair
from ..paths import expand, program_dest
from ..registry import load_manifest, load_record, source_dir
from ..utils import best_effort


def resolve_program(program: str) -> tuple[Path, dict]:
    """The program's source folder and validated manifest.

    Unregistered, missing record, missing source folder (a moved or
    deleted pointer — the error names the path), or an invalid manifest
    all fail loudly here, so every command shares one refusal path.
    """
    record = load_record(program)
    source = source_dir(record, program)
    manifest = load_manifest(source)
    return source, manifest


def dest_for(manifest: dict, program: str) -> Path:
    """The program's dest: the manifest's ``dest`` (expanded) or the default."""
    dest = manifest.get("dest")
    if isinstance(dest, str) and dest:
        return expand(dest)
    return program_dest(program)


def seed_cache(console: Console, program: str, pairs: list[Pair]) -> None:
    """Best-effort versions-cache write; failure warns, never fails the run."""
    best_effort(
        console,
        f"could not cache versions for '{program}'",
        lambda: cache.save_versions(program, pairs),
    )


def version_dirs(dest: Path) -> list[str]:
    """Version dir names in dest; dot-prefixed entries (like ``.parts``) skipped."""
    if not dest.is_dir():
        return []
    return [
        entry.name
        for entry in dest.iterdir()
        if entry.is_dir() and not entry.name.startswith(".")
    ]