"""Hash match v2 (`experiments/hash_proof.py`): spans, the pairs the judge would get, the rule."""

from pathlib import Path

import pytest
from fixtures import BODY, GitFixture, added, parse_ts

from experiments import hash_proof as hp
from experiments.runner import Case, Region
from yotadiff.adapters.git_repo import GitRepo
from yotadiff.adapters.ts_parser import TypeScriptParser
from yotadiff.model import Config, LineRange

CONFIG = Config(version="t")


def _fn(name: str, body: str = BODY, before: str = "") -> str:
    return f"function {name}(key) {{\n{before}{body}}}\n"


def test_runs_come_from_sub_blocks_in_callbacks_and_are_kept_once() -> None:
    inner = f"    if (key) {{\n{BODY}    }}\n"
    nested = f"function a(key) {{\n  xs.forEach((key) => {{\n{inner}  }})\n}}\n"
    flat = f"function b(key) {{\n  if (key) {{\n{BODY}  }}\n}}\n"
    runs = hp.spans(parse_ts("src/a.ts", nested) + parse_ts("src/b.ts", flat), CONFIG)["run"]
    a = [s for s in runs if s.unit.file == "src/a.ts"]
    b = [s for s in runs if s.unit.file == "src/b.ts"]
    assert a and {s.function for s in a} == {a[0].function}  # a's runs are a's, from its block
    # b's block runs are also b's flat runs: each kept once, by lines and hash.
    keys = [(s.function, s.unit.lines, s.fingerprint) for s in b]
    assert len(keys) == len(set(keys))
    assert {s.fingerprint for s in a} & {s.fingerprint for s in b}


def test_one_pair_per_bucket_nearest_module_first_and_equal_runs_merge() -> None:
    near = parse_ts("src/a/x.ts", _fn("near"))
    far = parse_ts("src/b/y.ts", _fn("far"))
    index = hp.index_of(hp.spans(near + far, CONFIG))
    host = added(parse_ts("src/a/new.ts", _fn("host", before="  go()\n")))
    hs = [h for h in hp.hits(index, hp.spans(host, CONFIG), frozenset()) if h.arm == "run"]
    planted = Region("src/a/new.ts", LineRange(3, 7))
    case = Case("c", "", Region("src/a/x.ts", LineRange(2, 6)), planted)
    pairs = hp.judged(hs, case, CONFIG.source_roots, ())
    # Two run4 buckets (statements 1-4 and 2-5), each holding near and far: near is taken from
    # both, and the two merge into one pair, the right one.
    (pair,) = pairs
    assert pair["match"].startswith("src/a/x.ts") and pair["buckets"] == 2 and pair["bucket"] == 2
    assert pair["right"] and pair["form"] == "verbatim"
    r = hp.reading(hs, 20, case, True, CONFIG.source_roots, ())
    assert r["reached"] and r["pairs"] == 0
    control = hp.reading(hs, 20, case, False, CONFIG.source_roots, ())
    assert control["pairs"] == 1  # on a control patch every pair counts


def test_excluded_matches_are_counted_not_paired() -> None:
    old = parse_ts("src/a/x.ts", _fn("old"))
    index = hp.index_of(hp.spans(old, CONFIG))
    new = added(parse_ts("src/a/x.ts", _fn("old").replace("key", "k")))
    excluded = frozenset(u.id for u in old)
    hs = hp.hits(index, hp.spans(new, CONFIG), excluded)
    assert hs and all(h.excluded for h in hs)
    case = Case("c", "", Region("src/z.ts", LineRange(1, 1)))
    r = hp.reading([h for h in hs if h.arm == "unit"], 20, case, True, CONFIG.source_roots, ())
    assert r["pairs"] == 0 and r["excluded"] == 1 and not r["reached"]


def test_a_unit_pairs_only_at_its_own_level() -> None:
    block = parse_ts("src/a.ts", f"function a(key) {{\n  for (const k of ks) {{\n{BODY}  }}\n}}\n")
    loop = f"function b(key) {{\n  for (const k of ks) {{\n{BODY}  }}\n  done()\n}}\n"
    index = hp.index_of(hp.spans(block, CONFIG))
    hs = hp.hits(index, hp.spans(added(parse_ts("src/b.ts", loop)), CONFIG), frozenset())
    units = [h for h in hs if h.arm == "unit"]
    assert units and all(h.new.unit.level is h.match.unit.level for h in units)


def test_the_total_cap_keeps_the_largest_spans_and_says_when_it_cuts_the_right_pair() -> None:
    def pair(match: str, nodes: int, right: bool) -> dict[str, object]:
        return {"new_function": "f", "match": match, "nodes": nodes, "right": right}

    pairs = [pair("a", 50, False), pair("b", 40, False), pair("c", 30, True)]
    assert hp.capped(pairs, 2) == {"pairs": 2, "right_lost": True}
    assert hp.capped(pairs, 3) == {"pairs": 2, "right_lost": False}


def test_the_rule_takes_the_highest_passing_floor_and_units_first() -> None:
    def costs(value: float) -> dict[str, dict[int, dict[str, float]]]:
        return {a: {f: dict.fromkeys(hp.COST_TARGETS, value) for f in hp.FLOORS} for a in hp.ARMS}

    worth = {"unit": {20: 12, 30: 10, 40: 4}, "run": {20: 14, 30: 12, 40: 4}}
    assert hp.rule(worth, costs(0.5)) == {
        "floors": {"unit": 30, "run": 30}, "arm": "unit", "floor": 30, "outcome": "pass",
    }  # fmt: skip
    few = {"unit": {20: 9, 30: 6, 40: 2}, "run": worth["run"]}
    assert hp.rule(few, costs(0.5))["arm"] == "run"
    one_over = costs(0.5)
    one_over["unit"][30]["ionic-framework"] = 1.0  # "under 1.0" on each target
    one_over["unit"][20]["ionic-framework"] = 1.2
    out = hp.rule(worth, one_over)
    assert out["arm"] == "unit" and out["outcome"] == "fail"  # units reach 10; their cost fails


def test_measure_reads_a_committed_patch_at_every_arm_and_floor(tmp_path: Path) -> None:
    fx = GitFixture(tmp_path / "repo")
    fx.write("src/a/util.ts", _fn("donor", before="  begin()\n"))
    fx.write("src/b/other.ts", _fn("other", before="  start()\n"))
    base = fx.commit("base")
    fx.write("src/a/copy.ts", _fn("copy"))
    head = fx.commit("head")
    patch = fx._git("diff", base, head) + "\n"
    repo, parser = GitRepo(fx.root), TypeScriptParser()
    units = [u for p in ("src/a/util.ts", "src/b/other.ts")
             for u in parser.parse(p, repo.read_file(base, p))]  # fmt: skip
    index = hp.index_of(hp.spans(units, CONFIG))
    case = Case("c", "", Region("src/a/util.ts", LineRange(3, 7)),
                Region("src/a/copy.ts", LineRange(2, 6)))  # fmt: skip
    out = hp.measure(repo, parser, fx.root, base, index, CONFIG, case, patch, "c", True, ())
    run = out["run"]["20"]
    assert run["reached"] and run["pairs"] == 0  # other.ts is in the same bucket; donor is nearer
    assert not out["unit"]["20"]["reached"]  # the functions differ by a statement
    assert set(out["run"]) == {"20", "30", "40"}


def test_the_summary_counts_cost_per_target_and_reach_on_the_drops(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def side(reached: bool, pairs: list[dict[str, object]]) -> dict[str, object]:
        other = sum(not p["right"] for p in pairs)
        capped = {str(c): {"pairs": other, "right_lost": False} for c in hp.TOTAL_CAPS}
        r = {"reached": reached, "pairs": other, "excluded": 0, "capped": capped, "list": pairs}
        return {a: {str(f): r for f in hp.FLOORS} for a in hp.ARMS}

    wrong = {"right": False, "mirror": True, "form": "renamed", "bucket": 3}
    right = {"right": True, "mirror": False, "form": "verbatim", "bucket": 1}
    row = {"id": "x-d000", "kind": "duplication", "part": "held_out",
           "plant": side(True, [right, wrong]), "control": side(False, [])}  # fmt: skip
    case = {"id": "x-d000", "kind": "duplication", "worth": True, "part": "held_out",
            "group": 0, "form": "verbatim", "nodes": 30, "label": {"flipped": False},
            "donor": {"file": "src/a.ts", "function": "a"}}  # fmt: skip
    monkeypatch.setattr(hp, "fc_cases", lambda name: [case])
    monkeypatch.setattr(hp, "drops", lambda name: {"x-d000"})
    docs = {n: {"cases": [row], "own": {}, "left_out": {}} for n in hp.ALL_TARGETS}
    out = hp.summarise(docs)
    c = out["cost"]["typeorm"]["run"]["30"]
    assert (c["n"], c["mean"], c["max"], c["mirror_mean"]) == (2, 0.5, 1, 0.5)
    assert c["buckets"]["3-5"] == 1 and c["control_hits"] == 0
    assert out["reach"]["typeorm"]["unit"]["20"]["drops"] == "1/1"
    assert out["worth_pooled"]["run"]["30"] == len(hp.COST_TARGETS)
    assert out["worth_copies"][0]["reached"]["run@30"]
    assert out["rule"]["outcome"] == "fail"  # 3 worth copies, under 10
