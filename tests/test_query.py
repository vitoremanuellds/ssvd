"""Tests for ssvd.query — pure pair-stream filtering."""

import unittest

from ssvd.errors import SsvdError
from ssvd.pairs import Pair
from ssvd.query import filter_pairs, parse_tag_groups


def _pair(version: str, *tags: str) -> Pair:
    return Pair(version=version, url="https://example.com/x", tags=list(tags))


class ParseTagGroupsTests(unittest.TestCase):
    def test_given_none_when_parsed_then_no_groups(self):
        # arrange / act
        groups = parse_tag_groups(None)
        # assert
        self.assertEqual(groups, [])

    def test_given_empty_list_when_parsed_then_no_groups(self):
        # arrange / act
        groups = parse_tag_groups([])
        # assert
        self.assertEqual(groups, [])

    def test_given_single_flag_when_parsed_then_one_group(self):
        # arrange / act
        groups = parse_tag_groups(["cuda"])
        # assert
        self.assertEqual(groups, [["cuda"]])

    def test_given_comma_separated_flag_when_parsed_then_or_tokens_one_group(self):
        # arrange / act
        groups = parse_tag_groups(["cuda,rocm"])
        # assert
        self.assertEqual(groups, [["cuda", "rocm"]])

    def test_given_repeated_flags_when_parsed_then_one_group_each(self):
        # arrange / act
        groups = parse_tag_groups(["cuda,rocm", "x64"])
        # assert
        self.assertEqual(groups, [["cuda", "rocm"], ["x64"]])

    def test_given_whitespace_tokens_when_parsed_then_stripped_and_empties_dropped(self):
        # arrange / act
        groups = parse_tag_groups([" cuda , ,rocm "])
        # assert
        self.assertEqual(groups, [["cuda", "rocm"]])

    def test_given_only_separators_when_parsed_then_error(self):
        # arrange / act / assert
        with self.assertRaises(SsvdError) as ctx:
            parse_tag_groups([",,"])
        self.assertIn("empty --tag group", str(ctx.exception))


class FilterPairsTests(unittest.TestCase):
    def setUp(self):
        self.pairs = [
            _pair("b1-ubuntu-cuda", "ubuntu", "cuda13-portable", "x64"),
            _pair("b2-ubuntu-rocm", "ubuntu", "rocm-gfx110X", "x64"),
            _pair("b3-win-cpu", "win", "cpu", "x64"),
            _pair("b4-noassets"),  # untagged
        ]

    def test_given_no_filters_when_filtered_then_all_pairs_kept_in_order(self):
        # act
        kept = filter_pairs(self.pairs)
        # assert
        self.assertEqual([p.version for p in kept], [p.version for p in self.pairs])

    def test_given_tag_group_when_filtered_then_or_within_the_group(self):
        # act: cuda or rocm
        kept = filter_pairs(self.pairs, [["cuda", "rocm"]])
        # assert
        self.assertEqual([p.version for p in kept], ["b1-ubuntu-cuda", "b2-ubuntu-rocm"])

    def test_given_repeated_groups_when_filtered_then_anded_across_groups(self):
        # act: (ubuntu or win) and x64 — all four have x64 except b4
        kept = filter_pairs(self.pairs, [["ubuntu", "win"], ["x64"]])
        # assert
        self.assertEqual(
            [p.version for p in kept],
            ["b1-ubuntu-cuda", "b2-ubuntu-rocm", "b3-win-cpu"],
        )

    def test_given_group_with_no_pair_match_when_filtered_then_empty(self):
        # act / assert
        self.assertEqual(filter_pairs(self.pairs, [["s390x"]]), [])

    def test_given_tag_when_filtered_then_substring_matches_whole_tag(self):
        # act: 'cuda' matches the tag 'cuda13-portable'
        kept = filter_pairs(self.pairs, [["cuda"]])
        # assert
        self.assertEqual([p.version for p in kept], ["b1-ubuntu-cuda"])

    def test_given_mixed_case_when_filtered_then_matching_is_case_insensitive(self):
        # act
        kept = filter_pairs(self.pairs, [["UBUNTU"]], "B1")
        # assert: case folded on both sides
        self.assertEqual([p.version for p in kept], ["b1-ubuntu-cuda"])

    def test_given_untagged_pair_when_tag_filtered_then_never_matches(self):
        # act / assert
        self.assertEqual(filter_pairs(self.pairs, [["ubuntu"]]), self.pairs[:2])

    def test_given_search_when_filtered_then_case_insensitive_substring_of_version(self):
        # act
        kept = filter_pairs(self.pairs, None, "ROCM")
        # assert
        self.assertEqual([p.version for p in kept], ["b2-ubuntu-rocm"])

    def test_given_empty_search_when_filtered_then_nothing_filtered(self):
        # act: an empty search string is not a query
        kept = filter_pairs(self.pairs, None, "")
        # assert
        self.assertEqual(kept, self.pairs)

    def test_given_search_and_tags_when_filtered_then_both_must_pass(self):
        # act: win and cuda exclude everything
        kept = filter_pairs(self.pairs, [["win"]], "cuda")
        # assert
        self.assertEqual(kept, [])

    def test_given_order_matter_when_filtered_then_newest_first_kept(self):
        # act: filtering never reorders
        kept = filter_pairs(self.pairs, [["x64"]])
        # assert
        self.assertEqual(
            [p.version for p in kept],
            ["b1-ubuntu-cuda", "b2-ubuntu-rocm", "b3-win-cpu"],
        )


if __name__ == "__main__":
    unittest.main()