"""Stage 5, `suppress`: suppressed pairs dropped unless a unit drifted, cached verdicts
attached (A7, F10, N4). Each case runs against the fake store and the SQLite adapter."""

from dataclasses import replace

import numpy as np
import pytest
from conftest import events
from fakes import FakeVectorIndex
from fixtures import mr, vec

from toki.model import (
    Confidence,
    Config,
    JudgeBackend,
    Judgement,
    Level,
    LineRange,
    Outcome,
    OutcomeEvent,
    Pair,
    Proof,
    ProofForm,
    Scores,
    StageError,
    Suppression,
    Unit,
    Vector,
    Verdict,
    pair_fingerprint,
)
from toki.ports import Store
from toki.stages.suppress import cosine_distance, suppress

DIM = 8  # `vec`'s default width
CONFIG = Config("v1", drift_threshold=0.1)
JUDGED = Judgement(Verdict.INTENTIONAL, Confidence.HIGH, "", "kept apart on purpose")


def _unit(file: str, symbol: str, fp: str | None) -> Unit:
    return Unit(file, symbol, Level.FUNCTION, LineRange(1, 9), f"{symbol}()", fingerprint=fp)


def _at_distance(d: float) -> Vector:
    """A unit vector whose cosine distance from `vec(1)` is `d`."""
    cos = 1 - d
    return vec(cos, np.sqrt(1 - cos * cos))


NEW = _unit("src/new.ts", "fresh", "fp-new")
MATCH = _unit("src/old.ts", "kept", "fp-match")
OTHER = _unit("src/other.ts", "other", "fp-other")
KEY = pair_fingerprint("fp-new", "fp-match")
A, B = vec(1), vec(0, 1)  # the stored vectors of NEW and MATCH


def _pair(new: Unit = NEW, match: Unit = MATCH) -> Pair:
    return Pair(new=new, match=match, scores=Scores(embedding_cosine=0.9))


VKEY = _pair().verdict_key  # the verdict-cache key
CACHED_AS = CONFIG.verdict_cache_version  # the cache version CONFIG's verdicts are kept under


def _entry(version: str = "v1") -> Suppression:
    return Suppression("fp-new", "fp-match", A, B, "intentional", version)


@pytest.fixture
def index() -> FakeVectorIndex:
    """The index holds MATCH at its stored vector; NEW comes from the diff's vectors."""
    idx = FakeVectorIndex()
    idx.add(Level.FUNCTION, [MATCH.id], np.stack([B]))
    return idx


def test_a_suppressed_pair_that_has_not_drifted_is_dropped(
    store: Store, index: FakeVectorIndex
) -> None:
    store.add_suppression(_entry())
    out = suppress([_pair(), _pair(NEW, OTHER)], {NEW.id: A}, index, store, CONFIG)
    assert [p.match for p in out] == [OTHER]
    assert events(store) == [
        OutcomeEvent(KEY, Outcome.SUPPRESSED, "v1", detail=f"{NEW.id} ~ {MATCH.id}")
    ]


def test_small_drift_within_the_threshold_stays_suppressed(
    store: Store, index: FakeVectorIndex
) -> None:
    store.add_suppression(_entry())
    assert suppress([_pair()], {NEW.id: _at_distance(0.09)}, index, store, CONFIG) == ()


def test_the_new_unit_drifting_past_the_threshold_raises_the_pair_again(
    store: Store, index: FakeVectorIndex
) -> None:
    store.add_suppression(_entry())
    store.put_verdict(VKEY, CACHED_AS, JUDGED)
    (pair,) = suppress([_pair()], {NEW.id: _at_distance(0.11)}, index, store, CONFIG)
    # Changed materially: the verdict cached before the change is not reused.
    assert pair.judgement is None and not pair.cached
    assert events(store) == []


def test_the_match_unit_drifting_raises_the_pair_again(store: Store) -> None:
    store.add_suppression(_entry())
    idx = FakeVectorIndex()
    idx.add(Level.FUNCTION, [MATCH.id], np.stack([vec(0, 1, 1)]))  # 0.29 from B
    assert len(suppress([_pair()], {NEW.id: A}, idx, store, CONFIG)) == 1


def test_a_match_vector_in_the_diff_vectors_is_used_before_the_index(
    store: Store, index: FakeVectorIndex
) -> None:
    store.add_suppression(_entry())
    moved = {NEW.id: A, MATCH.id: vec(1, 1)}  # MATCH is a diff unit that changed
    assert len(suppress([_pair()], moved, index, store, CONFIG)) == 1


def test_the_entry_is_found_and_its_vectors_matched_in_either_order(
    store: Store, index: FakeVectorIndex
) -> None:
    store.add_suppression(_entry())
    # The pair now has the units the other way round. Matched by fingerprint, neither
    # vector moved; matched by position, both would have.
    swapped = _pair(new=MATCH, match=NEW)
    vectors = {MATCH.id: B, NEW.id: A}
    assert suppress([swapped], vectors, FakeVectorIndex(), store, CONFIG) == ()


def test_an_entry_from_another_config_version_stays_suppressed(
    store: Store, index: FakeVectorIndex
) -> None:
    store.add_suppression(_entry(version="v0"))
    # Vectors from another transform cannot be compared, so drift is not measured.
    assert suppress([_pair()], {NEW.id: vec(0, 0, 1)}, index, store, CONFIG) == ()


def test_an_entry_without_vectors_stays_suppressed_without_a_vector(store: Store) -> None:
    """ADR-0017, decision 10: a proven pair's entry has no vectors and no drift check."""
    store.add_suppression(Suppression("fp-new", "fp-match", None, None, "intentional", "v1"))
    assert suppress([_pair()], {}, FakeVectorIndex(), store, CONFIG) == ()


def test_a_proven_pairs_entry_covers_only_its_two_places(store: Store) -> None:
    """D12: keyed on both units' location ids, no vectors, no drift. Another copy with the
    same code, or the same two units unproven, does not find it; the entry is not read for
    vectors, so a hash-only unit (no vector) is fine."""
    copy = _unit("src/new.ts", "fresh", "fp")
    original = _unit("src/old.ts", "kept", "fp")
    proven = Pair(
        copy, original, Scores(None), proof=Proof(ProofForm.VERBATIM, 2, mr((1, 4), (1, 4)))
    )
    new_loc, match_loc = proven.locations("t")
    store.add_suppression(
        Suppression("fp", "fp", None, None, "intentional", "v1", new_loc, match_loc)
    )
    assert suppress([proven], {}, FakeVectorIndex(), store, CONFIG) == ()
    elsewhere = replace(proven, new=_unit("src/third.ts", "again", "fp"))
    unproven = replace(proven, proof=None, scores=Scores(0.9))
    assert suppress([elsewhere, unproven], {}, FakeVectorIndex(), store, CONFIG) == (
        elsewhere,
        unproven,
    )


def test_a_proven_pair_of_unequal_functions_keeps_the_fingerprint_key(store: Store) -> None:
    """F10, ADR-0017 decision 10: two functions that share only an equal run have unequal
    fingerprints, so their entry is keyed on them as any pair's is, and still covers the pair
    after a move or rename. Only two whole copies are keyed on their locations."""
    proof = Proof(ProofForm.VERBATIM, 1, mr((2, 5), (2, 5)))
    proven = replace(_pair(), proof=proof, scores=Scores(None))
    assert proven.key("t") == KEY
    store.add_suppression(Suppression("fp-new", "fp-match", None, None, "intentional", "v1"))
    moved = replace(proven, new=_unit("src/elsewhere.ts", "renamed", "fp-new"))
    assert suppress([proven, moved], {}, FakeVectorIndex(), store, CONFIG) == ()
    copies = replace(
        proven, new=_unit("src/new.ts", "fresh", "fp"), match=_unit("src/old.ts", "kept", "fp")
    )
    assert copies.key("t") == pair_fingerprint(*copies.locations("t"))


def test_a_pair_judged_under_this_config_version_reuses_the_verdict(
    store: Store, index: FakeVectorIndex
) -> None:
    store.put_verdict(VKEY, CACHED_AS, JUDGED)
    (pair,) = suppress([_pair()], {}, index, store, CONFIG)
    assert pair.judgement == JUDGED and pair.cached
    assert (pair.new, pair.match) == (NEW, MATCH)


def test_a_verdict_cached_for_the_same_code_elsewhere_is_not_reused(
    store: Store, index: FakeVectorIndex
) -> None:
    # The 2026-12-09 trials: a pair of the same code in another file was given this pair's
    # verdict, its text naming files neither unit is in.
    store.put_verdict(VKEY, CACHED_AS, JUDGED)
    copy = replace(MATCH, file="src/copy.ts")
    (same, elsewhere) = suppress([_pair(), _pair(NEW, copy)], {}, index, store, CONFIG)
    assert same.judgement == JUDGED and same.cached
    assert elsewhere.judgement is None and not elsewhere.cached


def test_a_verdict_cached_the_other_way_round_is_not_reused(
    store: Store, index: FakeVectorIndex
) -> None:
    store.put_verdict(VKEY, CACHED_AS, JUDGED)
    (pair,) = suppress([_pair(MATCH, NEW)], {}, index, store, CONFIG)
    assert pair.judgement is None and not pair.cached


def test_a_verdict_from_another_config_version_is_not_reused(
    store: Store, index: FakeVectorIndex
) -> None:
    store.put_verdict(VKEY, replace(CONFIG, version="v0").verdict_cache_version, JUDGED)
    (pair,) = suppress([_pair()], {}, index, store, CONFIG)
    assert pair.judgement is None and not pair.cached


@pytest.mark.parametrize(
    "change",
    [
        {"prompt_version": "p2"},
        {"judge_model": "another-model"},
        {"judge_effort": "high"},
        {"judge_backend": JudgeBackend.CLI},
        {"alignment_enabled": True},
    ],
)
def test_a_verdict_from_another_judge_under_this_config_version_is_not_reused(
    store: Store, index: FakeVectorIndex, change: dict[str, object]
) -> None:
    store.put_verdict(VKEY, CACHED_AS, JUDGED)
    other_judge = replace(CONFIG, **change)  # type: ignore[arg-type]
    (pair,) = suppress([_pair()], {}, index, store, other_judge)
    assert pair.judgement is None and not pair.cached


def test_other_pairs_pass_unchanged_in_order(store: Store, index: FakeVectorIndex) -> None:
    pairs = [_pair(NEW, OTHER), _pair(OTHER, MATCH), _pair()]
    assert suppress(pairs, {}, index, store, CONFIG) == tuple(pairs)
    assert suppress([], {}, index, store, CONFIG) == ()


def test_a_unit_without_a_fingerprint_raises(store: Store, index: FakeVectorIndex) -> None:
    with pytest.raises(StageError, match="no fingerprint"):
        suppress([_pair(NEW, replace(MATCH, fingerprint=None))], {}, index, store, CONFIG)


def test_a_suppressed_pair_without_a_current_vector_raises(store: Store) -> None:
    store.add_suppression(_entry())
    with pytest.raises(StageError, match="no current vector"):
        suppress([_pair()], {NEW.id: A}, FakeVectorIndex(), store, CONFIG)


def test_cosine_distance() -> None:
    assert cosine_distance(A, A) == pytest.approx(0)
    assert cosine_distance(A, B) == pytest.approx(1)
    assert cosine_distance(A, -A) == pytest.approx(2)
    assert cosine_distance(A * 3, A) == pytest.approx(0)  # length plays no part
    zero = np.zeros(DIM, np.float32)
    assert cosine_distance(zero, zero) == 0 and cosine_distance(zero, A) == 1
