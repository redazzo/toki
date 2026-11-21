from collections.abc import Iterable, Mapping, Sequence

import numpy as np

from yotadiff.model import AdapterError, Hit, Level, Vector


class FakeVectorIndex:
    """Exact inner-product search over numpy arrays; `save`/`load` keep a snapshot in memory."""

    def __init__(self) -> None:
        self._ids: dict[Level, list[str]] = {level: [] for level in Level}
        self._vecs: dict[Level, list[Vector]] = {level: [] for level in Level}
        self._saved: tuple[dict[Level, list[str]], dict[Level, list[Vector]]] | None = None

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

    def save(self) -> None:
        self._saved = (
            {lv: list(v) for lv, v in self._ids.items()},
            {lv: list(v) for lv, v in self._vecs.items()},
        )

    def load(self) -> None:
        if self._saved is None:
            raise AdapterError("fake_index", "nothing saved")
        self._ids = {lv: list(v) for lv, v in self._saved[0].items()}
        self._vecs = {lv: list(v) for lv, v in self._saved[1].items()}
