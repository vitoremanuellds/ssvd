"""Helpers shared by more than one command module.

One home for what the command families genuinely share: config-file
reading, dest resolution, version-dir listing, and best-effort
versions-cache seeding. Command-private helpers stay in their own module.
"""

from pathlib import Path

from .. import cache
from ..console import Console
from ..errors import SsvdError
from ..pairs import Pair
from ..paths import expand, program_dest
from ..registry import read_json_object
from ..utils import best_effort


def read_config(path_str: str) -> dict:
    """Read a config file; missing, malformed, or non-object → :class:`SsvdError`."""
    path = Path(path_str).expanduser()
    if not path.is_file():
        raise SsvdError(f"config file not found: {path_str}")
    return read_json_object(path, "config file")


def seed_cache(console: Console, program: str, pairs: list[Pair]) -> None:
    """Best-effort versions-cache write; failure warns, never fails the run."""
    best_effort(
        console,
        f"could not cache versions for '{program}'",
        lambda: cache.save_versions(program, pairs),
    )


def dest_for(config: dict, program: str) -> Path:
    """The program's dest: the config's ``dest`` (expanded) or the default."""
    dest = config.get("dest")
    if isinstance(dest, str) and dest:
        return expand(dest)
    return program_dest(program)


def version_dirs(dest: Path) -> list[str]:
    """Version dir names in dest; dot-prefixed entries (like ``.parts``) skipped."""
    if not dest.is_dir():
        return []
    return [
        entry.name
        for entry in dest.iterdir()
        if entry.is_dir() and not entry.name.startswith(".")
    ]