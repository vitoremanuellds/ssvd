"""The ``fetch`` command: download and finalize a version (spec §4)."""

from argparse import Namespace

from ..console import Console
from ..fetch import fetch_program
from ..registry import load_config

from .common import dest_for


def fetch(console: Console, args: Namespace) -> int:
    """Download and finalize a version (spec §4); selection lives in :mod:`ssvd.fetch`."""
    config = load_config(args.program)
    dest = dest_for(config, args.program)
    return fetch_program(
        console,
        config,
        args.program,
        dest,
        version=args.version,
        fetch_all=args.all,
        force=args.force,
        refresh=args.refresh,
    )