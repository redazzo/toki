"""Checks that the built window search finds what the logged arm b found (A7).

    uv run --group models python -m experiments.fragment_built_check [--out FILE]

Every plant and control patch of fragments-v1 and fragments-v2 goes through stages 1-4 as
`pipeline.check` runs them, on an index `pipeline.build_index` makes in a new cache directory.
No judge is called. The rule: `logs/2026-11-25-fragment-built-check.md`, "Question".
"""

import argparse
import gzip
import json
import sys
from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from pathlib import Path
from statistics import mean
from typing import Any, cast

from experiments import fragment_edit_options as fe
from experiments import fragment_options as fo
from experiments import fragment_retrieval as fr
from experiments import runner
from experiments.common import config_arg, emit
from experiments.target import REPO_ROOT
from yotadiff import model as m
from yotadiff.ports import VectorIndex
from yotadiff.stages.embed import embed
from yotadiff.stages.map_units import map_units
from yotadiff.stages.prepare import prepare
from yotadiff.stages.search import search, search_windows

RUNS = REPO_ROOT / "experiments/logs/runs"
SETS = {"fragments-v1": fr.DATASET, "fragments-v2": fe.DATASET}
LOGS = {"fragments-v1": fe.LOGGED, "fragments-v2": RUNS / "2026-11-24-fragment-edits/v1.json.gz"}
SIDES = ("plant", "control")
CUT = fe.CUTS["b"]
NEAR = 5e-5 + 1e-9  # how far a score may be from the cut to be a rounding difference (D24)


class _WindowHits:
    """A `VectorIndex` that keeps its last window hits; the rest goes to `inner`."""

    def __init__(self, inner: VectorIndex) -> None:
        self._inner = inner
        self.hits: Sequence[Sequence[m.Hit]] = ()

    def __getattr__(self, name: str) -> Any:
        return getattr(self._inner, name)

    def search(self, level: m.Level, *args: Any) -> Sequence[Sequence[m.Hit]]:
        out = self._inner.search(level, *args)
        if level is m.Level.WINDOW:
            self.hits = out
        return out


@dataclass(frozen=True, slots=True)
class Built:
    """Stage 4's output: `search`'s pairs, what `search_windows` made of them, and the window
    hits (diff window, index window) behind it."""

    v1: tuple[m.Pair, ...]
    pairs: tuple[m.Pair, ...]
    hits: tuple[m.Pair, ...]

    def side(self, case: runner.Case) -> fr.Doc:
        """S4d's scoring of one side, with the best right window unrounded. `functions` is
        looser: whether the pair of whole functions is right."""

        def right(pairs: Sequence[m.Pair]) -> list[m.Pair]:
            return [p for p in pairs if runner.is_right(case, p.new.ref, p.match.ref)]

        best = max((p.scores.embedding_cosine for p in right(self.hits)), default=None)
        return {
            "v1": bool(right(self.v1)),
            "window": best,
            "hit": best is not None and best >= CUT,
            "functions": any(p.scores.window is not None for p in right(self.pairs)),
            **self.added(),
        }

    def added(self) -> fr.Doc:
        """The function pairs the windows add: those v1 has no function pair of (D22), and of
        these those it has no block pair of either, as S4d counted."""
        found = {functions(p) for p in self.pairs if p.scores.window is not None}
        as_function = {functions(p) for p in self.v1 if p.new.level is m.Level.FUNCTION}
        merged = {functions(p) for p in self.v1}
        return {"added": sorted(found - as_function), "added_s4d": sorted(found - merged)}


def functions(p: m.Pair) -> tuple[str, str]:
    return fo.function_id(p.new), fo.function_id(p.match)


def run_patch(h: fr.Harness, patch: str, label: str) -> Built:
    """Stages 1-4 on `patch`, composed as `pipeline.check` composes them."""
    p, c = h.ports, h.config
    index = _WindowHits(p.index)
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
    over = {functions(x) for x in hits if x.scores.embedding_cosine >= c.window_threshold}
    if over != {functions(x) for x in pairs if x.scores.window is not None}:
        raise RuntimeError(f"{label}: the window hits and the pairs handed on differ")
    return Built(v1, pairs, hits)


def measure(h: fr.Harness, name: str, raw: fr.Doc, patches: Sequence[str]) -> fr.Doc:
    out: fr.Doc = {"set": name, "id": raw["id"]}
    for side, case, patch in zip(SIDES, fr.plant_and_control(raw), patches, strict=True):
        out[side] = run_patch(h, patch, f"{name} {raw['id']} {side}").side(case)
    return out


def logged_side(arms: fr.Doc, side: str, config: m.Config) -> fr.Doc:
    """A logged case's side, as `Built.side` has it."""
    b = arms["b"][side]
    return {
        "v1": bool(fr.survives(arms["v1"][side], config.top_k, config.embedding_threshold)),
        "window": max((r["cosine"] for r in b), default=None),
        "hit": bool(fr.survives(b, fo.TOP_K["b"], CUT)),
    }


def outcome(sides: Mapping[str, fr.Doc]) -> str:
    """S2's outcome in union with v1: a case whose control is found is excluded."""
    plant, control = (sides[s]["v1"] or sides[s]["hit"] for s in SIDES)
    return "excluded" if control else "found" if plant else "missed"


def cause(was: Mapping[str, fr.Doc], now: Mapping[str, fr.Doc]) -> str | None:
    """`rounding` when that makes every difference between the sides; else None, when the log
    has to show a cause for the case (D24)."""
    for s in SIDES:
        if was[s]["v1"] != now[s]["v1"]:
            return None
        if was[s]["hit"] != now[s]["hit"]:
            scores = (was[s]["window"], now[s]["window"])
            if any(x is None or abs(x - CUT) > NEAR for x in scores):
                return None
    return "rounding"


def compare(rows: Sequence[fr.Doc], logged: Sequence[fr.Doc], config: m.Config) -> fr.Doc:
    """One set's agreement, case by case; `differ` also holds the cases that agree in outcome
    but not in its parts."""
    differ: list[fr.Doc] = []
    outcomes: Counter[str] = Counter()
    for r, case in zip(rows, logged, strict=True):
        if r["id"] != case["id"]:
            raise ValueError(f"case {r['id']} against the log's {case['id']}")
        was = {s: logged_side(case["arms"], s, config) for s in SIDES}
        now = {s: {k: r[s][k] for k in was[s]} for s in SIDES}
        before, after = outcome(was), outcome(now)
        outcomes[f"{before} -> {after}"] += 1
        if any(was[s][k] != now[s][k] for s in SIDES for k in ("v1", "hit")):
            row = {"id": r["id"], "agree": before == after, "cause": cause(was, now)}
            differ.append(row | {"logged": was, "built": now})
    disagree = [d for d in differ if not d["agree"]]
    return {
        "cases": len(rows),
        "agree": len(rows) - len(disagree),
        "unexplained": [d["id"] for d in disagree if d["cause"] is None],
        "outcomes": dict(outcomes),
        "differ": differ,
        "functions_only": [
            f"{r['id']} {s}" for r in rows for s in SIDES if r[s]["functions"] and not r[s]["hit"]
        ],
    }


def cost(rows: Sequence[fr.Doc], logged: Sequence[fr.Doc], names: Sequence[str]) -> fr.Doc:
    """Mean function pairs added per patch, by set and side in both readings, beside S4d's
    logged ones; and the fragments-v1 controls whose added pairs differ from the log's."""
    built: fr.Doc = {
        f"{name} {side}": {k: mean(len(r[side][k]) for r in g) for k in ("added", "added_s4d")}
        for name in dict.fromkeys(r["set"] for r in rows)
        for side in SIDES
        if (g := [r for r in rows if r["set"] == name])
    }
    controls = {c["id"]: c for c in logged if c["set"] == fo.CONTROLS}
    differ: list[fr.Doc] = []
    for r in (r for r in rows if r["set"] == "fragments-v1"):
        c = controls[r["id"]]
        keys = [k.split(">") for k, s in c["arms"]["b"].items() if s >= CUT and k not in c["v1"]]
        was = {(names[int(a)], names[int(b)]) for a, b in keys}
        if was != (now := set(r["control"]["added_s4d"])):
            differ.append({"id": r["id"], "logged": sorted(was - now), "built": sorted(now - was)})
    return {
        "built": built,
        "logged": {
            "fragments-v1 control": mean(fo.added(c, "b", CUT) for c in controls.values()),
            "all patches": mean(fo.added(c, "b", CUT) for c in logged),
        },
        "controls_that_differ": differ,
    }


def main(argv: Sequence[str] | None = None) -> int:
    a = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    a.add_argument("--out", type=Path, help="write the run's JSON here (default: stdout)")
    out = a.parse_args(argv).out
    v1 = runner.retrieval_config(config_arg(REPO_ROOT / "config/v1.toml"))
    config = replace(v1, windows_enabled=True, window_threshold=CUT)
    logs = {n: json.loads(gzip.decompress(p.read_bytes())) for n, p in LOGS.items()}
    sets = {n: runner.load_dataset(p) for n, p in SETS.items()}
    for name, dataset in sets.items():
        runner.check_target(dataset)
        if not logs[name]["config"].items() <= m.config_to_mapping(config).items():
            sys.exit(f"{name}: the logged run had another config")
    # One index serves both sets, which share a commit. It is always a new one.
    if (data := runner.data_dir(sets["fragments-v1"], config)).exists():
        sys.exit(f"{data} exists; this check builds its own index, so move it away first")
    rows: list[fr.Doc] = []
    with fr.open_harness(sets["fragments-v1"], config) as harness:
        for name, dataset in sets.items():
            for raw, *patches in fr.case_rows(SETS[name], dataset):
                rows.append(measure(harness, name, raw, patches))
                print(f"{name} {raw['id']} done", file=sys.stderr)
        info = harness.ports.store.get_index_info()
    assert info is not None and info.windows is not None  # `open_harness` built it
    logged = logs["fragments-v1"]
    doc = {
        "commit": harness.base,
        "config": m.config_to_mapping(config),
        "index_size": {
            "units": info.functions + info.blocks,
            "windows": info.windows,
            "windows_mib": round(info.windows * harness.transform.width * 4 / 2**20, 2),
            "logged": logged["index_size"],
        },
        "agreement": {
            n: compare([r for r in rows if r["set"] == n], logs[n]["cases"], config) for n in SETS
        },
        "cost": cost(rows, logged["costs"], logged["functions"]),
        "cases": rows,
    }
    emit(doc, out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
