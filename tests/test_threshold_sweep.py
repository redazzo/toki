"""What a cosine cut keeps of a judged run (`experiments/threshold_sweep.py`)."""

import pytest

from experiments import threshold_sweep
from experiments.e2_compare import Flag


def _flag(case: str, cosine: float, right: bool) -> Flag:
    return Flag(case, {"embedding_cosine": cosine, "alignment": None}, right, ())


FLAGS = [_flag("c1", 0.9, True), _flag("c1", 0.55, True), _flag("c2", 0.6, True),
         _flag("c3", 0.45, False)]  # fmt: skip


def test_a_cut_keeps_the_flags_at_or_above_it_and_counts_the_judge_calls_it_saves() -> None:
    out = threshold_sweep.at_cut(FLAGS, [0.3, 0.5, 0.6, 0.9], 0.5)

    assert out["hits"] == 2
    assert out["flags"] == 3
    assert out["precision"] == 1.0
    assert out["judge_calls"] == 3
    assert out["judge_calls_share"] == pytest.approx(0.75)


def test_keeps_all_is_the_lowest_best_right_cosine_over_hit_cases() -> None:
    assert threshold_sweep.keeps_all(FLAGS) == pytest.approx(0.6)
