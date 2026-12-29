"""Versions-step orchestration — normalized pairs out of the program's script.

Two seams live here while the script-folder migration lands:
:func:`run_versions_script` runs a program folder's ``versions.*`` script
directly (the current format); :func:`run_versions_step` is the legacy
JSON-config seam, unreferenced by commands and deleted with the glue layer.
"""

import json
import os
import subprocess
from pathlib import Path

from .console import Console
from .errors import SsvdError
from .glue import assemble
from .pairs import Pair, parse_pairs
from .paths import program_dest
from .registry import validate_versions_step
from .scripts import run_script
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


def run_versions_step(config: dict, console: Console) -> list[Pair]:
    """Run the config's ``versions`` step and return its normalized pairs.

    One script (before + fetch glue + after) runs in one subprocess in the
    ``use`` interpreter; its stdout is the pair stream. Duplicate versions
    across sources: first occurrence (url order) wins, later ones dropped
    with a warning (spec §3.1).
    """
    program = config.get("program")
    if not isinstance(program, str) or not program:
        raise SsvdError("config has no 'program'")
    step = config.get("versions")
    if not isinstance(step, dict):
        raise SsvdError(f"no 'versions' step in config for '{program}'")

    validate_versions_step(step)
    use = step.get("use", "bash")
    before = step.get("before") or []
    after = step.get("after")
    urls = step.get("url", [])

    env_extra = {
        "SSVD_URLS": "\n".join(urls),
        "SSVD_VARIABLES": json.dumps(
            {**(config.get("variables") or {}), **(step.get("variables") or {})}
        ),
        "SSVD_PROGRAM": program,
        "SSVD_DEST": str(program_dest(program)),
    }
    script = assemble(use, before, after)
    stdout = run_script(use, script, env_extra)
    return _dedup(parse_pairs(stdout), console)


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