"""The `VectorIndex` port: nearest-neighbour search over the codebase's unit vectors."""

from collections.abc import Iterable, Mapping, Sequence
from typing import Protocol, runtime_checkable

from yotadiff.model import Hit, Level, Vector


@runtime_checkable
class VectorIndex(Protocol):
    """The vector index. A failure (nothing saved to load, a write error) raises
    `AdapterError`."""

    def add(self, level: Level, ids: Sequence[str], vectors: Vector) -> None:
        """Add vectors (shape `(len(ids), d)`, already transformed) under unit ids."""
        ...

    def search(
        self, level: Level, queries: Vector, k: int, exclude: frozenset[str]
    ) -> Sequence[Sequence[Hit]]:
        """Up to `k` hits per query row, best first, by inner product.

        Ids in `exclude` are dropped before ranking, so they never take a top-k slot (F3).
        """
        ...

    def vectors(self, level: Level, ids: Iterable[str]) -> Mapping[str, Vector]:
        """The stored vectors (shape `(d,)`) among `ids` at `level`; unknown ids are left out."""
        ...

    def save(self) -> None:
        """Persist the index where the adapter was configured to keep it."""
        ...

    def load(self) -> None: ...
