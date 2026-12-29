"""The ``unregister`` command: remove a program's record (dest only with --purge)."""

import shutil
from argparse import Namespace

from .. import cache
from ..console import Console
from ..errors import SsvdError
from ..paths import program_dest
from ..registry import load_record, remove_config, remove_copy

from .common import dest_for, resolve_program


def unregister(console: Console, args: Namespace) -> int:
    """Remove a program's record; ``--purge`` also deletes its dest.

    The program's cache directory goes with it — ssvd-owned housekeeping
    metadata, dead without the record. A pointer's source folder is the
    user's own tree and is never touched; a copy-mode source (the
    ``registered/`` tree) goes with the record. dest is untouched without
    ``--purge`` (downloads are the user's).
    """
    record = load_record(args.program)  # loud refusal when unregistered
    try:
        _, manifest = resolve_program(args.program)
        dest = dest_for(manifest, args.program)
    except SsvdError:
        # a moved/deleted pointer still unregisters — fall back to the
        # default dest so --purge still finds real downloads
        dest = program_dest(args.program)
    remove_config(args.program)
    cache.remove_program(args.program)
    if record["mode"] == "copy":
        remove_copy(args.program)
    console.write(f"unregistered {args.program}")
    if args.purge and dest.is_dir():
        shutil.rmtree(dest)
        console.write(f"purged {dest}")
    return 0