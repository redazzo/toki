"""E3: calibrates stage 6 (alignment) over a grid of tau and gap penalties (D33).

    uv run python -m experiments.align_grid DATASET_JSON... --config BASE --arm NAME=CONFIG...
        [--wrong-per-case N] [--tau T...] [--gap-open G...] [--gap-extend G...] [--out FILE]
        [--rows FILE]

Each grid point runs `stages.align.align` itself on `BASE`'s retrieval shortlist, with each
arm's stored transform applied to the node vectors. Which pairs it keeps, where the
transforms come from, and the metrics are described in `experiments/README.md`, "E3
alignment grid".
"""

import argparse
import itertools
import sys
from collections.abc import Iterable, Iterator, Mapping, Sequence
from contextlib import contextmanager
from dataclasses import dataclass, replace
from pathlib import Path
from statistics import median
from typing import NotRequired, TypedDict
from unittest.mock import patch

import numpy as np

from experiments.common import config_arg, emit, existing_store
from experiments.runner import (
    Case,
    Dataset,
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
from experiments.target import TARGETS
from toki import pipeline
from toki.model import (
    Config,
    ConfigError,
    FileDiff,
    Finding,
    FittedTransform,
    LineRange,
    ModuleMap,
    Pair,
    Representation,
    Unit,
    Vector,
    config_to_mapping,
)
from toki.ports import Embedder, Store
from toki.stages.align import _lines, align
from toki.stages.merge_emit import merge_emit

TAUS = (0.0, 0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9)
GAP_OPENS = (0.1, 0.25, 0.5, 1.0, 2.0)
GAP_EXTENDS = (0.1, 0.25, 0.5)
WRONG_PER_CASE = 5
WHOLE = 0.9  # a wrong pair whose alignment covers this share of a unit spans it
Loc = tuple[float | None, float]  # (line precision, line recall); precision None: no range


@contextmanager
def capturing_pairs() -> Iterator[list[tuple[Pair, ...]]]:
    """While open, the pairs each `pipeline.check` hands stage 8 (`merge_emit`), one tuple per
    check: what search, suppression and alignment (when on) left, the pairs the judge was
    handed before ADR-0027 removed it (its code is at the tag `judge-final`). It patches the
    pipeline's `merge_emit` and puts it back on exit."""
    captured: list[tuple[Pair, ...]] = []

    def capture(
        pairs: Sequence[Pair],
        store: Store,
        config: Config,
        module_map: ModuleMap,
        diffs: Sequence[FileDiff] = (),
    ) -> tuple[Finding, ...]:
        captured.append(tuple(pairs))
        return merge_emit(pairs, store, config, module_map, diffs)

    with patch.object(pipeline, "merge_emit", capture):
        yield captured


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
    def identity(self) -> str:
        return self._inner.identity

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
        key=lambda x: x.pair.scores.cosine,
        reverse=True,
    )
    return [x for x in labelled if x.right] + wrong[:wrong_per_case]


@dataclass(frozen=True, slots=True)
class Scored:
    """One aligned pair: its case, label, alignment score, and the larger share of either
    unit's statement lines its matched range covers (0 without one, 1.0 for an alignment of
    every statement). For a right pair, the line precision and recall of the matched range
    against `original` (match side) and `planted` (new side; None without `planted`), with
    precision None and recall 0 when the pair did not align; and how many lines its matched
    range spans on the match side, which breaks ties between a case's right pairs."""

    case_id: str
    right: bool
    score: float
    span: float
    match_loc: Loc | None = None
    new_loc: Loc | None = None
    matched_lines: int = 0


def _loc(found: LineRange | None, truth: LineRange) -> Loc:
    """(line precision, line recall) of `found` against `truth`; (None, 0.0) without one."""
    if found is None:
        return None, 0.0
    return coverage(found, [truth]), coverage(truth, [found])


def statement_lines(unit: Unit) -> int:
    """How many lines stage 6's matched range spans when it aligns all of `unit`'s statements
    (`stages.align._lines`, which never takes in a signature or closing brace). The unit's
    lines when it has no statement."""
    if not unit.statements:
        return len(unit.lines)
    return len(_lines(unit, (0, len(unit.statements) - 1)))


def score(x: Labelled, aligned: Pair) -> Scored:
    """`x` after alignment, as `Scored`."""
    r = aligned.matched_ranges[0] if aligned.matched_ranges else None
    new, match = (r.new, r.match) if r is not None else (None, None)
    span = 0.0
    if new is not None and match is not None:
        span = max(len(new) / statement_lines(aligned.new),
                   len(match) / statement_lines(aligned.match))  # fmt: skip
    match_loc = new_loc = None
    if x.right:
        planted = x.case.planted
        match_loc = _loc(match, x.case.original.lines)
        new_loc = None if planted is None else _loc(new, planted.lines)
    matched = 0 if match is None else len(match)
    score_ = aligned.scores.alignment or 0.0
    return Scored(x.case.id, x.right, score_, span, match_loc, new_loc, matched)


def r90(
    scores: Sequence[float] | np.ndarray, right: Sequence[bool] | np.ndarray
) -> tuple[float, float]:
    """The score that keeps at least 90% of the right pairs, and the share of pairs at or
    above it that are right. There must be a right pair."""
    s, ok = np.asarray(scores, np.float64), np.asarray(right, bool)
    right_scores = np.sort(s[ok])
    t = float(right_scores[len(right_scores) // 10])
    return t, float(ok[s >= t].mean())


def _rank(r: Scored) -> tuple[float, int]:
    """Orders a case's right pairs for "best": by score, a tie going to the wider range."""
    return r.score, r.matched_lines


def metrics(rows: Sequence[Scored]) -> dict[str, object]:
    """Locality on wrong pairs, separation of right from wrong by score, and localisation
    of each case's best-scoring right pair (`experiments/README.md`, "E3 alignment grid")."""
    right = [r for r in rows if r.right]
    wrong = [r for r in rows if not r.right]
    out: dict[str, object] = {"pairs": len(rows), "right": len(right), "wrong": len(wrong)}
    if rows:
        out["right_share"] = len(right) / len(rows)  # the precision of keeping every pair
    if wrong:
        out["wrong_span_median"] = median(r.span for r in wrong)
        out["wrong_whole_share"] = sum(r.span >= WHOLE for r in wrong) / len(wrong)
        out["wrong_score_median"] = median(r.score for r in wrong)
    if right:
        out["right_span_median"] = median(r.span for r in right)
        out["right_score_median"] = median(r.score for r in right)
    if right and wrong:
        out["auc"] = auc([r.score for r in right], [r.score for r in wrong])
        out["threshold_r90"], out["precision_r90"] = r90(
            [r.score for r in rows], [r.right for r in rows]
        )
    best: dict[str, Scored] = {}
    for r in right:
        if r.case_id not in best or _rank(r) > _rank(best[r.case_id]):
            best[r.case_id] = r
    out["best_cases"] = len(best)
    out["best_aligned"] = sum(r.matched_lines > 0 for r in best.values())
    sides = (("match", [r.match_loc for r in best.values()]),
             ("new", [r.new_loc for r in best.values()]))  # fmt: skip
    for side, found in sides:
        locs = [loc for loc in found if loc is not None]
        precisions = [p for p, _ in locs if p is not None]
        if precisions:  # over the aligned cases
            out[f"{side}_line_precision"] = sum(precisions) / len(precisions)
        if locs:  # over every case with a right pair, an unaligned one counting 0
            out[f"{side}_line_recall"] = sum(q for _, q in locs) / len(locs)
    return out


def auc(pos: Sequence[float], neg: Sequence[float]) -> float:
    """The chance a random `pos` score beats a random `neg` one, ties counting half."""
    n = np.sort(np.asarray(neg, np.float64))
    p = np.asarray(pos, np.float64)
    below = np.searchsorted(n, p, "left")
    ties = np.searchsorted(n, p, "right") - below
    return float((below + 0.5 * ties).sum() / (len(p) * len(n)))


class FailedOpenError(RuntimeError):
    """A case of the shortlist's run failed open, so its pairs are missing or partial."""


def captured_run(
    dataset: Dataset, config: Config, root: Path, embedder: Embedder, data: Path | None = None
) -> tuple[dict[str, object], list[tuple[Pair, ...]]]:  # fmt: skip
    """`config`'s run of `dataset`, and the pairs each case handed stage 8
    (`capturing_pairs`), one tuple per case, with the index and store in `data` (default:
    `data_dir`). Raises `FailedOpenError` when any case failed open."""
    data = data_dir(dataset, config) if data is None else data
    with capturing_pairs() as captured, open_ports(root, data, config, embedder) as ports:
        doc = run(dataset, ports, config, root)
    failed = [c["id"] for c in doc["cases"] if c["status"] != "ok"]  # type: ignore[attr-defined]
    if failed:
        raise FailedOpenError(f"{dataset.name}: {len(failed)} case(s) failed open: {failed[:5]}")
    if len(captured) != len(dataset.cases):
        raise FailedOpenError(
            f"{dataset.name}: {len(captured)} case(s) reached stage 8 of {len(dataset.cases)}"
        )
    return doc, captured


def captured_on(ds: Dataset, config: Config, embedder: Embedder) -> list[tuple[Case, Pair]]:
    """Every pair `ds`'s cases hand stage 8 under `config`'s retrieval run
    (`captured_run`), each with its case, in case order. The cases' target must be one of
    `experiments/target.py`'s."""
    with scratch_clone(check_target(ds, TARGETS.values())) as root:
        _, captured = captured_run(ds, retrieval_config(config), root, embedder)
    return [(c, p) for c, ps in zip(ds.cases, captured, strict=True) for p in ps]


def shortlist(
    dataset: Dataset, base: Config, root: Path, embedder: Embedder, wrong_per_case: int
) -> tuple[list[Labelled], str]:  # fmt: skip
    """The labelled pairs `select` keeps from `base`'s retrieval-only run of `dataset`, and
    the commit it ran at. Raises `FailedOpenError` when any case failed open."""
    doc, captured = captured_run(dataset, base, root, embedder)
    pairs = [x for case, ps in zip(dataset.cases, captured, strict=True)
             for x in select(case, ps, wrong_per_case)]  # fmt: skip
    return pairs, doc["dataset"]["commit"]  # type: ignore[index]


def stored_transform(dataset: Dataset, config: Config) -> FittedTransform:
    """The transform `config`'s retrieval-only run of `dataset` stored, under the build key of
    `config` and the embedder `pipeline.make_embedder` gives it; `ValueError` without."""
    data = data_dir(dataset, config)
    try:
        with existing_store(data) as store:
            key = pipeline.build_key(config)
            transform = store.get_transform(key)
    except FileNotFoundError:
        raise ValueError(f"no store in {data}; run runner --retrieval") from None
    if transform is None:
        raise ValueError(f"no transform for {config.version} in {data}; run runner --retrieval")
    return transform


def align_by_case(
    pairs: Sequence[Labelled], embedder: Embedder, transform: FittedTransform, config: Config
) -> list[Pair]:  # fmt: skip
    """`align` once per case, in order: `align` caches node vectors by `Unit.id`, which is
    stable only within one revision, and each case is its own head commit."""
    out: list[Pair] = []
    for _, group in itertools.groupby(pairs, key=lambda x: x.case.id):
        out.extend(align([x.pair for x in group], embedder, transform, config))
    return out


def grid(
    pairs: Sequence[Labelled], embedder: Embedder, transform: FittedTransform, base: Config,
    taus: Sequence[float], gap_opens: Sequence[float], gap_extends: Sequence[float],
) -> tuple[list[dict[str, object]], dict[str, list[Scored]]]:  # fmt: skip
    """`metrics` at each (tau, gap_open, gap_extend), and each pair's `Scored` row at each
    tau under `base`'s gaps (keyed by tau), for a bootstrap over cases (`align_bootstrap`)."""
    out = []
    at_base: dict[str, list[Scored]] = {}
    for tau, go, ge in itertools.product(taus, gap_opens, gap_extends):
        config = replace(base, alignment_tau=tau, gap_open=go, gap_extend=ge)
        aligned = align_by_case(pairs, embedder, transform, config)
        rows = [score(x, a) for x, a in zip(pairs, aligned, strict=True)]
        out.append({"tau": tau, "gap_open": go, "gap_extend": ge, **metrics(rows)})
        if (go, ge) == (base.gap_open, base.gap_extend):
            at_base[str(tau)] = rows
    return out, at_base


def check_arms(base: Config, arms: Iterable[tuple[str, Config]]) -> None:
    """`ConfigError` or `ValueError` for a base alignment cannot run on, or an arm whose node
    vectors would not be `base`'s: the vectors always come from `base`'s embedder, and an arm
    supplies only its stored transform. Node vectors are of the original code, so a transform
    fitted under another representation does not fit them (`both` is twice as wide;
    `normalised` is fitted on other code), and a hosted model gives none."""
    replace(base, alignment_enabled=True)  # `ConfigError` for a model with no node vectors
    if base.representation is not Representation.ORIGINAL:
        raise ValueError(
            f"the base's representation is {base.representation.value}; alignment needs "
            f"{Representation.ORIGINAL.value}"
        )
    for name, c in arms:
        if (c.embedding_model, c.representation) != (base.embedding_model, base.representation):
            raise ValueError(
                f"arm {name} ({c.embedding_model}, {c.representation.value}) does not match "
                f"the base ({base.embedding_model}, {base.representation.value})"
            )


def _per_tau(at_base: dict[str, list[Scored]], field: str) -> dict[str, list[float]]:
    """One field of each pair's `Scored` row per tau, rounded, as `--rows` writes it."""
    return {tau: [round(getattr(r, field), 5) for r in rs] for tau, rs in at_base.items()}


class Rows(TypedDict):
    """One dataset of `--rows` (`experiments/README.md`, "E3 alignment grid"). E3's own
    `rows.json` predates `span` and `statement_lines`; `align_bootstrap` reads neither."""

    case: list[str]
    right: list[bool]
    statement_lines: NotRequired[dict[str, list[int]]]
    score: dict[str, dict[str, list[float]]]
    span: NotRequired[dict[str, dict[str, list[float]]]]


def rows_of(pairs: Sequence[Labelled], at_base: Mapping[str, dict[str, list[Scored]]]) -> Rows:
    """One dataset of `--rows`: each pair's case, label and statement lines of either unit
    (`statement_lines`, the denominator of `span`), and its score and span per arm and tau
    (`at_base` is `grid`'s second result, per arm)."""
    return {
        "case": [x.case.id for x in pairs],
        "right": [x.right for x in pairs],
        "statement_lines": {
            "new": [statement_lines(x.pair.new) for x in pairs],
            "match": [statement_lines(x.pair.match) for x in pairs],
        },
        "score": {name: _per_tau(rs, "score") for name, rs in at_base.items()},
        "span": {name: _per_tau(rs, "span") for name, rs in at_base.items()},
    }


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
    a.add_argument("--rows", type=Path, help="each pair's score and span per arm and tau")
    args = a.parse_args(argv)
    if args.wrong_per_case < 0:
        a.error("--wrong-per-case must be 0 or more")
    try:  # every input is checked before the first (slow) shortlist
        base = retrieval_config(config_arg(args.config))
        if args.rows and (base.gap_open not in args.gap_open
                          or base.gap_extend not in args.gap_extend):  # fmt: skip
            raise ValueError(f"--rows keeps scores at the base gaps ({base.gap_open}, "
                             f"{base.gap_extend}); the grid must include them")  # fmt: skip
        arms = {name: retrieval_config(config_arg(path)) for name, path in args.arm}
        if len(arms) < len(args.arm):
            raise ValueError(f"--arm names must differ: {[name for name, _ in args.arm]}")
        if base.alignment_enabled:
            raise ValueError(f"{base.version} turns alignment on; the shortlist must precede it")
        check_arms(base, arms.items())
        for tau, go, ge in itertools.product(args.tau, args.gap_open, args.gap_extend):
            replace(base, alignment_tau=tau, gap_open=go, gap_extend=ge)  # ConfigError if bad
        loaded = {}
        for path in args.datasets:
            dataset = load_dataset(path)
            check_target(dataset)
            key = f"{dataset.name}-v{dataset.version}"
            if key in loaded:
                raise ValueError(f"two datasets are {key}")
            loaded[key] = dataset, {name: stored_transform(dataset, c) for name, c in arms.items()}
    except (ValueError, ConfigError) as e:
        sys.exit(f"align_grid: {e}")
    embedder = CachingEmbedder(pipeline.make_embedder(base))
    datasets: dict[str, object] = {}
    rows: dict[str, Rows] = {}
    doc = {
        "base": config_to_mapping(base),
        "arms": {name: config_to_mapping(c) for name, c in arms.items()},
        "wrong_per_case": args.wrong_per_case,
        "datasets": datasets,
    }
    with scratch_clone() as root:
        for key, (dataset, transforms) in loaded.items():
            try:
                pairs, commit = shortlist(dataset, base, root, embedder, args.wrong_per_case)
            except FailedOpenError as e:
                sys.exit(f"align_grid: {e}")
            print(f"{dataset.name}: {len(pairs)} pairs", file=sys.stderr)
            grids = {name: grid(pairs, embedder, t, base, args.tau, args.gap_open, args.gap_extend)
                     for name, t in transforms.items()}  # fmt: skip
            datasets[key] = {
                "commit": commit,
                "cases": len(dataset.cases),
                "grid": {name: points for name, (points, _) in grids.items()},
            }
            rows[key] = rows_of(pairs, {name: at_base for name, (_, at_base) in grids.items()})
    emit(doc, args.out)
    if args.rows:
        emit({"gap_open": base.gap_open, "gap_extend": base.gap_extend, "datasets": rows},
             args.rows)  # fmt: skip
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
