"""Tests for ssvd.pager and the pairs natural-sort helpers."""

import unittest
from io import StringIO

from ssvd.console import Console
from ssvd.pager import DEFAULT_PAGE_SIZE, paginate, resolve_page_size
from ssvd.pairs import Pair, natural_key, sort_versions


def _console(stdin_text: str = "") -> Console:
    return Console(
        stdin=StringIO(stdin_text), stdout=StringIO(), stderr=StringIO()
    )


def _items(n: int) -> list[str]:
    return [f"v{n - i}" for i in range(n)]  # newest-first: v9, v8, ...


class ResolvePageSizeTests(unittest.TestCase):
    def test_given_negative_page_size_when_resolved_then_value_error(self):
        # arrange
        console = _console()
        # act / assert
        with self.assertRaises(ValueError):
            resolve_page_size(console, -1)

    def test_given_non_tty_when_resolved_then_zero(self):
        # arrange: StringIO streams are not ttys
        console = _console()
        # act / assert
        self.assertEqual(resolve_page_size(console, None), 0)

    def test_given_none_page_size_on_tty_when_resolved_then_default_page_size(self):
        # arrange
        console = _console()
        # act / assert
        self.assertEqual(resolve_page_size(console, None, interactive=True), 10)
        self.assertEqual(DEFAULT_PAGE_SIZE, 10)

    def test_given_zero_page_size_on_tty_when_resolved_then_zero(self):
        # arrange
        console = _console()
        # act / assert
        self.assertEqual(resolve_page_size(console, 0, interactive=True), 0)

    def test_given_positive_page_size_when_resolved_then_value(self):
        # arrange
        console = _console()
        # act / assert
        self.assertEqual(resolve_page_size(console, 5, interactive=True), 5)


class PaginateTests(unittest.TestCase):
    def test_given_empty_items_when_paged_then_nothing_printed(self):
        # arrange
        console = _console()
        # act
        result = paginate(console, [], str, page_size=0)
        # assert
        self.assertIsNone(result)
        self.assertEqual(console.stdout.getvalue(), "")

    def test_given_page_size_zero_when_paged_then_all_printed_without_prompt(self):
        # arrange
        console = _console()
        # act
        result = paginate(console, _items(3), str, page_size=0)
        # assert
        self.assertIsNone(result)
        self.assertEqual(
            console.stdout.getvalue(), "1. v3\n2. v2\n3. v1\n"
        )

    def test_given_negative_page_size_when_paged_then_value_error(self):
        # arrange
        console = _console()
        # act / assert
        with self.assertRaises(ValueError):
            paginate(console, _items(3), str, page_size=-1)

    def test_given_items_fit_one_page_when_paged_then_printed_without_hint(self):
        # arrange
        console = _console()
        # act
        paginate(console, _items(2), str, page_size=5)
        # assert: no hint, no prompt
        self.assertEqual(console.stdout.getvalue(), "1. v2\n2. v1\n")

    def test_given_multi_page_when_q_then_only_first_page_printed(self):
        # arrange
        console = _console("q\n")
        # act
        paginate(console, _items(5), str, page_size=2)
        # assert
        out = console.stdout.getvalue()
        self.assertIn("1. v5\n2. v4\n", out)
        self.assertNotIn("3. v3", out)
        self.assertIn("[ENTER] next · [q] quit", out)

    def test_given_multi_page_when_enter_then_q_then_global_numbers_continue(self):
        # arrange: ENTER twice (3 pages), then q
        console = _console("\n\nq\n")
        # act
        paginate(console, _items(5), str, page_size=2)
        # assert: later pages keep global numbering (3..4, then 5)
        out = console.stdout.getvalue()
        self.assertIn("3. v3\n4. v2\n", out)
        self.assertIn("5. v1\n", out)
        self.assertIn("[ENTER] done · [p] prev · [q] quit", out)

    def test_given_first_page_when_p_then_no_op_and_same_page_repainted(self):
        # arrange: p on the first page, then q
        console = _console("p\nq\n")
        # act
        paginate(console, _items(5), str, page_size=2)
        # assert: first page printed twice, never the second page
        out = console.stdout.getvalue()
        self.assertEqual(out.count("1. v5\n2. v4\n"), 2)
        self.assertNotIn("3. v3", out)

    def test_given_selection_allowed_when_number_entered_then_item_returned(self):
        # arrange
        console = _console("3\n")
        # act
        result = paginate(console, _items(5), str, page_size=2, allow_select=True)
        # assert
        self.assertEqual(result, "v3")

    def test_given_no_selection_when_number_entered_then_pager_cancels(self):
        # arrange: a multi-page listing; the number ends it instead of
        # re-printing the page
        console = _console("2\n")
        # act
        result = paginate(console, _items(5), str, page_size=2)
        # assert: stopped after the first page, no reprompt
        self.assertIsNone(result)
        out = console.stdout.getvalue()
        self.assertIn("1. v5\n2. v4\n", out)
        self.assertNotIn("3. v3", out)
        self.assertEqual(out.count("choice: "), 1)

    def test_given_selection_allowed_when_number_out_of_range_then_rerequest(self):
        # arrange: out-of-range number, then q
        console = _console("99\nq\n")
        # act
        result = paginate(console, _items(5), str, page_size=2, allow_select=True)
        # assert
        self.assertIsNone(result)

    def test_given_eof_when_paged_then_returns_none(self):
        # arrange: empty stdin → immediate EOF
        console = _console("")
        # act
        result = paginate(console, _items(5), str, page_size=2)
        # assert
        self.assertIsNone(result)


class _FakeTTY(StringIO):
    """A StringIO that reports itself as a TTY (is_tty needs both streams)."""

    def isatty(self) -> bool:
        return True


def _tty_console(stdin_text: str = "") -> Console:
    return Console(
        stdin=_FakeTTY(stdin_text), stdout=_FakeTTY(), stderr=StringIO()
    )


class _EchoingStdin(_FakeTTY):
    """A TTY stdin that echoes input (Enter included) to stdout, like a terminal."""

    def __init__(self, text: str, echo_to: StringIO):
        super().__init__(text)
        self._echo_to = echo_to

    def readline(self, *args):
        line = super().readline(*args)
        if line != "":
            self._echo_to.write(line)
        return line


class PaginateRedrawTests(unittest.TestCase):
    """In-place redraw: page turns erase the previous cycle; stops never erase."""

    def test_given_echoing_terminal_when_page_turn_then_erase_covers_every_line(self):
        # arrange: the terminal echoes the typed input (newline included),
        # so the prompt line is closed by the echo — not by the pager
        out = _FakeTTY()
        console = Console(
            stdin=_EchoingStdin("\nq\n", out), stdout=out, stderr=StringIO()
        )
        # act
        paginate(console, _items(5), str, page_size=2)
        # assert: everything printed before the erase is exactly what the
        # erase covers — 2 items + blank + hint + blank + echoed prompt = 6
        head = out.getvalue().split("\x1b[6A\x1b[0J", 1)[0]
        self.assertEqual(head.count("\n"), 6)

    def test_given_tty_multi_page_when_enter_then_previous_cycle_erased_first(self):
        # arrange: 5 items, 2 per page; ENTER turns to page 2
        console = _tty_console("\n")
        # act
        paginate(console, _items(5), str, page_size=2)
        # assert: 2 items + 4 framing lines erased before page 2 prints
        out = console.stdout.getvalue()
        self.assertIn("\x1b[6A\x1b[0J", out)
        self.assertLess(out.index("\x1b[6A\x1b[0J"), out.index("3. v3"))

    def test_given_tty_last_page_when_enter_then_no_erase_and_page_stays(self):
        # arrange: 3 items, 2 per page; ENTER to page 2, ENTER on last page ends
        console = _tty_console("\n\n")
        # act
        paginate(console, _items(3), str, page_size=2)
        # assert: exactly one erase (the turn to page 2); the final page stays
        out = console.stdout.getvalue()
        self.assertEqual(out.count("\x1b[6A\x1b[0J"), 1)
        self.assertIn("3. v1\n", out.split("\x1b[6A\x1b[0J")[-1])

    def test_given_tty_when_q_then_page_printed_without_erase(self):
        # arrange
        console = _tty_console("q\n")
        # act
        paginate(console, _items(5), str, page_size=2)
        # assert: the stop path never erases
        self.assertNotIn("\x1b[", console.stdout.getvalue())

    def test_given_erase_on_select_when_selection_then_cycle_erased_before_return(self):
        # arrange
        console = _tty_console("3\n")
        # act
        result = paginate(
            console, _items(5), str, page_size=2, allow_select=True,
            erase_on_select=True,
        )
        # assert: the picked item, and the picker's cycle erased before it
        self.assertEqual(result, "v3")
        out = console.stdout.getvalue()
        self.assertEqual(out.count("\x1b[6A\x1b[0J"), 1)
        self.assertLess(out.index("\x1b[6A\x1b[0J"), len(out))
        self.assertNotIn("\x1b[6A\x1b[0J", out.split("\x1b[6A\x1b[0J", 1)[1])

    def test_given_erase_on_select_when_cancelled_then_page_stays(self):
        # arrange: q ends the picker — erase_on_select only covers selections
        console = _tty_console("q\n")
        # act
        result = paginate(
            console, _items(5), str, page_size=2, allow_select=True,
            erase_on_select=True,
        )
        # assert
        self.assertIsNone(result)
        self.assertNotIn("\x1b[", console.stdout.getvalue())

    def test_given_tty_when_selection_then_picked_without_erase(self):
        # arrange
        console = _tty_console("3\n")
        # act
        result = paginate(console, _items(5), str, page_size=2, allow_select=True)
        # assert
        self.assertEqual(result, "v3")
        self.assertNotIn("\x1b[", console.stdout.getvalue())

    def test_given_tty_first_page_when_p_then_same_page_erased_and_repainted(self):
        # arrange: p on the first page, then q
        console = _tty_console("p\nq\n")
        # act
        paginate(console, _items(5), str, page_size=2)
        # assert: first page printed twice, one erase between
        out = console.stdout.getvalue()
        self.assertEqual(out.count("1. v5\n2. v4\n"), 2)
        self.assertEqual(out.count("\x1b[6A\x1b[0J"), 1)

    def test_given_tty_partial_page_when_p_then_erase_counts_only_visible(self):
        # arrange: 5 items, 2 per page; forward twice to the 1-item page, p back
        console = _tty_console("\n\np\nq\n")
        # act
        paginate(console, _items(5), str, page_size=2)
        # assert: the two full-page turns erase 6 lines each; the partial
        # page's turn back erases only its 1 visible item + 4 framing = 5
        out = console.stdout.getvalue()
        self.assertEqual(out.count("\x1b[6A\x1b[0J"), 2)
        self.assertEqual(out.count("\x1b[5A\x1b[0J"), 1)
        self.assertLess(out.index("\x1b[5A\x1b[0J"), out.rindex("3. v3"))

    def test_given_non_tty_when_paged_then_no_escape_sequences(self):
        # arrange: the default console is non-TTY (StringIO streams)
        console = _console("\n")
        # act
        paginate(console, _items(5), str, page_size=2)
        # assert: byte-identical to the append-era output
        self.assertNotIn("\x1b", console.stdout.getvalue())


class _InterruptingStdin(StringIO):
    def readline(self, *args):
        raise KeyboardInterrupt


class PaginateInterruptTests(unittest.TestCase):
    def test_given_ctrl_c_when_paged_then_returns_none(self):
        # arrange
        console = Console(
            stdin=_InterruptingStdin(), stdout=StringIO(), stderr=StringIO()
        )
        # act
        result = paginate(console, _items(5), str, page_size=2)
        # assert
        self.assertIsNone(result)


def _pair(version: str) -> Pair:
    return Pair(version=version, url=f"https://example.com/{version}")


class NaturalSortTests(unittest.TestCase):
    def test_given_b_runs_when_sorted_then_b10000_before_b5000_before_b4000(self):
        # arrange
        pairs = [_pair("b4000"), _pair("b10000"), _pair("b5000")]
        # act
        ordered = sort_versions(pairs)
        # assert
        self.assertEqual([p.version for p in ordered], ["b10000", "b5000", "b4000"])

    def test_given_v1_10_vs_v1_9_when_sorted_then_v1_10_first(self):
        # arrange
        pairs = [_pair("v1.9"), _pair("v1.10")]
        # act
        ordered = sort_versions(pairs)
        # assert
        self.assertEqual([p.version for p in ordered], ["v1.10", "v1.9"])

    def test_given_equal_natural_keys_when_sorted_then_tie_break_by_name(self):
        # arrange: "1.0" and "01.0" share a natural key
        pairs = [_pair("01.0"), _pair("1.0")]
        # act
        ordered = sort_versions(pairs)
        # assert: deterministic regardless of input order
        self.assertEqual([p.version for p in ordered], ["1.0", "01.0"])

    def test_given_natural_key_when_split_then_digit_chunks_are_ints(self):
        # arrange / act
        key = natural_key("b5000-rc1")
        # assert
        self.assertEqual(key, ["b", 5000, "-rc", 1, ""])


if __name__ == "__main__":
    unittest.main()