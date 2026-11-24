"""Compares the fragment options on edited copies (fragments-v2), at cuts fixed beforehand.

    uv run --group models python -m experiments.fragment_edit_options [--out FILE]

The cost is the logged one of the verbatim comparison (`LOGGED`), recomputed to confirm the
cuts. No judge is called. The rule: `logs/2026-11-24-fragment-edits.md`, "Question".
"""

import argparse
import gzip
import json
import sys
from collections.abc import Iterable, Mapping, Sequence
from pathlib import Path
from statistics import mean

from experiments import fragment_options as fo
from experiments.align_grid import CachingEmbedder
from experiments.common import config_arg, emit
from experiments.fragment_edits import EDITS, OUT
from experiments.fragment_retrieval import Doc, case_rows, grouped, open_harness
from experiments.runner import check_target, load_dataset, retrieval_config
from experiments.target import REPO_ROOT
from yotadiff.model import Config, config_to_mapping

DATASET = OUT / "dataset.json"
LOGGED = REPO_ROOT / "experiments/logs/runs/2026-11-24-fragment-options/v1.json.gz"
CUTS = {"d": 1.0, "a": 0.7, "b": 0.75, "c50": 0.3}  # simplest first (D16)
MAX_MEAN, MIN_SURVIVAL, WITHIN = 0.5, 0.5, 0.05


def check_cost(costs: Sequence[Doc]) -> Doc:
    """The mean pairs each arm adds, up to its cut; `ValueError` unless that is the lowest grid
    cut within `MAX_MEAN`."""
    out: Doc = {}
    for arm, cut in CUTS.items():
        means = {t: mean(fo.added(r, arm, t) for r in costs) for t in fo.GRIDS[arm] if t <= cut}
        if cut not in means or min((t for t in means if means[t] <= MAX_MEAN), default=-1) != cut:
            raise ValueError(f"{arm}: {cut} is not the lowest cut within {MAX_MEAN}: {means}")
        out[arm] = {"cut": cut, "patches": len(costs), "mean_by_cut": means}
    return out


def neighbours(arm: str) -> tuple[float, ...]:
    """The arm's cut and the grid cuts beside it."""
    grid, i = fo.GRIDS[arm], fo.GRIDS[arm].index(CUTS[arm])
    return grid[max(i - 1, 0) : i + 2]


def survival(cases: Iterable[Doc], config: Config, arm: str | None, cut: float, v1: bool) -> Doc:
    """`fragment_options.survival` over every case, without its 5-statement floor (D17)."""
    return dict(fo.survival([{**c, "statements": 5} for c in cases], config, arm, cut, v1)["i"])


def by_arm(cases: Sequence[Doc], config: Config) -> Doc:
    """v1's survival, and each arm's at its cuts, in union with v1 and alone."""
    arms: Doc = {
        arm: {
            str(t): {h: survival(cases, config, arm, t, h == "union") for h in ("union", "alone")}
            for t in neighbours(arm)
        }
        for arm in CUTS
    }
    return {"v1": survival(cases, config, None, 0.0, True)} | arms


def rate(s: Doc) -> float:
    return float(s["all"]["found"] / s["all"]["n"])


def outcome(means: Mapping[str, float]) -> Doc:
    """D16 (4): the simplest arm within `WITHIN` of the best; none if that is under 50%."""
    best = max(CUTS, key=lambda arm: means[arm])
    near = next(a for a in CUTS if means[best] - means[a] <= WITHIN + 1e-9)
    return {"outcome": near if means[best] >= MIN_SURVIVAL - 1e-9 else "none", "best": best}


def summarise(cases: Sequence[Doc], logged: Sequence[Doc], config: Config) -> Doc:
    kinds = grouped(cases, lambda c: str(c["edit"]), lambda g: by_arm(g, config))
    means = {
        arm: {
            t: {h: mean(rate(k[arm][t][h]) for k in kinds.values()) for h in ("union", "alone")}
            for t in map(str, neighbours(arm))
        }
        for arm in CUTS
    }
    bases = {k: {c["base"] for c in cases if c["edit"] == k} for k in EDITS}
    bases["all"] = set().union(*bases.values())
    verbatim = {k: by_arm([c for c in logged if c["id"] in b], config) for k, b in bases.items()}
    return {
        "kinds": kinds,
        "means": means,
        "v1_mean": mean(rate(k["v1"]) for k in kinds.values()),
        "verbatim": verbatim,
        **outcome({arm: means[arm][str(cut)]["union"] for arm, cut in CUTS.items()}),
    }


def main(argv: Sequence[str] | None = None) -> int:
    a = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    a.add_argument("--out", type=Path, help="write the run's JSON here (default: stdout)")
    out = a.parse_args(argv).out
    config = retrieval_config(config_arg(REPO_ROOT / "config/v1.toml"))
    check_target(dataset := load_dataset(DATASET))
    logged = json.loads(gzip.decompress(LOGGED.read_bytes()))
    cost, cases = check_cost(logged["costs"]), []
    with open_harness(dataset, config, CachingEmbedder) as harness:
        options = fo.Options.build(harness)
        for raw, plant, control in case_rows(DATASET, dataset):
            row = options.measure(raw, plant, control, {})
            del row["cost"]  # the logged one counts
            cases.append(row | {k: raw[k] for k in ("edit", "base")})
            print(f"{raw['id']} done", file=sys.stderr)
    emit(
        {
            "dataset": {"name": dataset.name, "version": dataset.version, "commit": harness.base},
            "config": config_to_mapping(config),
            "cuts": CUTS,
            "cost": cost,
            "summary": summarise(cases, logged["cases"], config),
            "ties": harness.ties,
            "cases": cases,
        },
        out,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
