"""The sweep's shared types, helpers, settings and the port method that lists a build
(ADR-0015)."""

import re
from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest
from fakes import FakeVectorIndex

from yotadiff.adapters.faiss_index import FaissVectorIndex
from yotadiff.model import (
    CandidateGroup,
    Confidence,
    Config,
    ConfigError,
    DeliberateCopy,
    DeliberateCount,
    GroupLayer,
    GroupReport,
    GroupStatus,
    Judgement,
    Level,
    LineRange,
    Pair,
    Scores,
    StageError,
    StatementNode,
    SweepResult,
    Unit,
    Verdict,
    config_from_mapping,
    function_of,
    named_nodes,
    path_excluded,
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


def judged(verdict: Verdict | None, new: Unit, match: Unit) -> Pair:
    j = None if verdict is None else Judgement(verdict, Confidence.HIGH, "use it", "same")
    return Pair(new, match, Scores(0.9), judgement=j)


NOT = Verdict.NOT_SIMILAR
A, B, C = unit("src/a.ts", "a"), unit("src/b.ts", "b"), unit("src/c.ts", "c")


def group(
    layer: GroupLayer = GroupLayer.COPIES, *, nodes: int = 30, best: float = 1.0
) -> CandidateGroup:
    pairs = (judged(None, B, A), judged(None, C, A))
    return CandidateGroup(layer, Level.FUNCTION, (A, B, C), A, pairs, nodes, best)


@pytest.mark.parametrize(
    ("layer", "verdicts", "status"),
    [
        (GroupLayer.NEAR_COPIES, [NOT, Verdict.EXTRACT_SHARED], GroupStatus.DELIVERED),
        (GroupLayer.COPIES, [Verdict.REUSE_EXISTING, None], GroupStatus.DELIVERED),
        (GroupLayer.COPIES, [Verdict.NOT_SIMILAR, None], GroupStatus.UNJUDGED),
        (GroupLayer.COPIES, [Verdict.INTENTIONAL, Verdict.INTENTIONAL], GroupStatus.INTENTIONAL),
        (
            GroupLayer.NEAR_COPIES,
            [Verdict.INTENTIONAL, Verdict.INTENTIONAL],
            GroupStatus.INTENTIONAL,
        ),
        (GroupLayer.COPIES, [Verdict.INTENTIONAL, Verdict.NOT_SIMILAR], GroupStatus.INTENTIONAL),
        (GroupLayer.COPIES, [Verdict.NOT_SIMILAR, Verdict.NOT_SIMILAR], GroupStatus.LEFT_OUT),
    ],
)
def test_a_group_status_follows_its_verdicts(
    layer: GroupLayer, verdicts: list[Verdict | None], status: GroupStatus
) -> None:
    pairs = tuple(judged(v, m, A) for v, m in zip(verdicts, (B, C), strict=True))
    assert GroupReport(group(layer), pairs).status is status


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


def test_the_report_lists_three_sections_and_counts_the_rest() -> None:
    delivered = GroupReport(group(), (judged(Verdict.REUSE_EXISTING, B, A), judged(None, C, A)))
    left = GroupReport(group(), (judged(NOT, B, A), judged(NOT, C, A)))
    entry = DeliberateCopy(("a/**", "b/**"), "why")
    result = SweepResult(
        "abc", "v1", ((Level.FUNCTION, 3), (Level.BLOCK, 0)), (delivered, left), 2, 3,
        (DeliberateCount(entry, 4, 1),),
    )  # fmt: skip
    doc = result.to_dict()
    assert doc["in_scope"] == {"function": 3, "block": 0}
    assert (doc["queue"], doc["judged_groups"], doc["calls"], doc["left_out"]) == (2, 2, 3, 1)
    [d] = doc["deliberate"]  # type: ignore[misc]
    assert d == {"paths": ["a/**", "b/**"], "reason": "why", "pairs": 4, "groups": 1}
    assert doc["intentional"] == doc["unjudged"] == []
    [g] = doc["delivered"]  # type: ignore[misc]
    assert g["centre"] == A.ref.to_dict() and len(g["members"]) == 3
    first, second = g["pairs"]
    assert first["verdict"] == "reuse_existing" and first["proposed_change"] == "use it"
    assert first["new_unit"]["file"] == "src/b.ts" and first["matched_ranges"] == []
    assert second == {
        "new_unit": C.ref.to_dict(), "match_unit": A.ref.to_dict(),
        "embedding_cosine": 0.9, "verdict": None,
    }  # fmt: skip


# --- settings --------------------------------------------------------------------------


def test_sweep_settings_default_to_step_1s_values_and_read_from_toml() -> None:
    c = Config("t")
    assert (c.sweep_copy_nodes, c.sweep_top_k, c.sweep_near_cut, c.sweep_judge_budget) == (
        20,
        10,
        0.85,
        300,
    )
    read = config_from_mapping({"version": "t", "sweep_near_cut": 1, "sweep_judge_budget": 0})
    assert read == Config("t", sweep_near_cut=1.0, sweep_judge_budget=0)


@pytest.mark.parametrize(
    "bad",
    [
        {"sweep_copy_nodes": 0},
        {"sweep_top_k": 0},
        {"sweep_near_cut": 1.5},
        {"sweep_near_cut": -1.5},
        {"sweep_judge_budget": -1},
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
