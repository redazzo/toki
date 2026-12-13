"""Candidate pairs, the judge's verdict, and findings (stages 4-8, F7-F9)."""

from collections.abc import Sequence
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
from toki.model.units import Unit, UnitRef, fingerprint_of, location_of, marked_lines, place_of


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
        Stage 8 range-checks and merges only pairs that do. `is_shown` agrees today but
        is a different rule."""
        return self is not Verdict.NOT_SIMILAR


ACTIONABLE_VERDICTS = frozenset(
    {Verdict.REUSE_EXISTING, Verdict.EXTRACT_SHARED, Verdict.CONSOLIDATE_CLUSTER}
)

# consolidate_cluster is reserved: no judge answers it; the calling agent proposes any
# family-level change (ADR-0026).
JUDGE_VERDICTS = frozenset(Verdict) - {Verdict.CONSOLIDATE_CLUSTER}


def is_shown(verdict: object) -> bool:
    """Whether a check prints a finding of this verdict and asks about it: every verdict but
    `not_similar` (ADR-0024), whether delivered or not. Takes a `Verdict`, its value, or
    `None` (a saved run's finding without a verdict, which is shown). The same predicate
    as `Verdict.claims_region` today, but a different rule: change either on purpose."""
    return verdict != Verdict.NOT_SIMILAR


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


class CompanyBasis(StrEnum):
    """What a pair's company was taken from (the abstractions design, 2.1)."""

    RUN = "run"  # a proven pair: the functions that share the run hash the pair was taken from
    HITS = "hits"  # a cosine pair: the new unit's other search hits at or above the cut


# How many members a finding's JSON lists; `count` is always the whole company's.
COMPANY_SHOWN = 8


@dataclass(frozen=True, slots=True)
class Member:
    """One unit of a pair's company: where it is, its module (the module map's fallback,
    F14), and whether it is one of the diff's units rather than an indexed one."""

    unit: UnitRef
    module: str
    in_diff: bool

    def to_dict(self) -> dict[str, object]:
        return {**self.unit.to_dict(), "module": self.module, "in_diff": self.in_diff}


@dataclass(frozen=True, slots=True)
class Company:
    """A pair's company: the other units that match what the pair shares, report-only (the
    abstractions design, `docs/backlog/abstractions-design.md`, 2.1). `search` sets it.

    For a proven pair (`basis` `run`) the members are the functions `Proof.bucket` counts,
    nearest first (the match among them, found by its `UnitRef`; a diff function marked
    `in_diff`), and `run` is the
    run they share, on the new unit and on the match: the largest bucket's run, which need
    not be the run the proof tells the judge. For a cosine pair (`basis` `hits`) they are the
    new unit's other search hits at or above the cut, less the match, best first; `search`
    keeps only `Config.top_k` hits, so when they filled it `at_least` is set and the count is
    a floor, not the family's size. `new` is the pair's new unit as a member, kept so that
    `reversed` can put it among the members; the JSON leaves it out.
    """

    basis: CompanyBasis
    members: tuple[Member, ...]
    at_least: bool = False
    run: MatchedRange | None = None
    new: Member | None = None

    @property
    def count(self) -> int:
        return len(self.members)

    @property
    def files(self) -> int:
        """How many distinct files the members are in."""
        return len({m.unit.file for m in self.members})

    @property
    def modules(self) -> int:
        """How many distinct modules the members are in."""
        return len({m.module for m in self.members})

    def reversed(self, match: UnitRef) -> "Company":
        """The same company with the new and match sides swapped: the member at `match`, the
        pair's match until now, becomes `new`, and `new` takes its place among the members.
        The order is kept. Raises `ValueError` when `new` is not set."""
        if self.new is None:
            raise ValueError("a company without its new unit cannot be reversed")
        old = self.new
        members = tuple(old if m.unit == match else m for m in self.members)
        mine = next((m for m in self.members if m.unit == match), None)
        run = None if self.run is None else self.run.reversed()
        return replace(self, members=members, run=run, new=mine)

    def to_dict(self) -> dict[str, object]:
        """The JSON form: the counts, and at most `COMPANY_SHOWN` members with how many more."""
        return {
            "basis": self.basis.value,
            "count": self.count,
            "at_least": self.at_least,
            "files": self.files,
            "modules": self.modules,
            "run": None if self.run is None else self.run.to_dict(),
            "members": [m.to_dict() for m in self.members[:COMPANY_SHOWN]],
            "more": max(0, self.count - COMPANY_SHOWN),
        }


# How many `Existing` candidates `search` keeps on a pair.
EXISTING_KEPT = 3


@dataclass(frozen=True, slots=True)
class Existing:
    """A unit that may already do a pair's common job, report-only (the abstractions design,
    `docs/backlog/abstractions-design.md`, 2.2 and stage 2): an indexed function at or above
    the cut to the new unit (`score_new`) and to the match (`score_match`), in no proven
    pair's bucket, and not called by both sides. `search` sets it.

    `in_company` is set when it is one of the pair's company members: always so on a cosine
    pair, whose company is the new unit's other hits, so there it is more likely a third
    near-copy than a helper. `importable` is whether both sides may depend on its module
    (`allowed` or `unknown`, never `forbidden`), which `merge_emit` fills from the module map;
    `None` until then. It is computed after the last step that swaps a pair's sides, so it
    needs no `reversed`.
    """

    unit: UnitRef
    score_new: float
    score_match: float
    in_company: bool
    importable: Dependency | None = None

    def to_dict(self) -> dict[str, object]:
        """The JSON form: the unit's location, beside its scores and the two flags."""
        return {
            **self.unit.to_dict(),
            "score_new": self.score_new,
            "score_match": self.score_match,
            "in_company": self.in_company,
            "importable": None if self.importable is None else self.importable.value,
        }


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

    `search` sets the units, the cosine, the company and the `Existing` candidates, and for a
    proven pair its `proof` and the equal runs' lines as its ranges (`ranges_source`
    `proof`); `suppress` may attach a cached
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
    company: Company | None = None  # set by `search`; None for a sweep pair
    # Set by `search`: at most `EXISTING_KEPT` candidates, nearest the new unit first; None
    # for a block pair, a pair with a hash-only side (no vector), or a sweep pair
    existing: tuple[Existing, ...] | None = None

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
        return self._verdict_key(None)

    @property
    def marked_verdict_key(self) -> str:
        """`verdict_key` with each unit's marked lines (`marked_lines`) in it: the key under a
        prompt that marks them (`Config.verdict_key`)."""
        return self._verdict_key((marked_lines(self.new), marked_lines(self.match)))

    def _verdict_key(self, marked: tuple[Sequence[int], Sequence[int]] | None) -> str:
        places = (place_of(self.new), place_of(self.match))
        return verdict_key(
            self.new.code, self.match.code, places, proof=self._proof_form, marked=marked
        )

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
    company: Company | None = None  # the pair's company, report-only (`Company`)
    # The pair's first `Existing` candidate that both sides may import, report-only, with
    # `importable` set; None when there is none or none was searched for
    existing: Existing | None = None

    def to_dict(self) -> dict[str, object]:
        return {
            "finding_id": self.finding_id,
            "new_unit": self.new_unit.to_dict(),
            "match_unit": self.match_unit.to_dict(),
            "matched_ranges": [r.to_dict() for r in self.matched_ranges],
            "matched_ranges_source": self.matched_ranges_source.value,
            "scores": self.scores.to_dict(),
            "proof": None if self.proof is None else self.proof.to_dict(),
            "company": None if self.company is None else self.company.to_dict(),
            "existing": None if self.existing is None else self.existing.to_dict(),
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
