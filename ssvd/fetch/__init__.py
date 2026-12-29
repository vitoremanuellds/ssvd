"""Fetch lifecycle: selection, download, verify, install, finalize (spec §4).

One program at a time: resolve the version(s), stream each download into
``<dest>/.parts``, verify sha256 while writing, run the folder's optional
install script in TMP, then finalize atomically into ``<dest>/<version>``.
``dest/<version>`` appears only when complete. Verified
digests are recorded in the per-version cache (``ssvd.cache``) for ``check``.

Selection lives in :mod:`ssvd.fetch.selection`, the per-version run in
:mod:`ssvd.fetch.lifecycle`; the ``fetch_program`` orchestrator below is the
package's public API.
"""

from pathlib import Path

from .. import cache
from ..console import Console
from ..pairs import sort_versions
from ..query import apply_query
from ..utils import best_effort
from ..versions import run_versions_script

from .lifecycle import _fetch_one
from .selection import _select

__all__ = ["fetch_program"]


def fetch_program(
    console: Console,
    program: str,
    source: Path,
    dest: Path,
    variables: dict | None,
    *,
    version: str | None = None,
    fetch_all: bool = False,
    force: bool = False,
    refresh: bool = False,
    tag_groups: list[list[str]] | None = None,
    search: str | None = None,
) -> int:
    """Select from the cached versions stream (or live with ``refresh``),
    then fetch each selected version.

    ``--tag``/``--search`` filter the sorted stream before selection (the
    :mod:`ssvd.query` contract, shared with ``list``): the picker, the
    1-based index, and ``--all`` all see only the matches. Selection
    mirrors ssvs ``use``: explicit name wins; an all-digit version that is
    not a name is a 1-based newest-first index; no version → picker (TTY)
    or list-and-fail (non-TTY); ``--all`` takes every missing version
    (``--force`` adds the existing ones). Prints one ``fetched <version>``
    line per finalized version; ``--all`` is fail-fast.
    """
    if refresh:
        pairs = run_versions_script(source, program, console, variables)
        best_effort(
            console,
            f"could not cache versions for '{program}'",
            lambda: cache.save_versions(program, pairs),
        )
        pairs = sort_versions(pairs)  # cache keeps emitted order; selection sorts
    else:
        pairs = sort_versions(cache.load_versions(program))
    pairs = apply_query(pairs, tag_groups, search, program)
    for pair in _select(console, program, pairs, dest, version, fetch_all, force):
        _fetch_one(console, program, source, pair, dest, variables, force)
        console.write(f"fetched {pair.version}")
    return 0