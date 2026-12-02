"""The search scoring on the real copied fragments (`experiments/fragment_real_search.py`)."""

from pathlib import Path
from typing import Any

from test_pipeline import FRAGMENT, FRAGMENT_ON, SUM_ID, World

from experiments import fragment_real_search as fs
from experiments import runner
from experiments.fragment_retrieval import Harness
from yotadiff.model import LineRange
from yotadiff.pipeline import load_build, parse_at
from yotadiff.stages.prepare import prepare


def test_a_patch_is_scored_with_windows_after_the_cap(tmp_path: Path) -> None:
    w = World(tmp_path / "repo", head_files={"src/report/print.ts": FRAGMENT})
    info = w.build(FRAGMENT_ON).info
    load_build(w.index, w.store, info)
    transform = w.store.get_transform(FRAGMENT_ON.version)
    assert transform is not None
    ports = runner.Ports(w.repo, w.parser, w.embedder, w.index, w.store, w.judge)
    indexed = tuple(prepare(parse_at(w.repo, w.parser, FRAGMENT_ON, w.base)[1], FRAGMENT_ON))
    h = Harness(ports, FRAGMENT_ON, transform, w.fx.root, info, indexed)

    s4 = fs.run_patch(h, w.fx._git("diff", w.base, w.head) + "\n", "case")

    (pair,) = s4.pairs
    assert s4.added() == [(pair.new.id, SUM_ID)]
    assert dict(s4.candidates)[pair.new.id][0][0] == SUM_ID
    original = runner.Region(pair.match.file, LineRange(4, 10))
    top_k, cut = FRAGMENT_ON.top_k, FRAGMENT_ON.window_threshold
    found = fs.side(runner.Case("c", "", original, runner.Region(pair.new.file, LineRange(5, 11))),
                    s4, indexed, top_k, cut)  # fmt: skip
    assert (found["v1"], found["windows"], found["rank"], found["added"]) == (False, True, 1, 1)
    assert "miss" not in found
    # Line 1 is in the function, but in none of its windows.
    missed = fs.side(runner.Case("c", "", original, runner.Region(pair.new.file, LineRange(1, 1))),
                     s4, indexed, top_k, cut)  # fmt: skip
    assert (missed["windows"], missed["functions"], missed["miss"]) == (
        False, True, "no right window hit"
    )  # fmt: skip
    # The donor is not indexed after F4: dropped, whatever the windows found.
    dropped = fs.side(runner.Case("c", "", original, runner.Region(pair.new.file, LineRange(1, 1))),
                      s4, (), top_k, cut)  # fmt: skip
    assert dropped["miss"] == "dropped by F4"


def _side(v1: bool = False, windows: bool = False, added: int = 0, **extra: Any) -> dict[str, Any]:
    return {"v1": v1, "windows": windows, "rank": None, "added": added, "cut_by_cap": 0, **extra}


def _row(target: str, plant: Any, control: Any, kind: str = "duplication") -> dict[str, Any]:
    return {"target": target, "kind": kind, "part": "held_out", "form": "renamed",
            "patch_shape": "added", "worth": True, "sub_blocks": 0, "plant": plant,
            "control": control}  # fmt: skip


def test_the_rule_excludes_found_controls_and_reads_the_cost_per_repository() -> None:
    miss = _side(miss="below cut")
    rows = [
        _row("a", _side(windows=True), _side(added=1)),
        _row("a", _side(windows=True), _side(windows=True)),  # excluded under windows
        _row("a", miss, None),  # no control: never excluded
        _row("b", _side(v1=True, windows=True), _side(added=3)),
        _row("b", _side(windows=True), None, kind="edited"),
    ]

    out = fs.summarise(rows)

    w, v = out["rule"]["windows"], out["rule"]["v1"]
    assert (w["n"], w["found"], w["excluded"], w["misses"]) == (3, 2, 1, {"below cut": 1})
    assert (v["n"], v["found"], v["survival"]) == (4, 1, 0.25)
    assert out["no_exclusion"]["windows"]["n"] == 4
    assert out["cost"]["a"]["control"]["mean"] == 0.5 and out["cost"]["b"]["control"]["mean"] == 3
    assert out["outcome"] == "stop"
    assert out["stops"] == ["survival with windows below the bar", "cost on b above 1.0"]
    assert out["edited"]["readings"]["windows"]["found"] == 1
    assert out["ranks"]["found_by_windows_only"] == 2
