"""What a cosine cut keeps of a judged run (`experiments/threshold_sweep.py`)."""

import math
from dataclasses import replace

import pytest
from fakes import FakeStore
from fixtures import mr

from experiments import threshold_sweep
from experiments.runner import Case, Region
from toki.model import (
    Change,
    Confidence,
    Config,
    Judgement,
    Level,
    LineRange,
    Pair,
    Proof,
    ProofForm,
    Scores,
    Unit,
    Verdict,
)

FLAGS = [("c1", True, False), ("c1", True, True), ("c2", True, True), ("c3", False, False)]


def test_a_cut_counts_hits_flags_precision_and_the_judge_calls_it_leaves() -> None:
    out = threshold_sweep.at_cut(FLAGS, [0.3, 0.5, 0.6, 0.9], 0.5)

    assert out["hits"] == 2
    assert out["cosine_hits"] == 1  # c2's one right flag came from a proof
    assert out["flags"] == 4
    assert out["precision"] == pytest.approx(0.75)
    assert out["judge_calls"] == 3
    assert out["judge_calls_share"] == pytest.approx(0.75)


def test_a_cut_with_no_flags_or_no_pairs_reports_none_instead_of_raising() -> None:
    out = threshold_sweep.at_cut([], [], 0.5)

    assert (out["hits"], out["cosine_hits"], out["flags"], out["judge_calls"]) == (0, 0, 0, 0)
    assert out["precision"] is None
    assert out["judge_calls_share"] is None


def test_keeps_all_is_the_highest_cut_with_the_most_cosine_route_hits() -> None:
    grid = [
        {"cut": 0.0, "cosine_hits": 3},
        {"cut": 0.5, "cosine_hits": 3},
        {"cut": 0.6, "cosine_hits": 2},
    ]

    assert threshold_sweep.keeps_all(grid) == 0.5


def _unit(symbol: str, file: str, lines: tuple[int, int], parent: Unit | None = None) -> Unit:
    return Unit(
        file,
        symbol,
        Level.FUNCTION if parent is None else Level.BLOCK,
        LineRange(*lines),
        f"{symbol}()",
        parent=None if parent is None else parent.id,
        change=Change.ADDED,
        changed_lines=(LineRange(*lines),),
        fingerprint=f"fp-{symbol}",
    )


def _cached(new: Unit, match: Unit, cosine: float, verdict: Verdict, rng: tuple[int, int]) -> Pair:
    """A pair with a cached judgement; `rng` is its new-side range, unit-relative as cached."""
    length = rng[1] - rng[0]
    j = Judgement(verdict, Confidence.HIGH, "", "", (mr(rng, (1, 1 + length)),))
    return Pair(new, match, Scores(cosine, None), judgement=j, cached=True)


def test_replay_reruns_the_merge_so_a_cut_can_change_which_pair_gives_the_finding() -> None:
    new = _unit("fresh", "src/a/new.ts", (10, 30))
    old = _unit("kept", "src/a/old.ts", (100, 130))
    nb1, nb2 = (
        _unit("fresh.if@1", new.file, (12, 20), new),
        _unit("fresh.if@2", new.file, (22, 28), new),
    )
    ob1, ob2 = (
        _unit("kept.if@1", old.file, (102, 110), old),
        _unit("kept.if@2", old.file, (120, 126), old),
    )
    case = Case(
        "c1", "", Region(old.file, LineRange(100, 130)), Region(new.file, LineRange(10, 30))
    )
    pairs = [
        _cached(new, old, 0.55, Verdict.REUSE_EXISTING, (1, 21)),  # widest, right, low cosine
        _cached(nb1, ob1, 0.95, Verdict.INTENTIONAL, (1, 9)),
        _cached(nb2, ob2, 0.9, Verdict.REUSE_EXISTING, (1, 5)),
    ]
    config = Config("t1")

    assert threshold_sweep.replay({case: pairs}, 0.0, config, FakeStore()) == [("c1", True, False)]
    # Without the function pair, the widest left is `intentional`: the merged finding is not
    # actionable, so the case is lost although an actionable right pair passes the cut.
    assert threshold_sweep.replay({case: pairs}, 0.6, config, FakeStore()) == []


def test_a_proven_pair_passes_every_cut_and_its_finding_is_marked_proven() -> None:
    new = _unit("fresh", "src/a/new.ts", (10, 30))
    old = _unit("kept", "src/b/old.ts", (100, 130))
    case = Case(
        "c1", "", Region(old.file, LineRange(100, 130)), Region(new.file, LineRange(10, 30))
    )
    proof = Proof(ProofForm.VERBATIM, 1, mr((1, 21), (1, 21)))
    pair = replace(_cached(new, old, 0.2, Verdict.REUSE_EXISTING, (1, 21)), proof=proof)

    flags = threshold_sweep.replay({case: [pair]}, 0.7, Config("t1"), FakeStore())

    assert flags == [("c1", True, True)]
    assert threshold_sweep.at_cut(flags, [math.inf], 0.7)["cosine_hits"] == 0
