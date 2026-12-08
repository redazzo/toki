"""v4's cut, captured through the built adapter (`experiments/v4_cut.py`)."""

from dataclasses import replace
from typing import Any

import pytest

from experiments import v4_cut as vc
from experiments.instruction_check import INSTRUCTION, RULE_DATASETS
from experiments.target import REPO_ROOT
from toki.adapters.files import load_config
from toki.model import Config, config_to_mapping

IDENTITY = "hf:Qwen/Qwen3-Embedding-0.6B@rev/bfloat16/cuda/x/last+instruct-30efc0352efa0305"
Doc = dict[str, Any]


def capture_doc(name: str, cases: list[Doc], **over: Any) -> Doc:
    version = 2 if name == "reimpl-v2" else 1
    return {
        "entry": vc.ENTRY,
        "instruction": INSTRUCTION,
        "embedder": IDENTITY,
        "dataset": {"name": name.rsplit("-v", 1)[0], "version": version, "target": "hono"},
        "cases": cases,
        **over,
    }


def case(cid: str, *pairs: list[Any]) -> Doc:
    return {"id": cid, "band": None, "pairs": [list(p) for p in pairs]}


def four(lowest: float) -> dict[str, Doc]:
    """A capture of each rule dataset; reimpl-v2's one cosine-route hit is at `lowest`."""
    out = {}
    for n in RULE_DATASETS:
        hit = lowest if n == "reimpl-v2" else 0.9
        out[n] = capture_doc(n, [case("c1", [hit, False, True], [0.5, False, False])])
    return out


def test_both_candidates_are_their_base_with_the_instruction_and_their_own_version() -> None:
    for base, cand in (
        ("src/toki/configs/v3.toml", "v3-instructed.toml"),
        ("experiments/configs/v3-toki.toml", "v3-toki-instructed.toml"),
    ):
        b = load_config(REPO_ROOT / base)
        c = load_config(REPO_ROOT / "experiments/configs" / cand)
        assert c.embedding_instruction == INSTRUCTION
        assert c.version == f"{b.version}-instructed"
        assert c.embedding_threshold == 0.65
        assert config_to_mapping(replace(c, version=b.version, embedding_instruction="")) == (
            config_to_mapping(b)
        )


def test_a_capture_config_has_its_own_version_and_no_cut() -> None:
    c = vc.capture_config(Config("v3-instructed", embedding_instruction=INSTRUCTION))

    assert (c.version, c.embedding_threshold) == ("v3-instructed-capture", 0.0)


def test_a_capture_config_refuses_another_instruction() -> None:
    with pytest.raises(ValueError, match="embedding_instruction"):
        vc.capture_config(Config("v3"))


def test_a_capture_equal_to_the_experiments_reproduces_it() -> None:
    old = capture_doc("reimpl-v1", [case("c1", [0.8, False, True], [None, True, False])])

    r = vc.reproduction(old, old)

    assert r["reproduced"] and r["max_drift"] == 0.0
    assert (r["proof_hits"], r["cosine_route_hits"]) == (0, 1)


def test_cosines_within_the_drift_reproduce_and_past_it_do_not() -> None:
    old = capture_doc("reimpl-v1", [case("c1", [0.8, False, True], [0.6, False, False])])
    near = capture_doc("reimpl-v1", [case("c1", [0.805, False, True], [0.6, False, False])])
    far = capture_doc("reimpl-v1", [case("c1", [0.8, False, True], [0.61, False, False])])

    assert vc.reproduction(near, old)["reproduced"]
    assert vc.reproduction(near, old)["max_drift"] == pytest.approx(0.005)
    assert vc.reproduction(far, old)["problems"] == ["c1: cosine drift 0.0100 over 0.007"]


def test_pairs_are_matched_in_sorted_order_as_they_carry_no_ids() -> None:
    old = capture_doc("reimpl-v1", [case("c1", [0.8, False, True], [0.6, False, False])])
    swapped = capture_doc("reimpl-v1", [case("c1", [0.6, False, False], [0.8, False, True])])

    assert vc.reproduction(swapped, old)["reproduced"]


def test_a_case_hit_by_another_route_does_not_reproduce() -> None:
    old = capture_doc("reimpl-v1", [case("c1", [0.8, False, True])])
    proven = capture_doc("reimpl-v1", [case("c1", [0.8, True, True])])

    assert vc.reproduction(proven, old)["problems"] == ["c1: route cosine became proof"]


def test_another_count_of_right_pairs_does_not_reproduce() -> None:
    old = capture_doc("reimpl-v1", [case("c1", [0.8, False, True], [0.7, False, False])])
    new = capture_doc("reimpl-v1", [case("c1", [0.8, False, True], [0.7, False, True])])

    assert vc.reproduction(new, old)["problems"] == ["c1: right pairs 1 became 2"]


def test_another_count_of_right_unproven_pairs_does_not_reproduce() -> None:
    """Equal counts of pairs, proven and right pairs, but a right pair moved between proven
    and unproven: a problem line, not a failed zip."""
    old = capture_doc(
        "reimpl-v1", [case("c1", [0.9, True, True], [0.8, True, False], [0.7, False, True])]
    )
    new = capture_doc(
        "reimpl-v1", [case("c1", [0.9, True, True], [0.8, True, True], [0.7, False, False])]
    )

    assert vc.reproduction(new, old)["problems"] == ["c1: right unproven pairs 1 became 0"]


def test_another_embedder_identity_does_not_reproduce() -> None:
    old = capture_doc("reimpl-v1", [case("c1", [0.8, False, True])])
    new = {**old, "embedder": IDENTITY.replace("cuda", "cpu")}

    assert not vc.reproduction(new, old)["reproduced"]


@pytest.mark.parametrize(
    ("lowest", "cut"),
    [(0.7139, 0.70), (0.705, 0.65), (0.75, 0.70), (0.76, 0.75), (0.7101, 0.70)],
)
def test_the_rule_takes_the_highest_round_cut_clearing_the_lowest_hit_by_the_margin(
    lowest: float, cut: float
) -> None:
    assert vc.rule_cut(lowest)["cut"] == cut


def test_score_sets_the_cut_and_counts_pairs_against_v3_at_the_floor() -> None:
    caps = four(0.7139)
    plain = {
        n: capture_doc(n, [case("c1", [0.9, False, True], [0.66, False, False])])
        for n in RULE_DATASETS
    }

    s = vc.score(list(caps.values()), caps, plain)

    assert s["reproduced"] and s["rule"]["cut"] == 0.70
    assert s["rule"]["lowest"][0] == {"case": "reimpl-v2/c1", "cosine": 0.7139}
    assert s["rule"]["pairs"]["reimpl-v1"] == {
        "v3_at_floor": 2,
        "candidate_at_floor": 1,
        "candidate_at_cut": 1,
        "change": -0.5,
    }
    assert s["rule"]["total"]["change"] == -0.5


def test_score_gives_no_cut_when_a_capture_does_not_reproduce() -> None:
    caps = four(0.7139)
    old = {**caps, "partial-v1": four(0.7139)["partial-v1"] | {"embedder": "other"}}

    s = vc.score(list(caps.values()), old, caps)

    assert not s["reproduced"] and s["rule"] is None
    assert not s["reproduction"]["partial-v1"]["reproduced"]


def test_score_refuses_a_missing_or_doubled_dataset_or_another_instruction() -> None:
    caps = four(0.8)
    with pytest.raises(ValueError, match="no capture of partial-toki-v1"):
        vc.score([caps[n] for n in RULE_DATASETS[:3]], caps, caps)
    with pytest.raises(ValueError, match="two captures of reimpl-v1"):
        vc.score([*caps.values(), caps["reimpl-v1"]], caps, caps)
    with pytest.raises(ValueError, match="its instruction"):
        vc.score([{**caps["reimpl-v1"], "instruction": None}], caps, caps)
    with pytest.raises(ValueError, match=f"not a capture of {vc.ENTRY}"):
        vc.score([{**caps["reimpl-v1"], "entry": None}], caps, caps)


def sweep(*cut_hits: tuple[float, int]) -> Doc:
    return {"reimpl-v2": {"grid": [{"cut": c, "cosine_hits": h} for c, h in cut_hits]}}


def scored(cut: float) -> Doc:
    return {"reproduced": True, "rule": {"cut": cut}}


def test_confirm_keeps_the_cut_when_the_replay_loses_no_judged_hit() -> None:
    out = vc.confirm(scored(0.7), sweep((0.65, 20), (0.7, 20), (0.75, 19)))

    assert out["cut"] == 0.7 and out["cosine_hits_at_floor"] == 20


def test_confirm_steps_the_cut_down_while_the_replay_loses_a_judged_hit() -> None:
    out = vc.confirm(scored(0.75), sweep((0.65, 20), (0.7, 19), (0.75, 19)))

    assert out["cut"] == 0.65
    assert [r["cut"] for r in out["read"]] == [0.75, 0.7]


def test_confirm_refuses_an_unreproduced_score_or_a_cut_the_sweep_lacks() -> None:
    with pytest.raises(ValueError, match="did not reproduce"):
        vc.confirm({"reproduced": False, "rule": None}, sweep((0.65, 1)))
    with pytest.raises(ValueError, match=r"no cut 0\.8"):
        vc.confirm(scored(0.8), sweep((0.65, 1), (0.7, 1)))
