"""The experiment harness (`experiments/`): seed selection and the runner's scoring (A9),
the partial-clone generator and the POJ-104 scoring (A10), on fixtures with fakes. No model,
network or target clone."""

import io
import json
import random
import tarfile
from pathlib import Path

import numpy as np
import pytest
from fakes import FakeEmbedder, FakeJudge, FakeParser, FakeStore, FakeVectorIndex
from fixtures import GitFixture
from test_pipeline import CONFIG, FORMAT_NAME, SUM_PRICES, World, reuse_sum_prices

from experiments import common, partial_clones, poj104, runner, select_seeds
from experiments.target import HONO, TOKI
from toki.adapters.git_repo import GitRepo
from toki.adapters.py_parser import PythonParser
from toki.adapters.ts_parser import TypeScriptParser
from toki.model import (
    Config,
    Level,
    LineRange,
    Pair,
    Scores,
    StatementNode,
    Unit,
    config_to_mapping,
)

ORDER_TOTAL = SUM_PRICES.replace("sumPrices", "orderTotal")


def test_the_runner_scores_recall_precision_and_localisation(tmp_path: Path) -> None:
    fx = GitFixture(tmp_path / "repo")
    fx.write("src/cart/total.ts", SUM_PRICES)
    fx.write("src/util/format.ts", FORMAT_NAME)
    base = fx.commit("base")
    fx.write("src/orders/sum.ts", ORDER_TOTAL)
    head = fx.commit("head")
    (tmp_path / "data" / "p").mkdir(parents=True)
    (tmp_path / "data" / "p" / "copy.patch").write_text(fx._git("diff", base, head) + "\n")
    planted = {"file": "src/orders/sum.ts", "lines": [1, 10]}
    cases = [
        {"id": "right", "patch": "p/copy.patch", "original": {"file": "src/cart/total.ts",
         "lines": [1, 10]}, "planted": planted, "similarity": 0.95},
        {"id": "wrong", "patch": "p/copy.patch", "original": {"file": "src/util/format.ts",
         "lines": [1, 7]}, "similarity": 0.3},
    ]  # fmt: skip
    path = tmp_path / "data" / "dataset.json"
    doc = {"name": "toy", "version": 1, "target": {"commit": base}, "cases": cases}
    path.write_text(json.dumps(doc))
    dataset = runner.load_dataset(path)
    assert dataset.cases[0].planted == runner.Region("src/orders/sum.ts", LineRange(1, 10))
    for bad in (float("nan"), "0.7", True):
        path.write_text(json.dumps(dict(doc, cases=[dict(cases[0], similarity=bad)])))
        with pytest.raises(ValueError, match="case right: similarity"):
            runner.load_dataset(path)
    store = FakeStore()
    ports = runner.Ports(
        GitRepo(fx.root), FakeParser(), FakeEmbedder(), FakeVectorIndex(), store,
        FakeJudge(reuse_sum_prices),
    )  # fmt: skip

    out = runner.run(dataset, ports, CONFIG, fx.root)

    m = out["metrics"]
    assert isinstance(m, dict)
    # Each case flags orderTotal (function and its loop, merged) against sumPrices.
    assert (m["cases"], m["hits"], m["failed_open"]) == (2, 1, 0)
    assert m["recall"] == 0.5 and m["flags"] == 2 and m["precision"] == 0.5
    assert m["match_coverage"] == 1.0 and m["new_coverage"] == 1.0
    assert (m["recall_at_1"], m["recall_at_5"], m["mrr"]) == (0.5, 0.5, 0.5)
    right, wrong = out["cases"]  # type: ignore[misc]
    assert (right["rank"], wrong["rank"]) == (1, None)
    assert right["hit"] and not wrong["hit"] and wrong["flags"][0]["match_coverage"] is None
    assert right["head"] != wrong["head"]  # each case commits its own head on base
    assert (right["band"], right["similarity"], wrong["band"]) == (">=0.9", 0.95, "<0.6")
    assert out["config"] == config_to_mapping(CONFIG)
    assert store.get_builds()
    by_band = out["metrics_by_band"]
    assert isinstance(by_band, dict) and list(by_band) == ["<0.6", ">=0.9"]
    assert by_band["<0.6"]["recall"] == 0.0 and by_band[">=0.9"]["recall"] == 1.0


def test_a_patch_that_does_not_apply_fails_its_case_and_the_run_goes_on(tmp_path: Path) -> None:
    fx = GitFixture(tmp_path / "repo")
    fx.write("src/cart/total.ts", SUM_PRICES)
    base = fx.commit("base")
    fx.write("src/orders/sum.ts", ORDER_TOTAL)
    good = fx._git("diff", base, fx.commit("head")) + "\n"
    bad = "--- a/src/missing.ts\n+++ b/src/missing.ts\n@@ -1 +1 @@\n-x\n+y\n"
    original = runner.Region("src/cart/total.ts", LineRange(1, 10))
    cases = (runner.Case("bad", bad, original), runner.Case("good", good, original))
    ports = runner.Ports(
        GitRepo(fx.root), FakeParser(), FakeEmbedder(), FakeVectorIndex(), FakeStore(),
        FakeJudge(reuse_sum_prices),
    )  # fmt: skip

    out = runner.run(runner.Dataset("toy", 1, base, cases), ports, CONFIG, fx.root)

    m = out["metrics"]
    assert isinstance(m, dict)
    assert (m["cases"], m["failed_open"], m["hits"]) == (2, 1, 1)
    failed, ok = out["cases"]  # type: ignore[misc]
    assert failed["status"] == "failed_open" and failed["failure"]["stage"] == "apply_patch"
    assert failed["head"] is None and ok["status"] == "ok"


def test_a_retrieval_run_flags_every_candidate_without_a_model(tmp_path: Path) -> None:
    fx = GitFixture(tmp_path / "repo")
    fx.write("src/cart/total.ts", SUM_PRICES)
    fx.write("src/util/format.ts", FORMAT_NAME)
    base = fx.commit("base")
    fx.write("src/orders/sum.ts", ORDER_TOTAL)
    patch = fx._git("diff", base, fx.commit("head")) + "\n"
    original = runner.Region("src/cart/total.ts", LineRange(1, 10))
    judge = runner.FlagAllJudge(CONFIG.prompt_version)
    ports = runner.Ports(
        GitRepo(fx.root), FakeParser(), FakeEmbedder(), FakeVectorIndex(), FakeStore(), judge
    )

    dataset = runner.Dataset("toy", 1, base, (runner.Case("c", patch, original),))

    out = runner.run(dataset, ports, CONFIG, fx.root)

    m = out["metrics"]
    assert isinstance(m, dict)
    assert m["recall"] == 1.0 and m["flags"] >= 1 and m["mrr"] is not None
    (case,) = out["cases"]  # type: ignore[misc]
    assert all(f["verdict"] == "reuse_existing" for f in case["flags"])
    # A flag ranks by the best cosine of its merge group, never below its own.
    assert all(f["rank_cosine"] >= f["scores"]["embedding_cosine"] for f in case["flags"])
    # A rerun on the same store ignores the verdicts the first run cached, and ranks alike.
    (again,) = runner.run(dataset, ports, CONFIG, fx.root)["cases"]  # type: ignore[misc]
    assert again["flags"] == case["flags"] and again["counts"] == case["counts"]


def test_a_flag_ranks_by_the_best_cosine_of_its_merge_group() -> None:
    def fn_or_block(file: str, parent: Unit | None = None) -> Unit:
        if parent is None:
            return Unit(file, "f", Level.FUNCTION, LineRange(1, 10), "code")
        return Unit(file, "f", Level.BLOCK, LineRange(3, 5), "code", parent=parent.id)

    n, o, x = fn_or_block("new.ts"), fn_or_block("orig.ts"), fn_or_block("other.ts")
    nb, ob = fn_or_block("new.ts", n), fn_or_block("orig.ts", o)
    judge = runner.FlagAllJudge("flag-all")
    for new, match, cosine in ((nb, ob, 0.92), (n, x, 0.75), (n, o, 0.70)):
        judge.classify(Pair(new, match, Scores(cosine)), frozenset(), True)

    best = judge.take()

    assert best[(n.ref, o.ref)] == best[(nb.ref, ob.ref)] == 0.92
    assert best[(n.ref, x.ref)] == 0.75
    assert judge.take() == {}


def test_a_proven_pair_with_no_cosine_is_flagged_and_its_group_ranks_without_it() -> None:
    def fn(file: str) -> Unit:
        return Unit(file, "f", Level.FUNCTION, LineRange(1, 10), "code")

    n, o, x = fn("new.ts"), fn("orig.ts"), fn("other.ts")
    judge = runner.FlagAllJudge("flag-all")
    for match, cosine in ((o, None), (x, 0.75)):  # a hash-only unit has no vector
        judge.classify(Pair(n, match, Scores(cosine)), frozenset(), True)

    assert judge.take() == {(n.ref, x.ref): 0.75}


def test_the_default_data_dir_differs_for_any_changed_setting(tmp_path: Path) -> None:
    dataset = runner.Dataset("toy", 1, "abc", ())
    a, b = Config("v0"), Config("v0", top_k=5)
    assert runner.data_dir(dataset, a) == runner.data_dir(dataset, Config("v0"))
    assert runner.data_dir(dataset, a) != runner.data_dir(dataset, b)
    assert runner.data_dir(dataset, a).is_relative_to(runner.REPO_ROOT / ".cache")
    runner.claim_data_dir(tmp_path, a)
    runner.claim_data_dir(tmp_path, a)  # the same config may reuse it
    with pytest.raises(ValueError, match="another config"):
        runner.claim_data_dir(tmp_path, b)
    # A retrieval-only run never shares a judged run's store (its verdict cache).
    r = runner.retrieval_config(a)
    assert (r.version, r.prompt_version) == ("v0-retrieval", "flag-all")
    assert runner.data_dir(dataset, r) != runner.data_dir(dataset, a)
    with pytest.raises(ValueError, match="another config"):
        runner.claim_data_dir(tmp_path, r)
    # Hash proof needs a prompt that tells the proof, so that one stays.
    proven = runner.retrieval_config(Config("v3", hash_min_nodes=30, prompt_version="p5"))
    assert (proven.version, proven.prompt_version) == ("v3-retrieval", "p5")


def test_ensure_index_reuses_the_build_a_check_would_take(tmp_path: Path) -> None:
    w = World(tmp_path / "repo")
    ports = runner.Ports(w.repo, w.parser, w.embedder, w.index, w.store, w.judge)
    dataset = runner.Dataset("toy", 1, w.base, ())
    plain = runner.ensure_index(dataset, ports, CONFIG)
    assert runner.ensure_index(dataset, ports, CONFIG) == plain  # reused


def test_the_runner_takes_only_datasets_for_the_pinned_target() -> None:
    runner.check_target(runner.Dataset("d", 1, HONO.commit, (), "hono"))
    runner.check_target(runner.Dataset("d", 1, HONO.commit, ()))
    with pytest.raises(ValueError, match="fetches only hono"):
        runner.check_target(runner.Dataset("d", 1, HONO.commit, (), "express"))
    with pytest.raises(ValueError, match="fetches only hono"):
        runner.check_target(runner.Dataset("d", 1, "0" * 40, (), "hono"))
    toki = runner.Dataset("d", 1, TOKI.commit, (), "toki")
    with pytest.raises(ValueError, match="fetches only hono"):  # a caller that clones hono
        runner.check_target(toki)
    every = runner.TARGETS.values()
    assert runner.check_target(toki, every) is TOKI
    with pytest.raises(ValueError, match="fetches only toki"):
        runner.check_target(runner.Dataset("d", 1, HONO.commit, (), "toki"), every)


def test_source_roots_match_from_the_top_with_several_segments() -> None:
    assert common.under_roots("src/router/trie.ts", ["src"])
    assert common.under_roots("src/toki/model/units.py", ["src/toki"])
    assert common.under_roots("src/toki/cli.py", ["src/toki"])
    assert not common.under_roots("src/other/x.py", ["src/toki"])
    assert not common.under_roots("lib/src/x.ts", ["src"])  # from the top only
    assert not common.under_roots("src", ["src"])  # never the file name


def _case(i: int, similarity: float | None) -> runner.Case:
    region = runner.Region("src/a.ts", LineRange(1, 2))
    return runner.Case(f"c{i:03}", "", region, similarity=similarity)


def test_cases_fall_into_similarity_bands() -> None:
    bands = [_case(0, s).band for s in (None, 0.0, 0.59, 0.6, 0.89, 0.9, 1.0)]
    assert bands == [None, "<0.6", "<0.6", "0.6-0.9", "0.6-0.9", ">=0.9", ">=0.9"]


def test_a_sample_is_stratified_by_band_repeatable_and_in_dataset_order() -> None:
    sims = [0.1] * 50 + [0.7] * 40 + [0.95] * 10
    dataset = runner.Dataset("d", 1, "abc", tuple(_case(i, s) for i, s in enumerate(sims)))
    picked = runner.sample(dataset, 30, seed=7)
    assert len(picked.cases) == 30
    assert [c.band for c in picked.cases].count("<0.6") == 15
    assert [c.band for c in picked.cases].count("0.6-0.9") == 12
    assert [c.band for c in picked.cases].count(">=0.9") == 3
    assert picked == runner.sample(dataset, 30, seed=7)
    assert picked != runner.sample(dataset, 30, seed=8)
    assert [c.id for c in picked.cases] == sorted(c.id for c in picked.cases)
    assert runner.sample(dataset, 100, seed=7) is dataset
    with pytest.raises(ValueError):
        runner.sample(dataset, 0, seed=7)


def test_a_sample_rounds_by_largest_remainder() -> None:
    sims = [0.1] * 5 + [0.7] * 3 + [0.95] * 2
    dataset = runner.Dataset("d", 1, "abc", tuple(_case(i, s) for i, s in enumerate(sims)))
    picked = runner.sample(dataset, 4, seed=1)  # quotas 2.0, 1.2, 0.8
    assert sorted(str(c.band) for c in picked.cases) == ["0.6-0.9", "<0.6", "<0.6", ">=0.9"]


def unit(file: str, symbol: str, statements: int, fingerprint: str | None = None) -> Unit:
    nodes = tuple(
        StatementNode("expression_statement", LineRange(1, 1), 0, 1) for _ in range(statements)
    )
    lines = LineRange(1, statements)
    return Unit(file, symbol, Level.FUNCTION, lines, "x", statements=nodes, fingerprint=fingerprint)


def test_select_spreads_over_modules_and_is_repeatable() -> None:
    config = Config("v0")
    pool = [unit(f"src/big/f{i}.ts", f"f{i}", 5 + i) for i in range(20)]
    pool += [unit("src/small/a.ts", "a", 6), unit("src/small/b.ts", "b", 25)]
    picked = select_seeds.select(pool, 6, 7, config)
    assert len(picked) == 6
    assert {u.symbol for u in picked} >= {"a", "b"}  # the small module is drawn each round
    assert [u.id for u in select_seeds.select(pool, 6, 7, config)] == [u.id for u in picked]
    assert len(select_seeds.select(pool, 99, 7, config)) == len(pool)
    assert [select_seeds.band(unit("f", "f", n)) for n in (5, 10, 20)] == [
        "small",
        "medium",
        "large",
    ]


def test_candidates_drop_functions_with_an_exact_copy_anywhere_in_the_index() -> None:
    parser = FakeParser()
    units = [
        *parser.parse("src/cart/total.ts", SUM_PRICES),
        *parser.parse("src/util/format.ts", FORMAT_NAME),
        *parser.parse("adapters/util/format.ts", FORMAT_NAME),  # a copy outside the roots
    ]
    picked = select_seeds.candidates(units, Config("v0"))
    assert [u.symbol for u in picked] == ["sumPrices"]


HOST = """export function render(node) {
  const out = []
  if (node.hidden) {
    return ""
  }
  return out.join("")
}

const short = (a) => { return a }
"""

DONOR = """export function walk(tree) {
  const seen = new Set()
  if (tree.left) {
    seen.add(tree.left)
    walk(tree.left)
  } else {
    seen.add(tree.right)
  }
  return seen
}
"""


def test_partial_clones_plant_a_lifted_block_and_record_both_ranges(tmp_path: Path) -> None:
    fx = GitFixture(tmp_path / "repo")
    files = {"src/cart/total.ts": SUM_PRICES, "src/view/render.ts": HOST, "src/tree/walk.ts": DONOR}
    for path, text in files.items():
        fx.write(path, text)
    base = fx.commit("base")
    parser = TypeScriptParser()
    units = [u for path, text in files.items() for u in parser.parse(path, text)]
    config = Config("v0", min_statements=3, min_block_statements=3)

    doc, patches = partial_clones.generate(units, files.__getitem__, 5, 1, config)

    # Donors: sumPrices' loop and walk's `if` (not its `else`, nor render's 2-node `if`).
    # Hosts: sumPrices, render and walk, not the one-line `short`. Each donor gets an unused
    # host from another module.
    assert (doc["donors"], doc["hosts"], doc["count"]) == (2, 3, 2)
    for case in doc["cases"]:  # type: ignore[attr-defined]
        head = runner.commit_patch(fx.root, base, patches[case["patch"]], case["id"])
        host = case["planted"]["file"]
        new = GitRepo(fx.root).read_file(head, host)
        lo, hi = case["planted"]["lines"]
        (donor,) = [u for u in units if u.symbol == case["donor"]]
        assert donor.lines.to_list() == case["original"]["lines"]
        planted = new.splitlines()[lo - 1 : hi]  # the donor's code, without walk's `else {`
        assert [s.strip() for s in planted] == [s.strip() for s in donor.code.splitlines()]
        blocks = [u for u in parser.parse(host, new) if u.level is Level.BLOCK]
        assert any(u.lines == LineRange(lo, hi) for u in blocks)  # still parses as a block
        first = planted[0]
        assert first.startswith("  ") and first[2] != " "  # the host's indent, not the donor's


def test_a_patch_planted_in_a_crlf_file_keeps_crlf_and_applies(tmp_path: Path) -> None:
    host = HOST.replace("\n", "\r\n")
    fx = GitFixture(tmp_path / "repo")
    fx.write("src/view/render.ts", host)
    base = fx.commit("base")
    parser = TypeScriptParser()
    (donor,) = [u for u in parser.parse("src/cart/total.ts", SUM_PRICES)
                if u.level is Level.BLOCK]  # fmt: skip
    text, lines = partial_clones.plant(donor, SUM_PRICES, 2, host)
    assert "\r\n" in text and "\n" not in text.replace("\r\n", "")
    patch = common.unified_patch("src/view/render.ts", host, text)
    doc = {"name": "c", "version": 1, "target": {"commit": base},
           "cases": [{"id": "c", "patch": "patches/p.patch",
                      "original": {"file": "src/cart/total.ts", "lines": [1, 1]}}]}  # fmt: skip
    common.write_dataset(tmp_path / "ds", doc, {"patches/p.patch": patch})
    (case,) = runner.load_dataset(tmp_path / "ds" / "dataset.json").cases
    assert case.patch == patch  # line endings kept on the way through the file
    head = runner.commit_patch(fx.root, base, case.patch, "c")
    assert GitRepo(fx.root).read_file(head, "src/view/render.ts") == text
    assert len(lines) == len(donor.code.splitlines())


def test_insertion_needs_a_simple_first_statement_on_its_own_line() -> None:
    parser = TypeScriptParser()
    render, short = [u for u in parser.parse("a.ts", HOST) if u.level is Level.FUNCTION]
    assert partial_clones.insertion_line(render) == 2
    assert partial_clones.insertion_line(short) is None
    (walk,) = [u for u in parser.parse("b.ts", DONOR.replace("const seen = new Set()\n  ", ""))
               if u.level is Level.FUNCTION]  # fmt: skip
    assert partial_clones.insertion_line(walk) is None  # first statement is an `if` header


PY_DONOR = """def walk(tree):
    seen = set()
    for child in tree.children:
        seen.add(child)
        walk(child)
    if tree.left:
        seen.add(tree.left)
        walk(tree.left)
    elif tree.right:
        seen.add(tree.right)
        walk(tree.right)
        seen.discard(None)
    return seen
"""

PY_HOST = """class View:
    @staticmethod
    def render(node):
        out = []
        if node.hidden:
            return ""
        return "".join(out)

    def nested(self):
        total = sum(
            self.items)
        return total

    def inline(self): x = 1; return x
"""


def test_python_partial_clones_plant_a_whole_statement_at_the_body_indent(
    tmp_path: Path,
) -> None:
    fx = GitFixture(tmp_path / "repo")
    files = {"src/pkg/tree/walk.py": PY_DONOR, "src/pkg/view/render.py": PY_HOST}
    for path, text in files.items():
        fx.write(path, text)
    base = fx.commit("base")
    parser = PythonParser()
    units = [u for path, text in files.items() for u in parser.parse(path, text)]
    config = Config("t", min_statements=2, min_block_statements=3, source_roots=("src/pkg",))
    plan = partial_clones.Plan("p", TOKI, partial_clones.PYTHON, lambda: config)

    doc, patches = partial_clones.generate(units, files.__getitem__, 5, 1, config, plan)

    # Donors: walk's `for` and `if`, not its `elif` (no statement alone) nor render's 2-line
    # `if`. Hosts: walk and
    # render (from the decorator); not `nested`, whose first statement takes two lines, nor
    # `inline`, whose first statement shares the `def` line.
    assert (doc["donors"], doc["hosts"], doc["count"]) == (2, 2, 1)
    assert doc["target"] == TOKI.to_dict()  # type: ignore[index]
    (case,) = doc["cases"]  # type: ignore[attr-defined]
    assert case["planted"]["file"] == "src/pkg/view/render.py"
    head = runner.commit_patch(fx.root, base, patches[case["patch"]], case["id"])
    new = GitRepo(fx.root).read_file(head, case["planted"]["file"])
    lo, hi = case["planted"]["lines"]
    assert new.splitlines()[lo - 1].startswith("        ") and new.splitlines()[lo - 1][8] != " "
    (render,) = [u for u in parser.parse(case["planted"]["file"], new) if u.symbol == "View.render"]
    assert render.lines.start <= lo and hi <= render.lines.end  # still inside its host


def test_round_robin_shuffles_then_takes_one_per_group_per_pass() -> None:
    groups = [[1, 2, 3], [4], [5, 6]]
    out = list(common.round_robin(groups, random.Random(3)))
    assert sorted(out) == [1, 2, 3, 4, 5, 6]
    firsts = {g[-1] for g in groups}  # the shuffled groups, popped from the end
    assert set(out[:3]) == firsts
    assert list(common.interleave([[1, 2, 3], [], [4]])) == [1, 4, 2, 3]


def test_unified_patch_marks_a_missing_final_newline() -> None:
    patch = common.unified_patch("f.ts", "a\nb", "a\nx\nb")
    assert patch.endswith(" b\n\\ No newline at end of file\n")


def poj_archive(path: Path, per_label: int, labels: range) -> Path:
    with tarfile.open(path, "w:gz") as tar:
        for label in labels:
            for n in range(per_label):
                data = f"int main() {{ return solve{label}({n}); }}".encode()
                info = tarfile.TarInfo(f"ProgramData/{label}/{n}.txt")
                info.size = len(data)
                tar.addfile(info, io.BytesIO(data))
    return path


def test_poj104_loads_the_chosen_classes_and_samples_per_class(tmp_path: Path) -> None:
    archive = poj_archive(tmp_path / "p.tar.gz", 4, range(80, 83))
    programs = poj104.load(archive, classes=(81, 82))
    assert len(programs) == 8 and {p.label for p in programs} == {81, 82}
    sample = poj104.load(archive, classes=(81, 82), per_class=2, seed=3)
    assert [p.label for p in sample] == [81, 81, 82, 82]
    assert sample == poj104.load(archive, classes=(81, 82), per_class=2, seed=3)


def naive_map_at_r(x: np.ndarray, labels: list[int]) -> float:
    x = x / np.linalg.norm(x, axis=1, keepdims=True)
    aps = []
    for i in range(len(x)):
        others = sorted((j for j in range(len(x)) if j != i), key=lambda j: -float(x[i] @ x[j]))
        r = sum(labels[j] == labels[i] for j in others)
        rel = [labels[j] == labels[i] for j in others[:r]]
        aps.append(sum(sum(rel[: k + 1]) / (k + 1) for k in range(r) if rel[k]) / r)
    return float(np.mean(aps))


def test_map_at_r() -> None:
    a, b = [1.0, 0.0], [0.0, 1.0]
    assert poj104.map_at_r(np.array([a, a, b, b]), [1, 1, 2, 2]) == 1.0
    x = np.random.default_rng(0).normal(size=(30, 5))
    labels = [i % 4 for i in range(30)]
    assert abs(poj104.map_at_r(x, labels, chunk=7) - naive_map_at_r(x, labels)) < 1e-9


def test_poj104_run_scores_raw_and_transformed_vectors(tmp_path: Path) -> None:
    programs = poj104.load(poj_archive(tmp_path / "p.tar.gz", 3, range(81, 84)))
    m = poj104.run(programs, FakeEmbedder(), Config("t", whiten_dims=4))
    assert (m["programs"], m["classes"]) == (9, 3)
    assert 0.0 <= m["map_at_r_raw"] <= 1.0 and 0.0 <= m["map_at_r_transformed"] <= 1.0  # type: ignore[operator]


def test_writing_a_dataset_removes_patches_a_previous_run_left(tmp_path: Path) -> None:
    out = tmp_path / "ds"
    common.write_dataset(out, {"cases": []}, {"patches/a.patch": "a", "patches/b.patch": "b"})
    common.write_dataset(out, {"cases": []}, {"patches/a.patch": "a2"})
    assert [p.name for p in (out / "patches").iterdir()] == ["a.patch"]
    assert (out / "patches" / "a.patch").read_text() == "a2"
