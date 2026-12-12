"""Stage 8: merge and emit (spec stage 8, F1, F9, F12, F14, N3, delivery rule).

Judged pairs become findings in four steps:

1. **Range checks.** A pair whose verdict claims a similar region but has no matched range is
   dropped (N3), except an `intentional` one when the ranges are the judge's (ADR-0024).
   A pair on a `modified` unit is dropped when none of its matched ranges overlaps the
   unit's changed lines on the new side (F1): that duplication was there before the diff
   and is left to the periodic sweep. An `intentional` pair with no range is checked on the
   whole of both units, so on a unit from stage 1 it always passes. `added` units always
   pass this check, and so does a `not_similar` pair, which claims no region: the judge
   dismissed it, so it goes on to the delivery rule and is logged as a `log` finding, not as
   a guardrail drop.
2. **Merging (F9).** Pairs that claim a similar region and share a *target* are merged into
   one finding for the *widest* matched region (see `target_of` and `width`); a proven pair
   (ADR-0017) is preferred over any other.
3. **Scope (ADR-0012).** `same_module` when the module map puts both files in one module,
   else `cross_module`; `public_api` from `public_api`, which reads a module's public
   surface where the map knows it. `pipeline.py` passes the map: the F14 fallback (each
   file's top-level source directory) or one read from the repository. Across
   modules, `dependency` says whether acting needs a dependency the map allows
   (`dependency_of`), and an `extract_shared` lists in `shared_home` where the helper could
   live. The finding's `existing` is the pair's first `Existing` candidate that both sides
   may import (`existing_of`), report-only: it changes no delivery.
4. **Delivery rule** (spec, "Findings and agent loop"): `deliver` when every condition holds,
   `escalate` when only the scope condition fails, else `log`.

Each finding is logged as one outcome event (F12): `delivered`, `escalated` or `logged`, the
last two naming the conditions that failed, with both units' modules, the scope the
fallback would have given, and the finding's `dependency`. A dropped pair is logged as a
`dropped_by_guardrail` event naming the check.
"""

import math
from collections.abc import Sequence
from dataclasses import replace

from toki.model import (
    Change,
    Confidence,
    Config,
    Delivery,
    Dependency,
    Existing,
    Finding,
    Judgement,
    Level,
    LineRange,
    ModuleMap,
    Outcome,
    OutcomeEvent,
    Pair,
    RangeSource,
    Scope,
    StageError,
    Unit,
    Verdict,
    finding_id,
    merge_ranges,
    overlaps_any,
)
from toki.ports import Store

_STAGE = "merge_emit"

# Guardrail names, as the `detail` of a `dropped_by_guardrail` event starts.
RANGES_MISSING = "ranges_missing"
OUTSIDE_CHANGED_LINES = "outside_changed_lines"

# Delivery-rule conditions, as the `detail` of an `escalated` or `logged` event lists them.
VERDICT = "verdict"  # actionable and in Config.enabled_verdicts
EMBEDDING_SCORE = "embedding_score"  # the embedding cosine, unless the pair is proven
ALIGNMENT_SCORE = "alignment_score"  # alignment >= alignment_threshold, enabled and unproven
CONFIDENCE = "confidence"  # judge confidence is high
SCOPE = "scope"  # same_module and no public API change
DEPENDENCY = "dependency"  # the dependency acting needs is not forbidden by the module map

# The most modules a finding's `shared_home` lists.
SHARED_HOME_MAX = 3

_OUTCOMES = {
    Delivery.DELIVER: Outcome.DELIVERED,
    Delivery.ESCALATE: Outcome.ESCALATED,
    Delivery.LOG: Outcome.LOGGED,
}


def merge_emit(
    pairs: Sequence[Pair], store: Store, config: Config, module_map: ModuleMap
) -> tuple[Finding, ...]:
    """The findings for stage 7's pairs, each with its scope, `public_api` and delivery.

    Scope comes from `module_map`; each event's `scope_fallback` from the F14 fallback on
    `config.source_roots`.
    Findings keep the order of the first input pair of their merge group. Every finding, and
    every pair dropped by a range check, is logged through `store` (F12).

    Raises `StageError` when a pair has no judgement or no `ranges_source` (stage 7, or
    stage 6 when alignment is on, has not run on it), or a unit has no fingerprint.
    """
    fallback = ModuleMap.fallback(config.source_roots)
    kept: list[Pair] = []
    for pair in pairs:
        if pair.judgement is None or pair.ranges_source is None:
            raise StageError(_STAGE, f"pair {pair.label} has no judgement or range source")
        failed = check_ranges(pair, pair.judgement)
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
        finding, failed_conditions = _finding(
            fid, best, config, module_map, new_module, match_module
        )
        store.log_event(
            OutcomeEvent(
                finding_id=fid,
                outcome=_OUTCOMES[finding.delivery],
                config_version=config.version,
                detail=f"failed: {', '.join(failed_conditions)}" if failed_conditions else None,
                new_module=new_module,
                match_module=match_module,
                scope_fallback=scope_of(
                    fallback.module_of(best.new.file), fallback.module_of(best.match.file)
                ).value,
                dependency=None if finding.dependency is None else finding.dependency.value,
            )
        )
        findings.append(finding)
    return tuple(findings)


def check_ranges(pair: Pair, judgement: Judgement) -> str | None:
    """The range check a judged pair fails, or `None` when it passes.

    `ranges_missing`: no matched range and an actionable verdict, or an `intentional` one
    whose ranges are alignment's (N3, ADR-0024; stage 6 found no positive alignment).
    `outside_changed_lines`: the new unit
    is `modified` and no range's new side overlaps its `changed_lines` (F1). A range also
    passes when the match unit is from the same diff and its match side holds one of that
    unit's changed lines, so a pair of two diff units passes on the changes of either. An
    `intentional` pair with no range (the judge gave none, as ADR-0024 allows) is checked
    as if its range were the whole of both units, for this check only: it passes whenever
    either unit has a changed line, so on any `modified` unit stage 1 builds (it emits one
    only when it holds a changed line) such a pair always passes.
    A `not_similar` pair claims no similar region, so it always passes (as in `target_of`).
    """
    if not judgement.verdict.claims_region:
        return None
    ranges = pair.matched_ranges
    needs_ranges = judgement.verdict.actionable or (
        judgement.verdict is Verdict.INTENTIONAL and pair.ranges_source is RangeSource.ALIGNMENT
    )
    if needs_ranges and not ranges:
        return RANGES_MISSING
    if pair.new.change is not Change.MODIFIED:
        return None
    # No ranges here: an `intentional` pair, checked on the whole of both units.
    spans = [(r.new, r.match) for r in ranges] or [(pair.new.lines, pair.match.lines)]
    if not any(
        _touches_change(pair.new, new) or _touches_change(pair.match, match) for new, match in spans
    ):
        return OUTSIDE_CHANGED_LINES
    return None


def _touches_change(unit: Unit, matched: LineRange) -> bool:
    """True when `matched` holds one of the unit's changed lines (an added unit: any line)."""
    return unit.change is Change.ADDED or (
        unit.change is Change.MODIFIED and overlaps_any(matched, unit.changed_lines)
    )


def target_of(pair: Pair) -> tuple[str, str] | None:
    """The merge key of a pair (F9), or `None` for a pair that is never merged.

    A unit's *root* is its own id for a function, and its enclosing function's id (`parent`)
    for a sub-block. Two pairs have the same target when their new units have the same root
    and their match units have the same root: a function and its own sub-blocks matching
    one target function or any of its sub-blocks, or two sub-blocks of one function matching
    the same target. `not_similar` pairs claim no similar region, so they are never merged.
    """
    assert pair.judgement is not None
    if not pair.judgement.verdict.claims_region:
        return None
    return _root(pair.new), _root(pair.match)


def width(pair: Pair) -> int:
    """How many lines of the new unit the pair's matched ranges cover (overlaps counted once).

    The widest pair of a merge group gives the finding: its units, ranges, scores, proof,
    company and judgement, except that a proven pair (ADR-0017) comes before any unproven
    one. Ties go to a function over a sub-block, then to the longer new unit, then to the
    higher embedding cosine (a pair with none last), then to the smaller new and match ids,
    so the choice is deterministic.
    """
    return sum(len(r) for r in merge_ranges(r.new for r in pair.matched_ranges))


def public_api(
    verdict: Verdict, new: Unit, match: Unit, module_map: ModuleMap, same_module: bool
) -> bool:
    """True when acting on the verdict would add, remove or re-sign a public symbol.

    Under the F14 fallback, exported means public (`Unit.exported`, set on functions; a
    sub-block is never exported itself). Per verdict:

    - `reuse_existing` replaces the new unit with a call to the match. Public when the new
      unit is an exported function (it goes away), or when the match lives in another file
      and is not an exported function (it must be exported to be called; a sub-block must
      first be extracted into a function, then exported).
    - `extract_shared` moves both copies to a new helper; both units keep their signatures
      and call it. Public when the units are in different files: the helper must then be
      exported to reach both.
    - `consolidate_cluster` edits a group this finding does not list: always public.
    - `intentional` and `not_similar` change nothing: never public.

    Where `module_map` knows a unit's module surface (`ModuleMap.is_public` not None;
    design 2.5 in `docs/records/2026/2026-11-27-module-map/design.md`), `reuse_existing`
    reads it instead: removing the new unit is public only when it is in its module's
    surface; a match that needs an export is public only across modules (`same_module`
    false: the map puts the two files in different modules) and when it is not in its
    module's surface (inside one module a file export is enough).
    """
    if verdict is Verdict.REUSE_EXISTING:
        new_public = module_map.is_public(new)
        match_public = module_map.is_public(match)
        removes_export = (
            new_public if new_public is not None else new.level is Level.FUNCTION and new.exported
        )
        needs_export = (
            not same_module and not match_public
            if match_public is not None
            else not (new.file == match.file or (match.level is Level.FUNCTION and match.exported))
        )
        return removes_export or needs_export
    if verdict is Verdict.EXTRACT_SHARED:
        return new.file != match.file
    return verdict is Verdict.CONSOLIDATE_CLUSTER


def scope_of(new_module: str, match_module: str) -> Scope:
    """`same_module` when the map put both units' files in one module, else `cross_module`."""
    return Scope.SAME_MODULE if new_module == match_module else Scope.CROSS_MODULE


def dependency_of(
    verdict: Verdict, new_module: str, match_module: str, module_map: ModuleMap
) -> tuple[Dependency | None, tuple[str, ...]]:
    """The dependency acting on the verdict needs, and the finding's `shared_home`.

    `None` and no home when both units are in one module, or the verdict changes no
    dependency. Per verdict (design 2.5 in
    `docs/records/2026/2026-11-27-module-map/design.md`):

    - `reuse_existing`: the new unit's module calls the match's, so
      `module_map.dependency(new, match)`.
    - `extract_shared`: `allowed` when some module is open to both (`open_to_both`), and
      those modules, sorted, at most `SHARED_HOME_MAX`, are the `shared_home`; `forbidden`
      when both modules are strict and none is open to both; else `unknown`.
    - `consolidate_cluster`, `intentional`, `not_similar`: `None`.
    """
    if new_module == match_module:
        return None, ()
    if verdict is Verdict.REUSE_EXISTING:
        return module_map.dependency(new_module, match_module), ()
    if verdict is Verdict.EXTRACT_SHARED:
        homes = module_map.open_to_both(new_module, match_module)
        if homes:
            return Dependency.ALLOWED, homes[:SHARED_HOME_MAX]
        if module_map.is_strict(new_module) and module_map.is_strict(match_module):
            return Dependency.FORBIDDEN, ()
        return Dependency.UNKNOWN, ()
    return None, ()


def existing_of(
    candidates: Sequence[Existing] | None,
    new_module: str,
    match_module: str,
    module_map: ModuleMap,
) -> Existing | None:
    """The first of a pair's `Existing` candidates that both sides may import, with
    `importable` set (the abstractions design, 2.2's point 2), or `None` when none is left
    or none was searched for (`candidates` `None`).

    For the candidate's module `m` (`module_map.module_of`, so `dir:` under the fallback, as
    the sides' modules are spelled) and each side's module `s`: `allowed` when
    `module_map.dependency(s, m)` is `allowed` from both sides (it is when `m` is `s`); a
    candidate either side is `forbidden` to depend on is dropped; otherwise `unknown`.
    """
    for candidate in candidates or ():
        m = module_map.module_of(candidate.unit.file)
        found = {module_map.dependency(s, m) for s in (new_module, match_module)}
        if Dependency.FORBIDDEN in found:
            continue
        importable = Dependency.ALLOWED if found == {Dependency.ALLOWED} else Dependency.UNKNOWN
        return replace(candidate, importable=importable)
    return None


def failed_delivery_conditions(finding: Finding, config: Config) -> tuple[str, ...]:
    """The delivery-rule conditions a finding fails, in the spec's order; empty to deliver.

    The rule: the verdict is actionable and in `Config.enabled_verdicts`; the embedding
    cosine is at least `embedding_threshold`; with alignment enabled, the alignment score is
    at least `alignment_threshold` (a missing score fails); confidence is `high`; scope is
    `same_module` and `public_api` is false; the dependency acting needs is not `forbidden`
    (ADR-0012). A proven finding meets both score conditions by its proof, whatever its
    scores (ADR-0017, decision 9): it may have no cosine, and stage 6 does not align it.
    """
    failed: list[str] = []
    scores, proven = finding.scores, finding.proof is not None
    # Config guarantees enabled_verdicts holds only actionable verdicts.
    if finding.verdict not in config.enabled_verdicts:
        failed.append(VERDICT)
    if not proven and (
        scores.embedding_cosine is None or scores.embedding_cosine < config.embedding_threshold
    ):
        failed.append(EMBEDDING_SCORE)
    if (
        config.alignment_enabled
        and not proven
        and (scores.alignment is None or scores.alignment < config.alignment_threshold)
    ):
        failed.append(ALIGNMENT_SCORE)
    if finding.confidence is not Confidence.HIGH:
        failed.append(CONFIDENCE)
    if finding.scope is not Scope.SAME_MODULE or finding.public_api:
        failed.append(SCOPE)
    if finding.dependency is Dependency.FORBIDDEN:
        failed.append(DEPENDENCY)
    return tuple(failed)


def delivery_of(failed: Sequence[str]) -> Delivery:
    """`deliver` when nothing failed, `escalate` when only the scope condition did, else `log`.

    A cross-module finding that also fails `dependency` is logged, not escalated.
    """
    if not failed:
        return Delivery.DELIVER
    if list(failed) == [SCOPE]:
        return Delivery.ESCALATE
    return Delivery.LOG


def _root(unit: Unit) -> str:
    if unit.level is Level.BLOCK and unit.parent is not None:
        return unit.parent
    return unit.id


def _groups(judged: list[Pair]) -> list[list[Pair]]:
    groups: list[list[Pair]] = []
    by_target: dict[tuple[str, str], list[Pair]] = {}
    for p in judged:
        key = target_of(p)
        if key is None:
            groups.append([p])
        elif key in by_target:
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


def _finding(
    fid: str, p: Pair, config: Config, module_map: ModuleMap, new_module: str, match_module: str
) -> tuple[Finding, tuple[str, ...]]:
    """The finding for the widest pair of a group, and the delivery conditions it fails."""
    judgement, source = p.judgement, p.ranges_source
    assert judgement is not None and source is not None  # checked by merge_emit
    verdict = judgement.verdict
    scope = scope_of(new_module, match_module)
    dependency, shared_home = dependency_of(verdict, new_module, match_module, module_map)
    draft = Finding(
        finding_id=fid,
        new_unit=p.new.ref,
        match_unit=p.match.ref,
        matched_ranges=p.matched_ranges,
        matched_ranges_source=source,
        scores=p.scores,
        verdict=verdict,
        confidence=judgement.confidence,
        proposed_change=judgement.proposed_change,
        reasoning=judgement.reasoning,
        scope=scope,
        public_api=public_api(verdict, p.new, p.match, module_map, scope is Scope.SAME_MODULE),
        delivery=Delivery.LOG,
        config_version=config.version,
        dependency=dependency,
        shared_home=shared_home,
        proof=p.proof,
        company=p.company,
        existing=existing_of(p.existing, new_module, match_module, module_map),
    )
    failed = failed_delivery_conditions(draft, config)
    return replace(draft, delivery=delivery_of(failed)), failed
