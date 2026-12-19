"""Tests for ssvd.pairs — JSONL parsing and the domain helpers."""

import unittest

from ssvd.errors import SsvdError
from ssvd.pairs import Pair, parse_pairs, render_pair, safe_version

SPEC_LINE = (
    '{"version": "b5123", "url": "https://...zip", "tags": ["cuda"], '
    '"sha256": "2151b6' + "0" * 58 + '", "date": "2025-06-03T12:00:00Z"}'
)


class ParsePairsTests(unittest.TestCase):
    def test_given_spec_example_when_parsed_then_full_pair(self):
        # arrange / act
        pairs = parse_pairs(SPEC_LINE + "\n")
        # assert
        self.assertEqual(len(pairs), 1)
        self.assertEqual(pairs[0].version, "b5123")
        self.assertEqual(pairs[0].tags, ["cuda"])
        self.assertTrue(pairs[0].sha256.startswith("2151b6"))
        self.assertEqual(pairs[0].date, "2025-06-03T12:00:00Z")

    def test_given_minimal_pair_when_parsed_then_optional_fields_default(self):
        # arrange / act
        pairs = parse_pairs('{"version": "1.0", "url": "https://x/y.tar.gz"}')
        # assert
        self.assertEqual(pairs[0], Pair(version="1.0", url="https://x/y.tar.gz"))

    def test_given_extra_fields_when_parsed_then_ignored(self):
        # arrange / act
        pairs = parse_pairs('{"version": "1.0", "url": "u", "size": 42, "who": "me"}')
        # assert
        self.assertEqual(pairs[0].version, "1.0")

    def test_given_blank_lines_when_parsed_then_skipped(self):
        # arrange / act
        pairs = parse_pairs('\n{"version": "1.0", "url": "u"}\n\n')
        # assert
        self.assertEqual(len(pairs), 1)

    def test_given_empty_text_when_parsed_then_no_pairs(self):
        # arrange / act
        pairs = parse_pairs("   \n  ")
        # assert
        self.assertEqual(pairs, [])

    def test_given_multiple_lines_when_parsed_then_order_preserved(self):
        # arrange / act
        pairs = parse_pairs('{"version": "b1", "url": "u1"}\n{"version": "b2", "url": "u2"}')
        # assert
        self.assertEqual([p.version for p in pairs], ["b1", "b2"])

    def test_given_missing_version_when_parsed_then_error(self):
        # arrange / act / assert
        with self.assertRaises(SsvdError):
            parse_pairs('{"url": "u"}')

    def test_given_empty_url_when_parsed_then_error(self):
        # arrange / act / assert
        with self.assertRaises(SsvdError):
            parse_pairs('{"version": "1", "url": ""}')

    def test_given_sha256_with_prefix_when_parsed_then_error(self):
        # arrange / act / assert
        bad = "sha256:" + "a" * 64
        with self.assertRaises(SsvdError):
            parse_pairs(f'{{"version": "1", "url": "u", "sha256": "{bad}"}}')

    def test_given_sha256_not_hex_when_parsed_then_error(self):
        # arrange / act / assert
        with self.assertRaises(SsvdError):
            parse_pairs('{"version": "1", "url": "u", "sha256": "zz"}')

    def test_given_tags_not_list_when_parsed_then_error(self):
        # arrange / act / assert
        with self.assertRaises(SsvdError):
            parse_pairs('{"version": "1", "url": "u", "tags": "cuda"}')

    def test_given_not_json_when_parsed_then_error(self):
        # arrange / act / assert
        with self.assertRaises(SsvdError):
            parse_pairs("not json at all")

    def test_given_json_array_line_when_parsed_then_error(self):
        # arrange / act / assert
        with self.assertRaises(SsvdError):
            parse_pairs('[{"version": "1", "url": "u"}]')


class SafeVersionTests(unittest.TestCase):
    def test_given_safe_name_when_checked_then_returned_unchanged(self):
        # arrange / act
        result = safe_version("b5123")
        # assert
        self.assertEqual(result, "b5123")

    def test_given_empty_version_when_checked_then_error(self):
        # arrange / act / assert
        with self.assertRaises(SsvdError):
            safe_version("")

    def test_given_dot_version_when_checked_then_error(self):
        # arrange / act / assert
        with self.assertRaises(SsvdError):
            safe_version(".")

    def test_given_dotdot_version_when_checked_then_error(self):
        # arrange / act / assert
        with self.assertRaises(SsvdError):
            safe_version("..")

    def test_given_slash_in_version_when_checked_then_error(self):
        # arrange / act / assert
        with self.assertRaises(SsvdError):
            safe_version("a/b")

    def test_given_backslash_in_version_when_checked_then_error(self):
        # arrange / act / assert
        with self.assertRaises(SsvdError):
            safe_version("a\\b")


class RenderPairTests(unittest.TestCase):
    def test_given_version_only_when_rendered_then_version_alone(self):
        # arrange / act
        line = render_pair(Pair(version="b1", url="u"))
        # assert
        self.assertEqual(line, "b1")

    def test_given_date_when_rendered_then_two_space_appended(self):
        # arrange / act
        line = render_pair(Pair(version="b1", url="u", date="2025-06-03"))
        # assert
        self.assertEqual(line, "b1  2025-06-03")

    def test_given_tags_when_rendered_then_comma_joined(self):
        # arrange / act
        line = render_pair(Pair(version="b1", url="u", tags=["cuda", "rocm"]))
        # assert
        self.assertEqual(line, "b1  cuda,rocm")

    def test_given_date_and_tags_when_rendered_then_both_appended(self):
        # arrange / act
        pair = Pair(version="b1", url="u", tags=["cuda"], date="2025-06-03")
        # assert
        self.assertEqual(render_pair(pair), "b1  2025-06-03  cuda")

    def test_given_checkmark_when_rendered_then_appended_last(self):
        # arrange / act
        pair = Pair(version="b1", url="u", tags=["cuda"], date="2025-06-03")
        # assert
        self.assertEqual(render_pair(pair, checkmark=True), "b1  2025-06-03  cuda  ✓")

    def test_given_checkmark_false_when_rendered_then_no_mark(self):
        # arrange / act
        pair = Pair(version="b1", url="u")
        # assert
        self.assertEqual(render_pair(pair, checkmark=False), "b1")


if __name__ == "__main__":
    unittest.main()