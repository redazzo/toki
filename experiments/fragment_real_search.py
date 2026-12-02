"""What stage 4 finds of the real copied fragments in fragments-real-v1, with windows and
without, the window pair cap in place.

    uv run --group models python -m experiments.fragment_real_search [--targets NAME ...]
        [--config FILE] [--out DIR]

Per target: its synthetic base made from `base.patch` in a scratch clone, one windowed index of
that base (reused from the data directory when a check could take it), then every case's patch
and its control's through stages 1-4 as `pipeline.check` composes them. No judge is called.
`DIR` gets `<target>.json` per target (a target whose file exists is not run again) and
`summary.json` once every target is in. The rule: `logs/2026-12-02-fragment-real-search.md`,
"Question".
"""

import argparse
import hashlib
import json
import os
import sys
from collections import Counter
from collections.abc import Iterable, Iterator, Mapping, Sequence
from contextlib import contextmanager
from dataclasses import dataclass, replace
from pathlib import Path
from statistics import mean
from typing import cast
from unittest import mock

from experiments import fragment_built_check as fb
from experiments import fragment_cases as fc
from experiments import fragment_retrieval as fr
from experiments import runner
from experiments.common import config_arg
from experiments.target import REPO_ROOT, TARGETS
from yotadiff import model as m
from yotadiff.adapters.files import write_json
from yotadiff.adapters.hf_embedder import HuggingFaceEmbedder
from yotadiff.pipeline import load_build, parse_at
from yotadiff.ports import VectorIndex
from yotadiff.stages.embed import embed
from yotadiff.stages.map_units import map_units
from yotadiff.stages.prepare import prepare
from yotadiff.stages.search import search, search_windows

DATASET = fc.OUT
OUT = REPO_ROOT / "experiments/logs/runs/2026-12-02-fragment-real-search"
CUT = 0.75  # `window_threshold`, the 2026-11-25 built check's
BAR = 0.9  # survival with windows (D6)
COST = 1.0  # mean added pairs per control patch, on each repository (D6)
ARMS = ("v1", "windows")
CASE_KEYS = ("id", "part", "group", "kind", "shape", "patch_shape", "form", "same_file",
             "statements", "sub_blocks", "worth")  # fmt: skip
Doc = fr.Doc
Key = tuple[str, str]  # (new function id, match function id)


# --- Stage 4 on one patch ------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class Stage4:
    """What stage 4 made of one patch: the prepared diff units, `search`'s pairs, what
    `search_windows` handed on, every window hit (diff window, index window) it saw, and per
    new function the pairs its windows put forward that v1 lacks, best window first, before
    the cap."""

    units: tuple[m.Unit, ...]
    v1: tuple[m.Pair, ...]
    pairs: tuple[m.Pair, ...]
    hits: tuple[m.Pair, ...]
    candidates: Mapping[str, tuple[tuple[str, float], ...]]

    def added(self) -> list[Key]:
        """The function pairs windows add, as `fragment_built_check` counts them (D22)."""
        return cast(list[Key], fb.Built(self.v1, self.pairs, self.hits).added()["added"])

    def cut_by_cap(self, top_k: int) -> int:
        return sum(max(0, len(c) - top_k) for c in self.candidates.values())


def parents(x: m.Pair) -> Key:
    """A window hit's two functions."""
    assert x.new.parent is not None and x.match.parent is not None
    return x.new.parent, x.match.parent


def candidates(
    v1: Iterable[m.Pair], hits: Iterable[m.Pair], cut: float
) -> dict[str, tuple[tuple[str, float], ...]]:
    """Per new function, the function pairs its window hits at or above `cut` put forward and
    v1's pairs do not hold, with the best window's cosine, best first: the list
    `search_windows` caps."""
    best: dict[Key, float] = {}
    for h in hits:
        if h.scores.embedding_cosine >= cut:
            key = parents(h)
            best[key] = max(h.scores.embedding_cosine, best.get(key, 0.0))
    for p in v1:
        if p.match.change is None:  # as `search_windows`: an index unit has no `change`
            best.pop((p.new.id, p.match.id), None)
    out: dict[str, list[tuple[str, float]]] = {}
    for (new, match), score in sorted(best.items(), key=lambda b: -b[1]):
        out.setdefault(new, []).append((match, score))
    return {k: tuple(v) for k, v in out.items()}


def run_patch(h: fr.Harness, patch: str, label: str) -> Stage4:
    """Stages 1-4 on `patch`, composed as `pipeline.check` composes them. Raises
    `RuntimeError` unless the pairs `search_windows` adds are, per new function, the first
    `top_k` of its `candidates` (the cap)."""
    p, c = h.ports, h.config
    index = fb._WindowHits(p.index)
    port = cast(VectorIndex, index)
    head = runner.commit_patch(h.root, h.base, patch, label)
    diff = map_units(p.repo, p.parser, h.base, head)
    units = prepare(diff.units, c)
    vectors = embed(units, p.embedder, c, h.transform)
    v1 = search(units, vectors, diff.excluded, port, p.store, c)
    made = (w for u in units for w in m.statement_windows(u, m.DIFF_WINDOW_STRIDE))
    windows = prepare((w for w in made if m.overlaps_any(w.lines, w.changed_lines)), c)
    ws = embed(windows, p.embedder, c, h.transform)
    pairs = search_windows(v1, units, vectors, windows, ws, diff.excluded, port, p.store, c)
    known = p.store.get_units({hit.unit_id for found in index.hits for hit in found})
    hits = tuple(
        m.Pair(w, known[hit.unit_id], m.Scores(hit.score))
        for w, found in zip(windows, index.hits, strict=True)
        for hit in found
    )
    lists = candidates(v1, hits, c.window_threshold)
    added = sorted((x.new.id, x.match.id) for x in pairs[len(v1) :])
    capped = sorted((new, match) for new, cs in lists.items() for match, _ in cs[: c.top_k])
    if added != capped:
        raise RuntimeError(f"{label}: the window pairs handed on are not the capped candidates")
    return Stage4(tuple(units), tuple(v1), pairs, hits, lists)


# --- Scoring -------------------------------------------------------------------------------


def side(case: runner.Case, s4: Stage4, indexed: Sequence[m.Unit], top_k: int, cut: float) -> Doc:
    """One patch scored against `case`: whether v1, and the windows after the cap, hand on a
    right pair; the best right window; the right pair's rank in its function's `candidates`;
    the pairs windows add and the cap cut; and why the windows miss, when they do."""
    v1 = any(runner.is_right(case, p.new.ref, p.match.ref) for p in s4.v1)
    right = [x for x in s4.hits if runner.is_right(case, x.new.ref, x.match.ref)]
    best = max((x.scores.embedding_cosine for x in right), default=None)
    over = {parents(x) for x in right if x.scores.embedding_cosine >= cut}
    handed = {(p.new.id, p.match.id) for p in s4.pairs if p.scores.window is not None}
    ranks = [
        i
        for new, match in over
        for i, (found, _) in enumerate(s4.candidates.get(new, ()), 1)
        if found == match
    ]
    windows = v1 or bool(over & handed)
    out: Doc = {
        "v1": v1,
        "windows": windows,
        "window": None if best is None else round(best, 5),
        "rank": min(ranks, default=None),
        "functions": any(runner.is_right(case, p.new.ref, p.match.ref) for p in s4.pairs),
        "added": len(s4.added()),
        "cut_by_cap": s4.cut_by_cap(top_k),
    }
    if not windows:
        assert case.planted is not None
        if not (fr.touches(s4.units, case.planted) and fr.touches(indexed, case.original)):
            out["miss"] = "dropped by F4"
        elif best is None:
            out["miss"] = "no right window hit"
        else:
            out["miss"] = "below cut" if best < cut else "cut by the cap"
    return out


def survival(rows: Iterable[Doc], arm: str, exclude: bool = True) -> Doc:
    """The share of cases whose plant `arm` finds; with `exclude`, a case whose control it
    finds too is left out (a case without a control never is)."""
    n = found = excluded = 0
    misses: Counter[str] = Counter()
    for r in rows:
        if exclude and r["control"] is not None and r["control"][arm]:
            excluded += 1
            continue
        n += 1
        if r["plant"][arm]:
            found += 1
        elif "miss" in r["plant"]:
            misses[r["plant"]["miss"]] += 1
    return {
        "n": n,
        "found": found,
        "survival": round(found / n, 3) if n else None,
        "wilson": fr.wilson(found, n),
        "excluded": excluded,
        "misses": dict(misses) if arm == "windows" else {},
    }


def cost(rows: Sequence[Doc]) -> Doc:
    """The pairs windows add per control and per plant patch, and what the cap cut."""
    controls = [r["control"] for r in rows if r["control"] is not None]
    plants = [r["plant"] for r in rows]

    def of(sides: Sequence[Doc]) -> Doc:
        added = [s["added"] for s in sides]
        return {
            "patches": len(sides),
            "mean": round(mean(added), 3) if added else None,
            "max": max(added, default=None),
            "cut_by_cap": sum(s["cut_by_cap"] for s in sides),
            "patches_cut": sum(s["cut_by_cap"] > 0 for s in sides),
        }

    return {"control": of(controls), "plant": of(plants)}


def readings(rows: Sequence[Doc]) -> Doc:
    return {arm: survival(rows, arm) for arm in ARMS}


def summarise(rows: Sequence[Doc]) -> Doc:
    """The rule over the `duplication` cases (D6), and the readings reported beside it."""
    dup = [r for r in rows if r["kind"] == "duplication"]
    edited = [r for r in rows if r["kind"] == "edited"]

    def by(key: str, cases: Sequence[Doc] = dup) -> Doc:
        return fr.grouped(cases, lambda c: str(c[key]), readings)

    rule = readings(dup)
    costs = fr.grouped(dup, lambda c: c["target"], cost)
    stops = []
    if (rule["v1"]["survival"] or 0) >= BAR:
        stops.append("v1 alone reaches the bar")
    if (rule["windows"]["survival"] or 0) < BAR:
        stops.append("survival with windows below the bar")
    stops += [
        f"cost on {t} above {COST}" for t, c in costs.items() if (c["control"]["mean"] or 0) > COST
    ]
    found_by_windows = [r for r in dup if r["plant"]["windows"] and not r["plant"]["v1"]]
    ranks = Counter(str(r["plant"]["rank"]) for r in dup if not r["plant"]["v1"])
    return {
        "rule": rule,
        "cost": costs,
        "outcome": "pass" if not stops else "stop",
        "stops": stops,
        "no_exclusion": {arm: survival(dup, arm, exclude=False) for arm in ARMS},
        "by_part": by("part"),
        "by_target": by("target"),
        "by_form": by("form"),
        "by_patch_shape": by("patch_shape"),
        "by_worth": by("worth"),
        "by_part_worth": fr.grouped(dup, lambda c: f"{c['part']} {c['worth']}", readings),
        "sub_blocks_0": readings([r for r in dup if r["sub_blocks"] == 0]),
        "ranks": {
            "found_by_windows_only": len(found_by_windows),
            "of_right_pairs": dict(sorted(ranks.items())),
        },
        "edited": {
            "readings": readings(edited),
            "no_exclusion": {arm: survival(edited, arm, exclude=False) for arm in ARMS},
            "cost": fr.grouped(edited, lambda c: c["target"], cost),
        },
        "cost_all_cases": fr.grouped(rows, lambda c: c["target"], cost),
    }


# --- One target ----------------------------------------------------------------------------


def check_manifest(folder: Path = DATASET) -> None:
    """Raises `RuntimeError` when a file the set's manifest names has another SHA-256."""
    manifest = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
    for name, digest in manifest["sha256"].items():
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


@contextmanager
def open_target(name: str, config: m.Config) -> Iterator[tuple[fr.Harness, Doc]]:
    """A `Harness` over the target's windowed index of its synthetic base, on the GPU only
    (the CPU's dtype gives other vectors), and the target's dataset document."""
    path = DATASET / name / "dataset.json"
    doc = json.loads(path.read_text(encoding="utf-8"))
    dataset = runner.load_dataset(path)
    target = TARGETS[name]
    if doc["target"]["pinned"] != target.commit:
        raise ValueError(f"{name}: the set is for {doc['target']['pinned']}, not {target.commit}")
    data = runner.data_dir(dataset, config)
    runner.claim_data_dir(data, config)
    embedder = HuggingFaceEmbedder(config.embedding_model, device="cuda")
    judge = runner.FlagAllJudge(config.prompt_version)  # never called: `open_ports` needs one
    with (
        runner.scratch_clone(target) as root,
        runner.open_ports(root, data, config, judge, embedder) as ports,
    ):
        make_base(root, doc, path.parent)
        info = runner.ensure_index(dataset, ports, config)
        load_build(ports.index, ports.store, info)
        transform = ports.store.get_transform(config.version)
        assert transform is not None  # `ensure_index` stored it
        indexed = prepare(parse_at(ports.repo, ports.parser, config, info.commit)[1], config)
        yield fr.Harness(ports, config, transform, root, info, tuple(indexed)), doc


def measure(h: fr.Harness, target: str, raw: Doc, folder: Path) -> Doc:
    """One case: its plant patch and, if it has one, its control's, scored."""
    c = h.config
    plant = runner.Case(
        raw["id"], "", runner.Region.from_dict(raw["original"]),
        runner.Region.from_dict(raw["planted"]),
    )  # fmt: skip
    out: Doc = {"target": target, **{k: raw[k] for k in CASE_KEYS}, "control": None}

    def scored(case: runner.Case, patch: str, label: str) -> Doc:
        text = (folder / patch).read_bytes().decode("utf-8")  # line endings kept
        return side(case, run_patch(h, text, label), h.indexed, c.top_k, c.window_threshold)

    out["plant"] = scored(plant, raw["patch"], raw["id"])
    if (control := raw["control"]) is not None:
        case = replace(plant, planted=runner.Region.from_dict(control["planted"]))
        out["control"] = scored(case, control["patch"], f"{raw['id']} control")
    return out


def main(argv: Sequence[str] | None = None) -> int:
    a = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    a.add_argument("--targets", nargs="+", default=list(fc.DEFAULT_TARGETS),
                   choices=fc.DEFAULT_TARGETS)  # fmt: skip
    a.add_argument("--config", type=Path, default=REPO_ROOT / "config/v1.toml")
    a.add_argument("--out", type=Path, default=OUT)
    args = a.parse_args(argv)
    v1 = runner.retrieval_config(config_arg(args.config))
    config = replace(v1, windows_enabled=True, window_threshold=CUT)
    mapping = m.config_to_mapping(config)
    check_manifest()
    for name in args.targets:
        path = args.out / f"{name}.json"
        if path.exists():
            print(f"{name}: {path} exists, kept", file=sys.stderr)
            continue
        folder = DATASET / name
        with open_target(name, config) as (h, doc):
            rows = []
            for raw in doc["cases"]:
                rows.append(measure(h, name, raw, folder))
                print(f"{raw['id']} done", file=sys.stderr)
            info = h.info
        write_json(path, {
            "target": doc["target"], "config": mapping,
            "index": {"build": info.build, "functions": info.functions, "blocks": info.blocks,
                      "windows": info.windows},
            "cases": rows,
        })  # fmt: skip
    paths = [args.out / f"{n}.json" for n in fc.DEFAULT_TARGETS]
    if all(p.exists() for p in paths):
        docs = [json.loads(p.read_text(encoding="utf-8")) for p in paths]
        if any(d["config"] != mapping for d in docs):
            sys.exit("a target's output was made under another config")
        rows = [r for d in docs for r in d["cases"]]
        write_json(args.out / "summary.json", {"config": mapping, "summary": summarise(rows)})
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
