"""The sweep's groups, their report and the deliberate copies it leaves out (ADR-0027,
decisions 8 to 13, which restate ADR-0015's).

A sweep scans one commit's build for copy groups and near-copy groups, lists each as pairs
of its centre and its other members with their cosines, and reports every group; it judges
none (ADR-0027). These types carry that between its stages; the check's `Pair` carries each
pair.
"""

from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass, replace
from enum import StrEnum

from toki.model.findings import Pair
from toki.model.fingerprint import location_id
from toki.model.paths import glob_matches
from toki.model.units import Level, Unit, location_of


class GroupLayer(StrEnum):
    """How a group was found: equal fingerprints, or mutual nearest neighbours above a cut.
    Copies come first in the queue."""

    COPIES = "copies"
    NEAR_COPIES = "near_copies"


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
    """A copy or near-copy group of one level, as the report lists it.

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

    def to_dict(self) -> dict[str, object]:
        """The report's form of the group (N3): members and centre by location, and each
        pair's units and cosine. No verdict: the reader decides (ADR-0027, decision 9)."""
        return {
            "group_id": self.group_id,
            "layer": self.layer.value,
            "level": self.level.value,
            "nodes": self.nodes,
            "best_cosine": self.best_cosine,
            "centre": self.centre.ref.to_dict(),
            "members": [u.ref.to_dict() for u in self.members],
            "pairs": [
                {
                    "new_unit": p.new.ref.to_dict(),
                    "match_unit": p.match.ref.to_dict(),
                    "embedding_cosine": p.scores.embedding_cosine,
                }
                for p in self.pairs
            ],
        }


@dataclass(frozen=True, slots=True)
class DeliberateCount:
    """What one deliberate-copies entry left out of a sweep."""

    entry: DeliberateCopy
    pairs: int
    groups: int


@dataclass(frozen=True, slots=True)
class SweepResult:
    """What a sweep produced: every group left after deliberate copies and the suppression
    list, in queue order (ADR-0027, decision 8).

    `embedding_model` is the model whose cosines the pairs carry. `in_scope` counts the
    in-scope units per level, `built` the build's units per level. `prune_error` says why old
    indexes were not deleted after the sweep made the commit's build (the build stands).
    `status` is the outcome `toki sweep` reports.
    """

    commit: str
    config_version: str
    embedding_model: str
    in_scope: tuple[tuple[Level, int], ...]
    groups: tuple[CandidateGroup, ...]
    deliberate: tuple[DeliberateCount, ...] = ()
    built: tuple[tuple[Level, int], ...] = ()
    prune_error: str | None = None

    @property
    def status(self) -> str:
        """`nothing_to_index` when the build has no unit at either level, else `ok`."""
        return "ok" if any(n for _, n in self.built) else "nothing_to_index"

    def to_dict(self, overrides: Mapping[str, object] | None = None) -> dict[str, object]:
        """The report `toki sweep` writes, its outcome in `status`, with the config's
        `overrides` as `config_overrides` after `config_version` when given (ADR-0021, d8)."""
        return {
            "status": self.status,
            "commit": self.commit,
            "config_version": self.config_version,
            **({} if overrides is None else {"config_overrides": dict(overrides)}),
            "embedding_model": self.embedding_model,
            "in_scope": {level.value: n for level, n in self.in_scope},
            "built": {level.value: n for level, n in self.built},
            "prune_error": self.prune_error,
            "deliberate": [
                {"paths": list(d.entry.paths), "reason": d.entry.reason}
                | {"pairs": d.pairs, "groups": d.groups}
                for d in self.deliberate
            ],
            "groups": [g.to_dict() for g in self.groups],
            "roll_up": roll_up(self.groups),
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


def roll_up(groups: Sequence[CandidateGroup]) -> dict[str, object]:
    """The report's `roll_up`: `findings` merges the groups whose members nest in one file,
    and `places` lists the files that hold several findings, each referring to groups by
    `group_id` only. No model and no verdict (N1). The rules and orders are in the pipeline
    reference, "The sweep report".
    """
    ids = [g.group_id for g in groups]
    units = [g.members for g in groups]
    n = len(units)
    # Only groups with a member in one file can nest, so compare those alone: a sweep
    # reports every group now, and all pairs of groups would grow with their square.
    in_file: dict[str, set[int]] = {}
    for i, members in enumerate(units):
        for u in members:
            in_file.setdefault(u.file, set()).add(i)
    near = {(j, i) for idx in in_file.values() for i in idx for j in idx if j < i}
    pairs = [(i, i) for i in range(n)] + [
        (j, i) for j, i in sorted(near) if any(_nested(x, y) for x in units[i] for y in units[j])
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
