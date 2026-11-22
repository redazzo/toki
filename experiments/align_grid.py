"""E3: calibrates stage 6 (alignment) over a grid of tau and gap penalties (D33).

    uv run python -m experiments.align_grid DATASET_JSON... --config BASE --arm NAME=CONFIG...
        [--wrong-per-case N] [--tau T...] [--gap-open G...] [--gap-extend G...] [--out FILE]

Each grid point runs `stages.align.align` itself on `BASE`'s retrieval shortlist, with each
arm's stored transform applied to the node vectors. Which pairs it keeps, where the
transforms come from, and the metrics are described in `experiments/README.md`, "E3
alignment grid".
"""

import argparse
import itertools
import sys
from collections.abc import Sequence
from contextlib import closing
from dataclasses import dataclass, replace
from pathlib import Path
from statistics import median

import numpy as np

from experiments.common import config_arg, emit
from experiments.runner import (
    Case,
    Dataset,
    FlagAllJudge,
    check_target,
    coverage,
    data_dir,
    is_right,
    load_dataset,
    open_ports,
    retrieval_config,
    run,
    scratch_clone,
)
from yotadiff import pipeline
from yotadiff.model import (
    Config,
    FittedTransform,
    Judgement,
    LineRange,
    Pair,
    UnitRef,
    Vector,
    Verdict,
)
from yotadiff.ports import Embedder
from yotadiff.stages.align import align

TAUS = (0.0, 0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9)
GAP_OPENS = (0.5, 1.0, 2.0)
GAP_EXTENDS = (0.1, 0.25, 0.5)
WRONG_PER_CASE = 5
WHOLE = 0.9  # a wrong pair whose alignment covers this share of a unit spans it


class CaptureJudge(FlagAllJudge):
    """`FlagAllJudge` that also keeps the pairs it classified, one tuple per case: `take`,
    which the runner calls after each case, moves them to `cases`."""

    def __init__(self, prompt_version: str) -> None:
        super().__init__(prompt_version)
        self._pairs: list[Pair] = []
        self.cases: list[tuple[Pair, ...]] = []

    def classify(self, pair: Pair, verdicts: frozenset[Verdict], want_ranges: bool) -> Judgement:
        self._pairs.append(pair)
        return super().classify(pair, verdicts, want_ranges)

    def take(self) -> dict[tuple[UnitRef, UnitRef], float]:
        self.cases.append(tuple(self._pairs))
        self._pairs = []
        return super().take()


class CachingEmbedder:
    """An `Embedder` whose `embed_nodes` remembers each (text, spans), so a unit's node
    vectors are computed once across every grid point and arm."""

    def __init__(self, inner: Embedder) -> None:
        self._inner = inner
        self._nodes: dict[tuple[str, tuple[tuple[int, int], ...]], Vector] = {}

    @property
    def name(self) -> str:
        return self._inner.name

    @property
    def max_tokens(self) -> int:
        return self._inner.max_tokens

    def count_tokens(self, text: str) -> int:
        return self._inner.count_tokens(text)

    def embed(self, texts: Sequence[str]) -> Vector:
        return self._inner.embed(texts)

    def embed_nodes(self, text: str, spans: Sequence[tuple[int, int]]) -> Vector:
        key = (text, tuple(spans))
        if key not in self._nodes:
            self._nodes[key] = self._inner.embed_nodes(text, spans)
        return self._nodes[key]


@dataclass(frozen=True, slots=True)
class Labelled:
    case: Case
    pair: Pair
    right: bool


def select(case: Case, pairs: Sequence[Pair], wrong_per_case: int) -> list[Labelled]:
    """Every right pair of a case, and its `wrong_per_case` wrong ones of highest cosine."""
    labelled = [Labelled(case, p, is_right(case, p.new.ref, p.match.ref)) for p in pairs]
    wrong = sorted(
        (x for x in labelled if not x.right),
        key=lambda x: x.pair.scores.embedding_cosine,
        reverse=True,
    )
    return [x for x in labelled if x.right] + wrong[:wrong_per_case]


@dataclass(frozen=True, slots=True)
class Scored:
    """One aligned pair: its case, label, alignment score, and the larger share of either
    unit's lines its matched range covers (0 without one). For a right pair, the line
    precision and recall of the matched range against `original` (match side) and `planted`
    (new side)."""

    case_id: str
    right: bool
    score: float
    span: float
    match_loc: tuple[float, float] | None = None
    new_loc: tuple[float, float] | None = None


def _loc(found: LineRange, truth: LineRange) -> tuple[float, float]:
    """(line precision, line recall) of `found` against `truth`."""
    return coverage(found, [truth]), coverage(truth, [found])


def score(x: Labelled, aligned: Pair) -> Scored:
    """`x` after alignment, as `Scored`."""
    r = aligned.matched_ranges[0] if aligned.matched_ranges else None
    span = 0.0
    match_loc = new_loc = None
    if r is not None:
        span = max(len(r.new) / len(aligned.new.lines), len(r.match) / len(aligned.match.lines))
        planted = x.case.planted
        if x.right:
            match_loc = _loc(r.match, x.case.original.lines)
            new_loc = None if planted is None else _loc(r.new, planted.lines)
    return Scored(x.case.id, x.right, aligned.scores.alignment or 0.0, span, match_loc, new_loc)


def metrics(rows: Sequence[Scored]) -> dict[str, object]:
    """Locality on wrong pairs, separation of right from wrong by score, and localisation
    of each case's best-scoring right pair (`experiments/README.md`, "E3 alignment grid")."""
    right = [r for r in rows if r.right]
    wrong = [r for r in rows if not r.right]
    out: dict[str, object] = {"pairs": len(rows), "right": len(right), "wrong": len(wrong)}
    if wrong:
        out["wrong_span_median"] = median(r.span for r in wrong)
        out["wrong_whole_share"] = sum(r.span >= WHOLE for r in wrong) / len(wrong)
        out["wrong_score_median"] = median(r.score for r in wrong)
    if right:
        out["right_span_median"] = median(r.span for r in right)
        out["right_score_median"] = median(r.score for r in right)
    if right and wrong:
        out["auc"] = auc([r.score for r in right], [r.score for r in wrong])
        threshold = sorted(r.score for r in right)[len(right) // 10]  # keeps >= 90% of right
        kept = [r for r in rows if r.score >= threshold]
        out["threshold_r90"] = threshold
        out["precision_r90"] = sum(r.right for r in kept) / len(kept)
    best: dict[str, Scored] = {}
    for r in right:
        if r.case_id not in best or r.score > best[r.case_id].score:
            best[r.case_id] = r
    sides = (("match", [r.match_loc for r in best.values()]),
             ("new", [r.new_loc for r in best.values()]))  # fmt: skip
    for side, found in sides:
        locs = [loc for loc in found if loc is not None]
        if locs:
            out[f"{side}_line_precision"] = sum(p for p, _ in locs) / len(locs)
            out[f"{side}_line_recall"] = sum(q for _, q in locs) / len(locs)
    return out


def auc(pos: Sequence[float], neg: Sequence[float]) -> float:
    """The chance a random `pos` score beats a random `neg` one, ties counting half."""
    n = np.sort(np.asarray(neg, np.float64))
    p = np.asarray(pos, np.float64)
    below = np.searchsorted(n, p, "left")
    ties = np.searchsorted(n, p, "right") - below
    return float((below + 0.5 * ties).sum() / (len(p) * len(n)))


def shortlist(
    dataset: Dataset, base: Config, root: Path, embedder: Embedder, wrong_per_case: int
) -> list[Labelled]:  # fmt: skip
    """The labelled pairs `select` keeps from `base`'s retrieval-only run of `dataset`.
    `ValueError` when `base` turns alignment on: the pairs must be search's, not stage 6's."""
    if base.alignment_enabled:
        raise ValueError(f"{base.version} turns alignment on; the shortlist must precede it")
    judge = CaptureJudge(base.prompt_version)
    with open_ports(root, data_dir(dataset, base), base, judge, embedder) as ports:
        run(dataset, ports, base, root)
    return [x for case, pairs in zip(dataset.cases, judge.cases, strict=True)
            for x in select(case, pairs, wrong_per_case)]  # fmt: skip


def stored_transform(dataset: Dataset, config: Config) -> FittedTransform:
    """The transform `config`'s retrieval-only run of `dataset` stored; `ValueError` without."""
    data = data_dir(dataset, config)
    with closing(pipeline.make_store(data)) as store:
        transform = store.get_transform(config.version)
    if transform is None:
        raise ValueError(f"no transform for {config.version} in {data}; run runner --retrieval")
    return transform


def grid(
    pairs: Sequence[Labelled], embedder: Embedder, transform: FittedTransform, base: Config,
    taus: Sequence[float], gap_opens: Sequence[float], gap_extends: Sequence[float],
) -> list[dict[str, object]]:  # fmt: skip
    """`metrics` at each (tau, gap_open, gap_extend)."""
    out = []
    for tau, go, ge in itertools.product(taus, gap_opens, gap_extends):
        config = replace(base, alignment_tau=tau, gap_open=go, gap_extend=ge)
        aligned = align([x.pair for x in pairs], embedder, transform, config)
        rows = [score(x, a) for x, a in zip(pairs, aligned, strict=True)]
        out.append({"tau": tau, "gap_open": go, "gap_extend": ge, **metrics(rows)})
    return out


def _arm(text: str) -> tuple[str, Path]:
    name, sep, path = text.partition("=")
    if not sep or not name:
        raise argparse.ArgumentTypeError(f"--arm wants NAME=CONFIG, not {text!r}")
    return name, Path(path)


def main(argv: Sequence[str] | None = None) -> int:
    a = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    a.add_argument("datasets", type=Path, nargs="+")
    a.add_argument("--config", type=Path, required=True, help="the shortlist's config")
    a.add_argument("--arm", type=_arm, action="append", required=True, help="NAME=CONFIG")
    a.add_argument("--wrong-per-case", type=int, default=WRONG_PER_CASE)
    a.add_argument("--tau", type=float, nargs="+", default=TAUS)
    a.add_argument("--gap-open", type=float, nargs="+", default=GAP_OPENS)
    a.add_argument("--gap-extend", type=float, nargs="+", default=GAP_EXTENDS)
    a.add_argument("--out", type=Path, help="write the grid's JSON here (default: stdout)")
    args = a.parse_args(argv)
    base = retrieval_config(config_arg(args.config))
    arms = {name: retrieval_config(config_arg(path)) for name, path in args.arm}
    embedder = CachingEmbedder(pipeline.make_embedder(base))
    datasets: dict[str, object] = {}
    doc = {
        "base": base.version,
        "arms": {name: c.version for name, c in arms.items()},
        "wrong_per_case": args.wrong_per_case,
        "datasets": datasets,
    }
    with scratch_clone() as root:
        for path in args.datasets:
            try:
                dataset = load_dataset(path)
                check_target(dataset)
                transforms = {name: stored_transform(dataset, c) for name, c in arms.items()}
                pairs = shortlist(dataset, base, root, embedder, args.wrong_per_case)
            except ValueError as e:
                sys.exit(f"align_grid: {e}")
            print(f"{dataset.name}: {len(pairs)} pairs", file=sys.stderr)
            datasets[f"{dataset.name}-v{dataset.version}"] = {
                name: grid(pairs, embedder, t, base, args.tau, args.gap_open, args.gap_extend)
                for name, t in transforms.items()
            }
    emit(doc, args.out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
