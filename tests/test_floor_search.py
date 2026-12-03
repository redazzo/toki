"""The floor scoring on the real copied fragments (`experiments/floor_search.py`)."""

from dataclasses import replace
from pathlib import Path
from typing import Any

from fakes import FakeEmbedder, FakeJudge, FakeParser, FakeStore, FakeVectorIndex
from fixtures import GitFixture
from test_pipeline import CONFIG, FORMAT_NAME, SUM_PRICES, reuse_sum_prices

from experiments import floor_search as fs
from experiments import runner
from yotadiff import pipeline
from yotadiff.adapters.git_repo import GitRepo
from yotadiff.model import LineRange, TransformKind

# Four statements: under floor 5, kept at floor 4.
SHORT = """export function {name}(user) {{
  const id = user.id.trim()
  const key = cache.key(id)
  store.touch(key, {n})
  return store.read(key)
}}
"""

SCALE = """export function scale(points, factor) {
  const out = []
  const origin = points[0]
  const dx = origin.x * factor
  const dy = origin.y * factor
  out.push({ x: dx, y: dy })
  return out
}
"""


def _repo(root: Path) -> tuple[GitFixture, str, str]:
    """A base with three long functions and two short ones that differ only in name, and a head that
    copies the first short one into a new file."""
    fx = GitFixture(root)
    fx.write("src/cart/total.ts", SUM_PRICES)
    fx.write("src/util/format.ts", FORMAT_NAME)
    fx.write("src/util/scale.ts", SCALE)
    fx.write("src/a/short.ts", SHORT.format(name="shortA", n=1))
    fx.write("src/b/short.ts", SHORT.format(name="shortB", n=1))
    base = fx.commit("base")
    fx.write("src/c/copy.ts", SHORT.format(name="shortCopy", n=1))
    return fx, base, fx.commit("head")


def _harness(fx: GitFixture, base: str, arm: str) -> Any:
    # Raw bag-of-tokens vectors: whitening fitted on five functions would set every pair
    # apart, and only near-copies pass the cut.
    plain = replace(CONFIG, transform=TransformKind.NONE, embedding_threshold=0.9)
    config = fs.arm_config(plain, arm)
    repo = GitRepo(fx.root)
    ports = runner.Ports(repo, FakeParser(), FakeEmbedder(), FakeVectorIndex(), FakeStore(),
                         FakeJudge(reuse_sum_prices))  # fmt: skip
    info = pipeline.build_index(
        repo, ports.parser, ports.embedder, ports.index, ports.store, config, base
    ).info
    return fs.harness(ports, config, fx.root, info)


def test_each_arm_scores_a_patch_at_its_own_floor(tmp_path: Path) -> None:
    fx, base, head = _repo(tmp_path / "repo")
    patch = fx._git("diff", base, head) + "\n"
    original = runner.Region("src/a/short.ts", LineRange(1, 6))
    case = runner.Case("c", "", original, runner.Region("src/c/copy.ts", LineRange(1, 6)))

    five = fs.side(_harness(fx, base, "floor5"), case, patch, "c")
    four = fs.side(_harness(fx, base, "floor4"), case, patch, "c")

    assert five == {"found": False, "pairs": [], "miss": "dropped by F4"}
    assert four["found"] and "miss" not in four
    copy, short_a = "src/c/copy.ts", "src/a/short.ts"
    assert any(a.startswith(copy) and b.startswith(short_a) for a, b in four["pairs"])
    assert fs.arm_config(CONFIG, "floor4").version == "t1-retrieval-floor4"


def test_the_diff_side_searches_each_new_function_without_itself(tmp_path: Path) -> None:
    fx, base, _ = _repo(tmp_path / "repo")

    assert fs.diff_side(_harness(fx, base, "floor5")) == []
    rows = fs.diff_side(_harness(fx, base, "floor4"))

    new = [r for r in rows if r["group"] == "new"]
    assert sorted(r["statements"] for r in new) == [4, 4]
    assert [r["pairs"] for r in new] == [1, 1]  # each short one reaches the other, not itself
    sample = [r["statements"] for r in rows if r["group"] == "sample"]
    assert len(sample) == 2 and min(sample) >= 5


def _side(found: bool, pairs: list[list[str]] | None = None, **extra: Any) -> dict[str, Any]:
    return {"found": found, "pairs": pairs or [], **extra}


def _row(id: str, target: str, plant: Any, control: Any = None) -> dict[str, Any]:
    return {"id": id, "target": target, "kind": "duplication", "part": "held_out",
            "worth": True, "form": "renamed", "plant": plant, "control": control}  # fmt: skip


def test_the_summary_reads_the_lower_arm_against_the_baseline() -> None:
    drop = _side(False, miss="dropped by F4")
    base = [
        _row("d1", "a", drop, _side(False, [["x", "y"]])),
        _row("d2", "a", drop, _side(False)),
        _row("d3", "a", _side(True), None),
        _row("d4", "b", _side(True), None),
        _row("d5", "b", drop, None),
    ]
    low = [
        _row("d1", "a", _side(True), _side(False, [["x", "y"], ["x", "z"], ["w", "z"]])),
        _row("d2", "a", _side(True), _side(True)),  # its own control excludes it
        _row("d3", "a", _side(True), None),
        _row("d4", "b", _side(False, miss="outside top 10"), None),
        _row("d5", "b", _side(False, miss="below cut"), None),
    ]
    diff = [{"target": "a", "group": "new", "pairs": 4}, {"target": "a", "group": "sample",
            "pairs": 2}, {"target": "b", "group": "new", "pairs": 2}]  # fmt: skip

    out = fs.summarise({"floor5": base, "floor4": low}, {"floor5": [], "floor4": diff})

    assert out["arms"]["floor5"]["rule"]["found"] == 2
    rule = out["arms"]["floor4"]["rule"]
    assert (rule["n"], rule["found"], rule["misses"]) == (4, 2, {"outside top 10": 1,
                                                                "below cut": 1})  # fmt: skip
    c = out["floor4"]
    o = c["overall"]
    assert (o["drops"], o["drops_kept"], o["drops_found"]) == (3, 2, 1)
    assert o["recovered"] == ["d1", "d2"] and o["lost"] == {"d4": "outside top 10"}
    a = c["by_target"]["a"]
    assert (a["control"]["added_mean"], a["control"]["dropped_mean"]) == (1, 0)
    assert a["diff_side"] == {"new": {"functions": 1, "mean": 4}, "sample": {"functions": 1,
                              "mean": 2}}  # fmt: skip
    assert c["stops"] == ["recovery below 0.8", "diff-side cost on a above the sample's plus 1.0",
                          "diff-side cost on b above the sample's plus 1.0"]  # fmt: skip
    assert c["outcome"] == "stop"


def test_the_manifest_check_passes_the_frozen_set_and_skips_its_builder() -> None:
    fs.check_manifest()  # fragment_cases.py has changed since the set was frozen
