"""The judged check of the pairs windows add (`experiments/fragment_judged.py`)."""

import json
from pathlib import Path
from typing import Any

import pytest
from fakes import FakeJudge
from test_align import CLONE, _pair, _unit

from experiments import fragment_judged as fj
from experiments.prompt_check import UsageLimitError
from experiments.runner import Case, Region
from yotadiff.model import AdapterError, Confidence, Judgement, LineRange, MatchedRange, Verdict


def _added(name: str, i: int, at: int = 100) -> fj.Added:
    """A pair of units at lines 1-4 and `at`; the case's copy is lines 2-3 of the first."""
    new, match = _unit("f", 1, CLONE), _unit("g", at, CLONE)
    regions = [Region(new.file, LineRange(x, x + 1)) for x in (101, 2)]
    return fj.Added(f"{name}/{i}", name, Case(f"c{i}", "", *regions), _pair(new, match))


def _call(a: fj.Added, n: int, verdict: str | None = "extract_shared", **extra: Any) -> Any:
    return {"pair": a.id, "n": n, "verdict": verdict, "confidence": "high", "usable": True,
        "ranges": [[2, 3, 101, 102]], "error": None} | extra  # fmt: skip


@pytest.mark.parametrize(
    ("at", "bad", "extra", "hit", "wrong"),
    [
        (100, 1, {"verdict": "intentional"}, True, False),
        (100, 2, {"verdict": "intentional"}, False, False),
        (100, 2, {"confidence": "medium"}, False, False),
        (100, 2, {"usable": False}, False, False),
        (100, 2, {"ranges": [[4, 4, 100, 100]]}, False, True),  # off the copy
        (100, 2, {"verdict": None}, False, True),  # unanswered: against the rule twice
        (200, 0, {}, False, True),  # not the case's original
        (200, 2, {"confidence": "low"}, False, True),
    ],
)
def test_a_pair_by_majority_of_3(at: int, bad: int, extra: Any, hit: bool, wrong: bool) -> None:
    a = _added(fj.PLANTS, 1, at)
    calls = [_call(a, n, **(extra if n <= bad else {})) for n in (1, 2, 3)]

    v = fj.verdicts(a, calls)

    assert (v["hit"], v["wrong"]) == (hit, wrong)


def test_the_parts_keep_every_patch_in_the_share_and_scale_a_sample() -> None:
    plants = [_added(fj.PLANTS, i) for i in (1, 2)]
    wrong = [_added("partial-v1", i, 200) for i in (1, 2)]
    ran = [{"set": s, "id": f"c{i}", "v1": False} for s in fj.SETS for i in range(1, 5)]
    calls = [_call(a, n) for a in (*plants, wrong[0]) for n in (1, 2, 3)]

    s = fj.summarise(ran, [*plants, *wrong], [*plants, wrong[0]], calls)

    assert (s["hits"], s["wrong_share"], s["mean_added"]) == (2, 2 / 12, 2 / 12)
    assert s["parts"] == {"a": True, "b": False, "c": True} and not s["passes"]


def test_a_sample_takes_the_right_plant_pairs_then_the_cost_sets_then_the_controls() -> None:
    sizes = dict(zip(fj.SETS, (6, 1, 2, 9, 9), strict=True))
    found = [_added(s, i) for s, n in sizes.items() for i in range(n)]
    off = [_added(fj.PLANTS, i, 200) for i in range(50, 60)]  # wrong pairs of plants

    for size, want in ((27, [6, 1, 2, 9, 9]), (20, [6, 1, 2, 9, 2]), (12, [6, 1, 2, 3, 0])):
        picked = fj.draw([*found, *off], size)
        assert picked == fj.draw([*found, *off], size)
        assert [sum(a.set_name == s for a in picked) for s in fj.SETS] == want
        assert all(a.right for a in picked if a.set_name == fj.PLANTS)


def test_calls_keep_to_the_cap_and_resume(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    good, bad = _added(fj.PLANTS, 1), _added(fj.PLANTS, 2)
    ranges = (MatchedRange(LineRange(2, 3), LineRange(101, 102)),)

    def answer(pair: Any) -> Judgement:
        if pair is bad.pair:
            raise AdapterError("fake", "boom")
        return Judgement(Verdict.REUSE_EXISTING, Confidence.HIGH, "", "r", ranges)

    path = tmp_path / "calls.json"
    stopped = {"pair": good.id, "n": 1, "verdict": None, "error": fj.UNFINISHED}
    path.write_text(json.dumps([stopped]))
    monkeypatch.setattr(fj, "CAP", 4)
    judge = FakeJudge(answer)
    assert len(fj.run_calls([good, bad], judge, path)) == 4  # the stopped one counts
    assert len(judge.calls) == 3
    monkeypatch.setattr(fj, "CAP", 100)

    calls = fj.run_calls([good, bad], judge, path)

    assert sorted(c["n"] for c in calls if c["verdict"] and c["pair"] == good.id) == [1, 2, 3]
    assert len(judge.calls) == 12  # 3 answers, and 3 tries for each of 3 failing calls
    assert json.loads(path.read_text()) == calls
    assert fj.run_calls([good, bad], judge, path) == calls and len(judge.calls) == 12


def test_a_usage_limit_stops_the_run_and_the_call_is_asked_again(tmp_path: Path) -> None:
    def limited(pair: Any) -> Judgement:
        raise AdapterError("fake", "error result: 'You have hit your limit'")

    items, path = [_added(fj.PLANTS, i) for i in range(20)], tmp_path / "calls.json"
    with pytest.raises(UsageLimitError):
        fj.run_calls(items, FakeJudge(limited), path)

    assert len(json.loads(path.read_text())) <= fj.WORKERS
    calls = fj.run_calls(items, FakeJudge(), path)
    assert sum(c["verdict"] is not None for c in calls) == 60
