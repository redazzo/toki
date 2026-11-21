"""Fingerprints of normalised code, the keys of the suppression list and verdict cache (F10, N4).

The input is normalised code (identifiers and literals already abstracted by `prepare`), so a
fingerprint survives moves, renames and reformatting.
"""

import hashlib


def code_fingerprint(normalised_code: str) -> str:
    """SHA-256 of the normalised code with all whitespace runs collapsed to one space."""
    canonical = " ".join(normalised_code.split())
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def pair_fingerprint(a: str, b: str) -> str:
    """The key of a pair from its two units' fingerprints, the same in either order."""
    first, second = sorted((a, b))
    return hashlib.sha256(f"{first}:{second}".encode()).hexdigest()
