"""Builds the real copied-fragments set from the fragment harvest's candidates, with no model
and no judge.

    uv run python -m experiments.fragment_cases [--config FILE] [--labels FILE] [--out DIR]

Per target, one synthetic base: the pinned commit with every case's copy and control removed,
as whole lines. Each case's patch re-adds its copy on that base, so one index of the base
serves every case. The rules, the output and the split: `experiments/README.md`,
"Datasets", `fragments-real-v<N>`.
"""

import argparse
import hashlib
import json
import random
import subprocess
from collections import Counter, defaultdict
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any
from unittest import mock

import tree_sitter_typescript
from tree_sitter import Language
from tree_sitter import Parser as TSParser

from experiments import runner
from experiments.common import (
    SEED,
    config_arg,
    load_target_units,
    newline_lines,
    unified_patch,
    write_dataset,
)
from experiments.fragment_harvest import NODES, RUN, Side, run_fingerprints
from experiments.target import REPO_ROOT, TARGETS, Target, fetch
from yotadiff.adapters.files import write_json
from yotadiff.adapters.ts_parser import TypeScriptParser
from yotadiff.model import Config, Level, LineRange, Unit, components, overlaps_any, under_root

VERSION = 1
NAME = "fragments-real"
HARVEST = REPO_ROOT / "experiments/logs/runs/2026-12-02-fragment-harvest"
OUT = REPO_ROOT / "experiments/datasets" / f"{NAME}-v{VERSION}"
LABELS = REPO_ROOT / "experiments/datasets" / f"{NAME}-v{VERSION}.labels.json"
DEFAULT_TARGETS = ("typeorm", "mikro-orm", "ionic-framework")
HELD_OUT = 2 / 3  # of each stratum's groups
SHAPES = ("added", "new")  # how a patch re-adds the copy: the run, or its whole function
# The base commit's fixed dates (the runner fixes the identity), so a patch gives one commit.
BASE_ENV = {
    "GIT_AUTHOR_DATE": "2026-12-02T00:00:00+00:00",
    "GIT_COMMITTER_DATE": "2026-12-02T00:00:00+00:00",
}
BASE_MESSAGE = f"{NAME}-v{VERSION}: every case's copy and control removed"
Doc = dict[str, Any]
Lines = dict[str, list[str]]  # file lines, with their endings, by path


@dataclass(frozen=True, slots=True)
class Item:
    """One harvested duplication or edited candidate."""

    id: str  # `<target>-<harvest id>`
    kind: str  # `duplication` or `edited`
    doc: Doc  # the harvest's entry
    a: Side
    b: Side


@dataclass(frozen=True, slots=True)
class Built:
    """A case as built, at the pinned commit: the copy (`host`), how its patch re-adds it,
    and the control the base also lacks."""

    item: Item
    host: Side
    donor: Side
    patch_shape: str
    removed: LineRange  # the host-file lines the base lacks and the patch re-adds
    control: LineRange | None  # host-file lines, likewise
    control_kind: str | None  # `run` or `function`
    fallback: bool  # the seeded side or patch shape did not fit, so another was taken


def _key(file: str, symbol: str, lines: Sequence[int]) -> tuple[str, str, int, int]:
    return file, symbol, lines[0], lines[1]


def items(target: Target, harvest: Doc, units: Iterable[Unit]) -> list[Item]:
    """The harvest's duplications, then its edited candidates, their functions found among
    `units` by file, symbol and lines."""
    by_key = {_key(u.file, u.symbol, u.lines.to_list()): u for u in units
              if u.level is Level.FUNCTION}  # fmt: skip

    def side(s: Doc) -> Side:
        return Side(by_key[_key(s["file"], s["function"], s["function_lines"])], *s["statements"])

    return [
        Item(f"{target.name}-{d['id']}", kind, d, side(d["a"]), side(d["b"]))
        for kind, key in (("duplication", "duplications"), ("edited", "edited"))
        for d in harvest[key]
    ]


def line_exclusive(side: Side) -> bool:
    """True when the side's lines hold nothing outside its statements but indentation and a
    trailing `//` comment, so removing the lines removes only the side."""
    code, st = side.function.code, side.function.statements
    start, end = st[side.start].start, st[side.end - 1].end
    before = code[code.rfind("\n", 0, start) + 1 : start]
    stop = code.find("\n", end)
    after = code[end : len(code) if stop < 0 else stop].strip()
    return not before.strip() and (not after or after.startswith("//"))


_TS = TSParser(Language(tree_sitter_typescript.language_typescript()))
_TSX = TSParser(Language(tree_sitter_typescript.language_tsx()))


def parses(path: str, text: str) -> bool:
    """True when tree-sitter finds no syntax error in `text`."""
    return not (_TSX if path.endswith(".tsx") else _TS).parse(text.encode()).root_node.has_error


def without(lines: Sequence[str], ranges: Iterable[LineRange]) -> list[str]:
    """`lines` with every line in `ranges` left out."""
    gone = {n for r in ranges for n in range(r.start, r.end + 1)}
    return [t for n, t in enumerate(lines, 1) if n not in gone]


def base_line(removed: Iterable[LineRange], line: int) -> int:
    """Where a kept line, or the start of a removed range, sits once `removed` are gone."""
    return line - sum(len(r) for r in removed if r.end < line)


@dataclass
class Plan:
    """One target's base as it grows: the lines removed and the lines cases need kept, per
    file. A removal is taken only if the file still parses wherever it parsed before."""

    source: Lines
    removed: dict[str, list[LineRange]] = field(default_factory=lambda: defaultdict(list))
    kept: dict[str, list[LineRange]] = field(default_factory=lambda: defaultdict(list))

    def free(self, file: str, lines: LineRange) -> bool:
        return not any(lines.overlaps(r) for r in self.removed[file] + self.kept[file])

    def removable(self, file: str, *ranges: LineRange) -> bool:
        """True when `ranges` are free and the file without them (and what is removed
        already) parses, or did not parse at the pinned commit either."""
        if not all(self.free(file, r) for r in ranges):
            return False
        whole = "".join(self.source[file])
        cut = "".join(without(self.source[file], [*self.removed[file], *ranges]))
        return parses(file, cut) or not parses(file, whole)

    def base(self, file: str) -> list[str]:
        return without(self.source[file], self.removed[file])


class Uniqueness:
    """Which `RUN`-statement runs of a target's functions have an equal elsewhere."""

    def __init__(self, functions: Sequence[Unit], config: Config) -> None:
        self.prints = {f.id: run_fingerprints(f, RUN, config) for f in functions}
        self.counts = Counter(fp for fps in self.prints.values() for fp in fps)

    def clean(self, f: Unit, start: int, end: int) -> bool:
        """True when no `RUN`-run in statements `start` to `end` of `f` has an equal."""
        fps = self.prints.get(f.id)
        if fps is None or end - start < RUN:
            return False
        return all(self.counts[fps[i]] == 1 for i in range(start, end - RUN + 1))


def control_run(host: Side, removed: LineRange, others: Sequence[Unit], plan: Plan,
                unique: Uniqueness, rng: random.Random) -> LineRange | None:  # fmt: skip
    """A run of the host side's length, whole statements on lines of its own, `NODES`
    nodes and no equal elsewhere, outside `removed` and every taken range: in the host
    function if one fits, else in another function of the host file; drawn by `rng`."""
    n = host.end - host.start
    for fs in ([host.function], others):
        found = []
        for f in fs:
            for i in range(len(f.statements) - n + 1):
                s = Side(f, i, i + n)
                if (s.nodes >= NODES and unique.clean(f, i, i + n) and s.balanced
                        and line_exclusive(s) and not s.lines.overlaps(removed)):  # fmt: skip
                    found.append(s.lines)
        rng.shuffle(found)
        for lines in found:
            if plan.removable(host.function.file, removed, lines):
                return lines
    return None


def control_function(host: Unit, others: Sequence[Unit], plan: Plan, unique: Uniqueness,
                     config: Config) -> LineRange | None:  # fmt: skip
    """Another function of the host file that passes F4, has no `RUN`-run with an equal
    elsewhere and can be removed with the host: the nearest in statements to the host."""
    found = [f for f in others if not config.is_noise(f) and not f.lines.overlaps(host.lines)
             and unique.clean(f, 0, len(f.statements))]  # fmt: skip
    found.sort(key=lambda f: (abs(len(f.statements) - len(host.statements)), f.id))
    return next((f.lines for f in found if plan.removable(f.file, host.lines, f.lines)), None)


def build(items_: Sequence[Item], functions: Sequence[Unit], plan: Plan, config: Config,
          rng: random.Random) -> tuple[list[Built], list[Doc]]:  # fmt: skip
    """Each item as a case, in an order drawn by `rng`: the copy's side and the patch shape
    drawn (shapes in equal parts), else the first of the other side, then `added` on either
    side, that keeps every earlier case's donor and leaves the file parsing; with a control
    if one fits. Items with no fit are dropped, with the reason."""
    unique = Uniqueness(functions, config)
    by_file: dict[str, list[Unit]] = defaultdict(list)
    for f in functions:
        by_file[f.file].append(f)
    order = list(items_)
    rng.shuffle(order)
    out, dropped = [], []
    for x, it in enumerate(order):
        first = rng.random() < 0.5
        shape = SHAPES[x % 2]
        sides = [(it.a, it.b), (it.b, it.a)] if first else [(it.b, it.a), (it.a, it.b)]
        tries = [(h, d, shape) for h, d in sides] + [(h, d, "added") for h, d in sides]
        done = None
        why = []
        for n, (host, donor, s) in enumerate(dict.fromkeys(tries)):
            removed = host.lines if s == "added" else host.function.lines
            if s == "added" and not line_exclusive(host):
                why.append("shares_lines")
            elif host.function.file == donor.function.file and removed.overlaps(donor.lines):
                why.append("holds_donor")
            elif overlaps_any(donor.lines, plan.removed[donor.function.file]):
                why.append("donor_removed")
            elif not plan.free(host.function.file, removed):
                why.append("taken")
            elif not plan.removable(host.function.file, removed):
                why.append("parse")
            else:
                done = (host, donor, s, removed, n > 0)
                break
        if done is None:
            dropped.append({"id": it.id, "reasons": sorted(set(why))})
            continue
        host, donor, s, removed, fallback = done
        plan.kept[donor.function.file].append(donor.lines)
        others = [f for f in by_file[host.function.file] if f.id != host.function.id
                  and not f.lines.overlaps(removed)]  # fmt: skip
        if s == "added":
            control = control_run(host, removed, others, plan, unique, rng)
        else:
            control = control_function(host.function, others, plan, unique, config)
        file = host.function.file
        plan.removed[file].extend([removed] if control is None else [removed, control])
        kind = None if control is None else ("run" if s == "added" else "function")
        out.append(Built(it, host, donor, s, removed, control, kind, fallback))
    return out, dropped


def check_base(plan: Plan, units_at: Mapping[str, Sequence[Unit]]) -> None:
    """Raises `ValueError` when a base file has lost or changed a function that no removal
    touches, or no longer parses."""
    ts = TypeScriptParser()
    for file, removed in plan.removed.items():
        text = "".join(plan.base(file))
        if not parses(file, text) and parses(file, "".join(plan.source[file])):
            raise ValueError(f"{file}: the base does not parse")
        want = Counter((u.symbol, u.code) for u in units_at[file]
                       if u.level is Level.FUNCTION and not any(u.lines.overlaps(r)
                                                                for r in removed))  # fmt: skip
        have = Counter((u.symbol, u.code) for u in ts.parse(file, text)
                       if u.level is Level.FUNCTION)  # fmt: skip
        if want - have:
            raise ValueError(f"{file}: the base lost or changed {sorted(want - have)[0][0]}")


def readd(plan: Plan, file: str, lines: LineRange) -> tuple[str, int]:
    """The patch on the base that puts the pinned `lines` back, and their first line after."""
    removed = plan.removed[file]
    at = base_line(removed, lines.start)
    base = plan.base(file)
    new = base[: at - 1] + plan.source[file][lines.start - 1 : lines.end] + base[at - 1 :]
    text = "".join(new)
    if not parses(file, text) and parses(file, "".join(plan.source[file])):
        raise ValueError(f"{file}: re-adding {lines} does not parse")
    return unified_patch(file, "".join(base), text), at


def region(file: str, start: int, length: int) -> Doc:
    return {"file": file, "lines": [start, start + length - 1]}


def ref(side: Side) -> Doc:
    f = side.function
    return {"file": f.file, "function": f.symbol, "lines": f.lines.to_list()}


def split(items_: Sequence[Item], rng: random.Random) -> dict[str, tuple[int, str]]:
    """Per item id, its group and part. Items that share a function are one group, counted
    over every harvested item, built or dropped, so no copy sits in both parts. Per stratum
    (`edited` when the group has only edited items, else `inline` when one is, else
    `run`), `HELD_OUT` of the groups, drawn by `rng`, are `held_out`, the rest
    `development`. Labels play no part."""
    by_function: dict[str, list[int]] = defaultdict(list)
    for x, it in enumerate(items_):
        by_function[it.a.function.id].append(x)
        by_function[it.b.function.id].append(x)
    pairs = [(x, x) for x in range(len(items_))]
    pairs += [(xs[0], y) for xs in by_function.values() for y in xs[1:]]
    comps = sorted((sorted(c) for c in components(pairs)), key=lambda c: c[0])
    strata: dict[str, list[int]] = defaultdict(list)
    for g, comp in enumerate(comps):
        group = [items_[x] for x in comp]
        if all(i.kind == "edited" for i in group):
            strata["edited"].append(g)
        else:
            strata["inline" if any(i.doc["shape"] == "inline" for i in group) else "run"].append(g)
    held = set()
    for stratum in sorted(strata):
        gs = strata[stratum]
        rng.shuffle(gs)
        held.update(gs[: round(len(gs) * HELD_OUT)])
    return {
        items_[x].id: (g, "held_out" if g in held else "development")
        for g, comp in enumerate(comps)
        for x in comp
    }


def label_of(case_id: str, labels: Doc | None) -> Doc:
    """A case's label: `worth` (acting on it) as the audit decided, else as labelled blind,
    and `label`, the blind label with whether it was audited and flipped; a flipped case
    takes the audit's kind and reason and keeps the blind ones as `blind`."""
    if labels is None:
        return {}
    mine = labels["labels"][case_id]
    audit = labels.get("audit", {}).get("cases", {}).get(case_id)
    if audit is None or audit["worth"] == mine["worth"]:
        return {"worth": mine["worth"], "label": {**mine, "audited": audit is not None,
                                                  "flipped": False}}  # fmt: skip
    label = {"worth": audit["worth"], "kind": audit["kind"], "reason": audit["reason"],
             "audited": True, "flipped": True, "by": labels["audit"]["by"],
             "blind": mine}  # fmt: skip
    return {"worth": audit["worth"], "label": label}


def target_set(target: Target, config: Config, labels: Doc | None) -> tuple[Doc, dict[str, str]]:
    """One target's dataset document and its patches by relative path."""
    harvest = json.loads((HARVEST / f"{target.name}.json").read_text(encoding="utf-8"))
    repo, units = load_target_units(config, target)
    units_at: dict[str, list[Unit]] = defaultdict(list)
    for u in units:
        units_at[u.file].append(u)
    functions = sorted((u for u in units if u.level is Level.FUNCTION and len(u.statements) >= RUN
                        and under_root(u.file, config.source_roots) is not None),
                       key=lambda u: u.id)  # fmt: skip
    source = {f: newline_lines(repo.read_file(target.commit, f)) for f in units_at}
    plan = Plan(source)
    rng = random.Random(f"{SEED}/{target.name}")
    found = items(target, harvest, units)
    built, dropped = build(found, functions, plan, config, rng)
    check_base(plan, units_at)
    parts = split(found, random.Random(f"{SEED}/{target.name}/split"))
    base_patch = "".join(unified_patch(f, "".join(source[f]), "".join(plan.base(f)))
                         for f in sorted(plan.removed))  # fmt: skip
    root = fetch(target)
    with mock.patch.dict("os.environ", BASE_ENV):
        base = runner.commit_patch(root, target.commit, base_patch, BASE_MESSAGE)
    patches = {"base.patch": base_patch}
    cases = []
    for b in sorted(built, key=lambda b: b.item.id):
        cases.append(_case(b, plan, units_at, parts, config, labels, patches, root, base))
    t = target.to_dict()
    doc = {"name": f"{NAME}-{target.name}", "version": VERSION,
           "target": {**t, "commit": base, "pinned": target.commit, "base_patch": "base.patch",
                      "base_tree": runner_tree(root, base)},
           "script": "experiments/fragment_cases.py", "seed": SEED,
           "config_version": config.version,
           "harvest": f"{HARVEST.relative_to(REPO_ROOT)}/{target.name}.json",
           "counts": counts(cases, dropped), "dropped": dropped, "cases": cases}  # fmt: skip
    return doc, patches


def runner_tree(root: Path, commit: str) -> str:
    return subprocess.run(["git", "-C", str(root), "rev-parse", f"{commit}^{{tree}}"],
                          check=True, capture_output=True, text=True).stdout.strip()  # fmt: skip


def _case(b: Built, plan: Plan, units_at: Mapping[str, Sequence[Unit]],
          parts: Mapping[str, tuple[int, str]], config: Config, labels: Doc | None,
          patches: dict[str, str], root: Path, base: str) -> Doc:  # fmt: skip
    it, host, donor = b.item, b.host, b.donor
    file = host.function.file
    patch, at = readd(plan, file, b.removed)
    runner.commit_patch(root, base, patch, it.id)  # refuses a patch that does not apply
    n = len(host.lines)
    planted = region(file, at + host.lines.start - b.removed.start, n)
    dk = plan.removed[donor.function.file]
    original = region(donor.function.file, base_line(dk, donor.lines.start), len(donor.lines))
    patches[f"patches/{it.id}.patch"] = patch
    blocks = sum(1 for u in units_at[file] if u.level is Level.BLOCK
                 and host.lines.contains(u.lines) and not config.is_noise(u))  # fmt: skip
    group, part = parts[it.id]
    d = it.doc
    case = {"id": it.id, "patch": f"patches/{it.id}.patch", "original": original,
            "planted": planted, "part": part, "group": group, "kind": it.kind,
            "harvest": d["id"], "shape": d["shape"], "patch_shape": b.patch_shape,
            "fallback": b.fallback, "form": d["form"], "same_file": d["same_file"],
            "statements": d["statements"], "nodes": d["nodes"], "sub_blocks": blocks,
            "host": ref(host), "donor": ref(donor), **label_of(it.id, labels),
            "control": None}  # fmt: skip
    if b.control is not None:
        cpatch, cat = readd(plan, file, b.control)
        runner.commit_patch(root, base, cpatch, f"{it.id} control")
        patches[f"patches/{it.id}-control.patch"] = cpatch
        case["control"] = {"patch": f"patches/{it.id}-control.patch", "original": original,
                           "planted": region(file, cat, len(b.control)), "kind": b.control_kind,
                           "lines": len(b.control)}  # fmt: skip
    return case


def counts(cases: Sequence[Doc], dropped: Sequence[Doc]) -> Doc:
    def tally(key: str) -> dict[str, int]:
        return dict(sorted(Counter(str(c[key]) for c in cases).items()))

    return {"cases": len(cases), "dropped": len(dropped), "kind": tally("kind"),
            "part": tally("part"), "patch_shape": tally("patch_shape"), "shape": tally("shape"),
            "form": tally("form"), "fallback": sum(c["fallback"] for c in cases),
            "controls": sum(c["control"] is not None for c in cases),
            "groups": len({c["group"] for c in cases}), "worth": worth_counts(cases)}  # fmt: skip


def worth_counts(cases: Sequence[Doc]) -> dict[str, dict[str, dict[str, int]]]:
    """Per part and kind (`duplication`, `edited`), the cases labelled worth acting on and
    not; empty when the cases carry no label."""
    out: dict[str, dict[str, dict[str, int]]] = {}
    for c in cases:
        if "worth" in c:
            cell = out.setdefault(c["part"], {}).setdefault(c["kind"], {"worth": 0, "not": 0})
            cell["worth" if c["worth"] else "not"] += 1
    return {p: dict(sorted(k.items())) for p, k in sorted(out.items())}


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main(argv: Sequence[str] | None = None) -> int:
    a = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    a.add_argument("--config", type=Path, default=REPO_ROOT / "config/v1.toml")
    a.add_argument("--labels", type=Path, help="merge these labels, and freeze with a manifest")
    a.add_argument("--out", type=Path, default=OUT)
    a.add_argument("--targets", nargs="+", default=list(DEFAULT_TARGETS), choices=sorted(TARGETS))
    args = a.parse_args(argv)
    if args.labels is not None:
        if sorted(args.targets) != sorted(DEFAULT_TARGETS):
            a.error("--labels freezes the whole set: leave out --targets")
        for path in (args.config, args.labels, args.out):
            if not path.resolve().is_relative_to(REPO_ROOT):
                a.error(f"--labels needs paths inside the repository: {path}")
    config = config_arg(args.config)
    labels = json.loads(args.labels.read_text(encoding="utf-8")) if args.labels else None
    written = []
    for name in args.targets:
        doc, patches = target_set(TARGETS[name], config, labels)
        write_dataset(args.out / name, doc, patches)
        written.append(name)
        print(name, json.dumps(doc["counts"]))
    if labels is not None:
        inputs = [Path(__file__), args.config, args.labels,
                  *(HARVEST / f"{n}.json" for n in written)]  # fmt: skip
        outputs = sorted(p for n in written for p in (args.out / n).rglob("*") if p.is_file())
        write_json(args.out / "manifest.json", {
            "name": NAME, "version": VERSION, "targets": written,
            "sha256": {str(p.resolve().relative_to(REPO_ROOT)): sha256(p)
                       for p in [*inputs, *outputs]},
        })  # fmt: skip
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
