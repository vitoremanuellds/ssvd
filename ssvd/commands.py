"""Command handlers — one small function per CLI command.

Each handler maps one subcommand (spec §5) onto the modules that own its
work; ``cli.py`` parses and dispatches only.
"""

import shutil
from argparse import Namespace
from pathlib import Path

from . import cache
from .check import check_version
from .console import Console
from .errors import SsvdError
from .fetch import fetch_program
from .pager import paginate, resolve_page_size
from .pairs import Pair, natural_key, render_pair, sort_versions
from .paths import expand, program_dest
from .query import filter_pairs, parse_tag_groups
from .registry import (
    list_programs,
    load_config,
    read_json_object,
    remove_config,
    save_config,
    validate_config,
)
from .utils import best_effort
from .versions import run_versions_step


def register(console: Console, args: Namespace) -> int:
    """Validate a config, smoke-test its source, then store it.

    All-or-nothing: the config is written only after the versions step runs
    cleanly (spec §5). The CLI ``program`` argument wins over the config's
    ``program`` field; the stored config is rewritten to match.
    """
    config = _read_config(args.config)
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
    _seed_cache(console, program, pairs)
    console.write(f"found {len(pairs)} versions")
    return 0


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


def _seed_cache(console: Console, program: str, pairs: list[Pair]) -> None:
    """Best-effort versions-cache write; failure warns, never fails the run."""
    best_effort(
        console,
        f"could not cache versions for '{program}'",
        lambda: cache.save_versions(program, pairs),
    )


def _read_config(path_str: str) -> dict:
    """Read a config file; missing, malformed, or non-object → :class:`SsvdError`."""
    path = Path(path_str).expanduser()
    if not path.is_file():
        raise SsvdError(f"config file not found: {path_str}")
    return read_json_object(path, "config file")


def list_versions(console: Console, args: Namespace) -> int:
    """List versions newest-first, or one summary line per program.

    With a program: serve the cached pair stream (age line first),
    sorted newest-first in natural order, marking versions present in
    dest with ✓, then page; `--refresh` runs the versions step live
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
    config = load_config(program)
    pairs = run_versions_step(config, console)
    _seed_cache(console, program, pairs)  # cache the stream as emitted, raw
    pairs = sort_versions(pairs)  # sorting is display order, not cache order
    pairs = _apply_query(pairs, tag_groups, search, program)
    dest = _dest_for(config, program)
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
    """Serve the cached pair stream — no network, no versions step."""
    config = load_config(program)  # loud refusal when unregistered
    pairs = sort_versions(cache.load_versions(program))
    pairs = _apply_query(pairs, tag_groups, search, program)
    dest = _dest_for(config, program)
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
        dest = _dest_for(load_config(name), name)
        versions = _version_dirs(dest)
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
            "no programs registered; run 'ssvd register <name> <config.json>'"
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


def _dest_for(config: dict, program: str) -> Path:
    """The program's dest: the config's ``dest`` (expanded) or the default."""
    dest = config.get("dest")
    if isinstance(dest, str) and dest:
        return expand(dest)
    return program_dest(program)


def _version_dirs(dest: Path) -> list[str]:
    """Version dir names in dest; dot-prefixed entries (like ``.parts``) skipped."""
    if not dest.is_dir():
        return []
    return [
        entry.name
        for entry in dest.iterdir()
        if entry.is_dir() and not entry.name.startswith(".")
    ]


def fetch(console: Console, args: Namespace) -> int:
    """Download and finalize a version (spec §4); selection lives in :mod:`ssvd.fetch`."""
    config = load_config(args.program)
    dest = _dest_for(config, args.program)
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


def check(console: Console, args: Namespace) -> int:
    """Re-verify a stored archive against the digest recorded at fetch time."""
    config = load_config(args.program)
    dest = _dest_for(config, args.program)
    return check_version(console, args.program, args.version, dest)


def unregister(console: Console, args: Namespace) -> int:
    """Remove a program's config; ``--purge`` also deletes its dest.

    The program's cache directory goes with it — ssvd-owned housekeeping
    metadata, dead without the config. Never deletes silently: every removal
    is reported; dest is untouched without ``--purge`` (downloads are the
    user's).
    """
    config = load_config(args.program)  # loud refusal when unregistered
    dest = _dest_for(config, args.program)
    remove_config(args.program)
    cache.remove_program(args.program)
    console.write(f"unregistered {args.program}")
    if args.purge and dest.is_dir():
        shutil.rmtree(dest)
        console.write(f"purged {dest}")
    return 0


def current(console: Console, args: Namespace) -> int:
    """List the version dirs present in dest, newest-first, one per line.

    Same natural ordering as ``list``/``fetch`` indexes; dot-prefixed entries
    (``.parts``, swap-asides) never appear. Empty or missing dest → nothing.
    """
    config = load_config(args.program)
    dest = _dest_for(config, args.program)
    names = sorted(
        _version_dirs(dest), key=lambda name: (natural_key(name), name), reverse=True
    )
    for name in names:
        console.write(name)
    return 0