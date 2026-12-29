"""The ``current`` command: version dirs present in dest, newest-first."""

from argparse import Namespace

from ..console import Console
from ..pairs import natural_key

from .common import dest_for, resolve_program, version_dirs


def current(console: Console, args: Namespace) -> int:
    """List the version dirs present in dest, newest-first, one per line.

    Same natural ordering as ``list``/``fetch`` indexes; dot-prefixed entries
    (``.parts``, swap-asides) never appear. Empty or missing dest → nothing.
    """
    _, manifest = resolve_program(args.program)
    dest = dest_for(manifest, args.program)
    names = sorted(
        version_dirs(dest), key=lambda name: (natural_key(name), name), reverse=True
    )
    for name in names:
        console.write(name)
    return 0