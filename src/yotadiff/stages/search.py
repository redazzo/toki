"""Stage 4: find candidate matches for the diff's units (spec stage 4, F3).

Each new or modified unit is searched against the index at its own level (a function
against functions, a sub-block against sub-blocks) and against the diff's other units at that
level, so two new near-duplicates in one diff are caught too. Excluded ids (pre-change
versions of modified units, deleted and moved units) are handed to the index, which drops
them before ranking, so they never take a top-k slot (F3).

Vectors come from stage 3 transformed and L2-normalised, so every score here is a cosine.
"""

from collections.abc import Iterable, Mapping, Sequence

import numpy as np

from yotadiff.model import (
    UNIT_LEVELS,
    Change,
    Config,
    Pair,
    Scores,
    StageError,
    Unit,
    Vector,
)
from yotadiff.ports import Store, VectorIndex

_STAGE = "search"
# How far a row's length may stray from 1 before the vectors are taken as unnormalised.
_NORM_TOLERANCE = 1e-3


def search(
    units: Sequence[Unit],
    vectors: Vector,
    excluded: frozenset[str],
    index: VectorIndex,
    store: Store,
    config: Config,
) -> tuple[Pair, ...]:
    """Candidate pairs: for each unit, its best `config.top_k` matches by cosine.

    `vectors` holds one row per unit (stage 3's output), `excluded` the index ids never to
    match (`DiffUnits.excluded`). A unit's candidates are the index units of its level not in
    `excluded`, and the other units in `units` of its level, less any in the same file whose
    lines overlap it (a block and a block nested in it). Candidates scoring below
    `config.embedding_threshold` are dropped. A pair of two diff units is kept once, with the
    earlier unit as `new`, unless only the later one is `added`: then it is `new`. Pairs are
    grouped by the unit whose search found them, in unit order, best first within a group.

    Raises `StageError` when `vectors` does not match `units` or is not unit length, or when
    the index returns an id the store does not hold.
    """
    _check_rows(vectors, units)
    if not units:
        return ()
    candidates: dict[int, list[tuple[float, str | int]]] = {}
    for level in UNIT_LEVELS:
        at_level = [i for i, u in enumerate(units) if u.level is level]
        if not at_level:
            continue
        queries = vectors[at_level]
        hits = index.search(level, queries, config.top_k, excluded)
        among = queries @ queries.T
        for row, i in enumerate(at_level):
            ranked: list[tuple[float, str | int]] = [(h.score, h.unit_id) for h in hits[row]]
            ranked += [
                (float(among[row, col]), j)
                for col, j in enumerate(at_level)
                if j != i and not _overlap(units[i], units[j])
            ]
            ranked.sort(key=lambda c: c[0], reverse=True)
            top = ranked[: config.top_k]
            candidates[i] = [c for c in top if c[0] >= config.embedding_threshold]
    stored = _stored((c for cs in candidates.values() for _, c in cs if isinstance(c, str)), store)
    pairs: list[Pair] = []
    seen: set[tuple[int, int]] = set()
    for i in sorted(candidates):
        for score, c in candidates[i]:
            if isinstance(c, int):
                key = (min(i, c), max(i, c))
                if key in seen:
                    continue
                seen.add(key)
                new, match = units[key[0]], units[key[1]]
                if new.change is Change.MODIFIED and match.change is Change.ADDED:
                    # The added unit is the new copy: the judge's proposed change should
                    # name it as what to replace, not the existing unit it duplicates.
                    new, match = match, new
            else:
                new, match = units[i], stored[c]
            pairs.append(Pair(new=new, match=match, scores=Scores(embedding_cosine=score)))
    return tuple(pairs)


def _stored(ids: Iterable[str], store: Store) -> Mapping[str, Unit]:
    """The units of `ids`, which came from the index, so the store must hold them all."""
    wanted = set(ids)
    stored = store.get_units(wanted)
    if missing := wanted - stored.keys():
        raise StageError(_STAGE, f"index ids not in the store: {sorted(missing)[:3]}")
    return stored


def _overlap(a: Unit, b: Unit) -> bool:
    return a.file == b.file and a.lines.overlaps(b.lines)


def _check_rows(vectors: Vector, units: Sequence[Unit]) -> None:
    """One row per unit, each of length 1 (or 0, a vector the transform zeroed), so that an
    inner product is a cosine."""
    if len(vectors) != len(units):
        raise StageError(_STAGE, f"{len(vectors)} vectors for {len(units)} units")
    norms = np.linalg.norm(vectors, axis=1)
    if not np.all((np.abs(norms - 1) <= _NORM_TOLERANCE) | (norms == 0)):
        raise StageError(_STAGE, "vectors are not L2-normalised; pass stage 3's output")
