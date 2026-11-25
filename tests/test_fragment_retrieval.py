"""What stage 4 finds of copied fragments (`experiments/fragment_retrieval.py`)."""

from dataclasses import replace
from pathlib import Path
from typing import Any

import numpy as np
import pytest
from fakes import FakeEmbedder, FakeJudge, FakeParser, FakeStore, FakeVectorIndex
from fixtures import GitFixture
from test_pipeline import CONFIG, FORMAT_NAME, SUM_PRICES, reuse_sum_prices

from experiments import fragment_retrieval as fr
from experiments import runner
from yotadiff.adapters.git_repo import GitRepo
from yotadiff.model import UNIT_LEVELS, Change, Config, Level, LineRange, Pair, Scores, Unit
from yotadiff.pipeline import load_build
from yotadiff.stages.prepare import prepare
from yotadiff.stages.search import search

DIM = 6


def _unit(symbol: str, i: int, level: Level = Level.FUNCTION) -> Unit:
    lines = LineRange(i * 10 + 1, i * 10 + 9)
    return Unit("src/a.ts", symbol, level, lines, symbol, change=Change.ADDED)


def _random(n: int, rng: np.random.Generator) -> np.ndarray[Any, Any]:
    v = rng.normal(size=(n, DIM)) + 0.8  # shifted, so most cosines are positive
    out: np.ndarray[Any, Any] = (v / np.linalg.norm(v, axis=1, keepdims=True)).astype(np.float32)
    return out


@pytest.mark.parametrize("seed", range(5))
@pytest.mark.parametrize("top_k", [1, 3, 10])
def test_offline_cuts_give_the_pairs_of_a_real_search(seed: int, top_k: int) -> None:
    """With more diff units than `top_k`, so pairs of two diff units fill slots, at both
    levels, some of them tied (equal vectors)."""
    rng = np.random.default_rng(seed)
    store, index = FakeStore(), FakeVectorIndex()
    for level in UNIT_LEVELS:
        old = [replace(_unit(f"old{level}{i}", i, level), file="src/b.ts") for i in range(20)]
        store.put_units(old)
        index.add(level, [u.id for u in old], _random(20, rng))
    units = [_unit(f"n{level}{i}", i, level) for level in UNIT_LEVELS for i in range(6)]
    vectors = _random(12, rng)
    vectors[1] = vectors[0]
    config = Config("t", top_k=top_k, embedding_threshold=0.5)
    wide = replace(config, top_k=50, embedding_threshold=0.0)

    ranked = fr.rank(units, search(units, vectors, frozenset(), index, store, wide))
    real = search(units, vectors, frozenset(), index, store, config)

    assert real
    kept = fr.apply_cuts(ranked, top_k, 0.5)
    assert fr.check_offline(kept, real, "case", ranked, top_k) is False
    with pytest.raises(RuntimeError, match="case: offline cuts differ"):
        fr.check_offline(kept[1:], real, "case", ranked, top_k)


def _tied(*cosines: float) -> tuple[fr.Ranked, list[Pair]]:
    u = _unit("new", 0)
    pairs = [Pair(u, _unit(f"m{i}", i + 1), Scores(s)) for i, s in enumerate(cosines)]
    return fr.Ranked(u, tuple(pairs)), pairs


def test_an_equal_score_swap_at_the_boundary_is_a_tie() -> None:
    ranked, (a, b, c) = _tied(0.9, 0.8, 0.8)

    assert fr.check_offline([a, b], [a, c], "case", [ranked], 2) is True


@pytest.mark.parametrize(
    ("cosines", "real", "top_k"),
    [
        ((0.9, 0.9, 0.8, 0.7), (1, 2), 2),  # at the boundary, but for an unequal score
        ((0.9, 0.8, 0.8), (0,), 2),  # fewer pairs
        ((0.9, 0.8, 0.8), (0, 1, 2), 2),  # more pairs
        ((0.9, 0.8), (0,), 2),  # fewer, and the list is not cut
    ],
)
def test_any_other_difference_still_raises(
    cosines: tuple[float, ...], real: tuple[int, ...], top_k: int
) -> None:
    ranked, pairs = _tied(*cosines)

    with pytest.raises(RuntimeError, match="offline cuts differ"):
        fr.check_offline(pairs[:top_k], [pairs[i] for i in real], "case", [ranked], top_k)


def test_a_swap_away_from_the_boundary_or_of_another_unit_still_raises() -> None:
    ranked, (a, b, c, _) = _tied(0.9, 0.9, 0.8, 0.7)
    with pytest.raises(RuntimeError):  # the same score, but not the last one kept
        fr.check_offline([a, c], [b, c], "case", [ranked], 3)
    ranked, (a, b, c) = _tied(0.9, 0.8, 0.8)
    with pytest.raises(RuntimeError):
        fr.check_offline([a, b], [a, replace(c, new=_unit("x", 9))], "case", [ranked], 2)
    with pytest.raises(RuntimeError):
        block = replace(c, new=replace(c.new, level=Level.BLOCK))
        fr.check_offline([a, b], [a, block], "case", [ranked], 2)


def test_a_diff_unit_sharing_an_index_units_id_is_told_apart() -> None:
    store, index = FakeStore(), FakeVectorIndex()
    u, peer = _unit("f", 0), _unit("g", 1)
    twin = replace(peer)
    store.put_units([twin])
    index.add(Level.FUNCTION, [twin.id], np.eye(DIM, dtype=np.float32)[:1])
    vectors = np.eye(DIM, dtype=np.float32)[[0, 1]]
    config = Config("t", top_k=50, embedding_threshold=0.0)

    first, second = fr.rank(
        [u, peer], search([u, peer], vectors, frozenset(), index, store, config)
    )

    assert [p.match is twin for p in first.pairs] == [True, False]  # the index unit, then the peer
    assert len(second.pairs) == 2  # the peer's own list holds the pair search reported once


def _row(cosine: float, rank: int = 1, level: str = "function", **extra: Any) -> dict[str, Any]:
    return {"cosine": cosine, "rank": rank, "level": level, "inside": False, **extra}


def _case(
    plant: list[Any], control: list[Any] | None = None, band: str = "5-9", **extra: Any
) -> dict[str, Any]:
    return {
        "id": "f", "shape": "run", "length": 5, "statements": 5, "sub_blocks": 0,
        "host_band": band, "checked": True, "indexed": True, "plant": plant,
        "control": control or [], "plant_pairs": 4, "control_pairs": 2,
    } | extra  # fmt: skip


def test_a_found_control_takes_its_case_out_of_the_count() -> None:
    out = fr.score([_case([_row(0.9)]), _case([_row(0.9)], [_row(0.9)]), _case([])], 10, 0.65)

    assert (out["n"], out["found"], out["excluded"], out["survival"]) == (2, 1, 1, 0.5)
    # The same cuts apply to the control: at 0.95 it is not found, nor is its case.
    assert fr.score([_case([_row(0.9)], [_row(0.9)])], 10, 0.95)["n"] == 1


def test_a_pair_survives_only_both_cuts_and_a_miss_says_which_failed() -> None:
    cases = [
        _case([_row(0.65, 10)]),
        _case([_row(0.64)]),
        _case([_row(0.9, 11), _row(0.3)]),
        _case([]),
        _case([], checked=False),
        _case([], indexed=False),
    ]
    out = fr.score(cases, 10, 0.65)

    assert out["found"] == 1
    assert out["misses"] == {
        "below cut": 1, "outside top 10": 1, "outside top 50": 1, "dropped by F4": 2,
    }  # fmt: skip


def test_the_kind_is_the_widest_surviving_pair() -> None:
    inside = _row(0.9, level="block", inside=True)

    assert fr.kind([inside]) == "block inside"
    assert fr.kind([inside, _row(0.9, inside=True)]) == "function inside"
    assert fr.kind([inside, _row(0.9, level="block")]) == "block"
    assert fr.kind([inside, _row(0.9, level="block"), _row(0.9)]) == "function"


def test_a_split_part_counts_only_its_own_pairs() -> None:
    case = _case([_row(0.9, parts=[0])], parts_checked=[True, False])

    assert fr.score([case], 10, 0.65, part=0)["found"] == 1
    assert fr.score([case], 10, 0.65, part=1)["misses"] == {"dropped by F4": 1}
    assert not fr.isolated(case)
    assert fr.isolated(_case([])) and not fr.isolated(_case([], sub_blocks=1))


def test_the_wilson_interval() -> None:
    assert fr.wilson(9, 10) == [0.596, 0.982]
    assert fr.wilson(0, 0) is None


def test_the_gate_stops_only_when_every_band_of_ten_cases_passes() -> None:
    hit, lost = _case([_row(0.9)]), _case([])
    ten = [hit] * 9 + [lost]  # exactly 90%

    assert fr.gate(ten, 10, 0.65)["outcome"] == "stop"
    short = [_case([], band="20+")] * 9  # too few to decide
    assert fr.gate(ten + short, 10, 0.65)["outcome"] == "stop"
    out = fr.gate([*ten, *short, _case([], band="20+")], 10, 0.65)
    assert (out["outcome"], out["failing"]) == ("go on", ["20+"])
    # Excluded cases do not count towards ten.
    out = fr.gate([lost] * 9 + [_case([_row(0.9)], [_row(0.9)])], 10, 0.65)
    assert out["outcome"] == "undecided"


def test_the_summary_keeps_three_statement_cases_out_of_the_gate() -> None:
    cases = [_case([_row(0.9)]) for _ in range(10)]
    cases += [_case([], length=3, statements=3) for _ in range(10)]

    out = fr.summarise(cases, 10, 0.65)

    assert out["gate"]["i"]["bands"]["5-9"]["n"] == 10 and out["readings_agree"]
    assert out["three_statements"]["run"]["found"] == 0
    assert out["median_pairs"] == {"plant": 4, "control": 2}


def test_a_patch_is_measured_against_its_control(tmp_path: Path) -> None:
    fx = GitFixture(tmp_path / "repo")
    fx.write("src/cart/total.ts", SUM_PRICES)
    fx.write("src/util/format.ts", FORMAT_NAME)
    base = fx.commit("base")
    copy = SUM_PRICES.replace("sumPrices", "orderTotal")
    fx.write("src/orders/sum.ts", copy)
    patch = fx._git("diff", base, fx.commit("plant")) + "\n"
    store = FakeStore()
    ports = runner.Ports(
        GitRepo(fx.root), FakeParser(), FakeEmbedder(), FakeVectorIndex(), store,
        FakeJudge(reuse_sum_prices),
    )  # fmt: skip
    info = runner.ensure_index(runner.Dataset("toy", 1, base, ()), ports, CONFIG)
    transform = store.get_transform(CONFIG.version)
    assert transform is not None
    load_build(ports.index, store, info)
    parsed = ports.parser.parse("src/cart/total.ts", SUM_PRICES)
    harness = fr.Harness(
        ports, CONFIG, transform, fx.root, info, tuple(prepare(parsed, CONFIG))
    )  # fmt: skip
    planted = {"file": "src/orders/sum.ts", "lines": [1, 10]}
    original = {"file": "src/cart/total.ts", "lines": [1, 10]}
    part = {"file": "src/orders/sum.ts", "lines": [10, 10]}
    raw = {
        "id": "f1", "shape": "split", "length": 5, "statements": 5, "sub_blocks": 0,
        "host_band": "new", "original": original, "planted": planted,
        "parts": [{"original": original, "planted": p} for p in (planted, part)],
        "control": {"planted": {"file": "src/elsewhere.ts", "lines": [1, 10]}},
    }  # fmt: skip

    out = harness.measure(raw, patch, patch)

    best = max(out["plant"], key=lambda r: r["cosine"])
    assert best["cosine"] == 1.0 and best["rank"] == 1 and best["inside"]
    assert best["match"].startswith("src/cart/total.ts:sumPrices")
    assert out["control"] == []  # the control's region is not where the copy is
    assert out["checked"] and out["indexed"] and out["parts_checked"] == [True, True]
    assert out["plant_pairs"] == out["control_pairs"] > 0
    function = next(r for r in out["plant"] if r["level"] == "function")
    assert function["parts"] == [0, 1]
