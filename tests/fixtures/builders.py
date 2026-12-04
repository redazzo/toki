"""Small value builders several test modules share."""

from collections.abc import Iterable
from dataclasses import replace

import numpy as np

from yotadiff.adapters.ts_parser import TypeScriptParser
from yotadiff.model import Change, LineRange, MatchedRange, Unit, Vector

# Five flat statements of TypeScript, over 20 named nodes in any run of four (hash proof).
BODY = (
    "  const v = load(key, 1)\n"
    "  cache.set(key, v)\n"
    "  emit('set', key, v)\n"
    "  log.info(key, v.size)\n"
    "  stats.bump(key, v.size + 1)\n"
)


def vec(*weights: float, dim: int = 8) -> Vector:
    """A unit vector from its first coordinates, the rest zero."""
    v = np.zeros(dim, np.float32)
    v[: len(weights)] = weights
    out: Vector = v / np.linalg.norm(v)
    return out


def mr(new: tuple[int, int], match: tuple[int, int]) -> MatchedRange:
    """A matched range from `(start, end)` line pairs."""
    return MatchedRange(LineRange(*new), LineRange(*match))


def cos(a: np.ndarray, b: np.ndarray) -> float:
    """The cosine of two vectors."""
    return float(a @ b / (np.linalg.norm(a) * np.linalg.norm(b)))


def parse_ts(path: str, source: str) -> list[Unit]:
    """The units the TypeScript parser finds in `source` at `path`."""
    return list(TypeScriptParser().parse(path, source))


def added(units: Iterable[Unit]) -> list[Unit]:
    """`units` as the diff added them: `change` `added`, every line changed."""
    return [replace(u, change=Change.ADDED, changed_lines=(u.lines,)) for u in units]
