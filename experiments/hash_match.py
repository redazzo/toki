"""Measures what an equal normalised hash finds of copied code, and what it costs.

    uv run python -m experiments.hash_match [--config FILE] [--out FILE]

Hashes hono's units and statement runs (stage 2's fingerprint), then each patch's of
`partial-v1`, `fragments-v1` (with its controls) and `fragments-v2`, and pairs equal hashes,
with node-count floors. No embedding model and no judge. Arms, rule and output:
`experiments/README.md`, "Hash match".
"""

import argparse
import json
import random
import sys
from collections import Counter, defaultdict
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, replace
from math import comb
from pathlib import Path
from typing import Any

from experiments.common import SEED, config_arg, emit, load_target_units
from experiments.runner import (
    Case,
    Region,
    check_target,
    commit_patch,
    is_right,
    load_dataset,
    scratch_clone,
)
from experiments.target import HONO, REPO_ROOT
from yotadiff.model import (
    Config,
    Level,
    Unit,
    config_to_mapping,
    overlaps_any,
    statement_windows,
)
from yotadiff.pipeline import make_parser, make_repo
from yotadiff.ports import Parser, Repo
from yotadiff.stages.map_units import map_units
from yotadiff.stages.prepare import prepare

DATASETS = REPO_ROOT / "experiments/datasets"
SETS = ("partial-v1", "fragments-v1", "fragments-v2")
LENGTHS = tuple(range(2, 9))
ARMS = ("unit", *(f"run{n}" for n in LENGTHS))
FLOORS = (0, 20, 30, 50)
SAMPLE = 20
Doc = dict[str, Any]
Hashed = dict[str, list[Unit]]  # arm -> units or runs, each with its fingerprint


def size(unit: Unit) -> int:
    """A unit's or run's named nodes: the sum over its statements."""
    if any(s.nodes is None for s in unit.statements):
        raise ValueError(f"{unit.id}: statements without a node count (an old build?)")
    return sum(s.nodes or 0 for s in unit.statements)


def function_of(unit: Unit) -> str:
    """The function a unit, sub-block or run belongs to."""
    return unit.parent or unit.id


def hashed(units: Iterable[Unit], config: Config) -> Hashed:
    """Per arm, `units` prepared with F4's statement floors at 1: the units themselves, and
    each function's runs of every length (stride 1, a whole function of that length too)."""
    loose = replace(config, min_statements=1, min_block_statements=1)
    units = list(units)
    functions = [u for u in units if u.level is Level.FUNCTION]
    out: Hashed = {"unit": list(prepare(units, loose))}
    for n in LENGTHS:
        runs = (r for f in functions for r in statement_windows(f, 1, size=n, whole=True))
        out[f"run{n}"] = list(prepare(runs, loose))
    return out


@dataclass(frozen=True, slots=True)
class Index:
    """hono's units and runs by arm and fingerprint."""

    by_hash: dict[str, dict[str, list[Unit]]]

    @classmethod
    def of(cls, units: Hashed) -> "Index":
        by_hash: dict[str, dict[str, list[Unit]]] = {}
        for arm, us in units.items():
            table = by_hash.setdefault(arm, defaultdict(list))
            for u in us:
                table[str(u.fingerprint)].append(u)
        return cls(by_hash)

    def pairs(self, diff: Hashed, excluded: frozenset[str], case: Case) -> list[list[Any]]:
        """Each diff-side unit or run over a changed line paired with every index one of equal
        hash, outside the functions the diff replaces: [arm, size, right]."""
        out = []
        for arm, us in diff.items():
            for new in us:
                if not overlaps_any(new.lines, new.changed_lines):
                    continue
                n = size(new)
                for match in self.by_hash[arm].get(str(new.fingerprint), ()):
                    if function_of(match) not in excluded:
                        out.append([arm, n, is_right(case, new.ref, match.ref)])
        return out


def measure(
    index: Index, repo: Repo, parser: Parser, root: Path, config: Config, case: Case, label: str
) -> list[list[Any]]:
    """The equal-hash pairs of one patch."""
    head = commit_patch(root, HONO.commit, case.patch, label)
    diff = map_units(repo, parser, HONO.commit, head)
    return index.pairs(hashed(diff.units, config), diff.excluded, case)


def collisions(units: Hashed, rng: random.Random) -> Doc:
    """Per arm and floor, the equal-hash pairs of hono's units or runs between different
    functions, and a sample of `SAMPLE` of them at each floor over 0."""
    out: Doc = {}
    for arm, us in units.items():
        out[arm] = {}
        for floor in FLOORS:
            groups: dict[str, list[Unit]] = defaultdict(list)
            for u in us:
                if size(u) >= floor:
                    groups[str(u.fingerprint)].append(u)
            count, cross = 0, []
            for g in groups.values():
                per_function = Counter(function_of(u) for u in g)
                count += comb(len(g), 2) - sum(comb(k, 2) for k in per_function.values())
                if floor and len(per_function) > 1:
                    cross.append(g)
            row: Doc = {"pairs": count}
            if floor:
                row["sample"] = sample_pairs(cross, rng)
            out[arm][str(floor)] = row
    return out


def sample_pairs(groups: Sequence[list[Unit]], rng: random.Random) -> list[Doc]:
    """`SAMPLE` pairs from different functions, each from its own group, with their code."""
    picked = rng.sample(list(groups), min(SAMPLE, len(groups)))
    out = []
    for g in picked:
        a = rng.choice(g)
        b = rng.choice([u for u in g if function_of(u) != function_of(a)])
        out.append({"size": size(a), "a": _where(a), "b": _where(b), "code": [a.code, b.code]})
    return out


def _where(u: Unit) -> str:
    return f"{u.file}:{u.lines.start}-{u.lines.end}"


def plant_cases(set_name: str) -> list[tuple[Doc, Case, Case | None]]:
    """Each case's document, its plant and, for `fragments-v1`, its control: the same
    original, with the control's patch and planted region."""
    path = DATASETS / set_name / "dataset.json"
    dataset = load_dataset(path)
    check_target(dataset)
    raw = json.loads(path.read_text(encoding="utf-8"))["cases"]
    out = []
    for doc, case in zip(raw, dataset.cases, strict=True):
        control = None
        if set_name == "fragments-v1":
            c = doc["control"]
            with (path.parent / c["patch"]).open(encoding="utf-8", newline="") as f:
                patch = f.read()
            control = replace(case, patch=patch, planted=Region.from_dict(c["planted"]))
        out.append((doc, case, control))
    return out


def summarise(rows: Sequence[Doc]) -> Doc:
    """Per set, arm and floor: recall (eligible and all), control hits and other pairs per
    plant patch; `fragments-v2` by edit kind; the pooled other pairs; and which arms pass
    rules 1-3."""
    out: Doc = {"sets": {}, "pooled_other": {}, "passes_1_3": []}
    for arm in ARMS:
        for floor in FLOORS:
            key = f"{arm}@{floor}"
            other_total = patches = 0
            by_set: Doc = {}
            for s in SETS:
                rs = [r for r in rows if r["set"] == s]
                cell = _cell(rs, arm, floor)
                other_total += cell["other"]
                patches += len(rs)
                by_set[s] = cell
                out["sets"].setdefault(s, {})[key] = cell
            pooled = other_total / patches
            out["pooled_other"][key] = round(pooled, 3)
            p, f = by_set["partial-v1"], by_set["fragments-v1"]
            if floor and (
                f["control_hits"] == 0
                and p["eligible_recall"] >= 0.9
                and f["eligible_recall"] >= 0.8
                and pooled <= 0.5
            ):
                out["passes_1_3"].append(key)
    return out


def _cell(rows: Sequence[Doc], arm: str, floor: int) -> Doc:
    def kept(pairs: Iterable[list[Any]]) -> list[list[Any]]:
        return [p for p in pairs if p[0] == arm and p[1] >= floor]

    length = int(arm[3:]) if arm.startswith("run") else 0
    found = [r for r in rows if any(p[2] for p in kept(r["plant"]))]
    eligible = [r for r in rows if r["statements"] >= length]
    found_eligible = [r for r in found if r["statements"] >= length]
    cell: Doc = {
        "n": len(rows),
        "found": len(found),
        "recall": _ratio(len(found), len(rows)),
        "eligible": len(eligible),
        "eligible_recall": _ratio(len(found_eligible), len(eligible)),
        "other": sum(1 for r in rows for p in kept(r["plant"]) if not p[2]),
        "control_hits": sum(1 for r in rows if any(p[2] for p in kept(r.get("control", ())))),
    }
    kinds = sorted({r["edit"] for r in rows if "edit" in r})
    if kinds:
        cell["by_edit"] = {
            k: f"{sum(1 for r in found if r['edit'] == k)}/{sum(1 for r in rows if r['edit'] == k)}"
            for k in kinds
        }
    return cell


def _ratio(a: int, b: int) -> float:
    return round(a / b, 3) if b else 0.0


def run(config: Config, sets: Sequence[str] = SETS) -> Doc:
    """The whole measurement: hono's index, every patch's pairs, the summary, collisions."""
    repo_units = load_target_units(config)[1]
    index_units = hashed(repo_units, config)
    index = Index.of(index_units)
    parser = make_parser()
    rows: list[Doc] = []
    with scratch_clone() as root:
        repo = make_repo(root)
        for s in sets:
            for doc, case, control in plant_cases(s):
                row: Doc = {"set": s, "id": case.id, "statements": doc["statements"]}
                if "edit" in doc:
                    row["edit"] = doc["edit"]
                row["plant"] = measure(index, repo, parser, root, config, case, case.id)
                if control is not None:
                    label = f"{case.id} control"
                    row["control"] = measure(index, repo, parser, root, config, control, label)
                rows.append(row)
            print(f"{s} done", file=sys.stderr)
    return {
        "sets": list(sets),
        "arms": list(ARMS),
        "floors": list(FLOORS),
        "index_size": {arm: len(us) for arm, us in index_units.items()},
        "summary": summarise(rows),
        "collisions": collisions(index_units, random.Random(SEED)),
        "cases": rows,
    }


def main(argv: Sequence[str] | None = None) -> int:
    a = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    a.add_argument("--config", type=Path, default=REPO_ROOT / "config/v1.toml")
    a.add_argument("--out", type=Path, help="write the run's JSON here (default: stdout)")
    args = a.parse_args(argv)
    config = config_arg(args.config)
    doc = run(config)
    doc["config"] = config_to_mapping(config)
    emit(doc, args.out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
