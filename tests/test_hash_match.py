"""The hash-match runner (`experiments/hash_match.py`): hashing, pairing, collisions, summary."""

import random
from dataclasses import replace

import pytest

from experiments import hash_match as hm
from experiments.runner import Case, Region
from yotadiff.adapters.ts_parser import TypeScriptParser
from yotadiff.model import Change, Config, LineRange, StatementNode, Unit

CONFIG = Config(version="t")
# Three flat statements, about 25 named nodes.
BODY = "  const v = load(key, 1)\n  cache.set(key, v)\n  emit('set', key, v)\n"


def _parse(path: str, source: str) -> list[Unit]:
    return list(TypeScriptParser().parse(path, source))


def _changed(units: list[Unit], lines: LineRange) -> list[Unit]:
    return [replace(u, change=Change.MODIFIED, changed_lines=(lines,)) for u in units]


def test_runs_are_renumbered_on_their_own_so_a_renamed_copy_matches() -> None:
    a = hm.hashed(_parse("src/a.ts", f"function a(key) {{\n{BODY}  return 1\n}}\n"), CONFIG)
    renamed = BODY.replace("key", "k").replace("v", "w")
    b = hm.hashed(_parse("src/b.ts", f"function b(k) {{\n  log(k)\n{renamed}}}\n"), CONFIG)
    assert {r.fingerprint for r in a["run3"]} & {r.fingerprint for r in b["run3"]}
    assert not {u.fingerprint for u in a["unit"]} & {u.fingerprint for u in b["unit"]}


def test_a_whole_function_of_the_run_length_is_a_run() -> None:
    units = hm.hashed(_parse("src/a.ts", f"function a(key) {{\n{BODY}}}\n"), CONFIG)
    assert [r.lines for r in units["run3"]] == [LineRange(2, 4)]
    assert units["run4"] == []


def test_pairs_are_right_only_against_the_original_and_skip_replaced_functions() -> None:
    donor = _parse("src/a.ts", f"function a(key) {{\n{BODY}  return 1\n}}\n")
    other = _parse("src/c.ts", f"function c(key) {{\n  go()\n{BODY}}}\n")
    index = hm.Index.of(hm.hashed(donor + other, CONFIG))
    host = _parse("src/b.ts", f"function b(key) {{\n  log(key)\n{BODY}}}\n")
    diff = hm.hashed(_changed(host, LineRange(3, 5)), CONFIG)
    case = Case("x", "", Region("src/a.ts", LineRange(2, 4)), Region("src/b.ts", LineRange(3, 5)))
    pairs = index.pairs(diff, frozenset(), case)
    run3 = [p for p in pairs if p[0] == "run3"]
    assert sorted(p[2] for p in run3) == [False, True]  # src/c.ts holds the run too
    assert all(p[1] > 0 for p in pairs)
    c_function = next(u.id for u in other if u.symbol == "c")
    kept = index.pairs(diff, frozenset({c_function}), case)
    assert [p[2] for p in kept if p[0] == "run3"] == [True]


def test_a_run_over_no_changed_line_is_not_paired() -> None:
    donor = _parse("src/a.ts", f"function a(key) {{\n{BODY}}}\n")
    index = hm.Index.of(hm.hashed(donor, CONFIG))
    host = _parse("src/b.ts", f"function b(key) {{\n{BODY}  log(key)\n}}\n")
    diff = hm.hashed(_changed(host, LineRange(5, 5)), CONFIG)
    case = Case("x", "", Region("src/a.ts", LineRange(2, 4)))
    assert [p for p in index.pairs(diff, frozenset(), case) if p[0] == "run3"] == []


def test_size_refuses_statements_without_a_count() -> None:
    (unit,) = _parse("src/a.ts", f"function a(key) {{\n{BODY}}}\n")
    assert hm.size(unit) > 0
    old = replace(unit, statements=(StatementNode("x", LineRange(2, 2), 0, 1),))
    with pytest.raises(ValueError, match="node count"):
        hm.size(old)


def test_collisions_count_pairs_across_functions_only() -> None:
    source = f"function a(key) {{\n{BODY}{BODY}}}\nfunction c(key) {{\n{BODY}}}\n"
    units = hm.hashed(_parse("src/a.ts", source), CONFIG)
    out = hm.collisions({"run3": units["run3"]}, random.Random(1))
    # a's two copies and c's one: two pairs across functions, none within a.
    assert out["run3"]["0"]["pairs"] == 2
    (sampled,) = out["run3"]["20"]["sample"]
    assert {sampled["a"].split(":")[1], sampled["b"].split(":")[1]} <= {"2-4", "5-7", "10-12"}
    assert sampled["a"] != sampled["b"]
    assert out["run3"]["50"]["pairs"] == 0  # three statements of about 25 nodes


def _row(set_name: str, plant: list[list[object]], **extra: object) -> dict[str, object]:
    return {"set": set_name, "id": "x", "statements": 5, "plant": plant, **extra}


def test_summary_applies_rules_one_to_three() -> None:
    rows = [
        _row("partial-v1", [["run3", 40, True]]),
        _row("fragments-v1", [["run3", 40, True]], control=[]),
        _row("fragments-v2", [["run3", 25, True], ["run3", 25, False]], edit="rename"),
    ]
    out = hm.summarise(rows)
    assert "run3@30" in out["passes_1_3"]  # the other pair is under the floor
    assert "run3@20" in out["passes_1_3"]  # one other pair over three patches
    assert "run3@50" not in out["passes_1_3"]  # nothing found
    assert "run3@0" not in out["passes_1_3"]  # floor 0 is context only
    assert out["sets"]["fragments-v2"]["run3@20"]["by_edit"] == {"rename": "1/1"}
    rows[1]["control"] = [["run3", 40, True]]
    assert "run3@30" not in hm.summarise(rows)["passes_1_3"]


def test_a_plant_shorter_than_the_run_is_not_eligible() -> None:
    rows = [_row("partial-v1", [], statements=2), _row("partial-v1", [["run3", 40, True]])]
    cell = hm.summarise(rows)["sets"]["partial-v1"]["run3@30"]
    assert (cell["eligible"], cell["eligible_recall"], cell["recall"]) == (1, 1.0, 0.5)
