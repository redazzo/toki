"""The `Embedder` port: a code embedding model."""

from collections.abc import Sequence
from typing import Protocol, runtime_checkable

from toki.model import Vector


@runtime_checkable
class Embedder(Protocol):
    """A code embedding model. A failure of the model raises `AdapterError`."""

    @property
    def name(self) -> str:
        """The model's name, as `Config.embedding_model` gives it."""
        ...

    @property
    def identity(self) -> str:
        """Names everything that can change the vector of a text: the model, its revision,
        dtype, device, how it is fed and pooled, and the instruction put in front of a text,
        if any. Vectors are cached under it."""
        ...

    @property
    def max_tokens(self) -> int:
        """The longest input the model takes; longer units are split, never truncated."""
        ...

    def count_tokens(self, text: str) -> int: ...

    def embed(self, texts: Sequence[str]) -> Vector:
        """One raw (untransformed) vector per text, shape `(len(texts), d)`."""
        ...

    def embed_nodes(self, text: str, spans: Sequence[tuple[int, int]]) -> Vector:
        """One raw vector per character span of `text`, from one pass over the whole text (D9).

        Shape `(len(spans), d)`. A text longer than `max_tokens` is not an error: the
        adapter runs it in windows, cut at span starts where it can.
        """
        ...
