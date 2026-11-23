"""E3: a bootstrap over cases of the gap in mean `precision_r90` between two grid settings.

    uv run python -m experiments.align_bootstrap ROWS_JSON ARM:TAU ARM:TAU [--n N] [--seed S]

`ROWS_JSON` is `align_grid --rows`' output: each pair's alignment score per arm and tau
under the base config's gaps. Each resample draws a dataset's cases with replacement, keeping
all of a case's pairs together (a case's pairs are not independent), and scores both settings
on the same draw; a draw of a dataset with no right pair is drawn again. Prints the observed
gap (first minus second, mean over datasets) and its 95% interval.
"""

import argparse
import json
import random
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import TypedDict

import numpy as np

from experiments.align_grid import r90

N = 2000
MIN_N = 40  # below this the 2.5th percentile is the smallest draw: a lopsided interval
Setting = tuple[str, str]  # (arm, tau as align_grid writes it: str(float))


class Rows(TypedDict):
    """One dataset of `align_grid --rows`."""

    case: list[str]
    right: list[bool]
    score: dict[str, dict[str, list[float]]]


@dataclass(frozen=True, slots=True)
class _Prepared:
    """One dataset's pair indices per case, labels, and the two settings' scores."""

    by_case: dict[str, np.ndarray]
    right: np.ndarray
    a: np.ndarray
    b: np.ndarray


def _setting(text: str) -> Setting:
    arm, sep, tau = text.rpartition(":")
    if not sep or not arm:
        raise argparse.ArgumentTypeError(f"want ARM:TAU, not {text!r}")
    return arm, str(float(tau))


def _scores(rows: Rows, setting: Setting) -> np.ndarray:
    arm, tau = setting
    try:
        return np.asarray(rows["score"][arm][tau], np.float64)
    except KeyError:
        raise ValueError(f"no scores for {arm} at tau {tau}") from None


def _prepare(datasets: Mapping[str, Rows], a: Setting, b: Setting) -> dict[str, _Prepared]:
    out = {}
    for name, rows in datasets.items():
        by_case: dict[str, list[int]] = {}
        for i, c in enumerate(rows["case"]):
            by_case.setdefault(c, []).append(i)
        out[name] = _Prepared(
            {c: np.asarray(ix) for c, ix in by_case.items()},
            np.asarray(rows["right"], bool),
            _scores(rows, a),
            _scores(rows, b),
        )
    return out


def _gap(prepared: Mapping[str, _Prepared], draw: Mapping[str, Sequence[str]]) -> float:
    total = 0.0
    for name, d in prepared.items():
        idx = np.concatenate([d.by_case[c] for c in draw[name]])
        right = d.right[idx]
        total += r90(d.a[idx], right)[1] - r90(d.b[idx], right)[1]
    return total / len(prepared)


def gap(datasets: Mapping[str, Rows], a: Setting, b: Setting) -> float:
    """Mean over datasets of `precision_r90` under `a` minus under `b`, on every case."""
    prepared = _prepare(datasets, a, b)
    return _gap(prepared, {name: list(d.by_case) for name, d in prepared.items()})


def bootstrap(
    datasets: Mapping[str, Rows], a: Setting, b: Setting, n: int = N, seed: int = 0
) -> tuple[float, float, float]:
    """The observed `gap` and the 2.5th and 97.5th percentiles of `n` resampled gaps.
    `ValueError` for `n` below `MIN_N` or a dataset with no right pair."""
    if n < MIN_N:
        raise ValueError(f"--n must be at least {MIN_N}")
    rng = random.Random(seed)
    prepared = _prepare(datasets, a, b)
    ids = {name: list(d.by_case) for name, d in prepared.items()}
    with_right = {name: {c for c, ix in d.by_case.items() if d.right[ix].any()}
                  for name, d in prepared.items()}  # fmt: skip
    if empty := sorted(name for name, cases in with_right.items() if not cases):
        raise ValueError(f"no right pair in {', '.join(empty)}")  # a redraw would never end

    def draw(name: str) -> list[str]:
        """`r90` needs a right pair, so a draw without one is drawn again."""
        while True:
            picked = rng.choices(ids[name], k=len(ids[name]))
            if not with_right[name].isdisjoint(picked):
                return picked

    gaps = sorted(_gap(prepared, {name: draw(name) for name in ids}) for _ in range(n))
    return _gap(prepared, ids), gaps[int(0.025 * n)], gaps[int(0.975 * n) - 1]


def main(argv: Sequence[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    p.add_argument("rows", type=Path)
    p.add_argument("a", type=_setting)
    p.add_argument("b", type=_setting)
    p.add_argument("--n", type=int, default=N)
    p.add_argument("--seed", type=int, default=0)
    args = p.parse_args(argv)
    datasets = json.loads(args.rows.read_text())["datasets"]
    try:
        observed, low, high = bootstrap(datasets, args.a, args.b, args.n, args.seed)
    except ValueError as e:
        p.error(str(e))
    print(f"gap {observed:+.4f}, 95% interval [{low:+.4f}, {high:+.4f}] over {args.n} draws")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
