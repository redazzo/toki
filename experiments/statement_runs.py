"""Runs of consecutive statements cut from a function, for the experiments that hash them
(`fragment_harvest`, `hash_match`, `hash_proof`), and `run_at`, the cut itself, which
`fragment_options` shares.

These were the product's statement windows (`toki.model.windows`, stride 1, any size)
until ADR-0016 removed windows from search; the cut is the same. A run keeps its function's
level, so `prepare_runs` lifts the F4 statement floors that a window never had: a run of
2 statements is prepared like one of 20.
"""

from collections.abc import Iterable, Iterator
from dataclasses import replace
from functools import cache

from toki.model import Config, Level, LineRange, Unit, tokens_in
from toki.stages.prepare import prepare


def run_at(unit: Unit, first: int, size: int, symbol: str) -> Unit:
    """The run of `size` statements of `unit` from its statement `first`, named `symbol`: a
    `Unit` whose `parent` is `unit`. It keeps that unit's file, level, change and changed
    lines, and has its own lines, code (with its first line's indent), tokens and statements,
    and no normalised code until stage 2 makes it."""
    run = unit.statements[first : first + size]
    start, end = run[0].start, run[-1].end
    line = unit.code.rfind("\n", 0, start) + 1
    if not unit.code[line:start].strip():
        start = line  # the indent, as the parser keeps a unit's
    return replace(
        unit,
        symbol=symbol,
        lines=LineRange(run[0].lines.start, max(s.lines.end for s in run)),
        code=unit.code[start:end],
        tokens=tokens_in(unit, start, end),
        statements=tuple(replace(s, start=s.start - start, end=s.end - start) for s in run),
        parent=unit.id,
        normalised=None,
        fingerprint=None,
    )


def statement_runs(unit: Unit, size: int, any_level: bool = False) -> Iterator[Unit]:
    """Every run of `size` consecutive statements of a function, one from each start, a
    function of exactly `size` statements included; none for a function with fewer, or for a
    unit that is not a function. With `any_level`, a sub-block's runs too (`hash_proof`).

    Each is cut by `run_at`; `prepare_runs` gives it its own normalised code. Its symbol names
    the unit, its lines and the first statement's number, so run ids differ from each other
    and from unit ids.
    """
    n = len(unit.statements)
    if (unit.level is not Level.FUNCTION and not any_level) or n < size:
        return
    for i in range(n - size + 1):
        yield run_at(unit, i, size, f"{unit.symbol}@{unit.lines.start}-{unit.lines.end}#{i}")


@cache
def floorless(config: Config) -> Config:
    """`config` with F4's statement floors at 1, made once per config."""
    return replace(config, min_statements=1, min_block_statements=1)


def prepare_runs(runs: Iterable[Unit], config: Config) -> tuple[Unit, ...]:
    """`runs` through stage 2 with no statement floor: `config.exclude_globs` still apply."""
    return prepare(runs, floorless(config))
