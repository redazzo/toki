"""Families of copies as facts for the caller (ADR-0025; the abstractions design's build plan
for stages 4 and 5, `docs/backlog/abstractions-design.md`): the mirror mapping, co-change,
holes and "history not read", as pure functions over paths and line histories.

The families stage proposes members for the units of a check's shown findings (`is_shown`):
mirrored twins by path (`mirror_paths`) and co-changing units by line history
(`cochange_files` narrows the candidates, `shared_commits` decides). Each proposal is a
`Link`; `families` joins the linked units into `Family`s and finds the commits that changed
members together and the holes. No judge makes any of these facts (ADR-0025, decision 1).
"""

from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum

from toki.model.fingerprint import location_id
from toki.model.modules import Dependency
from toki.model.sweep import components
from toki.model.units import LineCommit, UnitRef, place_of

Place = tuple[str, str, str]  # a unit's file, symbol and level (`place_of`): a family's key


def mirror_paths(path: str, groups: Sequence[Sequence[str]]) -> tuple[str, ...]:
    """The paths that mirror `path` under `groups` (the config's `mirror_roots`): for each
    group with a root that holds `path`, the part of `path` below the longest such root, put
    under each of the group's other roots. In group order, then root order, without `path`
    itself or a repeat.

    Roots match from the top of the path, whole segments, and may be nested: with the group
    `["redis", "redis/asyncio"]`, `redis/client.py` mirrors to `redis/asyncio/client.py` and
    back, and `redis/asyncio/client.py` is under `redis/asyncio`, not under `redis`. A root
    never matches the file name itself. Whether a mirrored path exists, and holds the symbol,
    is the caller's to read.
    """
    out: list[str] = []
    for group in groups:
        roots = [r.strip("/") for r in group if r.strip("/")]
        held = [r for r in roots if path.startswith(r + "/")]
        if not held:
            continue
        mine = max(held, key=len)
        rest = path[len(mine) + 1 :]
        for root in roots:
            twin = f"{root}/{rest}"
            if root != mine and twin != path and twin not in out:
                out.append(twin)
    return tuple(out)


def is_bulk(commit: LineCommit, bulk_files: int) -> bool:
    """Whether a commit touched more than `bulk_files` files (a formatter, a release, a mass
    move): such a commit counts for no co-change and makes no hole (B6)."""
    return len(commit.files) > bulk_files


def history_was_read(history: Sequence[LineCommit], shallow: bool) -> bool:
    """Whether a unit's line history reaches back to where its lines were written: not when
    the clone is shallow, the history is empty, or its oldest commit is one in which git
    reports the unit's file as renamed (`LineCommit.renamed_path`: the history before the move
    was not followed). A unit born whole in its oldest commit, in a file new or already there,
    was born there: its history was read. (A move git did not detect as a rename looks so too;
    git pairs a moved file even with edits, so that case is a small one.)"""
    return not shallow and bool(history) and not history[-1].renamed_path


def cochange_files(
    path: str, history: Sequence[LineCommit], *, min_shared: int, bulk_files: int
) -> tuple[str, ...]:
    """The files to look in for a unit's co-change candidates (the build plan's "narrowed by
    file"): `path`, the unit's own file at the revision its history was read at, first, then
    each other file that at least `min_shared` of the history's non-bulk commits touched, most
    commits first, then by path. Older names are followed forward through the history's
    renames to the names they have at that revision. Empty when the history has fewer than
    `min_shared` non-bulk commits, since no unit can then share that many with it."""
    kept = [c for c in history if not is_bulk(c, bulk_files)]
    if len(kept) < min_shared:
        return ()
    alias: dict[str, str] = {}
    counts: dict[str, int] = {}
    for commit in history:  # newest first, so a rename maps older names to later ones
        alias.setdefault(commit.path, path)
        if not is_bulk(commit, bulk_files):
            for name in {alias.get(f, f) for f in commit.files}:
                counts[name] = counts.get(name, 0) + 1
        for old, new in commit.renames:
            alias.setdefault(old, alias.get(new, new))
    others = sorted(
        (f for f, n in counts.items() if n >= min_shared and f != path),
        key=lambda f: (-counts[f], f),
    )
    return (path, *others)


def shared_commits(
    history: Sequence[LineCommit], other: Sequence[LineCommit], bulk_files: int
) -> tuple[str, ...]:
    """The non-bulk commits in both line histories, by sha, in `history`'s order (newest
    first). A candidate is a co-change member when it shares at least the config's minimum
    with the unit (B6)."""
    theirs = {c.sha for c in other}
    return tuple(c.sha for c in history if c.sha in theirs and not is_bulk(c, bulk_files))


class LinkBasis(StrEnum):
    """What proposed a member: a mirrored path, or commits shared with the unit."""

    MIRROR = "mirror"
    COCHANGE = "cochange"


@dataclass(frozen=True, slots=True)
class Link:
    """One proposal: `member` may be in a family with `unit`, a shown finding's unit, by
    `basis`; for co-change, `commits` are the shas the two share (`shared_commits`)."""

    unit: UnitRef
    member: UnitRef
    basis: LinkBasis
    commits: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class FamilyMember:
    """One unit of a family, with the line history it was read with.

    `in_diff` is set for one of the check's units, whose lines are the head's; any other
    member's are the base's. Its `history` is newest first, read at the revision that holds
    its current lines (the head when the branch changed them, so that a branch commit to it
    is in it), and `history_read` is `history_was_read` of it. `importable` is whether every
    other member's module may depend on this member's (the module map, ADR-0012), which the
    families stage sets; `None` until then. The JSON leaves the history out.
    """

    unit: UnitRef
    module: str
    in_diff: bool
    history: tuple[LineCommit, ...]
    history_read: bool
    importable: Dependency | None = None


@dataclass(frozen=True, slots=True)
class FamilyCommit:
    """A commit that changed members of a family: `changed` and `missed` are positions in
    `Family.members`. `missed` are the members it did not change that existed then (a
    member's oldest commit is this commit or an ancestor of it); `branch` is set for a commit
    between the base and the head, the snapshot included. A commit with `missed` is a hole."""

    sha: str
    date: str
    changed: tuple[int, ...]
    missed: tuple[int, ...]
    branch: bool

    @property
    def is_hole(self) -> bool:
        return bool(self.missed)

    def to_dict(self) -> dict[str, object]:
        return {
            "sha": self.sha,
            "date": self.date,
            "changed": list(self.changed),
            "missed": list(self.missed),
            "branch": self.branch,
        }


@dataclass(frozen=True, slots=True)
class Family:
    """A family of copies, proposed by path or history, not judged (ADR-0025, decision 1).

    `members` are the units the `links` join, the shown findings' units first in the order
    their findings are shown; `commits` are the non-bulk commits that changed two or more
    members together or that are holes, newest first; `finding_ids` are the shown findings
    with a unit among the members, in shown order.
    """

    members: tuple[FamilyMember, ...]
    links: tuple[Link, ...]
    commits: tuple[FamilyCommit, ...]
    finding_ids: tuple[str, ...]

    @property
    def family_id(self) -> str:
        """`y-` and 16 hex digits over the members' places, sorted (`location_id`, without
        fingerprints or lines): for reference only; answers stay on the pair findings (B4)."""
        places = sorted(place_of(m.unit) for m in self.members)
        return location_id("y-", [(*p, "") for p in places])

    @property
    def holes(self) -> tuple[FamilyCommit, ...]:
        return tuple(c for c in self.commits if c.is_hole)

    @property
    def history_read(self) -> bool:
        """False when any member's history was not read: then a commit before it may be a
        hole that is not named, and the family never says there is none."""
        return all(m.history_read for m in self.members)

    def index(self, unit: UnitRef) -> int | None:
        """The position of the member at `unit`'s place, or `None`."""
        key = place_of(unit)
        return next((i for i, m in enumerate(self.members) if place_of(m.unit) == key), None)

    def by(self, basis: LinkBasis) -> tuple[int, ...]:
        """The positions of the members a link of `basis` touches, in order."""
        touched = {place_of(u) for k in self.links if k.basis is basis for u in (k.unit, k.member)}
        return tuple(i for i, m in enumerate(self.members) if place_of(m.unit) in touched)

    def to_dict(self) -> dict[str, object]:
        """The JSON form: members by place, with their flags, and links and commits naming
        members by position."""
        mirrored, co_changed = set(self.by(LinkBasis.MIRROR)), set(self.by(LinkBasis.COCHANGE))
        members = [
            {
                **m.unit.to_dict(),
                "module": m.module,
                "in_diff": m.in_diff,
                "mirrored": i in mirrored,
                "co_changed": i in co_changed,
                "history_read": m.history_read,
                "importable": None if m.importable is None else m.importable.value,
            }
            for i, m in enumerate(self.members)
        ]
        return {
            "family_id": self.family_id,
            "proposed_by": "path or history, not judged",
            "finding_ids": list(self.finding_ids),
            "history_read": self.history_read,
            "members": members,
            "links": [
                {
                    "unit": self.index(k.unit),
                    "member": self.index(k.member),
                    "basis": k.basis.value,
                    "commits": list(k.commits),
                }
                for k in self.links
            ],
            "commits": [c.to_dict() for c in self.commits],
            "holes": len(self.holes),
        }


@dataclass(frozen=True, slots=True)
class FamilyFacts:
    """The families stage's output: the `families` of a check's shown findings, and
    `not_read`, the ids of the shown findings whose units the stage did not read because the
    time budget ran out (the lowest-ranked, as findings are read in shown order)."""

    families: tuple[Family, ...] = ()
    not_read: tuple[str, ...] = ()


def families(
    members: Iterable[FamilyMember],
    links: Sequence[Link],
    findings: Sequence[tuple[str, UnitRef, UnitRef]],
    *,
    base: str,
    is_ancestor: Callable[[str, str], bool],
    bulk_files: int,
) -> tuple[Family, ...]:
    """The families the `links` make: each set of units joined by links, directly or
    through one another, of two or more, in the order of its first member.

    `members` hold every linked unit with its history, the shown findings' units first, in
    shown order (the first member at a place wins, so give the diff's units before their
    base copies); a link to a unit not among them raises `ValueError`. `findings` are the
    shown findings as `(finding_id, new_unit, match_unit)`, in shown order; two units linked
    from both sides on one basis keep the first link alone. `base` is the
    base commit, and `is_ancestor(a, b)` whether commit `a` is `b` or an ancestor of it
    (`Repo.is_ancestor`; asked at most once a pair of commits here). A commit is a hole when
    it changed some members and not a member that existed then; one not an ancestor of `base`
    is marked as the branch's. Bulk commits (more than `bulk_files` files) are left out.
    """
    by_place: dict[Place, FamilyMember] = {}
    for m in members:
        by_place.setdefault(place_of(m.unit), m)
    order = list(by_place)
    position = {p: i for i, p in enumerate(order)}
    for link in links:
        for unit in (link.unit, link.member):
            if place_of(unit) not in position:
                raise ValueError(f"a link names a unit with no member: {unit}")
    links = _once(links)
    edges = [(position[place_of(k.unit)], position[place_of(k.member)]) for k in links]
    known: dict[tuple[str, str], bool] = {}

    def ancestor(a: str, b: str) -> bool:
        if a == b:
            return True
        if (a, b) not in known:
            known[(a, b)] = is_ancestor(a, b)
        return known[(a, b)]

    out: list[Family] = []
    for comp in components(edges):
        if len(comp) < 2:
            continue
        group = tuple(by_place[order[i]] for i in comp)
        places = {place_of(m.unit) for m in group}
        out.append(
            Family(
                members=group,
                links=tuple(k for k in links if place_of(k.unit) in places),
                commits=_commits(group, base, ancestor, bulk_files),
                finding_ids=tuple(
                    fid for fid, new, match in findings if {place_of(new), place_of(match)} & places
                ),
            )
        )
    return tuple(out)


def _once(links: Sequence[Link]) -> tuple[Link, ...]:
    """`links` with each pair of places joined once a basis: a pair proposed from both sides
    (each side a shown finding's unit) keeps its first link."""
    seen: set[tuple[LinkBasis, frozenset[Place]]] = set()
    out: list[Link] = []
    for link in links:
        key = (link.basis, frozenset((place_of(link.unit), place_of(link.member))))
        if key not in seen:
            seen.add(key)
            out.append(link)
    return tuple(out)


def _commits(
    members: Sequence[FamilyMember],
    base: str,
    ancestor: Callable[[str, str], bool],
    bulk_files: int,
) -> tuple[FamilyCommit, ...]:
    """The family's commits that changed two or more members, or that are holes, newest
    first (by committer date, then sha)."""
    seen: dict[str, LineCommit] = {}
    changed: dict[str, list[int]] = {}
    for i, m in enumerate(members):
        for c in m.history:
            if not is_bulk(c, bulk_files):
                seen.setdefault(c.sha, c)
                changed.setdefault(c.sha, []).append(i)
    oldest = [m.history[-1].sha if m.history else None for m in members]
    out: list[FamilyCommit] = []
    for sha, commit in seen.items():
        hit = changed[sha]
        missed = tuple(
            i
            for i, first in enumerate(oldest)
            if i not in hit and first is not None and ancestor(first, sha)
        )
        if len(hit) >= 2 or missed:
            branch = not ancestor(sha, base)
            out.append(FamilyCommit(sha, commit.date, tuple(hit), missed, branch))
    out.sort(key=lambda c: (_when(c.date), c.sha), reverse=True)
    return tuple(out)


def _when(date: str) -> datetime:
    return datetime.fromisoformat(date)
