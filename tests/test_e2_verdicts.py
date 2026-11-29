"""Where E2's arm (b) lost a case (`experiments/e2_verdicts.py`), from the verdict rows and
arm (b)'s outcome events."""

from typing import Any

import pytest

from experiments import e2_verdicts
from yotadiff.model import Outcome

DROPPED, LOGGED = Outcome.DROPPED_BY_GUARDRAIL, Outcome.LOGGED


def _row(case: str, right: bool, a: str, b: str) -> dict[str, Any]:
    return {"case": case, "right": right, "a": a, "b": b}


def test_a_case_with_no_right_pair_actionable_in_arm_b_was_lost_at_the_judge() -> None:
    assert e2_verdicts.lost_at([]) == "judge"


def test_a_right_pair_with_no_event_of_its_own_was_merged_away() -> None:
    assert e2_verdicts.lost_at([[], [DROPPED]]) == "merge"


def test_right_pairs_all_dropped_by_a_range_check_were_lost_there() -> None:
    drops = [[DROPPED]] * 2
    assert e2_verdicts.lost_at(drops) == "range_check"


def test_a_right_pair_that_became_a_finding_points_past_stage_8s_merge() -> None:
    assert e2_verdicts.lost_at([[LOGGED]]) == "delivery"


def test_per_case_counts_right_actionable_pairs_and_names_the_loss_only_for_lost_cases() -> None:
    rows = [
        _row("c1", True, "reuse_existing", "reuse_existing"),
        _row("c1", True, "extract_shared", "intentional"),
        _row("c1", False, "reuse_existing", "reuse_existing"),
        _row("c2", True, "extract_shared", "intentional"),
        _row("c3", True, "reuse_existing", "reuse_existing"),
    ]
    events: list[list[Outcome]] = [[], [LOGGED], [LOGGED], [], [LOGGED]]

    out = e2_verdicts.per_case(rows, events, hits_a={"c1", "c2", "c3"}, hits_b={"c3"})

    assert out["c1"] == {
        "hit_a": True, "hit_b": False, "right_actionable_a": 2, "right_actionable_b": 1,
        "lost_at": "merge",
    }  # fmt: skip
    assert out["c2"]["lost_at"] == "judge"
    assert "lost_at" not in out["c3"]


def test_a_store_with_no_verdict_for_any_captured_pair_is_refused() -> None:
    e2_verdicts.require_judged("set", ["not_similar", None])  # some judged: fine
    e2_verdicts.require_judged("set", [])  # nothing captured: nothing to check
    with pytest.raises(RuntimeError, match="no captured pair has a cached verdict"):
        e2_verdicts.require_judged("set", [None, None])
