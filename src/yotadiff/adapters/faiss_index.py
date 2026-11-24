"""The `VectorIndex` port over FAISS `IndexFlatIP`: exact inner-product search (D4).

One flat index per level (`function`, `block`, `window`). FAISS numbers rows from 0 in the
order they are added; the adapter keeps the unit id of each row beside it. Excluded ids are
turned into a FAISS id selector, so the index skips them while it ranks and they never take a
top-k slot (F3). Vectors arrive transformed and L2-normalised by stage 3, so an inner product
is a cosine; the adapter does not normalise them again.

`save` writes `<level>.faiss` (the FAISS index) and `<level>.ids.json` (row ids in order) for
each level into the directory the index was built with; `load` reads them back. An
index saved before windows existed has no `window` files and loads with none.
"""

import json
from collections.abc import Iterable, Mapping, Sequence
from pathlib import Path
from typing import Any

import faiss
import numpy as np

from yotadiff.model import AdapterError, Hit, Level, Vector

_NAME = "faiss"


class FaissVectorIndex:
    """Exact cosine search over unit vectors, kept in `directory` when one is given."""

    def __init__(self, directory: Path | None = None) -> None:
        self.directory = directory
        self._index: dict[Level, Any] = {}
        self._ids: dict[Level, list[str]] = {level: [] for level in Level}
        self._rows: dict[Level, dict[str, int]] = {level: {} for level in Level}

    def __len__(self) -> int:
        return sum(len(ids) for ids in self._ids.values())

    def add(self, level: Level, ids: Sequence[str], vectors: Vector) -> None:
        x = _as_matrix(vectors)
        if len(ids) != len(x):
            raise AdapterError(_NAME, f"{len(ids)} ids for {len(x)} vectors")
        if len(set(ids)) != len(ids) or any(i in self._rows[level] for i in ids):
            raise AdapterError(_NAME, f"duplicate unit id at level {level}")
        if not ids:
            return
        index = self._index.get(level)
        if index is None:
            index = self._index[level] = faiss.IndexFlatIP(x.shape[1])
        elif index.d != x.shape[1]:
            raise AdapterError(_NAME, f"vectors of width {x.shape[1]}, index width {index.d}")
        index.add(x)
        rows = self._rows[level]
        for uid in ids:
            rows[uid] = len(self._ids[level])
            self._ids[level].append(uid)

    def search(
        self, level: Level, queries: Vector, k: int, exclude: frozenset[str]
    ) -> Sequence[Sequence[Hit]]:
        q = _as_matrix(queries)
        index = self._index.get(level)
        if index is None or k < 1 or len(q) == 0:
            return [[] for _ in range(len(q))]
        if index.d != q.shape[1]:
            raise AdapterError(_NAME, f"queries of width {q.shape[1]}, index width {index.d}")
        rows = self._rows[level]
        excluded = np.array(sorted(rows[i] for i in exclude if i in rows), dtype=np.int64)
        k = min(k, index.ntotal - len(excluded))
        if k < 1:
            return [[] for _ in range(len(q))]
        if len(excluded):
            # Both selectors stay referenced until the search returns (SWIG does not own them).
            batch = faiss.IDSelectorBatch(excluded)
            skip = faiss.IDSelectorNot(batch)
            params = faiss.SearchParameters()
            params.sel = skip
            scores, labels = index.search(q, k, params=params)
        else:
            scores, labels = index.search(q, k)
        ids = self._ids[level]
        return [
            [Hit(ids[j], float(s)) for s, j in zip(srow, lrow, strict=True) if j >= 0]
            for srow, lrow in zip(scores, labels, strict=True)
        ]

    def vectors(self, level: Level, ids: Iterable[str]) -> Mapping[str, Vector]:
        index = self._index.get(level)
        rows = self._rows[level]
        wanted = [i for i in dict.fromkeys(ids) if i in rows]
        if index is None or not wanted:
            return {}
        found = index.reconstruct_batch(np.array([rows[i] for i in wanted], dtype=np.int64))
        return {uid: found[n].astype(np.float32) for n, uid in enumerate(wanted)}

    def save(self) -> None:
        directory = self._directory()
        try:
            directory.mkdir(parents=True, exist_ok=True)
            for level in Level:
                ids_file = directory / f"{level.value}.ids.json"
                index_file = directory / f"{level.value}.faiss"
                if level in self._index:
                    faiss.write_index(self._index[level], str(index_file))
                else:
                    index_file.unlink(missing_ok=True)
                ids_file.write_text(json.dumps(self._ids[level]), encoding="utf-8")
        except (OSError, RuntimeError) as e:
            raise AdapterError(_NAME, f"cannot save to {directory}: {e}") from e

    def load(self) -> None:
        directory = self._directory()
        index: dict[Level, Any] = {}
        ids: dict[Level, list[str]] = {}
        try:
            for level in Level:
                ids_file = directory / f"{level.value}.ids.json"
                absent = level is Level.WINDOW and not ids_file.exists()
                ids[level] = [] if absent else json.loads(ids_file.read_text(encoding="utf-8"))
                index_file = directory / f"{level.value}.faiss"
                if index_file.exists():
                    index[level] = faiss.read_index(str(index_file))
        except (OSError, RuntimeError, ValueError) as e:
            raise AdapterError(_NAME, f"cannot load from {directory}: {e}") from e
        for level in Level:
            rows = index[level].ntotal if level in index else 0
            if rows != len(ids[level]):
                raise AdapterError(_NAME, f"{level}: {rows} vectors but {len(ids[level])} ids")
        self._index = index
        self._ids = ids
        self._rows = {lv: {uid: r for r, uid in enumerate(v)} for lv, v in ids.items()}

    def _directory(self) -> Path:
        if self.directory is None:
            raise AdapterError(_NAME, "no directory to save to or load from")
        return self.directory


def _as_matrix(vectors: Vector) -> Vector:
    """A C-contiguous float32 `(n, d)` array, as FAISS wants it."""
    x = np.ascontiguousarray(vectors, dtype=np.float32)
    if x.ndim != 2:
        raise AdapterError(_NAME, f"expected a 2-d array of vectors, got shape {x.shape}")
    return x
