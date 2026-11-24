"""Compares ways to find copied fragments that line up with no unit (Gate 2).

    uv run python -m experiments.fragment_options [--config FILE] [--out FILE]

Runs fragments-v1 (each patch and its control), and for the cost three more datasets, through
stages 1-4 (`fragment_retrieval.Harness`) and the arms: (a) diff windows against the index,
(b) against index windows, (c10, c50) stage 6 before the cut, (d) exact normalised windows.
No judge is called. Arms, rule and output: `experiments/README.md`, "Fragment options".
"""

import argparse
import sys
from collections.abc import Callable, Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass, replace
from functools import partial
from math import ceil
from pathlib import Path
from statistics import median

from experiments.align_grid import CachingEmbedder
from experiments.common import config_arg, emit
from experiments.fragment_retrieval import (
    CASE_KEYS,
    DATASET,
    WIDE_K,
    Doc,
    Harness,
    Ranked,
    apply_cuts,
    case_rows,
    grouped,
    isolated,
    open_harness,
    parts_checked,
    plant_and_control,
    right_pairs,
    score,
    survives,
)
from experiments.runner import (
    Dataset,
    check_target,
    load_dataset,
    retrieval_config,
)
from experiments.target import REPO_ROOT
from yotadiff.adapters.faiss_index import FaissVectorIndex
from yotadiff.model import (
    Change,
    Config,
    Level,
    LineRange,
    Pair,
    Scores,
    Unit,
    Vector,
    config_to_mapping,
    overlaps_any,
)
from yotadiff.ports import VectorIndex
from yotadiff.stages.align import align
from yotadiff.stages.embed import embed
from yotadiff.stages.prepare import prepare

COST_SETS = ("reimpl-v1", "reimpl-v2", "partial-v1")
CONTROLS = "fragments-v1 controls"
SIZE, DIFF_STRIDE, INDEX_STRIDE = 5, 1, 2
ALIGNMENT = {"alignment_tau": 0.7, "gap_open": 1.0, "gap_extend": 0.5}  # E3
COSINE_GRID = tuple(round(0.05 * i, 2) for i in range(10, 20))
ALIGN_GRID = tuple(round(0.05 * i, 2) for i in range(6, 20))
# Each arm's grid and how many candidates of one query it keeps (per level, for a).
GRIDS = {"a": COSINE_GRID, "b": COSINE_GRID, "c10": ALIGN_GRID, "c50": ALIGN_GRID, "d": (1.0,)}
TOP_K = {"a": 10, "b": 10, "c10": 10, "c50": WIDE_K, "d": sys.maxsize}
ELIGIBLE = ("a", "b", "c10", "c50")
MAX_ADDED, MIN_SURVIVAL, PREFER_A = 5, 0.5, 0.05
Arms = dict[str, list[Ranked]]


def windows(unit: Unit, stride: int) -> Iterator[Unit]:
    """`unit`'s runs of `SIZE` flat statements, each a `Unit` inside it (`parent`) that keeps
    its file, lines, tokens and statements; none for a unit of `SIZE` statements or fewer."""
    if len(unit.statements) <= SIZE:
        return
    for i in range(0, len(unit.statements) - SIZE + 1, stride):
        run = unit.statements[i : i + SIZE]
        start, end = run[0].start, run[-1].end
        line = unit.code.rfind("\n", 0, start) + 1
        if not unit.code[line:start].strip():
            start = line  # the indent, as the parser keeps a unit's
        yield replace(
            unit,
            symbol=f"{unit.symbol}@{unit.lines.start}#{i}",
            lines=LineRange(run[0].lines.start, max(s.lines.end for s in run)),
            code=unit.code[start:end],
            tokens=tuple(
                replace(t, start=t.start - start, end=t.end - start)
                for t in unit.tokens
                if start <= t.start and t.end <= end
            ),
            statements=tuple(replace(s, start=s.start - start, end=s.end - start) for s in run),
            parent=unit.id,
        )


def windows_of(units: Iterable[Unit], stride: int, config: Config) -> tuple[Unit, ...]:
    """The windows of every function in `units`, prepared (stage 2)."""
    functions = [u for u in units if u.level is Level.FUNCTION]
    return prepare((w for u in functions for w in windows(u, stride)), config)


def function_id(unit: Unit) -> str:
    """The function a unit, sub-block or window belongs to: what pairs are merged by."""
    return unit.parent or unit.id


def hits(
    index: VectorIndex, level: Level, queries: Sequence[Unit], vectors: Vector, k: int,
    exclude: frozenset[str], known: dict[str, Unit],
) -> list[Ranked]:  # fmt: skip
    """Each query's `k` best index units. Not stage 4's `search`: that also ranks the diff's
    own units, so a function's windows would fill each other's slots."""
    found = index.search(level, vectors, k, exclude)
    return [
        Ranked(q, tuple(Pair(q, known[h.unit_id], Scores(h.score)) for h in hs))
        for q, hs in zip(queries, found, strict=True)
    ]


@dataclass(frozen=True, slots=True)
class Options:
    """`Harness` plus the index-side windows the arms match against."""

    h: Harness
    index_windows: dict[str, Unit]
    window_index: VectorIndex
    exact: dict[str | None, list[Unit]]  # by normalised fingerprint, stride 1

    @classmethod
    def build(cls, h: Harness) -> "Options":
        ws = windows_of(h.indexed, INDEX_STRIDE, h.config)
        index = FaissVectorIndex()
        vectors = embed(ws, h.ports.embedder, h.config, h.transform)
        index.add(Level.FUNCTION, [w.id for w in ws], vectors)
        exact: dict[str | None, list[Unit]] = {}
        for w in windows_of(h.indexed, 1, h.config):
            exact.setdefault(w.fingerprint, []).append(w)
        return cls(h, {w.id: w for w in ws}, index, exact)

    def ranked(self, patch: str, label: str) -> tuple[tuple[Unit, ...], Arms]:
        """The patch's checked units, and the candidate lists of v1 and every arm. A list's
        `embedding_cosine` is the arm's own score: for c, the alignment's."""
        h, c = self.h, self.h.config
        units, v1, gone = h.candidates(patch, label)
        changed = [
            w
            for w in windows_of(units, DIFF_STRIDE, c)
            if overlaps_any(w.lines, w.changed_lines)
        ]  # fmt: skip
        vectors = embed(changed, h.ports.embedder, c, h.transform)
        known = {u.id: u for u in h.indexed}
        a = [
            r
            for level in Level
            for r in hits(h.ports.index, level, changed, vectors, TOP_K["a"], gone, known)
        ]
        gone_windows = frozenset(i for i, w in self.index_windows.items() if w.parent in gone)
        b = hits(
            self.window_index, Level.FUNCTION, changed, vectors, TOP_K["b"], gone_windows,
            self.index_windows,
        )  # fmt: skip
        d = [
            Ranked(w, tuple(
                Pair(w, m, Scores(1.0))
                for m in self.exact.get(w.fingerprint, ()) if m.parent not in gone
            ))
            for w in changed
        ]  # fmt: skip
        aligned = self._aligned(v1)
        return units, {"v1": v1, "a": a, "b": b, "c10": aligned, "c50": aligned, "d": d}

    def _aligned(self, v1: Iterable[Ranked]) -> list[Ranked]:
        h = self.h
        lists = [
            Ranked(r.unit, r.pairs[:WIDE_K])
            for r in v1
            if r.unit.level is Level.FUNCTION and r.unit.change is Change.MODIFIED
        ]
        config = replace(h.config, **ALIGNMENT)  # type: ignore[arg-type]
        pairs = [p for r in lists for p in r.pairs]
        out = iter(align(pairs, h.ports.embedder, h.transform, config))
        return [
            Ranked(r.unit, tuple(
                replace(p, scores=Scores(p.scores.alignment or 0.0))
                for p in (next(out) for _ in r.pairs)
            ))
            for r in lists
        ]  # fmt: skip

    def measure(self, raw: Doc, plant_patch: str, control_patch: str, names: dict[str, int]) -> Doc:
        """A fragments-v1 case's right pairs per arm, and its control patch's cost row."""
        plant, control = plant_and_control(raw)
        units, arms = self.ranked(plant_patch, f"case {plant.id}")
        _, control_arms = self.ranked(control_patch, f"case {plant.id} control")
        out: Doc = {k: raw[k] for k in CASE_KEYS}
        if "parts" in raw:
            out["parts_checked"] = parts_checked(units, raw["parts"])
        out["arms"] = {
            arm: {
                "plant": right_pairs(arms[arm], plant),
                "control": right_pairs(control_arms[arm], control),
            }
            for arm in arms
        }
        out["cost"] = self.cost(CONTROLS, plant.id, control_arms, names)
        return out

    def cost(self, name: str, case_id: str, arms: Arms, names: dict[str, int]) -> Doc:
        """The patch's merged pairs: v1's, and each arm's at their best score, for those that
        reach its grid. A pair is "new>match", two numbers in `names`."""

        def key(p: Pair) -> str:
            new, match = (function_id(u) for u in (p.new, p.match))
            return ">".join(str(names.setdefault(f, len(names))) for f in (new, match))

        c = self.h.config
        out: Doc = {"set": name, "id": case_id, "arms": {}}
        out["v1"] = sorted({key(p) for p in apply_cuts(arms["v1"], c.top_k, c.embedding_threshold)})
        for arm, grid in GRIDS.items():
            best: dict[str, float] = {}
            for r in arms[arm]:
                for p in r.pairs[: TOP_K[arm]]:
                    s = round(p.scores.embedding_cosine, 4)
                    if s >= grid[0]:
                        best[key(p)] = max(s, best.get(key(p), s))
            out["arms"][arm] = best
        return out


# --- Scoring -------------------------------------------------------------------------------


def added(row: Doc, arm: str, cut: float) -> int:
    """The distinct pairs of functions `arm` adds to v1's at `cut`."""
    return sum(s >= cut and k not in row["v1"] for k, s in row["arms"][arm].items())


def cost_of(rows: Sequence[Doc], arm: str, cut: float) -> Doc:
    n = sorted(added(r, arm, cut) for r in rows)
    return {"patches": len(n), "median": median(n), "p90": n[ceil(0.9 * len(n)) - 1]}


def survival(cases: Iterable[Doc], config: Config, arm: str | None, cut: float, v1: bool) -> Doc:
    """S2's survival of `arm`'s pairs at `cut`, of v1's own at v1's cuts (`arm` None), or of
    both, by D8's readings, shape and host band."""

    def alive(c: Doc, side: str) -> list[Doc]:
        out = [] if arm is None else survives(c["arms"][arm][side], TOP_K[arm], cut)
        return out + (
            survives(c["arms"]["v1"][side], config.top_k, config.embedding_threshold) if v1 else []
        )

    def at(group: Iterable[Doc]) -> Doc:
        s = score(group, sys.maxsize, 0.0)  # every row here already survived its own cuts
        return {k: s[k] for k in ("n", "found", "survival", "wilson", "excluded")}

    five = [
        {**c, "checked": True, "indexed": True, **{s: alive(c, s) for s in ("plant", "control")}}
        for c in cases
        if c["statements"] >= 5
    ]
    return {
        name: {
            "all": at(g),
            "by_shape": grouped(g, lambda c: str(c["shape"]), at),
            "by_band": grouped(g, lambda c: str(c["host_band"]), at),
        }
        for name, g in (("i", five), ("ii", [c for c in five if isolated(c)]))
    }


def gate(arms: Doc) -> Doc:
    """Gate 2 (D11, D4): the best survival at the arms' operating cuts, `a` preferred within
    `PREFER_A` of it; `none` under `MIN_SURVIVAL`, or when no arm has a cut."""
    at: Doc = {}
    for arm in ELIGIBLE:
        cut = arms[arm]["operating_cut"]
        if cut is not None:
            s = arms[arm]["by_cut"][str(cut)]["union"]["ii"]["all"]
            if s["n"]:
                at[arm] = s["found"] / s["n"]
    out: Doc = {"survival": at, "no_cut": [a for a in ELIGIBLE if arms[a]["operating_cut"] is None]}
    if not at:
        return out | {"outcome": "none", "reason": "no arm has a cut that meets the cost limit"}
    best = max(at, key=lambda arm: at[arm])  # a tie goes to the earlier arm
    if at[best] < MIN_SURVIVAL:
        return out | {"outcome": "none", "reason": f"the best arm, {best}, is under {MIN_SURVIVAL}"}
    if "a" in at and at[best] - at["a"] <= PREFER_A + 1e-9:
        return out | {"outcome": "a", "reason": f"within {PREFER_A} of the best arm, {best}"}
    return out | {"outcome": best, "reason": "the best survival"}


def summarise(cases: Sequence[Doc], costs: Sequence[Doc], config: Config) -> Doc:
    arms: Doc = {}
    for arm, grid in GRIDS.items():
        by_cut: Doc = {}
        for t in grid:
            by_cut[str(t)] = {
                "alone": survival(cases, config, arm, t, v1=False),
                "union": survival(cases, config, arm, t, v1=True),
                "added": cost_of(costs, arm, t),
                "added_by_set": grouped(
                    costs,
                    lambda r: str(r["set"]),
                    partial(cost_of, arm=arm, cut=t),
                ),
            }
        ok = [t for t in grid if by_cut[str(t)]["added"]["median"] <= MAX_ADDED]
        arms[arm] = {"operating_cut": min(ok, default=None), "by_cut": by_cut}
    v1 = survival(cases, config, None, 0.0, v1=True)
    return {"v1": v1, "arms": arms, "gate": gate(arms)}


def cost_sets(
    options: Options, sets: Mapping[str, Dataset], names: dict[str, int], costs: list[Doc],
    done: Callable[[str], None],
) -> None:  # fmt: skip
    """Adds the cost row of every case of `sets` (by directory name: both reimpl sets share a
    `name`) to `costs`, calling `done` after each set."""
    for name, d in sets.items():
        for case in d.cases:
            _, arms = options.ranked(case.patch, f"{name} {case.id}")
            costs.append(options.cost(name, case.id, arms, names))
        done(name)


def partial_path(out: Path) -> Path:
    """Where the raw rows are kept until the run's JSON is written."""
    return out.with_name(f"{out.stem}.partial.json")


def main(argv: Sequence[str] | None = None) -> int:
    a = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    a.add_argument("--config", type=Path, default=REPO_ROOT / "config/v1.toml")
    a.add_argument("--out", type=Path, help="write the run's JSON here (default: stdout)")
    args = a.parse_args(argv)
    config = retrieval_config(config_arg(args.config))
    dataset = load_dataset(DATASET)
    sets = {s: load_dataset(DATASET.parent.parent / s / "dataset.json") for s in COST_SETS}
    for d in (dataset, *sets.values()):
        check_target(d)
    with open_harness(dataset, config, CachingEmbedder) as harness:
        base, indexed, transform = harness.base, harness.indexed, harness.transform
        options = Options.build(harness)
        names: dict[str, int] = {}
        cases: list[Doc] = []
        costs: list[Doc] = []

        def rows() -> Doc:
            return {"functions": list(names), "cases": cases, "costs": costs}

        def done(name: str) -> None:
            if args.out:
                emit(rows() | {"ties": options.h.ties}, partial_path(args.out))
            print(f"{name} done", file=sys.stderr)

        for raw, plant, control in case_rows(DATASET, dataset):
            row = options.measure(raw, plant, control, names)
            costs.append(row.pop("cost"))
            cases.append(row)
            print(f"{raw['id']} done", file=sys.stderr)
        done(CONTROLS)
        cost_sets(options, sets, names, costs, done)
    emit(
        {
            "datasets": [{"name": d.name, "version": d.version} for d in (dataset, *sets.values())],
            "commit": base,
            "config": config_to_mapping(config),
            "settings": {
                "size": SIZE,
                "diff_stride": DIFF_STRIDE,
                "index_stride": INDEX_STRIDE,
                "alignment": ALIGNMENT,
                "grids": GRIDS,
                "top_k": TOP_K,
                "max_added": MAX_ADDED,
                "min_survival": MIN_SURVIVAL,
                "prefer_a": PREFER_A,
            },
            "index_size": {
                "units": len(indexed),
                "b_windows": len(options.index_windows),
                "b_mib": round(len(options.index_windows) * transform.width * 4 / 2**20, 2),
                "d_windows": sum(len(ws) for ws in options.exact.values()),
            },
            "summary": summarise(cases, costs, config),
            "ties": {"patches": len(options.h.ties), "labels": options.h.ties},
            **rows(),
        },
        args.out,
    )
    if args.out:
        partial_path(args.out).unlink()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
