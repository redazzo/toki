"""The starting `embedding_threshold` (S18b): what each cosine cut keeps of the judged runs.

    uv run python -m experiments.threshold_sweep OUT_FILE

Reads committed files only: the judged 30-case runs of `e1-original-none` (arm (a) of E2)
and E2's `verdicts.json`, which lists every pair search handed the judge on those cases
with its cosine. For each cut on a grid, per dataset: the hits and flags a run keeps when
flags below the cut are dropped (`e2_compare.flags`), their precision, and how many judge
calls the cut saves (pairs below it are never judged, since stage 4 drops them). Also, per
dataset, the highest cut that keeps every hit (`keeps_all`).

It reads the cut off flags the run made with no threshold. A threshold in stage 4 only
removes pairs, and a removed pair below the cut cannot be the right flag of a hit above it,
so the hits are exact; a flag that F9 merged with a pair below the cut is not modelled.
"""

import argparse
import json
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

from experiments.e2_compare import Flag, flags, sweep
from experiments.e2_verdicts import A_RUNS, LOGS
from experiments.runner import load_dataset
from yotadiff.adapters.files import write_json

VERDICTS = LOGS / "runs/2026-11-23-e2-alignment-value/verdicts.json"
SCORE = "embedding_cosine"
CUTS = (0.0, 0.3, 0.4, 0.45, 0.5, 0.55, 0.6, 0.65, 0.7)


def at_cut(fs: Sequence[Flag], cosines: Sequence[float], cut: float) -> dict[str, Any]:
    """Hits, flags, precision and judge calls kept at `cut` on the embedding cosine. A flag
    with no cosine fails every cut, as in `e2_compare.sweep` and the delivery rule."""
    kept = [f for f in fs if (v := f.scores.get(SCORE)) is not None and v >= cut]
    right = sum(f.right for f in kept)
    calls = sum(c >= cut for c in cosines)
    return {
        "cut": cut,
        "hits": len({f.case for f in kept if f.right}),
        "flags": len(kept),
        "precision": right / len(kept) if kept else None,
        "judge_calls": calls,
        "judge_calls_share": calls / len(cosines),
    }


def keeps_all(fs: Sequence[Flag]) -> float:
    """The highest cut that keeps every hit, from `e2_compare.sweep`."""
    points = sweep(fs, SCORE)
    hits = max(h for _, h, _ in points)
    return max(t for t, h, _ in points if h == hits)


def dataset_sweep(run: Mapping[str, Any], dataset: str, cosines: Sequence[float]) -> dict[str, Any]:
    """One dataset's grid and `keeps_all`; `cosines` are every judged pair's."""
    ds = load_dataset(Path(f"experiments/datasets/{dataset}/dataset.json"))
    fs = flags(run, {c.id: c for c in ds.cases})
    return {"keeps_all": keeps_all(fs), "grid": [at_cut(fs, cosines, t) for t in CUTS]}


def main(argv: Sequence[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    p.add_argument("out_file", type=Path)
    args = p.parse_args(argv)
    verdicts = json.loads(VERDICTS.read_text(encoding="utf-8"))
    out = {}
    for name, path in A_RUNS.items():
        run = json.loads((LOGS / path).read_text(encoding="utf-8"))
        out[name] = dataset_sweep(run, name, [r["cosine"] for r in verdicts[name]])
    write_json(args.out_file, out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
