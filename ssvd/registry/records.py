"""Registration records — ``{program, source, mode}`` under ``$SSVD_HOME/configs``.

A record links ssvd to a program's source folder: ``pointer`` mode keeps
the user's folder in place (the git checkout is the source of truth);
``copy`` mode copies or extracts the tree into
``$SSVD_HOME/registered/<program>/``. Storage stays atomic (temp file +
``os.replace``) through :mod:`ssvd.registry.storage`.
"""

import json
import shutil
from pathlib import Path
from typing import TextIO

from ..errors import SsvdError
from ..paths import configs_dir, registered_dir
from ..utils import atomic_write

#: Record modes: the user's folder in place, or an ssvd-managed copy.
MODES = ("pointer", "copy")

_RECORD_KEYS = {"program", "source", "mode"}


def save_record(program: str, source: Path, mode: str) -> Path:
    """Validate and store the program's record atomically; returns its path."""
    if mode not in MODES:
        raise SsvdError(f"record mode must be one of {', '.join(MODES)}, got {mode!r}")
    record = {"program": program, "source": str(source), "mode": mode}

    def write(handle: TextIO) -> None:
        json.dump(record, handle, indent=2)
        handle.write("\n")

    return atomic_write(configs_dir(), f"{program}.json", write)


def load_record(program: str) -> dict:
    """Read ``configs/<program>.json`` as a record; anything wrong → :class:`SsvdError`.

    Unregistered, missing fields, unknown fields, a bad mode, or a legacy
    JSON config all fail loudly — the legacy config names the path so the
    user knows what to re-register.
    """
    path = configs_dir() / f"{program}.json"
    if not path.is_file():
        raise SsvdError(f"program '{program}' is not registered")
    try:
        record = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as err:
        raise SsvdError(f"record for '{program}' is not valid JSON: {err.msg}") from err
    if not isinstance(record, dict):
        raise SsvdError(f"record for '{program}' is not a JSON object")
    if not _RECORD_KEYS <= set(record):
        missing = sorted(_RECORD_KEYS - set(record))
        raise SsvdError(
            f"record for '{program}' is not a registration record "
            f"(missing {', '.join(missing)}); it is likely a legacy JSON "
            f"config — re-register the program folder: {path}"
        )
    unknown = sorted(set(record) - _RECORD_KEYS)
    if unknown:
        raise SsvdError(f"record for '{program}': unknown key(s): {', '.join(unknown)}")
    if record["mode"] not in MODES:
        raise SsvdError(f"record for '{program}': mode must be one of {', '.join(MODES)}")
    return record


def source_dir(record: dict, program: str) -> Path:
    """The program's source folder; a pointer whose folder is gone fails loudly."""
    source = Path(record["source"])
    if not source.is_dir():
        raise SsvdError(
            f"program '{program}': source folder is missing: {source} "
            "(moved or deleted?) — re-register it"
        )
    return source


def copy_tree(source: Path, program: str) -> Path:
    """Copy ``source`` into ``registered/<program>/`` (replacing any stale copy).

    Returns the managed copy's folder. Used for ``--copy`` folders and for
    extracted archives alike, so every copy-mode source has one home.
    """
    root = registered_dir()
    target = root / program
    if target.exists():
        shutil.rmtree(target)
    root.mkdir(parents=True, exist_ok=True)
    shutil.copytree(source, target)
    return target


def remove_copy(program: str) -> None:
    """Delete ``registered/<program>/`` if present (copy-mode housekeeping)."""
    shutil.rmtree(registered_dir() / program, ignore_errors=True)