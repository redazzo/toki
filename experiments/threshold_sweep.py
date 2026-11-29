"""The starting `embedding_threshold` (S18b): what each cosine cut keeps of the judged runs.

    uv run python -m experiments.threshold_sweep OUT_FILE [--sample 30] [--seed 20261121]

For the sampled cases of reimpl-v1, reimpl-v2 and partial-v1, a retrieval run of
`e1-original-none` (arm (a) of E2) lists every pair search hands the judge, as
`e2_verdicts.captured_pairs` does. Each pair gets its cached verdict from that config's
store. For each cut on a grid, per dataset, the pairs below the cut are removed (stage 4
drops them, after `top_k`), and stages 7 and 8 run on the rest from the cache: the range
checks, F9's merge and the findings, as the judged run made them. Reported: the hits,
actionable flags and their precision at each cut, and how many judge calls it leaves (pairs
at or above it). Also, per dataset, the highest grid cut that keeps every hit
(`keeps_all`).

Replaying stage 8 matters: F9 gives a merged finding its widest pair, so a removed pair can
change which pair gives a finding, and reading the cut off the run's findings would not see
that. At cut 0 the replay must give each judged run's own hits, or the script stops.

It needs the embedding model and arm (a)'s data directories under `.cache/experiments/`,
which are not committed.
"""

import argparse
from collections import defaultdict
from collections.abc import Mapping, Sequence
from dataclasses import replace
from pathlib import Path
from typing import Any

from experiments.common import SEED, config_arg, existing_store
from experiments.e2_verdicts import A_CONFIG, A_RUNS, DATASETS, LOGS, captured_pairs, run_hits
from experiments.runner import Case, data_dir, is_right
from yotadiff import pipeline
from yotadiff.adapters.files import write_json
from yotadiff.adapters.sqlite_store import SqliteStore
from yotadiff.model import Config, Judgement, ModuleMap, Pair, Verdict
from yotadiff.ports import Store
from yotadiff.stages.judge import judge
from yotadiff.stages.merge_emit import merge_emit

CUTS = (0.0, 0.3, 0.4, 0.45, 0.5, 0.55, 0.6, 0.65, 0.7, 0.75)

# One actionable finding of a replayed case: (case id, right).
CaseFlag = tuple[str, bool]


class CacheOnlyJudge:
    """A `Judge` for pairs that all carry a cached verdict: stage 7 never calls it."""

    def __init__(self, prompt_version: str) -> None:
        self.prompt_version = prompt_version

    def classify(self, pair: Pair, verdicts: frozenset[Verdict], want_ranges: bool) -> Judgement:
        raise AssertionError(f"pair {pair.label} has no cached verdict")


def replay(
    cases: Mapping[Case, Sequence[Pair]], cut: float, config: Config, store: Store
) -> list[CaseFlag]:
    """Stages 7 and 8 on each case's pairs at or above `cut`, every pair with its cached
    judgement attached; the actionable findings, scored against each case."""
    out: list[CaseFlag] = []
    for case, pairs in cases.items():
        kept = [p for p in pairs if p.scores.embedding_cosine >= cut]
        judged = judge(kept, CacheOnlyJudge(config.prompt_version), store, config)
        out += [
            (case.id, is_right(case, f.new_unit, f.match_unit))
            for f in merge_emit(judged, store, config, ModuleMap.fallback(config.source_roots))
            if f.verdict.actionable
        ]
    return out


def at_cut(fs: Sequence[CaseFlag], cosines: Sequence[float], cut: float) -> dict[str, Any]:
    """Hits, flags, precision and judge calls at `cut`, from that cut's replayed flags."""
    right = sum(r for _, r in fs)
    calls = sum(c >= cut for c in cosines)
    return {
        "cut": cut,
        "hits": len({case for case, r in fs if r}),
        "flags": len(fs),
        "precision": right / len(fs) if fs else None,
        "judge_calls": calls,
        "judge_calls_share": calls / len(cosines) if cosines else None,
    }


def keeps_all(grid: Sequence[Mapping[str, Any]]) -> float:
    """The highest cut in `grid` (not empty) with as many hits as the best."""
    best = max(g["hits"] for g in grid)
    return float(max(g["cut"] for g in grid if g["hits"] == best))


def dataset_sweep(
    name: str, config: Config, captured: Sequence[tuple[Case, Pair]], store: SqliteStore
) -> dict[str, Any]:
    """One dataset's grid and `keeps_all`, replayed from `store`'s cached verdicts."""
    cases: dict[Case, list[Pair]] = defaultdict(list)
    for case, pair in captured:  # as stage 5 attaches a cached verdict (`stages.suppress`)
        cached = store.get_verdict(pair.verdict_key, config.verdict_cache_version)
        if cached is None:
            raise RuntimeError(f"{name}: pair {pair.label} has no cached verdict")
        cases[case].append(replace(pair, judgement=cached, cached=True))
    cosines = [p.scores.embedding_cosine for _, p in captured]
    with SqliteStore(":memory:") as scratch:  # replay events are not kept
        grid = [at_cut(replay(cases, t, config, scratch), cosines, t) for t in CUTS]
    logged = len(run_hits(LOGS / A_RUNS[name]))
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
    args = p.parse_args(argv)
    config = config_arg(A_CONFIG)
    embedder = pipeline.make_embedder(config)
    out = {}
    for name in DATASETS:
        full, captured = captured_pairs(name, config, embedder, args.sample, args.seed)
        with existing_store(data_dir(full, config)) as store:
            out[name] = dataset_sweep(name, config, captured, store)
    write_json(args.out_file, out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
