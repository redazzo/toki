"""The starting `embedding_threshold` (S18b): what each cosine cut keeps of the judged runs.

    uv run python -m experiments.threshold_sweep OUT_FILE [--sample 30] [--seed 20261121]
        [--dataset NAME --config FILE --run RUN_JSON]

For the sampled cases of reimpl-v1, reimpl-v2 and partial-v1, a retrieval run of
`e1-original-none` (arm (a) of E2) lists every pair search hands the judge, as
`e2_verdicts.captured_pairs` does. Each pair gets its cached verdict from that config's
store. For each cut on a grid, per dataset, the pairs below the cut are removed (stage 4
drops them, after `top_k`), and stages 7 and 8 run on the rest from the cache: the range
checks, F9's merge and the findings, as the judged run made them. Reported: the hits,
actionable flags and their precision at each cut, and how many judge calls it leaves (pairs
at or above it). Also, per dataset, the highest grid cut that keeps every hit
(`keeps_all`). With `--dataset`, the same for that one dataset (its folder under
`experiments/datasets/`), the config of its judged run, and that run's JSON.

A pair hash proof made (ADR-0017) passes every cut, as search keeps it whatever its cosine,
and costs a judge call at every cut. Hits are also counted by route: `cosine_hits` are the
cases with a right flag no proof gave, and `keeps_all` reads them, since a cut cannot lose a
hash-route hit. Under a config without hash proof every hit is a cosine-route hit.

Replaying stage 8 matters: F9 gives a merged finding its widest pair, so a removed pair can
change which pair gives a finding, and reading the cut off the run's findings would not see
that. At cut 0 the replay must give each judged run's own hits, or the script stops.

It needs the embedding model and the judged runs' data directories under
`.cache/experiments/` (by default arm (a)'s), which are not committed.
"""

import argparse
import math
from collections import defaultdict
from collections.abc import Mapping, Sequence
from dataclasses import replace
from pathlib import Path
from typing import Any

from experiments.common import SEED, config_arg, existing_store, stored_verdict
from experiments.e2_verdicts import A_CONFIG, A_RUNS, DATASETS, LOGS, captured_pairs, run_hits
from experiments.runner import Case, data_dir, is_right
from toki import pipeline
from toki.adapters.files import write_json
from toki.adapters.sqlite_store import SqliteStore
from toki.model import Config, Judgement, ModuleMap, Pair, Verdict
from toki.ports import Store
from toki.stages.judge import judge
from toki.stages.merge_emit import merge_emit

CUTS = (0.0, 0.3, 0.4, 0.45, 0.5, 0.55, 0.6, 0.65, 0.7, 0.75)

# One actionable finding of a replayed case: (case id, right, given by a hash proof).
CaseFlag = tuple[str, bool, bool]


class CacheOnlyJudge:
    """A `Judge` for pairs that all carry a cached verdict: stage 7 never calls it."""

    def __init__(self, prompt_version: str) -> None:
        self.prompt_version = prompt_version

    def classify(self, pair: Pair, verdicts: frozenset[Verdict], want_ranges: bool) -> Judgement:
        raise AssertionError(f"pair {pair.label} has no cached verdict")


def replay(
    cases: Mapping[Case, Sequence[Pair]], cut: float, config: Config, store: Store
) -> list[CaseFlag]:
    """Stages 7 and 8 on each case's pairs at or above `cut` and its proven pairs, every pair
    with its cached judgement attached; the actionable findings, scored against each case."""
    out: list[CaseFlag] = []
    for case, pairs in cases.items():
        kept = [p for p in pairs if p.proof is not None or p.scores.cosine >= cut]
        judged = judge(kept, CacheOnlyJudge(config.prompt_version), store, config)
        out += [
            (case.id, is_right(case, f.new_unit, f.match_unit), f.proof is not None)
            for f in merge_emit(judged, store, config, ModuleMap.fallback(config.source_roots))
            if f.verdict.actionable
        ]
    return out


def at_cut(fs: Sequence[CaseFlag], cosines: Sequence[float], cut: float) -> dict[str, Any]:
    """Hits (all, and by the cosine route), flags, precision and judge calls at `cut`, from
    that cut's replayed flags; `cosines` holds a proven pair's as infinity, so it is judged at
    every cut."""
    right = sum(r for _, r, _ in fs)
    calls = sum(c >= cut for c in cosines)
    return {
        "cut": cut,
        "hits": len({case for case, r, _ in fs if r}),
        "cosine_hits": len({case for case, r, proven in fs if r and not proven}),
        "flags": len(fs),
        "precision": right / len(fs) if fs else None,
        "judge_calls": calls,
        "judge_calls_share": calls / len(cosines) if cosines else None,
    }


def keeps_all(grid: Sequence[Mapping[str, Any]]) -> float:
    """The highest cut in `grid` (not empty) with as many cosine-route hits as the best."""
    best = max(g["cosine_hits"] for g in grid)
    return float(max(g["cut"] for g in grid if g["cosine_hits"] == best))


def dataset_sweep(
    name: str, config: Config, captured: Sequence[tuple[Case, Pair]], store: SqliteStore,
    run: Path,
) -> dict[str, Any]:  # fmt: skip
    """One dataset's grid and `keeps_all`, replayed from `store`'s cached verdicts; the replay
    at cut 0 must give the hits of the judged run at `run`."""
    cases: dict[Case, list[Pair]] = defaultdict(list)
    for case, pair in captured:  # as stage 5 attaches a cached verdict (`stages.suppress`)
        cached = stored_verdict(store, pair, config, placeless=True)
        if cached is None:
            raise RuntimeError(f"{name}: pair {pair.label} has no cached verdict")
        cases[case].append(replace(pair, judgement=cached, cached=True))
    cosines = [math.inf if p.proof is not None else p.scores.cosine for _, p in captured]
    with SqliteStore(":memory:") as scratch:  # replay events are not kept
        grid = [at_cut(replay(cases, t, config, scratch), cosines, t) for t in CUTS]
    logged = len(run_hits(run))
    if grid[0]["hits"] != logged:  # CUTS starts at 0
        raise RuntimeError(
            f"{name}: replay at cut 0 gives {grid[0]['hits']} hits, the run {logged}"
        )
    return {"keeps_all": keeps_all(grid), "grid": grid}


def main(argv: Sequence[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    p.add_argument("out_file", type=Path)
    p.add_argument("--sample", type=int, default=30)
    p.add_argument("--seed", type=int, default=SEED)
    p.add_argument("--dataset", help="one dataset's folder name (default: E2's three)")
    p.add_argument("--config", type=Path, help="with --dataset: its judged run's config")
    p.add_argument("--run", type=Path, help="with --dataset: its judged run's JSON")
    args = p.parse_args(argv)
    if args.dataset is None:
        config, runs = config_arg(A_CONFIG), {n: LOGS / A_RUNS[n] for n in DATASETS}
    elif args.config is None or args.run is None:
        p.error("--dataset needs --config and --run")
    else:
        config, runs = config_arg(args.config), {args.dataset: args.run}
    embedder = pipeline.make_embedder(config)
    out = {}
    for name, run in runs.items():
        full, captured = captured_pairs(name, config, embedder, args.sample, args.seed)
        with existing_store(data_dir(full, config)) as store:
            out[name] = dataset_sweep(name, config, captured, store, run)
    write_json(args.out_file, out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
