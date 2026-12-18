"""Command handlers — one small function per CLI command.

v1 skeleton: every handler parses via ``cli`` and then raises
:class:`~ssvd.errors.SsvdError` (exit 1). Real logic lands per feature task.
"""

from argparse import Namespace

from .console import Console
from .errors import SsvdError


def _stub(name: str):
    def handler(console: Console, args: Namespace) -> int:
        raise SsvdError(f"{name} not implemented")

    return handler


register = _stub("register")
unregister = _stub("unregister")
list_versions = _stub("list")
fetch = _stub("fetch")
current = _stub("current")
check = _stub("check")