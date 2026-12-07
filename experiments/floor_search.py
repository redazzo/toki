"""What stage 4 finds of the real copied fragments in fragments-real-v1 at two F4 statement
floors (`min_statements` 5 and 4), with v1 search alone, and what the lower floor costs.

    uv run python -m experiments.floor_search --arm ARM --out DIR
        [--targets NAME ...] [--config FILE]

`ARM` is one of `ARMS`: the config (v1 by default) as `runner.retrieval_config` makes it, with
that `min_statements` and its own `version`, so each arm has its own index. Per target: the
synthetic base made from `base.patch` in a scratch clone and indexed (reused from the data
directory when a check could take it), then every case's patch and its control's through
stages 1-4 as `pipeline.check` composes them, and the diff-side reading (`diff_side`). No
judge is called. `DIR/<arm>/<target>.json` per target (a file that exists is not run again);
`DIR/summary.json` once every arm and target is in. The output and the rule:
`experiments/README.md`, "Floor search".
"""

import argparse
import hashlib
import json
import os
import random
import sys
import time
from collections.abc import Iterable, Iterator, Mapping, Sequence
from contextlib import contextmanager
from dataclasses import replace
from pathlib import Path
from statistics import mean
from unittest import mock

from experiments import fragment_cases as fc
from experiments import fragment_retrieval as fr
from experiments import runner
from experiments.common import config_arg
from experiments.fragment_options import function_id
from experiments.target import REPO_ROOT, TARGETS
from toki import model as m
from toki.adapters.files import write_json
from toki.adapters.hf_embedder import HuggingFaceEmbedder
from toki.pipeline import build_key, load_build, parse_at, reusable_build
from toki.stages.embed import embed
from toki.stages.prepare import prepare
from toki.stages.search import search

DATASET = fc.OUT
ARMS = {"floor5": 5, "floor4": 4}
BASELINE = "floor5"
SEED = 20261203  # the diff side's sample of functions at the baseline floor or above
RECOVERY = 0.8  # share of the baseline's F4 drops the lower arm finds (D3 (1))
LOST = 1  # cases the baseline finds that the lower arm may lose (D3 (1))
COST = 1.0  # mean added function pairs per control patch, on each repository (D3 (2))
DIFF_COST = 1.0  # newly admitted functions' mean pairs over the sample's (D3 (3))
# The set's builder and its config, which may change without changing the set (the README's
# fragments-real-v<N>, "Frozen"); the outputs, labels and harvest files may not.
# `config/v1.toml` is the key in the committed manifest: where v1's config was when the set was
# frozen; a set frozen since names it at `src/toki/configs/v1.toml`.
CHANGEABLE = frozenset(
    {"experiments/fragment_cases.py", "config/v1.toml", "src/toki/configs/v1.toml"}
)
CASE_KEYS = ("id", "part", "group", "kind", "shape", "patch_shape", "form", "same_file",
             "statements", "sub_blocks", "worth")  # fmt: skip
Doc = fr.Doc


def arm_config(config: m.Config, arm: str) -> m.Config:
    """`config` for a retrieval-only run of `arm`: its floor, and a `version` of its own."""
    c = runner.retrieval_config(config)
    return replace(c, min_statements=ARMS[arm], version=f"{c.version}-{arm}")


# --- One patch -----------------------------------------------------------------------------


def pairs_of(pairs: Iterable[m.Pair]) -> list[list[str]]:
    """The function pairs `pairs` hand on: a block's pair counts as its functions' pair."""
    return [list(k) for k in sorted({(function_id(p.new), function_id(p.match)) for p in pairs})]


def side(h: fr.Harness, case: runner.Case, patch: str, label: str) -> Doc:
    """One patch through stages 1-4, scored against `case`: whether a right pair survives the
    config's cuts, the function pairs handed on, and why the right pair is missed, when it is
    (`fragment_retrieval.miss`: "outside top 10" is crowding)."""
    c = h.config
    units, ranked, _ = h.candidates(patch, label)
    rows = fr.right_pairs(ranked, case)
    found = bool(fr.survives(rows, c.top_k, c.embedding_threshold))
    out: Doc = {
        "found": found,
        "pairs": pairs_of(fr.apply_cuts(ranked, c.top_k, c.embedding_threshold)),
    }
    if not found:
        assert case.planted is not None
        checked, indexed = fr.touches(units, case.planted), fr.touches(h.indexed, case.original)
        out["miss"] = fr.miss(rows, checked, indexed, c.top_k, c.embedding_threshold)
    return out


def measure(h: fr.Harness, target: str, raw: Doc, folder: Path) -> Doc:
    """One case: its plant patch and, if it has one, its control's, scored."""
    plant = runner.Case(
        raw["id"], "", runner.Region.from_dict(raw["original"]),
        runner.Region.from_dict(raw["planted"]),
    )  # fmt: skip
    out: Doc = {"target": target, **{k: raw[k] for k in CASE_KEYS}, "control": None}

    def text(patch: str) -> str:
        return (folder / patch).read_bytes().decode("utf-8")  # line endings kept

    out["plant"] = side(h, plant, text(raw["patch"]), raw["id"])
    if (control := raw["control"]) is not None:
        case = replace(plant, planted=runner.Region.from_dict(control["planted"]))
        out["control"] = side(h, case, text(control["patch"]), f"{raw['id']} control")
    return out


def diff_side(h: fr.Harness, seed: int = SEED) -> list[Doc]:
    """Each indexed function under the baseline floor (`new`), and a seeded sample as large of
    those at it or above (`sample`), searched as a diff that touches it would search it: with
    its indexed sub-blocks, their own ids excluded. Per function, the other functions its
    pairs reach. Empty for an arm with no function under the baseline floor."""
    floor = ARMS[BASELINE]
    functions = [u for u in h.indexed if u.level is m.Level.FUNCTION]
    new = [u for u in functions if len(u.statements) < floor]
    if not new:
        return []
    old = [u for u in functions if len(u.statements) >= floor]
    sample = random.Random(seed).sample(old, min(len(new), len(old)))
    blocks: dict[str, list[m.Unit]] = {}
    for u in h.indexed:
        if u.level is m.Level.BLOCK:
            blocks.setdefault(function_id(u), []).append(u)
    p, c = h.ports, h.config
    out = []
    for group, chosen in (("new", new), ("sample", sample)):
        for f in chosen:
            units = [f, *blocks.get(f.id, ())]
            vectors = embed(units, p.embedder, c, h.transform)
            excluded = frozenset(u.id for u in units)
            pairs = search(units, vectors, excluded, p.index, p.store, c)
            reached = {function_id(x.match) for x in pairs} - {f.id}
            out.append({"group": group, "id": f.id, "statements": len(f.statements),
                        "pairs": len(reached)})  # fmt: skip
    return out


# --- Scoring -------------------------------------------------------------------------------


def excluded(r: Doc) -> bool:
    """A case whose control the arm finds is left out of its survival."""
    return r["control"] is not None and r["control"]["found"]


def survival(rows: Iterable[Doc], exclude: bool = True) -> Doc:
    kept = [r for r in rows if not (exclude and excluded(r))]
    found = sum(r["plant"]["found"] for r in kept)
    misses: dict[str, int] = {}
    for r in kept:
        if "miss" in r["plant"]:
            misses[r["plant"]["miss"]] = misses.get(r["plant"]["miss"], 0) + 1
    n = len(kept)
    return {"n": n, "found": found, "survival": round(found / n, 3) if n else None,
            "wilson": fr.wilson(found, n), "misses": misses}  # fmt: skip


def mean_of(values: Sequence[int]) -> float | None:
    return round(mean(values), 3) if values else None


def compare(base: Sequence[Doc], low: Sequence[Doc], diff: Sequence[Doc]) -> Doc:
    """The lower arm's rows read against the baseline's, case by case (both of one target, or
    all), with the diff-side rows of the lower arm."""
    by_id = {(r["target"], r["id"]): r for r in base}
    pairs = [(by_id[(r["target"], r["id"])], r) for r in low]
    drops = [b for a, b in pairs if a["plant"].get("miss") == "dropped by F4"]
    kept = [r for r in drops if not excluded(r)]

    def delta(s: str) -> Doc:
        sides = [(a[s], b[s]) for a, b in pairs if a[s] is not None and b[s] is not None]
        sets = [({tuple(x) for x in a["pairs"]}, {tuple(x) for x in b["pairs"]}) for a, b in sides]
        added, dropped = [len(y - x) for x, y in sets], [len(x - y) for x, y in sets]
        return {
            "patches": len(sets),
            "added_mean": mean_of(added),
            "added_max": max(added, default=None),
            "dropped_mean": mean_of(dropped),
        }

    def of(group: str) -> Doc:
        values = [d["pairs"] for d in diff if d["group"] == group]
        return {"functions": len(values), "mean": mean_of(values)}

    return {
        "drops": len(drops),
        "drops_kept": len(kept),
        "drops_found": sum(r["plant"]["found"] for r in kept),
        "recovered": [b["id"] for a, b in pairs if b["plant"]["found"] and not a["plant"]["found"]],
        "lost": {
            b["id"]: b["plant"].get("miss")
            for a, b in pairs
            if a["plant"]["found"] and not b["plant"]["found"]
        },
        "control": delta("control"),
        "plant": delta("plant"),
        "diff_side": {"new": of("new"), "sample": of("sample")},
    }


def stops(by_target: Mapping[str, Doc], overall: Doc) -> list[str]:
    """D3's three readings: recovery and cases lost overall, the two costs per repository."""
    out = []
    if overall["drops_found"] < RECOVERY * overall["drops_kept"]:
        out.append(f"recovery below {RECOVERY}")
    if len(overall["lost"]) > LOST:
        out.append(f"more than {LOST} case lost")
    for t, c in by_target.items():
        if (c["control"]["added_mean"] or 0) > COST:
            out.append(f"index-side cost on {t} above {COST}")
        new, old = c["diff_side"]["new"]["mean"], c["diff_side"]["sample"]["mean"]
        if new is not None and new > (old or 0) + DIFF_COST:
            out.append(f"diff-side cost on {t} above the sample's plus {DIFF_COST}")
    return out


def summarise(arms: Mapping[str, Sequence[Doc]], diff: Mapping[str, Sequence[Doc]]) -> Doc:
    """Per arm, survival over the `duplication` cases, each arm excluding by its own controls;
    then each lower arm against the baseline, overall and per repository, and D3's stops."""
    dup = {a: [r for r in rows if r["kind"] == "duplication"] for a, rows in arms.items()}

    out: Doc = {"arms": {}}
    for a, rows in dup.items():
        out["arms"][a] = {
            "rule": survival(rows),
            "no_exclusion": survival(rows, exclude=False),
            "by_target": fr.grouped(rows, lambda r: r["target"], survival),
            "by_part_worth": fr.grouped(rows, lambda r: f"{r['part']} {r['worth']}", survival),
            "by_form": fr.grouped(rows, lambda r: str(r["form"]), survival),
        }
        if a == BASELINE:
            continue
        targets = sorted({r["target"] for r in rows})
        by_target = {
            t: compare(
                [r for r in dup[BASELINE] if r["target"] == t],
                [r for r in rows if r["target"] == t],
                [d for d in diff[a] if d["target"] == t],
            )
            for t in targets
        }
        overall = compare(dup[BASELINE], rows, diff[a])
        found = stops(by_target, overall)
        out[a] = {"overall": overall, "by_target": by_target,
                  "outcome": "pass" if not found else "stop", "stops": found}  # fmt: skip
    return out


# --- One target ----------------------------------------------------------------------------


def check_manifest(folder: Path = DATASET) -> None:
    """Raises `RuntimeError` when a file the set's manifest names has another SHA-256, the
    scripts in `CHANGEABLE` aside, as `tests/test_fragment_cases.py` checks the set."""
    manifest = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
    for name, digest in manifest["sha256"].items():
        if name in CHANGEABLE:
            continue
        if hashlib.sha256((REPO_ROOT / name).read_bytes()).hexdigest() != digest:
            raise RuntimeError(f"{name} differs from {folder.name}'s manifest")


def make_base(root: Path, doc: Doc, folder: Path) -> str:
    """The target's synthetic base, committed from `base.patch` on the pinned commit in the
    clone at `root` as `fragment_cases` made it; raises `RuntimeError` if it is another."""
    t = doc["target"]
    patch = (folder / t["base_patch"]).read_bytes().decode("utf-8")
    with mock.patch.dict(os.environ, fc.BASE_ENV):
        base = runner.commit_patch(root, t["pinned"], patch, fc.BASE_MESSAGE)
    if base != t["commit"]:
        raise RuntimeError(f"{t['name']}: base.patch gave {base}, not {t['commit']}")
    return base


def harness(ports: runner.Ports, config: m.Config, root: Path, info: m.IndexInfo) -> fr.Harness:
    """A `Harness` over the build `info`, loaded."""
    load_build(ports.index, ports.store, info)
    transform = ports.store.get_transform(info.key)
    assert transform is not None  # the build stored it
    indexed = prepare(parse_at(ports.repo, ports.parser, config, info.commit)[1], config)
    return fr.Harness(ports, config, transform, root, info, tuple(indexed))


@contextmanager
def open_target(name: str, config: m.Config) -> Iterator[tuple[fr.Harness, Doc, Doc]]:
    """A `Harness` over the target's index of its synthetic base under `config`, on the GPU
    only (the CPU's dtype gives other vectors), the target's dataset document, and how the
    index was had: its sizes, whether a build was reused, and the seconds it took."""
    path = DATASET / name / "dataset.json"
    doc = json.loads(path.read_text(encoding="utf-8"))
    dataset = runner.load_dataset(path)
    target = TARGETS[name]
    if doc["target"]["pinned"] != target.commit:
        raise ValueError(f"{name}: the set is for {doc['target']['pinned']}, not {target.commit}")
    data = runner.data_dir(dataset, config)
    runner.claim_data_dir(data, config)
    embedder = HuggingFaceEmbedder(
        config.embedding_model, device="cuda", instruction=config.embedding_instruction
    )
    judge = runner.FlagAllJudge(config.prompt_version)  # never called: `open_ports` needs one
    with (
        runner.scratch_clone(target) as root,
        runner.open_ports(root, data, config, judge, embedder) as ports,
    ):
        make_base(root, doc, path.parent)
        key = build_key(config, ports.embedder.identity)
        reused = reusable_build(ports.repo, ports.store, key, dataset.commit) is not None
        start = time.perf_counter()
        info = runner.ensure_index(dataset, ports, config)
        index = {"build": info.build, "functions": info.functions, "blocks": info.blocks,
                 "reused": reused, "seconds": round(time.perf_counter() - start, 1)}  # fmt: skip
        yield harness(ports, config, root, info), doc, index


def main(argv: Sequence[str] | None = None) -> int:
    a = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    a.add_argument("--arm", required=True, choices=ARMS)
    a.add_argument("--out", type=Path, required=True)
    a.add_argument("--targets", nargs="+", default=list(fc.DEFAULT_TARGETS),
                   choices=fc.DEFAULT_TARGETS)  # fmt: skip
    a.add_argument("--config", type=Path, default=REPO_ROOT / "src/toki/configs/v1.toml")
    args = a.parse_args(argv)
    base = config_arg(args.config)
    config = arm_config(base, args.arm)
    check_manifest()
    for name in args.targets:
        path = args.out / args.arm / f"{name}.json"
        if path.exists():
            print(f"{name}: {path} exists, kept", file=sys.stderr)
            continue
        with open_target(name, config) as (h, doc, index):
            rows = []
            for raw in doc["cases"]:
                rows.append(measure(h, name, raw, DATASET / name))
                print(f"{args.arm} {raw['id']} done", file=sys.stderr)
            diff = [{"target": name, **d} for d in diff_side(h)]
        write_json(path, {"target": doc["target"], "arm": args.arm,
                          "config": m.config_to_mapping(config), "index": index,
                          "ties": h.ties, "cases": rows, "diff_side": diff})  # fmt: skip
    paths = {arm: [args.out / arm / f"{n}.json" for n in fc.DEFAULT_TARGETS] for arm in ARMS}
    if all(p.exists() for ps in paths.values() for p in ps):
        docs = {arm: [json.loads(p.read_text(encoding="utf-8")) for p in ps]
                for arm, ps in paths.items()}  # fmt: skip
        for arm, ds in docs.items():
            if any(d["config"] != m.config_to_mapping(arm_config(base, arm)) for d in ds):
                sys.exit(f"an output of {arm} was made under another config")
        summary = summarise(
            {arm: [r for d in ds for r in d["cases"]] for arm, ds in docs.items()},
            {arm: [x for d in ds for x in d["diff_side"]] for arm, ds in docs.items()},
        )
        index = {arm: {d["target"]["name"]: d["index"] for d in ds} for arm, ds in docs.items()}
        write_json(args.out / "summary.json", {"index": index, "summary": summary})
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
