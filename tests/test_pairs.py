"""Tests for ssvd.pairs — normalized JSONL parsing."""

import unittest

from ssvd.errors import SsvdError
from ssvd.pairs import Pair, parse_pairs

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


if __name__ == "__main__":
    unittest.main()