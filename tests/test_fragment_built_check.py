"""The check of the built window search (`experiments/fragment_built_check.py`)."""

from pathlib import Path
from typing import Any

import pytest
from test_fragment_retrieval import _row
from test_pipeline import CONFIG, FRAGMENT, FRAGMENT_ON, SUM_ID, World

from experiments import fragment_built_check as fb
from experiments import runner
from experiments.fragment_retrieval import Harness
from yotadiff.model import LineRange
from yotadiff.pipeline import load_build


def test_the_built_path_hands_on_what_a_check_does(tmp_path: Path) -> None:
    w = World(tmp_path / "repo", head_files={"src/report/print.ts": FRAGMENT})
    info = w.build(FRAGMENT_ON).info
    load_build(w.index, w.store, info)
    transform = w.store.get_transform(FRAGMENT_ON.version)
    assert transform is not None
    ports = runner.Ports(w.repo, w.parser, w.embedder, w.index, w.store, w.judge)
    h = Harness(ports, FRAGMENT_ON, transform, w.fx.root, info, ())

    built = fb.run_patch(h, w.fx._git("diff", w.base, w.head) + "\n", "case")
    assert w.check(FRAGMENT_ON).failure is None

    (pair,) = built.pairs
    (judged,) = w.judge.calls
    assert (pair.new.id, pair.match.id) == (judged.new.id, judged.match.id)
    assert pair.scores.window == judged.scores.window
    assert built.added()["added"] == [(pair.new.id, SUM_ID)]
    # Line 1 is in the function, but in none of its windows.
    for lines, hit in ((LineRange(5, 11), True), (LineRange(1, 1), False)):
        planted = runner.Region(pair.new.file, lines)
        original = runner.Region(pair.match.file, LineRange(4, 10))
        side = built.side(runner.Case("c", "", original, planted))
        assert (side["v1"], side["hit"], side["functions"]) == (False, hit, True)


def _side(window: float | None = None, v1: bool = False, **extra: Any) -> dict[str, Any]:
    hit = window is not None and window >= fb.CUT
    return {"v1": v1, "window": window, "hit": hit, "functions": hit, **extra}


@pytest.mark.parametrize(
    ("logged", "logged_control", "built", "control", "agree", "cause"),
    [
        (0.75, None, _side(0.74996), _side(), False, "rounding"),
        (0.75, None, _side(0.7499), _side(), False, None),
        (0.8, None, _side(0.8), _side(0.8), False, None),
        (0.7, None, _side(0.7, v1=True), _side(), False, None),
        (0.75, None, _side(0.74996, v1=True), _side(), True, None),
        (0.8, 0.75, _side(0.8), _side(0.74999), False, "rounding"),
    ],
)
def test_a_case_that_differs(
    logged: float, logged_control: float | None, built: Any, control: Any, agree: bool, cause: Any
) -> None:
    b = {"plant": [_row(logged)], "control": [_row(logged_control)] if logged_control else []}
    case = {"id": "f", "arms": {"v1": {"plant": [], "control": []}, "b": b}}
    out = fb.compare([{"id": "f", "plant": built, "control": control}], [case], CONFIG)

    (row,) = out["differ"]
    assert (row["agree"], row["cause"], out["agree"]) == (agree, cause, int(agree))
    assert out["unexplained"] == ([] if agree or cause else ["f"])


def test_the_cost_in_both_readings_beside_the_log() -> None:
    none: dict[str, Any] = {"added": [], "added_s4d": []}
    control = {"added": [("n", "x"), ("n", "y")], "added_s4d": [("n", "x")]}
    rows = [{"set": "fragments-v1", "id": i, "plant": none, "control": control} for i in "ab"]
    logged = [
        {"set": fb.fo.CONTROLS, "id": "a", "v1": ["0>2"], "arms": {"b": {"0>1": 0.75, "0>2": 0.9}}},
        {"set": fb.fo.CONTROLS, "id": "b", "v1": [], "arms": {"b": {"0>1": 0.74, "0>2": 0.8}}},
        {"set": "partial-v1", "id": "p", "v1": [], "arms": {"b": {}}},
    ]
    out = fb.cost(rows, logged, ["n", "x", "y"])

    assert out["built"]["fragments-v1 control"] == {"added": 2, "added_s4d": 1}
    assert out["logged"] == {"fragments-v1 control": 1, "all patches": pytest.approx(2 / 3)}
    differ = {"id": "b", "logged": [("n", "y")], "built": [("n", "x")]}
    assert out["controls_that_differ"] == [differ]
