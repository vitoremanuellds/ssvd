"""Filesystem paths for ssvd, all rooted at $SSVD_HOME (or ~/.ssvd)."""

import os
from pathlib import Path


def home() -> Path:
    """Base directory: $SSVD_HOME if set, else ~/.ssvd (~-expanded)."""
    override = os.environ.get("SSVD_HOME")
    if override:
        return Path(override).expanduser()
    return Path("~/.ssvd").expanduser()


def configs_dir() -> Path:
    """Registry directory: <home>/configs."""
    return home() / "configs"


def program_dest(program: str) -> Path:
    """Default destination for a program: <home>/programs/<program>."""
    return home() / "programs" / program


def parts_dir(dest: Path) -> Path:
    """In-flight download dir for a dest: <dest>/.parts (hidden from listings)."""
    return dest / ".parts"


def tmp_root() -> Path:
    """Root for fetch temp workspaces: <home>/tmp (same filesystem as .parts)."""
    return home() / "tmp"


def cache_root() -> Path:
    """Root for cached fetch metadata: <home>/cache."""
    return home() / "cache"


def program_dir(program: str) -> Path:
    """Cache directory for a program: <home>/cache/<program>."""
    return cache_root() / program


def registered_dir() -> Path:
    """Copy-mode program sources: <home>/registered/<program>."""
    return home() / "registered"


def expand(path: str) -> Path:
    """Expand ``~`` in a config-supplied path."""
    return Path(path).expanduser()