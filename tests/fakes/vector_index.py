from collections.abc import Callable, Collection, Iterable, Iterator, Mapping, Sequence
from contextlib import contextmanager

import numpy as np

from yotadiff.model import AdapterError, Hit, Level, Vector


class FakeVectorIndex:
    """Exact inner-product search over numpy arrays; `save`/`load` snapshot it per build."""

    def __init__(self) -> None:
        self._ids: dict[Level, list[str]] = {level: [] for level in Level}
        self._vecs: dict[Level, list[Vector]] = {level: [] for level in Level}
        self._writing = 0
        self._saved: dict[str, tuple[dict[Level, list[str]], dict[Level, list[Vector]]]] = {}

    def add(self, level: Level, ids: Sequence[str], vectors: Vector) -> None:
        self._ids[level].extend(ids)
        self._vecs[level].extend(vectors)

    def search(
        self, level: Level, queries: Vector, k: int, exclude: frozenset[str]
    ) -> Sequence[Sequence[Hit]]:
        keep = [i for i, uid in enumerate(self._ids[level]) if uid not in exclude]
        if not keep:
            return [[] for _ in queries]
        matrix = np.stack([self._vecs[level][i] for i in keep])
        results = []
        for q in queries:
            scores = matrix @ q
            order = np.argsort(-scores)[:k]
            results.append([Hit(self._ids[level][keep[j]], float(scores[j])) for j in order])
        return results

    def vectors(self, level: Level, ids: Iterable[str]) -> Mapping[str, Vector]:
        rows = dict(zip(self._ids[level], self._vecs[level], strict=True))
        return {i: rows[i] for i in ids if i in rows}

    def ids(self, level: Level) -> Sequence[str]:
        return tuple(self._ids[level])

    @contextmanager
    def writing(self) -> Iterator[None]:
        self._writing += 1
        try:
            yield
        finally:
            self._writing -= 1

    def prune(self, published: Callable[[], Collection[str]]) -> None:
        if self._writing:
            return
        keep = published()
        for build in [b for b in self._saved if b not in keep]:
            del self._saved[build]

    def save(self, build: str = "") -> None:
        self._saved[build] = (
            {lv: list(v) for lv, v in self._ids.items()},
            {lv: list(v) for lv, v in self._vecs.items()},
        )

    def load(self, build: str | None = None) -> None:
        """Without a `build` (beyond the port): the one saved last."""
        build = next(reversed(self._saved), "") if build is None else build
        if build not in self._saved:
            raise AdapterError("fake_index", "nothing saved")
        self._ids = {lv: list(v) for lv, v in self._saved[build][0].items()}
        self._vecs = {lv: list(v) for lv, v in self._saved[build][1].items()}
