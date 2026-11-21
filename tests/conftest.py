"""Fixtures shared across test modules."""

from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from fakes import FakeStore

from yotadiff.adapters.sqlite_store import SqliteStore
from yotadiff.ports import Store


@pytest.fixture(params=["fake", "sqlite"])
def store(request: pytest.FixtureRequest, tmp_path: Path) -> Iterator[Store]:
    """The fake store and the SQLite adapter (on a file), so a stage's tests cover both."""
    if request.param == "fake":
        yield FakeStore()
    else:
        with SqliteStore(tmp_path / "store.db") as s:
            yield s


def events(store: Store) -> list[object]:
    """What `store` logged, in order (both stores expose `events` beyond the port)."""
    return list(store.events)  # type: ignore[attr-defined]


@pytest.fixture(scope="session")
def unixcoder() -> Any:
    """The real UniXcoder embedder, loaded once per session; skipped without the models."""
    pytest.importorskip("torch")
    pytest.importorskip("transformers")
    from yotadiff.adapters.hf_embedder import HuggingFaceEmbedder

    return HuggingFaceEmbedder()
