"""Candidate pairs, the judge's verdict, and findings (stages 4-8, F7-F9)."""

from dataclasses import dataclass, replace
from enum import StrEnum
from typing import Any

from toki.model.fingerprint import (
    location_id,
    pair_fingerprint,
    placeless_verdict_key,
    verdict_key,
)
from toki.model.modules import Dependency
from toki.model.ranges import LineRange
from toki.model.units import Unit, UnitRef, fingerprint_of, location_of, place_of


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
    PROOF = "proof"  # a proven pair's equal runs (ADR-0017)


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

    def reversed(self) -> "MatchedRange":
        """The same region with the new and match sides swapped."""
        return MatchedRange(self.match, self.new)

    def to_dict(self) -> dict[str, list[int]]:
        return {"new": self.new.to_list(), "match": self.match.to_list()}

    @classmethod
    def from_dict(cls, d: dict[str, list[int]]) -> "MatchedRange":
        return cls(LineRange(*d["new"]), LineRange(*d["match"]))


class ProofForm(StrEnum):
    """How a proven pair's equal runs compare (ADR-0017, decision 4): token for token, or
    only after identifiers and literals are abstracted."""

    VERBATIM = "verbatim"
    RENAMED = "renamed"


@dataclass(frozen=True, slots=True)
class Proof:
    """Why a hash pair exists: equal statement-run hashes (ADR-0017, the spec's "Proven copy").

    The proof names one region, what the judge is told (the spec's "Telling the judge the
    proof"): the pair's largest run with every equal run between the two units at the same
    line offset. `region` spans them on each side, first start line to last end line; `form`
    is `verbatim` only when every one of them is; `differs` holds the identifier and literal
    token texts that differ across them, in order, each pair once, as (new, match). `bucket`
    is the number of functions, other than the new unit's, whose runs share the hash the pair
    was taken from (the largest such bucket when equal runs merged).
    """

    form: ProofForm
    bucket: int
    region: MatchedRange
    differs: tuple[tuple[str, str], ...] = ()

    def reversed(self) -> "Proof":
        """The same proof with the new and match sides swapped."""
        return replace(
            self, region=self.region.reversed(), differs=tuple((b, a) for a, b in self.differs)
        )

    def to_dict(self) -> dict[str, object]:
        """The JSON form: `{"form": "verbatim" | "renamed", "bucket": n}`."""
        return {"form": self.form.value, "bucket": self.bucket}


@dataclass(frozen=True, slots=True)
class Scores:
    """A pair's scores. `embedding_cosine` is `None` for a proven pair with a hash-only unit,
    which has no vector (ADR-0017, decision 9; D7)."""

    embedding_cosine: float | None
    alignment: float | None = None  # None when alignment is off or has not run

    @property
    def cosine(self) -> float:
        """`embedding_cosine` for a pair known to have one: every pair search found by cosine,
        and so every sweep pair. Raises `ValueError` when it is `None`."""
        if self.embedding_cosine is None:
            raise ValueError("this pair has no embedding cosine (a hash-only unit)")
        return self.embedding_cosine

    def to_dict(self) -> dict[str, float | None]:
        """The JSON form."""
        return {"embedding_cosine": self.embedding_cosine, "alignment": self.alignment}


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

    `search` sets the units and the cosine, and for a proven pair its `proof` and the equal
    runs' lines as its ranges (`ranges_source` `proof`); `suppress` may attach a cached
    judgement; `align` sets the alignment score and ranges; `judge` sets the judgement, and
    the ranges when alignment is off.
    """

    new: Unit
    match: Unit
    scores: Scores
    matched_ranges: tuple[MatchedRange, ...] = ()
    ranges_source: RangeSource | None = None
    judgement: Judgement | None = None
    cached: bool = False  # the judgement came from the verdict cache
    proof: Proof | None = None  # set by `search` for a proven pair (ADR-0017)

    @property
    def ranges_fixed(self) -> bool:
        """Whether the pair's ranges are a proof's (`ranges_source` `proof`), which neither
        alignment nor the judge replaces (ADR-0017, decision 9)."""
        return self.ranges_source is RangeSource.PROOF

    @property
    def label(self) -> str:
        """`"<new id> ~ <match id>"`, as events and errors name the pair."""
        return f"{self.new.id} ~ {self.match.id}"

    def fingerprints(self, stage: str) -> tuple[str, str]:
        """The new and match units' code fingerprints.

        Raises `StageError` for `stage` when either unit has none (`prepare` has not run).
        """
        return fingerprint_of(self.new, stage), fingerprint_of(self.match, stage)

    def locations(self, stage: str) -> tuple[str, str]:
        """The new and match units' location ids (`location_id` over each unit's file,
        symbol, level and fingerprint). Raises like `fingerprints`."""
        return location_id("l-", [location_of(self.new, stage)]), location_id(
            "l-", [location_of(self.match, stage)]
        )

    def key(self, stage: str) -> str:
        """The pair's key, the same in either order: the key of the suppression list (F10)
        and the pair's id in events. The `pair_fingerprint` of the two units' fingerprints,
        so an entry survives moves and renames; for a proven pair whose two fingerprints are
        equal (two whole copies), of their location ids (`locations`) instead, since a key on
        those fingerprints would cover every whole copy in the bucket alike (ADR-0017,
        decision 10). A proven pair of two unequal functions, which share only equal runs,
        keeps the fingerprint key. Raises like `fingerprints`."""
        fingerprints = self.fingerprints(stage)
        if self.proof is not None and fingerprints[0] == fingerprints[1]:
            return pair_fingerprint(*self.locations(stage))
        return pair_fingerprint(*fingerprints)

    @property
    def verdict_key(self) -> str:
        """The verdict-cache key: both units' exact code and places (file, symbol, level), in
        this pair's direction (N4), and for a proven pair the proof's form (`verdict_key`)."""
        places = (place_of(self.new), place_of(self.match))
        return verdict_key(self.new.code, self.match.code, places, proof=self._proof_form)

    @property
    def placeless_verdict_key(self) -> str:
        """The key stores written before the units' places joined it hold this pair's verdict
        under (`placeless_verdict_key`); for reading those stores only."""
        return placeless_verdict_key(self.new.code, self.match.code, self._proof_form)

    @property
    def _proof_form(self) -> str | None:
        return None if self.proof is None else self.proof.form.value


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
    proof: Proof | None = None  # a proven pair's proof (ADR-0017); None for a cosine pair

    def to_dict(self) -> dict[str, object]:
        return {
            "finding_id": self.finding_id,
            "new_unit": self.new_unit.to_dict(),
            "match_unit": self.match_unit.to_dict(),
            "matched_ranges": [r.to_dict() for r in self.matched_ranges],
            "matched_ranges_source": self.matched_ranges_source.value,
            "scores": self.scores.to_dict(),
            "proof": None if self.proof is None else self.proof.to_dict(),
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
