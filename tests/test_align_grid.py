"""The E3 alignment grid (`experiments/align_grid.py`, D33): pair selection, scoring and
metrics, on hand-built units with the fake embedder. No model or target clone."""

from dataclasses import replace

import pytest
from fakes import FakeEmbedder
from test_align import CLONE, FAKE_D, NO_TRANSFORM, _CountingEmbedder, _unit
from test_pipeline import CONFIG

from experiments import align_grid, runner
from experiments.align_grid import Scored
from yotadiff.model import LineRange, Pair, Scores, Unit
from yotadiff.stages.align import align

UNRELATED = ["one two", "three four", "five six", "seven eight"]


def _case(original: LineRange, planted: LineRange | None = None) -> runner.Case:
    region = None if planted is None else runner.Region("src/a.ts", planted)
    return runner.Case("c", "", runner.Region("src/a.ts", original), region)


def _pair(new: Unit, match: Unit, cosine: float = 0.8) -> Pair:
    return Pair(new, match, Scores(cosine))


def test_select_keeps_every_right_pair_and_the_top_wrong_ones_by_cosine() -> None:
    new = _unit("f", 1, CLONE)
    right = _unit("g", 100, CLONE)
    wrong = [_unit(f"w{i}", 200 + 10 * i, UNRELATED) for i in range(3)]
    cosines = (0.6, 0.9, 0.7)
    pairs = [_pair(new, right, 0.5)]
    pairs += [_pair(new, w, c) for w, c in zip(wrong, cosines, strict=True)]

    kept = align_grid.select(_case(LineRange(100, 103)), pairs, wrong_per_case=2)

    assert [(x.pair.match.symbol, x.right) for x in kept] == [
        ("g", True), ("w1", False), ("w2", False),
    ]  # fmt: skip


def test_a_right_clone_aligns_locally_inside_its_host_and_scores_its_lines() -> None:
    host = _unit("host", 10, ["one two", *CLONE, "three four"])  # lines 10-15, clone 11-14
    original = _unit("orig", 100, CLONE)  # lines 100-103
    case = _case(LineRange(100, 103), planted=LineRange(11, 14))
    (x,) = align_grid.select(case, [_pair(host, original)], wrong_per_case=0)
    config = replace(CONFIG, alignment_tau=0.5)

    (aligned,) = align([x.pair], FakeEmbedder(dim=FAKE_D), NO_TRANSFORM, config)
    s = align_grid.score(x, aligned)

    assert s.right and s.score == pytest.approx(1.0)
    assert s.span == 1.0  # the whole of the shorter unit
    assert s.match_loc == (1.0, 1.0)
    assert s.new_loc == (1.0, 1.0)  # the host's lines 11-14, not its whole 10-15


def test_metrics_read_locality_separation_and_each_case_best_localisation() -> None:
    rows = [
        Scored("c1", True, 0.9, 0.5, (1.0, 1.0)),
        Scored("c1", True, 0.4, 0.5, (0.5, 0.2)),  # not c1's best: left out of localisation
        Scored("c2", True, 0.8, 0.5, (0.5, 0.5)),
        Scored("c1", False, 0.85, 0.95),
        Scored("c2", False, 0.1, 0.2),
        Scored("c2", False, 0.0, 0.0),
    ]

    m = align_grid.metrics(rows)

    assert (m["pairs"], m["right"], m["wrong"]) == (6, 3, 3)
    assert m["wrong_whole_share"] == pytest.approx(1 / 3)
    assert m["wrong_span_median"] == 0.2
    assert m["auc"] == pytest.approx(7 / 9)
    assert m["threshold_r90"] == 0.4  # the lowest right score: 3 // 10 == 0
    assert m["precision_r90"] == pytest.approx(3 / 4)
    assert m["match_line_precision"] == pytest.approx(0.75)
    assert m["match_line_recall"] == pytest.approx(0.75)
    assert "new_line_precision" not in m  # no case had `planted`


def test_auc_counts_ties_as_half() -> None:
    assert align_grid.auc([1.0, 0.5], [0.5, 0.0]) == pytest.approx((2 + 1.5) / 4)


def test_the_grid_runs_each_point_and_embeds_each_unit_once() -> None:
    new, match = _unit("f", 1, CLONE), _unit("g", 100, UNRELATED)
    pairs = align_grid.select(_case(LineRange(100, 103)), [_pair(new, match)], 1)
    inner = _CountingEmbedder()
    embedder = align_grid.CachingEmbedder(inner)

    out = align_grid.grid(pairs, embedder, NO_TRANSFORM, CONFIG, (0.2, 0.5), (1.0,), (0.5,))

    assert [(p["tau"], p["right"]) for p in out] == [(0.2, 1), (0.5, 1)]
    assert inner.calls == 2  # two units, embedded once across both points


def test_capture_judge_groups_the_pairs_of_each_case() -> None:
    judge = align_grid.CaptureJudge("flag-all")
    a, b = _unit("f", 1, CLONE), _unit("g", 100, CLONE)
    judge.classify(_pair(a, b), frozenset(), True)
    judge.take()
    judge.take()
    assert [len(c) for c in judge.cases] == [1, 0]
