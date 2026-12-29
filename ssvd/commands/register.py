"""The ``register`` command: validate, smoke-test, then store (all-or-nothing)."""

from argparse import Namespace

from ..console import Console
from ..errors import SsvdError
from ..registry import list_programs, save_config, validate_config
from ..versions import run_versions_step

from .common import read_config, seed_cache


def register(console: Console, args: Namespace) -> int:
    """Validate a config, smoke-test its source, then store it.

    All-or-nothing: the config is written only after the versions step runs
    cleanly (spec §5). The CLI ``program`` argument wins over the config's
    ``program`` field; the stored config is rewritten to match.
    """
    config = read_config(args.config)
    program = args.program if args.program else config.get("program")
    if not isinstance(program, str) or not program:
        raise SsvdError(
            "no program name: pass one as an argument or set 'program' in the config"
        )
    if args.program:
        config["program"] = args.program
    if program in list_programs():
        raise SsvdError(
            f"program '{program}' is already registered; unregister it first"
        )
    validate_config(config)
    pairs = run_versions_step(config, console)  # smoke test, before storing
    save_config(config)
    seed_cache(console, program, pairs)
    console.write(f"found {len(pairs)} versions")
    return 0