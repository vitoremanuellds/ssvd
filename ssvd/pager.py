"""Line-based pager for version lists — copied from ssvs, adapted to the IO seam.

The ssvs helper is copied rather than redesigned (project convention: helpers
come from ssvs, not from new design); the one adaptation is where streams come
from: an injected ``Console`` instead of ``sys.std*`` parameters, so every
read/write goes through the seam and tests inject fakes.
"""

import os
import shutil
from typing import Any, Callable, Sequence

from .console import Console


def resolve_page_size(
    console: Console,
    value: int | None,
    *,
    interactive: bool | None = None,
    terminal_size: os.terminal_size | None = None,
) -> int:
    """Resolve the effective page size.

    - A negative ``value`` always raises ``ValueError`` (rejected, TTY or not).
    - Not interactive (default: ``console.is_tty()``) -> ``0``: callers print
      everything and never prompt.
    - ``value`` is ``None`` -> the terminal height from ``terminal_size``
      (default ``shutil.get_terminal_size()``, fallback 20 lines).
    - ``value`` is ``0`` -> ``0`` (paging off); ``value`` > 0 -> ``value``.
    """
    if value is not None and value < 0:
        raise ValueError(f"page size must be non-negative, got {value}")
    if interactive is None:
        interactive = console.is_tty()
    if not interactive:
        return 0
    if value is None:
        if terminal_size is None:
            terminal_size = shutil.get_terminal_size(fallback=(80, 20))
        return terminal_size.lines if terminal_size.lines > 0 else 20
    return value


def _hint(allow_select: bool, is_first: bool, is_last: bool) -> str:
    """Build the control-hint line printed after each page.

    ``[p] prev`` is omitted on the first page — it is a no-op there — so the
    hint only lists controls that actually do something.
    """
    parts = []
    if allow_select:
        parts.append("[n] select")
    if is_last:
        parts.append("[ENTER] done" if not allow_select else "[ENTER] cancel")
    else:
        parts.append("[ENTER] next")
    if not is_first:
        parts.append("[p] prev")
    parts.append("[q] quit")
    return " · ".join(parts)


def _print_items(output, items, render, start, stop):
    """Write ``items[start:stop]`` as ``"<n>. <render(item)>"`` numbered lines.

    ``stop`` is clamped to the end of ``items``; ``n`` is the global 1-based
    offset, so every page shows true indices.
    """
    for offset in range(start, min(stop, len(items))):
        output.write(f"{offset + 1}. {render(items[offset])}\n")


def _read_command(console, output, hint):
    """Write the hint and prompt, then read one command line from stdin.

    Returns the stripped command, or ``None`` on EOF. The prompt line is
    closed with a newline after the input.
    """
    output.write("\n")
    output.write(hint + "\n")
    output.write("\n")
    output.write("choice: ")
    output.flush()
    line = console.stdin.readline()
    output.write("\n")  # close the prompt line after the input
    if line == "":  # EOF
        return None
    return line.strip()


def paginate(
    console: Console,
    items: Sequence[Any],
    render: Callable[[Any], str],
    *,
    page_size: int,
    allow_select: bool = False,
) -> Any | None:
    """Page ``items`` to the console, reading line commands from its stdin.

    Each visible item is printed as ``"<n>. <render(item)>"`` where ``n`` is
    the global 1-based index; ``render`` returns the line body. Items are
    shown in the order given (callers pass them newest-first) — the pager
    never reorders.

    Line-based commands:
      - ENTER (empty line): next page; on the last page it ends (returns ``None``).
      - ``p``: previous page (no-op on the first page; never wraps).
      - ``q``: stop (returns ``None``).
      - a number: selects ``items[n-1]`` when ``allow_select`` is true and ``n``
        is in range; otherwise the current page is re-printed unchanged.
      - EOF or Ctrl-C: stop (returns ``None``).

    Returns the selected item, or ``None`` when stopped / cancelled / done —
    the pager makes no state change, so the caller decides what each exit
    means. ``page_size == 0`` prints every item without prompting and returns
    ``None``; a negative ``page_size`` raises ``ValueError``. Empty ``items``
    print nothing.
    """
    if page_size < 0:
        raise ValueError(f"page size must be non-negative, got {page_size}")
    output = console.stdout
    items = list(items)
    total = len(items)
    if total == 0:
        return None
    if page_size == 0:
        _print_items(output, items, render, 0, total)
        return None

    last_page = (total - 1) // page_size
    if last_page == 0 and not allow_select:
        # Everything fits on one page: print it and return — no hint, no wait.
        _print_items(output, items, render, 0, total)
        return None
    page = 0
    try:
        while True:
            start = page * page_size
            _print_items(output, items, render, start, start + page_size)
            hint = _hint(allow_select, page == 0, page >= last_page)
            command = _read_command(console, output, hint)
            if command is None:  # EOF
                return None
            if command == "":  # ENTER
                if page >= last_page:
                    return None
                page += 1
            elif command == "p":
                if page > 0:
                    page -= 1
            elif command == "q":
                return None
            elif allow_select and command.isdigit():
                index = int(command)
                if 1 <= index <= total:
                    return items[index - 1]
            # Unrecognized input (or a number without selection): the loop
            # re-prints the current page — no state change.
    except KeyboardInterrupt:
        return None