"""Program manifest — ``ssvd.toml`` parsing and validation.

A program folder carries a TOML manifest with the declarative bits only:
``program`` (required), ``dest`` and ``variables`` (optional). Pure checks
that raise :class:`SsvdError` on the first violation; the TOML grammar
itself is stdlib :mod:`tomllib`.
"""

import re
import tomllib
from pathlib import Path

from ..errors import SsvdError

#: Manifest file name inside a program folder.
MANIFEST_NAME = "ssvd.toml"

_MANIFEST_KEYS = {"program", "dest", "variables"}


def manifest_path(folder: Path) -> Path:
    """The manifest path inside a program folder."""
    return folder / MANIFEST_NAME


def load_manifest(folder: Path) -> dict:
    """Read and validate ``<folder>/ssvd.toml``; anything wrong → :class:`SsvdError`.

    Missing file, invalid TOML, or a schema violation all fail loudly,
    naming what was wrong. Returns the validated manifest dict.
    """
    path = manifest_path(folder)
    if not path.is_file():
        raise SsvdError(f"no '{MANIFEST_NAME}' in {folder}")
    try:
        with path.open("rb") as handle:
            manifest = tomllib.load(handle)
    except tomllib.TOMLDecodeError as err:
        raise SsvdError(f"'{path}' is not valid TOML: {err}") from err
    validate_manifest(manifest)
    return manifest


#: Program name: word chars, dot, dash; no path separators possible.
_PROGRAM_RE = re.compile(r"^[\w.-]+$")


def validate_program_name(program: str) -> None:
    """A program name is one safe path component of word chars/dot/dash."""
    if not program or ".." in program or not _PROGRAM_RE.match(program):
        raise SsvdError(
            f"program name has invalid characters: {program!r} "
            "(allowed: letters, digits, underscore, dot, dash)"
        )


def validate_manifest(manifest: object) -> None:
    """Raise :class:`SsvdError` on the first manifest violation; else return None.

    Unknown keys are rejected — typos in a manifest must fail loudly.
    """
    if not isinstance(manifest, dict):
        raise SsvdError(f"'{MANIFEST_NAME}' must be a TOML table")
    unknown = sorted(set(manifest) - _MANIFEST_KEYS)
    if unknown:
        raise SsvdError(f"{MANIFEST_NAME}: unknown key(s): {', '.join(unknown)}")
    program = manifest.get("program")
    if not isinstance(program, str) or not program:
        raise SsvdError(f"{MANIFEST_NAME}: 'program' is required (non-empty string)")
    if ".." in program:
        raise SsvdError(f"{MANIFEST_NAME}: 'program' must not contain '..': {program!r}")
    dest = manifest.get("dest")
    if dest is not None and (not isinstance(dest, str) or not dest):
        raise SsvdError(f"{MANIFEST_NAME}: 'dest' must be a non-empty string")
    variables = manifest.get("variables")
    if variables is not None and (
        not isinstance(variables, dict)
        or not all(isinstance(k, str) and isinstance(v, str) for k, v in variables.items())
    ):
        raise SsvdError(f"{MANIFEST_NAME}: 'variables' must map strings to strings")