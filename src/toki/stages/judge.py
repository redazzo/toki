"""Stage 7: the LLM judge (spec stage 7, F6, F7, N3, N4).

Each pair without a cached verdict goes to the `Judge` port, which classifies it into one of
`JUDGE_VERDICTS` (never `consolidate_cluster`, which is reserved; ADR-0026). With alignment
off, the judge also supplies the matched line ranges, and they must lie within both units: a
pair whose ranges fall outside either unit, or that has none when its verdict is
actionable, is dropped and logged with the guardrail that failed (N3, ADR-0024). With
alignment on, stage 6's ranges stay and the judge's are ignored. A proven pair (ADR-0017)
keeps its proof's ranges either way: the judge is not asked for any.

New judgements go into the verdict cache under `Config.verdict_cache_version` (N4), keyed by
`Config.verdict_key`: both units' exact code and places in `new`, `match` order (and under a
prompt that marks changes, the new unit's marked lines), so a cached
verdict's direction, places and line layout fit the pair it is reused for. Their ranges are
cached relative to each unit's first line, so they still point at the right lines after the
units move within their files; line numbers quoted in its text do not move. A judgement a
guardrail drops is cached too, so the same pair is not paid for again. Bad
ranges cannot be made relative: they are replaced by the name of the guardrail they failed
(`Judgement.failed_guardrail`), and on reuse the pair is dropped for it again.
Cached verdicts are checked against the same guardrails as fresh ones.
"""

from collections.abc import Sequence
from dataclasses import replace

from toki.model import (
    JUDGE_VERDICTS,
    Config,
    Judgement,
    JudgeRefusedError,
    LineRange,
    MatchedRange,
    Outcome,
    OutcomeEvent,
    Pair,
    RangeSource,
    StageError,
    Unit,
)
from toki.ports import Judge, Store

_STAGE = "judge"

# Guardrail names, as the `detail` of a `dropped_by_guardrail` event starts.
RANGES_MISSING = "judge_ranges_missing"
RANGE_OUTSIDE_NEW = "judge_range_outside_new"
RANGE_OUTSIDE_MATCH = "judge_range_outside_match"
JUDGE_REFUSED = "judge_refused"


def judge(pairs: Sequence[Pair], judge: Judge, store: Store, config: Config) -> tuple[Pair, ...]:
    """The judged pairs that go on to stage 8, in order, each with its `Judgement`.

    A pair with a cached verdict (attached by stage 5) is not sent to the judge. With
    `Config.alignment_enabled` false, the pair's `matched_ranges` come from the judgement
    (`ranges_source = judge`), except for a proven pair, which keeps the proof's and is not
    asked for ranges (ADR-0017); a pair is dropped when a range lies outside its unit, or when
    there are no ranges and the verdict is actionable; a fresh judgement dropped this
    way is still cached, with the guardrail in place of its ranges. A pair the judge's service
    declines (`JudgeRefusedError`) is dropped too, and not cached. Each drop is logged as a
    `dropped_by_guardrail` event with the pair fingerprint as its `finding_id` and
    `"<guardrail>: <new id> ~ <match id>"` as its `detail`.

    Raises `StageError` when the prompt versions differ (`check_prompt_version`) or a unit
    has no fingerprint. Any other judge error propagates (the pipeline fails open, N6).
    """
    check_prompt_version(judge, config)
    kept: list[Pair] = []
    for pair in pairs:
        key = pair.key(_STAGE)
        want_ranges = not config.alignment_enabled and not pair.ranges_fixed
        if pair.cached and pair.judgement is not None:
            judgement = _from_cache(pair.judgement, pair)
            fresh = False
        else:
            try:
                judgement = judge.classify(pair, JUDGE_VERDICTS, want_ranges)
            except JudgeRefusedError as refused:
                _log_drop(store, config, key, pair, f"{JUDGE_REFUSED} ({refused})")
                continue
            fresh = True
        if judgement.verdict not in JUDGE_VERDICTS:
            raise StageError(_STAGE, f"judge answered {judgement.verdict.value}, not allowed")
        failed = check_ranges(judgement, pair.new, pair.match) if want_ranges else None
        if not want_ranges:
            judgement = replace(judgement, matched_ranges=(), failed_guardrail=None)
        if fresh:
            entry = judgement
            if failed is None:
                entry = _to_cache(judgement, pair)
            elif judgement.matched_ranges:  # they do not fit; keep why, not the ranges
                entry = replace(judgement, matched_ranges=(), failed_guardrail=failed)
            store.put_verdict(config.verdict_key(pair), config.verdict_cache_version, entry)
        if failed is not None:
            _log_drop(store, config, key, pair, failed)
            continue
        if want_ranges:
            pair = replace(
                pair, matched_ranges=judgement.matched_ranges, ranges_source=RangeSource.JUDGE
            )
        kept.append(replace(pair, judgement=judgement))
    return tuple(kept)


def check_prompt_version(judge: Judge, config: Config) -> None:
    """Raises `StageError` when `judge.prompt_version` differs from `Config.prompt_version`:
    verdicts would be cached under a prompt that did not give them."""
    if judge.prompt_version != config.prompt_version:
        raise StageError(
            _STAGE,
            f"judge prompt {judge.prompt_version!r} differs from Config.prompt_version "
            f"{config.prompt_version!r}",
        )


def check_ranges(judgement: Judgement, new: Unit, match: Unit) -> str | None:
    """The guardrail a judge-supplied judgement fails (N3), or `None` when it passes.

    A judgement whose bad ranges were already removed fails the guardrail it carries. Every
    range must lie within its unit's lines. A judgement with no ranges passes unless its
    verdict is actionable: nothing is changed for the others, so the judge's reasoning is
    enough (ADR-0024).
    """
    if judgement.failed_guardrail is not None:
        return judgement.failed_guardrail
    if not judgement.matched_ranges:
        return RANGES_MISSING if judgement.verdict.actionable else None
    for r in judgement.matched_ranges:
        if not new.lines.contains(r.new):
            return RANGE_OUTSIDE_NEW
        if not match.lines.contains(r.match):
            return RANGE_OUTSIDE_MATCH
    return None


def _to_cache(judgement: Judgement, pair: Pair) -> Judgement:
    """Ranges relative to each unit's first line (1-based)."""
    ranges = _shift(judgement.matched_ranges, 1 - pair.new.lines.start, 1 - pair.match.lines.start)
    return replace(judgement, matched_ranges=ranges)


def _from_cache(cached: Judgement, pair: Pair) -> Judgement:
    """The inverse of `_to_cache` for this pair's units."""
    ranges = _shift(cached.matched_ranges, pair.new.lines.start - 1, pair.match.lines.start - 1)
    return replace(cached, matched_ranges=ranges)


def _shift(
    ranges: tuple[MatchedRange, ...], new_by: int, match_by: int
) -> tuple[MatchedRange, ...]:
    return tuple(
        MatchedRange(
            LineRange(r.new.start + new_by, r.new.end + new_by),
            LineRange(r.match.start + match_by, r.match.end + match_by),
        )
        for r in ranges
    )


def _log_drop(store: Store, config: Config, key: str, pair: Pair, guardrail: str) -> None:
    store.log_event(
        OutcomeEvent.for_pair(
            key, Outcome.DROPPED_BY_GUARDRAIL, config.version, pair.label, guardrail
        )
    )
