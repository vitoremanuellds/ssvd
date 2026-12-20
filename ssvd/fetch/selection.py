"""Version selection — resolve the fetch version argument(s) to pairs.

Mirrors ssvs ``use``: explicit name wins; an all-digit version that is not a
name is a 1-based newest-first index; no version → picker (TTY) or
list-and-fail (non-TTY); ``--all`` takes every missing version (``--force``
adds the existing ones). Pure selection — the per-version run lives in
:mod:`ssvd.fetch.lifecycle`.
"""

from pathlib import Path

from ..console import Console
from ..errors import SsvdError
from ..pager import paginate, resolve_page_size
from ..pairs import Pair, render_pair, safe_version


def _select(
    console: Console,
    program: str,
    pairs: list[Pair],
    dest: Path,
    version: str | None,
    fetch_all: bool,
    force: bool,
) -> list[Pair]:
    """Resolve the version argument(s) to pairs, newest-first."""
    if not pairs:
        raise SsvdError(f"no versions for '{program}'")
    if fetch_all:
        if version is not None:
            raise SsvdError("'--all' takes no version (mutually exclusive)")
        selected = [p for p in pairs if force or not (dest / p.version).is_dir()]
    elif version is None:
        selected = [_pick(console, program, pairs)]
    else:
        name = _resolve_name(pairs, version)
        if (dest / name).is_dir() and not force:
            raise SsvdError(f"version '{name}' already fetched; use --force")
        selected = [p for p in pairs if p.version == name]
    for pair in selected:
        safe_version(pair.version)
    return selected


def _resolve_name(pairs: list[Pair], version: str) -> str:
    """Explicit name wins; an all-digit non-name is a 1-based index (ssvs rule)."""
    names = [pair.version for pair in pairs]
    if version in names:
        return version
    if version.isdigit():
        index = int(version)
        if not 1 <= index <= len(names):
            raise SsvdError(f"index '{version}' out of range (1-{len(names)})")
        return names[index - 1]
    raise SsvdError(f"unknown version '{version}'")


def _pick(console: Console, program: str, pairs: list[Pair]) -> Pair:
    """No version arg: TTY picker, or print the list and fail (ssvs contract)."""
    if not console.is_tty():
        paginate(console, pairs, render_pair, page_size=0)
        raise SsvdError(
            f"pass version for '{program}' (interactive picker needs a terminal)"
        )
    picked = paginate(
        console,
        pairs,
        render_pair,
        page_size=resolve_page_size(console, None),
        allow_select=True,
    )
    if picked is None:
        raise SsvdError("cancelled")
    return picked