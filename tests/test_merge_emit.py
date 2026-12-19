"""Stage 8, `merge_emit`: whole-unit ranges (ADR-0027), the changed-line filter (F1),
merging to the widest region (F9), the facts a finding gives, and outcome events (F12)."""

import json
import re
from dataclasses import replace
from pathlib import Path

import pytest
from fakes import FakeStore
from fixtures import mr

from toki.model import (
    BasePlace,
    Change,
    Company,
    CompanyBasis,
    Config,
    Dependency,
    Existing,
    FileDiff,
    Hunk,
    Level,
    LineRange,
    MapSource,
    MatchedRange,
    Member,
    Module,
    ModuleMap,
    Outcome,
    OutcomeEvent,
    Pair,
    Proof,
    ProofForm,
    RangeSource,
    Scores,
    StageError,
    Unit,
    UnitRef,
)
from toki.model import finding_id as model_finding_id
from toki.stages.merge_emit import (
    OUTSIDE_CHANGED_LINES,
    RANGES_MISSING,
    existing_of,
    merge_emit,
    target_of,
    with_ranges,
)


def finding_id(pair: Pair) -> str:
    return model_finding_id(pair, "merge_emit")


CONFIG = Config("v1", embedding_model="the-model")
ALIGN_ON = replace(CONFIG, alignment_enabled=True)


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
    cosine: float = 0.9,
    alignment: float | None = None,
    source: RangeSource | None = RangeSource.ALIGNMENT,
) -> Pair:
    """A pair with `ranges` from `source`; `source=None` is a pair with alignment off and no
    proof, which stage 8 gives whole-unit ranges."""
    return Pair(
        new=new,
        match=match,
        scores=Scores(cosine, alignment),
        matched_ranges=ranges,
        ranges_source=source,
    )


# A new function in module `a`, its target in the same module and file set.
NEW = _unit("src/a/new.ts", "fresh", (10, 30), change=Change.ADDED, changed=((10, 30),))
OLD = _unit("src/a/old.ts", "kept", (100, 130), exported=True)
GOOD = _pair(NEW, OLD, mr((12, 20), (102, 110)))
F14 = ModuleMap.fallback(CONFIG.source_roots)  # the map stage 8 gets with module_map "fallback"


def _run(pairs: list[Pair], config: Config = CONFIG) -> tuple[list[object], FakeStore]:
    store = FakeStore()
    return list(merge_emit(pairs, store, config, F14)), store


# Whole-unit ranges (ADR-0027, decision 3) -----------------------------------------------------

MODIFIED = replace(NEW, change=Change.MODIFIED, changed_lines=(LineRange(25, 27),))


def test_a_pair_with_no_ranges_of_its_own_gets_both_whole_units() -> None:
    pair = with_ranges(_pair(NEW, OLD, source=None))
    assert pair.matched_ranges == (MatchedRange(NEW.lines, OLD.lines),)
    assert pair.ranges_source is RangeSource.UNITS
    assert with_ranges(GOOD) == GOOD  # aligned or proven: its own ranges stay


def test_a_cosine_pair_on_a_modified_unit_is_never_dropped_as_off_the_changes() -> None:
    """A4: the whole unit holds every changed line, so `outside_changed_lines` cannot fire."""
    (finding,) = merge_emit([_pair(MODIFIED, OLD, source=None)], FakeStore(), CONFIG, F14)
    assert finding.matched_ranges == (MatchedRange(MODIFIED.lines, OLD.lines),)


def test_a_finding_says_where_each_side_is_in_the_base() -> None:
    place = BasePlace("src/a/was.ts", LineRange(4, 20), MODIFIED.symbol)
    modified = replace(MODIFIED, base=place)
    (finding,) = merge_emit([_pair(modified, OLD, source=None)], FakeStore(), CONFIG, F14)
    # An indexed match is in the base already: its own lines.
    assert (finding.new_base, finding.match_base) == (
        place,
        BasePlace(OLD.file, OLD.lines, OLD.symbol),
    )
    # The match side too can be a unit of the diff, with the snapshot's lines.
    (finding,) = merge_emit([_pair(NEW, modified, source=None)], FakeStore(), CONFIG, F14)
    assert (finding.new_base, finding.match_base) == (None, place)


def test_a_finding_holds_facts_only() -> None:
    (finding,) = merge_emit([_pair(NEW, OLD, source=None)], FakeStore(), CONFIG, F14)
    produced = finding.to_dict()
    assert (produced["kind"], produced["embedding_model"]) == ("cosine", "the-model")
    assert produced["scores"] == {"embedding_cosine": 0.9, "alignment": None}
    assert not {"verdict", "confidence", "reasoning", "scope", "delivery"} & set(produced)


def test_every_finding_is_logged_as_delivered_with_its_modules() -> None:
    _, store = _run([GOOD])
    assert store.events == [
        OutcomeEvent(
            finding_id(GOOD),
            Outcome.DELIVERED,
            "v1",
            new_module="dir:a",
            match_module="dir:a",
        )
    ]


# F1: changed lines ---------------------------------------------------------------------------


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
    (finding,) = merge_emit([pair], FakeStore(), CONFIG, F14)
    assert finding.matched_ranges == pair.matched_ranges  # every range kept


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


def test_a_pair_stage_6_could_not_align_is_dropped() -> None:
    pair = _pair(NEW, OLD, alignment=0.0)
    found, store = _run([pair], ALIGN_ON)
    assert found == []
    assert store.events[0].outcome is Outcome.DROPPED_BY_GUARDRAIL  # type: ignore[union-attr]
    assert store.events[0].detail.startswith(RANGES_MISSING)  # type: ignore[union-attr]


def test_a_modified_unit_with_no_changed_line_is_dropped() -> None:
    # Stage 1 never builds a modified unit with no changed line; this pins the rule.
    unchanged = replace(MODIFIED, changed_lines=())
    found, store = _run([_pair(unchanged, OLD, source=None)])
    assert found == []
    assert store.events[0].detail.startswith(OUTSIDE_CHANGED_LINES)  # type: ignore[union-attr]


# F9: merging ---------------------------------------------------------------------------------


OLD_BLOCK = _block(OLD, 1, (104, 112))
LOOP = _block(NEW, 1, (12, 18))
LOOP2 = _block(NEW, 2, (22, 28))


def test_function_and_its_sub_block_on_one_target_merge_to_the_widest() -> None:
    fn = _pair(NEW, OLD, mr((11, 28), (101, 118)))
    block = _pair(LOOP, OLD, mr((12, 18), (104, 110)))
    (finding,) = merge_emit([block, fn], FakeStore(), CONFIG, F14)
    assert finding.new_unit == NEW.ref
    assert finding.matched_ranges == fn.matched_ranges


def test_sub_block_wins_when_its_region_is_wider() -> None:
    fn = _pair(NEW, OLD, mr((12, 13), (101, 102)))
    block = _pair(LOOP, OLD, mr((12, 18), (104, 110)))
    (finding,) = merge_emit([fn, block], FakeStore(), CONFIG, F14)
    assert finding.new_unit == LOOP.ref


def test_two_sub_blocks_of_one_function_on_one_target_merge() -> None:
    first = _pair(LOOP, OLD, mr((12, 14), (104, 106)))
    second = _pair(LOOP2, OLD, mr((22, 28), (104, 110)))
    (finding,) = merge_emit([first, second], FakeStore(), CONFIG, F14)
    assert finding.new_unit == LOOP2.ref


def test_function_and_sub_block_matching_the_target_function_and_its_block_merge() -> None:
    fn = _pair(NEW, OLD, mr((11, 28), (101, 118)))
    block = _pair(LOOP, OLD_BLOCK, mr((12, 18), (104, 110)))
    assert target_of(fn) == target_of(block) == (NEW.id, OLD.id)
    assert len(merge_emit([fn, block], FakeStore(), CONFIG, F14)) == 1


def test_distinct_targets_are_not_merged() -> None:
    other = _unit("src/a/other.ts", "other", (1, 40))
    second_new = _unit("src/a/new.ts", "second", (40, 60), change=Change.ADDED)
    pairs = [
        _pair(NEW, OLD, mr((12, 20), (102, 110))),
        _pair(LOOP, other, mr((12, 18), (2, 8))),  # same new function, other target
        _pair(second_new, OLD, mr((41, 50), (102, 111))),  # other new function, same target
    ]
    found = merge_emit(pairs, FakeStore(), CONFIG, F14)
    assert [(f.new_unit, f.match_unit) for f in found] == [
        (NEW.ref, OLD.ref),
        (LOOP.ref, other.ref),
        (second_new.ref, OLD.ref),
    ]


def test_whole_unit_pairs_merge_to_the_function() -> None:
    """ADR-0027: with alignment off, a function and its block on one target merge, and the
    function's whole range is the wider."""
    fn, block = _pair(NEW, OLD, source=None), _pair(LOOP, OLD, source=None)
    (finding,) = merge_emit([block, fn], FakeStore(), CONFIG, F14)
    assert finding.new_unit == NEW.ref
    assert finding.matched_ranges == (MatchedRange(NEW.lines, OLD.lines),)


def test_equal_width_prefers_the_function() -> None:
    fn = _pair(NEW, OLD, mr((12, 18), (101, 107)))
    block = _pair(LOOP, OLD, mr((12, 18), (104, 110)))
    (finding,) = merge_emit([block, fn], FakeStore(), CONFIG, F14)
    assert finding.new_unit == NEW.ref


def test_merged_group_logs_one_event() -> None:
    _, store = _run([_pair(NEW, OLD, mr((11, 28), (101, 118))), GOOD])
    assert len(store.events) == 1


# Existing (abstractions design, 2.2 and stage 2) -----------------------------------------------

# `web` is strict: it may use `ui` and `log` only. `api` is not: it lists `ui` and `web`.
WEB = Module("web", ("src/web/**",), depends_on=frozenset({"ui", "log"}), strict=True)
API = Module("api", ("src/api/**",), depends_on=frozenset({"ui", "web"}))
SHOP = Module("shop", ("src/shop/**",), depends_on=frozenset({"ui"}), strict=True)
UI, LOG = Module("ui", ("src/ui/**",)), Module("log", ("src/log/**",))
MAP = ModuleMap((WEB, API, SHOP, UI, LOG), MapSource.OVERRIDE, "d")


def _candidate(directory: str, symbol: str = "helper") -> Existing:
    return Existing(_unit(f"src/{directory}/h.ts", symbol, (1, 9)).ref, 0.9, 0.85, False)


@pytest.mark.parametrize(
    ("new", "match", "candidate", "importable"),
    [
        ("web", "web", "web", Dependency.ALLOWED),  # the pair's own module
        ("web", "api", "ui", Dependency.ALLOWED),  # both list `ui`
        ("api", "api", "shop", Dependency.UNKNOWN),  # `api` is not strict
        ("api", "ui", "x", Dependency.UNKNOWN),  # undeclared `dir:x`; neither side strict
    ],
)
def test_existing_is_allowed_only_when_both_sides_may_import_it(
    new: str, match: str, candidate: str, importable: Dependency
) -> None:
    found = existing_of((_candidate(candidate),), new, match, MAP)
    assert found == replace(_candidate(candidate), importable=importable)


def test_a_forbidden_existing_is_dropped_for_the_next_one_left() -> None:
    """`web` is strict and does not list `api`: the first candidate goes, the second stays."""
    first, second = _candidate("api", "a"), _candidate("ui", "b")
    assert existing_of((first, second), "web", "web", MAP) == replace(
        second, importable=Dependency.ALLOWED
    )
    assert existing_of((first,), "web", "ui", MAP) is None


def test_existing_not_searched_or_none_found_is_none() -> None:
    assert existing_of(None, "web", "web", MAP) is None
    assert existing_of((), "web", "web", MAP) is None


def test_existing_under_the_fallback_reads_its_dir_module() -> None:
    """The fallback spells modules `dir:`, the sides' and the candidate's alike."""
    found = merge_emit([replace(GOOD, existing=(_candidate("a"),))], FakeStore(), CONFIG, F14)
    assert found[0].existing == replace(_candidate("a"), importable=Dependency.ALLOWED)
    (other,) = merge_emit([replace(GOOD, existing=(_candidate("b"),))], FakeStore(), CONFIG, F14)
    assert other.existing is not None and other.existing.importable is Dependency.UNKNOWN


def test_existing_in_the_finding_json() -> None:
    (finding,) = merge_emit([replace(GOOD, existing=(_candidate("a"),))], FakeStore(), CONFIG, F14)
    produced = finding.to_dict()
    keys = list(produced)
    assert keys.index("existing") == keys.index("company") + 1
    assert produced["existing"] == {
        "file": "src/a/h.ts",
        "symbol": "helper",
        "lines": [1, 9],
        "level": "function",
        "score_new": 0.9,
        "score_match": 0.85,
        "in_company": False,
        "importable": "allowed",
    }
    (plain,) = merge_emit([GOOD], FakeStore(), CONFIG, F14)
    assert plain.to_dict()["existing"] is None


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
    found = merge_emit([GOOD, _pair(twin, OLD, mr((52, 60), (102, 110)))], FakeStore(), CONFIG, F14)
    assert [f.finding_id for f in found] == [finding_id(GOOD), f"{finding_id(GOOD)}-2"]


def test_unit_without_fingerprint_raises() -> None:
    with pytest.raises(StageError, match="fingerprint"):
        finding_id(replace(GOOD, new=replace(NEW, fingerprint=None)))


def test_finding_fields() -> None:
    (finding,) = merge_emit([GOOD], FakeStore(), CONFIG, F14)
    assert finding.matched_ranges == GOOD.matched_ranges
    assert finding.scores == GOOD.scores
    assert finding.embedding_model == "the-model"


def test_the_finding_carries_its_pairs_company() -> None:
    company = Company(CompanyBasis.HITS, (Member(OLD.ref, "m", False),), at_least=True)
    (finding,) = merge_emit([replace(GOOD, company=company)], FakeStore(), CONFIG, F14)
    assert finding.company == company


# The diff added 5 lines above `kept` in its file, and renamed the file `src/a/tsv.ts`.
ABOVE = (FileDiff("src/a/old.ts", "src/a/old.ts", (Hunk(40, 0, 41, 5),)),)
RENAMED = (FileDiff("src/a/tsv.ts", "src/a/csv.ts"),)


def test_an_indexed_units_lines_are_moved_to_the_checked_tree() -> None:
    """Every line number in a finding is the tree's; the base place keeps the base's."""
    other = UnitRef("src/a/old.ts", "other", LineRange(50, 60), Level.FUNCTION)
    company = Company(
        CompanyBasis.RUN,
        (Member(OLD.ref, "a", False), Member(other, "a", False), Member(NEW.ref, "a", True)),
        run=mr((12, 15), (102, 105)),
    )
    helper = Existing(
        UnitRef("src/a/tsv.ts", "h", LineRange(3, 9), Level.FUNCTION), 0.9, 0.9, False
    )
    pair = replace(GOOD, company=company, existing=(helper,))
    (finding,) = merge_emit([pair], FakeStore(), CONFIG, F14, ABOVE + RENAMED)
    assert finding.match_unit == replace(OLD.ref, lines=LineRange(105, 135))
    assert finding.match_base == BasePlace(OLD.file, OLD.lines, OLD.symbol)
    assert finding.matched_ranges == (mr((12, 20), (107, 115)),)
    assert finding.company is not None and finding.company.run == mr((12, 15), (107, 110))
    assert [m.unit.lines for m in finding.company.members] == [
        LineRange(105, 135),
        LineRange(55, 65),
        NEW.lines,  # a unit of the diff: the tree's already
    ]
    assert finding.existing is not None
    assert finding.existing.unit == replace(helper.unit, file="src/a/csv.ts")
    assert finding.finding_id == merge_emit([pair], FakeStore(), CONFIG, F14)[0].finding_id
    (proven,) = merge_emit([PROVEN], FakeStore(), CONFIG, F14, ABOVE)
    assert proven.proof is not None and proven.proof.region == mr((12, 15), (107, 110))


def test_a_match_in_the_diff_is_not_moved() -> None:
    modified = replace(OLD, change=Change.MODIFIED, changed_lines=(LineRange(100, 100),))
    (finding,) = merge_emit([_pair(NEW, modified, source=None)], FakeStore(), CONFIG, F14, ABOVE)
    assert finding.match_unit == modified.ref
    assert finding.matched_ranges == (MatchedRange(NEW.lines, modified.lines),)


def test_reference_doc_schema_matches_to_dict() -> None:
    """The pipeline reference doc owns the findings schema; its example must match."""
    doc = Path(__file__).parents[1] / "docs/reference/diff-check-pipeline.md"
    section = doc.read_text().split("## Findings schema", 1)[1]
    example = json.loads(section.split("```json", 1)[1].split("```", 1)[0])
    (finding,) = merge_emit([GOOD], FakeStore(), CONFIG, F14)
    produced = finding.to_dict()
    assert list(example) == list(produced)
    for key in ("new_unit", "match_unit", "scores"):
        assert list(example[key]) == list(produced[key])  # type: ignore[call-overload]
    assert list(example["matched_ranges"][0]) == list(produced["matched_ranges"][0])  # type: ignore[index]
    assert list(example["existing"]) == list(_candidate("a").to_dict())
    assert example["kind"] in {"cosine", "proof"}


# Proven pairs (ADR-0017) ---------------------------------------------------------------------

PROOF = Proof(ProofForm.VERBATIM, 2, mr((12, 15), (102, 105)))
PROVEN = replace(
    GOOD, scores=Scores(None), proof=PROOF, ranges_source=RangeSource.PROOF
)  # a hash-only unit: no cosine


def test_a_proven_finding_shows_its_proof_and_a_null_cosine() -> None:
    """A6, D7: the finding JSON's `proof` and `embedding_cosine`."""
    (finding,) = merge_emit([PROVEN], FakeStore(), CONFIG, F14)
    produced = finding.to_dict()
    assert produced["proof"] == {"form": "verbatim", "bucket": 2}
    assert produced["scores"] == {"embedding_cosine": None, "alignment": None}
    assert (produced["kind"], produced["embedding_model"]) == ("proof", None)
    assert produced["matched_ranges"] == [{"new": [12, 20], "match": [102, 110]}]  # the runs
    (plain,) = merge_emit([GOOD], FakeStore(), CONFIG, F14)
    assert plain.to_dict()["proof"] is None and plain.to_dict()["kind"] == "cosine"
    (cosine,) = merge_emit([replace(PROVEN, scores=Scores(0.8))], FakeStore(), CONFIG, F14)
    assert cosine.to_dict()["embedding_model"] == CONFIG.embedding_model  # proven, with a cosine


def test_a_proven_pair_off_the_changed_lines_is_dropped() -> None:
    """F1 on a proof's runs: the only cosine-free way a pair is dropped with alignment off."""
    found, store = _run([replace(PROVEN, new=MODIFIED)])
    assert found == []
    assert store.events[0].detail.startswith(OUTSIDE_CHANGED_LINES)  # type: ignore[union-attr]


def test_a_proven_pair_gives_its_merge_group_the_finding() -> None:
    """Proof first, then width, then cosine (D7): a narrower proven sub-block wins over its
    wider unproven function; between two proven pairs, the wider."""
    block = _block(NEW, 1, (12, 20))
    wide = _pair(NEW, OLD, mr((10, 30), (100, 120)), cosine=0.99)
    narrow = replace(_pair(block, OLD, mr((12, 15), (102, 105))), scores=Scores(None), proof=PROOF)
    (finding,) = merge_emit([wide, narrow], FakeStore(), CONFIG, F14)
    assert finding.new_unit == block.ref and finding.proof == PROOF
    wider = replace(wide, proof=PROOF)
    (finding,) = merge_emit([narrow, wider], FakeStore(), CONFIG, F14)
    assert finding.new_unit == NEW.ref
    same = replace(narrow, scores=Scores(0.5))  # the same pair, with a cosine
    (finding,) = merge_emit([narrow, same], FakeStore(), CONFIG, F14)
    assert finding.scores == Scores(0.5)
