"""The ``unregister`` command: remove a program's config (dest only with --purge)."""

import shutil
from argparse import Namespace

from .. import cache
from ..console import Console
from ..registry import load_config, remove_config

from .common import dest_for


def unregister(console: Console, args: Namespace) -> int:
    """Remove a program's config; ``--purge`` also deletes its dest.

    The program's cache directory goes with it — ssvd-owned housekeeping
    metadata, dead without the config. Never deletes silently: every removal
    is reported; dest is untouched without ``--purge`` (downloads are the
    user's).
    """
    config = load_config(args.program)  # loud refusal when unregistered
    dest = dest_for(config, args.program)
    remove_config(args.program)
    cache.remove_program(args.program)
    console.write(f"unregistered {args.program}")
    if args.purge and dest.is_dir():
        shutil.rmtree(dest)
        console.write(f"purged {dest}")
    return 0