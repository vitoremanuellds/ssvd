"""The ``check`` command: re-verify a stored archive against its digest."""

from argparse import Namespace

from ..check import check_version
from ..console import Console
from ..registry import load_config

from .common import dest_for


def check(console: Console, args: Namespace) -> int:
    """Re-verify a stored archive against the digest recorded at fetch time."""
    config = load_config(args.program)
    dest = dest_for(config, args.program)
    return check_version(console, args.program, args.version, dest)