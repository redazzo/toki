"""Stage 6: Smith-Waterman alignment over statement-node vectors (spec stage 6, F6, N3).

Each unit of a shortlisted pair becomes a sequence of node vectors, one per statement node
(`Embedder.embed_nodes`, D9), put through the same fitted transform as unit vectors so
cosines read on the scale search uses. The two sequences are aligned locally: a matched node
pair scores its cosine minus `Config.alignment_tau`, so weakly similar nodes score below zero
and the alignment stays local; gaps cost an affine penalty (`gap_open` for the first skipped
node, `gap_extend` for each further one). The raw score is divided by the shorter unit's
self-alignment score, giving 0-1, and the aligned nodes' lines give the matched ranges.

Alignment always embeds the original code (`Unit.code`), because statement offsets point
into it, whatever `Config.representation` says.
"""

from collections.abc import Sequence
from dataclasses import dataclass, replace

import numpy as np

from yotadiff.model import (
    Config,
    FittedTransform,
    LineRange,
    MatchedRange,
    Pair,
    RangeSource,
    StageError,
    Unit,
    Vector,
    apply_transform,
    normalise_rows,
)
from yotadiff.ports import Embedder

_STAGE = "align"

# Traceback pointers. H: where the best score of a cell came from.
_STOP, _DIAG, _FROM_E, _FROM_F = 0, 1, 2, 3
# E and F: a gap opened from H, or one extended.
_OPEN, _EXTEND = 0, 1


@dataclass(frozen=True, slots=True)
class Alignment:
    """A local alignment: its raw score and the aligned node index spans, inclusive.

    The spans are `None` when no alignment scores above zero.
    """

    score: float
    a: tuple[int, int] | None = None
    b: tuple[int, int] | None = None


def align(
    pairs: Sequence[Pair], embedder: Embedder, transform: FittedTransform, config: Config
) -> tuple[Pair, ...]:
    """The pairs, in order, with `scores.alignment` and alignment-sourced matched ranges.

    A pair with no positive alignment gets score 0.0 and no ranges; this stage drops
    nothing (the delivery rule applies the alignment threshold). A proven pair (ADR-0017)
    passes unchanged: its ranges are the proof's, and a hash-only unit has no statement
    vectors to align. Each unit is embedded once
    per call, however many pairs it is in. Raises `StageError` when `transform` was fitted
    on vectors of another width than the embedder's (e.g. `Representation.BOTH`).
    """
    cache: dict[str, Vector] = {}
    self_scores: dict[str, float] = {}

    def nodes(unit: Unit) -> Vector:
        if unit.id not in cache:
            cache[unit.id] = _node_vectors(unit, embedder, transform)
        return cache[unit.id]

    def self_score(unit: Unit) -> float:
        if unit.id not in self_scores:
            self_scores[unit.id] = _self_score(nodes(unit), config)
        return self_scores[unit.id]

    out: list[Pair] = []
    for pair in pairs:
        if pair.ranges_fixed:
            out.append(pair)
            continue
        a, b = nodes(pair.new), nodes(pair.match)
        shorter = pair.new if len(a) <= len(b) else pair.match
        score, found = normalised_score(a, b, config, self_score(shorter))
        ranges: tuple[MatchedRange, ...] = ()
        if found.a is not None and found.b is not None:
            ranges = (MatchedRange(_lines(pair.new, found.a), _lines(pair.match, found.b)),)
        out.append(
            replace(
                pair,
                scores=replace(pair.scores, alignment=score),
                matched_ranges=ranges,
                ranges_source=RangeSource.ALIGNMENT,
            )
        )
    return tuple(out)


def normalised_score(
    a: Vector, b: Vector, config: Config, self_score: float | None = None
) -> tuple[float, Alignment]:
    """The alignment of `a` and `b`, and its score over the shorter one's self-alignment.

    The shorter sequence is the one with fewer nodes (`a` on a tie). The result lies in
    0-1: no pair of nodes scores more than a node with itself. 0.0 when either is empty or
    the self-alignment scores nothing (`alignment_tau` 1.0). `self_score`, when given, is
    the shorter sequence's self-alignment score, already computed.
    """
    found = smith_waterman(a, b, config.alignment_tau, config.gap_open, config.gap_extend)
    if self_score is None:
        self_score = _self_score(a if len(a) <= len(b) else b, config)
    if found.score <= 0 or self_score <= 0:
        return 0.0, found
    return min(1.0, found.score / self_score), found


def _self_score(x: Vector, config: Config) -> float:
    return smith_waterman(x, x, config.alignment_tau, config.gap_open, config.gap_extend).score


def smith_waterman(
    a: Vector, b: Vector, tau: float, gap_open: float, gap_extend: float
) -> Alignment:
    """Local alignment of two vector sequences (rows), with affine gaps (Gotoh).

    A matched pair of rows scores `cos(a_i, b_j) - tau`. A run of `L` skipped rows on one
    side costs `gap_open + (L - 1) * gap_extend`. The DP fills the three score matrices one
    anti-diagonal at a time, each a vectorised numpy step, so the work is O(n x m) with
    n + m Python iterations; the traceback walks one path. Ties prefer stopping, then a
    match, so an alignment never starts or ends on a gap.
    """
    n, m = len(a), len(b)
    if n == 0 or m == 0:
        return Alignment(0.0)
    s = normalise_rows(a).astype(np.float64) @ normalise_rows(b).astype(np.float64).T - tau
    h = np.zeros((n + 1, m + 1))
    e = np.full((n + 1, m + 1), -np.inf)  # ends in a gap in `a`: moved along `b`
    f = np.full((n + 1, m + 1), -np.inf)  # ends in a gap in `b`: moved along `a`
    ph = np.zeros((n + 1, m + 1), np.int8)
    pe = np.zeros((n + 1, m + 1), np.int8)
    pf = np.zeros((n + 1, m + 1), np.int8)
    zeros = np.zeros(min(n, m))  # the "stop" candidate; no anti-diagonal is longer
    for d in range(2, n + m + 1):
        r = np.arange(max(1, d - m), min(n, d - 1) + 1)
        c = d - r
        e_cand = np.stack([h[r, c - 1] - gap_open, e[r, c - 1] - gap_extend])
        f_cand = np.stack([h[r - 1, c] - gap_open, f[r - 1, c] - gap_extend])
        pe[r, c], e[r, c] = _argmax_max(e_cand)
        pf[r, c], f[r, c] = _argmax_max(f_cand)
        h_cand = np.stack([zeros[: len(r)], h[r - 1, c - 1] + s[r - 1, c - 1], e[r, c], f[r, c]])
        ph[r, c], h[r, c] = _argmax_max(h_cand)
    end_i, end_j = (int(k) for k in np.unravel_index(int(np.argmax(h)), h.shape))
    best = float(h[end_i, end_j])
    if best <= 0:
        return Alignment(0.0)
    i, j, state = end_i, end_j, "h"
    start = (i, j)
    while True:
        if state == "h":
            p = ph[i, j]
            if p == _STOP:
                break
            if p == _DIAG:
                start = (i, j)
                i, j = i - 1, j - 1
            else:
                state = "e" if p == _FROM_E else "f"
        elif state == "e":
            state = "h" if pe[i, j] == _OPEN else "e"
            j -= 1
        else:
            state = "h" if pf[i, j] == _OPEN else "f"
            i -= 1
    return Alignment(best, (start[0] - 1, end_i - 1), (start[1] - 1, end_j - 1))


def _argmax_max(cand: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Per column of `cand`: the first row holding the maximum, and the maximum."""
    best = np.argmax(cand, axis=0)
    return best, np.take_along_axis(cand, best[None, :], axis=0)[0]


def _node_vectors(unit: Unit, embedder: Embedder, transform: FittedTransform) -> Vector:
    spans = [(s.start, s.end) for s in unit.statements]
    if not spans:
        return np.zeros((0, transform.width), np.float32)
    raw = embedder.embed_nodes(unit.code, spans)
    if raw.shape[1] != len(transform.mean):
        raise StageError(
            _STAGE,
            f"node vectors are {raw.shape[1]} wide but the transform was fitted on "
            f"{len(transform.mean)}; alignment needs a transform fitted on original-code "
            "vectors of the embedder's width",
        )
    return apply_transform(raw, transform, parts=1)  # node vectors are original code only


def _lines(unit: Unit, nodes: tuple[int, int]) -> LineRange:
    """The lines from the first aligned statement node to the last."""
    first, last = unit.statements[nodes[0]], unit.statements[nodes[1]]
    return LineRange(first.lines.start, max(first.lines.end, last.lines.end))
