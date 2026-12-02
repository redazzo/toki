"""Runs of statements for the experiments that hash them (`experiments/statement_runs.py`)."""

from collections.abc import Sequence
from dataclasses import replace

import pytest

from experiments.statement_runs import prepare_runs, statement_runs
from yotadiff.adapters.ts_parser import TypeScriptParser
from yotadiff.model import Change, Config, Level, LineRange, Unit
from yotadiff.stages.prepare import prepare

CONFIG = Config(version="t")  # `min_statements` 5


def _function(statements: int, name: str = "f") -> Unit:
    body = "".join(f"  step{i}(a, {i})\n" for i in range(statements))
    source = f"function {name}(a) {{\n{body}}}\n"
    units: Sequence[Unit] = TypeScriptParser().parse("src/a.ts", source)
    return units[0]


@pytest.mark.parametrize(("n", "size", "starts"), [(1, 2, []), (2, 2, [0]), (4, 2, [0, 1, 2])])
def test_a_function_gives_a_run_from_each_start(n: int, size: int, starts: list[int]) -> None:
    unit = _function(n)
    out = list(statement_runs(unit, size))
    assert [r.lines for r in out] == [LineRange(2 + i, 1 + size + i) for i in starts]
    assert all(r.level is Level.FUNCTION and r.parent == unit.id for r in out)
    assert all(s.nodes is not None for r in out for s in r.statements)


def test_a_sub_block_gives_none() -> None:
    assert not list(statement_runs(replace(_function(9), level=Level.BLOCK), 2))


def test_a_runs_code_tokens_and_statements_are_its_own() -> None:
    (unit,) = prepare([_function(7)], CONFIG)
    unit = replace(unit, change=Change.MODIFIED, changed_lines=(LineRange(4, 4),))
    raw = list(statement_runs(unit, 5))[1]
    assert raw.code == "\n".join(f"  step{i}(a, {i})" for i in range(1, 6))
    assert [raw.code[s.start : s.end] for s in raw.statements] == [
        f"step{i}(a, {i})" for i in range(1, 6)
    ]
    assert all(raw.code[t.start : t.end] == t.text for t in raw.tokens)
    assert (raw.change, raw.changed_lines) == (Change.MODIFIED, (LineRange(4, 4),))
    assert raw.normalised is None and raw.fingerprint is None  # not the function's
    (run,) = prepare_runs([raw], CONFIG)
    assert run.normalised is not None and run.fingerprint != unit.fingerprint


def test_run_ids_differ_from_each_other_and_from_unit_ids() -> None:
    units = [_function(6), _function(8, "g")]
    ids = [r.id for u in units for n in (2, 3) for r in statement_runs(u, n)]
    every = ids + [u.id for u in units]
    assert len(set(every)) == len(every)


def test_prepare_runs_has_no_statement_floor_but_keeps_the_excludes() -> None:
    runs = list(statement_runs(_function(4), 2))
    assert not prepare(runs, CONFIG)  # under `min_statements`, as a function
    assert len(prepare_runs(runs, CONFIG)) == 3
    assert not prepare_runs(runs, replace(CONFIG, exclude_globs=("src/**",)))
