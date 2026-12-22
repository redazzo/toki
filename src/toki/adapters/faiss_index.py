"""The `VectorIndex` port over FAISS `IndexFlatIP`: exact inner-product search (D4).

One flat index per level (`function`, `block`). FAISS numbers rows from 0 in the order they
are added; the adapter keeps the unit id of each row beside it. Excluded ids are turned into a
FAISS id selector, so the index skips them while it ranks and they never take a top-k slot
(F3). Vectors arrive transformed and L2-normalised by stage 3, so an inner product
is a cosine; the adapter does not normalise them again.

`save` writes `<level>.faiss` (the FAISS index) and `<level>.ids.json` (row ids in order) for
each level into a directory named after the build, inside the directory the index was made
with; `load` reads them back. A build saved while the index held statement windows also has
`window` files: `load` ignores them and `prune` removes them (ADR-0036).
`save` returns once the files and their directory entries are on disk, so a record of the build
written after it never outlives them (ADR-0040, decision 5).

`writing` and `prune` share a lock file in the directory (`flock`, which the system releases
when a process ends): a build holds it shared, and `prune` needs it alone.
"""

import fcntl
import json
import os
from collections.abc import Callable, Collection, Iterable, Iterator, Mapping, Sequence
from contextlib import contextmanager
from pathlib import Path
from typing import Any

import faiss
import numpy as np

from toki.model import CHECK_DISK, REBUILD, AdapterError, Hit, Level, Vector, os_step, os_words

_NAME = "faiss"
_LOCK = ".lock"


def _file_names(level: str) -> tuple[str, str]:
    """The names of a level's two files: its FAISS index and its row ids."""
    return f"{level}.faiss", f"{level}.ids.json"


# Every file `save` writes, and the `window` files it wrote before ADR-0016. Before ADR-0009
# they lay in the directory itself.
_FILES = frozenset(name for level in (*Level, "window") for name in _file_names(level))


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

    def ids(self, level: Level) -> Sequence[str]:
        return tuple(self._ids[level])

    @contextmanager
    def writing(self) -> Iterator[None]:
        with self._lock(fcntl.LOCK_SH):
            yield

    def save(self, build: str) -> None:
        directory = self._directory(build)
        try:
            directory.mkdir(parents=True, exist_ok=True)
            for level in Level:
                index_file, ids_file = (directory / name for name in _file_names(level))
                if level in self._index:
                    faiss.write_index(self._index[level], str(index_file))
                else:
                    index_file.unlink(missing_ok=True)
                ids_file.write_text(json.dumps(self._ids[level]), encoding="utf-8")
            for file in directory.iterdir():
                _sync(file)
            # The entries too. The two directories above always: an earlier build that stopped
            # may have made them and not got here.
            for d in (directory, *directory.parents[:2]):
                _sync(d)
        except OSError as e:
            raise AdapterError(
                _NAME, f"cannot save the index to {directory}: {os_words(e)}; {os_step(e)}"
            ) from e
        except RuntimeError as e:  # FAISS's own words name its source files: not shown
            raise AdapterError(
                _NAME,
                f"cannot save the index to {directory}: {CHECK_DISK}",
            ) from e

    def load(self, build: str) -> None:
        directory = self._directory(build)
        index: dict[Level, Any] = {}
        ids: dict[Level, list[str]] = {}
        try:
            for level in Level:
                index_file, ids_file = (directory / name for name in _file_names(level))
                ids[level] = json.loads(ids_file.read_text(encoding="utf-8"))
                if index_file.exists():
                    index[level] = faiss.read_index(str(index_file))
        except FileNotFoundError as e:  # a file of the build gone: rebuilding it makes it again
            raise AdapterError(
                _NAME,
                f"the index in {directory} is missing its file {Path(e.filename).name}",
                REBUILD,
            ) from e
        except OSError as e:
            raise AdapterError(
                _NAME, f"cannot load the index from {directory}: {os_words(e)}; {os_step(e)}"
            ) from e
        except (RuntimeError, ValueError) as e:  # not what `save` wrote
            raise AdapterError(_NAME, f"the index in {directory} is damaged", REBUILD) from e
        for level in Level:
            rows = index[level].ntotal if level in index else 0
            if rows != len(ids[level]):
                raise AdapterError(
                    _NAME,
                    f"the index in {directory} is damaged: its {level.value} files hold {rows}"
                    f" vectors and {len(ids[level])} names",
                    REBUILD,
                )
        self._index = index
        self._ids = ids
        self._rows = {lv: {uid: r for r, uid in enumerate(v)} for lv, v in ids.items()}

    def prune(self, published: Callable[[], Collection[str]]) -> None:
        """Only folders that hold nothing but `save`'s files are removed, with the files an
        index saved before ADR-0009 left in the directory itself. An entry that cannot be
        removed does not stop the rest; one error at the end names each."""
        root = self._root()
        with self._lock(fcntl.LOCK_EX | fcntl.LOCK_NB) as alone:
            if not alone:
                return
            keep = set(published())
            try:
                entries = list(root.iterdir())
            except OSError as e:
                raise AdapterError(
                    _NAME, f"cannot list the indexes in {root}: {os_words(e)}"
                ) from e
            left: list[str] = []
            for entry in entries:
                try:
                    if entry.name in _FILES and not entry.is_dir():
                        entry.unlink()
                    elif entry.name not in keep and entry.is_dir() and not entry.is_symlink():
                        files = list(entry.iterdir())
                        if all(f.name in _FILES for f in files):
                            for f in files:
                                f.unlink()
                            entry.rmdir()
                except OSError as e:
                    left.append(f"{entry.name} ({os_words(e)})")
            if left:
                raise AdapterError(_NAME, f"cannot delete, in {root}: {', '.join(left)}")

    @contextmanager
    def _lock(self, mode: int) -> Iterator[bool]:
        """The lock file, held in `mode`; False when `LOCK_NB` is in it and another holds it."""
        root = self._root()
        try:
            root.mkdir(parents=True, exist_ok=True)
            fd = os.open(root / _LOCK, os.O_RDWR | os.O_CREAT, 0o666)
        except OSError as e:
            raise AdapterError(
                _NAME, f"cannot lock the indexes in {root}: {os_words(e)}; {os_step(e)}"
            ) from e
        try:
            try:
                fcntl.flock(fd, mode)
                held = True
            except BlockingIOError:
                held = False
            except OSError as e:
                raise AdapterError(
                    _NAME, f"cannot lock the indexes in {root}: {os_words(e)}; {os_step(e)}"
                ) from e
            yield held
        finally:
            os.close(fd)  # releases it

    def _root(self) -> Path:
        if self.directory is None:
            raise AdapterError(_NAME, "no directory to save to or load from")
        return self.directory

    def _directory(self, build: str) -> Path:
        return self._root() / build


def _sync(path: Path) -> None:
    """Wait until `path` (a file's content, or a directory's entries) is on disk."""
    fd = os.open(path, os.O_RDONLY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def _as_matrix(vectors: Vector) -> Vector:
    """A C-contiguous float32 `(n, d)` array, as FAISS wants it."""
    x = np.ascontiguousarray(vectors, dtype=np.float32)
    if x.ndim != 2:
        raise AdapterError(_NAME, f"expected a 2-d array of vectors, got shape {x.shape}")
    return x
