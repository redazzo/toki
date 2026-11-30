"""The sweep's grouping stage: scope, copy groups, near-copy groups and their star pairs
(ADR-0015; spec A2-A5)."""

import random
from typing import Any

import numpy as np
import pytest

from yotadiff.model import (
    CandidateGroup,
    Config,
    GroupLayer,
    Level,
    LineRange,
    StageError,
    StatementNode,
    Unit,
    Vector,
    function_of,
)
from yotadiff.stages.group import group, in_scope

CONFIG = Config(version="t", exclude_globs=("**/docs/**",))


def unit(
    file: str,
    symbol: str = "f",
    *,
    level: Level = Level.FUNCTION,
    statements: int = 5,
    nodes: int = 5,
    line: int = 1,
    **kw: Any,
) -> Unit:
    stmts = (StatementNode("s", LineRange(line, line), 0, 1, nodes=nodes),) * statements
    fields: dict[str, object] = {"statements": stmts, "fingerprint": f"fp-{file}-{symbol}", **kw}
    return Unit(file, symbol, level, LineRange(line, line + 9), "code", **fields)  # type: ignore[arg-type]


def block(fn: Unit, n: int, **kw: Any) -> Unit:
    kw = {"statements": 3, "nodes": 8, **kw}
    return unit(fn.file, f"{fn.symbol}#{n}", level=Level.BLOCK, parent=fn.id, line=n, **kw)


def vec(*xs: float) -> Vector:
    return np.array(xs, dtype=np.float32)


def at(cos: float) -> Vector:
    """A unit vector at cosine `cos` to (1, 0, 0)."""
    return vec(cos, float(np.sqrt(1 - cos * cos)), 0.0)


def ids(g: CandidateGroup) -> list[str]:
    return [u.symbol for u in g.members]


def run(units: list[Unit], vectors: dict[str, Vector]) -> tuple[CandidateGroup, ...]:
    groups, _ = group(units, vectors, CONFIG)
    return groups


# --- scope (A2) ------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("u", "inside"),
    [
        (unit("src/a.ts"), True),
        (unit("pkg/x/src/a.ts"), True),  # a root at any depth
        (unit("docs/src/a.ts"), False),  # under a root, but an exclude glob
        (unit("lib/a.ts"), False),
        (unit("src/a.ts", statements=4), False),  # under min_statements
        (unit("src/a.ts", "f#1", level=Level.BLOCK, statements=3), True),
        (unit("src/a.ts", "f#1", level=Level.BLOCK, statements=2), False),
        (unit("src/a.ts", "w", level=Level.WINDOW), False),  # windows are never judged
    ],
)
def test_scope(u: Unit, inside: bool) -> None:
    assert in_scope(u, CONFIG) is inside


# --- copy groups (A3) --------------------------------------------------------------------


def copies(*files: str, nodes: int = 5, fp: str = "same", **kw: Any) -> list[Unit]:
    return [unit(f, f"f{i}", nodes=nodes, fingerprint=fp, **kw) for i, f in enumerate(files)]


def test_equal_fingerprints_over_the_node_floor_in_two_functions_are_a_copy_group() -> None:
    us = copies("src/a.ts", "src/b.ts", "pkg/src/c.ts")  # 25 nodes each
    us.append(unit("src/d.ts", "small", nodes=3, fingerprint="tiny"))
    us.append(unit("src/e.ts", "small2", nodes=3, fingerprint="tiny"))  # 15 nodes: too small
    vectors = {u.id: vec(1, 0, 0) for u in us[:3]} | {us[3].id: vec(0, 1, 0)}
    vectors[us[4].id] = vec(0, 0, 1)
    (g,) = run(us, vectors)
    assert g.layer is GroupLayer.COPIES and g.level is Level.FUNCTION
    assert ids(g) == ["f2", "f0", "f1"]  # by id: pkg/ sorts first
    assert g.nodes == 25 and g.best_cosine == pytest.approx(1)


def test_out_of_scope_units_join_no_group() -> None:
    us = copies("src/a.ts", "docs/src/b.ts", "lib/c.ts")
    assert run(us, {u.id: vec(1, 0) for u in us}) == ()


def test_equal_blocks_of_one_function_are_no_copy_group() -> None:
    fn = unit("src/a.ts")
    us = [fn, block(fn, 1, fingerprint="b"), block(fn, 2, fingerprint="b")]
    assert run(us, {u.id: vec(1, 0) for u in us}) == ()


def test_a_block_group_inside_one_function_group_is_folded_into_it() -> None:
    f, g = copies("src/a.ts", "src/b.ts")
    h = unit("src/c.ts", "h")
    inside = [block(f, 1, fingerprint="b"), block(g, 1, fingerprint="b")]
    outside = [block(f, 2, fingerprint="c"), block(h, 2, fingerprint="c")]
    us = [f, g, h, *inside, *outside]
    vectors = {u.id: vec(1, 0) for u in (f, g, *inside)} | {u.id: vec(0, 1) for u in (h, *outside)}
    groups = run(us, vectors)
    assert [(x.level, ids(x)) for x in groups] == [
        (Level.FUNCTION, ["f0", "f1"]),
        (Level.BLOCK, ["f0#2", "h#2"]),
    ]


# --- near-copy groups (A4) ---------------------------------------------------------------


def test_mutual_neighbours_at_the_cut_join_into_one_near_copy_group() -> None:
    a, b, c, d = (unit(f"src/{s}.ts", s) for s in "abcd")
    vectors = {a.id: at(1.0), b.id: at(0.95), c.id: at(0.9), d.id: vec(0, 0, 1)}
    (g,) = run([a, b, c, d], vectors)
    assert g.layer is GroupLayer.NEAR_COPIES and g.nodes == 0
    assert ids(g) == ["a", "b", "c"]  # b-c is ~0.99, a-c 0.9: all linked; d is far
    assert g.best_cosine == pytest.approx(max(0.95, float(at(0.95) @ at(0.9))), abs=1e-5)


def test_a_pair_below_the_cut_or_outside_the_top_k_is_no_near_copy() -> None:
    a, b = unit("src/a.ts", "a"), unit("src/b.ts", "b")
    assert run([a, b], {a.id: at(1.0), b.id: at(0.8)}) == ()
    narrow = Config(version="t", sweep_top_k=1)
    c = unit("src/c.ts", "c")
    # a's nearest is b and b's nearest is c: a-b is not mutual at k=1, b-c is.
    vectors = {a.id: at(1.0), b.id: at(0.96), c.id: at(0.86)}
    (g,), _ = group([a, b, c], vectors, narrow)
    assert ids(g) == ["b", "c"]


def test_units_of_one_copy_group_are_not_also_a_near_copy_group() -> None:
    us = copies("src/a.ts", "src/b.ts")
    (g,) = run(us, {us[0].id: at(1.0), us[1].id: at(0.99)})
    assert g.layer is GroupLayer.COPIES


def test_two_units_of_one_function_are_never_near_copies_of_each_other() -> None:
    fn = unit("src/a.ts")
    b1, b2 = block(fn, 1), block(fn, 2)
    assert run([fn, b1, b2], {u.id: vec(1, 0) for u in (fn, b1, b2)}) == ()


def test_exact_copies_do_not_crowd_a_near_variant_out_of_the_top_k() -> None:
    us = copies(*(f"src/c{i:02}.ts" for i in range(12)))  # more copies than sweep_top_k
    variant = unit("src/v.ts", "v")
    vectors = {u.id: at(1.0) for u in us} | {variant.id: at(0.95)}
    groups = run([*us, variant], vectors)
    assert [g.layer for g in groups] == [GroupLayer.COPIES, GroupLayer.NEAR_COPIES]
    assert variant in groups[1].members
    # the copy group already covers the copies: the near-copy group pairs only the variant
    assert [{p.new.id, p.match.id} - {groups[1].centre.id} for p in groups[1].pairs] == [
        {variant.id}
    ]


def test_small_equal_blocks_of_two_copied_functions_are_no_near_copy() -> None:
    f, g = copies("src/a.ts", "src/b.ts")
    small = [block(fn, 1, statements=5, nodes=2, fingerprint="b") for fn in (f, g)]  # 10 nodes
    us = [f, g, *small]
    (grp,) = run(us, {u.id: vec(1, 0) for u in us})
    assert (grp.layer, grp.level) == (GroupLayer.COPIES, Level.FUNCTION)


# --- centre, star pairs, orientation and queue (A5) --------------------------------------


def test_the_centre_has_the_highest_summed_cosine_and_pairs_with_each_member() -> None:
    a, b, c = (unit(f"src/{s}.ts", s) for s in "abc")
    vectors = {a.id: at(1.0), b.id: at(0.95), c.id: at(0.9)}
    (g,) = run([a, b, c], vectors)
    assert g.centre == b
    assert {(p.new.symbol, p.match.symbol) for p in g.pairs} == {("b", "a"), ("c", "b")}
    for p in g.pairs:
        cosine = float(vectors[p.new.id] @ vectors[p.match.id])
        assert p.scores.embedding_cosine == pytest.approx(cosine, abs=1e-5)


def test_a_group_holding_two_blocks_of_one_function_never_pairs_them() -> None:
    f, g = unit("src/a.ts", "f"), unit("src/b.ts", "g")
    f1, f2, g1 = (block(fn, n, fingerprint="b") for fn, n in ((f, 1), (f, 2), (g, 1)))
    us = [f, g, f1, f2, g1]
    vectors = {f.id: vec(0, 1, 0), g.id: vec(0, 0, 1), f1.id: vec(1, 0, 0), f2.id: vec(1, 0, 0)}
    vectors[g1.id] = vec(1, 0.1, 0)
    (grp,) = run(us, vectors)
    assert ids(grp) == ["f#1", "f#2", "g#1"]
    for p in grp.pairs:
        assert function_of(p.new) != function_of(p.match)
    assert len(grp.pairs) == (1 if grp.centre in (f1, f2) else 2)


def test_new_is_the_unexported_unit_else_the_later_id() -> None:
    a, b = unit("src/a.ts", "a", exported=False), unit("src/b.ts", "b", exported=True)
    (g,) = run([a, b], {a.id: at(1.0), b.id: at(0.95)})
    (p,) = g.pairs
    assert (p.new, p.match) == (a, b)
    a2 = unit("src/a.ts", "a", exported=True)
    (g,) = run([a2, b], {a2.id: at(1.0), b.id: at(0.95)})
    assert g.pairs[0].new == b  # both exported: the later id


def test_a_block_takes_its_functions_exported() -> None:
    f = unit("src/a.ts", "f", exported=True, fingerprint="x")
    g = unit("src/b.ts", "g", exported=False, fingerprint="y")
    fb, gb = block(f, 1), block(g, 1)
    us = [f, g, fb, gb]
    vectors = {f.id: vec(1, 0), g.id: vec(0, 1), fb.id: at(1.0), gb.id: at(0.95)}
    (grp,) = run(us, vectors)
    assert grp.pairs[0].new == gb


def test_groups_come_in_queue_order_and_the_same_every_run() -> None:
    big = copies("src/a.ts", "src/b.ts", nodes=10, fp="big")
    small = copies("src/c.ts", "src/d.ts", nodes=5, fp="small")
    near = [unit("src/e.ts", "e"), unit("src/f.ts", "f")]
    us = [*small, *near, *big]
    vectors = {u.id: vec(1, 0, 0) for u in big} | {u.id: vec(0, 1, 0) for u in small}
    vectors |= {near[0].id: vec(0, 0, 1), near[1].id: vec(0, 0.3, 1)}
    groups = run(us, vectors)
    assert [(g.layer, g.nodes) for g in groups] == [
        (GroupLayer.COPIES, 50),
        (GroupLayer.COPIES, 25),
        (GroupLayer.NEAR_COPIES, 0),
    ]
    random.Random(1).shuffle(us)
    assert run(us, vectors) == groups


def test_an_in_scope_unit_without_a_vector_fingerprint_or_node_count_stops_the_stage() -> None:
    a, b = unit("src/a.ts", "a"), unit("src/b.ts", "b")
    with pytest.raises(StageError, match="no vector"):
        run([a, b], {a.id: at(1.0)})
    with pytest.raises(StageError, match="fingerprint"):
        run([a, unit("src/b.ts", "b", fingerprint=None)], {a.id: at(1.0), b.id: at(1.0)})
    counted = StatementNode("s", LineRange(1, 1), 0, 1)
    old = Unit(
        "src/b.ts",
        "b",
        Level.FUNCTION,
        LineRange(1, 10),
        "code",
        (),
        (counted,) * 5,
        fingerprint="z",
    )
    with pytest.raises(StageError, match="node count"):
        run([a, old], {a.id: at(1.0), old.id: at(1.0)})
