"""Fingerprints and keys: of normalised code for the suppression list (F10) and hash proof
(ADR-0017), of raw tokens for a proof's form, and of exact code for the verdict cache (N4).

`code_fingerprint` takes normalised code (identifiers and literals already abstracted by
`prepare`, with `abstract_tokens`), so a fingerprint survives moves, renames and
reformatting; `raw_fingerprint` takes token texts as written, so it tells a verbatim copy
from a renamed one; `verdict_key` takes the units' exact code, layout and comments included,
and where they are.
"""

import hashlib
import json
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
    gives a unit with these tokens, and a statement run's hash (ADR-0017)."""
    return code_fingerprint(" ".join(abstract_tokens(tokens)))


def raw_fingerprint(tokens: Iterable[Token]) -> str:
    """SHA-256 of the token texts as written, joined by NUL: equal on both sides of a verbatim
    copy, whatever the layout and comments, and different after a rename (ADR-0017)."""
    return hashlib.sha256("\0".join(t.text for t in tokens).encode("utf-8")).hexdigest()


def pair_fingerprint(a: str, b: str) -> str:
    """The key of a pair from its two units' fingerprints, the same in either order."""
    first, second = sorted((a, b))
    return hashlib.sha256(f"{first}:{second}".encode()).hexdigest()


def verdict_key(
    new_code: str,
    match_code: str,
    places: Sequence[tuple[str, str, str]],
    *,
    proof: str | None = None,
    marked: tuple[Sequence[int], Sequence[int]] | None = None,
) -> str:
    """The verdict-cache key of a pair: its two units' exact code and `places` (each unit's
    file, symbol and level, `place_of`), in `new`, `match` order, for a proven pair its
    proof's form (ADR-0017), and under a prompt that marks changes each unit's `marked`
    lines (`marked_lines`; new, then match), since the same code with other lines marked is
    asked another question. `None` leaves them out, so keys made before they joined still match.

    Unlike `pair_fingerprint` it depends on direction and layout, because a cached verdict's
    text names which unit to change and its ranges count lines (relative to each unit). The
    places are in it because the judge is shown them and its text names them: without them,
    pairs of the same code in other files shared one answer, naming another pair's files.
    Line numbers are left out, so the key survives edits elsewhere in a file; a cached text
    may then quote a unit's old line numbers. It does not survive a move to another file, a
    rename, or, for a sub-block, a block added or removed above it in its function, since
    its symbol holds its position there (`<function>.<kind>@<n>`). The form keeps a proven
    pair's verdict, asked with no ranges and told the proof, from being reused for the same
    units unproven, or proven in the other form, and the other way round.
    """
    places_part = b"places:" + json.dumps(list(places)).encode("utf-8")
    if marked is not None:
        places_part += b"marked:" + json.dumps([list(m) for m in marked]).encode("utf-8")
    return "v:" + hashlib.sha256(_code_part(new_code, match_code, proof) + places_part).hexdigest()


def placeless_verdict_key(new_code: str, match_code: str, proof: str | None = None) -> str:
    """The verdict-cache key before the units' places joined it (2026-12-11): for reading
    stores written before then only, since it gives pairs of the same code one answer."""
    return "v:" + hashlib.sha256(_code_part(new_code, match_code, proof)).hexdigest()


def _code_part(new_code: str, match_code: str, proof: str | None) -> bytes:
    """What both verdict keys hash first: each unit's code hash in order, then the proof's
    form when there is one."""
    part = b"".join(
        hashlib.sha256(code.encode("utf-8")).digest() for code in (new_code, match_code)
    )
    return part if proof is None else part + b"proof:" + proof.encode("utf-8")


def location_id(prefix: str, located: Iterable[tuple[str, str, str, str]]) -> str:
    """`prefix` and 16 hex digits over each unit's file, symbol, level and normalised-code
    fingerprint, in order: the same whenever the same locations hold the same code.

    Leaves line numbers out, so the id survives edits elsewhere in a file and changes when a
    unit's code does. Finding ids and sweep group ids are made this way.
    """
    parts = [part for unit in located for part in unit]
    return prefix + hashlib.sha256("\x1f".join(parts).encode()).hexdigest()[:16]
