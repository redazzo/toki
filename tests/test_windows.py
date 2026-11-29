"""Statement windows (`model/windows.py`, ADR-0008 decision 1)."""

from collections.abc import Sequence
from dataclasses import replace

import pytest

from experiments import fragment_options as fo
from yotadiff.adapters.ts_parser import TypeScriptParser
from yotadiff.model import (
    INDEX_WINDOW_STRIDE,
    Change,
    Config,
    Level,
    LineRange,
    Unit,
    statement_windows,
)
from yotadiff.stages.prepare import prepare

CONFIG = Config(version="t")

# Flat statements: 10 in `load`, with compound headers and one line holding two statements.
NESTED = """export class Loader {
  load(path: string, retries: number) {
    let last = null
    for (let i = 0; i < retries; i++) {
      const out = this.read(path); count(out)
      if (out.ok) {
        return out
      }
      last = out.error
    }
    log("gave up", last)
    throw last
  }
}
"""


def _units(source: str) -> Sequence[Unit]:
    return TypeScriptParser().parse("src/a.ts", source)


def _function(statements: int, name: str = "f") -> Unit:
    body = "".join(f"  step{i}(a, {i})\n" for i in range(statements))
    return _units(f"function {name}(a) {{\n{body}}}\n")[0]


@pytest.mark.parametrize(
    ("n", "stride", "starts"),
    [(4, 1, []), (5, 1, []), (6, 1, [0, 1]), (6, 2, [0]), (9, 2, [0, 2, 4]), (10, 2, [0, 2, 4])],
)
def test_a_function_gives_the_windows_of_its_stride(n: int, stride: int, starts: list[int]) -> None:
    unit = _function(n)
    out = list(statement_windows(unit, stride))
    assert [w.lines for w in out] == [LineRange(2 + i, 6 + i) for i in starts]
    assert all(w.level is Level.WINDOW and w.parent == unit.id for w in out)
    assert all(len(w.statements) == 5 for w in out)


@pytest.mark.parametrize(
    ("n", "whole", "starts"),
    [(1, True, []), (2, False, []), (2, True, [0]), (4, False, [0, 1, 2])],
)
def test_other_sizes_and_the_whole_function(n: int, whole: bool, starts: list[int]) -> None:
    out = list(statement_windows(_function(n), 1, size=2, whole=whole))
    assert [w.lines for w in out] == [LineRange(2 + i, 3 + i) for i in starts]
    assert all(s.nodes is not None for w in out for s in w.statements)


def test_a_sub_block_or_a_window_gives_none() -> None:
    unit = _function(9)
    assert not list(statement_windows(replace(unit, level=Level.BLOCK), 1))
    assert not [v for w in statement_windows(unit, 1) for v in statement_windows(w, 1)]


def test_a_windows_code_tokens_and_statements_are_its_own() -> None:
    (unit,) = prepare([_function(7)], CONFIG)
    unit = replace(unit, change=Change.MODIFIED, changed_lines=(LineRange(4, 4),))
    raw = list(statement_windows(unit, 1))[1]
    assert raw.code == "\n".join(f"  step{i}(a, {i})" for i in range(1, 6))
    assert [raw.code[s.start : s.end] for s in raw.statements] == [
        f"step{i}(a, {i})" for i in range(1, 6)
    ]
    assert all(raw.code[t.start : t.end] == t.text for t in raw.tokens)
    assert (raw.change, raw.changed_lines) == (Change.MODIFIED, (LineRange(4, 4),))
    assert raw.normalised is None and raw.fingerprint is None  # not the function's
    (window,) = prepare([raw], CONFIG)
    assert window.normalised is not None and window.fingerprint != unit.fingerprint


def test_window_ids_are_stable_and_meet_no_other_id() -> None:
    units = _units(NESTED + "function other(a) {\n" + "  go(a)\n" * 8 + "}\n")
    ids = [w.id for u in units for w in statement_windows(u, 1)]
    assert ids and ids == [w.id for u in units for w in statement_windows(u, 1)]
    every = ids + [u.id for u in units]
    assert len(set(every)) == len(every)
    # Two functions of one symbol that start on one line, their first statements on it too.
    pair = [replace(_function(6), lines=LineRange(1, n)) for n in (7, 9)]
    ids = [w.id for u in pair for w in statement_windows(u, 2)]
    assert len(set(ids)) == 2


@pytest.mark.parametrize("stride", [fo.DIFF_STRIDE, fo.INDEX_STRIDE])
def test_they_are_the_windows_the_experiment_measured(stride: int) -> None:
    """Arm b of `fragment_options`, apart from the level and the symbol its ids are made of."""
    assert INDEX_WINDOW_STRIDE == fo.INDEX_STRIDE
    units = prepare([*_units(NESTED), _function(9, "plain")], CONFIG)
    mine = prepare((w for u in units for w in statement_windows(u, stride)), CONFIG)
    measured = fo.windows_of(units, stride, CONFIG)
    assert len(mine) > 3
    assert [replace(w, level=Level.FUNCTION, symbol="") for w in mine] == [
        replace(w, symbol="") for w in measured
    ]
