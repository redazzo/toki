"""The CPU model cut (`experiments/cpu_cut.py`)."""

import json
from dataclasses import replace
from typing import Any

import pytest

from experiments import cpu_cut as cc
from experiments.instruction_check import RULE_DATASETS
from experiments.target import REPO_ROOT
from toki.adapters.files import load_config
from toki.model import Config, config_to_mapping

Doc = dict[str, Any]


def case(cid: str, *pairs: list[Any]) -> Doc:
    return {"id": cid, "band": None, "pairs": [list(p) for p in pairs]}


def capture_doc(name: str, cases: list[Doc], arm: str | None = None, index_s: float = 1.0) -> Doc:
    doc: Doc = {
        "embedder": "hf:model",
        "dataset": {"name": name.rsplit("-v", 1)[0], "version": int(name[-1]), "target": "hono"},
        "cases": cases,
    }
    if arm is not None:
        doc |= {
            "entry": cc.ENTRY,
            "arm": arm,
            "seconds": {"index": index_s, "cases": 2.0, "cpus": 4},
        }
    return doc


def four(cases: list[Doc], arm: str | None = None, index_s: float = 1.0) -> dict[str, Doc]:
    """A capture of each rule dataset, all with the same `cases`."""
    return {n: capture_doc(n, cases, arm, index_s) for n in RULE_DATASETS}


def test_each_arm_config_is_the_references_with_another_model_and_no_instruction() -> None:
    models = {"gte": "Alibaba-NLP/gte-modernbert-base", "unixcoder": "microsoft/unixcoder-base"}
    for arm, model in models.items():
        for target, base in (("hono", "v3-instructed"), ("toki", "v3-toki-instructed")):
            b = load_config(REPO_ROOT / "experiments/configs" / f"{base}.toml")
            c = load_config(cc.arm_config_path(arm, target))
            assert (c.embedding_model, c.embedding_instruction) == (model, "")
            same = replace(
                c,
                version=b.version,
                embedding_model=b.embedding_model,
                embedding_instruction=b.embedding_instruction,
            )
            assert config_to_mapping(same) == config_to_mapping(b)


def test_an_unknown_arm_or_target_has_no_config() -> None:
    with pytest.raises(ValueError, match="no arm"):
        cc.arm_config_path("qwen", "hono")
    with pytest.raises(ValueError, match="no arm config for target"):
        cc.arm_config_path("gte", "typeorm")


def test_a_capture_config_has_its_own_version_and_no_cut() -> None:
    c = cc.capture_config(Config("cpu-gte", embedding_threshold=0.7))

    assert (c.version, c.embedding_threshold) == ("cpu-gte-capture", 0.0)


def test_the_matched_cut_is_the_lowest_that_leaves_no_more_pairs() -> None:
    cases = [case("c1", [0.9, False, True], [0.8, False, False], [0.6, False, False])]

    assert cc.matched_cut({"d": cases}, 3) == 0.0
    assert cc.matched_cut({"d": cases}, 2) == 0.61
    assert cc.matched_cut({"d": cases}, 1) == 0.81


def test_proven_pairs_stay_at_every_cut_so_no_cut_may_match() -> None:
    cases = [case("c1", [None, True, True], [0.2, True, False])]

    assert cc.matched_cut({"d": cases}, 1) is None


def test_a_proof_hit_is_not_a_cosine_route_hit() -> None:
    cases = [
        case("c1", [0.9, True, True], [0.95, False, True]),
        case("c2", [0.8, False, True]),
        case("c3", [0.8, False, False]),
    ]

    assert cc.hit_ids(cases, 0.8) == {"c2"}
    assert cc.hit_ids(cases, 0.81) == set()


def test_the_reaching_cut_is_the_highest_with_enough_hits() -> None:
    cases = [case("c1", [0.9, False, True]), case("c2", [0.7, False, True])]

    ref = {"d": {"c1", "c2"}}

    assert cc.reaching_cut({"d": cases}, ref, 2) == 0.7
    assert cc.reaching_cut({"d": cases}, ref, 1) == 0.9
    assert cc.reaching_cut({"d": cases}, ref, 3) is None
    assert cc.reaching_cut({"d": cases}, {"d": {"c2"}}, 1) == 0.7  # c1 is not the reference's


def test_an_arm_equal_to_the_reference_qualifies_at_the_references_cut() -> None:
    cases = [case("c1", [0.9, False, True], [0.75, False, False], [0.5, False, False])]
    reference = four(cases)
    captures = [*four(cases, "gte").values(), *four(cases, "unixcoder", 0.5).values()]

    s = cc.score(captures, reference)

    assert s["reference"]["pairs"] == 8 and s["reference"]["cosine_hits"] == 4
    gte = s["arms"]["gte"]
    assert gte["qualifies"] and gte["matched"]["cut"] == 0.51
    assert (gte["matched"]["kept"], gte["matched"]["arm_only"]) == (4, 0)
    # both qualify with equal hits: the faster first index of hono's first set decides
    assert s["recommended"]["arm"] == "unixcoder"


def test_an_arm_that_loses_hits_at_its_matched_cut_does_not_qualify() -> None:
    ref_cases = [case("c1", [0.9, False, True], [0.5, False, False])]
    noisy = [case("c1", [0.6, False, True], [0.8, False, False])]  # the wrong pair on top
    captures = [*four(ref_cases, "gte").values(), *four(noisy, "unixcoder").values()]

    s = cc.score(captures, four(ref_cases))

    weak = s["arms"]["unixcoder"]
    assert weak["matched"]["cut"] == 0.61 and weak["matched"]["kept"] == 0
    assert not weak["qualifies"] and weak["short_on"] == ["pooled", *RULE_DATASETS]
    assert weak["reaching"]["cut"] == 0.6 and weak["reaching"]["pairs"] == 8
    assert s["recommended"]["arm"] == "gte"


def test_no_arm_is_recommended_when_none_qualifies() -> None:
    ref_cases = [case("c1", [0.9, False, True])]
    miss = [case("c1", [0.9, False, False])]
    captures = [*four(miss, "gte").values(), *four(miss, "unixcoder").values()]

    assert cc.score(captures, four(ref_cases))["recommended"]["arm"] is None


def test_the_arm_with_clearly_more_hits_wins_whatever_its_index_time() -> None:
    ref_cases = [case(f"c{i}", [0.9, False, True]) for i in range(40)]
    fewer = [case(f"c{i}", [0.9, False, i >= 2]) for i in range(40)]  # 38 of 40 on each set
    captures = [
        *four(ref_cases, "gte", 9.0).values(),
        *four(fewer, "unixcoder", 1.0).values(),
    ]

    s = cc.score(captures, four(ref_cases))

    assert s["arms"]["unixcoder"]["qualifies"]
    assert s["recommended"]["arm"] == "gte"  # 160 against 152: more than the tie's 4


def test_score_refuses_other_cases_a_missing_capture_and_a_foreign_one() -> None:
    cases = [case("c1", [0.9, False, True])]
    reference = four(cases)
    both = [*four(cases, "gte").values(), *four(cases, "unixcoder").values()]

    with pytest.raises(ValueError, match="no capture of unixcoder/reimpl-v1"):
        cc.score(both[:4], reference)
    other = [capture_doc("reimpl-v1", [case("c2", [0.9, False, True])], "gte"), *both[1:]]
    with pytest.raises(ValueError, match="not the reference's snapshot and cases"):
        cc.score(other, reference)
    with pytest.raises(ValueError, match="not a capture"):
        cc.score([reference["reimpl-v1"], *both[1:]], reference, ["ref.json"])
    with pytest.raises(ValueError, match="two captures of gte/reimpl-v1"):
        cc.score([both[0], *both], reference)


def test_a_capture_refuses_a_data_folder_an_earlier_run_left(
    tmp_path: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(cc, "data_dir", lambda ds, config: tmp_path)

    with pytest.raises(ValueError, match="holds an earlier run"):
        cc.capture("reimpl-v1", "gte")


def test_a_hit_on_a_case_the_reference_misses_is_not_a_kept_hit() -> None:
    ref_cases = [case("c1", [0.9, False, True]), case("c2", [0.6, False, True])]  # c2 under 0.70
    other = [case("c1", [0.3, False, False]), case("c2", [0.9, False, True])]  # hits c2 only
    captures = [*four(ref_cases, "gte").values(), *four(other, "unixcoder").values()]

    s = cc.score(captures, four(ref_cases))

    swapped = s["arms"]["unixcoder"]["matched"]
    assert (swapped["cosine_hits"], swapped["kept"], swapped["arm_only"]) == (4, 0, 4)
    assert not s["arms"]["unixcoder"]["qualifies"]
    assert s["recommended"]["arm"] == "gte"


def test_a_lowest_hit_under_zero_has_no_keep_every_hit_cut_and_the_score_is_still_made() -> None:
    cases = [case("c1", [-0.1, False, True])]
    captures = [*four(cases, "gte").values(), *four(cases, "unixcoder").values()]

    s = cc.score(captures, four([case("c1", [0.9, False, True])]))

    assert s["arms"]["gte"]["keeps_all"] is None


def test_score_names_the_rule_datasets_the_reference_lacks() -> None:
    cases = [case("c1", [0.9, False, True])]
    reference = four(cases)
    del reference["partial-v1"]

    with pytest.raises(ValueError, match="no reference capture of partial-v1 in"):
        cc.score([*four(cases, "gte").values(), *four(cases, "unixcoder").values()], reference)


def test_a_capture_that_cannot_be_read_ends_in_one_line(
    tmp_path: Any, capsys: pytest.CaptureFixture[str]
) -> None:
    code = cc.main(["score", str(tmp_path / "missing.json")])

    assert code == 1 and capsys.readouterr().err.startswith("cpu_cut: ")


def test_a_score_that_cannot_be_written_ends_in_one_line(
    tmp_path: Any, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    capture = tmp_path / "c.json"
    capture.write_text("{}", encoding="utf-8")
    monkeypatch.setattr(cc, "score", lambda captures, reference, names: {})

    code = cc.main(["score", str(capture), "--out", str(tmp_path)])  # a folder, not a file

    assert code == 1 and capsys.readouterr().err.startswith("cpu_cut: ")


def test_a_capture_of_the_wrong_shape_ends_in_one_line(
    tmp_path: Any, capsys: pytest.CaptureFixture[str]
) -> None:
    doc = capture_doc("reimpl-v1", [], "gte") | {"dataset": "reimpl-v1"}  # a string, not a table
    capture = tmp_path / "c.json"
    capture.write_text(json.dumps(doc), encoding="utf-8")

    code = cc.main(["score", str(capture)])

    assert code == 1 and capsys.readouterr().err.startswith("cpu_cut: ")


def test_score_refuses_an_arm_whose_captures_are_of_two_embedders() -> None:
    cases = [case("c1", [0.9, False, True])]
    gte = four(cases, "gte")
    gte["partial-v1"]["embedder"] = "hf:model/bfloat16/cuda"

    with pytest.raises(ValueError, match="captures of gte are of more than one embedder"):
        cc.score([*gte.values(), *four(cases, "unixcoder").values()], four(cases))


def test_tied_arms_timed_on_other_core_counts_get_no_recommendation() -> None:
    cases = [case("c1", [0.9, False, True])]
    unixcoder = four(cases, "unixcoder", 0.5)
    unixcoder["reimpl-v1"]["seconds"]["cpus"] = 64

    s = cc.score([*four(cases, "gte").values(), *unixcoder.values()], four(cases))

    assert s["recommended"]["arm"] is None
    assert "different core counts" in s["recommended"]["why"]
