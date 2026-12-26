"""The sweep's unit layers (`experiments/sweep.py`) and the build helpers in `common`."""

import json
import subprocess
from pathlib import Path

import numpy as np
import pytest
from fakes import FakeStore, FakeVectorIndex
from fixtures import GitFixture
from test_pipeline import SUM_PRICES

from experiments import sweep
from experiments.common import all_units, build_ids, built_units
from experiments.sweep_prompt import Match, Outline, request_text
from toki import pipeline
from toki.model import BuildKey, Config, IndexInfo, Level, LineRange, StatementNode, Unit

CONFIG = Config(version="t")
F, B = Level.FUNCTION, Level.BLOCK


def unit(file: str, symbol: str, level: Level = F, nodes: int = 30, fp: str | None = None,
         parent: Unit | None = None, start: int = 1) -> Unit:  # fmt: skip
    n = 5 if level is F else 3
    stmts = tuple(
        StatementNode("x", LineRange(start + i, start + i), 0, 1, nodes=nodes if i == 0 else 0)
        for i in range(n)
    )
    return Unit(file, symbol, level, LineRange(start, start + n), "code", statements=stmts,
                parent=parent.id if parent else None, fingerprint=fp or f"fp-{symbol}")  # fmt: skip


def e(*weights: tuple[int, float]) -> np.ndarray:
    v = np.zeros(8, np.float32)
    for axis, w in weights:
        v[axis] = w
    return v


def build() -> tuple[list[Unit], dict[str, np.ndarray], list[Unit], dict[str, np.ndarray]]:
    fa, fb = unit("src/a.ts", "fa", fp="F"), unit("src/b.ts", "fb", fp="F")
    fc, fd = unit("src/c.ts", "fc"), unit("src/d.ts", "fd")
    fe, ff = unit("src/e.ts", "fe"), unit("src/f.ts", "ff")
    fg = unit("src/docs/g.ts", "fg")  # out of scope: the Question's extra globs
    fv = {fa.id: e((0, 1)), fb.id: e((0, 1)), fc.id: e((1, 1)), fd.id: e((1, 0.9), (2, 0.436)),
          fe.id: e((3, 1)), ff.id: e((3, 0.7), (4, 0.714)), fg.id: e((1, 1))}  # fmt: skip
    blocks = [
        unit("src/a.ts", "ba", B, 25, "B", fa, 2), unit("src/b.ts", "bb", B, 25, "B", fb, 2),
        unit("src/c.ts", "bc", B, 25, "C", fc, 2), unit("src/d.ts", "bd", B, 25, "C", fd, 2),
        unit("src/e.ts", "be", B, 10, "S", fe, 2), unit("src/f.ts", "bf", B, 10, "S", ff, 2),
    ]  # fmt: skip
    axes = [5, 5, 6, 6, 7, 7]
    bv = {b.id: e((ax, 1)) for b, ax in zip(blocks, axes, strict=True)}
    return [fa, fb, fc, fd, fe, ff, fg], fv, blocks, bv


def measured() -> dict[str, object]:
    fs, fv, bs, bv = build()
    return sweep.measure({F: (fs, fv), B: (bs, bv)}, CONFIG, lambda path: "")


def test_scope_drops_the_questions_globs_short_units_and_other_roots() -> None:
    assert sweep.in_scope(unit("src/x/y.ts", "y"), CONFIG)
    for path in ("src/docs/g.ts", "src/a.test.ts", "lib/a.ts", "src/x/benchmarks/b.ts"):
        assert not sweep.in_scope(unit(path, "y"), CONFIG)
    short = unit("src/a.ts", "s")
    short = Unit(short.file, "s", F, short.lines, "", statements=short.statements[:4])
    assert not sweep.in_scope(short, CONFIG)
    assert measured()["scope"] == {"function": 6, "block": 6}
    assert measured()["roots"] == ["src"]


def test_scope_roots_match_at_any_depth_and_can_be_given() -> None:
    assert sweep.in_scope(unit("a/b/src/x/y.ts", "y"), CONFIG)
    assert not sweep.in_scope(unit("a/srcs/y.ts", "y"), CONFIG)
    assert not sweep.in_scope(unit("lib/a.ts", "y"), CONFIG, ["packages/api"])
    assert sweep.in_scope(unit("x/packages/api/a.ts", "y"), CONFIG, ["lib", "packages/api"])
    assert sweep.below_root("p/src/q/src/r/a.ts", ["src"]) == "q/src/r/a.ts"
    assert sweep.role("p/src/adapters/x.ts", ["src"]) == "adapters"
    assert sweep.role("p/src/x.ts", ["src"]) is None
    fs, fv, bs, bv = build()
    doc = sweep.measure({F: (fs, fv), B: (bs, bv)}, CONFIG, lambda path: "", roots=["lib"])
    assert doc["roots"] == ["lib"] and doc["scope"] == {"function": 0, "block": 0}


def test_copies_fold_blocks_inside_a_function_group_and_keep_equal_blocks_elsewhere() -> None:
    copies = measured()["layers"]["copies"]  # type: ignore[index]
    groups = copies["groups"]
    assert [(g["level"], g["fingerprint"]) for g in groups] == [("function", "F"), ("block", "C")]
    assert [b["fingerprint"] for b in groups[0]["folded"]] == ["B"]
    assert copies["fragments"] == 1  # "S" is under the 20-node floor


def test_near_copies_are_mutual_neighbours_at_the_cut_outside_copy_groups() -> None:
    near = measured()["layers"]["near_copies"]["groups"]  # type: ignore[index]
    assert [(g["level"], [m.split(":")[1] for m in g["members"]], g["top"]) for g in near] == [
        ("block", ["be", "bf"], 1.0),
        ("function", ["fc", "fd"], 0.9),
    ]


def test_grey_band_samples_judged_pairs_under_the_cut_and_section1_counts_them() -> None:
    doc = measured()
    grey = doc["layers"]["grey_band"]  # type: ignore[index]
    assert grey["population"] == {"function": 1, "block": 0}
    assert [(s["a"].split(":")[1], s["b"].split(":")[1]) for s in grey["sample"]] == [("fe", "ff")]
    s1 = doc["section1"]["function"]  # type: ignore[index]
    assert (s1["judged_at_0.65"], s1["pairs_at_0.85"], s1["fingerprint_groups"]) == (3, 2, 1)
    assert s1["largest_at_0.75"] == 2
    assert measured() == doc  # seeded


def test_copies_need_node_counts() -> None:
    old = unit("src/a.ts", "fa")
    stmts = tuple(StatementNode("x", s.lines, 0, 1) for s in old.statements)
    old = Unit(old.file, "fa", F, old.lines, "", statements=stmts)
    with pytest.raises(ValueError, match="node count"):
        sweep.measure({F: ([old], {old.id: e((0, 1))}), B: ([], {})}, CONFIG, lambda path: "")


def test_built_units_makes_a_build_once_and_loads_the_embedder_only_to_make_it(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, fake_embedder: None
) -> None:
    fx = GitFixture(tmp_path / "repo")
    fx.write("src/cart/total.ts", SUM_PRICES)
    commit = fx.commit("base")
    repo = pipeline.make_repo(fx.root)
    config = Config("t", embedding_model="fake-bag-of-tokens")

    info, units = built_units(repo, commit, config, tmp_path / "data")

    assert [u.symbol for u in units[F][0]] == ["sumPrices"]

    def loaded(*args: object, **kwargs: object) -> None:
        raise AssertionError("loaded the model though the build is there")

    monkeypatch.setattr(pipeline, "make_embedder", loaded)
    again, same = built_units(repo, commit, config, tmp_path / "data")
    assert again == info and same[F][0] == units[F][0]


def test_all_units_lists_a_builds_units_and_vectors(tmp_path: Path) -> None:
    fs, fv, bs, bv = build()
    index, store = FakeVectorIndex(), FakeStore()
    ids = {F: [u.id for u in fs], B: [u.id for u in bs]}
    index.add(F, ids[F], np.stack([fv[i] for i in ids[F]]))
    index.add(B, ids[B], np.stack([bv[i] for i in ids[B]]))
    store.publish_build(IndexInfo("c", BuildKey("t", "e"), 7, 6, build="b1"), fs + bs)
    store.use_build("b1")
    got = all_units(index, store, ids)
    assert [u.id for u in got[F][0]] == ids[F] and set(got[B][1]) == set(ids[B])
    with pytest.raises(ValueError, match="without a unit or vector"):
        all_units(index, store, {F: ["nope"]})
    root = tmp_path / "index" / "b1"
    root.mkdir(parents=True)
    for level in (F, B):
        (root / f"{level.value}.ids.json").write_text(json.dumps(ids[level]), encoding="utf-8")
    assert build_ids(tmp_path, "b1") == ids


def test_a_private_run_keeps_its_files_out_of_both_repositories(tmp_path: Path) -> None:
    subprocess.run(["git", "init", "-q", str(tmp_path / "r")], check=True)
    with pytest.raises(ValueError, match="stay outside"):
        sweep.private_path(sweep.REPO_ROOT / "experiments/x.json", (sweep.REPO_ROOT,))
    out = tmp_path / "home" / "x.json"
    assert sweep.private_path(out, (sweep.REPO_ROOT, tmp_path / "r")) == out.resolve()


def test_files_pair_one_to_one_best_first_and_pass_on_m_and_coverage() -> None:
    assert sweep.one_to_one(np.array([[0.9, 0.8], [0.85, 0.1]]), 0.6) == [(0, 0, 0.9)]
    assert sweep.passes(4, 4, 10) and not sweep.passes(4, 7, 7) and not sweep.passes(3, 3, 3)
    labels = [0] * 4 + [1] * 5 + [2] * 3 + [3] * 2
    sims = np.eye(len(labels))
    for i in range(4):
        sims[i, 4 + i] = sims[4 + i, i] = 0.7
        sims[i, 9 + i % 3] = sims[9 + i % 3, i] = 0.95  # file 2 has 3 functions: m < 4
    got = sweep.file_pairs(sims, labels, 0.6)
    assert [(a, b, [(i, j) for i, j, _ in m]) for a, b, m in got] == [
        (0, 1, [(0, 4), (1, 5), (2, 6), (3, 7)])
    ]
    assert sweep.file_pairs(sims, labels, 0.75) == []
    flat = sweep.baseline(np.full((12, 12), 0.9), [0] * 4 + [1] * 4 + [2] * 4, 1)
    assert [r["cut"] for r in flat["cuts"]] == list(sweep.MATCH_CUTS)  # chance explains all
    assert (flat["cut"], flat["holds"], flat["cuts"][0]["chance_share"]) == (0.75, False, 1.0)


def test_crude_facts_imports_roles_density_and_signatures() -> None:
    text = "import { y } from './y.js'\nexport * from '../b'\nconst z = require(\"./z\")\n"
    found = sweep.imports("src/a/x.ts", text + "import 'pkg'\nimport x from '.'\n")
    assert {"src/a/y.ts", "src/b.ts", "src/b/index.ts", "src/a/z.ts", "src/a/index.ts"} <= found
    assert not any("pkg" in p for p in found)
    assert (sweep.role("src/adapters/x.ts", ["src"]), sweep.role("src/x.ts", ["src"])) == (
        "adapters",
        None,
    )
    sims = np.eye(20)
    sims[0, 1:4] = sims[1:4, 0] = 0.8  # 0 has 3 neighbours, 1-3 one each
    assert np.flatnonzero(sweep.dense(sims)).tolist() == [0, 1, 2, 3]
    assert not sweep.dense(np.eye(20)).any()
    code = "export function f(a: A,\n  b: B): R {\n  return a\n}"
    assert sweep.signature(code) == "export function f(a: A, b: B): R"


A = "src/p/a.ts"


def test_containers_carry_outlines_facts_and_block_pairs_inside() -> None:
    a = [unit(A, f"a{i}", start=1 + 10 * i) for i in range(4)]
    b = [unit("src/q/b.ts", f"b{i}", start=1 + 10 * i) for i in range(4)]
    c = [unit("src/r/c.ts", f"c{i}", start=1 + 10 * i) for i in range(3)]
    fv = {u.id: e((i, 1)) for i, u in enumerate(a)}
    fv |= {u.id: e((i, 0.7), (4, 0.714)) for i, u in enumerate(b)}
    fv |= {u.id: e((5 + i, 1)) for i, u in enumerate(c)}
    blocks = [unit(f.file, f"k{f.symbol}", B, parent=f, start=f.lines.start + 1) for f in a + b]
    bv = {k.id: e((i % 4, 1)) for i, k in enumerate(blocks)}
    read = {A: "import { b0 } from '../q/b'\n", "src/q/b.ts": ""}.__getitem__
    doc = sweep.measure({F: (a + b + c, fv), B: (blocks, bv)}, CONFIG, read)
    layer = doc["layers"]["containers"]  # type: ignore[index]
    assert (layer["baseline"]["cut"], layer["baseline"]["holds"]) == (0.6, True)
    [cand] = layer["candidates"]
    assert (cand["a"], cand["b"], cand["m"], cand["coverage"]) == (A, "src/q/b.ts", 4, 1.0)
    assert cand["drop"] == {"links": True, "roles": False, "dense": False}
    o_a, o_b = (Outline(o["path"], tuple(o["signatures"])) for o in cand["outlines"])
    assert "| a0 | b0 | 0.70 |" in request_text(o_a, o_b, [Match(**m) for m in cand["matches"]])
    [inside] = doc["layers"]["inside_containers"]["containers"]  # type: ignore[index]
    got = [(p["level"], round(p["cosine"], 2)) for p in inside["pairs"]]
    assert got == [("function", 0.7)] * 4 + [("block", 1.0)] * 2  # 4 block pairs, capped at 6
    assert layer["groups"] == []
