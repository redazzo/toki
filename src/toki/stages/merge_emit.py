"""Stage 8: merge and emit (spec stage 8, F1, F9, F12, F14, N3; ADR-0035).

Pairs become findings, facts only (ADR-0035, decision 2), in three steps:

1. **Ranges.** A pair with no ranges of its own (alignment off, not proven) gets both units'
   whole ranges (`with_ranges`; ADR-0035, decision 3). A pair stage 6 aligned to no region is
   dropped (`ranges_missing`, N3). A pair on a `modified` unit is dropped when none of its
   ranges touches a changed line (F1): that duplication was there before the diff and is
   left to the periodic sweep. Stage 1 emits a `modified` unit only when it holds a changed
   line, so a pair with whole-unit ranges always passes; only a proven or aligned pair can
   fail. `added` units always pass.
2. **Merging (F9).** Pairs that share a *target* are merged into one finding for the *widest*
   matched region (see `target_of` and `width`); a proven pair (ADR-0036) is preferred over
   any other.
3. **Facts.** Every line number in the finding is the checked tree's: an indexed unit's,
   which are the base commit's, are moved through the diff's files (`_in_head`). The finding
   gets each unit's place in the base commit (`Unit.base_place`), the
   embedding model behind its cosine, and its `existing`: the
   pair's first `Existing` candidate that both sides may import (`existing_of`), report-only.
   `pipeline.py` passes the module map: the F14 fallback (each file's top-level source
   directory) or one read from the repository.

Every finding goes to the caller, which decides it (ADR-0035, decision 4), so each is logged
as one `delivered` outcome event (F12), with both units' modules. A dropped pair is logged as
a `dropped_by_guardrail` event naming the check.
"""

import math
from collections.abc import Sequence
from dataclasses import replace

from toki.model import (
    Change,
    Config,
    Dependency,
    Existing,
    FileDiff,
    Finding,
    Level,
    LineRange,
    MatchedRange,
    ModuleMap,
    Outcome,
    OutcomeEvent,
    Pair,
    RangeSource,
    ToHead,
    Unit,
    finding_id,
    merge_ranges,
    overlaps_any,
)
from toki.ports import Store

_STAGE = "merge_emit"

# Guardrail names, as the `detail` of a `dropped_by_guardrail` event starts.
RANGES_MISSING = "ranges_missing"
OUTSIDE_CHANGED_LINES = "outside_changed_lines"


def merge_emit(
    pairs: Sequence[Pair],
    store: Store,
    config: Config,
    module_map: ModuleMap,
    diffs: Sequence[FileDiff] = (),
) -> tuple[Finding, ...]:
    """The findings for the pairs that reach stage 8.

    Findings keep the order of the first input pair of their merge group. Every finding, and
    every pair dropped by a range check, is logged through `store` (F12). `module_map` gives
    each event's modules and decides which `Existing` candidate both sides may import;
    `diffs`, stage 1's (`DiffUnits.diffs`), move indexed units' lines to the checked tree.

    Raises `StageError` when a unit has no fingerprint.
    """
    kept: list[Pair] = []
    for pair in map(with_ranges, pairs):
        failed = check_ranges(pair)
        if failed is not None:
            store.log_event(
                OutcomeEvent.for_pair(
                    finding_id(pair, _STAGE),
                    Outcome.DROPPED_BY_GUARDRAIL,
                    config.version,
                    pair.label,
                    failed,
                )
            )
            continue
        kept.append(pair)

    to_head = ToHead.of(diffs)
    findings: list[Finding] = []
    seen: dict[str, int] = {}
    for group in _groups(kept):
        best = _best(group)
        fid = finding_id(best, _STAGE)
        seen[fid] = seen.get(fid, 0) + 1
        if seen[fid] > 1:  # same locations and code twice in one diff: keep ids unique
            fid = f"{fid}-{seen[fid]}"
        new_module = module_map.module_of(best.new.file)
        match_module = module_map.module_of(best.match.file)
        store.log_event(
            OutcomeEvent(
                finding_id=fid,
                outcome=Outcome.DELIVERED,
                config_version=config.version,
                new_module=new_module,
                match_module=match_module,
            )
        )
        finding = _finding(fid, best, config, module_map, new_module, match_module)
        findings.append(_in_head(finding, best.match.change is None, to_head))
    return tuple(findings)


def with_ranges(pair: Pair) -> Pair:
    """The pair with both units' whole ranges (`ranges_source` `units`) when it has no
    ranges of its own: neither aligned nor proven (ADR-0035, decision 3)."""
    if pair.ranges_source is not None:
        return pair
    return replace(
        pair,
        matched_ranges=(MatchedRange(pair.new.lines, pair.match.lines),),
        ranges_source=RangeSource.UNITS,
    )


def check_ranges(pair: Pair) -> str | None:
    """The range check a pair (after `with_ranges`) fails, or `None` when it passes.

    `ranges_missing`: no matched range (stage 6 found no positive alignment; N3).
    `outside_changed_lines`: the new unit is `modified` and no range's new side holds one of
    its `changed_lines` (F1). A range also passes when the match unit is from the same diff
    and its match side holds one of that unit's changed lines, so a pair of two diff units
    passes on the changes of either. Whole-unit ranges on any `modified` unit stage 1 builds
    (it emits one only when it holds a changed line) always pass.
    """
    if not pair.matched_ranges:
        return RANGES_MISSING
    if pair.new.change is not Change.MODIFIED:
        return None
    if not any(
        _touches_change(pair.new, r.new) or _touches_change(pair.match, r.match)
        for r in pair.matched_ranges
    ):
        return OUTSIDE_CHANGED_LINES
    return None


def _touches_change(unit: Unit, matched: LineRange) -> bool:
    """True when `matched` holds one of the unit's changed lines (an added unit: any line)."""
    return unit.change is Change.ADDED or (
        unit.change is Change.MODIFIED and overlaps_any(matched, unit.changed_lines)
    )


def target_of(pair: Pair) -> tuple[str, str]:
    """The merge key of a pair (F9).

    A unit's *root* is its own id for a function, and its enclosing function's id (`parent`)
    for a sub-block. Two pairs have the same target when their new units have the same root
    and their match units have the same root: a function and its own sub-blocks matching
    one target function or any of its sub-blocks, or two sub-blocks of one function matching
    the same target.
    """
    return _root(pair.new), _root(pair.match)


def width(pair: Pair) -> int:
    """How many lines of the new unit the pair's matched ranges cover (overlaps counted once).

    The widest pair of a merge group gives the finding: its units, ranges, scores, proof and
    company, except that a proven pair (ADR-0036) comes before any unproven
    one. Ties go to a function over a sub-block, then to the longer new unit, then to the
    higher embedding cosine (a pair with none last), then to the smaller new and match ids,
    so the choice is deterministic.
    """
    return sum(len(r) for r in merge_ranges(r.new for r in pair.matched_ranges))


def existing_of(
    candidates: Sequence[Existing] | None,
    new_module: str,
    match_module: str,
    module_map: ModuleMap,
) -> Existing | None:
    """The first of a pair's `Existing` candidates that both sides may import, with
    `importable` set (the abstractions design, 2.2's point 2), or `None` when none is left
    or none was searched for (`candidates` `None`).

    The candidate's module `m` (`module_map.module_of`, so `dir:` under the fallback, as the
    sides' modules are spelled) is judged by `ModuleMap.importable(m, (new_module,
    match_module))`; a `forbidden` candidate is skipped.
    """
    for candidate in candidates or ():
        m = module_map.module_of(candidate.unit.file)
        importable = module_map.importable(m, (new_module, match_module))
        if importable is Dependency.FORBIDDEN:
            continue
        return replace(candidate, importable=importable)
    return None


def _root(unit: Unit) -> str:
    if unit.level is Level.BLOCK and unit.parent is not None:
        return unit.parent
    return unit.id


def _groups(pairs: list[Pair]) -> list[list[Pair]]:
    groups: list[list[Pair]] = []
    by_target: dict[tuple[str, str], list[Pair]] = {}
    for p in pairs:
        key = target_of(p)
        if key in by_target:
            by_target[key].append(p)
        else:
            by_target[key] = [p]
            groups.append(by_target[key])
    return groups


def _best(group: list[Pair]) -> Pair:
    """The pair that gives a merge group's finding: proven first, then the widest, with
    `width`'s tie-breaks."""

    def key(p: Pair) -> tuple[bool, int, int, int, float, str, str]:
        cosine = p.scores.embedding_cosine
        return (
            p.proof is None,
            -width(p),
            0 if p.new.level is Level.FUNCTION else 1,
            -len(p.new.lines),
            math.inf if cosine is None else -cosine,  # a missing cosine last
            p.new.id,
            p.match.id,
        )

    return min(group, key=key)


def _in_head(f: Finding, indexed: bool, to_head: ToHead) -> Finding:
    """`f` with every indexed unit's lines in the checked tree: the match's when `indexed`
    (with the match side of its ranges, its proof's region and its company's run), and its
    company's members not in the diff and its `existing`, which are always indexed. Base
    places are kept; the id and the event were made before, from the base's lines."""
    match, match_to = f.match_unit, to_head if indexed else ToHead({})

    def moved(r: MatchedRange) -> MatchedRange:
        return replace(r, match=match_to.lines(match.file, r.match))

    company = f.company
    if company is not None:
        members = tuple(
            m if m.in_diff else replace(m, unit=to_head.ref(m.unit)) for m in company.members
        )
        run = None if company.run is None else moved(company.run)
        company = replace(company, members=members, run=run)
    existing = f.existing
    if existing is not None:
        existing = replace(existing, unit=to_head.ref(existing.unit))
    proof = f.proof
    if proof is not None:
        proof = replace(proof, region=moved(proof.region))
    return replace(
        f,
        match_unit=match_to.ref(match),
        matched_ranges=tuple(map(moved, f.matched_ranges)),
        proof=proof,
        company=company,
        existing=existing,
    )


def _finding(
    fid: str, p: Pair, config: Config, module_map: ModuleMap, new_module: str, match_module: str
) -> Finding:
    """The finding for the widest pair of a group."""
    return Finding(
        finding_id=fid,
        new_unit=p.new.ref,
        match_unit=p.match.ref,
        new_base=p.new.base_place,
        match_base=p.match.base_place,
        matched_ranges=p.matched_ranges,
        scores=p.scores,
        embedding_model=None if p.scores.embedding_cosine is None else config.embedding_model,
        proof=p.proof,
        company=p.company,
        existing=existing_of(p.existing, new_module, match_module, module_map),
    )
