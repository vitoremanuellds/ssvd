"""The ``check`` command: re-verify a stored archive against its digest."""

from argparse import Namespace

from ..check import check_version
from ..console import Console

from .common import dest_for, resolve_program


def check(console: Console, args: Namespace) -> int:
    """Re-verify a stored archive against the digest recorded at fetch time."""
    _, manifest = resolve_program(args.program)
    dest = dest_for(manifest, args.program)
    return check_version(console, args.program, args.version, dest)