"""The FAISS `VectorIndex` adapter: exact cosine search, exclusions, save and load (D4)."""

import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest

from yotadiff.adapters import faiss_index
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
    index.save("b")
    loaded = FaissVectorIndex(tmp_path / "idx")
    loaded.load("b")
    assert len(loaded) == 20
    assert loaded.search(Level.FUNCTION, x[:2], 3, frozenset({"u0"})) == index.search(
        Level.FUNCTION, x[:2], 3, frozenset({"u0"})
    )
    assert loaded.search(Level.BLOCK, x[:1], 3, frozenset()) == [[]]


def test_an_index_saved_before_windows_loads_without_them(tmp_path: Path) -> None:
    index = FaissVectorIndex(tmp_path)
    index.add(Level.FUNCTION, ["a"], _unit_rows(1))
    index.save("b")
    (tmp_path / "b" / "window.ids.json").unlink()
    loaded = FaissVectorIndex(tmp_path)
    loaded.load("b")
    assert len(loaded) == 1
    assert loaded.search(Level.WINDOW, _unit_rows(1), 3, frozenset()) == [[]]
    # Only the window level may be missing, and never vectors without their ids.
    (tmp_path / "b" / "block.ids.json").unlink()
    with pytest.raises(AdapterError, match="cannot load"):
        FaissVectorIndex(tmp_path).load("b")


def test_windows_are_kept_apart_and_round_trip(tmp_path: Path) -> None:
    x = _unit_rows(2)
    index = FaissVectorIndex(tmp_path)
    index.add(Level.FUNCTION, ["f"], x[:1])
    index.add(Level.WINDOW, ["w"], x[1:])
    index.save("b")
    loaded = FaissVectorIndex(tmp_path)
    loaded.load("b")
    assert [h.unit_id for h in loaded.search(Level.WINDOW, x[:1], 5, frozenset())[0]] == ["w"]
    assert [h.unit_id for h in loaded.search(Level.FUNCTION, x[1:], 5, frozenset())[0]] == ["f"]
    (tmp_path / "b" / "window.ids.json").unlink()
    with pytest.raises(AdapterError, match="1 vectors but 0 ids"):
        FaissVectorIndex(tmp_path).load("b")


def test_save_and_load_need_a_directory_and_matching_files(tmp_path: Path) -> None:
    with pytest.raises(AdapterError, match="no directory"):
        FaissVectorIndex().save("b")
    with pytest.raises(AdapterError, match="cannot load"):
        FaissVectorIndex(tmp_path / "missing").load("b")
    index = FaissVectorIndex(tmp_path)
    index.add(Level.FUNCTION, ["a", "b"], _unit_rows(2))
    index.save("b")
    (tmp_path / "b" / "function.ids.json").write_text('["a"]', encoding="utf-8")
    with pytest.raises(AdapterError, match="2 vectors but 1 ids"):
        FaissVectorIndex(tmp_path).load("b")


def test_vectors_reads_rows_back_by_id(tmp_path: Path) -> None:
    x = _unit_rows(5)
    index = FaissVectorIndex(tmp_path)
    index.add(Level.FUNCTION, [f"u{i}" for i in range(5)], x)
    got = index.vectors(Level.FUNCTION, ["u3", "u1", "missing", "u3"])
    assert list(got) == ["u3", "u1"]
    assert np.array_equal(got["u3"], x[3]) and got["u1"].shape == (16,)
    assert index.vectors(Level.BLOCK, ["u1"]) == {}
    index.save("b")
    loaded = FaissVectorIndex(tmp_path)
    loaded.load("b")
    assert np.array_equal(loaded.vectors(Level.FUNCTION, ["u4"])["u4"], x[4])


def test_builds_are_saved_side_by_side(tmp_path: Path) -> None:
    x = _unit_rows(2)
    for build, row in (("b1", x[:1]), ("b2", x[1:])):
        index = FaissVectorIndex(tmp_path)
        index.add(Level.FUNCTION, [build], row)
        index.save(build)
    loaded = FaissVectorIndex(tmp_path)
    for build in ("b1", "b2"):
        loaded.load(build)
        assert set(loaded.vectors(Level.FUNCTION, ["b1", "b2"])) == {build}


def test_save_syncs_the_complete_files_then_every_directory_that_gained_an_entry(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    synced: list[tuple[Path, int]] = []
    sync = faiss_index._sync

    def recorded(path: Path) -> None:
        sync(path)
        synced.append((path, path.stat().st_size))

    monkeypatch.setattr(faiss_index, "_sync", recorded)
    root = tmp_path / "new" / "data" / "index"
    index = FaissVectorIndex(root)
    index.add(Level.FUNCTION, ["a"], _unit_rows(1))
    index.save("b")
    files = {p: p.stat().st_size for p in (root / "b").iterdir()}
    assert len(files) == 4  # function.faiss, and the ids of three levels
    assert dict(synced[:4]) == files
    assert {p for p, _ in synced[4:]} == {
        root / "b",
        root,
        root.parent,
    }


def test_a_failed_sync_is_an_adapter_error(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    def fails(fd: int) -> None:
        raise OSError("disk gone")

    monkeypatch.setattr(faiss_index.os, "fsync", fails)
    index = FaissVectorIndex(tmp_path)
    index.add(Level.FUNCTION, ["a"], _unit_rows(1))
    with pytest.raises(AdapterError, match="disk gone"):
        index.save("b")


def _saved(root: Path, build: str) -> None:
    index = FaissVectorIndex(root)
    index.add(Level.FUNCTION, ["a"], _unit_rows(1))
    index.save(build)


def test_prune_removes_what_is_not_published_and_the_files_of_the_old_layout(
    tmp_path: Path,
) -> None:
    for build in ("kept", "old", "stopped"):
        _saved(tmp_path, build)
    (tmp_path / "stopped" / "function.ids.json").unlink()
    (tmp_path / "empty").mkdir()
    for name in ("function.faiss", "window.ids.json"):
        (tmp_path / name).touch()
    (tmp_path / "mine").mkdir()  # not an index build's: left alone
    (tmp_path / "mine" / "notes.txt").touch()
    (tmp_path / "link").symlink_to(tmp_path / "kept")
    FaissVectorIndex(tmp_path).prune(lambda: {"kept"})
    assert {p.name for p in tmp_path.iterdir()} == {"kept", "mine", "link", ".lock"}
    FaissVectorIndex(tmp_path).load("kept")


def test_an_entry_that_cannot_be_removed_does_not_stop_the_rest(tmp_path: Path) -> None:
    bad, gone = ("a", "c"), ("b", "d", "e")
    for build in (*bad, *gone):
        _saved(tmp_path, build)
    for build in bad:  # a directory where a file should be: unlink fails
        (tmp_path / build / "function.faiss").unlink()
        (tmp_path / build / "function.faiss").mkdir()
    with pytest.raises(AdapterError, match="cannot prune all of") as caught:
        FaissVectorIndex(tmp_path).prune(set)
    assert all(f"{build}: " in str(caught.value) for build in bad)
    assert {p.name for p in tmp_path.iterdir()} == {*bad, ".lock"}


def test_prune_spares_every_folder_while_a_build_is_written(tmp_path: Path) -> None:
    _saved(tmp_path, "stopped")
    writer, pruner = FaissVectorIndex(tmp_path), FaissVectorIndex(tmp_path)
    with FaissVectorIndex(tmp_path).writing(), writer.writing():  # two builds at once
        _saved(tmp_path, "new")
        pruner.prune(lambda: pytest.fail("read while a build may still be published"))
        assert (tmp_path / "new").exists() and (tmp_path / "stopped").exists()
    pruner.prune(lambda: {"new"})
    assert (tmp_path / "new").exists() and not (tmp_path / "stopped").exists()


def test_the_lock_of_a_killed_build_does_not_stay(tmp_path: Path) -> None:
    code = (
        "import os, sys; from pathlib import Path\n"
        "from yotadiff.adapters.faiss_index import FaissVectorIndex\n"
        "i = FaissVectorIndex(Path(sys.argv[1])); w = i.writing(); w.__enter__(); i.save('dead')\n"
        "print('saved', flush=True); sys.stdin.read()\n"
    )
    with subprocess.Popen(
        [sys.executable, "-c", code, str(tmp_path)], stdin=subprocess.PIPE, stdout=subprocess.PIPE
    ) as process:
        assert process.stdout is not None and process.stdout.readline() == b"saved\n"
        FaissVectorIndex(tmp_path).prune(set)
        assert (tmp_path / "dead").exists()  # another process is writing it
        process.kill()
    FaissVectorIndex(tmp_path).prune(set)
    assert not (tmp_path / "dead").exists()


def test_a_failed_prune_is_an_adapter_error(tmp_path: Path) -> None:
    with pytest.raises(AdapterError, match="no directory"):
        FaissVectorIndex().prune(set)
    (tmp_path / "file").touch()
    with pytest.raises(AdapterError, match="cannot lock"):
        FaissVectorIndex(tmp_path / "file").prune(set)
