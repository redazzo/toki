"""The fakes honour the port Protocols and behave as the ports promise."""

import numpy as np
import pytest
from fakes import FakeEmbedder, FakeJudge, FakeParser, FakeRepo, FakeStore, FakeVectorIndex

from toki.model import (
    AdapterError,
    Confidence,
    FileDiff,
    Judgement,
    Level,
    LineCommit,
    LineRange,
    Pair,
    Scores,
    Unit,
    Verdict,
)
from toki.ports import Embedder, Judge, Parser, Repo, Store, VectorIndex


def _unit(symbol: str = "f") -> Unit:
    return Unit("src/a.ts", symbol, Level.FUNCTION, LineRange(1, 3), f"function {symbol}() {{}}")


@pytest.mark.parametrize(
    ("fake", "port"),
    [
        (FakeRepo({}), Repo),
        (FakeParser(lambda p, s: ()), Parser),
        (FakeEmbedder(), Embedder),
        (FakeVectorIndex(), VectorIndex),
        (FakeJudge(), Judge),
        (FakeStore(), Store),
    ],
)
def test_fake_satisfies_its_port(fake: object, port: type) -> None:
    assert isinstance(fake, port)


def test_fake_repo() -> None:
    d = FileDiff("a.ts", "b.ts")
    repo = FakeRepo({"r1": {"b.ts": "y", "a.ts": "x"}}, {("r0", "r1"): [d]})
    assert repo.files_at("r1") == ["a.ts", "b.ts"]
    assert repo.read_file("r1", "a.ts") == "x"
    assert repo.diff("r0", "r1") == [d]
    assert repo.diff("r1", "r2") == ()


def test_fake_repo_line_history_and_ancestry() -> None:
    c1 = LineCommit("c1", "2026-01-01T00:00:00+00:00", (), "a.ts", ("a.ts",))
    c2 = LineCommit("c2", "2026-01-02T00:00:00+00:00", ("c1",), "a.ts", ("a.ts", "b.ts"))
    repo = FakeRepo(
        {"c3": {"a.ts": "x"}},
        histories={("c3", "a.ts", 1, 3): [c2, c1]},
        parents={"c3": ["c2"], "side": ["c1"]},
    )
    assert repo.line_history("c3", "a.ts", 1, 3) == [c2, c1]
    assert repo.line_history("c3", "a.ts", 4, 5) == ()
    assert repo.history_calls == [("c3", "a.ts", 1, 3), ("c3", "a.ts", 4, 5)]
    assert repo.is_ancestor("c1", "c3") and repo.is_ancestor("c3", "c3")
    assert not repo.is_ancestor("c3", "c1") and not repo.is_ancestor("side", "c3")
    assert not repo.is_shallow() and FakeRepo({}, shallow=True).is_shallow()


def test_fake_parser() -> None:
    parser = FakeParser(lambda path, source: [_unit()])
    assert parser.supports("x.tsx") and not parser.supports("x.py")
    assert parser.parse("src/a.ts", "")[0].symbol == "f"


def test_fake_embedder_is_deterministic_and_normalised() -> None:
    e = FakeEmbedder(dim=32)
    v = e.embed(["a b c", "a b c", "x y z"])
    assert v.shape == (3, 32)
    assert np.allclose(v[0], v[1])
    assert np.isclose(np.linalg.norm(v[0]), 1.0)
    nodes = e.embed_nodes("a b c", [(0, 1), (2, 5)])
    assert nodes.shape == (2, 32)
    assert e.count_tokens("a b c") == 3


def test_fake_index_excludes_before_ranking() -> None:
    e = FakeEmbedder()
    idx = FakeVectorIndex()
    idx.add(Level.FUNCTION, ["same", "near", "far"], e.embed(["a b c", "a b d", "x y z"]))
    q = e.embed(["a b c"])
    assert [h.unit_id for h in idx.search(Level.FUNCTION, q, 2, frozenset())[0]] == [
        "same",
        "near",
    ]
    hits = idx.search(Level.FUNCTION, q, 2, frozenset({"same"}))[0]
    assert [h.unit_id for h in hits] == ["near", "far"]
    assert idx.search(Level.BLOCK, q, 2, frozenset()) == [[]]


def test_fake_index_save_and_load() -> None:
    idx = FakeVectorIndex()
    with pytest.raises(AdapterError, match="nothing saved"):
        idx.load()
    idx.add(Level.FUNCTION, ["a"], FakeEmbedder().embed(["a"]))
    idx.save()
    idx.add(Level.FUNCTION, ["b"], FakeEmbedder().embed(["b"]))
    idx.load()
    q = FakeEmbedder().embed(["b"])
    assert [h.unit_id for h in idx.search(Level.FUNCTION, q, 5, frozenset())[0]] == ["a"]


def test_fake_judge_records_calls() -> None:
    pair = Pair(_unit("f"), _unit("g"), Scores(0.9))
    j = FakeJudge(lambda p: Judgement(Verdict.REUSE_EXISTING, Confidence.HIGH, "call g", "same"))
    assert j.classify(pair, frozenset(Verdict), want_ranges=True).verdict is Verdict.REUSE_EXISTING
    assert j.calls == [pair]
    assert FakeJudge().classify(pair, frozenset(), False).verdict is Verdict.NOT_SIMILAR


def test_fake_index_returns_stored_vectors() -> None:
    idx = FakeVectorIndex()
    v = FakeEmbedder().embed(["a", "b"])
    idx.add(Level.FUNCTION, ["a", "b"], v)
    got = idx.vectors(Level.FUNCTION, ["b", "missing"])
    assert list(got) == ["b"] and np.array_equal(got["b"], v[1])
    assert idx.vectors(Level.BLOCK, ["a"]) == {}
