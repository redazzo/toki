"""The scoring and the rule of the edited-copy comparison (`fragment_edit_options.py`)."""

import gzip
import json
from typing import Any

import pytest
from test_fragment_options import V1, _armed
from test_fragment_retrieval import _row

from experiments import fragment_edit_options as fe


def _edited(base: str, edit: str, *found: str, **extra: Any) -> dict[str, Any]:
    """A case whose right pair each of `found` scores at 1.0, and no other arm does."""
    case = _armed([], [], id=f"{base}-{edit}", base=base, edit=edit, **extra)
    case["arms"] = {
        arm: {"plant": [_row(1.0)] if arm in found else [], "control": []}
        for arm in ("v1", *fe.CUTS)
    }
    return case


def _cost(**scores: float) -> dict[str, Any]:
    arms = {arm: {"0>1": scores[arm]} if arm in scores else {} for arm in fe.CUTS}
    return {"set": "s", "v1": [], "arms": arms}


def test_the_logged_cost_confirms_the_fixed_cuts() -> None:
    cost = fe.check_cost(json.loads(gzip.decompress(fe.LOGGED.read_bytes()))["costs"])

    means = {arm: round(c["mean_by_cut"][c["cut"]], 2) for arm, c in cost.items()}
    assert means == {"d": 0.11, "a": 0.37, "b": 0.31, "c50": 0.1}


@pytest.mark.parametrize(
    "scores",
    [
        [{"d": 1.0}],  # d is over the limit
        [{"a": 0.65, "b": 0.6}],  # b would do at 0.7
    ],
)
def test_another_cost_than_the_logged_one_is_refused(scores: list[dict[str, float]]) -> None:
    with pytest.raises(ValueError, match="is not the lowest cut"):
        fe.check_cost([_cost(**s) for s in scores])


def test_a_cost_at_the_limit_is_within_it() -> None:
    costs = [_cost(a=0.7, b=0.75, d=1.0, c50=0.3), _cost(a=0.65, b=0.7)]

    assert fe.check_cost(costs)["b"]["mean_by_cut"][0.75] == 0.5


def test_every_case_is_scored() -> None:
    cases = [
        _edited("f1", "delete", "a", statements=4),
        _edited("f2", "delete", shape="split", statements=4, parts_checked=[True, False]),
    ]
    out = fe.survival(cases, V1, "a", 0.7, True)

    assert (out["all"]["found"], out["all"]["n"]) == (1, 2)  # an F4 drop is a miss
    assert out["by_shape"]["split"]["found"] == 0


def test_a_found_control_takes_its_case_out() -> None:
    cases = [_edited("f1", "delete", "a", "d"), _edited("f2", "delete", "a")]
    cases[0]["arms"]["a"]["control"] = [_row(0.7)]

    assert fe.survival(cases, V1, "a", 0.7, False)["all"]["excluded"] == 1
    assert fe.survival(cases, V1, "d", 1.0, False)["all"]["n"] == 2


def test_the_figure_is_the_unweighted_mean_over_the_kinds_in_union_with_v1() -> None:
    cases = [_edited(f"f{i}", "rename", "d", "a") for i in range(3)]
    cases += [_edited("f0", "insert", "a"), _edited("f1", "literal", "v1")]
    cases += [_edited("f0", "delete"), _edited("f0", "rename_insert")]
    logged = [_edited("f0", "x", "d"), _edited("f9", "x")]
    for c, i in zip(logged, ("f0", "f9"), strict=True):
        c["id"] = i
    out = fe.summarise(cases, logged, V1)

    assert out["means"]["d"]["1.0"] == {"union": pytest.approx(0.4), "alone": pytest.approx(0.2)}
    assert out["means"]["a"]["0.7"]["union"] == pytest.approx(0.6)
    assert out["v1_mean"] == pytest.approx(0.2)
    assert (out["outcome"], out["best"]) == ("a", "a")
    assert out["verbatim"]["all"]["d"]["1.0"]["alone"]["all"]["n"] == 1  # f9 is no base
    assert out["verbatim"]["literal"]["v1"]["all"]["n"] == 0  # f1 is not logged


@pytest.mark.parametrize(
    ("means", "outcome", "best"),
    [
        ((0.75, 0.80, 0.80, 0.80), "d", "a"),  # 5 points is within
        ((0.74, 0.70, 0.80, 0.80), "b", "b"),
        ((0.74, 0.76, 0.80, 0.60), "a", "b"),
        ((0.60, 0.60, 0.60, 0.90), "c50", "c50"),
        ((0.49, 0.49, 0.49, 0.49), "none", "d"),
        ((0.10, 0.20, 0.50, 0.40), "b", "b"),
        ((0.46, 0.20, 0.50, 0.40), "d", "b"),  # the best arm's 50%, not the winner's
    ],
)
def test_the_rule(means: tuple[float, ...], outcome: str, best: str) -> None:
    out = fe.outcome(dict(zip(fe.CUTS, means, strict=True)))

    assert out == {"outcome": outcome, "best": best}
