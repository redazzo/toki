"""Judged findings on a cached index against a fresh one (`experiments/cached_judged_check.py`)."""

from pathlib import Path

import pytest
from fakes import FakeJudge, FakeStore

from experiments import cached_judged_check as cj
from toki.adapters.sqlite_store import SqliteStore
from toki.model import (
    Change,
    Confidence,
    Config,
    Judgement,
    Level,
    LineRange,
    Pair,
    Scores,
    Unit,
    Verdict,
)


def _unit(symbol: str, start: int) -> Unit:
    return Unit(
        f"src/{symbol}.ts",
        symbol,
        Level.FUNCTION,
        LineRange(start, start + 10),
        f"{symbol}()",
        change=Change.ADDED,
        changed_lines=(LineRange(start, start + 10),),
        fingerprint=f"fp-{symbol}",
    )


NEW, OTHER = _unit("fresh", 1), _unit("other", 1)
M1, M2, M3 = _unit("m1", 100), _unit("m2", 200), _unit("m3", 300)


def _pair(new: Unit, match: Unit, cosine: float) -> Pair:
    return Pair(new, match, Scores(cosine, None))


def test_pairs_on_the_same_side_of_the_cut_in_both_arms_do_not_differ() -> None:
    a = [_pair(NEW, M1, 0.90), _pair(NEW, M2, 0.40)]
    b = [_pair(NEW, M1, 0.89), _pair(NEW, M2, 0.42)]

    assert cj.differing(a, b) == []


def test_a_pair_crossing_the_cut_is_explained_only_within_drift_in_both_arms() -> None:
    near = cj.differing([_pair(NEW, M1, 0.655)], [_pair(NEW, M1, 0.645)])
    far = cj.differing([_pair(NEW, M1, 0.70)], [_pair(NEW, M1, 0.645)])

    assert [(d["cosine"], d["explained"]) for d in near] == [([0.655, 0.645], True)]
    assert [d["explained"] for d in far] == [False]


def test_a_pair_one_arm_lacks_is_explained_at_that_arms_top_k_edge() -> None:
    # Arm b handed the judge M2 at 0.70 as its lowest for NEW; M1 at 0.705 sits at that edge.
    a = [_pair(NEW, M1, 0.705), _pair(NEW, M3, 0.95)]
    b = [_pair(NEW, M2, 0.70), _pair(NEW, M3, 0.95)]

    out = {d["match"]: d for d in cj.differing(a, b)}

    assert out[M1.id]["cosine"] == [0.705, None]
    assert out[M1.id]["explained"] is True
    assert out[M2.id]["explained"] is True  # 0.70 against a's lowest, 0.705


def test_a_missing_pair_well_above_the_edge_or_with_no_edge_is_not_explained() -> None:
    above = cj.differing([_pair(NEW, M1, 0.90)], [_pair(NEW, M2, 0.70)])
    no_edge = cj.differing([_pair(OTHER, M1, 0.90)], [_pair(NEW, M2, 0.40)])

    assert [d["explained"] for d in above if d["match"] == M1.id] == [False]
    assert [d["explained"] for d in no_edge] == [False]


def test_drift_counts_compare_only_pairs_both_arms_have() -> None:
    a = [_pair(NEW, M1, 0.90), _pair(NEW, M2, 0.80)]
    b = [_pair(NEW, M1, 0.89), _pair(NEW, M3, 0.70)]

    out = cj.drift_counts(a, b)

    assert (out["shared_pairs"], out["only_a"], out["only_b"]) == (1, 1, 1)
    assert out["max"] == pytest.approx(0.01)
    assert out["over_near"] == 1


FLAG = {"new": "n", "match": "m", "verdict": "reuse_existing", "right": True}


def test_a_case_with_the_same_findings_is_explained_whatever_its_pairs() -> None:
    out = cj.compare_case([FLAG], [dict(FLAG)], [_pair(NEW, M1, 0.9)], [_pair(NEW, M1, 0.6)])

    assert out["same"] is True
    assert out["explained"] is True
    assert len(out["pairs"]) == 1  # reported, though the findings agree


def test_a_case_whose_findings_differ_needs_every_differing_pair_explained() -> None:
    near = cj.compare_case([FLAG], [], [_pair(NEW, M1, 0.655)], [_pair(NEW, M1, 0.645)])
    far = cj.compare_case([FLAG], [], [_pair(NEW, M1, 0.80)], [_pair(NEW, M1, 0.60)])
    no_pair = cj.compare_case([FLAG], [], [_pair(NEW, M1, 0.8)], [_pair(NEW, M1, 0.8)])

    assert (near["same"], near["explained"]) == (False, True)
    assert far["explained"] is False
    assert no_pair["explained"] is False  # findings moved with no pair to blame


def test_summary_counts_hits_flags_and_precision() -> None:
    wrong = {**FLAG, "right": False}

    out = cj.summary([[FLAG, wrong], [wrong], []], kept=7)

    assert out == {"hits": 1, "flags": 3, "precision": pytest.approx(1 / 3), "judge_calls": 7}
    assert cj.summary([[]], kept=0)["precision"] is None


def test_attach_marks_only_pairs_with_a_stored_verdict_as_cached() -> None:
    store = FakeStore()
    have, lack = _pair(NEW, M1, 0.9), _pair(NEW, M2, 0.9)
    j = Judgement(Verdict.NOT_SIMILAR, Confidence.LOW, "", "logged")
    store.put_verdict(have.verdict_key, Config("v").verdict_cache_version, j)

    out = cj.attach([have, lack], store, Config("v"))

    assert (out[0].cached, out[0].judgement) == (True, j)
    assert (out[1].cached, out[1].judgement) == (False, None)


def test_seeded_verdicts_are_found_by_attach_under_the_same_config() -> None:
    config = Config("v")
    old, new, lack = _pair(NEW, M1, 0.9), _pair(NEW, M2, 0.9), _pair(M1, M2, 0.9)
    placeless = _pair(NEW, M3, 0.9)
    j = Judgement(Verdict.NOT_SIMILAR, Confidence.LOW, "", "logged")
    logged, mem = FakeStore(), FakeStore()
    logged.put_verdict(old.verdict_key, "v", j)  # phase 0: the plain version
    logged.put_verdict(new.verdict_key, config.verdict_cache_version, j)  # this code
    # Before the units' places joined the key: their code alone.
    logged.put_verdict(placeless.placeless_verdict_key, config.verdict_cache_version, j)

    cj.seed_verdicts([old, new, lack, placeless], logged, mem, config)
    out = cj.attach([old, new, lack, placeless], mem, config)

    assert [p.cached for p in out] == [True, True, False, True]


def test_the_recording_judge_keeps_each_fresh_answer() -> None:
    judge = cj.RecordingJudge(FakeJudge(prompt_version="p1"))

    judge.classify(_pair(NEW, M1, 0.7), frozenset(Verdict), True)

    assert judge.prompt_version == "p1"
    assert [(c["match"], c["verdict"], c["cosine"]) for c in judge.calls] == [
        (M1.id, "not_similar", 0.7)
    ]


def test_logged_verdicts_read_a_copy_and_leave_the_store_untouched(tmp_path: Path) -> None:
    j = Judgement(Verdict.NOT_SIMILAR, Confidence.LOW, "", "logged")
    with SqliteStore(tmp_path / "store.sqlite") as store:
        store.put_verdict("k", "v", j)
    before = (tmp_path / "store.sqlite").read_bytes()

    with cj.logged_verdicts(tmp_path) as copy:
        copy.put_verdict("k2", "v", j)
        assert copy.get_verdict("k", "v") is not None

    assert (tmp_path / "store.sqlite").read_bytes() == before
    with pytest.raises(FileNotFoundError), cj.logged_verdicts(tmp_path / "missing"):
        pass
