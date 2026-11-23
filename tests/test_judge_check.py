"""The judge-model check's pair sample and summary (`experiments/judge_check.py`)."""

from collections import Counter
from typing import Any

import pytest

from experiments import judge_check
from experiments.judge_check import Row


def _row(case: str, right: bool, logged: str | None, cosine: float = 0.5) -> Row:
    return Row("ds", case, right, cosine, logged, None if logged is None else "high")


def test_a_missed_case_gives_its_highest_cosine_right_pair() -> None:
    rows = [
        _row("c1", True, "intentional", 0.7),
        _row("c1", True, "not_similar", 0.9),
        _row("c1", False, "reuse_existing", 0.95),
        _row("c2", True, "reuse_existing", 0.8),
        _row("c2", True, "intentional", 0.99),
    ]

    picked = judge_check.select(rows, seed=1)

    missed = [r for s, r in picked if s == "missed"]
    assert missed == [rows[1]]  # c2 has a flagged right pair, so it is not missed
    assert ("wrong_flagged", rows[2]) in picked


def test_a_missed_pair_is_not_drawn_again_and_unjudged_rows_are_left_out() -> None:
    rows = [_row("c1", True, "intentional"), _row("c2", False, None)]

    picked = judge_check.select(rows, seed=1)

    assert picked == [("missed", rows[0])]


def test_each_stratum_draws_up_to_its_quota_and_the_draw_is_stable() -> None:
    rows = [_row(f"w{i}", False, "not_similar") for i in range(50)]
    rows += [_row(f"f{i}", False, "extract_shared") for i in range(5)]

    picked = judge_check.select(rows, seed=7)

    counts = Counter(s for s, _ in picked)
    assert counts == {"wrong_dismissed": judge_check.QUOTAS["wrong_dismissed"], "wrong_flagged": 5}
    assert picked == judge_check.select(rows, seed=7)


def _out(stratum: str, right: bool, logged: str, a: str | None, b: str | None) -> dict[str, Any]:
    return {"stratum": stratum, "right": right, "logged": logged, "a": a, "b": b}


def test_summarise_counts_actionable_calls_agreement_and_precision_per_model() -> None:
    rows = [
        _out("missed", True, "intentional", "intentional", "extract_shared"),
        _out("wrong_flagged", False, "reuse_existing", "reuse_existing", "not_similar"),
        _out("right_flagged", True, "extract_shared", "intentional", None),
    ]

    s = judge_check.summarise(rows, ["a", "b"])

    assert s["strata"]["missed"] == {"pairs": 1, "logged": 0, "a": 0, "b": 1}
    assert s["models"]["logged"]["precision"] == pytest.approx(0.5)
    assert s["models"]["a"] == {
        "answered": 3, "same_verdict": 2, "same_actionable": 2,
        "flags": 1, "right_flags": 0, "precision": 0.0,
    }  # fmt: skip
    assert s["models"]["b"]["answered"] == 2
    assert s["models"]["b"]["precision"] == 1.0


def test_missed_cases_over_the_quota_are_drawn_at_random(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setitem(judge_check.QUOTAS, "missed", 2)
    rows = [_row(f"c{i}", True, "intentional") for i in range(6)]

    draws = {tuple(r.case for _, r in judge_check.select(rows, seed=s)) for s in range(10)}

    assert all(len(d) == 2 for d in draws)
    assert draws != {("c0", "c1")}  # not just the first two in dataset order
