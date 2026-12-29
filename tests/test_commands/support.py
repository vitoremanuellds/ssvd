"""Shared scaffolding for the commands tests — fixtures and a TTY console."""

import json
from pathlib import Path

from ssvd.console import Console


class _TTYConsole(Console):
    """Console over fake streams that reports itself a TTY."""

    def is_tty(self) -> bool:
        return True


PAIRS = [
    {"version": "b1", "url": "https://example.com/b1.tar.gz"},
    {"version": "b2", "url": "https://example.com/b2.tar.gz"},
]

PAIRS_RICH = [
    {
        "version": "v1.9",
        "url": "https://example.com/v1.9.tar.gz",
        "date": "2026-01-01",
        "tags": ["stable"],
    },
    {
        "version": "v1.10",
        "url": "https://example.com/v1.10.tar.gz",
        "date": "2026-01-02",
        "tags": ["rc", "nightly"],
    },
]

_VERSIONS_SCRIPT = """\
import json

for pair in {pairs!r}:
    print(json.dumps(pair))
"""

_VERSIONS_SCRIPT_WITH_ENV = """\
import json, os

print(json.dumps({"version": os.environ["FIXTURE_VERSION"],
                  "url": os.environ["FIXTURE_URL"]}))
"""


def make_folder(
    home: Path,
    name: str = "prog",
    pairs: list[dict] | None = None,
    *,
    dest: str | None = None,
    variables: dict | None = None,
    env_script: bool = False,
) -> Path:
    """A hermetic program folder: ``ssvd.toml`` + a ``versions.py``.

    The versions script prints ``pairs`` (default :data:`PAIRS`) as the
    JSONL pair stream; ``env_script`` instead prints one pair from the
    ``FIXTURE_VERSION``/``FIXTURE_URL`` environment (exercising manifest
    variables without any network).
    """
    folder = home / "folders" / name
    folder.mkdir(parents=True, exist_ok=True)
    lines = [f'program = "prog"']
    if dest is not None:
        lines.append(f'dest = "{dest}"')
    if variables is not None:
        lines.append("[variables]")
        for key, value in variables.items():
            lines.append(f'{key} = "{value}"')
    (folder / "ssvd.toml").write_text("\n".join(lines) + "\n")
    if env_script:
        body = _VERSIONS_SCRIPT_WITH_ENV
    else:
        body = _VERSIONS_SCRIPT.format(pairs=PAIRS if pairs is None else pairs)
    (folder / "versions.py").write_text(body)
    return folder