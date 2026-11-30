"""Candidate pairs, the judge's verdict, and findings (stages 4-8, F7-F9)."""

from dataclasses import dataclass
from enum import StrEnum
from typing import Any

from yotadiff.model.fingerprint import location_id, pair_fingerprint, verdict_key
from yotadiff.model.modules import Dependency
from yotadiff.model.ranges import LineRange
from yotadiff.model.units import Unit, UnitRef, fingerprint_of, location_of


class Verdict(StrEnum):
    """The fixed verdict set (spec, "Findings and agent loop")."""

    REUSE_EXISTING = "reuse_existing"
    EXTRACT_SHARED = "extract_shared"
    CONSOLIDATE_CLUSTER = "consolidate_cluster"
    INTENTIONAL = "intentional"
    NOT_SIMILAR = "not_similar"

    @property
    def actionable(self) -> bool:
        return self in ACTIONABLE_VERDICTS

    @property
    def claims_region(self) -> bool:
        """Whether the verdict claims a similar region: every verdict but `not_similar`.
        Stage 8 range-checks and merges only pairs that do."""
        return self is not Verdict.NOT_SIMILAR


ACTIONABLE_VERDICTS = frozenset(
    {Verdict.REUSE_EXISTING, Verdict.EXTRACT_SHARED, Verdict.CONSOLIDATE_CLUSTER}
)

# Before phase 4 there is no cluster data, so the judge may not answer consolidate_cluster.
JUDGE_VERDICTS = frozenset(Verdict) - {Verdict.CONSOLIDATE_CLUSTER}


class Confidence(StrEnum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"


class RangeSource(StrEnum):
    """Who supplied the matched ranges (N3)."""

    ALIGNMENT = "alignment"
    JUDGE = "judge"


class Scope(StrEnum):
    """Computed from the module map or its fallback (F14), never by the judge."""

    SAME_MODULE = "same_module"
    CROSS_MODULE = "cross_module"


class Delivery(StrEnum):
    """What the delivery rule decided for a finding."""

    DELIVER = "deliver"  # passes every condition: goes to the agent
    ESCALATE = "escalate"  # fails only the scope condition: goes to a human
    LOG = "log"  # anything else: logged only


@dataclass(frozen=True, slots=True)
class Hit:
    """One search result from the vector index: an index unit id and its similarity."""

    unit_id: str
    score: float


@dataclass(frozen=True, slots=True)
class MatchedRange:
    """A region of the new unit that matches a region of the match unit."""

    new: LineRange
    match: LineRange

    def to_dict(self) -> dict[str, list[int]]:
        return {"new": self.new.to_list(), "match": self.match.to_list()}

    @classmethod
    def from_dict(cls, d: dict[str, list[int]]) -> "MatchedRange":
        return cls(LineRange(*d["new"]), LineRange(*d["match"]))


@dataclass(frozen=True, slots=True)
class Scores:
    embedding_cosine: float
    alignment: float | None = None  # None when alignment is off or has not run
    window: float | None = None  # the best statement-window cosine (ADR-0008); None without a hit

    def to_dict(self) -> dict[str, float | None]:
        """The JSON form. `window` is a key only when there is a window score."""
        window = {} if self.window is None else {"window": self.window}
        return {"embedding_cosine": self.embedding_cosine, **window, "alignment": self.alignment}


# The guardrail a `Judge` adapter reports when the model gave a range that cannot exist.
RANGE_IMPOSSIBLE = "judge_range_impossible"


@dataclass(frozen=True, slots=True)
class Judgement:
    """The judge's answer for one pair, as the `Judge` port returns it and the cache stores it.

    `matched_ranges` is filled only when alignment is off (F6). `failed_guardrail` names the
    range guardrail that failed when ranges the judge gave were removed for it, so a
    judgement whose ranges were bad is not mistaken for one that had none.
    """

    verdict: Verdict
    confidence: Confidence
    proposed_change: str
    reasoning: str
    matched_ranges: tuple[MatchedRange, ...] = ()
    failed_guardrail: str | None = None

    def to_dict(self) -> dict[str, object]:
        """The JSON form: enum values, ranges as `{"new": [s, e], "match": [s, e]}`.

        `failed_guardrail` is a key only when there is one.
        """
        guardrail = self.failed_guardrail
        failed = {} if guardrail is None else {"failed_guardrail": guardrail}
        return {
            "verdict": self.verdict.value,
            "confidence": self.confidence.value,
            "proposed_change": self.proposed_change,
            "reasoning": self.reasoning,
            "matched_ranges": [r.to_dict() for r in self.matched_ranges],
            **failed,
        }

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "Judgement":
        """The inverse of `to_dict`."""
        return cls(
            verdict=Verdict(d["verdict"]),
            confidence=Confidence(d["confidence"]),
            proposed_change=d["proposed_change"],
            reasoning=d["reasoning"],
            matched_ranges=tuple(MatchedRange.from_dict(r) for r in d["matched_ranges"]),
            failed_guardrail=d.get("failed_guardrail"),
        )


@dataclass(frozen=True, slots=True)
class Pair:
    """A new unit and a candidate match, enriched stage by stage with `dataclasses.replace`.

    `search` sets the units and the cosine, `search_windows` the window score; `suppress` may
    attach a cached judgement; `align` sets the alignment score and ranges; `judge` sets the
    judgement, and the ranges when alignment is off.
    """

    new: Unit
    match: Unit
    scores: Scores
    matched_ranges: tuple[MatchedRange, ...] = ()
    ranges_source: RangeSource | None = None
    judgement: Judgement | None = None
    cached: bool = False  # the judgement came from the verdict cache

    @property
    def label(self) -> str:
        """`"<new id> ~ <match id>"`, as events and errors name the pair."""
        return f"{self.new.id} ~ {self.match.id}"

    def fingerprints(self, stage: str) -> tuple[str, str]:
        """The new and match units' code fingerprints.

        Raises `StageError` for `stage` when either unit has none (`prepare` has not run).
        """
        return fingerprint_of(self.new, stage), fingerprint_of(self.match, stage)

    def key(self, stage: str) -> str:
        """The pair fingerprint, the same in either order: the key of the suppression list
        (F10) and the pair's id in events. Raises like `fingerprints`."""
        return pair_fingerprint(*self.fingerprints(stage))

    @property
    def verdict_key(self) -> str:
        """The verdict-cache key: both units' exact code, in this pair's direction (N4)."""
        return verdict_key(self.new.code, self.match.code)


@dataclass(frozen=True, slots=True)
class Finding:
    """One finding, as written to the findings JSON (F8, N3)."""

    finding_id: str
    new_unit: UnitRef
    match_unit: UnitRef
    matched_ranges: tuple[MatchedRange, ...]
    matched_ranges_source: RangeSource
    scores: Scores
    verdict: Verdict
    confidence: Confidence
    proposed_change: str
    reasoning: str
    scope: Scope
    public_api: bool  # the change would touch an exported symbol
    delivery: Delivery
    config_version: str
    # Whether acting needs a dependency the module map allows; None when same_module or the
    # verdict needs none (ADR-0012)
    dependency: Dependency | None = None
    # extract_shared with dependency allowed: modules both may depend on (sorted, at most 3)
    shared_home: tuple[str, ...] = ()

    def to_dict(self) -> dict[str, object]:
        return {
            "finding_id": self.finding_id,
            "new_unit": self.new_unit.to_dict(),
            "match_unit": self.match_unit.to_dict(),
            "matched_ranges": [r.to_dict() for r in self.matched_ranges],
            "matched_ranges_source": self.matched_ranges_source.value,
            "scores": self.scores.to_dict(),
            "verdict": self.verdict.value,
            "confidence": self.confidence.value,
            "proposed_change": self.proposed_change,
            "reasoning": self.reasoning,
            "scope": self.scope.value,
            "public_api": self.public_api,
            "dependency": None if self.dependency is None else self.dependency.value,
            "shared_home": list(self.shared_home),
            "delivery": self.delivery.value,
            "config_version": self.config_version,
        }


def finding_id(pair: Pair, stage: str) -> str:
    """`f-` and 16 hex digits over both units' locations and fingerprints (`location_id`).

    Raises `StageError` for `stage` when either unit has no fingerprint.
    """
    return location_id("f-", [location_of(u, stage) for u in (pair.new, pair.match)])
