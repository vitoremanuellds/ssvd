"""Registry config schema validation and atomic storage.

Validation mirrors the spec §3 schema; storage writes one JSON file per
program under ``$SSVD_HOME/configs/<program>.json`` atomically (temp file +
``os.replace``).
"""

import json
import re
from pathlib import Path
from typing import TextIO

from .errors import SsvdError
from .paths import configs_dir
from .utils import atomic_write

#: Program name: word chars, dot, dash; no path separators possible.
_PROGRAM_RE = re.compile(r"^[\w.-]+$")

#: Valid ``versions.use`` interpreters.
USE_VALUES = ("bash", "python", "js")

_TOP_KEYS = {"program", "versions", "dest", "before", "after", "variables"}
_VERSIONS_KEYS = {"use", "before", "url", "after"}


def validate_config(config: object) -> None:
    """Raise :class:`SsvdError` on the first schema violation; else return None.

    Unknown keys are rejected — typos in a config must fail loudly.
    """
    if not isinstance(config, dict):
        raise SsvdError("config must be a JSON object")
    _reject_unknown(config, _TOP_KEYS, "config")
    _validate_program(config.get("program"))
    versions = config.get("versions")
    if not isinstance(versions, dict):
        raise SsvdError("config: 'versions' is required (object)")
    _validate_versions(versions)
    dest = config.get("dest")
    if dest is not None and not isinstance(dest, str):
        raise SsvdError("config: 'dest' must be a string")
    _validate_string_list(config.get("before"), "config: 'before'")
    _validate_string_list(config.get("after"), "config: 'after'")
    variables = config.get("variables")
    if variables is not None:
        if not isinstance(variables, dict) or not all(
            isinstance(k, str) and isinstance(v, str) for k, v in variables.items()
        ):
            raise SsvdError("config: 'variables' must map strings to strings")


def _validate_program(program: object) -> None:
    if not isinstance(program, str) or not program:
        raise SsvdError("config: 'program' is required (non-empty string)")
    if ".." in program:
        raise SsvdError(f"config: 'program' must not contain '..': {program!r}")
    if not _PROGRAM_RE.match(program):
        raise SsvdError(
            f"config: 'program' has invalid characters: {program!r} "
            "(allowed: letters, digits, underscore, dot, dash)"
        )


def _validate_versions(versions: dict) -> None:
    _reject_unknown(versions, _VERSIONS_KEYS, "versions")
    validate_versions_step(versions)


def validate_versions_step(versions: dict) -> None:
    """Content checks for one ``versions`` step — the single implementation
    shared by registration-time validation (:func:`_validate_versions`) and
    the versions-step run (:func:`ssvd.versions.run_versions_step`), so the
    two cannot drift.

    Unknown-key rejection is deliberately *not* included: that is
    registration-time schema enforcement, while a run tolerates extra keys
    (e.g. step-level ``variables``).
    """
    use = versions.get("use", "bash")
    if use not in USE_VALUES:
        raise SsvdError(
            f"versions: 'use' must be one of {', '.join(USE_VALUES)}, got {use!r}"
        )
    _validate_string_list(versions.get("before"), "versions: 'before'")
    _validate_string_list(versions.get("after"), "versions: 'after'")
    url = versions.get("url")
    if url is not None:
        if isinstance(url, str):
            raise SsvdError("versions: 'url' must be a list of urls, not a string")
        if not isinstance(url, list) or not all(
            isinstance(u, str) and u for u in url
        ):
            raise SsvdError("versions: 'url' must be a list of non-empty strings")
    if url is None and versions.get("after") is None:
        raise SsvdError("versions: needs 'url', 'after', or both")


def _reject_unknown(obj: dict, allowed: set[str], prefix: str) -> None:
    unknown = sorted(set(obj) - allowed)
    if unknown:
        raise SsvdError(f"{prefix}: unknown config key(s): {', '.join(unknown)}")


def _validate_string_list(value: object, label: str) -> None:
    if value is None:
        return
    if not isinstance(value, list) or not all(isinstance(item, str) for item in value):
        raise SsvdError(f"{label} must be a list of strings")


# --------------------------------------------------------------------------
# Storage — one JSON file per program under <home>/configs, atomic writes
# --------------------------------------------------------------------------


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