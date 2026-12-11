"""Judging the sweep's candidates to a budget (`experiments/sweep_judge.py`), with fakes."""

import json
import subprocess
from pathlib import Path

import numpy as np
import pytest
from fakes import FakeJudge, FakeStore

from experiments import sweep
from experiments import sweep_judge as sj
from experiments.llm import Answer
from experiments.prompt_check import UsageLimitError
from toki.model import (
    AdapterError,
    Confidence,
    Config,
    Judgement,
    Level,
    LineRange,
    Pair,
    Unit,
    Verdict,
)

V1 = sj.REPO_ROOT / "src/toki/configs/v1.toml"
CONFIG = Config(version="t", prompt_version="fake-p1")
F, B = Level.FUNCTION, Level.BLOCK
FA = Unit("src/a.ts", "fa", F, LineRange(1, 9), "code a")
FB = Unit("src/b.ts", "fb", F, LineRange(1, 9), "code b", exported=True)
FC = Unit("src/c.ts", "fc", F, LineRange(1, 9), "code c")
BA = Unit("src/a.ts", "ba", B, LineRange(2, 4), "blk a", parent=FA.id)
BB = Unit("src/b.ts", "bb", B, LineRange(2, 4), "blk b", parent=FB.id)
UNITS = {u.id: u for u in (FA, FB, FC, BA, BB)}
VECTORS = {FA.id: np.array([1, 0, 0.0]), FB.id: np.array([0.9, 0.436, 0]),
           FC.id: np.array([0.8, 0, 0.6]), BA.id: np.array([1, 0, 0.0]),
           BB.id: np.array([0.95, 0.31, 0])}  # fmt: skip


def outline(path: str, name: str) -> dict[str, object]:
    return {"path": path, "signatures": [f"function {name}()"]}


def candidates() -> dict[str, object]:
    def box(a: Unit, b: Unit) -> dict[str, object]:
        match = {"a": a.symbol, "b": b.symbol, "cosine": 0.9}
        return {"a": a.file, "b": b.file, "matches": [match],
                "outlines": [outline(a.file, a.symbol), outline(b.file, b.symbol)],
                "drop": {"links": False, "roles": False, "dense": False}}  # fmt: skip

    return {"question": "q", "layers": {
        "copies": {"groups": [{"members": [FA.id, FC.id], "folded": []}]},
        "near_copies": {"groups": [{"members": [FB.id, FC.id], "pairs": [[FB.id, FC.id, 0.72]]}]},
        "grey_band": {"sample": [{"level": "block", "a": BA.id, "b": BB.id, "cosine": 0.95}]},
        "containers": {"candidates": [box(FA, FB), box(FA, FC)]},
        "inside_containers": {"containers": [
            {"a": FA.file, "b": FB.file, "pairs": [
                {"level": "function", "a": FA.id, "b": FB.id, "cosine": 0.9},
                {"level": "block", "a": BA.id, "b": BB.id, "cosine": 0.95}]},
            {"a": FA.file, "b": FC.file, "pairs": [
                {"level": "function", "a": FA.id, "b": FC.id, "cosine": 0.8}]}]},
    }}  # fmt: skip


def decide(pair: Pair) -> Judgement:
    """`extract_shared` unless `fc` is in the pair."""
    no = FC in (pair.new, pair.match)
    verdict = Verdict.NOT_SIMILAR if no else Verdict.EXTRACT_SHARED
    return Judgement(verdict, Confidence.HIGH, "change", "why")


def ask(system: str, prompt: str, schema: object) -> Answer:
    verdict = "not_similar" if "src/c.ts" in prompt else "parallel_family"
    return Answer({"verdict": verdict, "reason": "r", "shared_steps": []}, "fake")


def run(tmp_path: Path, judge: FakeJudge, store: FakeStore | None = None) -> dict:
    calls = sj.Calls(tmp_path / "calls.json")
    store = store or FakeStore()
    return sj.judge_sweep(candidates(), UNITS, VECTORS, judge, ask, store, CONFIG, calls)


def test_new_is_the_unexported_unit_else_the_later_id() -> None:
    def exported(u: Unit) -> bool:
        return (UNITS.get(u.parent or "") or u).exported

    assert sj.oriented(FB, FA, 0.9, exported).new is FA
    assert sj.oriented(BB, BA, 0.9, exported).new is BA  # bb takes fb's export
    assert sj.oriented(FA, FC, 0.8, exported).new is FC
    assert sj.centre([FC.id, FB.id, FA.id], VECTORS) == FA.id
    assert sj.centre([FB.id, FC.id], VECTORS) == FB.id  # a tie, by id


def test_judges_each_layer_once_per_pair_and_reads_the_cache(tmp_path: Path) -> None:
    store = FakeStore()
    hit = Judgement(Verdict.NOT_SIMILAR, Confidence.HIGH, "", "cached")
    key = sj.oriented(FA, FC, 0.8, lambda u: u.exported).verdict_key
    store.put_verdict(key, CONFIG.verdict_cache_version, hit)
    judge = FakeJudge(decide)
    out = run(tmp_path, judge, store)
    asked = [p.label for p in judge.calls]
    assert asked == [f"{FC.id} ~ {FB.id}", f"{BA.id} ~ {BB.id}", f"{FA.id} ~ {FB.id}"]
    layers = out["layers"]
    assert {n: (r["calls"], r["reached"]) for n, r in layers.items()} == {
        "copies": (0, 1), "near_copies": (1, 1), "grey_band": (1, 1), "containers": (2, 2),
        "inside_containers": (1, 1)}  # fmt: skip
    assert layers["copies"]["items"][0]["read"] == []  # the cached verdict: not confirmed
    # Folded by function pair; the block pair was judged in the grey band, not again.
    assert layers["inside_containers"]["block_findings"] == [
        {"read": [FA.id, FB.id], "container": [FA.file, FB.file],
         "pairs": [f"{FA.id} ~ {FB.id}", f"{BA.id} ~ {BB.id}"]}]  # fmt: skip
    rows = json.loads((tmp_path / "calls.json").read_text())
    assert [r["cached"] for r in rows if r["layer"] == "copies"] == [True]
    assert "verdict" not in json.dumps(out["sheets"])
    key_rows = out["keys"]["containers"].values()
    assert sorted(k["delivered"] for k in key_rows) == [False, True]  # one decoy
    # A rerun goes on from calls.json and calls nothing.
    again = FakeJudge(decide)
    assert run(tmp_path, again, store)["layers"] == layers and again.calls == []


def test_without_calls_nothing_is_asked(tmp_path: Path) -> None:
    judge = FakeJudge(decide)
    out = sj.judge_sweep(candidates(), UNITS, VECTORS, judge, ask, FakeStore(), CONFIG, None)
    assert judge.calls == []
    assert out["copies"] == {"queue": 1, "calls_whole_queue": 1, "planned": 1, "cached": 0}
    assert out["inside_containers"]["planned_at_most"] == 3


def test_a_group_is_judged_whole_or_not_at_all() -> None:
    def job(key: str) -> sj.Job:
        return sj.Job(key, lambda: {})

    a, b, c = job("a"), job("b"), job("c")
    assert sj.plan([[a, b], [c]], 1, {}, {}) == ([], [])
    assert sj.plan([[a, b], [c]], 2, {}, {}) == ([a, b], [])
    assert sj.plan([[a, b], [c]], 2, {"a": {}}, {}) == ([b, c], [])
    assert sj.plan([[a, b], [c]], 3, {}, {"a": sj.TRIES}) == ([b, c], [])


def test_stops_on_a_usage_limit(tmp_path: Path) -> None:
    def limited(pair: Pair) -> Judgement:
        raise AdapterError("claude_cli", "error result: 'usage limit reached'")

    with pytest.raises(UsageLimitError):
        run(tmp_path, FakeJudge(limited))
    rows = json.loads((tmp_path / "calls.json").read_text())
    assert len(rows) == 1 and rows[0]["layer"] == "copies" and "limit" in rows[0]["error"]


def test_only_the_clis_own_failures_count_as_a_limit() -> None:
    assert sj.is_limit({"error": "claude_cli: exit 1: 'rate limit exceeded'"})
    # A malformed answer quotes the model's reply, which may say "limit" on its own.
    assert not sj.is_limit({"error": "claude_cli: no structured output: 'the limit check'"})
    assert not sj.is_limit({"error": None})


def test_private_run_keeps_its_files_outside_the_repository(tmp_path: Path) -> None:
    proposed = tmp_path / "adr.md"
    proposed.write_text("- **Status:** Proposed\n")
    assert not sweep.adr_accepted(proposed) and sweep.adr_accepted()
    repo = tmp_path / "repo"
    subprocess.run(["git", "init", "-q", str(repo)], check=True)
    doc = {"target": {"name": "repo", "private": True},
           "config": json.loads(json.dumps(sj.config_to_mapping(sj.config_arg(V1))))}  # fmt: skip
    path = tmp_path / "c.json"
    path.write_text(json.dumps(doc))
    inside = sj.REPO_ROOT / ".scratch-sweep-judge"
    argv = [str(path), "--repo", str(repo), "--judge", str(inside)]
    with pytest.raises(SystemExit, match="inside"):
        sj.main(argv)
    assert not inside.exists()


def test_a_verdict_under_the_placeless_key_is_not_a_hit() -> None:
    """A store judged before places joined the key may hold a sibling pair's text under
    `placeless_verdict_key`: a sweep judges the pair afresh rather than reuse it."""
    pair = sj.oriented(FA, FC, 0.8, lambda u: u.exported)
    old = Judgement(Verdict.NOT_SIMILAR, Confidence.HIGH, "", "a sibling's")
    store = FakeStore()
    store.put_verdict(pair.placeless_verdict_key, CONFIG.verdict_cache_version, old)
    assert sj.stored_verdict(store, pair, CONFIG) is None
    assert sj.unit_job(pair, None, store, CONFIG).cached is None
