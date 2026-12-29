"""``check`` — re-verify a stored archive against its recorded digest.

The digest recorded at fetch time (``ssvd.cache``) is the only source of
truth: ``check`` never runs the versions script, so it never touches the network
or user code. The archive is hashed in chunks — version dirs can be large.
"""

from pathlib import Path

from .cache import load_digest
from .console import Console
from .errors import SsvdError
from .pairs import safe_version
from .utils import sha256_file


def check_version(console: Console, program: str, version: str, dest: Path) -> int:
    """Recompute sha256 of ``dest/<version>/<archive>`` and compare with the record.

    Match → stdout ``ok <version>``, return 0. Mismatch or any refusal →
    :class:`SsvdError` (exit 1): unhandled elsewhere, so every failure here
    must be an ``SsvdError`` with a message that says what to do next.
    """
    safe_version(version)
    target = dest / version
    if not target.is_dir():
        raise SsvdError(f"version '{version}' is not in dest for '{program}'")
    record = load_digest(program, version)
    if record is None:
        raise SsvdError(
            f"no stored digest for '{program}/{version}'; re-fetch it to record one"
        )
    expected = record.get("sha256")
    archive_name = record.get("archive")
    if not isinstance(expected, str) or not isinstance(archive_name, str):
        raise SsvdError(f"digest record for '{program}/{version}' is incomplete")
    archive = target / archive_name
    if not archive.is_file():
        raise SsvdError(
            f"archive '{archive_name}' not found in dest/{version} "
            "(an after hook may have consumed it)"
        )
    actual = sha256_file(archive)
    if actual != expected.lower():
        raise SsvdError(
            f"sha256 mismatch for '{program}/{version}' (stored {expected}, got {actual})"
        )
    console.write(f"ok {version}")
    return 0