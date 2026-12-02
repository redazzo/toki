"""Stage 4, `search`: top-k at each level, exclusions before ranking, diff units against each
other (A3, F3). Each case runs against the fake index and the FAISS adapter."""

from collections.abc import Sequence
from dataclasses import replace

import numpy as np
import pytest
from fakes import FakeParser, FakeRepo, FakeStore, FakeVectorIndex
from fixtures import vec

from yotadiff.adapters.faiss_index import FaissVectorIndex
from yotadiff.model import (
    Change,
    Config,
    FileDiff,
    Hunk,
    IndexInfo,
    Level,
    LineRange,
    StageError,
    Unit,
    Vector,
)
from yotadiff.ports import Store, VectorIndex
from yotadiff.stages.map_units import map_units
from yotadiff.stages.search import search

DIM = 8  # `vec`'s default width


def _unit(file: str, symbol: str, start: int, end: int, level: Level = Level.FUNCTION) -> Unit:
    return Unit(file, symbol, level, LineRange(start, end), f"{symbol}()")


def _rows(*vectors: Vector) -> Vector:
    return np.stack(vectors).astype(np.float32)


@pytest.fixture(params=["fake", "faiss"])
def index(request: pytest.FixtureRequest) -> VectorIndex:
    return FakeVectorIndex() if request.param == "fake" else FaissVectorIndex()


def _build(index: VectorIndex, store: Store, entries: Sequence[tuple[Unit, Vector]]) -> None:
    store.publish_build(IndexInfo("c", "t", 0, 0, build="b"), [u for u, _ in entries])
    store.use_build("b")
    for level in Level:
        at = [(u, v) for u, v in entries if u.level is level]
        if at:
            index.add(level, [u.id for u, _ in at], _rows(*(v for _, v in at)))


def _matches(pairs: Sequence[object]) -> list[tuple[str, str]]:
    return [(p.new.id, p.match.id) for p in pairs]  # type: ignore[attr-defined]


# Index (base) units, with the vectors the cases below use.
OLD_F = _unit("src/a.ts", "f", 1, 10)  # pre-change version of a modified function
GONE = _unit("src/a.ts", "gone", 12, 20)  # deleted in the diff
MOVED = _unit("src/old.ts", "moved", 1, 10)  # moved to src/new.ts in the diff
NEAR = _unit("src/b.ts", "near", 1, 10)
FAR = _unit("src/c.ts", "far", 1, 10)
OLD_BLOCK = _unit("src/a.ts", "f.for@1", 3, 6, Level.BLOCK)
OTHER_BLOCK = _unit("src/b.ts", "near.for@1", 3, 6, Level.BLOCK)


def test_excluded_units_never_take_a_top_k_slot(index: VectorIndex) -> None:
    # The pre-change version, the deleted and the moved unit all score 1.0 against the
    # query; with k=2 the two best remaining units still fill both slots.
    store = FakeStore()
    q = vec(1)
    _build(
        index,
        store,
        [(OLD_F, q), (GONE, q), (MOVED, q), (NEAR, vec(1, 0.5)), (FAR, vec(1, 2))],
    )
    new_f = _unit("src/a.ts", "f", 1, 11)
    excluded = frozenset({OLD_F.id, GONE.id, MOVED.id})
    pairs = search([new_f], _rows(q), excluded, index, store, Config("t", top_k=2))
    assert _matches(pairs) == [(new_f.id, NEAR.id), (new_f.id, FAR.id)]
    assert pairs[0].scores.embedding_cosine == pytest.approx(float(q @ vec(1, 0.5)), abs=1e-5)


def test_without_exclusions_the_same_units_would_rank_first(index: VectorIndex) -> None:
    store = FakeStore()
    q = vec(1)
    _build(index, store, [(OLD_F, q), (NEAR, vec(1, 0.5))])
    new_f = _unit("src/a.ts", "f", 1, 11)
    pairs = search([new_f], _rows(q), frozenset(), index, store, Config("t", top_k=1))
    assert _matches(pairs) == [(new_f.id, OLD_F.id)]


def test_the_pre_change_version_of_a_modified_block_is_excluded(index: VectorIndex) -> None:
    store = FakeStore()
    q = vec(0, 1)
    _build(index, store, [(OLD_BLOCK, q), (OTHER_BLOCK, vec(0.2, 1))])
    new_block = _unit("src/a.ts", "f.for@1", 3, 7, Level.BLOCK)
    pairs = search(
        [new_block], _rows(q), frozenset({OLD_BLOCK.id}), index, store, Config("t", top_k=5)
    )
    assert _matches(pairs) == [(new_block.id, OTHER_BLOCK.id)]


def test_each_level_searches_only_its_own_level(index: VectorIndex) -> None:
    store = FakeStore()
    q = vec(1)
    _build(index, store, [(NEAR, vec(1, 1)), (OTHER_BLOCK, q)])
    new_f = _unit("src/x.ts", "g", 1, 10)
    new_block = _unit("src/x.ts", "g.if@1", 2, 5, Level.BLOCK)
    pairs = search([new_f, new_block], _rows(q, q), frozenset(), index, store, Config("t"))
    assert _matches(pairs) == [(new_f.id, NEAR.id), (new_block.id, OTHER_BLOCK.id)]


def test_new_units_are_searched_against_each_other(index: VectorIndex) -> None:
    # Two new near-duplicates in one diff, and an index that holds neither: one pair.
    store = FakeStore()
    _build(index, store, [(FAR, vec(0, 0, 1))])
    a = _unit("src/x.ts", "a", 1, 10)
    b = _unit("src/y.ts", "b", 1, 10)
    pairs = search(
        [a, b], _rows(vec(1), vec(1, 0.1)), frozenset(), index, store, Config("t", top_k=1)
    )
    assert _matches(pairs) == [(a.id, b.id)]
    assert pairs[0].scores.embedding_cosine == pytest.approx(float(vec(1) @ vec(1, 0.1)))


def test_a_new_unit_ranks_diff_and_index_candidates_together(index: VectorIndex) -> None:
    store = FakeStore()
    _build(index, store, [(NEAR, vec(1, 0.3)), (FAR, vec(0, 0, 1))])
    a = _unit("src/x.ts", "a", 1, 10)
    b = _unit("src/y.ts", "b", 1, 10)
    pairs = search(
        [a, b], _rows(vec(1), vec(1, 1)), frozenset(), index, store, Config("t", top_k=2)
    )
    # a: NEAR (0.96), then b (0.71); b: NEAR (0.88), then a (already kept once).
    assert _matches(pairs) == [(a.id, NEAR.id), (a.id, b.id), (b.id, NEAR.id)]


def test_an_added_unit_is_new_against_a_modified_one_before_it(index: VectorIndex) -> None:
    # The F1 check passes an added unit as a whole; a modified one only on its changed lines.
    modified = replace(_unit("src/x.ts", "a", 1, 10), change=Change.MODIFIED)
    added = replace(_unit("src/x.ts", "b", 12, 20), change=Change.ADDED)
    store = FakeStore()
    pairs = search(
        [modified, added], _rows(vec(1), vec(1)), frozenset(), index, store, Config("t", top_k=2)
    )
    assert _matches(pairs) == [(added.id, modified.id)]


def test_a_block_is_not_paired_with_a_block_nested_in_it(index: VectorIndex) -> None:
    store = FakeStore()
    outer = _unit("src/x.ts", "g.for@1", 2, 9, Level.BLOCK)
    inner = _unit("src/x.ts", "g.if@2", 4, 6, Level.BLOCK)
    elsewhere = _unit("src/y.ts", "h.if@1", 4, 6, Level.BLOCK)
    q = vec(1)
    pairs = search(
        [outer, inner, elsewhere], _rows(q, q, q), frozenset(), index, store, Config("t")
    )
    assert _matches(pairs) == [(outer.id, elsewhere.id), (inner.id, elsewhere.id)]


def test_candidates_below_the_embedding_threshold_are_dropped(index: VectorIndex) -> None:
    store = FakeStore()
    _build(index, store, [(NEAR, vec(1, 0.5)), (FAR, vec(0, 1))])
    new_f = _unit("src/x.ts", "g", 1, 10)
    config = Config("t", embedding_threshold=0.5)
    pairs = search([new_f], _rows(vec(1)), frozenset(), index, store, config)
    assert _matches(pairs) == [(new_f.id, NEAR.id)]


def test_a_unit_with_nothing_to_match_gives_no_pairs(index: VectorIndex) -> None:
    store = FakeStore()
    _build(index, store, [(OLD_F, vec(1))])
    new_f = _unit("src/a.ts", "f", 1, 11)
    pairs = search([new_f], _rows(vec(1)), frozenset({OLD_F.id}), index, store, Config("t"))
    assert pairs == ()
    assert search([], np.zeros((0, DIM), np.float32), frozenset(), index, store, Config("t")) == ()


def test_an_index_id_missing_from_the_store_raises(index: VectorIndex) -> None:
    index.add(Level.FUNCTION, [NEAR.id], _rows(vec(1)))
    with pytest.raises(StageError, match="not in the store"):
        search([OLD_F], _rows(vec(1)), frozenset(), index, FakeStore(), Config("t"))


def test_vectors_must_match_units_and_be_unit_length(index: VectorIndex) -> None:
    store = FakeStore()
    with pytest.raises(StageError, match="vectors for"):
        search([OLD_F], _rows(vec(1), vec(0, 1)), frozenset(), index, store, Config("t"))
    with pytest.raises(StageError, match="L2-normalised"):
        search([OLD_F], _rows(vec(1) * 3), frozenset(), index, store, Config("t"))


# --- with stage 1's exclusion set ----------------------------------------------------

BASE_A = """\
export function keep(xs: number[]): number {
  let s = 0;
  return s;
}

function drop(n: number): number {
  return n;
}
"""

# `keep` modified (line 2), `drop` deleted (lines 5-8).
HEAD_A = """\
export function keep(xs: number[]): number {
  let s = 1;
  return s;
}
"""

MOVER = """\
function mover(a: string): string {
  return a;
}
"""


def test_stage_one_exclusions_cover_modified_deleted_and_moved_units(
    index: VectorIndex,
) -> None:
    repo = FakeRepo(
        {
            "b": {"src/a.ts": BASE_A, "src/old.ts": MOVER, "src/same.ts": MOVER},
            "h": {"src/a.ts": HEAD_A, "src/new.ts": MOVER, "src/same.ts": MOVER},
        },
        {
            ("b", "h"): [
                FileDiff("src/a.ts", "src/a.ts", (Hunk(2, 1, 2, 1), Hunk(5, 4, 4, 0))),
                FileDiff("src/old.ts", "src/new.ts", ()),
            ]
        },
    )
    parser = FakeParser()
    diff = map_units(repo, parser, "b", "h")
    base_units = [u for path, src in repo.trees["b"].items() for u in parser.parse(path, src)]
    # Every base unit gets the same vector: only exclusions decide what may match.
    store = FakeStore()
    q = vec(1)
    _build(index, store, [(u, q) for u in base_units])
    checked = [u for u in diff.units if u.level is Level.FUNCTION]
    pairs = search(checked, _rows(*(q for _ in checked)), diff.excluded, index, store, Config("t"))
    assert {u.symbol for u in checked} == {"keep"}
    assert {p.match.id for p in pairs} == {"src/same.ts:mover:function:1-3"}
