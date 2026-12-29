"""Shared scaffolding for the commands tests — fixtures and a TTY console."""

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
