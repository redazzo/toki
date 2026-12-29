"""Fixtures shared across test modules."""

import io
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import pytest
from fakes import FakeEmbedder, FakeStore

from toki import pipeline
from toki.adapters import home
from toki.adapters.sqlite_store import SqliteStore
from toki.model import AdapterError
from toki.ports import Store


@pytest.fixture(autouse=True)
def default_torch_build(monkeypatch: pytest.MonkeyPatch) -> None:
    """Every test that calls `cli` in this process runs as with torch's default build, whatever
    build this machine has, so the shipped default is `v6` (ADR-0048, decision 2); a test of
    the CPU-only build sets it. A test that runs toki in a process of its own is not covered."""
    from toki import cli

    monkeypatch.setattr(cli, "torch_is_cpu_only", lambda: False)


class Terminal(io.StringIO):
    """A stream that says it is a terminal."""

    def isatty(self) -> bool:
        return True


@pytest.fixture(params=["fake", "sqlite"])
def store(request: pytest.FixtureRequest, tmp_path: Path) -> Iterator[Store]:
    """The fake store and the SQLite adapter (on a file), so a stage's tests cover both."""
    if request.param == "fake":
        yield FakeStore()
    else:
        with SqliteStore(tmp_path / "store.db") as s:
            yield s


@pytest.fixture
def fake_embedder(monkeypatch: pytest.MonkeyPatch) -> None:
    """Have `pipeline` make a `FakeEmbedder`, and give its identity for a build key."""
    monkeypatch.setattr(pipeline, "make_embedder", lambda config, **_: FakeEmbedder())
    monkeypatch.setattr(pipeline, "embedder_identity", lambda config: FakeEmbedder().identity)


@pytest.fixture
def toki_checkout(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Path:
    """A folder toki takes for its own checkout, where a home is refused (ADR-0034, d8)."""
    checkout = (tmp_path / "toki").resolve()
    monkeypatch.setattr(home, "_toki_checkout", lambda: checkout)
    return checkout


@pytest.fixture
def fast_poll(monkeypatch: pytest.MonkeyPatch) -> None:
    """Have a lock waiter look again every 0.02 s, not every second."""
    monkeypatch.setattr(home, "_POLL_S", 0.02)


@pytest.fixture
def prune_fails(monkeypatch: pytest.MonkeyPatch) -> None:
    """Have the SQLite store refuse to delete old builds: "database is locked"."""

    def broken(*args: object) -> None:
        raise AdapterError("sqlite", "database is locked")

    monkeypatch.setattr(SqliteStore, "remove_builds", broken)


@dataclass
class CountedBuilds:
    """The commit of each `pipeline.build_index` call since the fixture began; `before`, when
    set, runs at the start of each call, before it builds."""

    commits: list[str] = field(default_factory=list)
    before: Callable[[], None] | None = None


@pytest.fixture
def counted_builds(monkeypatch: pytest.MonkeyPatch) -> CountedBuilds:
    """Count `pipeline.build_index` calls (`CountedBuilds`); each then builds as before."""
    counted = CountedBuilds()
    real = pipeline.build_index

    def build_index(*args: Any, **kwargs: Any) -> pipeline.IndexResult:
        counted.commits.append(args[6])
        if counted.before is not None:
            counted.before()
        return real(*args, **kwargs)

    monkeypatch.setattr(pipeline, "build_index", build_index)
    return counted


def events(store: Store) -> list[object]:
    """What `store` logged, in order (both stores expose `events` beyond the port)."""
    return list(store.events)  # type: ignore[attr-defined]


def need_weights(model: str) -> None:
    """Skip the calling test unless `model`'s pinned weights are in the Hugging Face cache:
    a test run loads a model, it never downloads one."""
    from toki.adapters.hf_embedder import weights_cached

    if not weights_cached(model):
        pytest.skip(f"{model} is not in the Hugging Face cache")


@pytest.fixture(scope="session")
def unixcoder() -> Any:
    """The real UniXcoder embedder, loaded once per session; skipped unless its weights are
    in the Hugging Face cache."""
    need_weights("microsoft/unixcoder-base")
    from toki.adapters.hf_embedder import HuggingFaceEmbedder

    return HuggingFaceEmbedder()
