"""Stage 7, `judge`: judge-supplied ranges checked against both units, alignment's ranges
kept when it is on, cached verdicts reused and new ones cached (A5, F6, N3, N4). Cache cases
run against the fake store and the SQLite adapter."""

import hashlib
from dataclasses import replace

import pytest
from conftest import events
from fakes import FakeJudge, FakeStore
from fixtures import mr

from toki.model import (
    JUDGE_VERDICTS,
    RANGE_IMPOSSIBLE,
    Change,
    Confidence,
    Config,
    Judgement,
    JudgeRefusedError,
    Level,
    LineRange,
    MatchedRange,
    Outcome,
    OutcomeEvent,
    Pair,
    Proof,
    ProofForm,
    RangeSource,
    Scores,
    StageError,
    Unit,
    Verdict,
    pair_fingerprint,
    placeless_verdict_key,
)
from toki.ports import Store
from toki.stages.judge import (
    JUDGE_REFUSED,
    RANGE_OUTSIDE_MATCH,
    RANGE_OUTSIDE_NEW,
    RANGES_MISSING,
    check_ranges,
    judge,
)

OFF = Config("v1", prompt_version="fake-p1", alignment_enabled=False)
ON = replace(OFF, alignment_enabled=True)


def _unit(file: str, symbol: str, lines: tuple[int, int], fp: str | None) -> Unit:
    code = "\n".join(f"line {n}" for n in range(lines[0], lines[1] + 1))
    return Unit(file, symbol, Level.FUNCTION, LineRange(*lines), code, fingerprint=fp)


NEW = _unit("src/a/new.ts", "fresh", (10, 20), "fp-a")
MATCH = _unit("src/a/old.ts", "kept", (100, 130), "fp-b")
KEY = pair_fingerprint("fp-a", "fp-b")
VKEY = Pair(NEW, MATCH, Scores(embedding_cosine=0.9)).verdict_key  # the verdict-cache key
CACHED_AS = OFF.verdict_cache_version  # the cache version OFF's verdicts are kept under


def _pair(new: Unit = NEW, match: Unit = MATCH) -> Pair:
    return Pair(new=new, match=match, scores=Scores(embedding_cosine=0.9))


def _says(*ranges: MatchedRange, verdict: Verdict = Verdict.EXTRACT_SHARED) -> FakeJudge:
    return FakeJudge(lambda p: Judgement(verdict, Confidence.HIGH, "extract", "same", ranges))


def _dropped(guardrail: str) -> OutcomeEvent:
    return OutcomeEvent(
        KEY,
        Outcome.DROPPED_BY_GUARDRAIL,
        "v1",
        detail=f"{guardrail}: {NEW.id} ~ {MATCH.id}",
    )


# --- Alignment off: the judge's ranges (A5) -------------------------------------------


def test_ranges_within_both_units_are_kept_as_judge_ranges(store: Store) -> None:
    ranges = (mr((12, 15), (104, 107)), mr((10, 20), (100, 130)))  # edges included
    fake = _says(*ranges)
    [out] = judge([_pair()], fake, store, OFF)
    assert out.matched_ranges == ranges
    assert out.ranges_source is RangeSource.JUDGE
    assert out.judgement is not None and out.judgement.verdict is Verdict.EXTRACT_SHARED
    assert fake.asks == [(JUDGE_VERDICTS, True)]
    assert Verdict.CONSOLIDATE_CLUSTER not in fake.asks[0][0]
    assert events(store) == []


@pytest.mark.parametrize(
    "bad",
    [
        mr((9, 15), (104, 107)),  # starts before the new unit
        mr((12, 21), (104, 107)),  # ends after it
        mr((30, 40), (104, 107)),  # wholly outside
    ],
)
def test_a_range_outside_the_new_unit_drops_the_pair(store: Store, bad: MatchedRange) -> None:
    good = mr((12, 15), (104, 107))
    assert judge([_pair()], _says(good, bad), store, OFF) == ()
    assert events(store) == [_dropped(RANGE_OUTSIDE_NEW)]


@pytest.mark.parametrize(
    "bad",
    [mr((12, 15), (99, 107)), mr((12, 15), (125, 131)), mr((12, 15), (1, 5))],
)
def test_a_range_outside_the_match_unit_drops_the_pair(store: Store, bad: MatchedRange) -> None:
    assert judge([_pair()], _says(bad), store, OFF) == ()
    assert events(store) == [_dropped(RANGE_OUTSIDE_MATCH)]


def test_ranges_swapped_between_the_units_are_caught() -> None:
    ranges = (mr((104, 107), (12, 15)),)
    swapped = Judgement(Verdict.REUSE_EXISTING, Confidence.HIGH, "", "", ranges)
    assert check_ranges(swapped, NEW, MATCH) == RANGE_OUTSIDE_NEW


def test_no_ranges_with_a_similarity_verdict_drops_the_pair(store: Store) -> None:
    for verdict in (Verdict.REUSE_EXISTING, Verdict.EXTRACT_SHARED):
        assert judge([_pair()], _says(verdict=verdict), store, OFF) == ()
    assert events(store) == [_dropped(RANGES_MISSING)] * 2


def test_intentional_needs_no_ranges_fresh_or_cached(store: Store) -> None:
    [out] = judge([_pair()], _says(verdict=Verdict.INTENTIONAL), store, OFF)
    cached = store.get_verdict(VKEY, CACHED_AS)
    [again] = judge([replace(_pair(), judgement=cached, cached=True)], _says(), store, OFF)
    assert out.judgement == again.judgement == cached
    assert out.matched_ranges == ()
    assert out.ranges_source is RangeSource.JUDGE
    assert events(store) == []


def test_not_similar_needs_no_ranges(store: Store) -> None:
    [out] = judge([_pair()], _says(verdict=Verdict.NOT_SIMILAR), store, OFF)
    assert out.matched_ranges == ()
    assert out.ranges_source is RangeSource.JUDGE


def test_not_similar_with_a_bad_range_is_still_dropped(store: Store) -> None:
    fake = _says(mr((1, 2), (104, 107)), verdict=Verdict.NOT_SIMILAR)
    assert judge([_pair()], fake, store, OFF) == ()


def test_a_dropped_pair_does_not_stop_the_others(store: Store) -> None:
    other = _unit("src/a/other.ts", "other", (50, 60), "fp-c")

    fake = _says(mr((12, 15), (104, 107)))
    out = judge([_pair(), _pair(NEW, other)], fake, store, OFF)
    assert [p.match for p in out] == [MATCH]  # (104, 107) lies outside other's 50-60


# --- Alignment on: alignment's ranges stay ---------------------------------------------


@pytest.mark.parametrize("config", [OFF, ON])
def test_a_proven_pair_keeps_its_proofs_ranges_and_is_not_asked_for_any(
    store: Store, config: Config
) -> None:
    """ADR-0017, decisions 8 and 9: alignment on or off, the judge's ranges are not asked
    for, and any it gives are dropped; the proof's stay. Its units' fingerprints differ, so
    its key is theirs, as any pair's (decision 10)."""
    ranges = (mr((12, 15), (104, 107)),)
    proven = replace(
        _pair(),
        scores=Scores(None),
        matched_ranges=ranges,
        ranges_source=RangeSource.PROOF,
        proof=Proof(ProofForm.VERBATIM, 1, ranges[0]),
    )
    fake = _says(mr((10, 20), (100, 130)))
    [out] = judge([proven], fake, store, config)
    assert fake.asks == [(JUDGE_VERDICTS, False)]
    assert out.matched_ranges == ranges and out.ranges_source is RangeSource.PROOF
    assert out.judgement is not None and out.judgement.matched_ranges == ()
    no_ranges = FakeJudge(lambda p: Judgement(Verdict.EXTRACT_SHARED, Confidence.HIGH, "", ""))
    assert judge([proven], no_ranges, store, config)[0].matched_ranges == ranges
    assert proven.key("t") == KEY != pair_fingerprint(*proven.locations("t"))


def test_with_alignment_on_alignment_ranges_are_kept(store: Store) -> None:
    aligned = replace(
        _pair(),
        scores=Scores(0.9, alignment=0.8),
        matched_ranges=(mr((11, 19), (101, 109)),),
        ranges_source=RangeSource.ALIGNMENT,
    )
    fake = _says(mr((1, 2), (1, 2)))  # nonsense ranges, which must be ignored
    [out] = judge([aligned], fake, store, ON)
    assert out.matched_ranges == aligned.matched_ranges
    assert out.ranges_source is RangeSource.ALIGNMENT
    assert out.judgement is not None and out.judgement.matched_ranges == ()
    assert fake.asks == [(JUDGE_VERDICTS, False)]
    assert events(store) == []


def test_with_alignment_on_no_ranges_is_fine(store: Store) -> None:
    [out] = judge([_pair()], _says(), store, ON)
    assert out.judgement is not None and out.judgement.verdict is Verdict.EXTRACT_SHARED


# --- The verdict cache (N4) -------------------------------------------------------------


def test_new_verdicts_are_cached_under_the_config_version(store: Store) -> None:
    judge([_pair()], _says(mr((12, 15), (104, 107))), store, OFF)
    cached = store.get_verdict(VKEY, CACHED_AS)
    assert cached is not None and cached.verdict is Verdict.EXTRACT_SHARED
    # Relative to each unit's first line, so the entry survives a move.
    assert cached.matched_ranges == (mr((3, 6), (5, 8)),)
    assert store.get_verdict(VKEY, replace(OFF, version="v2").verdict_cache_version) is None


def test_a_cached_pair_is_not_sent_to_the_judge(store: Store) -> None:
    judge([_pair()], _says(mr((12, 15), (104, 107))), store, OFF)
    cached = store.get_verdict(VKEY, CACHED_AS)
    fake = _says()
    [out] = judge([replace(_pair(), judgement=cached, cached=True)], fake, store, OFF)
    assert fake.calls == []
    assert out.cached
    assert out.matched_ranges == (mr((12, 15), (104, 107)),)


def test_a_cached_verdict_follows_its_units_when_they_move(store: Store) -> None:
    judge([_pair()], _says(mr((12, 15), (104, 107))), store, OFF)
    cached = store.get_verdict(VKEY, CACHED_AS)
    moved_new = replace(NEW, lines=LineRange(40, 50))
    moved_match = replace(MATCH, lines=LineRange(200, 230))
    pair = replace(_pair(moved_new, moved_match), judgement=cached, cached=True)
    [out] = judge([pair], _says(), store, OFF)
    assert out.matched_ranges == (mr((42, 45), (204, 207)),)


def test_the_cache_key_depends_on_direction() -> None:
    # A verdict's text says which unit to change: the reversed pair is judged afresh.
    assert _pair(MATCH, NEW).verdict_key != VKEY
    assert _pair(MATCH, NEW).key("judge") == KEY  # the suppression key does not


def test_the_cache_key_depends_on_the_exact_code() -> None:
    # Same fingerprint, one more line: cached relative ranges would point one line off.
    commented = replace(NEW, code="// note\n" + NEW.code, lines=LineRange(10, 21))
    assert _pair(commented, MATCH).verdict_key != VKEY


def test_the_cache_key_depends_on_where_the_units_are() -> None:
    # The judge is shown each unit's file and symbol, and its text names them: the same code
    # in another file is judged afresh, not given a sibling pair's text.
    def moves(unit: Unit) -> list[Unit]:  # another file, symbol or level
        return [
            replace(unit, file="src/other.ts"),
            replace(unit, symbol="other"),
            replace(unit, level=Level.BLOCK),
        ]

    keys = (
        {VKEY}
        | {_pair(moved, MATCH).verdict_key for moved in moves(NEW)}
        | {_pair(NEW, moved).verdict_key for moved in moves(MATCH)}
    )
    assert len(keys) == 1 + 2 * len(moves(NEW))  # both sides' places are in it


def test_the_cache_key_survives_a_move_within_its_file() -> None:
    moved = replace(MATCH, lines=LineRange(MATCH.lines.start + 9, MATCH.lines.end + 9))
    assert _pair(NEW, moved).verdict_key == VKEY


def test_the_placeless_cache_key_is_the_older_code_only_key() -> None:
    # Stores written before places joined the key hold verdicts under this one (experiments).
    older = hashlib.sha256()
    for code in (NEW.code, MATCH.code):
        older.update(hashlib.sha256(code.encode("utf-8")).digest())
    assert placeless_verdict_key(NEW.code, MATCH.code) == "v:" + older.hexdigest() != VKEY


def test_a_proven_pairs_verdict_is_cached_apart_from_the_same_units_unproven(
    store: Store,
) -> None:
    """S8: a proven pair is asked no ranges and, under p4, told its proof, so its verdict is
    not reused for the same units unproven, or proven in the other form, nor the other way
    round."""
    region = mr((12, 15), (104, 107))
    verbatim = replace(_pair(), proof=Proof(ProofForm.VERBATIM, 1, region))
    renamed = replace(_pair(), proof=Proof(ProofForm.RENAMED, 1, region))
    assert len({VKEY, verbatim.verdict_key, renamed.verdict_key}) == 3
    judge([verbatim], _says(), store, OFF)
    assert store.get_verdict(verbatim.verdict_key, CACHED_AS) is not None
    assert store.get_verdict(VKEY, CACHED_AS) is None
    assert store.get_verdict(renamed.verdict_key, CACHED_AS) is None


def test_under_a_change_marking_prompt_the_cache_key_holds_the_marked_lines(
    store: Store,
) -> None:
    """p7 is shown each unit's changed lines, so the same code with other lines changed is
    another question; the key counts them from the unit's first line, so it survives a move
    within the file. Under any other prompt the key is `Pair.verdict_key`, as before."""
    marking = replace(OFF, prompt_version="p7")
    modified = replace(NEW, change=Change.MODIFIED, changed_lines=(LineRange(12, 13),))
    other = replace(modified, changed_lines=(LineRange(15, 15),))
    added = replace(NEW, change=Change.ADDED, changed_lines=(NEW.lines,))
    assert OFF.verdict_key(_pair(modified)) == OFF.verdict_key(_pair(other)) == VKEY
    keys = {marking.verdict_key(_pair(u)) for u in (modified, other, added)}
    assert len(keys) == 3 and VKEY not in keys
    moved = replace(modified, lines=LineRange(30, 40), changed_lines=(LineRange(32, 33),))
    assert marking.verdict_key(_pair(moved)) == marking.verdict_key(_pair(modified))
    pair = _pair(modified)
    match_changed = replace(
        pair.match,
        change=Change.MODIFIED,
        changed_lines=(LineRange(pair.match.lines.start, pair.match.lines.start),),
    )
    assert marking.verdict_key(replace(pair, match=match_changed)) != marking.verdict_key(pair)
    says = FakeJudge(_says(mr((12, 15), (104, 107))).decide, prompt_version="p7")
    judge([_pair(modified)], says, store, marking)
    cached_as = marking.verdict_cache_version
    assert store.get_verdict(marking.verdict_key(_pair(modified)), cached_as) is not None
    assert store.get_verdict(marking.verdict_key(_pair(other)), cached_as) is None


def test_a_cached_verdict_out_of_range_is_dropped(store: Store) -> None:
    stale = Judgement(Verdict.REUSE_EXISTING, Confidence.HIGH, "", "", (mr((3, 30), (5, 8)),))
    pair = replace(_pair(), judgement=stale, cached=True)
    assert judge([pair], _says(), store, OFF) == ()
    assert events(store) == [_dropped(RANGE_OUTSIDE_NEW)]


@pytest.mark.parametrize(
    ("bad", "guardrail"),
    [
        (mr((1, 2), (104, 107)), RANGE_OUTSIDE_NEW),
        (mr((12, 15), (1, 5)), RANGE_OUTSIDE_MATCH),
    ],
)
@pytest.mark.parametrize(
    "verdict", [Verdict.EXTRACT_SHARED, Verdict.INTENTIONAL, Verdict.NOT_SIMILAR]
)
def test_a_bad_range_drops_the_pair_again_from_the_cache(
    store: Store, bad: MatchedRange, guardrail: str, verdict: Verdict
) -> None:
    assert judge([_pair()], _says(bad, verdict=verdict), store, OFF) == ()
    cached = store.get_verdict(VKEY, CACHED_AS)
    assert cached is not None and cached.verdict is verdict
    assert cached.matched_ranges == ()
    # Reused, it is dropped for the same reason without a second call to the judge.
    fake = _says()
    assert judge([replace(_pair(), judgement=cached, cached=True)], fake, store, OFF) == ()
    assert fake.calls == []
    assert events(store) == [_dropped(guardrail)] * 2


def test_missing_ranges_drop_an_actionable_verdict_again_from_the_cache(store: Store) -> None:
    judge([_pair()], _says(), store, OFF)
    cached = store.get_verdict(VKEY, CACHED_AS)
    assert cached is not None and cached.failed_guardrail is None  # the check is re-made
    assert judge([replace(_pair(), judgement=cached, cached=True)], _says(), store, OFF) == ()
    assert events(store) == [_dropped(RANGES_MISSING)] * 2


def test_an_impossible_range_drops_an_intentional_pair_fresh_and_cached(store: Store) -> None:
    said = Judgement(
        Verdict.INTENTIONAL, Confidence.HIGH, "", "", failed_guardrail=RANGE_IMPOSSIBLE
    )
    assert judge([_pair()], FakeJudge(lambda p: said), store, OFF) == ()
    cached = store.get_verdict(VKEY, CACHED_AS)
    assert judge([replace(_pair(), judgement=cached, cached=True)], _says(), store, OFF) == ()
    assert events(store) == [_dropped(RANGE_IMPOSSIBLE)] * 2


def test_with_alignment_on_the_cached_verdict_has_no_ranges(store: Store) -> None:
    judge([_pair()], _says(mr((12, 15), (104, 107))), store, ON)
    cached = store.get_verdict(VKEY, ON.verdict_cache_version)
    assert cached is not None and cached.matched_ranges == ()


# --- Refusals and errors ----------------------------------------------------------------


def test_a_refused_pair_is_dropped_logged_and_not_cached(store: Store) -> None:
    other = _unit("src/a/other.ts", "other", (50, 60), "fp-c")

    def decide(p: Pair) -> Judgement:
        if p.match is MATCH:
            raise JudgeRefusedError("claude_judge", "model refused (category cyber)")
        return Judgement(Verdict.NOT_SIMILAR, Confidence.HIGH, "", "")

    out = judge([_pair(), _pair(NEW, other)], FakeJudge(decide), store, OFF)
    assert [p.match for p in out] == [other]
    [event] = events(store)
    assert isinstance(event, OutcomeEvent)
    assert event.outcome is Outcome.DROPPED_BY_GUARDRAIL
    assert event.detail is not None and event.detail.startswith(JUDGE_REFUSED)
    assert store.get_verdict(VKEY, CACHED_AS) is None


def test_a_prompt_version_other_than_the_configs_is_refused() -> None:
    with pytest.raises(StageError, match="prompt"):
        judge([_pair()], FakeJudge(prompt_version="p9"), FakeStore(), OFF)


def test_a_unit_without_a_fingerprint_raises() -> None:
    with pytest.raises(StageError, match="fingerprint"):
        judge([_pair(replace(NEW, fingerprint=None))], _says(), FakeStore(), OFF)


def test_a_verdict_outside_the_allowed_set_raises() -> None:
    with pytest.raises(StageError, match="consolidate_cluster"):
        judge([_pair()], _says(verdict=Verdict.CONSOLIDATE_CLUSTER), FakeStore(), ON)


def test_no_pairs_no_calls() -> None:
    fake = FakeJudge()
    assert judge([], fake, FakeStore(), OFF) == ()
    assert fake.calls == []
