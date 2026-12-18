"""Command handlers — one small function per CLI command.

``register`` is implemented; the remaining handlers are v1 skeleton stubs
that raise :class:`~ssvd.errors.SsvdError` (exit 1) until their feature
tasks land.
"""

import json
from argparse import Namespace
from pathlib import Path

from .console import Console
from .errors import SsvdError
from .registry import list_programs, save_config, validate_config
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


def _stub(name: str):
    def handler(console: Console, args: Namespace) -> int:
        raise SsvdError(f"{name} not implemented")

    return handler


unregister = _stub("unregister")
list_versions = _stub("list")
fetch = _stub("fetch")
current = _stub("current")
check = _stub("check")