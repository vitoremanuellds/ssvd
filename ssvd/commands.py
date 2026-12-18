"""Command handlers — one small function per CLI command.

``register``, ``list``, and ``fetch`` are implemented; the remaining handlers
are v1 skeleton stubs that raise :class:`~ssvd.errors.SsvdError` (exit 1)
until their feature tasks land.
"""

import json
from argparse import Namespace
from pathlib import Path

from .console import Console
from .errors import SsvdError
from .fetch import fetch_program
from .pager import paginate, resolve_page_size
from .pairs import Pair, natural_key, sort_versions
from .paths import expand, program_dest
from .registry import list_programs, load_config, save_config, validate_config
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
    console.write(f"found {len(pairs)} versions")
    return 0


def _read_config(path_str: str) -> dict:
    """Read a config file; missing, malformed, or non-object → :class:`SsvdError`."""
    path = Path(path_str).expanduser()
    if not path.is_file():
        raise SsvdError(f"config file not found: {path_str}")
    try:
        config = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as err:
        raise SsvdError(f"config file is not valid JSON: {err.msg}") from err
    if not isinstance(config, dict):
        raise SsvdError("config file must contain a JSON object")
    return config


def list_versions(console: Console, args: Namespace) -> int:
    """List versions newest-first, or one summary line per program.

    With a program: run its versions step once, sort newest-first in natural
    order, mark versions present in dest with ✓, then page. Without: numbered
    dest-based one-liners (name + count + newest) — no network.
    """
    if args.program is None:
        return _list_all(console, args)
    return _list_one(console, args.program, args.page_size)


def _list_one(console: Console, program: str, page_size: int | None) -> int:
    config = load_config(program)
    pairs = sort_versions(run_versions_step(config, console))
    dest = _dest_for(config, program)
    paginate(
        console,
        pairs,
        _render_pair(dest),
        page_size=resolve_page_size(console, page_size),
    )
    return 0


def _list_all(console: Console, args: Namespace) -> int:
    rows = []
    for name in list_programs():
        dest = _dest_for(load_config(name), name)
        versions = _version_dirs(dest)
        newest = max(versions, key=lambda v: (natural_key(v), v)) if versions else "-"
        rows.append(f"{name}  {len(versions)}  {newest}")
    paginate(
        console, rows, str, page_size=resolve_page_size(console, args.page_size)
    )
    return 0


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


def _render_pair(dest: Path):
    """Line renderer: version, date, tags, and ✓ when in dest."""

    def render(pair: Pair) -> str:
        parts = [pair.version]
        if pair.date:
            parts.append(pair.date)
        if pair.tags:
            parts.append(",".join(pair.tags))
        if (dest / pair.version).is_dir():
            parts.append("✓")
        return "  ".join(parts)

    return render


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
    )


def _stub(name: str):
    def handler(console: Console, args: Namespace) -> int:
        raise SsvdError(f"{name} not implemented")

    return handler


unregister = _stub("unregister")
current = _stub("current")
check = _stub("check")