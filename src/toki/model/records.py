"""What the `Store` port keeps: suppression entries, fitted transforms and logged events."""

from dataclasses import dataclass, field
from enum import StrEnum

import numpy as np
import numpy.typing as npt

from toki.model.fingerprint import pair_fingerprint as _pair_fingerprint

type Vector = npt.NDArray[np.float32]
"""One embedding (shape `(d,)`), or a stack of them (shape `(n, d)`)."""


@dataclass(frozen=True, slots=True, eq=False)
class Suppression:
    """A pair that must not be raised again (F10), with both units' embeddings when stored.

    The fingerprints are the two units' `code_fingerprint`s; the entry is keyed by their
    order-free `pair_fingerprint`. The vectors are stage 3's output for each unit (transformed,
    unit length) under `config_version`, so drift is measured in the space search uses.

    A proven pair's entry has neither vector (both `None`): it is not checked for drift.
    When the pair's two fingerprints are equal, it also has both units' location ids
    (`Pair.locations`), and is keyed by them instead, so it covers only those two places,
    not every copy that shares the fingerprint (ADR-0017, decision 10).
    """

    new_fingerprint: str
    match_fingerprint: str
    new_vector: Vector | None
    match_vector: Vector | None
    reason: str  # e.g. "intentional", "reverted twice"
    config_version: str
    new_location: str | None = None  # a proven pair's location ids when keyed by them
    match_location: str | None = None

    @property
    def pair_fingerprint(self) -> str:
        """The entry's key, as `Pair.key` gives it: the order-free `pair_fingerprint` of the
        location ids when it has them, else of the fingerprints."""
        if self.new_location is not None and self.match_location is not None:
            return _pair_fingerprint(self.new_location, self.match_location)
        return _pair_fingerprint(self.new_fingerprint, self.match_fingerprint)

    def __post_init__(self) -> None:
        if (self.new_vector is None) != (self.match_vector is None):
            raise ValueError("a suppression entry has both vectors or neither")
        if (self.new_location is None) != (self.match_location is None):
            raise ValueError("a suppression entry has both location ids or neither")

    def vectors_for(self, first: str, second: str) -> tuple[Vector, Vector] | None:
        """The stored vectors of the units with code fingerprints `first` and `second`, in
        that order, whichever of them was `new` when the pair was suppressed; `None` for an
        entry stored without vectors."""
        if self.new_vector is None or self.match_vector is None:
            if {first, second} != {self.new_fingerprint, self.match_fingerprint}:
                raise ValueError("fingerprints do not belong to this suppression entry")
            return None
        if (first, second) == (self.match_fingerprint, self.new_fingerprint):
            return self.match_vector, self.new_vector
        if (first, second) == (self.new_fingerprint, self.match_fingerprint):
            return self.new_vector, self.match_vector
        raise ValueError("fingerprints do not belong to this suppression entry")


class TransformKind(StrEnum):
    """Vector post-processing against cosine inflation (stage 3, N4)."""

    NONE = "none"
    MEAN_CENTRE = "mean_centre"
    WHITEN = "whiten"


@dataclass(frozen=True, slots=True, eq=False)
class FittedTransform:
    """A transform fitted once per `BuildKey`: `(v - mean) @ matrix`.

    `matrix` is `None` for mean-centring alone. A transform fitted under
    `Representation.BOTH` is block-diagonal, and `apply_transform` must get the same
    `parts` (`config.representation.parts`) it was fitted with; the transform does not
    record it (the store keeps one row per build key, whose config version fixes `parts`, so
    the two stay paired).
    """

    kind: TransformKind
    mean: Vector
    matrix: Vector | None = None

    @property
    def width(self) -> int:
        """The width of the vectors the transform gives."""
        return len(self.mean) if self.matrix is None else int(self.matrix.shape[1])


def apply_transform(raw: Vector, transform: FittedTransform, *, parts: int) -> Vector:
    """Raw vectors L2-normalised, transformed by `(v - mean) @ matrix`, normalised again.

    Shared by stage 3 (unit vectors) and stage 6 (statement-node vectors), so both land in
    the space the transform was fitted for. A row of `parts` side-by-side vectors (e.g.
    `Representation.BOTH`, with a block-diagonal transform) is normalised part by part and
    scaled by `1/sqrt(parts)`, so the inner product of two rows is the mean of the parts'
    cosines. `parts` has no default, so a caller cannot drop it under `both` by mistake.
    """
    x = normalise_rows(raw, parts) - transform.mean
    if transform.matrix is not None:
        x = x @ transform.matrix
    return normalise_rows(x, parts) * np.float32(parts**-0.5)


def normalise_rows(x: Vector, parts: int = 1) -> Vector:
    """Each row scaled to unit length; an all-zero row stays zero.

    With `parts` > 1, each row is cut into that many equal-width parts and each part is
    scaled to unit length on its own.
    """
    blocks = x.reshape(len(x), parts, x.shape[1] // parts)
    norms = np.linalg.norm(blocks, axis=2, keepdims=True)
    scaled = (blocks / np.where(norms == 0, 1, norms)).reshape(x.shape)
    out: Vector = scaled.astype(np.float32, copy=False)
    return out


class Outcome(StrEnum):
    """What became of a finding (F12)."""

    DELIVERED = "delivered"
    LOGGED = "logged"
    ACCEPTED = "accepted"
    REVERTED = "reverted"
    TESTS_FAILED = "tests_failed"
    SUPPRESSED = "suppressed"
    ESCALATED = "escalated"
    DROPPED_BY_GUARDRAIL = "dropped_by_guardrail"
    UNRESOLVED = "unresolved"


@dataclass(frozen=True, slots=True)
class OutcomeEvent:
    """One structured outcome event (F12). `detail` names the guardrail when one dropped it.

    A finding's event also names its two units' modules in the module map, the scope the
    F14 fallback would have given (`scope_fallback`), and the finding's `dependency`, for
    phase 1's comparison (ADR-0012).
    """

    finding_id: str
    outcome: Outcome
    config_version: str
    detail: str | None = None
    new_module: str | None = None
    match_module: str | None = None
    scope_fallback: str | None = None
    dependency: str | None = None

    @classmethod
    def for_pair(
        cls, key: str, outcome: Outcome, config_version: str, label: str, reason: str | None = None
    ) -> "OutcomeEvent":
        """The event of a pair that never became a finding, keyed by its pair fingerprint.

        `detail` is `"<reason>: <pair label>"`, or the label alone without a reason.
        """
        return cls(key, outcome, config_version, f"{reason}: {label}" if reason else label)


# The index format number: bumped by any toki change that alters units, vectors or index
# records under an unchanged config version, so builds of the old format are not read and are
# pruned (ADR-0022, decisions 4 and 8). toki's own version is not in the build key.
INDEX_FORMAT = 2  # 2: Python files parsed, with structure tokens (2026-12-07)


@dataclass(frozen=True, slots=True)
class BuildKey:
    """What an index build and its fitted transform are keyed by, besides the build's commit
    (ADR-0022, decision 4): the config version, the embedder's `Embedder.identity` (model,
    revision, dtype, device, feed, instruction), and the index format number.

    A check picks the build of its base commit under its key, since the exclusion ids are
    base ids and the vectors are in that key's space. The identity holds the device, so a
    build made on a GPU is not reused on a CPU.
    """

    config_version: str
    embedder: str
    index_format: int = INDEX_FORMAT


@dataclass(frozen=True, slots=True)
class IndexInfo:
    """What an index build recorded: the commit it read and its `BuildKey`."""

    commit: str
    key: BuildKey
    functions: int
    blocks: int
    # The build's id, unique: its units and vectors are kept under it (ADR-0022)
    build: str = field(kw_only=True)


@dataclass(frozen=True, slots=True)
class ModuleMapEvent:
    """The module map lost facts (`module_map_partial`), or the check used the F14 fallback
    instead (`module_map_fallback`); the check went on either way (ADR-0012, N6)."""

    kind: str
    file: str
    detail: str
    config_version: str


@dataclass(frozen=True, slots=True)
class FailureEvent:
    """The check failed or ran out of time and failed open (N6)."""

    stage: str
    error_type: str
    message: str
    config_version: str


@dataclass(frozen=True, slots=True)
class FamiliesEvent:
    """The families stage gave no families (`families_not_computed`: an error, or no time
    left when it would start), or none for the lowest-ranked shown findings
    (`families_partial`: the time budget ran out while it read). The check kept its findings
    either way (ADR-0025, N2, N6). `detail` says why, and for `families_partial` how many
    findings were not read."""

    kind: str
    detail: str
    config_version: str


# Every event the `Store` port logs (F12, N6).
Event = OutcomeEvent | ModuleMapEvent | FailureEvent | FamiliesEvent
