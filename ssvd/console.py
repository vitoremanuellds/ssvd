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
        self._progress_open = False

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
        """Print one line to stdout, ending any open progress line first."""
        if self._progress_open:
            self._stdout.write("\n")
            self._progress_open = False
        self._stdout.write(message + "\n")

    def progress(self, message: str) -> None:
        """Overwrite the current stdout line in place (carriage return, no newline).

        The line stays open until the next :meth:`write` (or another
        :meth:`progress`) — ``write`` terminates it with a newline first.
        """
        self._progress_open = True
        self._stdout.write("\r" + message)
        self._stdout.flush()

    def error(self, message: str) -> None:
        """Print one runtime-error line to stderr, with the ``ssvd:`` prefix."""
        self._stderr.write(f"ssvd: {message}\n")

    def erase_block(self, lines: int) -> None:
        """Erase the ``lines`` lines above the cursor — the in-place redraw primitive.

        Moves the cursor up ``lines`` lines and erases from there to the end
        of the screen (exactly those lines), leaving the cursor at the top of
        the erased block. No-op when ``lines`` <= 0 or not a TTY.
        """
        if lines <= 0 or not self.is_tty():
            return
        self._stdout.write(f"\x1b[{lines}A\x1b[0J")
        self._stdout.flush()