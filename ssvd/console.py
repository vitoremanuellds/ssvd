"""Console — the single owner of ssvd's stdin/stdout/stderr and TTY detection.

Every other module receives a ``Console`` instance and never touches the
streams directly (project convention: dedicated IO seam).
"""

import sys
from typing import TextIO


class Console:
    """Reads/writes the three streams; tests inject fakes."""

    def __init__(
        self,
        stdin: TextIO | None = None,
        stdout: TextIO | None = None,
        stderr: TextIO | None = None,
    ) -> None:
        self._stdin = stdin if stdin is not None else sys.stdin
        self._stdout = stdout if stdout is not None else sys.stdout
        self._stderr = stderr if stderr is not None else sys.stderr

    @property
    def stdin(self) -> TextIO:
        return self._stdin

    @property
    def stdout(self) -> TextIO:
        return self._stdout

    @property
    def stderr(self) -> TextIO:
        return self._stderr

    def is_tty(self) -> bool:
        """True only when both stdin and stdout are terminals."""
        return self._stdin.isatty() and self._stdout.isatty()

    def write(self, message: str = "") -> None:
        """Print one line to stdout."""
        self._stdout.write(message + "\n")

    def error(self, message: str) -> None:
        """Print one runtime-error line to stderr, with the ``ssvd:`` prefix."""
        self._stderr.write(f"ssvd: {message}\n")