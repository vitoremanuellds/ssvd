"""Registry record storage helpers — the ``configs/<program>.json`` files.

Records themselves are written and read by :mod:`ssvd.registry.records`
(atomically, via :mod:`ssvd.utils.atomic_write`); this module holds the
config-directory listing and deletion helpers that go with them.
"""

from pathlib import Path

from ..errors import SsvdError
from ..paths import configs_dir


def remove_config(program: str) -> Path:
    """Delete ``configs/<program>.json``; missing → :class:`SsvdError`."""
    path = configs_dir() / f"{program}.json"
    if not path.is_file():
        raise SsvdError(f"program '{program}' is not registered")
    path.unlink()
    return path


def list_programs() -> list[str]:
    """Sorted registered program names, derived from record filenames."""
    directory = configs_dir()
    if not directory.is_dir():
        return []
    return sorted(path.stem for path in directory.glob("*.json"))