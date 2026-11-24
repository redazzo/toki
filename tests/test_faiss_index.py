"""The FAISS `VectorIndex` adapter: exact cosine search, exclusions, save and load (D4)."""

from pathlib import Path

import numpy as np
import pytest

from yotadiff.adapters.faiss_index import FaissVectorIndex
from yotadiff.model import AdapterError, Level
from yotadiff.ports import VectorIndex


def _unit_rows(n: int, d: int = 16, seed: int = 0) -> np.ndarray:
    x = np.random.default_rng(seed).normal(size=(n, d)).astype(np.float32)
    out: np.ndarray = x / np.linalg.norm(x, axis=1, keepdims=True)
    return out


def test_it_implements_the_port() -> None:
    assert isinstance(FaissVectorIndex(), VectorIndex)


def test_search_is_exact_and_matches_numpy() -> None:
    x = _unit_rows(50)
    ids = [f"u{i}" for i in range(50)]
    index = FaissVectorIndex()
    index.add(Level.FUNCTION, ids, x)
    hits = index.search(Level.FUNCTION, x[:3], 5, frozenset())
    for row, q in zip(hits, x[:3], strict=True):
        scores = x @ q
        best = np.argsort(-scores)[:5]
        assert [h.unit_id for h in row] == [ids[j] for j in best]
        assert [h.score for h in row] == pytest.approx(scores[best].tolist(), abs=1e-5)


def test_excluded_ids_are_skipped_before_ranking() -> None:
    x = _unit_rows(10)
    ids = [f"u{i}" for i in range(10)]
    index = FaissVectorIndex()
    index.add(Level.FUNCTION, ids, x)
    exclude = frozenset({"u0", "u1", "u2", "unknown"})
    (row,) = index.search(Level.FUNCTION, x[:1], 7, exclude)
    assert len(row) == 7  # every remaining unit, none of the excluded
    assert {h.unit_id for h in row} == set(ids) - exclude


def test_k_past_the_index_size_returns_what_there_is() -> None:
    index = FaissVectorIndex()
    index.add(Level.BLOCK, ["a", "b"], _unit_rows(2))
    assert len(index.search(Level.BLOCK, _unit_rows(1), 10, frozenset())[0]) == 2
    assert index.search(Level.BLOCK, _unit_rows(1), 10, frozenset({"a", "b"})) == [[]]
    assert index.search(Level.FUNCTION, _unit_rows(2), 10, frozenset()) == [[], []]


def test_levels_are_kept_apart() -> None:
    index = FaissVectorIndex()
    index.add(Level.FUNCTION, ["f"], _unit_rows(1, seed=1))
    index.add(Level.BLOCK, ["b"], _unit_rows(1, seed=2))
    assert [h.unit_id for h in index.search(Level.BLOCK, _unit_rows(1), 5, frozenset())[0]] == ["b"]
    assert len(index) == 2


def test_adds_append_and_bad_input_is_refused() -> None:
    index = FaissVectorIndex()
    index.add(Level.FUNCTION, ["a"], _unit_rows(1))
    index.add(Level.FUNCTION, ["b"], _unit_rows(1, seed=3))
    assert len(index) == 2
    with pytest.raises(AdapterError, match="duplicate"):
        index.add(Level.FUNCTION, ["a"], _unit_rows(1))
    with pytest.raises(AdapterError, match="width"):
        index.add(Level.FUNCTION, ["c"], _unit_rows(1, d=8))
    with pytest.raises(AdapterError, match="ids for"):
        index.add(Level.FUNCTION, ["c", "d"], _unit_rows(1))
    with pytest.raises(AdapterError, match="width"):
        index.search(Level.FUNCTION, _unit_rows(1, d=8), 1, frozenset())


def test_save_and_load_round_trip(tmp_path: Path) -> None:
    x = _unit_rows(20)
    ids = [f"u{i}" for i in range(20)]
    index = FaissVectorIndex(tmp_path / "idx")
    index.add(Level.FUNCTION, ids, x)
    index.save()
    loaded = FaissVectorIndex(tmp_path / "idx")
    loaded.load()
    assert len(loaded) == 20
    assert loaded.search(Level.FUNCTION, x[:2], 3, frozenset({"u0"})) == index.search(
        Level.FUNCTION, x[:2], 3, frozenset({"u0"})
    )
    assert loaded.search(Level.BLOCK, x[:1], 3, frozenset()) == [[]]


def test_an_index_saved_before_windows_loads_without_them(tmp_path: Path) -> None:
    index = FaissVectorIndex(tmp_path)
    index.add(Level.FUNCTION, ["a"], _unit_rows(1))
    index.save()
    (tmp_path / "window.ids.json").unlink()
    loaded = FaissVectorIndex(tmp_path)
    loaded.load()
    assert len(loaded) == 1
    assert loaded.search(Level.WINDOW, _unit_rows(1), 3, frozenset()) == [[]]
    # Only the window level may be missing, and never vectors without their ids.
    (tmp_path / "block.ids.json").unlink()
    with pytest.raises(AdapterError, match="cannot load"):
        FaissVectorIndex(tmp_path).load()


def test_windows_are_kept_apart_and_round_trip(tmp_path: Path) -> None:
    x = _unit_rows(2)
    index = FaissVectorIndex(tmp_path)
    index.add(Level.FUNCTION, ["f"], x[:1])
    index.add(Level.WINDOW, ["w"], x[1:])
    index.save()
    loaded = FaissVectorIndex(tmp_path)
    loaded.load()
    assert [h.unit_id for h in loaded.search(Level.WINDOW, x[:1], 5, frozenset())[0]] == ["w"]
    assert [h.unit_id for h in loaded.search(Level.FUNCTION, x[1:], 5, frozenset())[0]] == ["f"]
    (tmp_path / "window.ids.json").unlink()
    with pytest.raises(AdapterError, match="1 vectors but 0 ids"):
        FaissVectorIndex(tmp_path).load()


def test_save_and_load_need_a_directory_and_matching_files(tmp_path: Path) -> None:
    with pytest.raises(AdapterError, match="no directory"):
        FaissVectorIndex().save()
    with pytest.raises(AdapterError, match="cannot load"):
        FaissVectorIndex(tmp_path / "missing").load()
    index = FaissVectorIndex(tmp_path)
    index.add(Level.FUNCTION, ["a", "b"], _unit_rows(2))
    index.save()
    (tmp_path / "function.ids.json").write_text('["a"]', encoding="utf-8")
    with pytest.raises(AdapterError, match="2 vectors but 1 ids"):
        FaissVectorIndex(tmp_path).load()


def test_vectors_reads_rows_back_by_id(tmp_path: Path) -> None:
    x = _unit_rows(5)
    index = FaissVectorIndex(tmp_path)
    index.add(Level.FUNCTION, [f"u{i}" for i in range(5)], x)
    got = index.vectors(Level.FUNCTION, ["u3", "u1", "missing", "u3"])
    assert list(got) == ["u3", "u1"]
    assert np.array_equal(got["u3"], x[3]) and got["u1"].shape == (16,)
    assert index.vectors(Level.BLOCK, ["u1"]) == {}
    index.save()
    loaded = FaissVectorIndex(tmp_path)
    loaded.load()
    assert np.array_equal(loaded.vectors(Level.FUNCTION, ["u4"])["u4"], x[4])
