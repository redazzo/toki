"""Stage 2: filter noise and prepare the code representation (spec stage 2, F4, F5, F10).

The same filter runs on the units a diff touches and on every unit of the index (F4), so a
unit too small to index is never checked either. Each unit that survives gets its normalised
code and the fingerprint the suppression list and verdict cache key on.
"""

import dataclasses
from collections.abc import Iterable

from yotadiff.model import Config, Level, TokenKind, Unit, code_fingerprint, path_excluded


def prepare(units: Iterable[Unit], config: Config) -> tuple[Unit, ...]:
    """The units that pass the F4 filter, in order, each with `normalised` and `fingerprint`.

    A unit is dropped when its file matches one of `config.exclude_globs` (tests, generated
    and vendored code), or when it has fewer statement nodes than `config.min_statements`
    (a function) or `config.min_block_statements` (a sub-block). A statement window has no
    floor of its own: its function passed. Normalised code is always made, whatever
    `config.representation` says, because the fingerprint needs it.

    Normalised code (F5) abstracts identifiers and literals, from the parser's tokens.
    Identifiers become `ID1`, `ID2`, ... numbered by first use within the unit, the same name
    always getting the same placeholder. A literal becomes its type in capitals (`STRING`,
    `NUMBER`, `BOOLEAN`, `NULL`, `UNDEFINED`, `REGEX`). Keywords and punctuation stay. Line
    breaks and indentation are kept; comments are dropped, and other gaps between tokens
    become one space. A unit with no tokens keeps its code as written.
    """
    return tuple(_prepared(u) for u in units if not _is_noise(u, config))


def _normalised_tokens(unit: Unit) -> list[tuple[str, str]]:
    """Each token abstracted, in order, with the layout kept before it."""
    names: dict[str, str] = {}
    out: list[tuple[str, str]] = []
    end = 0
    for t in unit.tokens:
        gap = _gap(unit.code[end : t.start], first=end == 0)
        end = t.end
        if t.kind is TokenKind.IDENTIFIER:
            text = names.setdefault(t.text, f"ID{len(names) + 1}")
        elif t.kind is TokenKind.LITERAL:
            text = (t.literal_type or "literal").upper()
        else:
            text = t.text
        out.append((gap, text))
    return out


def _gap(text: str, first: bool) -> str:
    """The layout kept between two tokens: a line break and the next line's indent, or a space."""
    if not text:
        return ""
    last = text.rsplit("\n", 1)[-1]
    indent = last[: len(last) - len(last.lstrip())]
    if "\n" in text:
        return "\n" + indent
    return indent if first else " "


def _prepared(unit: Unit) -> Unit:
    tokens = _normalised_tokens(unit)
    normalised = "".join(gap + text for gap, text in tokens) if tokens else unit.code
    # One space between tokens, so the fingerprint ignores layout as well as names.
    canonical = " ".join(text for _, text in tokens) if tokens else unit.code
    return dataclasses.replace(unit, normalised=normalised, fingerprint=code_fingerprint(canonical))


def _is_noise(unit: Unit, config: Config) -> bool:
    floor = {
        Level.FUNCTION: config.min_statements,
        Level.BLOCK: config.min_block_statements,
        Level.WINDOW: 0,
    }[unit.level]
    return len(unit.statements) < floor or path_excluded(unit.file, config.exclude_globs)
