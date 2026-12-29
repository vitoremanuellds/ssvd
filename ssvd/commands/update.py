"""The ``update`` command: refresh the versions cache from the source."""

from argparse import Namespace

from .. import cache
from ..console import Console
from ..errors import SsvdError
from ..registry import list_programs, load_config
from ..versions import run_versions_step


def update(console: Console, args: Namespace) -> int:
    """Refresh the cached versions stream from the source (apt-style update).

    With a program: refresh just it, failing loudly. Without: refresh
    every registered program, attempting each even if one fails;
    exit 1 if any failed.
    """
    if args.program:
        _update_one(console, args.program)
        return 0
    failed = False
    for program in list_programs():
        try:
            _update_one(console, program)
        except SsvdError as err:
            console.error(str(err))
            failed = True
    return 1 if failed else 0


def _update_one(console: Console, program: str) -> None:
    """Run the versions step live and replace the program's versions cache."""
    config = load_config(program)
    pairs = run_versions_step(config, console)
    try:
        cache.save_versions(program, pairs)
    except OSError as err:
        raise SsvdError(f"could not cache versions for '{program}': {err}") from err
    console.write(f"updated {program}: {len(pairs)} versions")