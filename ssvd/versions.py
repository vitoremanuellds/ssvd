"""Versions-step orchestrator — config in, normalized pairs out."""

import json

from .console import Console
from .errors import SsvdError
from .glue import assemble
from .pairs import Pair, parse_pairs
from .paths import program_dest
from .registry import validate_versions_step
from .scripts import run_script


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