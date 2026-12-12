"""Stage 4, `search`: top-k at each level, exclusions before ranking, diff units against each
other (A3, F3). Each case runs against the fake index and the FAISS adapter."""

from collections.abc import Sequence
from dataclasses import replace
from typing import NoReturn

import numpy as np
import pytest
from fakes import FakeParser, FakeRepo, FakeStore, FakeVectorIndex
from fixtures import mr, vec

from toki.adapters.faiss_index import FaissVectorIndex
from toki.adapters.ts_parser import TypeScriptParser
from toki.model import (
    BuildKey,
    Change,
    Company,
    CompanyBasis,
    Config,
    Existing,
    FileDiff,
    Hunk,
    IndexInfo,
    Level,
    LineRange,
    MatchedRange,
    Pair,
    Proof,
    ProofForm,
    RangeSource,
    StageError,
    StatementRun,
    Token,
    TokenKind,
    Unit,
    Vector,
)
from toki.ports import Store, VectorIndex
from toki.stages.map_units import map_units
from toki.stages.prepare import prepare
from toki.stages.search import search

DIM = 8  # `vec`'s default width


def _unit(file: str, symbol: str, start: int, end: int, level: Level = Level.FUNCTION) -> Unit:
    return Unit(file, symbol, level, LineRange(start, end), f"{symbol}()")


def _rows(*vectors: Vector) -> Vector:
    return np.stack(vectors).astype(np.float32)


@pytest.fixture(params=["fake", "faiss"])
def index(request: pytest.FixtureRequest) -> VectorIndex:
    return FakeVectorIndex() if request.param == "fake" else FaissVectorIndex()


def _build(
    index: VectorIndex,
    store: Store,
    entries: Sequence[tuple[Unit, Vector]],
    hash_only: Sequence[Unit] = (),
) -> None:
    """Publish `entries` and `hash_only` as build `b` and choose it; index only `entries`."""
    published = [*(u for u, _ in entries), *hash_only]
    store.publish_build(IndexInfo("c", BuildKey("t", "e"), 0, 0, build="b"), published)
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


# --- hash proof (ADR-0017) ------------------------------------------------------------

# A cosine bar no hash pair below reaches: their vectors are orthogonal.
HASH = Config("t", hash_min_nodes=30, embedding_threshold=0.9, prompt_version="p4")


def _run(start: int, fp: str, nodes: int = 30, raw: str | None = None) -> StatementRun:
    return StatementRun(LineRange(start, start + 3), nodes, fp, raw or f"raw {fp}")


def _hashed(unit: Unit, *runs: StatementRun, **kw: object) -> Unit:
    return replace(unit, runs=runs, **kw)  # type: ignore[arg-type]


def _diff(unit: Unit, *runs: StatementRun, **kw: object) -> Unit:
    return _hashed(unit, *runs, change=kw.pop("change", Change.ADDED), **kw)


def _hash_search(
    diff: Sequence[Unit],
    indexed: Sequence[Unit] = (),
    excluded: frozenset[str] = frozenset(),
    config: Config = HASH,
    store: Store | None = None,
) -> list[Pair]:
    """Search `diff` against an index of `indexed`: every unit with a vector gets `vec(1)` in
    the diff and `vec(0, 0, 1)` in the index, so no cosine pair reaches `HASH`'s bar."""
    store = store or FakeStore()
    index = FakeVectorIndex()
    embedded = [(u, vec(0, 0, 1)) for u in indexed if not u.hash_only]
    _build(index, store, embedded, [u for u in indexed if u.hash_only])
    rows = [vec(1) for u in diff if not u.hash_only]
    vectors = _rows(*rows) if rows else np.zeros((0, DIM), np.float32)
    return list(search(diff, vectors, excluded, index, store, config))


def test_equal_runs_pair_two_functions_whatever_their_cosine() -> None:
    """A2, A6: an equal fingerprint pairs, with its proof and the runs' lines as ranges."""
    match = _hashed(NEAR, _run(5, "x"))
    new = _diff(_unit("src/x.ts", "g", 1, 20), _run(10, "x"))
    (pair,) = _hash_search([new], [match])
    assert (pair.new.id, pair.match.id) == (new.id, NEAR.id)
    assert pair.proof == Proof(ProofForm.VERBATIM, 1, mr((10, 13), (5, 8)))
    assert pair.matched_ranges == (MatchedRange(LineRange(10, 13), LineRange(5, 8)),)
    assert pair.ranges_source is RangeSource.PROOF
    assert pair.scores.embedding_cosine == pytest.approx(0.0)
    renamed = _hashed(NEAR, _run(5, "x", raw="other names"))
    proof = _hash_search([new], [renamed])[0].proof
    assert proof == Proof(ProofForm.RENAMED, 1, mr((10, 13), (5, 8)))


def test_a_run_under_the_node_floor_never_pairs() -> None:
    """A3, on either side; and with hash proof off nothing pairs by hash."""
    new = _diff(_unit("src/x.ts", "g", 1, 20), _run(10, "x"))
    assert _hash_search([new], [_hashed(NEAR, _run(5, "x", nodes=29))]) == []
    small = _diff(_unit("src/x.ts", "g", 1, 20), _run(10, "x", nodes=29))
    assert _hash_search([small], [_hashed(NEAR, _run(5, "x"))]) == []
    off = replace(HASH, hash_min_nodes=0)
    assert _hash_search([new], [_hashed(NEAR, _run(5, "x"))], config=off) == []


def test_with_hash_proof_off_the_store_is_not_asked() -> None:
    class NoRuns(FakeStore):
        def runs_by_fingerprint(self, fingerprints: object) -> NoReturn:
            raise AssertionError("looked up")

    new = _diff(_unit("src/x.ts", "g", 1, 20), _run(10, "x"))
    off = replace(HASH, hash_min_nodes=0)
    assert _hash_search([new], [NEAR], config=off, store=NoRuns()) == []


def test_hash_pairs_honour_exclusions_and_the_overlap_rule() -> None:
    """A4: no run of an excluded unit, or of a block of an excluded function; no pair of two
    diff functions in one file whose lines overlap."""
    old = _hashed(OLD_F, _run(2, "x"))
    old_block = _hashed(OLD_BLOCK, _run(3, "y"), parent=OLD_F.id)
    new = _diff(_unit("src/m.ts", "g", 1, 20), _run(10, "x"), _run(15, "y"))
    excluded = frozenset({OLD_F.id})
    assert _hash_search([new], [old, old_block], excluded) == []
    outer = _diff(_unit("src/x.ts", "a", 1, 20), _run(2, "z"))
    inner = _diff(_unit("src/x.ts", "b", 5, 9), _run(5, "z"))
    apart = _diff(_unit("src/y.ts", "c", 1, 9), _run(1, "z"))
    pairs = _hash_search([outer, inner, apart])
    assert _matches(pairs) == [(outer.id, apart.id), (inner.id, apart.id)]


def test_a_block_run_pairs_the_functions_it_sits_in() -> None:
    """Runs pair across levels; the pair is function to function (ADR-0017, decision 5)."""
    function = _hashed(NEAR)
    block = _hashed(OTHER_BLOCK, _run(3, "x"), parent=NEAR.id)
    new_f = _diff(_unit("src/x.ts", "g", 1, 20), _run(2, "x"))
    new_block = _diff(
        _unit("src/x.ts", "g.if@1", 8, 14, Level.BLOCK), _run(9, "w"), parent=new_f.id
    )
    other = _hashed(FAR, _run(1, "w"))
    pairs = _hash_search([new_f, new_block], [function, block, other])
    assert _matches(pairs) == [(new_f.id, NEAR.id), (new_f.id, FAR.id)]


def test_one_pair_a_bucket_and_at_most_the_cap_a_function() -> None:
    """A5: the nearest member of a bucket, the bucket's size in the proof; then the cap,
    largest run first."""
    bucket = [_hashed(_unit(f"src/{d}/m.ts", "m", 1, 10), _run(1, "x")) for d in "abc"]
    near = _hashed(_unit("src/x/other.ts", "m", 1, 10), _run(1, "x"))
    new = _diff(_unit("src/x/new.ts", "g", 1, 40), _run(1, "x"))
    (pair,) = _hash_search([new], [*bucket, near])
    assert pair.match.id == near.id and pair.proof == Proof(
        ProofForm.VERBATIM, 4, mr((1, 4), (1, 4))
    )
    sizes = [30, 50, 40, 35]
    many = [
        _hashed(_unit(f"src/m{i}.ts", "m", 1, 10), _run(1, f"f{i}", nodes=n))
        for i, n in enumerate(sizes)
    ]
    runs = [_run(1 + 5 * i, f"f{i}", nodes=n) for i, n in enumerate(sizes)]
    pairs = _hash_search([_diff(new, *runs)], many)
    assert [p.match.file for p in pairs] == ["src/m1.ts", "src/m2.ts", "src/m3.ts"]


def test_equal_runs_between_two_functions_make_one_pair() -> None:
    """Overlapping equal runs at one offset merge into one range; its form is verbatim only
    when every run in it is."""
    match = _hashed(NEAR, _run(5, "x"), _run(6, "y", raw="mine"), _run(20, "z"))
    new = _diff(_unit("src/x.ts", "g", 1, 40), _run(10, "x"), _run(11, "y"), _run(30, "z"))
    (pair,) = _hash_search([new], [match])
    assert pair.matched_ranges == (
        MatchedRange(LineRange(10, 14), LineRange(5, 9)),
        MatchedRange(LineRange(30, 33), LineRange(20, 23)),
    )
    assert pair.proof == Proof(ProofForm.RENAMED, 1, mr((10, 14), (5, 9)))  # z is apart


def test_the_proof_region_never_spans_code_between_two_equal_runs() -> None:
    """PR #43's review: two equal runs at one line offset with other code between them are
    two regions, and the judge is told only the one holding the largest run, its form decided
    by that region's runs alone."""
    a, b = _run(5, "a"), _run(11, "b", raw="other names")
    new = _diff(_unit("src/x.ts", "g", 1, 20), _run(2, "a"), _run(8, "b"))
    (pair,) = _hash_search([new], [_hashed(NEAR, a, b)])
    assert pair.matched_ranges == (mr((2, 5), (5, 8)), mr((8, 11), (11, 14)))
    assert pair.proof == Proof(ProofForm.VERBATIM, 1, mr((2, 5), (5, 8)))  # not 2-11
    bigger = _diff(new, _run(2, "a"), _run(8, "b", nodes=40))
    (pair,) = _hash_search([bigger], [_hashed(NEAR, a, replace(b, nodes=40))])
    assert pair.proof == Proof(ProofForm.RENAMED, 1, mr((8, 11), (11, 14)))


def test_same_shaped_statements_give_one_range_not_one_an_offset() -> None:
    """PR #43's review: when every run of both functions has one fingerprint, each run pairs
    with each, one region a line offset; a region inside another's new-side lines is
    dropped."""
    runs = [_run(line, "u") for line in range(2, 39)]  # 40 statements, 37 runs
    new = _diff(_unit("src/x.ts", "g", 1, 42), *runs)
    (pair,) = _hash_search([new], [_hashed(_unit("src/y.ts", "h", 1, 42), *runs)])
    assert pair.matched_ranges == (mr((2, 41), (2, 41)),)
    assert pair.proof is not None and pair.proof.region == mr((2, 41), (2, 41))


def test_a_modified_function_is_not_paired_for_a_copy_its_base_had() -> None:
    """A8's base rule (D13): the copy was already there."""
    base = _hashed(OLD_F, _run(2, "x"))
    copy = _hashed(NEAR, _run(5, "x"))
    excluded = frozenset({OLD_F.id})
    modified = _diff(_unit("src/a.ts", "f", 1, 11), _run(3, "x"), change=Change.MODIFIED)
    assert _hash_search([modified], [base, copy], excluded) == []
    fresh = _diff(_unit("src/a.ts", "f", 1, 11), _run(3, "x"), change=Change.MODIFIED)
    assert _matches(_hash_search([fresh], [copy], excluded)) == [(fresh.id, NEAR.id)]


def test_a_hash_pair_of_a_cosine_pair_is_merged_into_it() -> None:
    store = FakeStore()
    index = FakeVectorIndex()
    match = _hashed(NEAR, _run(5, "x"))
    _build(index, store, [(match, vec(1, 0.1))])
    new = _diff(_unit("src/x.ts", "g", 1, 20), _run(10, "x"))
    (pair,) = search([new], _rows(vec(1)), frozenset(), index, store, HASH)
    assert pair.proof is not None and pair.ranges_source is RangeSource.PROOF
    assert pair.scores.embedding_cosine == pytest.approx(float(vec(1) @ vec(1, 0.1)))


def test_hash_only_units_pair_by_hash_alone() -> None:
    """A9: a hash-only unit has no vector row, and its pair has no cosine."""
    new = _diff(_unit("src/x.ts", "g", 1, 4), _run(1, "x"), hash_only=True)
    match = _hashed(_unit("src/y.ts", "h", 1, 4), _run(1, "x"), hash_only=True)
    (pair,) = _hash_search([new], [match])
    assert pair.proof == Proof(ProofForm.VERBATIM, 1, mr((1, 4), (1, 4)))
    assert pair.scores.embedding_cosine is None
    added = _diff(_unit("src/z.ts", "k", 1, 20), _run(9, "x"))
    modified = _diff(_unit("src/y.ts", "m", 1, 20), _run(3, "x"), change=Change.MODIFIED)
    (pair,) = _hash_search([modified, added])
    assert (pair.new.id, pair.match.id) == (added.id, modified.id)
    assert pair.matched_ranges == (MatchedRange(LineRange(9, 12), LineRange(3, 6)),)
    assert pair.proof is not None and pair.proof.region == pair.matched_ranges[0]  # turned


def test_a_bucket_names_the_indexed_original_before_another_new_copy() -> None:
    """Two new copies of an indexed function in one diff each pair with the original, not
    with each other, though the other copy sits in the same file (ADR-0017, decision 6; the
    S6 trial on hono, where `mergePath` was never named; both copies there were hash-only)."""
    original = _hashed(_unit("src/client/utils.ts", "mergePath", 1, 10), _run(2, "x"))
    first = _diff(_unit("src/client/new.ts", "joinPath", 1, 4), _run(1, "x"), hash_only=True)
    second = _diff(_unit("src/client/new.ts", "mergePaths", 6, 9), _run(6, "x"), hash_only=True)
    pairs = _hash_search([first, second], [original])
    assert _matches(pairs) == [(first.id, original.id), (second.id, original.id)]
    assert [p.proof for p in pairs] == [
        Proof(ProofForm.VERBATIM, 2, mr((1, 4), (2, 5))),
        Proof(ProofForm.VERBATIM, 2, mr((6, 9), (2, 5))),
    ]


def _members(company: Company | None) -> list[tuple[str, bool]]:
    assert company is not None
    return [(m.unit.file, m.in_diff) for m in company.members]


def test_a_proven_pairs_company_is_the_bucket_proof_counts() -> None:
    """The abstractions design, 2.1: every function of the bucket, the match first, nearest
    the new unit first, with the run they share; its count is the proof's bucket."""
    bucket = [_hashed(_unit(f"src/{d}/m.ts", "m", 1, 10), _run(2, "x")) for d in "cab"]
    near = _hashed(_unit("src/x/other.ts", "m", 1, 10), _run(2, "x"))
    new = _diff(_unit("src/x/new.ts", "g", 1, 40), _run(7, "x"))
    (pair,) = _hash_search([new], [*bucket, near])
    company = pair.company
    assert company is not None and pair.proof is not None
    assert company.basis is CompanyBasis.RUN and company.count == pair.proof.bucket == 4
    assert _members(company) == [
        ("src/x/other.ts", False),
        ("src/a/m.ts", False),
        ("src/b/m.ts", False),
        ("src/c/m.ts", False),
    ]
    assert company.run == mr((7, 10), (2, 5))
    assert (company.files, company.modules, company.at_least) == (4, 4, False)


def test_a_proven_pair_named_the_other_way_sees_its_company_from_its_new_unit() -> None:
    """Two diff functions: the bucket was found from the modified one, the pair names the
    added one as new, so the modified one is the member and the run turns round."""
    added = _diff(_unit("src/z.ts", "k", 1, 20), _run(9, "x"))
    modified = _diff(_unit("src/y.ts", "m", 1, 20), _run(3, "x"), change=Change.MODIFIED)
    (pair,) = _hash_search([modified, added])
    assert pair.new.id == added.id
    assert _members(pair.company) == [("src/y.ts", True)]
    assert pair.company is not None and pair.company.run == mr((9, 12), (3, 6))


def test_a_turned_proven_pairs_company_leaves_out_a_function_nested_in_its_new_unit() -> None:
    """PR #82's review: the bucket found from the modified function held a block nested in
    the added one; seen from the added one, the overlap rule drops it, whatever the diff's
    order."""
    m = _diff(_unit("src/y.ts", "m", 1, 20), _run(3, "x"), change=Change.MODIFIED)
    a = _diff(_unit("src/x.ts", "a", 1, 20), _run(12, "x"))
    b = _diff(_unit("src/x.ts", "b", 5, 9), _run(5, "x"))
    for units in ([m, a, b], [a, b, m]):
        pair = next(p for p in _hash_search(units) if {p.new.id, p.match.id} == {a.id, m.id})
        assert pair.new.id == a.id
        assert _members(pair.company) == [("src/y.ts", True)]
        assert pair.proof is not None and pair.proof.bucket == 1


def test_a_cosine_pair_merged_with_a_hash_pair_takes_its_company() -> None:
    store = FakeStore()
    index = FakeVectorIndex()
    match = _hashed(NEAR, _run(5, "x"))
    _build(index, store, [(match, vec(1, 0.1))])
    new = _diff(_unit("src/x.ts", "g", 1, 20), _run(10, "x"))
    (pair,) = search([new], _rows(vec(1)), frozenset(), index, store, HASH)
    assert pair.company is not None and pair.company.basis is CompanyBasis.RUN
    assert _members(pair.company) == [(NEAR.file, False)]


def test_a_cosine_pairs_company_is_the_new_units_other_hits(index: VectorIndex) -> None:
    """Best first, less the match; `at_least` when the hits filled `top_k`."""
    store = FakeStore()
    third = _unit("src/d.ts", "third", 1, 10)
    _build(index, store, [(NEAR, vec(1, 0.1)), (FAR, vec(1, 0.2)), (third, vec(1, 0.3))])
    new_f = _unit("src/x.ts", "g", 1, 10)
    full = Config("t", top_k=2, embedding_threshold=0.5)
    first, second = search([new_f], _rows(vec(1)), frozenset(), index, store, full)
    assert _members(first.company) == [(FAR.file, False)]
    assert _members(second.company) == [(NEAR.file, False)]
    assert first.company is not None and first.company.at_least
    assert first.company.basis is CompanyBasis.HITS and first.company.run is None
    room = Config("t", top_k=5, embedding_threshold=0.5)
    pairs = search([new_f], _rows(vec(1)), frozenset(), index, store, room)
    assert _members(pairs[0].company) == [(FAR.file, False), ("src/d.ts", False)]
    assert pairs[0].company is not None and not pairs[0].company.at_least


TWIN_CALLBACKS = """\
export function twin(ids: string[]) {
  ids.forEach((id) => {
    const row = cache.get(id) ?? fetchRow(id, { retries: 3, timeout: 500 })
    const name = row.name.trim().toLowerCase()
    if (!name) { throw new Error(`empty name for ${id}`) }
    index.set(name, { id, row, seen: Date.now() })
  })
  ids.forEach((id) => {
    const row = cache.get(id) ?? fetchRow(id, { retries: 3, timeout: 500 })
    const name = row.name.trim().toLowerCase()
    if (!name) { throw new Error(`empty name for ${id}`) }
    index.set(name, { id, row, seen: Date.now() })
  })
}
"""


def test_two_callbacks_of_one_function_never_pair_by_hash() -> None:
    # `twin` has two statements and no run of its own; its callbacks hold equal runs. A run
    # belongs to its function (ADR-0017, decision 1), so the two are one function's runs.
    config = replace(HASH, callback_blocks=True)
    units = prepare(TypeScriptParser().parse("src/twin.ts", TWIN_CALLBACKS), config)
    assert [u.symbol for u in units] == ["twin", "twin.callback@1", "twin.callback@2"]
    pairs = _hash_search([replace(u, change=Change.ADDED) for u in units], config=config)
    assert [p.proof for p in pairs if p.proof is not None] == []


# --- `existing`: a unit near both sides (the abstractions design, 2.2 and stage 2) ----

NEAR_BOTH = Config("t", embedding_threshold=0.8)


def _calling(unit: Unit, *names: str) -> Unit:
    """`unit` with tokens that call each of `names`: `name ( )`."""
    kinds = (TokenKind.IDENTIFIER, TokenKind.OTHER, TokenKind.OTHER)
    tokens = [Token(t, k, 0, 0) for n in names for t, k in zip((n, "(", ")"), kinds, strict=True)]
    return replace(unit, tokens=tuple(tokens))


def _pair_with(pairs: Sequence[Pair], match: Unit) -> Pair:
    return next(p for p in pairs if p.match.id == match.id)


def _candidates(pair: Pair) -> list[str] | None:
    return None if pair.existing is None else [e.unit.file for e in pair.existing]


def test_a_unit_near_both_sides_is_a_pairs_existing_candidate(index: VectorIndex) -> None:
    """Near the new unit and, by a search on the match's vector, near the match: a candidate,
    with both scores. Near only one side is not. On a cosine pair it is in the company."""
    store = FakeStore()
    match = _unit("src/m.ts", "m", 1, 10)
    helper = _unit("src/h.ts", "h", 1, 10)
    only_new = _unit("src/n.ts", "n", 1, 10)  # 0.84 to the new unit, 0.51 to the match
    only_match = _unit("src/o.ts", "o", 1, 10)  # 0.64 to the new unit, 0.92 to the match
    vectors = {match: vec(1, 0.5), helper: vec(1, 0.1), only_new: vec(1, -0.65)}
    _build(index, store, [*vectors.items(), (only_match, vec(1, 1.2))])
    new = _unit("src/x.ts", "g", 1, 10)
    pairs = search([new], _rows(vec(1)), frozenset(), index, store, NEAR_BOTH)
    (found,) = _pair_with(pairs, match).existing or ()
    assert found == Existing(helper.ref, found.score_new, found.score_match, in_company=True)
    assert found.score_new == pytest.approx(float(vec(1) @ vec(1, 0.1)), abs=1e-5)
    assert found.score_match == pytest.approx(float(vec(1, 0.5) @ vec(1, 0.1)), abs=1e-5)
    assert _candidates(_pair_with(pairs, only_new)) == []


def test_f_b74ca9c0s_shape_names_no_existing_unit() -> None:
    """The negative (the design, 2.2): two experiment scripts repeat the same calls, and
    `pipeline.using_build` looks like them from the new script's side, but its body (two
    locks, `find_build`, `make()`) is not what the match does, so it is under the cut from
    the match's. Search alone cannot tell this case from a positive when both scores clear
    the cut; the importability check (`unknown` here) is `merge_emit`'s."""
    store, index = FakeStore(), FakeVectorIndex()
    match = _unit("experiments/e2_compare.py", "load", 1, 30)
    using_build = _unit("src/toki/pipeline.py", "using_build", 1, 12)
    _build(index, store, [(match, vec(1, 0.4)), (using_build, vec(1, -0.7))])
    new = _unit("experiments/e4_floor.py", "load", 1, 30)
    pairs = search([new], _rows(vec(1)), frozenset(), index, store, NEAR_BOTH)
    assert _candidates(_pair_with(pairs, match)) == []


def test_a_proven_pairs_bucket_members_are_not_candidates() -> None:
    """Each is one more copy of the run, not a helper; a unit outside the bucket is, and it
    is not in the pair's company."""
    store, index = FakeStore(), FakeVectorIndex()
    match = _hashed(NEAR, _run(5, "x"))
    copy = _hashed(_unit("src/o.ts", "o", 1, 10), _run(2, "x"))
    helper = _unit("src/h.ts", "h", 1, 10)
    _build(index, store, [(match, vec(1, 0.1)), (copy, vec(1, 0.2)), (helper, vec(1, 0.15))])
    new = _diff(_unit("src/x.ts", "g", 1, 20), _run(10, "x"))
    pairs = search([new], _rows(vec(1)), frozenset(), index, store, HASH)
    pair = _pair_with(pairs, match)
    assert pair.proof is not None and _members(pair.company) == [
        (NEAR.file, False),
        ("src/o.ts", False),
    ]
    assert pair.existing is not None
    assert [(e.unit.file, e.in_company) for e in pair.existing] == [("src/h.ts", False)]


def test_a_function_both_sides_call_is_not_a_candidate(index: VectorIndex) -> None:
    """One that only the match calls stays: the new unit may have re-written it inline."""
    store = FakeStore()
    match = _calling(_unit("src/m.ts", "m", 1, 10), "shared", "inline")
    shared = _unit("src/s.ts", "Util.shared", 1, 10)
    inline = _unit("src/i.ts", "inline", 1, 10)
    _build(index, store, [(match, vec(1, 0.3)), (shared, vec(1, 0.1)), (inline, vec(1, 0.2))])
    new = _calling(_unit("src/x.ts", "g", 1, 10), "shared")
    pairs = search([new], _rows(vec(1)), frozenset(), index, store, NEAR_BOTH)
    assert _candidates(_pair_with(pairs, match)) == ["src/i.ts"]


def test_a_block_pair_and_a_pair_with_a_hash_only_side_get_no_candidates() -> None:
    store, index = FakeStore(), FakeVectorIndex()
    _build(index, store, [(OTHER_BLOCK, vec(1, 0.1)), (NEAR, vec(1, 0.2))])
    block = _unit("src/x.ts", "g.if@1", 2, 5, Level.BLOCK)
    (pair,) = search([block], _rows(vec(1)), frozenset(), index, store, NEAR_BOTH)
    assert pair.existing is None
    new = _diff(_unit("src/x.ts", "g", 1, 4), _run(1, "x"), hash_only=True)
    match = _hashed(_unit("src/y.ts", "h", 1, 4), _run(1, "x"), hash_only=True)
    (pair,) = _hash_search([new], [match])
    assert pair.existing is None
    whole = _diff(_unit("src/x.ts", "g", 1, 20), _run(10, "x"))
    (pair,) = _hash_search([whole], [match])
    assert pair.existing is None


def test_a_diff_function_is_never_a_candidate_but_may_be_a_side(index: VectorIndex) -> None:
    """A function the diff adds is not indexed. A pair of two diff functions searches on
    its match's own vector."""
    store = FakeStore()
    helper = _unit("src/h.ts", "h", 1, 10)
    _build(index, store, [(helper, vec(1, 0.3))])
    a = replace(_unit("src/a.ts", "a", 1, 10), change=Change.ADDED)
    b = replace(_unit("src/b.ts", "b", 1, 10), change=Change.ADDED)
    pairs = search([a, b], _rows(vec(1), vec(1, 0.1)), frozenset(), index, store, NEAR_BOTH)
    assert _candidates(_pair_with(pairs, b)) == ["src/h.ts"]
    assert _candidates(_pair_with(pairs, helper)) == []  # b, near both, is not indexed


def test_at_most_three_candidates_nearest_the_new_unit_first_in_one_search() -> None:
    class Counting(FakeVectorIndex):
        def __init__(self) -> None:
            super().__init__()
            self.calls: list[int] = []

        def search(
            self, level: Level, queries: Vector, k: int, exclude: frozenset[str]
        ) -> Sequence[Sequence[object]]:  # type: ignore[override]
            self.calls.append(len(queries))
            return super().search(level, queries, k, exclude)

    store, index = FakeStore(), Counting()
    match = _unit("src/m.ts", "m", 1, 10)
    helpers = [_unit(f"src/h{i}.ts", "h", 1, 10) for i in range(5)]
    weights = [0.3, 0.1, 0.1, 0.2, 0.25]  # h1 and h2 tie: by id
    _build(
        index,
        store,
        [(match, vec(1, 0.15)), *((h, vec(1, w)) for h, w in zip(helpers, weights, strict=True))],
    )
    new = _unit("src/x.ts", "g", 1, 10)
    pairs = search([new], _rows(vec(1)), frozenset(), index, store, NEAR_BOTH)
    assert _candidates(_pair_with(pairs, match)) == ["src/h1.ts", "src/h2.ts", "src/h3.ts"]
    assert index.calls == [1, len(pairs)]  # the function level, then one row a pair
