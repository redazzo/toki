"""Candidate pairs and findings (stages 4-8, F8, F9). A finding states facts only (ADR-0027)."""

from dataclasses import dataclass, replace
from enum import StrEnum

from toki.model.fingerprint import location_id, pair_fingerprint
from toki.model.modules import Dependency
from toki.model.ranges import LineRange
from toki.model.units import BasePlace, Unit, UnitRef, fingerprint_of, location_of


def is_shown(verdict: object) -> bool:
    """Whether a saved run's finding with this `verdict` value was shown and asked about.
    A finding has no verdict since ADR-0027 (`None`: shown, as every finding is); a run saved
    before it holds the judge's, and showed every finding but `not_similar` (ADR-0024)."""
    return verdict != "not_similar"


class RangeSource(StrEnum):
    """Who supplied the matched ranges (N3)."""

    ALIGNMENT = "alignment"
    PROOF = "proof"  # a proven pair's equal runs (ADR-0017)
    UNITS = "units"  # both units' whole ranges: a cosine pair with alignment off (ADR-0027)


class FindingKind(StrEnum):
    """How a finding's pair was found (ADR-0027, decision 2)."""

    PROOF = "proof"  # equal statement-run hashes (ADR-0017)
    COSINE = "cosine"  # an embedding cosine at or above the cut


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

    The proof names one region, the region a proven finding points at (ADR-0017, decision 9):
    the pair's largest run with every equal run between the two units at the same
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
    not be the run the proof names. For a cosine pair (`basis` `hits`) they are the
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


@dataclass(frozen=True, slots=True)
class Pair:
    """A new unit and a candidate match, enriched stage by stage with `dataclasses.replace`.

    `search` sets the units, the cosine, the company and the `Existing` candidates, and for a
    proven pair its `proof` and the equal runs' lines as its ranges (`ranges_source`
    `proof`); `align` sets the alignment score and ranges; `merge_emit` gives a pair with
    neither its units' whole ranges (`ranges_source` `units`; ADR-0027, decision 3).
    """

    new: Unit
    match: Unit
    scores: Scores
    matched_ranges: tuple[MatchedRange, ...] = ()
    ranges_source: RangeSource | None = None
    proof: Proof | None = None  # set by `search` for a proven pair (ADR-0017)
    company: Company | None = None  # set by `search`; None for a sweep pair
    # Set by `search`: at most `EXISTING_KEPT` candidates, nearest the new unit first; None
    # for a block pair, a pair with a hash-only side (no vector), or a sweep pair
    existing: tuple[Existing, ...] | None = None

    @property
    def ranges_fixed(self) -> bool:
        """Whether the pair's ranges are a proof's (`ranges_source` `proof`), which alignment
        does not replace (ADR-0017, decision 9)."""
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


@dataclass(frozen=True, slots=True)
class Finding:
    """One finding, as written to the findings JSON (F8, N3): facts only, no opinion
    (ADR-0027, decision 2). The run names its base commit and config version once."""

    finding_id: str
    new_unit: UnitRef
    match_unit: UnitRef
    # Alignment's when it ran, the proof's for a proven pair, else both units' whole ranges
    matched_ranges: tuple[MatchedRange, ...]
    scores: Scores
    # The model behind `scores.embedding_cosine`; None when the pair has no cosine
    embedding_model: str | None
    # Each unit's place in the base commit (`Unit.base_place`); None when all its lines are new
    new_base: BasePlace | None
    match_base: BasePlace | None
    proof: Proof | None = None  # a proven pair's proof (ADR-0017); None for a cosine pair
    company: Company | None = None  # the pair's company, report-only (`Company`)
    # The pair's first `Existing` candidate that both sides may import, report-only, with
    # `importable` set; None when there is none or none was searched for
    existing: Existing | None = None

    @property
    def kind(self) -> FindingKind:
        """`proof` for a proven pair, else `cosine`."""
        return FindingKind.COSINE if self.proof is None else FindingKind.PROOF

    def to_dict(self) -> dict[str, object]:
        return {
            "finding_id": self.finding_id,
            "kind": self.kind.value,
            "new_unit": self.new_unit.to_dict(),
            "match_unit": self.match_unit.to_dict(),
            "new_base": None if self.new_base is None else self.new_base.to_dict(),
            "match_base": None if self.match_base is None else self.match_base.to_dict(),
            "matched_ranges": [r.to_dict() for r in self.matched_ranges],
            "scores": self.scores.to_dict(),
            "embedding_model": self.embedding_model,
            "proof": None if self.proof is None else self.proof.to_dict(),
            "company": None if self.company is None else self.company.to_dict(),
            "existing": None if self.existing is None else self.existing.to_dict(),
        }


def finding_id(pair: Pair, stage: str) -> str:
    """`f-` and 16 hex digits over both units' locations and fingerprints (`location_id`).

    Raises `StageError` for `stage` when either unit has no fingerprint.
    """
    return location_id("f-", [location_of(u, stage) for u in (pair.new, pair.match)])
