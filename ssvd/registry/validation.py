"""Registry config schema validation.

Validation mirrors the spec §3 schema: pure checks that raise
:class:`SsvdError` on the first violation and never touch the filesystem.
Storage lives in :mod:`ssvd.registry.storage`.
"""

import re

from ..errors import SsvdError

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