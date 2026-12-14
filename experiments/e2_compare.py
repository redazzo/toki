"""E2: compares two judged runs, arm (a) alignment off and arm (b) on, from their outputs (D38).

    uv run python -m experiments.e2_compare DATASET_JSON A_RUN B_RUN \
        [DATASET_JSON A_RUN B_RUN ...] [--target 0.8] [--out compare.json]

Each triple is a dataset and the runner's outputs of the two arms on the same cases. Stage 6
does not change what reaches the judge, and the delivery rule's score cut only moves a
finding between delivered and logged, so a cut is swept from the flags each run kept, as
the delivery rule would apply it. What else differs between the runs (the judge's prompt,
and stage 8 working on stage 6's ranges) is in the flags already, so `b/cosine` is arm (b)
with the score taken out, not arm (a). Per dataset and view (an arm and the score cut
on: `a/cosine`, `b/cosine`, `b/alignment`), it reports the run as made, the recall at the
precision target, the best precision at each number of hits, and the localisation of the
right flags (`experiments/README.md`, "E2 comparison").
"""

import argparse
import json
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from statistics import mean
from typing import Any

from experiments.common import emit
from experiments.runner import Case, Dataset, coverage, is_right, load_dataset
from toki.model import Level, LineRange, MatchedRange, UnitRef, merge_ranges

TARGET = 0.8  # the precision target (D10)
# (view name, arm, the `scores` key the cut is on)
VIEWS = (
    ("a/cosine", "a", "embedding_cosine"),
    ("b/cosine", "b", "embedding_cosine"),
    ("b/alignment", "b", "alignment"),
)
# The config keys the two arms may differ in (`check_runs`).
ARM_KEYS = frozenset(
    {
        "version",
        "alignment_enabled",
        "alignment_tau",
        "gap_open",
        "gap_extend",
        "alignment_threshold",
    }
)


@dataclass(frozen=True, slots=True)
class Flag:
    """One flag of a run: its case, scores, whether it is right, its matched ranges, and the
    runner's line recall against `original` and `planted` (None on a wrong flag)."""

    case: str
    scores: Mapping[str, float | None]
    right: bool
    ranges: tuple[MatchedRange, ...]
    match_coverage: float | None = None
    new_coverage: float | None = None


def _ref(d: Mapping[str, Any]) -> UnitRef:
    return UnitRef(d["file"], d["symbol"], LineRange(*d["lines"]), Level(d["level"]))


def flags(run: Mapping[str, Any], cases: Mapping[str, Case]) -> list[Flag]:
    """The run's flags, rescored against `cases` (the run's own `right` must agree)."""
    out = []
    for c in run["cases"]:
        case = cases[c["id"]]
        for f in c["flags"]:
            right = is_right(case, _ref(f["new_unit"]), _ref(f["match_unit"]))
            if right != f["right"]:
                raise ValueError(f"{c['id']}: flag {f['finding_id']} disagrees with the dataset")
            ranges = tuple(MatchedRange.from_dict(r) for r in f["matched_ranges"])
            out.append(
                Flag(c["id"], f["scores"], right, ranges, f["match_coverage"], f["new_coverage"])
            )
    return out


def sweep(fs: Sequence[Flag], score: str) -> list[tuple[float, int, float]]:
    """(cut, hits, precision) at each cut on `score` that changes what `score >= cut` keeps,
    lowest first. A flag with no score fails every cut, as in the delivery rule."""
    scored = [(v, f) for f in fs if (v := f.scores.get(score)) is not None]
    points = []
    for t in sorted({v for v, _ in scored}):
        kept = [f for v, f in scored if v >= t]
        hits = len({f.case for f in kept if f.right})
        points.append((t, hits, sum(f.right for f in kept) / len(kept)))
    return points


def view_metrics(fs: Sequence[Flag], score: str, n_cases: int, target: float) -> dict[str, object]:
    """The run as made, recall at the precision target, and the best precision per hits."""
    hits = len({f.case for f in fs if f.right})
    right = sum(f.right for f in fs)
    points = sweep(fs, score)
    best_h, best_t = max(
        ((h, t) for t, h, p in points if p >= target),
        key=lambda x: (x[0], -x[1]),
        default=(0, None),
    )
    by_hits = {  # ties go to the lowest cut
        h: max(((p, -t) for t, hh, p in points if hh >= h))
        for h in range(1, max((h for _, h, _ in points), default=0) + 1)
    }
    return {
        "uncut": {
            "recall": hits / n_cases,
            "hits": hits,
            "flags": len(fs),
            "right_flags": right,
            "precision": right / len(fs) if fs else None,
            "unscored_flags": sum(f.scores.get(score) is None for f in fs),
        },
        "at_target": {"recall": best_h / n_cases, "hits": best_h, "cut": best_t},
        "precision_by_hits": {
            str(h): {"precision": p, "cut": -neg_t} for h, (p, neg_t) in by_hits.items()
        },
    }


def line_precision(found: Sequence[LineRange], truth: LineRange) -> float:
    """The share of `found`'s lines (merged) that lie in `truth`."""
    merged = merge_ranges(found)
    total = sum(len(r) for r in merged)
    return sum(coverage(r, [truth]) * len(r) for r in merged) / total if total else 0.0


def _mean(xs: Sequence[float | None]) -> float | None:
    vals = [x for x in xs if x is not None]
    return mean(vals) if vals else None


def localisation(fs: Sequence[Flag], cases: Mapping[str, Case]) -> dict[str, object]:
    """Over right flags: mean line recall (the runner's coverage) and line precision of the
    match side against `original`, and of the new side against `planted` where the case
    has one."""
    right = [f for f in fs if f.right]
    planted = [(f, p.lines) for f in right if (p := cases[f.case].planted) is not None]
    return {
        "match_line_recall": _mean([f.match_coverage for f in right]),
        "match_line_precision": _mean(
            [
                line_precision([r.match for r in f.ranges], cases[f.case].original.lines)
                for f in right
            ]
        ),
        "new_line_recall": _mean([f.new_coverage for f, _ in planted]),
        "new_line_precision": _mean(
            [line_precision([r.new for r in f.ranges], t) for f, t in planted]
        ),
    }


def check_runs(ds: Dataset, run_a: Mapping[str, Any], run_b: Mapping[str, Any]) -> None:
    """Refuse a pair of runs `compare` cannot read as arms (a) and (b) on `ds`.

    Both runs must be on `ds` (name, version, commit), over the same cases, all of them in
    `ds`. Arm (a) has alignment off; arm (b) has it on with `alignment_threshold` 0, so
    every flag keeps its score for the sweep. The configs differ only in `version` and the
    alignment settings.
    """
    want = {"name": ds.name, "version": ds.version, "commit": ds.commit}
    for arm, run in (("A_RUN", run_a), ("B_RUN", run_b)):
        if run["dataset"] != want:
            raise ValueError(f"{arm} was made on {run['dataset']}, not on {want}")
    ids_a, ids_b = (sorted(c["id"] for c in r["cases"]) for r in (run_a, run_b))
    if ids_a != ids_b:
        raise ValueError("the two runs cover different cases")
    known = {c.id for c in ds.cases}
    if (missing := next((i for i in ids_a if i not in known), None)) is not None:
        raise ValueError(f"case {missing} is not in dataset {ds.name} v{ds.version}")
    ca, cb = run_a["config"], run_b["config"]
    if ca["alignment_enabled"] or not cb["alignment_enabled"]:
        raise ValueError("want alignment off in A_RUN and on in B_RUN")
    # `Config` has no `alignment_threshold` since ADR-0027: a run made since keeps every
    # flag's score, as a threshold of 0 did.
    if cb.get("alignment_threshold", 0) != 0:
        raise ValueError("want alignment_threshold 0 in B_RUN, so every flag keeps its score")
    if differ := sorted(
        k for k in ca.keys() | cb.keys() if ca.get(k) != cb.get(k) and k not in ARM_KEYS
    ):
        raise ValueError(f"the two configs differ in {', '.join(differ)}")


def compare(
    dataset: Path, run_a: Mapping[str, Any], run_b: Mapping[str, Any], target: float = TARGET
) -> dict[str, object]:
    """Every view's metrics on one dataset, from two runs `check_runs` accepts."""
    ds = load_dataset(dataset)
    try:
        check_runs(ds, run_a, run_b)
    except ValueError as e:
        raise ValueError(f"{dataset}: {e}") from None
    ids_a = [c["id"] for c in run_a["cases"]]
    cases = {c.id: c for c in ds.cases}
    arms = {"a": flags(run_a, cases), "b": flags(run_b, cases)}
    loc = {arm: localisation(fs, cases) for arm, fs in arms.items()}
    views = {
        name: {**view_metrics(arms[arm], score, len(ids_a), target), "localisation": loc[arm]}
        for name, arm, score in VIEWS
    }
    return {
        "dataset": str(dataset),
        "cases": len(ids_a),
        "configs": {"a": run_a["config"]["version"], "b": run_b["config"]["version"]},
        "views": views,
    }


def main(argv: Sequence[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    p.add_argument("triples", nargs="+", type=Path, help="DATASET_JSON A_RUN B_RUN, repeated")
    p.add_argument("--target", type=float, default=TARGET, help="precision target (D10)")
    p.add_argument("--out", type=Path)
    args = p.parse_args(argv)
    if len(args.triples) % 3:
        p.error("want DATASET_JSON A_RUN B_RUN triples")
    t = args.triples
    out = []
    for dataset, a, b in zip(t[0::3], t[1::3], t[2::3], strict=True):
        run_a, run_b = (json.loads(x.read_text(encoding="utf-8")) for x in (a, b))
        out.append(compare(dataset, run_a, run_b, args.target))
    emit({"target": args.target, "datasets": out}, args.out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
