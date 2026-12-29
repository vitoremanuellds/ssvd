"""CLI surface: build the argparse parser and dispatch to command handlers.

``cli`` owns no command logic — handlers live in :mod:`ssvd.commands` and
receive a :class:`~ssvd.console.Console` (the IO seam).
"""

import argparse

from . import commands
from .console import Console
from .errors import SsvdError


def _non_negative_int(value: str) -> int:
    """argparse type: non-negative int, else a usage error (exit 2)."""
    try:
        number = int(value)
    except ValueError:
        raise argparse.ArgumentTypeError(f"invalid integer: {value!r}")
    if number < 0:
        raise argparse.ArgumentTypeError(
            f"page size must be non-negative, got {number}"
        )
    return number


def build_parser() -> argparse.ArgumentParser:
    """The full ssvd command surface (spec §5)."""
    parser = argparse.ArgumentParser(
        prog="ssvd",
        description="Simple Software Version Downloader.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser(
        "register", help="register a program folder (or a zip/tar.gz of one)"
    )
    p.add_argument(
        "program",
        nargs="?",
        help="program name; omit to use the manifest's 'program' field",
    )
    p.add_argument("path", help="program folder, or a .zip/.tar.gz archive of one")
    p.add_argument(
        "--copy",
        action="store_true",
        help="copy the folder into $SSVD_HOME instead of a pointer record",
    )

    p = sub.add_parser("update", help="refresh cached versions from the source")
    p.add_argument("program", nargs="?", help="omit to update every registered program")

    p = sub.add_parser("unregister", help="remove a program's registration record")
    p.add_argument("program")
    p.add_argument(
        "--purge", action="store_true", help="also delete the destination folder"
    )

    p = sub.add_parser("list", help="list available versions, newest first")
    p.add_argument("program", nargs="?", help="omit to list all programs")
    p.add_argument(
        "--page-size", type=_non_negative_int, default=None, help="0 prints everything"
    )
    p.add_argument(
        "--refresh",
        action="store_true",
        help="run the versions script live and refresh the cache (default: use the cache)",
    )
    p.add_argument(
        "--tag",
        action="append",
        metavar="GROUP",
        help="comma-separated tag tokens (OR within one group); repeat to AND "
        "groups; substring match against the pair's tags",
    )
    p.add_argument(
        "--search", help="case-insensitive substring of the version to keep"
    )

    p = sub.add_parser("fetch", help="download and finalize a version")
    p.add_argument(
        "program",
        nargs="?",
        help="omit to pick from the registered programs (TTY)",
    )
    p.add_argument("version", nargs="?", help="version name or 1-based list index")
    p.add_argument("--all", action="store_true", help="fetch every missing version")
    p.add_argument("--force", action="store_true", help="re-download existing ones")
    p.add_argument(
        "--refresh",
        action="store_true",
        help="run the versions script live and refresh the cache (default: use the cache)",
    )
    p.add_argument(
        "--tag",
        action="append",
        metavar="GROUP",
        help="comma-separated tag tokens (OR within one group); repeat to AND "
        "groups; substring match against the pair's tags",
    )
    p.add_argument(
        "--search", help="case-insensitive substring of the version to keep"
    )

    p = sub.add_parser("current", help="show versions present in the destination")
    p.add_argument("program")

    p = sub.add_parser("check", help="verify stored sha256 digests")
    p.add_argument("program")
    p.add_argument("version")

    return parser


_HANDLERS = {
    "register": commands.register,
    "update": commands.update,
    "unregister": commands.unregister,
    "list": commands.list_versions,
    "fetch": commands.fetch,
    "current": commands.current,
    "check": commands.check,
}


def main(argv: list[str] | None = None, console: Console | None = None) -> int:
    """Dispatch one CLI invocation; returns the exit code.

    0 success · 1 runtime error (``ssvd: <message>`` on stderr) ·
    2 usage error (argparse default).
    """
    console = console if console is not None else Console()
    args = build_parser().parse_args(argv)
    try:
        return _HANDLERS[args.command](console, args)
    except SsvdError as err:
        console.error(str(err))
        return 1