"""The ``fetch`` command: download and finalize a version (spec §4)."""

from argparse import Namespace

from ..console import Console
from ..errors import SsvdError
from ..fetch import fetch_program
from ..pager import paginate, resolve_page_size
from ..query import parse_tag_groups
from ..registry import list_programs

from .common import dest_for, resolve_program


def fetch(console: Console, args: Namespace) -> int:
    """Download and finalize a version (spec §4); selection lives in :mod:`ssvd.fetch`."""
    program = args.program if args.program is not None else _pick_program(console)
    if program is None:
        return 0  # picker cancelled — no program, no fetch
    source, manifest = resolve_program(program)
    dest = dest_for(manifest, program)
    return fetch_program(
        console,
        program,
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


def _pick_program(console: Console) -> str | None:
    """Resolve a missing program argument: TTY picker, or print the list and fail.

    Mirrors the bare-``list`` picker: sorted registered programs, numbered
    pages, ``allow_select``. Returns ``None`` when the picker is cancelled.
    """
    programs = list_programs()
    if not programs:
        raise SsvdError("no programs registered; run 'ssvd register <name> <folder>'")
    if not console.is_tty():
        paginate(console, programs, str, page_size=0)
        raise SsvdError(
            "pass program for 'fetch' (interactive picker needs a terminal)"
        )
    return paginate(
        console,
        programs,
        str,
        page_size=resolve_page_size(console, None),
        allow_select=True,
        erase_on_select=True,  # the version picker should start on a clean screen
    )