"""The E3 alignment grid (`experiments/align_grid.py`, D33): pair selection, scoring and
metrics, on hand-built units with the fake embedder. No model or target clone."""

from contextlib import nullcontext
from dataclasses import replace
from pathlib import Path

import pytest
from fakes import FakeEmbedder
from test_align import CLONE, FAKE_D, NO_TRANSFORM, _CountingEmbedder, _unit
from test_pipeline import CONFIG, World

from experiments import align_bootstrap, align_grid, runner
from experiments.align_grid import Scored
from toki import pipeline
from toki.model import ConfigError, LineRange, Pair, Representation, Scores, Unit
from toki.stages.align import align
from toki.stages.merge_emit import merge_emit

UNRELATED = ["one two", "three four", "five six", "seven eight"]


def _case(original: LineRange, planted: LineRange | None = None, case_id: str = "c") -> runner.Case:
    region = None if planted is None else runner.Region("src/a.ts", planted)
    return runner.Case(case_id, "", runner.Region("src/a.ts", original), region)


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
    assert s.span == 1.0  # every statement of the shorter unit
    assert s.match_loc == (1.0, 1.0)
    assert s.new_loc == (1.0, 1.0)  # the host's lines 11-14, not its whole 10-15


def test_span_counts_statement_lines_so_a_full_alignment_spans_the_whole_unit() -> None:
    a = _unit("f", 2, CLONE)  # statements on lines 2-5
    b = _unit("g", 101, CLONE)
    # The units as a parser gives them: a signature line before and a brace after.
    a, b = replace(a, lines=LineRange(1, 6)), replace(b, lines=LineRange(100, 105))
    (x,) = align_grid.select(_case(LineRange(1, 1)), [_pair(a, b)], wrong_per_case=1)
    config = replace(CONFIG, alignment_tau=0.5)

    (aligned,) = align([x.pair], FakeEmbedder(dim=FAKE_D), NO_TRANSFORM, config)

    assert not x.right
    assert align_grid.statement_lines(a) == 4
    assert align_grid.score(x, aligned).span == 1.0  # not 4 / 6


def test_an_unaligned_right_pair_scores_recall_zero_and_no_precision() -> None:
    new, match = _unit("f", 1, CLONE), _unit("g", 100, UNRELATED)
    case = _case(LineRange(100, 103), planted=LineRange(1, 4))
    (x,) = align_grid.select(case, [_pair(new, match)], wrong_per_case=0)
    (aligned,) = align([x.pair], FakeEmbedder(dim=FAKE_D), NO_TRANSFORM, CONFIG)

    s = align_grid.score(x, aligned)

    assert (s.score, s.span, s.matched_lines) == (0.0, 0.0, 0)
    assert s.match_loc == (None, 0.0) and s.new_loc == (None, 0.0)


def test_metrics_read_locality_separation_and_each_case_best_localisation() -> None:
    rows = [
        Scored("c1", True, 0.9, 0.5, (1.0, 1.0), matched_lines=2),
        Scored("c1", True, 0.4, 0.5, (0.5, 0.2), matched_lines=9),  # not c1's best
        Scored("c2", True, 0.8, 0.5, (0.5, 0.5), matched_lines=1),
        Scored("c1", False, 0.85, 0.95),
        Scored("c2", False, 0.1, 0.2),
        Scored("c2", False, 0.0, 0.0),
    ]

    m = align_grid.metrics(rows)

    assert (m["pairs"], m["right"], m["wrong"]) == (6, 3, 3)
    assert m["right_share"] == 0.5
    assert (m["best_cases"], m["best_aligned"]) == (2, 2)
    assert m["wrong_whole_share"] == pytest.approx(1 / 3)
    assert m["wrong_span_median"] == 0.2
    assert m["auc"] == pytest.approx(7 / 9)
    assert m["threshold_r90"] == 0.4  # the lowest right score: 3 // 10 == 0
    assert m["precision_r90"] == pytest.approx(3 / 4)
    assert m["match_line_precision"] == pytest.approx(0.75)
    assert m["match_line_recall"] == pytest.approx(0.75)
    assert "new_line_precision" not in m  # no case had `planted`


def test_best_right_pair_ties_go_to_the_wider_range_and_unaligned_cases_count_zero() -> None:
    rows = [
        Scored("c1", True, 1.0, 1.0, (1.0, 0.2), matched_lines=2),  # a nested block
        Scored("c1", True, 1.0, 1.0, (1.0, 1.0), matched_lines=10),  # the whole copy
        Scored("c2", True, 0.0, 0.0, (None, 0.0)),  # did not align
        Scored("c2", False, 0.0, 0.0),
    ]

    m = align_grid.metrics(rows)

    assert (m["best_cases"], m["best_aligned"]) == (2, 1)
    assert m["match_line_precision"] == 1.0  # over the aligned case only
    assert m["match_line_recall"] == 0.5  # (1.0 + 0) / 2


def test_auc_counts_ties_as_half() -> None:
    assert align_grid.auc([1.0, 0.5], [0.5, 0.0]) == pytest.approx((2 + 1.5) / 4)


def test_the_grid_runs_each_point_and_embeds_each_unit_once() -> None:
    new, match = _unit("f", 1, CLONE), _unit("g", 100, UNRELATED)
    pairs = align_grid.select(_case(LineRange(100, 103)), [_pair(new, match)], 1)
    inner = _CountingEmbedder()
    embedder = align_grid.CachingEmbedder(inner)

    config = replace(CONFIG, gap_open=1.0, gap_extend=0.5)

    out, at_base = align_grid.grid(
        pairs, embedder, NO_TRANSFORM, config, (0.2, 0.5), (0.5, 1.0), (0.5,)
    )

    assert [(p["tau"], p["gap_open"]) for p in out] == [
        (0.2, 0.5),
        (0.2, 1.0),
        (0.5, 0.5),
        (0.5, 1.0),
    ]
    assert inner.calls == 2  # two units, embedded once across every point
    assert list(at_base) == ["0.2", "0.5"] and all(len(v) == 1 for v in at_base.values())

    rows = align_grid.rows_of(pairs, {"none": at_base})

    assert rows["case"] == ["c"] and rows["right"] == [True]
    assert rows["statement_lines"] == {
        "new": [align_grid.statement_lines(new)],
        "match": [align_grid.statement_lines(match)],
    }
    for tau, (r,) in at_base.items():
        assert rows["score"]["none"][tau] == [pytest.approx(r.score, abs=1e-5)]
        assert rows["span"]["none"][tau] == [pytest.approx(r.span, abs=1e-5)]


def test_each_case_is_aligned_on_its_own_units_when_unit_ids_repeat() -> None:
    # The same unit id in two cases (two head commits), holding different code.
    original = _unit("orig", 100, CLONE)
    host1 = _unit("host", 1, CLONE)
    host2 = _unit("host", 1, UNRELATED)
    assert host1.id == host2.id
    pairs = [
        x
        for case_id, host in (("c1", host1), ("c2", host2))
        for x in align_grid.select(
            _case(LineRange(100, 103), case_id=case_id), [_pair(host, original)], 0
        )
    ]
    config = replace(CONFIG, alignment_tau=0.5)

    aligned = align_grid.align_by_case(pairs, FakeEmbedder(dim=FAKE_D), NO_TRANSFORM, config)

    assert [a.scores.alignment for a in aligned] == [pytest.approx(1.0), 0.0]


def test_an_arm_on_another_model_or_representation_is_refused() -> None:
    align_grid.check_arms(CONFIG, [("same", replace(CONFIG, version="x"))])
    for other in (
        replace(CONFIG, embedding_model="other/model"),
        replace(CONFIG, representation=Representation.NORMALISED),
    ):
        with pytest.raises(ValueError, match="does not match the base"):
            align_grid.check_arms(CONFIG, [("bad", other)])


def test_a_base_alignment_cannot_run_on_is_refused() -> None:
    for base, why in (
        (
            replace(CONFIG, embedding_url="https://api.example.com/v1/embeddings"),
            "is a hosted one; set alignment_enabled = false",
        ),
        (replace(CONFIG, representation=Representation.BOTH), "representation is both"),
        (replace(CONFIG, representation=Representation.NORMALISED), "is normalised"),
    ):
        with pytest.raises((ValueError, ConfigError), match=why):
            align_grid.check_arms(base, [("same", base)])


def test_a_missing_transform_does_not_create_a_store(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    data = tmp_path / "data"
    monkeypatch.setattr(align_grid, "data_dir", lambda *a: data)
    dataset = runner.Dataset("d", 1, "abc", (_case(LineRange(1, 1)),))

    with pytest.raises(ValueError, match="no store"):
        align_grid.stored_transform(dataset, CONFIG)
    assert not data.exists()


def test_a_case_that_failed_open_stops_the_shortlist(monkeypatch: pytest.MonkeyPatch) -> None:
    case = _case(LineRange(1, 1))
    dataset = runner.Dataset("d", 1, "abc", (case,))
    doc = {"dataset": {"commit": "abc"}, "cases": [{"id": "c", "status": "failed_open"}]}
    monkeypatch.setattr(align_grid, "open_ports", lambda *a: nullcontext(None))
    monkeypatch.setattr(align_grid, "run", lambda *a: doc)

    with pytest.raises(align_grid.FailedOpenError, match="1 case"):
        align_grid.shortlist(dataset, CONFIG, Path("."), FakeEmbedder(dim=FAKE_D), 5)


def test_a_negative_wrong_per_case_is_refused() -> None:
    with pytest.raises(SystemExit):
        align_grid.main(
            ["d.json", "--config", "c.toml", "--arm", "a=c.toml", "--wrong-per-case", "-1"]
        )


def test_the_bootstrap_refuses_a_dataset_with_no_right_pair_and_too_few_draws() -> None:
    datasets = {
        "d": {
            "case": ["c1", "c2"],
            "right": [False, False],
            "score": {"x": {"0.5": [0.1, 0.2]}, "y": {"0.6": [0.1, 0.2]}},
        }
    }
    with pytest.raises(ValueError, match="no right pair in d"):
        align_bootstrap.bootstrap(datasets, ("x", "0.5"), ("y", "0.6"), n=50)
    with pytest.raises(ValueError, match="at least"):
        align_bootstrap.bootstrap(datasets, ("x", "0.5"), ("y", "0.6"), n=0)


def test_the_bootstrap_scores_both_settings_on_each_draw_of_cases() -> None:
    datasets = {
        "d": {
            "case": ["c1", "c1", "c2", "c2"],
            "right": [True, False, True, False],
            "score": {"x": {"0.5": [0.9, 0.1, 0.8, 0.2]}, "y": {"0.6": [0.5, 0.6, 0.5, 0.6]}},
        }
    }
    a, b = ("x", "0.5"), ("y", "0.6")

    assert align_bootstrap.gap(datasets, a, b) == pytest.approx(1.0 - 0.5)
    observed, low, high = align_bootstrap.bootstrap(datasets, a, b, n=50)
    assert observed == pytest.approx(0.5) and low == high == pytest.approx(0.5)


def test_capturing_pairs_keeps_what_each_check_hands_stage_8(tmp_path: Path) -> None:
    """ADR-0035: with no judge to capture through, the pairs are caught at stage 8's input,
    one tuple per check, and `merge_emit` is put back."""
    world = World(tmp_path / "repo")
    world.build()
    with align_grid.capturing_pairs() as captured:
        findings = world.check().findings
        world.check()
    assert len(captured) == 2 and captured[0] == captured[1]
    assert {(p.new.symbol.split(".")[0], p.match.symbol) for p in captured[0]} >= {
        ("orderTotal", "sumPrices")
    }
    assert len(findings) <= len(captured[0])  # stage 8 merges, never adds
    assert pipeline.merge_emit is merge_emit


def test_the_bootstrap_redraws_a_sample_with_no_right_pair() -> None:
    datasets = {
        "d": {
            "case": ["hit", "miss"],  # "miss": search found no right pair
            "right": [True, False],
            "score": {"x": {"0.5": [0.9, 0.1]}, "y": {"0.6": [0.9, 0.95]}},
        }
    }

    observed, low, high = align_bootstrap.bootstrap(datasets, ("x", "0.5"), ("y", "0.6"), n=50)

    assert observed == pytest.approx(1.0 - 0.5)
    assert low <= observed <= high


E1_NONE = str(runner.REPO_ROOT / "experiments/configs/e1-original-none.toml")
PARTIAL = str(runner.REPO_ROOT / "experiments/datasets/partial-v1/dataset.json")


@pytest.mark.parametrize(
    "extra",
    [
        ["--tau", "2"],  # out of [-1, 1]
        ["--gap-open", "-1", "1.0"],  # negative
        ["--arm", f"none={E1_NONE}"],  # a second "none"
        ["--rows", "rows.json", "--gap-open", "2.0"],  # leaves out the base's gap_open
        ["--arm", "x=missing.toml"],  # no such config
    ],
)
def test_bad_grid_values_and_repeated_arms_stop_before_any_dataset(extra: list[str]) -> None:
    with pytest.raises(SystemExit) as stop:
        align_grid.main(["missing.json", "--config", E1_NONE, "--arm", f"none={E1_NONE}", *extra])
    assert stop.value.code != 0 and "missing.json" not in str(stop.value.code)
    assert str(stop.value.code).startswith("align_grid: ")  # a clean exit, not a traceback


def test_a_repeated_dataset_stops_before_the_shortlist(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(align_grid, "stored_transform", lambda dataset, config: NO_TRANSFORM)
    monkeypatch.setattr(align_grid, "scratch_clone", pytest.fail)  # never reached

    with pytest.raises(SystemExit, match="two datasets are partial-v1"):
        align_grid.main([PARTIAL, PARTIAL, "--config", E1_NONE, "--arm", f"none={E1_NONE}"])
