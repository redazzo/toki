import hashlib
from collections.abc import Sequence

import numpy as np

from yotadiff.model import Vector


class FakeEmbedder:
    """A bag of whitespace tokens hashed into `dim` buckets, L2-normalised.

    Same text, same vector; texts sharing tokens score a higher cosine.
    """

    def __init__(self, dim: int = 64, max_tokens: int = 512) -> None:
        self.dim = dim
        self._max_tokens = max_tokens

    @property
    def name(self) -> str:
        return "fake-bag-of-tokens"

    @property
    def identity(self) -> str:
        return f"{self.name}/{self.dim}"

    @property
    def max_tokens(self) -> int:
        return self._max_tokens

    def count_tokens(self, text: str) -> int:
        return len(text.split())

    def _one(self, text: str) -> Vector:
        v = np.zeros(self.dim, dtype=np.float32)
        for tok in text.split():
            bucket = int.from_bytes(hashlib.sha256(tok.encode()).digest()[:4], "big") % self.dim
            v[bucket] += 1.0
        norm = float(np.linalg.norm(v))
        return v / norm if norm else v

    def embed(self, texts: Sequence[str]) -> Vector:
        return (
            np.stack([self._one(t) for t in texts])
            if texts
            else np.zeros((0, self.dim), np.float32)
        )

    def embed_nodes(self, text: str, spans: Sequence[tuple[int, int]]) -> Vector:
        return self.embed([text[a:b] for a, b in spans])
