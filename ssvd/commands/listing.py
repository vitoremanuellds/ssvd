"""The ``list`` command: versions newest-first, or one summary line per program."""

from argparse import Namespace

from .. import cache
from ..console import Console
from ..errors import SsvdError
from ..pager import paginate, resolve_page_size
from ..pairs import Pair, natural_key, render_pair, sort_versions
from ..query import filter_pairs, parse_tag_groups
from ..registry import list_programs
from ..versions import run_versions_script

from .common import dest_for, resolve_program, seed_cache, version_dirs


def list_versions(console: Console, args: Namespace) -> int:
    """List versions newest-first, or one summary line per program.

    With a program: serve the cached pair stream (age line first),
    sorted newest-first in natural order, marking versions present in
    dest with ✓, then page; `--refresh` runs the versions script live
    instead and refreshes the cache. `--tag`/`--search` filter the
    stream (see :mod:`ssvd.query`) before paging. Without: a TTY opens
    a program picker first; non-TTY prints numbered dest-based
    one-liners (name + count + newest) — no network.
    """
    tag_groups = parse_tag_groups(args.tag)
    if args.program is None:
        return _list_all(console, args, tag_groups)
    if args.refresh:
        return _list_one(
            console, args.program, args.page_size, tag_groups, args.search
        )
    return _list_cached(
        console, args.program, args.page_size, tag_groups, args.search
    )


def _apply_query(
    pairs: list[Pair],
    tag_groups: list[list[str]],
    search: str | None,
    program: str,
) -> list[Pair]:
    """Filter a sorted stream; a query that matches nothing is an error.

    Without a query the stream passes through untouched — an empty
    stream stays an empty listing, not an error.
    """
    if not tag_groups and not search:
        return pairs
    filtered = filter_pairs(pairs, tag_groups, search)
    if not filtered:
        raise SsvdError(f"no versions match for '{program}'")
    return filtered


def _list_one(
    console: Console,
    program: str,
    page_size: int | None,
    tag_groups: list[list[str]],
    search: str | None,
) -> int:
    source, manifest = resolve_program(program)
    pairs = run_versions_script(
        source, program, console, manifest.get("variables")
    )
    seed_cache(console, program, pairs)  # cache the stream as emitted, raw
    pairs = sort_versions(pairs)  # sorting is display order, not cache order
    pairs = _apply_query(pairs, tag_groups, search, program)
    dest = dest_for(manifest, program)
    paginate(
        console,
        pairs,
        lambda p: render_pair(p, checkmark=(dest / p.version).is_dir()),
        page_size=resolve_page_size(console, page_size),
    )
    return 0


def _list_cached(
    console: Console,
    program: str,
    page_size: int | None,
    tag_groups: list[list[str]],
    search: str | None,
) -> int:
    """Serve the cached pair stream — no network, no versions script."""
    _, manifest = resolve_program(program)  # loud refusal when unregistered
    pairs = sort_versions(cache.load_versions(program))
    pairs = _apply_query(pairs, tag_groups, search, program)
    dest = dest_for(manifest, program)
    console.write(f"cached {cache.cache_age(program)} ago")
    paginate(
        console,
        pairs,
        lambda p: render_pair(p, checkmark=(dest / p.version).is_dir()),
        page_size=resolve_page_size(console, page_size),
    )
    return 0


def _list_all(
    console: Console, args: Namespace, tag_groups: list[list[str]]
) -> int:
    """Bare list: TTY picks a program first; non-TTY prints the summary."""
    programs = list_programs()
    if console.is_tty():
        return _list_pick(console, args, programs, tag_groups)
    rows = []
    for name in programs:
        _, manifest = resolve_program(name)
        dest = dest_for(manifest, name)
        versions = version_dirs(dest)
        newest = max(versions, key=lambda v: (natural_key(v), v)) if versions else "-"
        rows.append(f"{name}  {len(versions)}  {newest}")
    paginate(
        console, rows, str, page_size=resolve_page_size(console, args.page_size)
    )
    return 0


def _list_pick(
    console: Console,
    args: Namespace,
    programs: list[str],
    tag_groups: list[list[str]],
) -> int:
    """TTY bare list: pick a program, then list its versions.

    Cancel exits 0 silently — no action was requested. The pick lists
    from the cache, honoring `--refresh` and the query flags.
    """
    if not programs:
        console.write(
            "no programs registered; run 'ssvd register <name> <folder>'"
        )
        return 0
    picked = paginate(
        console,
        programs,
        str,
        page_size=resolve_page_size(console, args.page_size),
        allow_select=True,
    )
    if picked is None:
        return 0  # cancelled
    if args.refresh:
        return _list_one(console, picked, args.page_size, tag_groups, args.search)
    return _list_cached(
        console, picked, args.page_size, tag_groups, args.search
    )