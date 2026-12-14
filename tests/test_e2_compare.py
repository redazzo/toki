"""The E2 comparison (`experiments/e2_compare.py`, D38): cuts swept from run outputs,
recall at the precision target, precision per hits and localisation, on hand-built runs."""

import json
from pathlib import Path
from typing import Any

import pytest

from experiments import e2_compare
from experiments.e2_compare import Flag
from toki.model import LineRange


def _flag(case: str, score: float | None, right: bool) -> Flag:
    return Flag(case, {"s": score}, right, ())


def test_the_sweep_keeps_flags_at_or_above_each_cut_and_drops_unscored_ones() -> None:
    fs = [_flag("c1", 0.9, True), _flag("c1", 0.5, False), _flag("c2", None, True)]

    assert e2_compare.sweep(fs, "s") == [(0.5, 1, 0.5), (0.9, 1, 1.0)]


def test_view_metrics_give_recall_at_the_target_and_the_best_precision_per_hits() -> None:
    fs = [
        _flag("c1", 0.9, True),
        _flag("c2", 0.6, True),
        _flag("c2", 0.7, False),
        _flag("c3", 0.4, False),
    ]

    m = e2_compare.view_metrics(fs, "s", n_cases=4, target=0.8)

    assert m["uncut"] == {
        "recall": 0.5, "hits": 2, "flags": 4, "right_flags": 2, "precision": 0.5,
        "unscored_flags": 0,
    }  # fmt: skip
    # Cut 0.6 keeps 3 flags, 2 right (0.667 < 0.8); only cut 0.9 meets the target, one hit.
    assert m["at_target"] == {"recall": 0.25, "hits": 1, "cut": 0.9}
    assert m["precision_by_hits"] == {
        "1": {"precision": 1.0, "cut": 0.9},
        "2": {"precision": pytest.approx(2 / 3), "cut": 0.6},
    }


def test_line_precision_counts_merged_found_lines_inside_the_truth() -> None:
    found = [LineRange(1, 10), LineRange(5, 14)]  # merged 1-14
    assert e2_compare.line_precision(found, LineRange(8, 20)) == pytest.approx(7 / 14)
    assert e2_compare.line_precision([], LineRange(1, 2)) == 0.0


def _unit(file: str, lines: list[int]) -> dict[str, Any]:
    return {"file": file, "symbol": "s", "lines": lines, "level": "function"}


DATASET = {"name": "partial", "version": 1, "commit": "x"}


def _run(alignment: bool, flags: list[dict[str, Any]], **config: object) -> dict[str, Any]:
    base = {
        "version": "on" if alignment else "off",
        "alignment_enabled": alignment,
        "alignment_threshold": 0.0,
        "top_k": 10,
    }
    return {
        "dataset": DATASET,
        "config": {**base, **config},
        "cases": [{"id": "p1", "flags": flags}],
    }


def _run_flag(
    new: list[int], match: list[int], scores: dict[str, float], coverage: float
) -> dict[str, Any]:
    return {
        "finding_id": "f",
        "new_unit": _unit("src/host.ts", [10, 40]),
        "match_unit": _unit("src/orig.ts", [100, 120]),
        "matched_ranges": [{"new": new, "match": match}],
        "scores": scores,
        "right": True,
        "match_coverage": coverage,
        "new_coverage": coverage,
    }


def _dataset(tmp_path: Path) -> Path:
    case = {
        "id": "p1",
        "patch": "p1.patch",
        "original": {"file": "src/orig.ts", "lines": [105, 114]},
        "planted": {"file": "src/host.ts", "lines": [20, 29]},
    }
    doc = {"name": "partial", "version": 1, "target": {"commit": "x"}, "cases": [case]}
    (tmp_path / "dataset.json").write_text(json.dumps(doc))
    (tmp_path / "p1.patch").write_text("")
    return tmp_path / "dataset.json"


def test_compare_scores_each_view_and_localises_against_original_and_planted(
    tmp_path: Path,
) -> None:
    _dataset(tmp_path)
    whole = _run_flag([10, 40], [100, 120], {"embedding_cosine": 0.9}, 1.0)
    local = _run_flag([20, 29], [105, 114], {"embedding_cosine": 0.9, "alignment": 0.5}, 1.0)

    out = e2_compare.compare(tmp_path / "dataset.json", _run(False, [whole]), _run(True, [local]))

    views = out["views"]
    assert isinstance(views, dict)
    assert views["a/cosine"]["localisation"]["new_line_precision"] == pytest.approx(10 / 31)
    assert views["a/cosine"]["localisation"]["match_line_recall"] == 1.0
    assert views["b/alignment"]["localisation"]["new_line_precision"] == 1.0
    assert views["b/alignment"]["at_target"] == {"recall": 1.0, "hits": 1, "cut": 0.5}


def test_compare_refuses_runs_in_the_wrong_order(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="alignment off in A_RUN"):
        e2_compare.compare(_dataset(tmp_path), _run(True, []), _run(True, []))


def test_compare_refuses_a_run_made_on_another_dataset(tmp_path: Path) -> None:
    other = {**_run(True, []), "dataset": {**DATASET, "version": 2}}

    with pytest.raises(ValueError, match="B_RUN was made on"):
        e2_compare.compare(_dataset(tmp_path), _run(False, []), other)


def test_compare_names_a_case_the_dataset_lacks(tmp_path: Path) -> None:
    a, b = _run(False, []), _run(True, [])
    for r in (a, b):
        r["cases"] = [{"id": "p9", "flags": []}]

    with pytest.raises(ValueError, match="case p9 is not in dataset partial v1"):
        e2_compare.compare(_dataset(tmp_path), a, b)


def test_compare_wants_every_flag_of_arm_b_to_keep_its_score(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="alignment_threshold 0"):
        e2_compare.compare(
            _dataset(tmp_path), _run(False, []), _run(True, [], alignment_threshold=0.3)
        )


def test_compare_reads_a_run_made_since_alignment_threshold_was_removed(tmp_path: Path) -> None:
    a, b = _run(False, []), _run(True, [])
    for r in (a, b):
        del r["config"]["alignment_threshold"]
    e2_compare.compare(_dataset(tmp_path), a, b)  # no KeyError


def test_compare_refuses_configs_that_differ_beyond_alignment(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="differ in top_k"):
        e2_compare.compare(_dataset(tmp_path), _run(False, []), _run(True, [], top_k=5))
