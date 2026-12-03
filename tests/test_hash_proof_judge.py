"""Hash proof's judge test (`experiments/hash_proof_judge.py`): the proof, the requests, the
calls and the paired rule."""

import json
from pathlib import Path
from typing import Any

from fixtures import BODY, added, parse_ts

from experiments import hash_proof as hp
from experiments import hash_proof_judge as hj
from experiments import sweep_judge as sj
from experiments.llm import Answer
from experiments.prompt_set import unit_doc
from yotadiff.model import Config, Unit

CONFIG = Config(version="t")


def _units(path: str, name: str, body: str = BODY) -> list[Unit]:
    return parse_ts(path, f"function {name}(key) {{\n{body}}}\n")


def _hits(body: str) -> list[hp.Hit]:
    index = hp.index_of({"run": hp.spans(_units("src/a.ts", "a"), CONFIG)["run"]})
    new = added(_units("src/b.ts", "b", body))
    return hp.hits(index, {"run": hp.spans(new, CONFIG)["run"]}, frozenset())


def _item(form: str, differs: list[list[str]] | None = None, **kw: Any) -> dict[str, Any]:
    a, b = _units("src/a.ts", "a")[0], _units("src/b.ts", "b")[0]
    proof = {"form": form, "new_lines": [2, 6], "match_lines": [2, 6], "nodes": 30,
             "differs": differs or []}  # fmt: skip
    base = {"id": "x", "worth": True, "drop": False, "unit20": False, "run30": True}
    return base | {"proof": proof, "new": unit_doc(b), "match": unit_doc(a)} | kw


def test_a_verbatim_proof_covers_the_aligned_runs() -> None:
    _, _, proof = hj.proof_of(_hits(BODY))
    # Two runs of four (statements 1-4 and 2-5) give one proof over all five lines.
    assert proof["form"] == "verbatim" and proof["differs"] == []
    assert proof["new_lines"] == [2, 6] and proof["match_lines"] == [2, 6]


def test_a_renamed_proof_names_what_differs_once() -> None:
    _, _, proof = hj.proof_of(_hits(BODY.replace("key", "k").replace("'set'", "'put'")))
    assert proof["form"] == "renamed"
    assert proof["differs"] == [["k", "key"], ["'put'", "'set'"]]


def test_the_requests_differ_only_by_the_proof_line_and_what_they_allow() -> None:
    item = _item("verbatim")
    p1, _, r1 = hj.request(item, "p1")
    told, vt, rt = hj.request(item, "told")
    strict, vs, rs = hj.request(item, "told_strict")
    assert r1 and not rt and not rs  # a told arm asks no ranges
    assert "Proven copy" not in p1 and "not_similar" in p1
    assert hj.Verdict.NOT_SIMILAR in vt and hj.Verdict.NOT_SIMILAR not in vs
    assert "identical token for token" in told and "not_similar is not allowed" in strict
    # The proof line comes before the units, which are p1's.
    assert told.index("Proven copy") < told.index("<new_unit")
    assert told.split("<new_unit", 1)[1] == p1.split("<new_unit", 1)[1]
    renamed = _item("renamed", [["k", "key"]] * 13)
    line = hj.proof_line(renamed, False)
    assert "`k` -> `key`" in line and "and 1 more" in line
    assert hj.request(renamed, "told_strict") == hj.request(renamed, "told")
    assert hj.own_arms(renamed) == ["p1", "told"] and hj.source(renamed, "told_strict") == "told"


def test_calls_resume_and_check_the_model(tmp_path: Path) -> None:
    asked: list[str] = []

    def ask(system: str, prompt: str, schema: object) -> Answer:
        asked.append(prompt)
        assert system == hj.system_prompt("p1")
        data = {"reasoning": "r", "verdict": "extract_shared", "confidence": "high",
                "matched_ranges": [], "proposed_change": "c"}  # fmt: skip
        return Answer(data, "claude-x-1" if "Proven" in prompt else "other")

    items = [_item("verbatim", id="a"), _item("renamed", [["k", "key"]], id="b")]
    path = tmp_path / "calls.json"
    sj.run_layer("held_out", hj.jobs(items, 1, ask, "claude-x"), sj.Calls(path), 50)
    rows = json.loads(path.read_text())
    # a: p1, told, told_strict; b: p1, told. p1 answered by another model: an error, tried
    # again up to sj.TRIES times.
    answered = {r["pair"] for r in rows if r["verdict"] is not None}
    assert answered == {"a#told#1", "a#told_strict#1", "b#told#1"}
    assert sum(r["pair"] == "a#p1#1" for r in rows) == sj.TRIES
    before = len(asked)
    sj.run_layer("held_out", hj.jobs(items, 1, ask, "claude-x"), sj.Calls(path), 50)
    assert len(asked) == before  # nothing left to try


def test_the_paired_interval_matches_newcombe() -> None:
    # Newcombe (1998), table II, example (a): 36, 12, 2, 0 gives 0.0569 to 0.3404.
    assert hj.paired_interval(36, 12, 2, 0) == [0.0569, 0.3404]
    assert hj.paired_interval(0, 0, 0, 0) is None


def _calls(verdicts: dict[tuple[str, str], list[str]]) -> list[dict[str, Any]]:
    return [{"item": i, "arm": a, "n": n, "verdict": v}
            for (i, a), vs in verdicts.items() for n, v in enumerate(vs, 1)]  # fmt: skip


def test_the_rule_passes_picks_and_falls_back() -> None:
    worth = [_item("verbatim", id=f"w{k}") for k in range(12)]
    plain = [_item("verbatim", id=f"n{k}", worth=False) for k in range(4)]
    yes, no = ["extract_shared"] * 3, ["intentional"] * 3
    v: dict[tuple[str, str], list[str]] = {}
    for k, item in enumerate(worth):
        v |= {(item["id"], "p1"): no, (item["id"], "told"): yes,
              (item["id"], "told_strict"): yes if k < 11 else no}  # fmt: skip
    for k, item in enumerate(plain):
        v |= {(item["id"], "p1"): no, (item["id"], "told"): yes if k < 2 else no,
              (item["id"], "told_strict"): yes if k < 1 else no}  # fmt: skip
    out = hj.summarise(worth + plain, _calls(v))
    # told: 12 more worth, 2 more not worth (over the bar of 1); strict: 11 and 1.
    assert out["rule"] == {"rulings": {"told": "fail", "told_strict": "pass"},
                           "outcome": "pass", "arm": "told_strict"}  # fmt: skip
    w = out["slices"]["all"]["told_strict"]["worth"]
    assert (w["told"], w["p1"], w["only_told"], w["only_p1"]) == (11, 0, 11, 0)
    # Two worth pairs gained and one lost: more, but the interval holds 0.
    mixed = {(i, a): yes if (a == "p1") == (i == "w2") else no
             for i in ("w0", "w1", "w2") for a in hj.ARMS}  # fmt: skip
    small = hj.summarise(worth[:3], _calls(mixed))
    assert small["rule"]["outcome"] == "inconclusive"
    assert out["short"]["p1"] == [] and hj.summarise(worth[:1], [])["short"]["p1"] == ["w0"]
