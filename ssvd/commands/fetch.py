"""The ``fetch`` command: download and finalize a version (spec §4)."""

from argparse import Namespace

from ..console import Console
from ..fetch import fetch_program
from ..query import parse_tag_groups

from .common import dest_for, resolve_program


def fetch(console: Console, args: Namespace) -> int:
    """Download and finalize a version (spec §4); selection lives in :mod:`ssvd.fetch`."""
    source, manifest = resolve_program(args.program)
    dest = dest_for(manifest, args.program)
    return fetch_program(
        console,
        args.program,
        source,
        dest,
        manifest.get("variables"),
        version=args.version,
        fetch_all=args.all,
        force=args.force,
        refresh=args.refresh,
        tag_groups=parse_tag_groups(args.tag),
        search=args.search,
    )