"""The `VectorIndex` port: nearest-neighbour search over the codebase's unit vectors."""

from collections.abc import Callable, Collection, Iterable, Mapping, Sequence
from contextlib import AbstractContextManager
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

    def ids(self, level: Level) -> Sequence[str]:
        """Every unit id held at `level`, in the order they were added: after `load`, the
        build's (the sweep lists a build's units with it)."""
        ...

    def writing(self) -> AbstractContextManager[None]:
        """Held from before `save` until the build's record is published: while any process
        holds it, no `prune` removes anything."""
        ...

    def save(self, build: str) -> None:
        """Persist the index as `build`'s, beside other builds'."""
        ...

    def prune(self, published: Callable[[], Collection[str]]) -> None:
        """Remove what was saved for any build not in `published()`, which is called once no
        `writing` is held. Removes nothing when one is: a later `prune` will."""
        ...

    def load(self, build: str) -> None:
        """Replace what the index holds with what `build` saved."""
        ...
