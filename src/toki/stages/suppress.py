"""Stage 5: the suppression check (spec stage 5, F10).

A pair on the suppression list is dropped, unless either unit has drifted: its current
vector lies more than `Config.drift_threshold` (cosine distance) from the one stored with the
entry, i.e. it has changed materially. A drifted pair goes on. The suppression list is keyed
by `Pair.key`: the pair fingerprint (the two units' normalised-code fingerprints, in either
order), or for a proven pair of two equal fingerprints the two units' location ids, so its
entry covers only those two places and not every copy sharing the hash (ADR-0036, decision
10).

Drift is measured as cosine distance between stage 3's output vectors (transformed, unit
length): the space search ranks in, where whitening has removed the common direction that
makes every raw code embedding look alike, so a distance means a difference in the code.
"""

from collections.abc import Mapping, Sequence

import numpy as np

from toki.model import (
    REBUILD,
    Config,
    Outcome,
    OutcomeEvent,
    Pair,
    StageError,
    Suppression,
    Unit,
    Vector,
)
from toki.ports import Store, VectorIndex

_STAGE = "suppress"


def suppress(
    pairs: Sequence[Pair],
    vectors: Mapping[str, Vector],
    index: VectorIndex,
    store: Store,
    config: Config,
) -> tuple[Pair, ...]:
    """The pairs that go on to stage 6, in order.

    `vectors` maps the diff units' ids to their stage 3 vectors; a match unit not among them
    is read from `index`. Vectors are read only for pairs with a suppression entry. A
    suppressed pair dropped is logged as a `suppressed` outcome event, with the pair
    fingerprint as its `finding_id` (it never becomes a finding). An entry stored under
    another config version has vectors from another space, so drift cannot be measured: the
    pair stays suppressed (precision first, N1). So does a pair whose entry has no vectors
    (a proven pair's: its equal hash is checked again by stage 4 on every run, so there is
    no drift to measure, and a hash-only unit has no vector; ADR-0036).

    Raises `StageError` when a unit has no fingerprint (`prepare` has not run on it) or a
    suppressed pair's unit has no current vector.
    """
    kept: list[Pair] = []
    for pair in pairs:
        key = pair.key(_STAGE)
        entry = store.get_suppression(key)
        if entry is not None and not _drifted(entry, pair, vectors, index, config):
            store.log_event(
                OutcomeEvent.for_pair(key, Outcome.SUPPRESSED, config.version, pair.label)
            )
            continue
        kept.append(pair)
    return tuple(kept)


def cosine_distance(a: Vector, b: Vector) -> float:
    """`1 - cos(a, b)`, in [0, 2]. Two zero vectors are 0 apart; a zero and a non-zero, 1."""
    na, nb = float(np.linalg.norm(a)), float(np.linalg.norm(b))
    if na == 0 or nb == 0:
        return 0.0 if na == nb else 1.0
    return 1.0 - float(np.dot(a, b)) / (na * nb)


def _drifted(
    entry: Suppression,
    pair: Pair,
    vectors: Mapping[str, Vector],
    index: VectorIndex,
    config: Config,
) -> bool:
    if entry.config_version != config.version:
        return False
    stored = entry.vectors_for(*pair.fingerprints(_STAGE))
    if stored is None:  # a proven pair's entry: no drift check (ADR-0036, decision 10)
        return False
    current = (_vector(pair.new, vectors, index), _vector(pair.match, vectors, index))
    for then, now in zip(stored, current, strict=True):
        if then.shape != now.shape:
            raise StageError(
                _STAGE,
                f"a pair set aside as answered was saved with an embedding model whose vectors"
                f" have {then.shape[-1]} numbers, and this config's have {now.shape[-1]}: run"
                " under the embedding model it was saved with, or give this config a version"
                " of its own",
            )
        if cosine_distance(then, now) > config.drift_threshold:
            return True
    return False


def _vector(unit: Unit, vectors: Mapping[str, Vector], index: VectorIndex) -> Vector:
    found = vectors.get(unit.id)
    if found is None:
        found = index.vectors(unit.level, [unit.id]).get(unit.id)
    if found is None:
        raise StageError(_STAGE, f"the index is damaged: it holds no vector for {unit.id}", REBUILD)
    return found
