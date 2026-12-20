"""Fetch lifecycle: selection, download, verify, hooks, finalize (spec §4).

One program at a time: resolve the version(s), stream each download into
``<dest>/.parts``, verify sha256 while writing, then finalize atomically into
``<dest>/<version>``. ``dest/<version>`` appears only when complete. Verified
digests are recorded in the per-version cache (``ssvd.cache``) for ``check``.

Selection lives in :mod:`ssvd.fetch.selection`, the per-version run in
:mod:`ssvd.fetch.lifecycle`; the ``fetch_program`` orchestrator below is the
package's public API.
"""

from pathlib import Path

from ..console import Console
from ..pairs import sort_versions
from ..versions import run_versions_step

from .lifecycle import _fetch_one
from .selection import _select

__all__ = ["fetch_program"]


def fetch_program(
    console: Console,
    config: dict,
    program: str,
    dest: Path,
    *,
    version: str | None = None,
    fetch_all: bool = False,
    force: bool = False,
) -> int:
    """Run the versions step live, select, then fetch each selected version.

    Selection mirrors ssvs ``use``: explicit name wins; an all-digit version
    that is not a name is a 1-based newest-first index; no version → picker
    (TTY) or list-and-fail (non-TTY); ``--all`` takes every missing version
    (``--force`` adds the existing ones). Prints one ``fetched <version>``
    line per finalized version; ``--all`` is fail-fast.
    """
    pairs = sort_versions(run_versions_step(config, console))
    for pair in _select(console, program, pairs, dest, version, fetch_all, force):
        _fetch_one(console, config, program, pair, dest, force)
        console.write(f"fetched {pair.version}")
    return 0