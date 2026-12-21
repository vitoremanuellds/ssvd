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