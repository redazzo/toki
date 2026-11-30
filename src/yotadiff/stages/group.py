"""The sweep's grouping filter: copy groups and near-copy groups of one build (ADR-0015).

A unit is in scope when it is a function or block at the statement floors, lies under a
`source_roots` entry at any depth (`under_root`), and matches no `exclude_globs`. Per level:

- **Copy groups:** in-scope units with equal fingerprints and at least `sweep_copy_nodes`
  named nodes, spanning two or more functions. A block group whose members all sit in the
  members of one function group says nothing that group does not, and is folded into it
  (dropped from the queue).
- **Near-copy groups:** pairs of units in different functions, each in the other's top
  `sweep_top_k` by cosine, at `sweep_near_cut` or more, and not both in one copy group
  (folded ones included), joined into connected groups.

Each group is judged as pairs of its centre (the member with the highest summed cosine to
the others, ties by id) and each other member outside the centre's function, so no pair
joins two units of one function. `new` is the unexported unit (a block takes its function's
`exported`), else the later id, so a second run asks the verdict cache the same pairs. The
queue is copies by size, then near-copies by best cosine (`CandidateGroup.rank`).

Ported from `experiments/sweep.py` and `experiments/sweep_judge.py` (step 1). Brute-force
cosines, O(n^2) per level in chunks of rows.
"""

from collections import defaultdict
from collections.abc import Iterator, Mapping, Sequence

import numpy as np

from yotadiff.model import (
    UNIT_LEVELS,
    CandidateGroup,
    Config,
    GroupLayer,
    Level,
    Pair,
    Scores,
    StageError,
    Unit,
    Vector,
    fingerprint_of,
    function_of,
    named_nodes,
    normalise_rows,
    under_root,
)

_STAGE = "group"
_CHUNK = 1024  # cosine rows computed at a time


def in_scope(unit: Unit, config: Config) -> bool:
    """True when the sweep looks at `unit`: a function or block the F4 filter keeps
    (`Config.is_noise`: its level's statement floor, no `exclude_globs` match) and under a
    `source_roots` entry at any depth."""
    return (
        unit.level in UNIT_LEVELS
        and not config.is_noise(unit)
        and under_root(unit.file, config.source_roots) is not None
    )


def group(
    units: Sequence[Unit], vectors: Mapping[str, Vector], config: Config
) -> tuple[tuple[CandidateGroup, ...], tuple[tuple[Level, int], ...]]:
    """The copy and near-copy groups among the in-scope `units`, in queue order, and the
    number of in-scope units per level (`UNIT_LEVELS` order).

    `units` may be a whole build; units out of scope are skipped, and are read only to give
    a block its function's `exported`. `vectors` maps at least every in-scope unit's id to
    its stored vector.

    Raises `StageError` when an in-scope unit has no fingerprint, no vector, or statements
    without a node count (a build made before the parser counted them).
    """
    by_id = {u.id: u for u in units}
    scoped: dict[Level, list[Unit]] = {level: [] for level in UNIT_LEVELS}
    for u in units:
        if in_scope(u, config):
            scoped[u.level].append(u)
    levels = {level: _Level(level, us, vectors) for level, us in scoped.items()}
    copies = {level: _copy_groups(lv, config.sweep_copy_nodes) for level, lv in levels.items()}
    group_of_function = {f.id: n for n, (fg, _) in enumerate(copies[Level.FUNCTION]) for f in fg}
    queued = list(copies[Level.FUNCTION])
    for block_group in copies[Level.BLOCK]:
        if not _folded(block_group[0], group_of_function):
            queued.append(block_group)

    out: list[CandidateGroup] = []
    for members, nodes in queued:
        out.append(_candidate(GroupLayer.COPIES, levels[members[0].level], members, nodes, by_id))
    for level in levels.values():
        for members in _near_copies(level, [g for g, _ in copies[level.level]], config):
            out.append(_candidate(GroupLayer.NEAR_COPIES, level, members, 0, by_id))
    scope = tuple((level, len(us)) for level, us in scoped.items())
    return tuple(sorted(out, key=lambda g: g.rank)), scope


class _Level:
    """One level's in-scope units sorted by id, their unit-length vectors as rows, and an
    integer per unit naming its function."""

    def __init__(self, level: Level, units: Sequence[Unit], vectors: Mapping[str, Vector]):
        us = sorted(units, key=lambda u: u.id)
        missing = [u.id for u in us if u.id not in vectors]
        if missing:
            raise StageError(_STAGE, f"{len(missing)} units have no vector, e.g. {missing[0]}")
        if us:
            rows = normalise_rows(np.array([vectors[u.id] for u in us], dtype=np.float32))
        else:
            rows = np.zeros((0, 1), np.float32)
        names: dict[str, int] = {}
        self.level = level
        self.units = us
        self.rows = rows
        self.functions = np.array(
            [names.setdefault(function_of(u), len(names)) for u in us], np.int64
        )
        self.row_of = {u.id: i for i, u in enumerate(us)}

    def sims(self) -> Iterator[tuple[int, np.ndarray]]:
        """Cosine rows, `_CHUNK` at a time, with pairs in one function at minus infinity."""
        for start in range(0, len(self.units), _CHUNK):
            s = self.rows[start : start + _CHUNK] @ self.rows.T
            same = self.functions[start : start + _CHUNK, None] == self.functions[None, :]
            s[same] = -np.inf
            yield start, s

    def top(self, k: int) -> list[dict[int, float]]:
        """Each unit's `k` nearest units in other functions, with their cosines."""
        out: list[dict[int, float]] = []
        for _, s in self.sims():
            kk = min(k, s.shape[1])
            best = np.argpartition(-s, kk - 1, axis=1)[:, :kk]
            out += [
                {int(j): float(r[j]) for j in b if np.isfinite(r[j])}
                for r, b in zip(s, best, strict=True)
            ]
        return out


def _nodes(unit: Unit) -> int:
    try:
        return named_nodes(unit)
    except ValueError as e:
        raise StageError(_STAGE, str(e)) from e


def _copy_groups(level: _Level, floor: int) -> list[tuple[list[Unit], int]]:
    """Equal-fingerprint groups at `floor` nodes or more, in two or more functions, by
    fingerprint, each with its largest member's size in nodes."""
    by_fp: dict[str, list[tuple[Unit, int]]] = defaultdict(list)
    for u in level.units:
        fp = fingerprint_of(u, _STAGE)
        if (n := _nodes(u)) >= floor:
            by_fp[fp].append((u, n))
    return [
        ([u for u, _ in g], max(n for _, n in g))
        for _, g in sorted(by_fp.items())
        if len({function_of(u) for u, _ in g}) > 1
    ]


def _folded(block_group: Sequence[Unit], group_of_function: Mapping[str, int]) -> bool:
    """True when every member of `block_group` sits in a member of one function group
    (`group_of_function`: function id to its function group's index)."""
    homes = {group_of_function.get(function_of(u)) for u in block_group}
    return len(homes) == 1 and None not in homes


def _near_copies(
    level: _Level, copies: Sequence[Sequence[Unit]], config: Config
) -> list[list[Unit]]:
    """Connected groups of mutual top-k pairs at the cut, not both in one copy group."""
    group_of = {u.id: n for n, g in enumerate(copies) for u in g}
    ids = [u.id for u in level.units]
    top = level.top(config.sweep_top_k)
    pairs = [
        (i, j)
        for i, near in enumerate(top)
        for j, c in near.items()
        if i < j
        and c >= config.sweep_near_cut
        and i in top[j]
        and not (ids[i] in group_of and group_of[ids[i]] == group_of.get(ids[j]))
    ]
    return [[level.units[i] for i in comp] for comp in _components(pairs)]


def _components(pairs: Sequence[tuple[int, int]]) -> list[list[int]]:
    """The connected components of `pairs` (two or more nodes each), each sorted."""
    parent: dict[int, int] = {}

    def find(x: int) -> int:
        while parent.setdefault(x, x) != x:
            parent[x] = x = parent[parent[x]]
        return x

    for i, j in pairs:
        parent[find(i)] = find(j)
    comps: dict[int, list[int]] = defaultdict(list)
    for x in list(parent):
        comps[find(x)].append(x)
    return sorted(sorted(c) for c in comps.values())


def _candidate(
    layer: GroupLayer, level: _Level, members: Sequence[Unit], nodes: int, by_id: Mapping[str, Unit]
) -> CandidateGroup:
    """A group with its centre, its star pairs across functions, and its best cosine."""
    ms = tuple(sorted(members, key=lambda u: u.id))
    rows = [level.row_of[m.id] for m in ms]
    sub = level.rows[rows]
    cos = (sub @ sub.T).astype(np.float64)
    np.fill_diagonal(cos, 0.0)
    totals = cos.sum(axis=1)
    c = min(range(len(ms)), key=lambda i: (-totals[i], ms[i].id))
    centre = ms[c]
    fns = level.functions[rows]
    pairs = tuple(
        _oriented(centre, m, float(cos[c, i]), by_id) for i, m in enumerate(ms) if fns[i] != fns[c]
    )
    best = float(np.where(fns[:, None] != fns[None, :], cos, -np.inf).max())
    return CandidateGroup(layer, level.level, ms, centre, pairs, nodes, best)


def _oriented(a: Unit, b: Unit, cosine: float, by_id: Mapping[str, Unit]) -> Pair:
    """The pair with its fixed `new`: the unit not exported, else the later id."""

    def exported(u: Unit) -> bool:
        return by_id.get(function_of(u), u).exported

    if exported(a) != exported(b):
        new, match = (b, a) if exported(a) else (a, b)
    else:
        new, match = (a, b) if a.id > b.id else (b, a)
    return Pair(new, match, Scores(cosine))
