"""Registry config storage — one JSON file per program under
``$SSVD_HOME/configs``, written atomically (temp file + ``os.replace``).
"""

import json
from pathlib import Path
from typing import TextIO

from ..errors import SsvdError
from ..paths import configs_dir
from ..utils import atomic_write

from .validation import validate_config


def save_config(config: dict) -> Path:
    """Validate and store atomically at ``configs/<program>.json``.

    Storage goes through :func:`ssvd.utils.atomic_write` (temp file in the
    configs dir + ``os.replace``; ``configs/`` created as needed). Returns
    the stored path.
    """
    validate_config(config)
    program = config["program"]

    def write(handle: TextIO) -> None:
        json.dump(config, handle, indent=2)
        handle.write("\n")

    return atomic_write(configs_dir(), f"{program}.json", write)


def read_json_object(path: Path, label: str) -> dict:
    """The parse ladder for a JSON-object file: malformed or non-object →
    :class:`SsvdError` naming ``label``. Missing-file checks stay with the
    callers — their messages name different things (a program vs a config
    path).
    """
    try:
        obj = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as err:
        raise SsvdError(f"{label} is not valid JSON: {err.msg}") from err
    if not isinstance(obj, dict):
        raise SsvdError(f"{label} is not a JSON object")
    return obj


def load_config(program: str) -> dict:
    """Read ``configs/<program>.json``; missing or malformed → :class:`SsvdError`."""
    path = configs_dir() / f"{program}.json"
    if not path.is_file():
        raise SsvdError(f"program '{program}' is not registered")
    return read_json_object(path, f"config for '{program}'")


def remove_config(program: str) -> Path:
    """Delete ``configs/<program>.json``; missing → :class:`SsvdError`."""
    path = configs_dir() / f"{program}.json"
    if not path.is_file():
        raise SsvdError(f"program '{program}' is not registered")
    path.unlink()
    return path


def list_programs() -> list[str]:
    """Sorted registered program names, derived from config filenames."""
    directory = configs_dir()
    if not directory.is_dir():
        return []
    return sorted(path.stem for path in directory.glob("*.json"))