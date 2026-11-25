"""Stage 8, `merge_emit`: changed-line filter (F1), merging to the widest region (F9), scope
from the F14 fallback, the delivery rule and outcome events (A4, F12)."""

import json
import re
from dataclasses import replace
from pathlib import Path

import pytest
from fakes import FakeStore
from fixtures import mr

from yotadiff.model import (
    Change,
    Confidence,
    Config,
    Delivery,
    Judgement,
    Level,
    LineRange,
    MatchedRange,
    Outcome,
    OutcomeEvent,
    Pair,
    RangeSource,
    Scope,
    Scores,
    StageError,
    Unit,
    Verdict,
)
from yotadiff.stages.merge_emit import (
    ALIGNMENT_SCORE,
    CONFIDENCE,
    EMBEDDING_SCORE,
    OUTSIDE_CHANGED_LINES,
    RANGES_MISSING,
    SCOPE,
    VERDICT,
    finding_id,
    merge_emit,
    public_api,
    target_of,
)

PHASE0 = Config("v1")
ON = Config(
    "v1",
    enabled_verdicts=frozenset({Verdict.REUSE_EXISTING}),
    embedding_threshold=0.8,
    alignment_threshold=0.5,
)
ALIGN_ON = replace(ON, alignment_enabled=True)
WINDOWS_ON = replace(ON, windows_enabled=True, window_threshold=0.75)


def _unit(
    file: str,
    symbol: str,
    lines: tuple[int, int],
    *,
    level: Level = Level.FUNCTION,
    parent: Unit | None = None,
    change: Change | None = None,
    changed: tuple[tuple[int, int], ...] = (),
    exported: bool = False,
    fp: str | None = None,
) -> Unit:
    return Unit(
        file,
        symbol,
        level,
        LineRange(*lines),
        f"{symbol}()",
        exported=exported,
        parent=None if parent is None else parent.id,
        change=change,
        changed_lines=tuple(LineRange(*c) for c in changed),
        fingerprint=fp if fp is not None else f"fp-{symbol}",
    )


def _block(parent: Unit, n: int, lines: tuple[int, int]) -> Unit:
    return _unit(parent.file, f"{parent.symbol}.for@{n}", lines, level=Level.BLOCK, parent=parent)


def _pair(
    new: Unit,
    match: Unit,
    *ranges: MatchedRange,
    verdict: Verdict = Verdict.REUSE_EXISTING,
    confidence: Confidence = Confidence.HIGH,
    cosine: float = 0.9,
    alignment: float | None = None,
    source: RangeSource = RangeSource.JUDGE,
) -> Pair:
    return Pair(
        new=new,
        match=match,
        scores=Scores(cosine, alignment),
        matched_ranges=ranges,
        ranges_source=source,
        judgement=Judgement(verdict, confidence, "call kept()", "same loop"),
    )


# A new function in module `a`, its target in the same module and file set.
NEW = _unit("src/a/new.ts", "fresh", (10, 30), change=Change.ADDED, changed=((10, 30),))
OLD = _unit("src/a/old.ts", "kept", (100, 130), exported=True)
GOOD = _pair(NEW, OLD, mr((12, 20), (102, 110)))


def _run(pairs: list[Pair], config: Config = ON) -> tuple[list[object], FakeStore]:
    store = FakeStore()
    return list(merge_emit(pairs, store, config)), store


# F1: changed lines ---------------------------------------------------------------------------


MODIFIED = replace(NEW, change=Change.MODIFIED, changed_lines=(LineRange(25, 27),))


def test_modified_unit_range_outside_changed_lines_is_dropped_and_logged() -> None:
    pair = _pair(MODIFIED, OLD, mr((12, 20), (102, 110)))
    found, store = _run([pair])
    assert found == []
    assert store.events == [
        OutcomeEvent(
            finding_id(pair),
            Outcome.DROPPED_BY_GUARDRAIL,
            "v1",
            f"{OUTSIDE_CHANGED_LINES}: {MODIFIED.id} ~ {OLD.id}",
        )
    ]


def test_modified_unit_range_overlapping_changed_lines_is_kept() -> None:
    found, _ = _run([_pair(MODIFIED, OLD, mr((20, 25), (108, 113)))])
    assert len(found) == 1


def test_modified_unit_kept_when_any_range_overlaps() -> None:
    pair = _pair(MODIFIED, OLD, mr((12, 14), (102, 104)), mr((26, 29), (120, 123)))
    (finding,) = merge_emit([pair], FakeStore(), ON)
    assert finding.matched_ranges == pair.matched_ranges  # every range kept


def test_modified_unit_with_no_range_is_dropped() -> None:
    pair = _pair(MODIFIED, OLD, verdict=Verdict.NOT_SIMILAR)
    found, store = _run([pair])
    assert found == []
    assert store.events[0].detail.startswith(OUTSIDE_CHANGED_LINES)  # type: ignore[union-attr]


def test_two_diff_units_pass_on_the_match_sides_changed_lines() -> None:
    # Both units from one diff: the match side overlaps the match unit's changed lines.
    other = replace(OLD, change=Change.MODIFIED, changed_lines=(LineRange(105, 106),))
    found, _ = _run([_pair(MODIFIED, other, mr((12, 20), (102, 110)))])
    assert len(found) == 1


def test_two_diff_units_pass_when_the_match_unit_is_added() -> None:
    added = replace(OLD, change=Change.ADDED, changed_lines=(OLD.lines,))
    found, _ = _run([_pair(MODIFIED, added, mr((12, 20), (102, 110)))])
    assert len(found) == 1


def test_a_modified_match_unit_away_from_its_changed_lines_still_fails() -> None:
    other = replace(OLD, change=Change.MODIFIED, changed_lines=(LineRange(125, 126),))
    found, _ = _run([_pair(MODIFIED, other, mr((12, 20), (102, 110)))])
    assert found == []


def test_added_unit_always_passes_the_changed_line_filter() -> None:
    added = replace(NEW, changed_lines=(LineRange(29, 30),))  # range below misses these
    found, _ = _run([_pair(added, OLD, mr((12, 20), (102, 110)))])
    assert len(found) == 1


def test_added_not_similar_without_ranges_is_kept_as_a_logged_finding() -> None:
    (finding,) = merge_emit([_pair(NEW, OLD, verdict=Verdict.NOT_SIMILAR)], FakeStore(), ON)
    assert finding.delivery is Delivery.LOG
    assert finding.matched_ranges == ()


def test_similar_verdict_without_ranges_is_dropped() -> None:
    pair = _pair(NEW, OLD, alignment=0.0, source=RangeSource.ALIGNMENT)
    found, store = _run([pair], ALIGN_ON)
    assert found == []
    assert store.events[0].outcome is Outcome.DROPPED_BY_GUARDRAIL  # type: ignore[union-attr]
    assert store.events[0].detail.startswith(RANGES_MISSING)  # type: ignore[union-attr]


def test_added_intentional_without_ranges_is_kept_as_a_logged_finding() -> None:
    (finding,) = merge_emit([_pair(NEW, OLD, verdict=Verdict.INTENTIONAL)], FakeStore(), ON)
    assert finding.verdict is Verdict.INTENTIONAL
    assert finding.delivery is Delivery.LOG
    assert finding.to_dict()["matched_ranges"] == []


def test_modified_intentional_without_ranges_is_dropped() -> None:
    found, store = _run([_pair(MODIFIED, OLD, verdict=Verdict.INTENTIONAL)])
    assert found == []
    assert store.events[0].detail.startswith(OUTSIDE_CHANGED_LINES)  # type: ignore[union-attr]


def test_intentional_that_stage_6_could_not_align_is_dropped() -> None:
    aligned = RangeSource.ALIGNMENT
    pair = _pair(NEW, OLD, verdict=Verdict.INTENTIONAL, alignment=0.0, source=aligned)
    found, store = _run([pair], ALIGN_ON)
    assert found == []
    assert store.events[0].detail.startswith(RANGES_MISSING)  # type: ignore[union-attr]


def test_actionable_without_judge_ranges_is_dropped() -> None:
    found, store = _run([_pair(NEW, OLD)])
    assert found == []
    assert store.events[0].detail.startswith(RANGES_MISSING)  # type: ignore[union-attr]


def test_intentional_without_ranges_never_hides_a_pair_with_ranges() -> None:
    bare = _pair(NEW, OLD, verdict=Verdict.INTENTIONAL, cosine=0.99)
    block = _block(NEW, 1, (12, 20))
    block = replace(block, change=Change.ADDED, changed_lines=(block.lines,))
    shared = _pair(block, OLD, mr((12, 13), (102, 103)), verdict=Verdict.EXTRACT_SHARED)
    for pairs in ([bare, shared], [shared, bare]):
        (finding,) = merge_emit(pairs, FakeStore(), ON)
        assert finding.verdict is Verdict.EXTRACT_SHARED


def test_pair_without_judgement_raises() -> None:
    with pytest.raises(StageError, match="no judgement"):
        merge_emit([replace(GOOD, judgement=None)], FakeStore(), ON)


def test_pair_without_range_source_raises() -> None:
    with pytest.raises(StageError, match="range source"):
        merge_emit([replace(GOOD, ranges_source=None)], FakeStore(), ON)


# F9: merging ---------------------------------------------------------------------------------


OLD_BLOCK = _block(OLD, 1, (104, 112))
LOOP = _block(NEW, 1, (12, 18))
LOOP2 = _block(NEW, 2, (22, 28))


def test_function_and_its_sub_block_on_one_target_merge_to_the_widest() -> None:
    fn = _pair(NEW, OLD, mr((11, 28), (101, 118)))
    block = _pair(LOOP, OLD, mr((12, 18), (104, 110)))
    (finding,) = merge_emit([block, fn], FakeStore(), ON)
    assert finding.new_unit == NEW.ref
    assert finding.matched_ranges == fn.matched_ranges


def test_sub_block_wins_when_its_region_is_wider() -> None:
    fn = _pair(NEW, OLD, mr((12, 13), (101, 102)))
    block = _pair(LOOP, OLD, mr((12, 18), (104, 110)))
    (finding,) = merge_emit([fn, block], FakeStore(), ON)
    assert finding.new_unit == LOOP.ref


def test_two_sub_blocks_of_one_function_on_one_target_merge() -> None:
    first = _pair(LOOP, OLD, mr((12, 14), (104, 106)))
    second = _pair(LOOP2, OLD, mr((22, 28), (104, 110)))
    (finding,) = merge_emit([first, second], FakeStore(), ON)
    assert finding.new_unit == LOOP2.ref


def test_function_and_sub_block_matching_the_target_function_and_its_block_merge() -> None:
    fn = _pair(NEW, OLD, mr((11, 28), (101, 118)))
    block = _pair(LOOP, OLD_BLOCK, mr((12, 18), (104, 110)))
    assert target_of(fn) == target_of(block) == (NEW.id, OLD.id)
    assert len(merge_emit([fn, block], FakeStore(), ON)) == 1


def test_distinct_targets_are_not_merged() -> None:
    other = _unit("src/a/other.ts", "other", (1, 40))
    second_new = _unit("src/a/new.ts", "second", (40, 60), change=Change.ADDED)
    pairs = [
        _pair(NEW, OLD, mr((12, 20), (102, 110))),
        _pair(LOOP, other, mr((12, 18), (2, 8))),  # same new function, other target
        _pair(second_new, OLD, mr((41, 50), (102, 111))),  # other new function, same target
    ]
    found = merge_emit(pairs, FakeStore(), ON)
    assert [(f.new_unit, f.match_unit) for f in found] == [
        (NEW.ref, OLD.ref),
        (LOOP.ref, other.ref),
        (second_new.ref, OLD.ref),
    ]


def test_not_similar_pairs_are_never_merged() -> None:
    a = _pair(NEW, OLD, verdict=Verdict.NOT_SIMILAR)
    b = _pair(LOOP, OLD, verdict=Verdict.NOT_SIMILAR)
    assert target_of(a) is None
    assert len(merge_emit([a, b], FakeStore(), ON)) == 2


def test_equal_width_prefers_the_function() -> None:
    fn = _pair(NEW, OLD, mr((12, 18), (101, 107)))
    block = _pair(LOOP, OLD, mr((12, 18), (104, 110)))
    (finding,) = merge_emit([block, fn], FakeStore(), ON)
    assert finding.new_unit == NEW.ref


def test_merged_group_logs_one_event() -> None:
    _, store = _run([_pair(NEW, OLD, mr((11, 28), (101, 118))), GOOD])
    assert len(store.events) == 1


# Scope (F14 fallback) ------------------------------------------------------------------------


def test_scope_same_module_under_a_source_root() -> None:
    (finding,) = merge_emit([GOOD], FakeStore(), ON)
    assert finding.scope is Scope.SAME_MODULE


def test_scope_cross_module() -> None:
    far = replace(OLD, file="src/b/old.ts")
    (finding,) = merge_emit([replace(GOOD, match=far)], FakeStore(), ON)
    assert finding.scope is Scope.CROSS_MODULE


def test_scope_reads_config_source_roots() -> None:
    a = replace(NEW, file="lib/a/new.ts")
    b = replace(OLD, file="lib/b/old.ts")
    pair = replace(GOOD, new=a, match=b)
    (with_root,) = merge_emit([pair], FakeStore(), replace(ON, source_roots=("lib",)))
    (without,) = merge_emit([pair], FakeStore(), ON)
    assert with_root.scope is Scope.CROSS_MODULE
    assert without.scope is Scope.SAME_MODULE  # both in module "lib"


def _fn(file: str, exported: bool) -> Unit:
    return _unit(file, "f", (1, 9), exported=exported)


_A, _B = "src/a/x.ts", "src/a/y.ts"


@pytest.mark.parametrize(
    ("verdict", "new", "match", "public"),
    [
        # reuse_existing: the new unit goes; the match must be callable from the new file
        (Verdict.REUSE_EXISTING, _fn(_A, False), _fn(_B, True), False),
        (Verdict.REUSE_EXISTING, _fn(_A, True), _fn(_B, True), True),  # removes an export
        (Verdict.REUSE_EXISTING, _fn(_A, False), _fn(_B, False), True),  # must export match
        (Verdict.REUSE_EXISTING, _fn(_A, False), _fn(_A, False), False),  # same file
        (Verdict.REUSE_EXISTING, _block(_fn(_A, True), 1, (2, 4)), _fn(_B, True), False),
        (Verdict.REUSE_EXISTING, _fn(_A, False), _block(_fn(_B, True), 1, (2, 4)), True),
        (Verdict.REUSE_EXISTING, _fn(_A, False), _block(_fn(_A, True), 1, (2, 4)), False),
        # extract_shared: a new helper, exported only when the files differ
        (Verdict.EXTRACT_SHARED, _fn(_A, True), _fn(_A, True), False),
        (Verdict.EXTRACT_SHARED, _fn(_A, False), _fn(_B, False), True),
        (Verdict.CONSOLIDATE_CLUSTER, _fn(_A, False), _fn(_A, False), True),
        (Verdict.INTENTIONAL, _fn(_A, True), _fn(_B, False), False),
        (Verdict.NOT_SIMILAR, _fn(_A, True), _fn(_B, False), False),
    ],
)
def test_public_api_per_verdict(verdict: Verdict, new: Unit, match: Unit, public: bool) -> None:
    assert public_api(verdict, new, match) is public


# Delivery rule ---------------------------------------------------------------------------------


def _delivered(pair: Pair, config: Config = ON) -> tuple[Delivery, str | None]:
    store = FakeStore()
    (finding,) = merge_emit([pair], store, config)
    (event,) = store.events
    assert isinstance(event, OutcomeEvent)
    assert event.finding_id == finding.finding_id
    return finding.delivery, event.detail


def test_phase0_default_delivers_nothing() -> None:
    assert PHASE0.enabled_verdicts == frozenset()
    assert _delivered(GOOD, PHASE0) == (Delivery.LOG, f"failed: {VERDICT}")


def test_every_condition_holds_delivers() -> None:
    store = FakeStore()
    (finding,) = merge_emit([GOOD], store, ON)
    assert finding.delivery is Delivery.DELIVER
    assert store.events == [OutcomeEvent(finding.finding_id, Outcome.DELIVERED, "v1", None)]


@pytest.mark.parametrize(
    ("change", "failed"),
    [
        ({"verdict": Verdict.EXTRACT_SHARED}, VERDICT),  # actionable, not enabled
        ({"verdict": Verdict.INTENTIONAL}, VERDICT),  # not actionable
        ({"cosine": 0.79}, EMBEDDING_SCORE),
        ({"confidence": Confidence.MEDIUM}, CONFIDENCE),
        ({"confidence": Confidence.LOW}, CONFIDENCE),
    ],
)
def test_failing_a_non_scope_condition_logs(change: dict[str, object], failed: str) -> None:
    kw: dict[str, object] = {"verdict": Verdict.REUSE_EXISTING, **change}
    same_file = replace(OLD, file=NEW.file)  # so extract_shared needs no exported helper
    pair = _pair(NEW, same_file, mr((12, 20), (102, 110)), **kw)  # type: ignore[arg-type]
    assert _delivered(pair) == (Delivery.LOG, f"failed: {failed}")


def test_embedding_score_at_the_threshold_delivers() -> None:
    assert _delivered(replace(GOOD, scores=Scores(0.8)))[0] is Delivery.DELIVER


@pytest.mark.parametrize(
    ("cosine", "window", "delivered"),
    [
        (0.8, None, True),  # the cosine at its threshold, no window score
        (0.8, 0.74, True),  # the cosine alone is enough
        (0.79, 0.75, True),  # the window score at its threshold
        (0.79, 0.74, False),
        (0.79, None, False),
    ],
)
def test_the_embedding_condition_reads_the_window_score(
    cosine: float, window: float | None, delivered: bool
) -> None:
    pair = replace(GOOD, scores=Scores(cosine, window=window))
    failed = (Delivery.LOG, f"failed: {EMBEDDING_SCORE}")
    assert _delivered(pair, WINDOWS_ON) == ((Delivery.DELIVER, None) if delivered else failed)
    # With windows off only the cosine counts.
    off = replace(WINDOWS_ON, windows_enabled=False)
    assert _delivered(pair, off) == ((Delivery.DELIVER, None) if cosine >= 0.8 else failed)


def test_a_window_threshold_below_zero_still_needs_a_window_score() -> None:
    config = replace(WINDOWS_ON, window_threshold=-1.0)
    pair = replace(GOOD, scores=Scores(0.79))
    assert _delivered(pair, config) == (Delivery.LOG, f"failed: {EMBEDDING_SCORE}")


def test_alignment_score_below_threshold_logs_when_enabled() -> None:
    pair = replace(GOOD, scores=Scores(0.9, 0.49), ranges_source=RangeSource.ALIGNMENT)
    assert _delivered(pair, ALIGN_ON) == (Delivery.LOG, f"failed: {ALIGNMENT_SCORE}")
    assert _delivered(replace(pair, scores=Scores(0.9, 0.5)), ALIGN_ON)[0] is Delivery.DELIVER


def test_missing_alignment_score_fails_when_enabled() -> None:
    assert _delivered(GOOD, ALIGN_ON) == (Delivery.LOG, f"failed: {ALIGNMENT_SCORE}")


def test_alignment_score_ignored_when_disabled() -> None:
    assert _delivered(replace(GOOD, scores=Scores(0.9, 0.1)))[0] is Delivery.DELIVER


def test_cross_module_escalates() -> None:
    pair = replace(GOOD, match=replace(OLD, file="src/b/old.ts"))
    assert _delivered(pair) == (Delivery.ESCALATE, f"failed: {SCOPE}")


def test_public_api_change_escalates() -> None:
    pair = replace(GOOD, new=replace(NEW, exported=True))
    assert _delivered(pair) == (Delivery.ESCALATE, f"failed: {SCOPE}")


def test_scope_and_another_condition_failing_logs() -> None:
    pair = replace(
        GOOD,
        match=replace(OLD, file="src/b/old.ts"),
        judgement=Judgement(Verdict.REUSE_EXISTING, Confidence.MEDIUM, "call kept()", "same"),
    )
    assert _delivered(pair) == (Delivery.LOG, f"failed: {CONFIDENCE}, {SCOPE}")


# Finding ids and the JSON schema -----------------------------------------------------------------


def test_finding_id_is_stable_and_survives_a_line_shift() -> None:
    moved = replace(GOOD, new=replace(NEW, lines=LineRange(40, 60)))
    assert re.fullmatch(r"f-[0-9a-f]{16}", finding_id(GOOD))
    assert finding_id(GOOD) == finding_id(replace(GOOD))
    assert finding_id(moved) == finding_id(GOOD)


def test_finding_id_changes_with_the_code() -> None:
    assert finding_id(replace(GOOD, new=replace(NEW, fingerprint="other"))) != finding_id(GOOD)


def test_finding_ids_are_unique_within_one_run() -> None:
    twin = replace(NEW, lines=LineRange(50, 70))  # same symbol and code, another place
    found = merge_emit([GOOD, _pair(twin, OLD, mr((52, 60), (102, 110)))], FakeStore(), ON)
    assert [f.finding_id for f in found] == [finding_id(GOOD), f"{finding_id(GOOD)}-2"]


def test_unit_without_fingerprint_raises() -> None:
    with pytest.raises(StageError, match="fingerprint"):
        finding_id(replace(GOOD, new=replace(NEW, fingerprint=None)))


def test_finding_fields() -> None:
    (finding,) = merge_emit([GOOD], FakeStore(), ON)
    assert finding.config_version == "v1"
    assert finding.matched_ranges_source is RangeSource.JUDGE
    assert finding.scores == GOOD.scores
    assert (finding.verdict, finding.confidence) == (Verdict.REUSE_EXISTING, Confidence.HIGH)
    assert finding.reasoning == "same loop"
    assert finding.public_api is False


def test_reference_doc_schema_matches_to_dict() -> None:
    """The pipeline reference doc owns the findings schema; its example must match."""
    doc = Path(__file__).parents[1] / "docs/reference/diff-check-pipeline.md"
    section = doc.read_text().split("## Findings schema", 1)[1]
    example = json.loads(section.split("```json", 1)[1].split("```", 1)[0])
    (finding,) = merge_emit([GOOD], FakeStore(), ON)
    produced = finding.to_dict()
    assert list(example) == list(produced)
    for key in ("new_unit", "match_unit", "scores"):
        assert list(example[key]) == list(produced[key])  # type: ignore[call-overload]
    assert list(example["matched_ranges"][0]) == list(produced["matched_ranges"][0])  # type: ignore[index]
    assert example["delivery"] in {d.value for d in Delivery}
    assert example["scope"] in {s.value for s in Scope}
