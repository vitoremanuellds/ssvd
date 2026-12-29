"""Query filters for the versions pair stream — pure, no IO.

The query contract (fixed by the CLI): ``--tag`` groups are OR *within*
one flag (comma-separated tokens) and AND *across* repeated flags;
``--search`` is a case-insensitive substring of the version. Tag
matching is a case-insensitive substring against each pair's tag
values — ``--tag cuda`` matches the tag ``cuda13-portable``.
"""

from .errors import SsvdError
from .pairs import Pair


def parse_tag_groups(values: list[str] | None) -> list[list[str]]:
    """Parse ``--tag`` values into OR-groups of tokens.

    Each value splits on commas; tokens are stripped and empties
    dropped. A value that yields no tokens at all (e.g. ``,,``) is an
    :class:`SsvdError` — the user asked for tags and gave none.
    """
    groups: list[list[str]] = []
    for value in values or []:
        tokens = [token.strip() for token in value.split(",")]
        tokens = [token for token in tokens if token]
        if not tokens:
            raise SsvdError(f"empty --tag group '{value}'")
        groups.append(tokens)
    return groups


def _matches_group(pair: Pair, tokens: list[str]) -> bool:
    """True when any token is a case-insensitive substring of any tag."""
    needles = [token.casefold() for token in tokens]
    return any(
        needle in tag.casefold() for tag in pair.tags for needle in needles
    )


def apply_query(
    pairs: list[Pair],
    tag_groups: list[list[str]] | None,
    search: str | None,
    program: str,
) -> list[Pair]:
    """Filtered stream; a query that matches nothing is an error.

    Without a query the stream passes through untouched — an empty
    stream stays an empty stream, not an error.
    """
    if not tag_groups and not search:
        return pairs
    filtered = filter_pairs(pairs, tag_groups, search)
    if not filtered:
        raise SsvdError(f"no versions match for '{program}'")
    return filtered


def filter_pairs(
    pairs: list[Pair],
    tag_groups: list[list[str]] | None = None,
    search: str | None = None,
) -> list[Pair]:
    """Pairs passing every tag group and the search substring, order kept.

    Callers pass the newest-first stream; filtering never reorders. A
    pair passes a group when any of the group's tokens is a
    case-insensitive substring of any of the pair's tag values; a pair
    passes every group. ``search`` is a case-insensitive substring of
    ``pair.version``. An empty/missing ``search`` filters nothing.
    """
    groups = tag_groups or []
    needle = search.casefold() if search else None
    kept: list[Pair] = []
    for pair in pairs:
        if needle is not None and needle not in pair.version.casefold():
            continue
        if not all(_matches_group(pair, group) for group in groups):
            continue
        kept.append(pair)
    return kept