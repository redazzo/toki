"""Stage 2: filter noise and prepare the code representation (spec stage 2, F4, F5, F10;
ADR-0017).

The same filter runs on the units a diff touches and on every unit of the index (F4), so a
unit too small to index is never checked either. Each unit that survives gets its normalised
code and its fingerprint, which the suppression list keys on; with hash proof on, also the
hashes of its statement runs.
"""

import dataclasses
from collections.abc import Iterable, Iterator, Sequence

from toki.model import (
    RUN_LENGTH,
    Config,
    LineRange,
    StatementNode,
    StatementRun,
    Unit,
    abstract_tokens,
    code_fingerprint,
    function_of,
    has_width,
    raw_fingerprint,
    statement_runs,
    tokens_fingerprint,
)


def prepare(units: Iterable[Unit], config: Config) -> tuple[Unit, ...]:
    """The units that pass the F4 filter, in order, each with `normalised` and `fingerprint`.

    A unit is dropped when its file matches one of `config.exclude_globs` (tests, generated
    and vendored code), when it is an anonymous callback's sub-block and
    `config.callback_blocks` is off, or when it has fewer statement nodes than
    `config.min_statements` (a function) or `config.min_block_statements` (a sub-block).
    Normalised code is always made, whatever `config.representation` says, because the
    fingerprint needs it.

    Normalised code (F5) abstracts identifiers and literals, from the parser's tokens.
    Identifiers become `ID1`, `ID2`, ... numbered by first use within the unit, the same name
    always getting the same placeholder. A literal becomes its type in capitals (`STRING`,
    `NUMBER`, `BOOLEAN`, `NULL`, `UNDEFINED`, `REGEX`). Keywords and punctuation stay. Line
    breaks and indentation are kept; comments are dropped, and other gaps between tokens
    become one space. A unit with no tokens keeps its code as written.

    With hash proof on (`config.hash_min_nodes` above 0), every unit not excluded so
    is prepared and hashed before the statement floor is applied (ADR-0017): `runs`
    holds each run of `RUN_LENGTH` consecutive statements (stride 1) with at least
    `hash_min_nodes` named nodes, and a unit under its statement floor that has such a run is
    kept with `hash_only` set, and so is the function of a kept sub-block with a run, when it
    is not kept already (a callback's sub-block holds runs its function lacks), so that the
    run's function is at hand for stage 4. A run whose statements have no node count is not
    hashed.
    """
    return tuple(_kept(units, config))


def _kept(units: Iterable[Unit], config: Config) -> Iterator[Unit]:
    if not config.hash_min_nodes:
        yield from (_prepared(u, config) for u in units if not config.is_noise(u))
        return
    candidates = [u for u in units if not config.dropped(u)]
    kept: dict[str, Unit] = {}
    for unit in candidates:
        if len(unit.statements) >= config.statement_floor(unit.level):
            kept[unit.id] = _prepared(unit, config)
        elif _has_run(unit, config.hash_min_nodes):
            kept[unit.id] = _hash_only(unit, config)
    # A run belongs to the function it sits in (ADR-0017, decision 1). A callback's body is
    # one statement of its function, so the function may have no run of its own: keep it too.
    owners = {function_of(u) for u in kept.values() if u.runs} - kept.keys()
    for unit in candidates:
        if unit.id in kept:
            yield kept[unit.id]
        elif unit.id in owners:
            yield _hash_only(unit, config)


def _hash_only(unit: Unit, config: Config) -> Unit:
    """`unit` prepared and kept for runs alone: its own, or its sub-blocks'."""
    return dataclasses.replace(_prepared(unit, config), hash_only=True)


def _normalised_tokens(unit: Unit, abstracted: Sequence[str]) -> list[tuple[str, str]]:
    """Each token with width, abstracted (`abstracted`: `abstract_tokens` of all the unit's
    tokens), in order, with the layout kept before it. A structure token is not in it."""
    out: list[tuple[str, str]] = []
    end = 0
    for t, text in zip(unit.tokens, abstracted, strict=True):
        if has_width(t):
            out.append((_gap(unit.code[end : t.start], first=end == 0), text))
            end = t.end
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


def _run_nodes(window: Sequence[StatementNode], min_nodes: int) -> int | None:
    """The named nodes of a window of statements, or `None` when it is not a run to hash:
    a statement has no node count, or the sum is under `min_nodes`."""
    counts = [s.nodes for s in window]
    if None in counts:
        return None
    nodes = sum(n for n in counts if n is not None)
    return nodes if nodes >= min_nodes else None


def _has_run(unit: Unit, min_nodes: int) -> bool:
    """Whether `_runs` would find a run in `unit`, without normalising or hashing it."""
    st = unit.statements
    return any(
        _run_nodes(st[i : i + RUN_LENGTH], min_nodes) is not None
        for i in range(len(st) - RUN_LENGTH + 1)
    )


def _runs(unit: Unit, min_nodes: int) -> tuple[StatementRun, ...]:
    """The unit's statement runs with at least `min_nodes` named nodes, once per lines and
    hash. Identifiers are numbered within each run, so a run's hash does not depend on the
    code before it."""
    out: dict[tuple[int, int, str], StatementRun] = {}
    for run, tokens in statement_runs(unit):
        nodes = _run_nodes(run, min_nodes)
        if nodes is None:
            continue
        lines = LineRange(run[0].lines.start, max(s.lines.end for s in run))
        found = StatementRun(lines, nodes, tokens_fingerprint(tokens), raw_fingerprint(tokens))
        out.setdefault((lines.start, lines.end, found.fingerprint), found)
    return tuple(out.values())


def _prepared(unit: Unit, config: Config) -> Unit:
    abstracted = abstract_tokens(unit.tokens)
    tokens = _normalised_tokens(unit, abstracted)
    normalised = "".join(gap + text for gap, text in tokens) if tokens else unit.code
    # One space between tokens, so the fingerprint ignores layout as well as names; the
    # structure tokens are in it, as in a run's hash.
    canonical = " ".join(abstracted) if tokens else unit.code
    runs = _runs(unit, config.hash_min_nodes) if config.hash_min_nodes else ()
    return dataclasses.replace(
        unit, normalised=normalised, fingerprint=code_fingerprint(canonical), runs=runs
    )
