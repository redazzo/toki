"""Fingerprints and keys: of normalised code for the suppression list (F10) and hash proof
(ADR-0036), and of raw tokens for a proof's form.

`code_fingerprint` takes normalised code (identifiers and literals already abstracted by
`prepare`, with `abstract_tokens`), so a fingerprint survives moves, renames and
reformatting; `raw_fingerprint` takes token texts as written, so it tells a verbatim copy
from a renamed one.
"""

import hashlib
from collections.abc import Iterable, Sequence

from toki.model.units import Token, TokenKind


def code_fingerprint(normalised_code: str) -> str:
    """SHA-256 of the normalised code with all whitespace runs collapsed to one space."""
    canonical = " ".join(normalised_code.split())
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def abstract_tokens(tokens: Iterable[Token]) -> list[str]:
    """Each token's text with identifiers and literals abstracted (F5), in order.

    Identifiers become `ID1`, `ID2`, ... numbered by first use among `tokens`, the same name
    always getting the same placeholder; a literal becomes its type in capitals (`STRING`,
    `NUMBER`, ...); keywords and punctuation stay.
    """
    names: dict[str, str] = {}
    out: list[str] = []
    for t in tokens:
        if t.kind is TokenKind.IDENTIFIER:
            out.append(names.setdefault(t.text, f"ID{len(names) + 1}"))
        elif t.kind is TokenKind.LITERAL:
            out.append((t.literal_type or "literal").upper())
        else:
            out.append(t.text)
    return out


def tokens_fingerprint(tokens: Sequence[Token]) -> str:
    """`code_fingerprint` of `tokens` abstracted and joined by single spaces: what `prepare`
    gives a unit with these tokens, and a statement run's hash (ADR-0036)."""
    return code_fingerprint(" ".join(abstract_tokens(tokens)))


def raw_fingerprint(tokens: Iterable[Token]) -> str:
    """SHA-256 of the token texts as written, joined by NUL: equal on both sides of a verbatim
    copy, whatever the layout and comments, and different after a rename (ADR-0036)."""
    return hashlib.sha256("\0".join(t.text for t in tokens).encode("utf-8")).hexdigest()


def pair_fingerprint(a: str, b: str) -> str:
    """The key of a pair from its two units' fingerprints, the same in either order."""
    first, second = sorted((a, b))
    return hashlib.sha256(f"{first}:{second}".encode()).hexdigest()


def location_id(prefix: str, located: Iterable[tuple[str, str, str, str]]) -> str:
    """`prefix` and 16 hex digits over each unit's file, symbol, level and normalised-code
    fingerprint, in order: the same whenever the same locations hold the same code.

    Leaves line numbers out, so the id survives edits elsewhere in a file and changes when a
    unit's code does. Finding ids and sweep group ids are made this way.
    """
    parts = [part for unit in located for part in unit]
    return prefix + hashlib.sha256("\x1f".join(parts).encode()).hexdigest()[:16]
