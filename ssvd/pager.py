"""Line-based pager for version lists — copied from ssvs, then adapted.

The ssvs helper is copied rather than redesigned (project convention: helpers
come from ssvs, not from new design). Deliberate adaptations: streams come
from an injected ``Console`` instead of ``sys.std*`` parameters, the default
page size is a fixed ``DEFAULT_PAGE_SIZE`` rather than the terminal height,
and a number in a plain (non-select) listing cancels instead of re-printing
the page.
"""

from typing import Any, Callable, Sequence

from .console import Console

#: Default page size when the caller does not pass ``--page-size``.
DEFAULT_PAGE_SIZE = 10

#: Lines one page cycle prints around the items: blank, hint, blank, and
#: the prompt line (the terminal's echo of the typed input closes it).
_CYCLE_FRAMING_LINES = 4


def resolve_page_size(
    console: Console,
    value: int | None,
    *,
    interactive: bool | None = None,
) -> int:
    """Resolve the effective page size.

    - A negative ``value`` always raises ``ValueError`` (rejected, TTY or not).
    - Not interactive (default: ``console.is_tty()``) -> ``0``: callers print
      everything and never prompt.
    - ``value`` is ``None`` -> :data:`DEFAULT_PAGE_SIZE`.
    - ``value`` is ``0`` -> ``0`` (paging off); ``value`` > 0 -> ``value``.
    """
    if value is not None and value < 0:
        raise ValueError(f"page size must be non-negative, got {value}")
    if interactive is None:
        interactive = console.is_tty()
    if not interactive:
        return 0
    return DEFAULT_PAGE_SIZE if value is None else value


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

    Returns the stripped command, or ``None`` on EOF. Only EOF closes the
    dangling prompt with a newline: when input was typed, the terminal's
    echo of the Enter already closed the line — writing another newline
    would add a blank line the redraw accounting does not cover.
    """
    output.write("\n")
    output.write(hint + "\n")
    output.write("\n")
    output.write("choice: ")
    output.flush()
    line = console.stdin.readline()
    if line == "":  # EOF: close the dangling prompt line
        output.write("\n")
        return None
    return line.strip()


def paginate(
    console: Console,
    items: Sequence[Any],
    render: Callable[[Any], str],
    *,
    page_size: int,
    allow_select: bool = False,
    erase_on_select: bool = False,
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
        is in range; otherwise the pager cancels (returns ``None``, like
        ``q``).
      - EOF or Ctrl-C: stop (returns ``None``).

    Every page turn erases the previous page cycle first (in-place redraw):
    the lines printed since the last erase — items + hint + prompt — are
    removed via :meth:`Console.erase_block`, a no-op on non-TTY consoles.
    Stop paths (``q``, EOF, a valid selection, final-page ENTER) never
    erase: the last page stays as printed — except a valid selection with
    ``erase_on_select``, which erases the current cycle before returning
    the item (pickers whose list should not linger).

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
    printed = 0  # lines printed since the last erase (the redraw block)
    try:
        while True:
            start = page * page_size
            visible = min(start + page_size, len(items)) - start
            _print_items(output, items, render, start, start + page_size)
            hint = _hint(allow_select, page == 0, page >= last_page)
            command = _read_command(console, output, hint)
            printed += visible + _CYCLE_FRAMING_LINES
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
            elif command.isdigit():
                if not allow_select:
                    return None  # a number in a pure listing cancels
                index = int(command)
                if 1 <= index <= total:
                    if erase_on_select:
                        console.erase_block(printed)
                    return items[index - 1]
            # Unrecognized input (or an out-of-range number in selection):
            # the loop erases and re-prints the current page — no state change.
            console.erase_block(printed)
            printed = 0
    except KeyboardInterrupt:
        return None