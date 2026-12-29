"""Normalized version pairs — the versions script's output contract."""

import json
import re
from dataclasses import dataclass, field

from .errors import SsvdError

_SHA256_RE = re.compile(r"^[0-9a-fA-F]{64}$")


@dataclass
class Pair:
    """One software version: required ``version``/``url``, optional extras."""

    version: str
    url: str
    tags: list[str] = field(default_factory=list)
    sha256: str | None = None
    date: str | None = None


def parse_pairs(text: str) -> list[Pair]:
    """Parse normalized JSONL: one JSON object per line.

    ``version`` and ``url`` are required; ``sha256`` must be bare hex;
    extra fields are ignored. Bad lines raise :class:`SsvdError`.
    """
    pairs: list[Pair] = []
    for lineno, line in enumerate(text.splitlines(), start=1):
        line = line.strip()
        if not line:
            continue
        try:
            obj = json.loads(line)
        except json.JSONDecodeError as err:
            raise SsvdError(f"pair line {lineno}: not valid JSON ({err.msg})") from err
        if not isinstance(obj, dict):
            raise SsvdError(f"pair line {lineno}: expected a JSON object")
        for required in ("version", "url"):
            value = obj.get(required)
            if not isinstance(value, str) or not value:
                raise SsvdError(f"pair line {lineno}: missing or empty '{required}'")
        sha256 = obj.get("sha256")
        if sha256 is not None and (
            not isinstance(sha256, str) or not _SHA256_RE.match(sha256)
        ):
            raise SsvdError(f"pair line {lineno}: 'sha256' must be bare 64-char hex")
        tags = obj.get("tags")
        if tags is None:
            tags = []
        elif not isinstance(tags, list) or not all(isinstance(t, str) for t in tags):
            raise SsvdError(f"pair line {lineno}: 'tags' must be a list of strings")
        date = obj.get("date")
        if date is not None and not isinstance(date, str):
            raise SsvdError(f"pair line {lineno}: 'date' must be a string")
        pairs.append(
            Pair(version=obj["version"], url=obj["url"], tags=tags, sha256=sha256, date=date)
        )
    return pairs


def natural_key(name: str) -> list:
    """Split ``name`` into alternating text and digit chunks; digit chunks become ints.

    ``re.split`` with a capture group places digit runs at odd indices and
    digit-free text at even ones, so two keys never compare an ``int`` against
    a ``str`` at the same position.
    """
    return [int(part) if part.isdigit() else part for part in re.split(r"(\d+)", name)]


def sort_versions(pairs: list[Pair]) -> list[Pair]:
    """Newest first in natural order — ``b5000`` before ``b4000``, ``v1.10``
    before ``v1.9`` (mirrors ssvs: index 1 = newest). Equal natural keys
    tie-break by full version string, so the order is deterministic.
    """
    return sorted(
        pairs,
        key=lambda pair: (natural_key(pair.version), pair.version),
        reverse=True,
    )


def safe_version(version: str) -> str:
    """A version must be one safe path component — pair streams come from the
    network and CLI arguments become path segments too.

    Non-empty, not ``.``/``..``, no ``/`` or ``\\``; otherwise
    :class:`SsvdError`. Returns ``version`` so call sites can chain.
    """
    if not version or version in (".", "..") or "/" in version or "\\" in version:
        raise SsvdError(f"unsafe version '{version}'")
    return version


def render_pair(pair: Pair, checkmark: bool = False) -> str:
    """One display line: version, date, tags — two-space joined, empty extras
    omitted. ``✓`` appended when ``checkmark``; what it means (e.g. present
    in dest) is the caller's decision.
    """
    parts = [pair.version]
    if pair.date:
        parts.append(pair.date)
    if pair.tags:
        parts.append(",".join(pair.tags))
    if checkmark:
        parts.append("✓")
    return "  ".join(parts)