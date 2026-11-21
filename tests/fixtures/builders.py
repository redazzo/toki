"""Small value builders several test modules share."""

import numpy as np

from yotadiff.model import LineRange, MatchedRange, Vector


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
