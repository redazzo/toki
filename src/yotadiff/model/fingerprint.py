"""Fingerprints and keys: of normalised code for the suppression list (F10), and of exact code
for the verdict cache (N4).

`code_fingerprint` takes normalised code (identifiers and literals already abstracted by
`prepare`), so a fingerprint survives moves, renames and reformatting; `verdict_key` takes
the units' exact code.
"""

import hashlib
from collections.abc import Iterable


def code_fingerprint(normalised_code: str) -> str:
    """SHA-256 of the normalised code with all whitespace runs collapsed to one space."""
    canonical = " ".join(normalised_code.split())
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def pair_fingerprint(a: str, b: str) -> str:
    """The key of a pair from its two units' fingerprints, the same in either order."""
    first, second = sorted((a, b))
    return hashlib.sha256(f"{first}:{second}".encode()).hexdigest()


def verdict_key(new_code: str, match_code: str) -> str:
    """The verdict-cache key of a pair: its two units' exact code, in `new`, `match` order.

    Unlike `pair_fingerprint` it depends on direction and layout, because a cached verdict's
    text names which unit to change and its ranges count lines (relative to each unit).
    """
    digest = hashlib.sha256()
    for code in (new_code, match_code):
        digest.update(hashlib.sha256(code.encode("utf-8")).digest())
    return "v:" + digest.hexdigest()


def location_id(prefix: str, located: Iterable[tuple[str, str, str, str]]) -> str:
    """`prefix` and 16 hex digits over each unit's file, symbol, level and normalised-code
    fingerprint, in order: the same whenever the same locations hold the same code.

    Leaves line numbers out, so the id survives edits elsewhere in a file and changes when a
    unit's code does. Finding ids and sweep group ids are made this way.
    """
    parts = [part for unit in located for part in unit]
    return prefix + hashlib.sha256("\x1f".join(parts).encode()).hexdigest()[:16]
