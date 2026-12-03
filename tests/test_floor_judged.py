"""The judged run of what floor 4 adds (`experiments/floor_judged.py`), with a fake judge."""

from pathlib import Path

import pytest
from fakes import FakeJudge

from experiments import floor_judged as fj
from experiments import runner
from yotadiff import model as m


def _unit(file: str, start: int, end: int, parent: str | None = None) -> m.Unit:
    level = m.Level.BLOCK if parent else m.Level.FUNCTION
    return m.Unit(file, "f", level, m.LineRange(start, end), "x()", parent=parent)


def _pair(new: m.Unit, match: m.Unit, cosine: float) -> m.Pair:
    return m.Pair(new, match, m.Scores(cosine))


def test_stand_ins_prefer_the_right_pair_then_the_best_cosine() -> None:
    host, donor, other = _unit("a.ts", 1, 9), _unit("b.ts", 1, 9), _unit("c.ts", 1, 9)
    block = _unit("a.ts", 2, 4, parent=host.id)
    case = runner.Case("d1", "", runner.Region("b.ts", m.LineRange(1, 3)),
                       runner.Region("a.ts", m.LineRange(2, 4)))  # fmt: skip
    wrong = _pair(host, donor, 0.9)  # host's lines 1-9 overlap the plant, so it is right too
    right = _pair(block, donor, 0.7)
    far = _pair(host, other, 0.8)
    chosen = fj.stand_ins([wrong, right, far], case)
    assert chosen[(host.id, donor.id)] is wrong
    assert chosen[(host.id, other.id)] is far
    assert fj.stand_ins([right, wrong], None)[(host.id, donor.id)] is wrong


def _item(i: str, target: str, unit: str, worth: bool | None, group: str = "patch") -> fj.Doc:
    return {"id": i, "target": target, "unit": unit, "worth": worth, "group": group}


ITEMS = [
    _item("t/d1/plant/1", "t", "d1/plant", True),
    _item("t/d1/plant/2", "t", "d1/plant", None),
    _item("t/d2/control/1", "t", "d2/control", None),
    _item("t/d3/plant/1", "t", "d3/plant", False),
    _item("t/diff/f1/1", "t", "f1", None, "diff"),
    _item("t/diff/f2/1", "t", "f2", None, "diff"),
]
CASES = [
    {"target": "t", "id": "d1", "kind": "duplication", "part": "held_out", "control": None},
    {"target": "t", "id": "d2", "kind": "duplication", "part": "held_out", "control": {}},
    {"target": "t", "id": "d3", "kind": "duplication", "part": "development", "control": None},
]


def test_draw_and_judged() -> None:
    sample = fj.draw(ITEMS, CASES, {"t/d1"}, patches=5, functions=1)
    assert sample["a"] == ["t/d1"]
    assert sample["b"] == ["t/d1/plant", "t/d2/control", "t/d2/plant"]  # development left out
    assert len(sample["c"]) == 1
    ids = {i["id"] for i in fj.judged(ITEMS, sample)}
    assert {"t/d1/plant/1", "t/d1/plant/2", "t/d2/control/1"} <= ids
    assert "t/d3/plant/1" not in ids and len(ids) == 4


def _calls(key: str, verdicts: list[str | None]) -> list[fj.Doc]:
    return [{"pair": key, "n": n, "verdict": v, "confidence": "high", "error": None}
            for n, v in enumerate(verdicts, 1)]  # fmt: skip


def test_verdict_by_majority_and_missing_counts_as_harm() -> None:
    calls = _calls("a", ["extract_shared", "not_similar", "reuse_existing"])
    calls += _calls("b", ["extract_shared", None, None])
    a, b = fj.verdict("a", calls), fj.verdict("b", calls)
    assert a["actionable"] and a["harm"] and a["high"]
    assert not b["actionable"] and b["harm"] and b["missing"] == 2


def test_sheet_hides_nothing_but_the_verdict_and_summary_needs_labels() -> None:
    calls = _calls("t/d1/plant/2", ["extract_shared"] * 3)
    calls += _calls("t/d1/plant/1", ["reuse_existing"] * 3)
    calls += _calls("t/d2/control/1", ["not_similar"] * 3)
    calls += _calls("t/diff/f1/1", ["intentional"] * 3)
    sample = {"a": ["t/d1"], "b": ["t/d1/plant", "t/d2/control"], "c": ["t/f1"]}
    items = fj.judged(ITEMS, sample)
    sheet = fj.sheet(items, calls)
    assert "t/d1/plant/2" in sheet and "t/d1/plant/1" not in sheet  # a set label needs none
    assert len(sheet) == 3  # the one actionable pair among every other one
    with pytest.raises(ValueError):
        fj.summarise(items, sample, calls, {})
    out = fj.summarise(items, sample, calls, {"t/d1/plant/2": {"worth": False}})
    assert out["a"]["actionable"] == 1 and out["parts"]["a"]
    assert out["b"]["harmed"] == 1 and out["b"]["share"] == 0.5 and not out["parts"]["b"]
    assert out["c"]["harmed"] == 0 and out["parts"]["c"] and not out["passes"]


def test_run_calls_resumes_and_stops_at_a_usage_limit(tmp_path: Path) -> None:
    pair = _pair(_unit("a.ts", 1, 9), _unit("b.ts", 1, 9), 0.8)
    item = fj.Item("x", "patch", "t", "d1/plant", "held_out", None, pair)
    path = tmp_path / "calls.json"
    calls = fj.run_calls({"x": item}, FakeJudge(), path)
    assert sorted(c["n"] for c in calls) == [1, 2, 3] and all(c["verdict"] for c in calls)
    assert fj.run_calls({"x": item}, FakeJudge(), path) == calls  # nothing left to ask

    def limit(_: m.Pair) -> m.Judgement:
        raise m.AdapterError("claude", "usage limit reached")

    y = fj.Item("y", "patch", "t", "d1/plant", "held_out", None, pair)
    with pytest.raises(fj.UsageLimitError):
        fj.run_calls({"y": y}, FakeJudge(limit), tmp_path / "other.json")
