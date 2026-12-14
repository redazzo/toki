"""The sweep's shared types, helpers, settings and the port method that lists a build
(ADR-0015)."""

import re
from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest
from fakes import FakeVectorIndex

from toki.adapters.faiss_index import FaissVectorIndex
from toki.model import (
    CandidateGroup,
    Config,
    ConfigError,
    DeliberateCopy,
    DeliberateCount,
    GroupLayer,
    Level,
    LineRange,
    Pair,
    Scores,
    StageError,
    StatementNode,
    SweepResult,
    Unit,
    config_from_mapping,
    function_of,
    named_nodes,
    path_excluded,
    roll_up,
    under_root,
)

# --- scope roots at any depth (A2) -----------------------------------------------------


@pytest.mark.parametrize(
    ("path", "below"),
    [
        ("src/a.ts", "a.ts"),
        ("pkg/x/src/a.ts", "a.ts"),
        ("p/src/q/src/r/a.ts", "q/src/r/a.ts"),  # the leftmost root
        ("docs/src/a.ts", "a.ts"),  # under a root; an exclude glob drops it (below)
        ("lib/a.ts", None),
        ("a/srcs/b.ts", None),
        ("src", None),  # a root is a directory, never the file
    ],
)
def test_a_root_matches_a_directory_at_any_depth(path: str, below: str | None) -> None:
    assert under_root(path, ("src",)) == below


def test_roots_of_several_segments_and_the_shortest_on_a_tie() -> None:
    assert under_root("x/packages/api/a.ts", ("lib", "packages/api/")) == "a.ts"
    assert under_root("lib/a.ts", ("packages/api",)) is None
    assert under_root("src/core/a.ts", ("src/core", "src")) == "core/a.ts"
    assert path_excluded("docs/src/a.ts", ("**/docs/**",))


# --- unit helpers ------------------------------------------------------------------------


def unit(file: str, symbol: str = "f", *, level: Level = Level.FUNCTION, **kw: object) -> Unit:
    stmts = (StatementNode("s", LineRange(1, 1), 0, 1, nodes=7),) * 3
    fields: dict[str, object] = {"statements": stmts, "fingerprint": f"fp-{symbol}", **kw}
    return Unit(file, symbol, level, LineRange(1, 9), "code", **fields)  # type: ignore[arg-type]


def test_function_of_and_named_nodes() -> None:
    f = unit("src/a.ts")
    block = unit("src/a.ts", "f#1", level=Level.BLOCK, parent=f.id)
    assert function_of(f) == f.id and function_of(block) == f.id
    assert named_nodes(f) == 21
    old = replace(f, statements=(StatementNode("s", LineRange(1, 1), 0, 1),))
    with pytest.raises(ValueError, match="node count"):
        named_nodes(old)


# --- deliberate copies, groups and the report --------------------------------------------


def test_a_deliberate_copy_covers_two_files_under_two_different_globs() -> None:
    entry = DeliberateCopy(("src/adapter/**", "adapters/*/src/**"), "deprecated core adapters")
    assert entry.covers("src/adapter/bun/x.ts", "adapters/bun/src/x.ts")
    assert entry.covers("adapters/bun/src/x.ts", "src/adapter/bun/x.ts")
    assert not entry.covers("src/adapter/bun/x.ts", "src/adapter/deno/x.ts")  # one glob
    assert not entry.covers("src/adapter/bun/x.ts", "src/other.ts")


def paired(new: Unit, match: Unit) -> Pair:
    return Pair(new, match, Scores(0.9))


A, B, C = unit("src/a.ts", "a"), unit("src/b.ts", "b"), unit("src/c.ts", "c")


def group(
    layer: GroupLayer = GroupLayer.COPIES, *, nodes: int = 30, best: float = 1.0
) -> CandidateGroup:
    pairs = (paired(B, A), paired(C, A))
    return CandidateGroup(layer, Level.FUNCTION, (A, B, C), A, pairs, nodes, best)


def test_group_id_is_stable_and_follows_the_code_not_the_lines() -> None:
    g = group()
    assert re.fullmatch(r"g-copies-[0-9a-f]{16}", g.group_id)
    moved = replace(g, members=(A, replace(B, lines=LineRange(20, 28)), C))
    assert moved.group_id == g.group_id
    assert replace(g, members=(A, replace(B, fingerprint="x"), C)).group_id != g.group_id
    with pytest.raises(StageError, match="fingerprint"):
        _ = replace(g, members=(replace(A, fingerprint=None),)).group_id


def test_the_queue_puts_copies_by_size_before_near_copies_by_cosine() -> None:
    big, small = group(nodes=90), group(nodes=25)
    near = GroupLayer.NEAR_COPIES
    close, far = group(near, nodes=0, best=0.97), group(near, nodes=0, best=0.86)
    assert sorted([far, small, close, big], key=lambda g: g.rank) == [big, small, close, far]


def test_the_report_lists_every_group_with_its_pairs_cosines_and_no_verdict() -> None:
    entry = DeliberateCopy(("a/**", "b/**"), "why")
    result = SweepResult(
        "abc", "v1", "model-x", ((Level.FUNCTION, 3), (Level.BLOCK, 0)), (group(), group()),
        (DeliberateCount(entry, 4, 1),), ((Level.FUNCTION, 3), (Level.BLOCK, 0)),
    )  # fmt: skip
    doc = result.to_dict({"time_budget_s": 60})
    assert list(doc)[:5] == [
        "status",
        "commit",
        "config_version",
        "config_overrides",
        "embedding_model",
    ]
    assert doc["status"] == "ok" and doc["embedding_model"] == "model-x"
    assert doc["in_scope"] == {"function": 3, "block": 0}
    [d] = doc["deliberate"]  # type: ignore[misc]
    assert d == {"paths": ["a/**", "b/**"], "reason": "why", "pairs": 4, "groups": 1}
    first, _ = doc["groups"]  # type: ignore[misc]
    assert first["centre"] == A.ref.to_dict() and len(first["members"]) == 3
    assert first["pairs"][1] == {
        "new_unit": C.ref.to_dict(), "match_unit": A.ref.to_dict(), "embedding_cosine": 0.9,
    }  # fmt: skip
    empty = SweepResult("abc", "v1", "model-x", (), (), built=((Level.FUNCTION, 0),))
    assert empty.status == "nothing_to_index"


def grouped(*members: Unit, pairs: tuple[Pair, ...] | None = None) -> CandidateGroup:
    """A group of `members` centred on the first, with `pairs` (by default each other member
    against the centre)."""
    centre, *rest = members
    if pairs is None:
        pairs = tuple(paired(m, centre) for m in rest)
    return CandidateGroup(GroupLayer.COPIES, centre.level, members, centre, pairs, 30, 1.0)


def findings(*groups: CandidateGroup) -> list[object]:
    return roll_up(groups)["findings"]  # type: ignore[return-value]


def at(
    file: str,
    symbol: str,
    start: int,
    end: int,
    level: Level = Level.FUNCTION,
    parent: str | None = None,
) -> Unit:
    return replace(unit(file, symbol, level=level, parent=parent), lines=LineRange(start, end))


def test_the_roll_up_merges_nested_groups_and_lists_shared_places() -> None:
    f, g = at("src/x.ts", "f", 10, 40), at("src/y.ts", "g", 10, 40)
    whole = grouped(f, g)  # a whole-function group
    inner = grouped(at("src/x.ts", "f.if@1", 12, 20, Level.BLOCK), at("src/z.ts", "h", 1, 9))
    other = grouped(at("src/x.ts", "k", 50, 60), at("src/w.ts", "k", 1, 9))
    alone = grouped(at("src/v.ts", "v", 1, 9), at("src/u.ts", "u", 1, 9))
    ids = [r.group_id for r in (whole, inner, other, alone)]
    doc = roll_up((other, whole, alone, inner))
    assert doc["findings"] == [
        {"groups": [ids[0], ids[1]]},  # the block lies inside f: one finding, most groups first
        {"groups": [ids[2]]},
        {"groups": [ids[3]]},
    ]
    # x.ts holds two findings, the first by its lead; a finding counts once in a file.
    assert doc["places"] == [{"file": "src/x.ts", "findings": [ids[0], ids[2]]}]


def test_the_roll_up_keeps_apart_groups_in_one_file_that_share_no_lines() -> None:
    a = grouped(at("src/x.ts", "a", 1, 9), at("src/y.ts", "a", 1, 9))
    b = grouped(at("src/x.ts", "b", 10, 19), at("src/y.ts", "b", 10, 19))
    ids = [a.group_id, b.group_id]
    assert roll_up((a, b)) == {
        "findings": [{"groups": [ids[0]]}, {"groups": [ids[1]]}],
        "places": [
            {"file": "src/x.ts", "findings": ids},
            {"file": "src/y.ts", "findings": ids},
        ],
    }
    assert roll_up(()) == {"findings": [], "places": []}


def test_the_roll_up_merges_a_chain_of_nested_groups() -> None:
    f, g = at("src/x.ts", "f", 10, 40), at("src/y.ts", "g", 10, 40)
    block = at("src/y.ts", "g.if@1", 12, 20, Level.BLOCK)
    a = grouped(f, at("src/z.ts", "h", 1, 9))
    b = grouped(f, g)  # nests with a through f
    c = grouped(block, at("src/w.ts", "k", 1, 9))  # nests with b through g, not with a
    ids = [r.group_id for r in (a, b, c)]
    assert findings(a, b, c) == [{"groups": ids}]


def test_the_roll_up_keeps_apart_units_that_only_touch_on_a_line() -> None:
    a = grouped(at("src/x.ts", "f.if@1", 10, 20, Level.BLOCK), at("src/y.ts", "g", 1, 9))
    b = grouped(at("src/x.ts", "f.else@2", 20, 30, Level.BLOCK), at("src/z.ts", "h", 1, 9))
    assert len(findings(a, b)) == 2


def test_a_member_in_the_centres_function_counts_for_its_group() -> None:
    f, g = at("src/x.ts", "f", 1, 40), at("src/y.ts", "g", 1, 9)
    twin = at("src/x.ts", "f.if@2", 20, 30, Level.BLOCK, parent=f.id)  # unpaired, in f
    centre = at("src/x.ts", "f.if@1", 5, 15, Level.BLOCK, parent=f.id)
    own = grouped(centre, twin, g, pairs=(paired(g, centre),))
    assert len(findings(own, grouped(twin, at("src/z.ts", "h", 1, 9)))) == 1


def test_the_report_rolls_up_every_group() -> None:
    a, b = group(), grouped(at("src/v.ts", "v", 1, 9), at("src/u.ts", "u", 1, 9))
    doc = SweepResult("abc", "v1", "m", (), (a, b)).to_dict()
    assert doc["roll_up"] == {
        "findings": [{"groups": [a.group_id]}, {"groups": [b.group_id]}],
        "places": [],
    }


# --- settings --------------------------------------------------------------------------


def test_sweep_settings_default_to_step_1s_values_and_read_from_toml() -> None:
    c = Config("t")
    assert (c.sweep_copy_nodes, c.sweep_top_k, c.sweep_near_cut) == (20, 10, 0.85)
    read = config_from_mapping({"version": "t", "sweep_near_cut": 1, "sweep_judge_budget": 0})
    assert read == Config("t", sweep_near_cut=1.0)  # the judge budget is ignored (ADR-0027)


@pytest.mark.parametrize(
    "bad",
    [
        {"sweep_copy_nodes": 0},
        {"sweep_top_k": 0},
        {"sweep_near_cut": 1.5},
        {"sweep_near_cut": -1.5},
    ],
)
def test_sweep_settings_out_of_range_are_refused(bad: dict[str, object]) -> None:
    with pytest.raises(ConfigError, match=next(iter(bad))):
        Config("t", **bad)  # type: ignore[arg-type]


# --- VectorIndex.ids --------------------------------------------------------------------


@pytest.mark.parametrize("make", [FakeVectorIndex, FaissVectorIndex])
def test_ids_lists_a_level_in_the_order_added(make: type) -> None:
    index = make()
    x = np.eye(3, dtype=np.float32)
    index.add(Level.FUNCTION, ["b", "a"], x[:2])
    index.add(Level.FUNCTION, ["c"], x[2:])
    assert list(index.ids(Level.FUNCTION)) == ["b", "a", "c"]
    assert list(index.ids(Level.BLOCK)) == []


def test_ids_after_load_are_the_builds(tmp_path: Path) -> None:
    index = FaissVectorIndex(tmp_path)
    index.add(Level.BLOCK, ["x", "y"], np.eye(2, dtype=np.float32))
    index.save("b1")
    index.add(Level.BLOCK, ["z"], np.ones((1, 2), dtype=np.float32))
    loaded = FaissVectorIndex(tmp_path)
    loaded.load("b1")
    assert list(loaded.ids(Level.BLOCK)) == ["x", "y"]
