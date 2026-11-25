"""The arms, cost and Gate 2 of the fragment comparison (`experiments/fragment_options.py`)."""

from dataclasses import replace
from pathlib import Path
from typing import Any

import numpy as np
import pytest
from fakes import FakeEmbedder, FakeJudge, FakeParser, FakeStore, FakeVectorIndex
from fakes.parser import toy_ts_units
from fixtures import GitFixture
from test_fragment_retrieval import _case, _row
from test_pipeline import CONFIG, FORMAT_NAME, SUM_PRICES, reuse_sum_prices

from experiments import fragment_options as fo
from experiments import runner
from experiments.fragment_retrieval import Harness, Ranked
from yotadiff.adapters.git_repo import GitRepo
from yotadiff.model import UNIT_LEVELS, Change, Level, LineRange, Pair, Scores, Unit
from yotadiff.pipeline import load_build
from yotadiff.stages.prepare import prepare

V1 = replace(CONFIG, embedding_threshold=0.65)  # `top_k` is 10


def _function(statements: int, start: int = 1) -> Unit:
    body = "".join(f"  step{i}(a, {i})\n" for i in range(statements))
    (unit,) = toy_ts_units("src/a.ts", "\n" * (start - 1) + f"function f(a) {{\n{body}}}\n")
    return unit


HOST = "".join(
    ["export function host(q) {\n", *(f"  const v{i} = q.read({i})\n" for i in range(7)), "}\n"]
)


# --- Windows -------------------------------------------------------------------------------


@pytest.mark.parametrize(("n", "stride", "count"), [(5, 1, 0), (6, 1, 2), (9, 1, 5), (9, 2, 3)])
def test_a_function_gives_the_windows_of_its_stride(n: int, stride: int, count: int) -> None:
    unit = _function(n)
    out = list(fo.windows(unit, stride))

    assert len(out) == count and len({w.id for w in out}) == count
    assert [w.lines.start for w in out] == [2 + stride * i for i in range(count)]
    assert all(len(w.lines) == 5 and w.parent == unit.id for w in out)


def test_a_windows_code_tokens_and_statements_are_its_own() -> None:
    unit = _function(7, start=11)
    w = list(fo.windows(unit, 1))[1]

    assert w.lines == LineRange(13, 17)
    assert w.code == "\n".join(f"  step{i}(a, {i})" for i in range(1, 6))
    assert [w.code[s.start : s.end] for s in w.statements] == [
        f"step{i}(a, {i})" for i in range(1, 6)
    ]
    assert len(w.tokens) == 5 * 6 and all(w.code[t.start : t.end] == t.text for t in w.tokens)


def test_windows_are_cut_from_functions_alone_and_prepared() -> None:
    unit = _function(6)
    out = fo.windows_of([unit, replace(unit, level=Level.BLOCK)], 1, V1)

    assert len(out) == 2 and all(w.fingerprint for w in out)
    assert {fo.function_id(w) for w in out} == {unit.id} and fo.function_id(unit) == unit.id


# --- Candidate lists -----------------------------------------------------------------------


def test_hits_give_each_query_its_best_units_without_the_excluded() -> None:
    queries = [_function(6), _function(6, start=20)]
    known = {i: replace(_function(6), symbol=i) for i in ("x", "y", "z")}
    index = FakeVectorIndex()
    eye = np.eye(3, dtype=np.float32)
    index.add(Level.FUNCTION, ["x", "y", "z"], eye)
    vectors = np.array([[0.9, 0.5, 0.1], [0.1, 0.5, 0.9]], dtype=np.float32)

    out = fo.hits(index, Level.FUNCTION, queries, vectors, 2, frozenset({"x"}), known)

    assert [[p.match.symbol for p in r.pairs] for r in out] == [["y", "z"], ["z", "y"]]
    assert all(r.unit is q and r.pairs[0].new is q for r, q in zip(out, queries, strict=True))
    assert out[1].pairs[0].scores.embedding_cosine == pytest.approx(0.9)


@pytest.fixture
def world(tmp_path: Path) -> tuple[fo.Options, str]:
    """Index: `sumPrices` (7 statements), `host` (7), `formatName` (5). The patch renames a
    variable of `host` and adds `orderTotal`, a copy of `sumPrices`."""
    fx = GitFixture(tmp_path / "repo")
    files = {"src/cart/total.ts": SUM_PRICES, "src/host.ts": HOST, "src/f.ts": FORMAT_NAME}
    for path, text in files.items():
        fx.write(path, text)
    base = fx.commit("base")
    fx.write("src/host.ts", HOST.replace("v1", "renamed"))
    fx.write("src/orders/sum.ts", SUM_PRICES.replace("sumPrices", "orderTotal"))
    patch = fx._git("diff", base, fx.commit("plant")) + "\n"
    store = FakeStore()
    ports = runner.Ports(
        GitRepo(fx.root), FakeParser(), FakeEmbedder(), FakeVectorIndex(), store,
        FakeJudge(reuse_sum_prices),
    )  # fmt: skip
    info = runner.ensure_index(runner.Dataset("toy", 1, base, ()), ports, V1)
    transform = store.get_transform(V1.version)
    assert transform is not None
    load_build(ports.index, store, info)
    parsed = [u for path, text in files.items() for u in ports.parser.parse(path, text)]
    indexed = prepare(parsed, V1)
    return fo.Options.build(Harness(ports, V1, transform, fx.root, info, indexed)), patch


def test_the_arms_lists_of_a_patch(world: tuple[fo.Options, str]) -> None:
    options, patch = world
    assert len(options.index_windows) == 4  # two each of `sumPrices` and `host`

    _, arms = options.ranked(patch, "case")

    # `orderTotal` is all changed; of `host`'s three windows, two touch the changed line.
    starts = [(w.file, w.lines.start) for w in (r.unit for r in arms["b"])]
    assert sorted(starts) == [
        ("src/host.ts", 2), ("src/host.ts", 3),
        ("src/orders/sum.ts", 2), ("src/orders/sum.ts", 3), ("src/orders/sum.ts", 4),
    ]  # fmt: skip
    assert len(arms["a"]) == 2 * len(arms["b"])  # one list per level
    assert {p.match.level for r in arms["a"] for p in r.pairs} == set(UNIT_LEVELS)
    # The old `host` is excluded, with its windows: the renamed ones equal them, normalised.
    matched = {a: {p.match.file for r in arms[a] for p in r.pairs} for a in ("a", "b", "d")}
    assert all("src/host.ts" not in files for files in matched.values())
    assert matched["d"] == {"src/cart/total.ts"}
    assert sum(len(r.pairs) for r in arms["d"]) == 3
    assert [r.unit.symbol for r in arms["c10"]] == ["host"]  # `orderTotal` is added


def test_the_aligned_lists_keep_their_order_and_take_the_alignments_score(
    world: tuple[fo.Options, str],
) -> None:
    options = world[0]
    by_symbol = {u.symbol: u for u in options.h.indexed}
    host, other = by_symbol["host"], by_symbol["formatName"]
    first, second = (replace(u, change=Change.MODIFIED) for u in (host, other))
    added, block = replace(host, change=Change.ADDED), replace(first, level=Level.BLOCK)
    lists = [(first, other, host), (added, other), (block, other), (second, other, host)]

    out = options._aligned(
        [Ranked(u, tuple(Pair(u, m, Scores(0.7)) for m in ms)) for u, *ms in lists]
    )

    assert [r.unit for r in out] == [first, second]
    assert all([p.match for p in r.pairs] == [other, host] for r in out)
    scores = [[p.scores.embedding_cosine for p in r.pairs] for r in out]
    assert scores[0][1] == scores[1][0] == pytest.approx(1.0)
    assert max(scores[0][0], scores[1][1]) < 0.7


# --- Cost ----------------------------------------------------------------------------------


def test_the_cost_merges_by_function_at_the_best_score(world: tuple[fo.Options, str]) -> None:
    options, _ = world
    new, match = _function(7), replace(_function(7), file="src/b.ts")
    other = replace(match, file="src/c.ts")
    block = replace(match, symbol="f.if@1", level=Level.BLOCK, parent=match.id)
    w1, w2, _ = fo.windows(new, 1)

    def listed(unit: Unit, *scored: tuple[Unit, float]) -> Ranked:
        return Ranked(unit, tuple(Pair(unit, m, Scores(s)) for m, s in scored))

    arms = {arm: [] for arm in fo.GRIDS} | {
        "v1": [listed(new, (other, 0.7), (match, 0.3))],
        "a": [
            listed(w1, (match, 0.7), (other, 0.9), (other, 0.49)),
            listed(w2, (block, 0.8), (other, 0.6)),
        ],
        "b": [listed(w1, *[(other, 0.6)] * 10, (match, 0.9))],  # the 11th is cut
        "c50": [listed(new, (match, 0.3), (other, 0.29))],
    }  # fmt: skip
    row = options.cost("set", "x", arms, names := {})

    to = {m.file: f"{names[new.id]}>{names[m.id]}" for m in (match, other)}
    assert row["v1"] == [to["src/c.ts"]]  # at v1's own cuts
    assert row["arms"]["a"] == {to["src/b.ts"]: 0.8, to["src/c.ts"]: 0.9}
    assert row["arms"]["b"] == {to["src/c.ts"]: 0.6}
    assert row["arms"]["c50"] == {to["src/b.ts"]: 0.3}
    assert [fo.added(row, "a", t) for t in (0.5, 0.8, 0.85)] == [1, 1, 0]  # v1's left out


def _cost(*scores: float, name: str = "s") -> dict[str, Any]:
    pairs = {f"0>{i}": s for i, s in enumerate(scores, 1)}
    return {"set": name, "id": "x", "v1": [], "arms": dict.fromkeys(fo.GRIDS, pairs)}


def test_each_sets_cost_rows_carry_its_directory_and_are_saved_as_it_completes(
    world: tuple[fo.Options, str],
) -> None:
    options, patch = world
    region = runner.Region("src/host.ts", LineRange(1, 9))
    reimpl = runner.Dataset("reimpl", 1, options.h.base, (runner.Case("c1", patch, region, None),))
    costs: list[dict[str, Any]] = []
    saved: list[tuple[str, int]] = []

    fo.cost_sets(
        options, {"reimpl-v1": reimpl, "reimpl-v2": reimpl}, {}, costs,
        lambda name: saved.append((name, len(costs))),
    )  # fmt: skip

    assert [(r["set"], r["id"]) for r in costs] == [("reimpl-v1", "c1"), ("reimpl-v2", "c1")]
    assert saved == [("reimpl-v1", 1), ("reimpl-v2", 2)]
    assert fo.partial_path(Path("runs/v1.json")) == Path("runs/v1.partial.json")


@pytest.mark.parametrize(
    ("n", "median", "p90"), [(1, 0, 0), (10, 4.5, 8), (11, 5, 9), (20, 9.5, 17)]
)
def test_the_cost_of_a_set_is_its_median_and_nearest_rank_p90(
    n: int, median: float, p90: int
) -> None:
    rows = [_cost(*[0.9] * i) for i in reversed(range(n))]

    assert fo.cost_of(rows, "a", 0.5) == {"patches": n, "median": median, "p90": p90}


def test_the_operating_cut_is_the_lowest_with_a_median_of_five() -> None:
    costs = [_cost(*[0.95] * 5, 0.72, name=s) for s in ("s", "t")]
    out = fo.summarise([], costs, V1)

    assert out["arms"]["a"]["operating_cut"] == 0.75  # six pairs up to 0.7
    assert out["arms"]["a"]["by_cut"]["0.7"]["added"]["median"] == 6
    assert set(out["arms"]["a"]["by_cut"]["0.7"]["added_by_set"]) == {"s", "t"}
    out = fo.summarise([], [_cost(*[1.0] * 6)], V1)
    assert out["arms"]["a"]["operating_cut"] is None and out["gate"]["outcome"] == "none"


# --- Survival and the gate -----------------------------------------------------------------


def _armed(a: list[Any], v1: list[Any], a_control: Any = (), v1_control: Any = (), **k: Any) -> Any:
    arms = {"a": (a, a_control), "v1": (v1, v1_control)}
    return _case([]) | k | {"arms": {n: {"plant": p, "control": c} for n, (p, c) in arms.items()}}


def test_survival_is_of_the_arm_alone_or_with_v1s_pairs() -> None:
    cases = [
        _armed([_row(0.8)], []),
        _armed([_row(0.79), _row(0.9, 11)], [_row(0.65)], shape="inline", sub_blocks=1),
        _armed([], [_row(0.64)]),
        _armed([_row(0.9)], [], statements=3),
    ]

    def at(arm: str | None, v1: bool, reading: str = "i") -> tuple[int, int]:
        s = fo.survival(cases, V1, arm, 0.8, v1)[reading]["all"]
        return s["found"], s["n"]

    assert (at("a", False), at(None, True), at("a", True)) == ((1, 3), (1, 3), (2, 3))
    assert at("a", True, "ii") == (1, 2)  # the case with a sub-block is out
    by = fo.survival(cases, V1, "a", 0.8, True)["i"]
    assert by["by_shape"]["inline"]["found"] == 1 and by["by_band"]["5-9"]["n"] == 3


def test_a_control_found_by_either_takes_its_case_out_of_the_union() -> None:
    cases = [
        _armed([_row(0.9)], [], a_control=[_row(0.8)]),
        _armed([_row(0.9)], [], v1_control=[_row(0.7)]),
        _armed([_row(0.9)], [], a_control=[_row(0.7)], v1_control=[_row(0.6)]),
    ]

    def excluded(arm: str | None, v1: bool) -> int:
        return int(fo.survival(cases, V1, arm, 0.8, v1)["i"]["all"]["excluded"])

    assert (excluded("a", False), excluded(None, True), excluded("a", True)) == (1, 1, 2)


def _gate(**found: int) -> dict[str, Any]:
    """Gate 2 with each arm's cases found of 100; an arm left out has no cut."""

    def arm(f: int | None) -> dict[str, Any]:
        at = {"union": {"ii": {"all": {"n": 100, "found": f}}}}
        return {"operating_cut": None if f is None else 0.7, "by_cut": {"0.7": at}}

    out: dict[str, Any] = fo.gate({k: arm(found.get(k)) for k in fo.ELIGIBLE})
    return out


@pytest.mark.parametrize(
    ("found", "outcome"),
    [
        ({"a": 60, "b": 80, "c10": 70}, "b"),
        ({"a": 75, "b": 80}, "a"),  # 5 points is within
        ({"a": 74, "b": 80}, "b"),
        ({"b": 80, "c50": 80}, "b"),  # a tie goes to the earlier arm
        ({"a": 50, "b": 40}, "a"),
        ({"a": 49, "b": 49}, "none"),
        ({"a": 47, "b": 51}, "a"),  # D11 tests the best arm's 50%, not `a`'s
        ({}, "none"),
    ],
)
def test_the_gate(found: dict[str, int], outcome: str) -> None:
    out = _gate(**found)

    assert out["outcome"] == outcome
    assert out["no_cut"] == [a for a in fo.ELIGIBLE if a not in found]
