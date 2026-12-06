"""The sweep's groups, their report and the deliberate copies it leaves out (ADR-0015).

A sweep scans one commit's build for copy groups and near-copy groups, judges each as pairs
of its centre and its other members, and reports the groups. These types carry that between
its stages; the check's `Pair` and `Judgement` carry each judged pair.
"""

from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass, replace
from enum import StrEnum

from toki.model.findings import Pair, Verdict
from toki.model.fingerprint import location_id
from toki.model.paths import glob_matches
from toki.model.units import Level, Unit, location_of

# The verdicts that deliver a sweep group (ADR-0015, decision 4).
CONFIRMED_VERDICTS = frozenset({Verdict.REUSE_EXISTING, Verdict.EXTRACT_SHARED})
# A sweep stops judging after this many failed judge calls in a row (ADR-0015, decision 3).
SWEEP_FAILURES_IN_A_ROW = 3


class GroupLayer(StrEnum):
    """How a group was found: equal fingerprints, or mutual nearest neighbours above a cut.
    Copies come first in the queue."""

    COPIES = "copies"
    NEAR_COPIES = "near_copies"


class GroupStatus(StrEnum):
    """Where a judged group goes in the report."""

    DELIVERED = "delivered"  # a pair judged reuse_existing or extract_shared
    INTENTIONAL = "intentional"  # nothing confirmed, a pair judged intentional (ADR-0015)
    UNJUDGED = "unjudged"  # nothing confirmed and a pair not judged (budget or judge error)
    LEFT_OUT = "left_out"  # every pair judged not_similar: not in the report (ADR-0015)


@dataclass(frozen=True, slots=True)
class DeliberateCopy:
    """One `[[deliberate]]` entry of `.toki/sweep.toml`: code kept in two or more places
    on purpose, each place a path glob."""

    paths: tuple[str, ...]
    reason: str

    def covers(self, a: str, b: str) -> bool:
        """True when files `a` and `b` match two different globs of this entry."""
        hits_a = {i for i, g in enumerate(self.paths) if glob_matches(a, g)}
        hits_b = {i for i, g in enumerate(self.paths) if glob_matches(b, g)}
        return any(i != j for i in hits_a for j in hits_b)


@dataclass(frozen=True, slots=True)
class CandidateGroup:
    """A copy or near-copy group of one level, ready to judge.

    `members` are sorted by id and `centre` is one of them; `pairs` are the centre with each
    member outside the centre's function, each with its fixed `new`. `nodes` is a member's
    size in named nodes (copies; 0 for near-copies) and `best_cosine` the highest cosine
    between two members: the keys the report ranks by.
    """

    layer: GroupLayer
    level: Level
    members: tuple[Unit, ...]
    centre: Unit
    pairs: tuple[Pair, ...]
    nodes: int
    best_cosine: float

    @property
    def group_id(self) -> str:
        """`g-` and 16 hex digits over the members' locations and code (`location_id`).

        Raises `StageError` for the `group` stage when a member has no fingerprint.
        """
        return location_id(
            f"g-{self.layer.value}-", [location_of(u, "group") for u in self.members]
        )

    def without(self, dropped: Collection[Pair]) -> "CandidateGroup | None":
        """The group without the pairs `dropped` (matched by `Pair.label`) and the member on
        the far side of each; the centre and the members of its function stay. `best_cosine`
        becomes the highest cosine of the pairs left, since the cosines between the other
        members are not kept. The group itself when nothing is dropped; `None` when no pair is
        left."""
        labels = {p.label for p in dropped}
        left = tuple(p for p in self.pairs if p.label not in labels)
        if len(left) == len(self.pairs):
            return self
        if not left:
            return None
        gone = {u.id for p in self.pairs if p.label in labels for u in (p.new, p.match)}
        gone.discard(self.centre.id)
        members = tuple(u for u in self.members if u.id not in gone)
        best = max(p.scores.cosine for p in left)
        return replace(self, members=members, pairs=left, best_cosine=best)

    @property
    def rank(self) -> tuple[int, float, str]:
        """The queue order, ascending: copies by size, then near-copies by best cosine,
        larger first, ties by the centre's id."""
        if self.layer is GroupLayer.COPIES:
            return (0, -float(self.nodes), self.centre.id)
        return (1, -self.best_cosine, self.centre.id)


@dataclass(frozen=True, slots=True)
class GroupReport:
    """A group and its pairs after judging; a pair the judge did not answer has no
    `judgement`."""

    group: CandidateGroup
    pairs: tuple[Pair, ...]

    @property
    def confirmed_pairs(self) -> tuple[Pair, ...]:
        """The pairs judged `reuse_existing` or `extract_shared`."""
        return tuple(
            p
            for p in self.pairs
            if p.judgement is not None and p.judgement.verdict in CONFIRMED_VERDICTS
        )

    @property
    def confirmed_members(self) -> tuple[Unit, ...]:
        """The group's members less the far member of each pair not confirmed (rejected or not
        answered; `CandidateGroup.without`); none when no pair is confirmed."""
        confirmed = {p.label for p in self.confirmed_pairs}
        if not confirmed:
            return ()
        rest = self.group.without([p for p in self.pairs if p.label not in confirmed])
        return () if rest is None else rest.members

    @property
    def status(self) -> GroupStatus:
        if self.confirmed_pairs:
            return GroupStatus.DELIVERED
        verdicts = [p.judgement.verdict for p in self.pairs if p.judgement is not None]
        if len(verdicts) < len(self.pairs):
            return GroupStatus.UNJUDGED
        if all(v is Verdict.NOT_SIMILAR for v in verdicts):
            return GroupStatus.LEFT_OUT
        return GroupStatus.INTENTIONAL  # shown: `p1` is known to call real copies intentional

    def to_dict(self) -> dict[str, object]:
        """The report's form of the group (N3): members and centre by location, and each
        pair's units, cosine and, when judged, its verdict, reasoning, change and ranges."""
        g = self.group
        return {
            "group_id": g.group_id,
            "layer": g.layer.value,
            "level": g.level.value,
            "status": self.status.value,
            "nodes": g.nodes,
            "best_cosine": g.best_cosine,
            "centre": g.centre.ref.to_dict(),
            "members": [u.ref.to_dict() for u in g.members],
            "pairs": [_pair_dict(p) for p in self.pairs],
        }


def _pair_dict(pair: Pair) -> dict[str, object]:
    """A pair of a group report: its units and cosine, and its judgement with the matched
    ranges in file lines (the pair's, not the judgement's own unit-relative ones)."""
    j = pair.judgement
    judged: dict[str, object] = {"verdict": None}
    if j is not None:
        judged = {
            "verdict": j.verdict.value,
            "confidence": j.confidence.value,
            "reasoning": j.reasoning,
            "proposed_change": j.proposed_change,
            "matched_ranges": [r.to_dict() for r in pair.matched_ranges],
            "cached": pair.cached,
        }
    return {
        "new_unit": pair.new.ref.to_dict(),
        "match_unit": pair.match.ref.to_dict(),
        "embedding_cosine": pair.scores.embedding_cosine,
        **judged,
    }


@dataclass(frozen=True, slots=True)
class DeliberateCount:
    """What one deliberate-copies entry left out of a sweep."""

    entry: DeliberateCopy
    pairs: int
    groups: int


@dataclass(frozen=True, slots=True)
class SweepResult:
    """What a sweep produced: every group in queue order, with how far judging got.

    `in_scope` counts the in-scope units per level, `built` the build's units per level;
    `judged_groups` is how many groups had every pair put to the judge or found in the cache,
    `skipped_groups` how many were left unjudged because their uncached pairs did not fit in
    what was left of the budget; `calls` the judge calls made (cached verdicts are not calls),
    `failed_calls` how many of them raised, and `judge_stopped` whether judging stopped after
    `SWEEP_FAILURES_IN_A_ROW` failed calls in a row, `judge_error` why the last failed one
    failed, as a person reads it. `prune_error` says why old indexes were not deleted after
    the sweep made the commit's build (the build stands). `status` is the outcome `toki
    sweep` reports.
    """

    commit: str
    config_version: str
    in_scope: tuple[tuple[Level, int], ...]
    groups: tuple[GroupReport, ...]
    judged_groups: int
    calls: int
    deliberate: tuple[DeliberateCount, ...] = ()
    built: tuple[tuple[Level, int], ...] = ()
    skipped_groups: int = 0
    failed_calls: int = 0
    judge_stopped: bool = False
    judge_error: str | None = None
    prune_error: str | None = None

    @property
    def status(self) -> str:
        """`judge_failed` when it made judge calls and every one failed, `nothing_to_index`
        when the build has no unit at either level, else `ok`."""
        if self.calls > 0 and self.failed_calls == self.calls:
            return "judge_failed"
        if not any(n for _, n in self.built):
            return "nothing_to_index"
        return "ok"

    def section(self, status: GroupStatus) -> tuple[GroupReport, ...]:
        """The groups of one status, in queue order."""
        return tuple(g for g in self.groups if g.status is status)

    def to_dict(self, overrides: Mapping[str, object] | None = None) -> dict[str, object]:
        """The report `toki sweep` writes, its outcome in `status`, with the config's
        `overrides` as `config_overrides` after `config_version` when given (ADR-0021, d8).
        Groups left out are counted, not listed."""
        return {
            "status": self.status,
            "commit": self.commit,
            "config_version": self.config_version,
            **({} if overrides is None else {"config_overrides": dict(overrides)}),
            "in_scope": {level.value: n for level, n in self.in_scope},
            "built": {level.value: n for level, n in self.built},
            "queue": len(self.groups),
            "judged_groups": self.judged_groups,
            "skipped_groups": self.skipped_groups,
            "calls": self.calls,
            "failed_calls": self.failed_calls,
            "judge_stopped": self.judge_stopped,
            "judge_error": self.judge_error,
            "prune_error": self.prune_error,
            "left_out": len(self.section(GroupStatus.LEFT_OUT)),
            "deliberate": [
                {"paths": list(d.entry.paths), "reason": d.entry.reason}
                | {"pairs": d.pairs, "groups": d.groups}
                for d in self.deliberate
            ],
            **{
                s.value: [g.to_dict() for g in self.section(s)]
                for s in (GroupStatus.DELIVERED, GroupStatus.INTENTIONAL, GroupStatus.UNJUDGED)
            },
            "roll_up": roll_up(self.section(GroupStatus.DELIVERED)),
        }


def components(pairs: Sequence[tuple[int, int]]) -> list[list[int]]:
    """The connected components of `pairs`, each sorted; a node only in a pair with itself is
    a component of one. The sweep's near-copy groups (`group`) and its roll-up use it."""
    parent: dict[int, int] = {}

    def find(x: int) -> int:
        while parent.setdefault(x, x) != x:
            parent[x] = x = parent[parent[x]]
        return x

    for i, j in pairs:
        parent[find(i)] = find(j)
    comps: dict[int, list[int]] = {}
    for x in list(parent):
        comps.setdefault(find(x), []).append(x)
    return sorted(sorted(c) for c in comps.values())


def roll_up(delivered: Sequence[GroupReport]) -> dict[str, object]:
    """The report's `roll_up`: `findings` merges the delivered groups whose confirmed units
    nest in one file, and `places` lists the files that hold several findings, each referring
    to groups by `group_id` only. No model and no new verdict (N1). The rules and orders are
    in the pipeline reference, "The sweep report".
    """
    ids = [r.group.group_id for r in delivered]
    units = [r.confirmed_members for r in delivered]
    n = len(units)
    pairs = [(i, i) for i in range(n)] + [
        (j, i)
        for i in range(n)
        for j in range(i)
        if any(_nested(x, y) for x in units[i] for y in units[j])
    ]
    findings = sorted(components(pairs), key=lambda f: (-len(f), f[0]))
    places: dict[str, list[str]] = {}
    for finding in findings:
        for file in {u.file for i in finding for u in units[i]}:
            places.setdefault(file, []).append(ids[finding[0]])
    shared = sorted(
        ((f, leads) for f, leads in places.items() if len(leads) > 1),
        key=lambda kv: (-len(kv[1]), kv[0]),
    )
    return {
        "findings": [{"groups": [ids[i] for i in f]} for f in findings],
        "places": [{"file": f, "findings": leads} for f, leads in shared],
    }


def _nested(a: Unit, b: Unit) -> bool:
    """True when one unit's lines hold the other's, in one file."""
    return a.file == b.file and (a.lines.contains(b.lines) or b.lines.contains(a.lines))
