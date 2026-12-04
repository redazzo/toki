"""Hash match v2: what an equal normalised hash of whole units, or of statement runs within
units, reaches of the real copied fragments, and what its pairs cost in judge calls.

    uv run python -m experiments.hash_proof --out DIR [--targets NAME ...] [--config FILE]

Per target, every unit at the base and every run of `RUN` statements cut from a function or a
sub-block is hashed (stage 2's fingerprint, F4's statement floors lifted); then each patch's
spans over its changed lines are looked up. fragments-real-v1's targets are read at their
synthetic base with every case's plant and control patch; hono at its pin with hash match's
three sets, for comparison. No embedding model and no judge. `DIR/<target>.json` per target
(a file that exists is not run again), `DIR/summary.json` once all are in. The counting and
the rule: `experiments/README.md`, "Hash proof".
"""

import argparse
import hashlib
import json
import math
import sys
from collections import defaultdict
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, replace
from pathlib import Path
from statistics import mean
from typing import Any

from experiments import floor_search as fs
from experiments import fragment_cases as fc
from experiments import hash_match as hm
from experiments.common import config_arg, load_target_units
from experiments.fragment_harvest import EXCLUDE
from experiments.runner import Case, Region, commit_patch, is_right, scratch_clone
from experiments.statement_runs import floorless, prepare_runs, statement_runs
from experiments.target import HONO, REPO_ROOT, TARGETS
from yotadiff.adapters.files import write_json
from yotadiff.model import (
    Config,
    Level,
    Unit,
    config_to_mapping,
    function_of,
    module_of,
    named_nodes,
    overlaps_any,
    path_excluded,
)
from yotadiff.pipeline import make_parser, make_repo, parse_at
from yotadiff.ports import Parser, Repo
from yotadiff.stages.map_units import map_units
from yotadiff.stages.prepare import prepare

ARMS = ("unit", "run")
FLOORS = (20, 30, 40)  # named nodes a span must reach on both sides (D2)
RUN = 4  # statements in a run
YIELD = 10  # worth copies among the F4 drops the chosen arm must reach (D4 (a))
COST = 1.0  # hash pairs a patch each cost target must stay under (D4 (b))
TOTAL_CAPS = (3, 5, 10)  # total pairs a diff function, read for D11
COST_TARGETS = fc.DEFAULT_TARGETS
ALL_TARGETS = (*COST_TARGETS, HONO.name)
# Trees whose pairs are marked as mirror pairs: the harvest's excluded mirrors, and hono's
# adapter mirror (`2026-11-29-fragment-hash-match`).
MIRRORS: dict[str, tuple[str, ...]] = {
    "typeorm": EXCLUDE["typeorm"],
    HONO.name: ("adapters/**", "src/adapter/**"),
}
# The floor search's baseline run, whose `dropped by F4` cases are the F4 drops.
FLOOR5 = REPO_ROOT / "experiments/logs/runs/2026-12-03-phase1-floor-search/floor5"
BANDS = (("2", 2), ("3-5", 5), ("6-10", 10), ("11-20", 20), (">20", math.inf))
Doc = dict[str, Any]


# --- Spans ---------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class Span:
    """A unit, or a run cut from one, prepared."""

    unit: Unit
    function: str  # the id of the function it sits in
    owner: str  # the id of the unit it is, or is cut from
    nodes: int
    raw: str  # SHA-256 of its token texts: equal on both sides of a verbatim copy

    @property
    def fingerprint(self) -> str:
        return str(self.unit.fingerprint)

    @property
    def where(self) -> str:
        return f"{self.unit.file}:{self.unit.lines.start}-{self.unit.lines.end}"


def _span(u: Unit, source: Unit) -> Span:
    raw = hashlib.sha256("\0".join(t.text for t in u.tokens).encode("utf-8")).hexdigest()
    return Span(u, function_of(source), source.id, named_nodes(u), raw)


def spans(units: Iterable[Unit], config: Config) -> dict[str, list[Span]]:
    """Per arm: the units, prepared with F4's statement floors lifted (`exclude_globs` kept);
    and the runs of `RUN` statements of each of them, a sub-block's too, kept once per
    function, lines and hash (a sub-block's run is often its function's too)."""
    prepared = prepare(units, floorless(config))
    runs: dict[tuple[str, int, int, str], Span] = {}
    for u in prepared:
        for r in prepare_runs(statement_runs(u, RUN, any_level=True), config):
            s = _span(r, u)
            runs.setdefault((s.function, r.lines.start, r.lines.end, s.fingerprint), s)
    return {"unit": [_span(u, u) for u in prepared], "run": list(runs.values())}


Index = dict[str, dict[str, list[Span]]]  # arm -> fingerprint -> spans


def index_of(by_arm: Mapping[str, Sequence[Span]]) -> Index:
    out: Index = {}
    for arm, ss in by_arm.items():
        table: dict[str, list[Span]] = {}
        for s in ss:
            table.setdefault(s.fingerprint, []).append(s)
        out[arm] = table
    return out


# --- One patch -----------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class Hit:
    """A diff span and an index span of equal hash."""

    arm: str
    new: Span
    match: Span
    excluded: bool  # the match is, or sits in, a unit the diff replaces (H17)


def hits(index: Index, diff: Mapping[str, Sequence[Span]], excluded: frozenset[str]) -> list[Hit]:
    """Each diff span over a changed line and the lowest floor with every index span of equal
    hash, a unit only at its own level (D14); marked when the match's unit or function is in
    `excluded`."""
    out = []
    for arm, ss in diff.items():
        for new in ss:
            if new.nodes < FLOORS[0] or not overlaps_any(new.unit.lines, new.unit.changed_lines):
                continue
            for match in index[arm].get(new.fingerprint, ()):
                if arm == "unit" and match.unit.level is not new.unit.level:
                    continue
                gone = match.owner in excluded or match.function in excluded
                out.append(Hit(arm, new, match, gone))
    return out


def nearness(new: Span, match: Span, roots: tuple[str, ...]) -> tuple[Any, ...]:
    """D11's order within a bucket: the same module first, then the most shared directories."""
    a, b = new.unit.file, match.unit.file
    shared = 0
    for x, y in zip(a.split("/")[:-1], b.split("/")[:-1], strict=False):
        if x != y:
            break
        shared += 1
    same = module_of(a, roots) == module_of(b, roots)
    return (not same, -shared, b, match.unit.lines.start, match.function)


def judged(
    hs: Sequence[Hit], case: Case | None, roots: tuple[str, ...], mirrors: tuple[str, ...]
) -> list[Doc]:
    """The pairs the judge would get from `hs` (one arm and floor, excluded hits left out):
    per diff function and bucket (one hash), the index function first by `nearness` (D11's
    one per bucket); then one pair per diff function and index function, every bucket between
    them merged. A pair is right when a bucket it came from holds a hit `is_right` for `case`:
    the member the cap took stands in for the original."""
    buckets: dict[tuple[str, str], list[Hit]] = defaultdict(list)
    for h in hs:
        buckets[(h.new.function, h.new.fingerprint)].append(h)
    merged: dict[tuple[str, str], list[tuple[Hit, bool, int]]] = defaultdict(list)
    for (f, _), group in sorted(buckets.items()):
        pick = min(group, key=lambda h: nearness(h.new, h.match, roots))
        right = case is not None and any(
            is_right(case, h.new.unit.ref, h.match.unit.ref) for h in group
        )
        size = len({h.match.function for h in group})
        merged[(f, pick.match.function)].append((pick, right, size))
    out = []
    for (f, g), entries in merged.items():
        top = max(entries, key=lambda e: (e[0].new.nodes, e[0].new.where))[0]
        verbatim = any(e[0].new.raw == e[0].match.raw for e in entries)
        out.append({
            "new_function": f, "match_function": g, "new": top.new.where,
            "match": top.match.where, "nodes": top.new.nodes,
            "form": "verbatim" if verbatim else "renamed",
            "mirror": any(path_excluded(s.unit.file, mirrors) for s in (top.new, top.match)),
            "right": any(e[1] for e in entries), "buckets": len(entries),
            "bucket": max(e[2] for e in entries),
        })  # fmt: skip
    return out


def capped(pairs: Sequence[Doc], cap: int) -> Doc:
    """The pairs left under a total cap per diff function, largest span first: the other pairs
    kept, and whether a right pair was cut."""
    by_function: dict[str, list[Doc]] = defaultdict(list)
    for p in pairs:
        by_function[p["new_function"]].append(p)
    kept = [
        p
        for ps in by_function.values()
        for p in sorted(ps, key=lambda p: (-p["nodes"], p["match"]))[:cap]
    ]
    right = any(p["right"] for p in pairs)
    return {"pairs": sum(not p["right"] for p in kept),
            "right_lost": right and not any(p["right"] for p in kept)}  # fmt: skip


def reading(
    hs: Sequence[Hit], floor: int, case: Case, plant: bool, roots: tuple[str, ...],
    mirrors: tuple[str, ...],
) -> Doc:  # fmt: skip
    """One patch at one arm's `floor`: whether a right hit is there (`reached`), and the pairs
    the judge would get, a plant patch's right pair left out of `pairs`. On a control patch
    every pair counts and `reached` is a control hit."""
    at = [h for h in hs if h.new.nodes >= floor and h.match.nodes >= floor]
    kept = [h for h in at if not h.excluded]
    pairs = judged(kept, case if plant else None, roots, mirrors)
    made = {(p["new_function"], p["match_function"]) for p in pairs}
    gone = {(h.new.function, h.match.function) for h in at if h.excluded} - made
    return {
        "reached": any(is_right(case, h.new.unit.ref, h.match.unit.ref) for h in kept),
        "pairs": sum(not p["right"] for p in pairs),
        "excluded": len(gone),
        "capped": {str(c): capped(pairs, c) for c in TOTAL_CAPS},
        "list": pairs,
    }


def measure(
    repo: Repo, parser: Parser, root: Path, base: str, index: Index, config: Config,
    case: Case, patch: str, label: str, plant: bool, mirrors: tuple[str, ...],
) -> Doc:  # fmt: skip
    """One patch, every arm and floor."""
    head = commit_patch(root, base, patch, label)
    diff = map_units(repo, parser, base, head)
    hs = hits(index, spans(diff.units, config), diff.excluded)
    roots = config.source_roots
    return {
        arm: {str(f): reading([h for h in hs if h.arm == arm], f, case, plant, roots, mirrors)
              for f in FLOORS}
        for arm in ARMS
    }  # fmt: skip


# --- Readings of the index alone -----------------------------------------------------------


def own(by_arm: Mapping[str, Sequence[Span]], roots: tuple[str, ...]) -> Doc:
    """Per arm and floor, each indexed function read as if newly added: the other functions
    its spans pair with, one per bucket by `nearness`; and the spread of bucket sizes
    (distinct functions per hash, buckets of two or more)."""
    out: Doc = {}
    for arm, ss in by_arm.items():
        out[arm] = {}
        for floor in FLOORS:
            table: dict[str, list[Span]] = defaultdict(list)
            for s in ss:
                if s.nodes >= floor:
                    table[s.fingerprint].append(s)
            reached: dict[str, set[str]] = defaultdict(set)
            for s in ss:
                if s.nodes < floor:
                    continue
                others = [m for m in table[s.fingerprint] if m.function != s.function
                          and (arm == "run" or m.unit.level is s.unit.level)]  # fmt: skip
                if others:
                    pick = min(others, key=lambda m: nearness(s, m, roots))
                    reached[s.function].add(pick.function)
            functions = {s.function for s in ss}
            counts = [len(reached.get(f, ())) for f in functions]
            sizes = [len({s.function for s in g}) for g in table.values()]
            out[arm][str(floor)] = {
                **spread(counts),
                "with_pairs": sum(c > 0 for c in counts),
                "buckets": histogram(n for n in sizes if n > 1),
            }
    return out


def left_out(units: Iterable[Unit], config: Config) -> Doc:
    """What `named_nodes` does not count (H25): units with no statement or no node, by level,
    and the mean share of a function's tokens outside its statements (its signature)."""
    kept = [u for u in units if not path_excluded(u.file, config.exclude_globs)]
    out: Doc = {}
    for level in Level:
        us = [u for u in kept if u.level is level]
        out[level.value] = {
            "units": len(us),
            "no_statements": sum(not u.statements for u in us),
            "no_nodes": sum(bool(u.statements) and named_nodes(u) == 0 for u in us),
        }
    shares = []
    for u in kept:
        if u.level is Level.FUNCTION and u.tokens:
            inside = sum(any(s.start <= t.start < s.end for s in u.statements) for t in u.tokens)
            shares.append(1 - inside / len(u.tokens))
    out["signature_token_share"] = round(mean(shares), 3) if shares else None
    return out


def spread(values: Sequence[int]) -> Doc:
    """Count, mean, 95th percentile (nearest rank) and maximum."""
    if not values:
        return {"n": 0, "mean": None, "p95": None, "max": None}
    ordered = sorted(values)
    p95 = ordered[max(0, math.ceil(0.95 * len(ordered)) - 1)]
    return {"n": len(values), "mean": round(mean(values), 3), "p95": p95, "max": ordered[-1]}


def histogram(sizes: Iterable[int]) -> Doc:
    """Bucket sizes in bands: 2, 3-5, 6-10, 11-20, over 20; and the largest."""
    bands = {k: 0 for k, _ in BANDS}
    largest = 0
    for n in sizes:
        largest = max(largest, n)
        key = next(k for k, top in BANDS if n <= top)
        bands[key] += 1
    return {**bands, "largest": largest}


# --- One target ----------------------------------------------------------------------------


def real_cases(name: str) -> tuple[Doc, list[tuple[Doc, Case, str, Case | None, str | None]]]:
    """fragments-real-v1's document for `name`, and each case with its plant and control
    (case and patch text, line endings kept), as `floor_search.measure` reads them."""
    folder = fc.OUT / name
    doc = json.loads((folder / "dataset.json").read_text(encoding="utf-8"))
    out = []
    for raw in doc["cases"]:
        plant = Case(raw["id"], "", Region.from_dict(raw["original"]),
                     Region.from_dict(raw["planted"]))  # fmt: skip
        text = (folder / raw["patch"]).read_bytes().decode("utf-8")
        control, ctext = None, None
        if (c := raw["control"]) is not None:
            control = replace(plant, planted=Region.from_dict(c["planted"]))
            ctext = (folder / c["patch"]).read_bytes().decode("utf-8")
        out.append((raw, plant, text, control, ctext))
    return doc, out


def run_target(name: str, config: Config) -> Doc:
    """Every patch of `name`'s cases measured against its base's index, and the readings of
    the index alone."""
    mirrors = MIRRORS.get(name, ())
    parser = make_parser()
    target = TARGETS[name]
    with scratch_clone(target) as root:
        repo = make_repo(root)
        if name == HONO.name:
            base = HONO.commit
            units = load_target_units(config)[1]
            cases = [
                ({"id": c.id, "set": s}, c, c.patch, ctl, None if ctl is None else ctl.patch)
                for s in hm.SETS
                for _, c, ctl in hm.plant_cases(s)
            ]
        else:
            doc, cases = real_cases(name)
            if doc["target"]["pinned"] != target.commit:
                raise ValueError(f"{name}: the set is for {doc['target']['pinned']}")
            base = fs.make_base(root, doc, fc.OUT / name)
            units = parse_at(repo, parser, config, base)[1]
        by_arm = spans(units, config)
        index = index_of(by_arm)
        rows = []
        for raw, plant, text, control, ctext in cases:
            row: Doc = {k: raw[k] for k in ("id", "set", "kind", "part") if k in raw}
            row["plant"] = measure(repo, parser, root, base, index, config, plant, text,
                                   plant.id, True, mirrors)  # fmt: skip
            row["control"] = None
            if control is not None and ctext is not None:
                row["control"] = measure(repo, parser, root, base, index, config, control,
                                         ctext, f"{plant.id} control", False, mirrors)  # fmt: skip
            rows.append(row)
            print(f"{name} {plant.id} done", file=sys.stderr)
    return {
        "target": target.to_dict(), "base": base, "config": config_to_mapping(config),
        "index_size": {arm: len(ss) for arm, ss in by_arm.items()},
        "own": own(by_arm, config.source_roots), "left_out": left_out(units, config),
        "cases": rows,
    }  # fmt: skip


# --- Summary and rule ----------------------------------------------------------------------


def patches(rows: Sequence[Doc]) -> list[Doc]:
    """Every plant and control reading of `rows`."""
    return [r[side] for r in rows for side in ("plant", "control") if r[side] is not None]


def cost(rows: Sequence[Doc], arm: str, floor: int) -> Doc:
    """One target's pairs a patch at an arm and floor, and the context D4 reports."""
    rs = [p[arm][str(floor)] for p in patches(rows)]
    other = [p for r in rs for p in r["list"] if not p["right"]]
    return {
        **spread([r["pairs"] for r in rs]),
        "mirror_mean": round(sum(p["mirror"] for p in other) / len(rs), 3) if rs else None,
        "verbatim": sum(p["form"] == "verbatim" for p in other),
        "control_hits": sum(
            c[arm][str(floor)]["reached"] for row in rows if (c := row["control"]) is not None
        ),
        "excluded": sum(r["excluded"] for r in rs),
        "buckets": histogram(p["bucket"] for p in other if p["bucket"] > 1),
        "capped": {
            str(c): {"mean": round(sum(r["capped"][str(c)]["pairs"] for r in rs) / len(rs), 3),
                     "right_lost": sum(r["capped"][str(c)]["right_lost"] for r in rs)}
            for c in TOTAL_CAPS
        } if rs else {},
    }  # fmt: skip


def drops(name: str) -> set[str]:
    """The floor search's `dropped by F4` cases of `name` (the floor5 arm)."""
    doc = json.loads((FLOOR5 / f"{name}.json").read_text(encoding="utf-8"))
    return {r["id"] for r in doc["cases"] if r["plant"].get("miss") == "dropped by F4"}


def reach(rows: Sequence[Doc], cases: Mapping[str, Doc], dropped: set[str]) -> Doc:
    """Per arm and floor, the cases a right hit reaches: the F4 drops, the worth ones among
    them, and every duplication."""
    out: Doc = {}
    for arm in ARMS:
        out[arm] = {}
        for floor in FLOORS:
            hit = {r["id"] for r in rows if r["plant"][arm][str(floor)]["reached"]}
            dup = [i for i, c in cases.items() if c["kind"] == "duplication"]
            worth = [i for i in dropped if cases[i]["worth"]]
            out[arm][str(floor)] = {
                "drops": f"{len(hit & dropped)}/{len(dropped)}",
                "worth": len(hit & set(worth)), "worth_of": len(worth),
                "worth_reached": sorted(hit & set(worth)),
                "duplications": f"{len(hit & set(dup))}/{len(dup)}",
            }  # fmt: skip
    return out


def rule(
    worth: Mapping[str, Mapping[int, int]], costs: Mapping[str, Mapping[int, Mapping[str, float]]]
) -> Doc:
    """D4's rule. Each arm's floor is the highest at which it reaches `YIELD` worth copies and
    every cost target's mean is under `COST`. D1: the unit arm is taken when it has a floor,
    or when it reaches `YIELD` at any floor (it then fails on cost); else the run arm."""
    floors: dict[str, int | None] = {}
    for arm in ARMS:
        ok = [
            f
            for f in FLOORS
            if worth[arm][f] >= YIELD and all(c < COST for c in costs[arm][f].values())
        ]
        floors[arm] = max(ok, default=None)
    unit_yields = any(worth["unit"][f] >= YIELD for f in FLOORS)
    arm = "unit" if floors["unit"] is not None or unit_yields else "run"
    floor = floors[arm]
    return {"floors": floors, "arm": arm, "floor": floor,
            "outcome": "pass" if floor is not None else "fail"}  # fmt: skip


def summarise(docs: Mapping[str, Doc]) -> Doc:
    """Cost per target, arm and floor; reach per cost target and pooled; the worth copies by
    donor; the rule."""
    out: Doc = {"cost": {}, "reach": {}, "own": {}, "left_out": {}, "worth_copies": []}
    pooled: dict[str, dict[int, int]] = {a: dict.fromkeys(FLOORS, 0) for a in ARMS}
    for name, doc in docs.items():
        rows = doc["cases"]
        out["cost"][name] = {a: {str(f): cost(rows, a, f) for f in FLOORS} for a in ARMS}
        out["own"][name], out["left_out"][name] = doc["own"], doc["left_out"]
        if name not in COST_TARGETS:
            continue
        cases = {c["id"]: c for c in fc_cases(name)}
        dropped = drops(name)
        out["reach"][name] = reach(rows, cases, dropped)
        for a in ARMS:
            for f in FLOORS:
                pooled[a][f] += out["reach"][name][a][str(f)]["worth"]
        by_id = {r["id"]: r for r in rows}
        for i in sorted(dropped):
            c = cases[i]
            if c["worth"]:
                out["worth_copies"].append({
                    "id": i, "part": c["part"], "group": c["group"], "form": c["form"],
                    "nodes": c["nodes"], "flipped": c["label"]["flipped"],
                    "donor": f"{c['donor']['file']}:{c['donor']['function']}",
                    "reached": {f"{a}@{f}": by_id[i]["plant"][a][str(f)]["reached"]
                                for a in ARMS for f in FLOORS},
                })  # fmt: skip
    costs = {a: {f: {t: out["cost"][t][a][str(f)]["mean"] or 0.0 for t in COST_TARGETS}
                 for f in FLOORS} for a in ARMS}  # fmt: skip
    out["worth_pooled"] = {a: {str(f): n for f, n in fs_.items()} for a, fs_ in pooled.items()}
    out["rule"] = rule(pooled, costs)
    return out


def fc_cases(name: str) -> list[Doc]:
    cases: list[Doc] = json.loads((fc.OUT / name / "dataset.json").read_text(encoding="utf-8"))[
        "cases"
    ]
    return cases


def main(argv: Sequence[str] | None = None) -> int:
    a = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    a.add_argument("--out", type=Path, required=True)
    a.add_argument("--targets", nargs="+", default=list(ALL_TARGETS), choices=ALL_TARGETS)
    a.add_argument("--config", type=Path, default=REPO_ROOT / "config/v1.toml")
    args = a.parse_args(argv)
    config = config_arg(args.config)
    fs.check_manifest()
    for name in args.targets:
        path = args.out / f"{name}.json"
        if path.exists():
            print(f"{name}: {path} exists, kept", file=sys.stderr)
            continue
        write_json(path, run_target(name, config))
    paths = {n: args.out / f"{n}.json" for n in ALL_TARGETS}
    if all(p.exists() for p in paths.values()):
        docs = {n: json.loads(p.read_text(encoding="utf-8")) for n, p in paths.items()}
        if any(d["config"] != config_to_mapping(config) for d in docs.values()):
            sys.exit("an output was made under another config")
        write_json(args.out / "summary.json", summarise(docs))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
