"""Command handlers — one module per command family.

Each module owns one CLI command (spec §5) and maps it onto the modules
that own its work; ``cli.py`` parses and dispatches only. The package's
public API is the seven handler functions, re-exported here so callers
(``cli.py``, tests) keep importing from ``ssvd.commands`` unchanged.
"""

from .check import check
from .current import current
from .fetch import fetch
from .listing import list_versions
from .register import register
from .unregister import unregister
from .update import update

__all__ = [
    "register",
    "update",
    "list_versions",
    "fetch",
    "check",
    "unregister",
    "current",
]