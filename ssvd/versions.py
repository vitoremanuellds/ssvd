"""Versions-script orchestration — normalized pairs out of the program folder.

:func:`run_versions_script` runs a program folder's ``versions.*`` script
once and returns its deduplicated pairs; every command's pair stream flows
through here.
"""

import os
import subprocess
from pathlib import Path

from .console import Console
from .errors import SsvdError
from .pairs import Pair, parse_pairs
from .utils import failed_detail

#: The fixed versions-script names, and the interpreter each runs under.
_VERSIONS_SCRIPTS = {
    "versions.py": "python3",
    "versions.js": "node",
    "versions.sh": "bash",
}


def run_versions_script(
    source: Path,
    program: str,
    console: Console,
    variables: dict | None = None,
) -> list[Pair]:
    """Run ``source``'s versions script once; return its deduplicated pairs.

    The script name is fixed (``versions.py``/``versions.js``/``versions.sh``,
    interpreter by extension); the environment passes through untouched, plus
    the manifest's ``variables``. The script fetches whatever it likes and
    prints the JSONL pair stream on stdout. Non-zero exit or an unparseable
    stream fails loudly with the script's stderr — no partial results.
    Duplicate versions: first occurrence wins, later ones dropped with a
    warning.
    """
    source = source.resolve()  # the script runs with cwd=source; keep it absolute
    script = next(
        (source / name for name in _VERSIONS_SCRIPTS if (source / name).is_file()),
        None,
    )
    if script is None:
        raise SsvdError(
            f"no versions script in {source} "
            "(expected versions.py, versions.js, or versions.sh)"
        )
    env = {**os.environ, **(variables or {})}
    proc = subprocess.run(
        [_VERSIONS_SCRIPTS[script.name], str(script)],
        capture_output=True,
        text=True,
        env=env,
        cwd=str(source),
    )
    if proc.returncode != 0:
        raise SsvdError(
            f"versions script failed for '{program}': {failed_detail(proc)}"
        )
    return _dedup(parse_pairs(proc.stdout), console)


def _dedup(pairs: list[Pair], console: Console) -> list[Pair]:
    """First occurrence wins; later duplicates dropped with a warning."""
    seen: set[str] = set()
    result: list[Pair] = []
    for pair in pairs:
        if pair.version in seen:
            console.error(
                f"duplicate version '{pair.version}' dropped (first source wins)"
            )
            continue
        seen.add(pair.version)
        result.append(pair)
    return result