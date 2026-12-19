"""An `Embedder` that puts a task instruction in front of every text it embeds.

Qwen3-Embedding's model card formats an instructed text as `Instruct: {task}\\nQuery:{text}`
(its `get_detailed_instruct`, revision `97b0c614`, the one `hf_embedder.py` pins). toki's
adapter feeds no instruction (`src/toki/adapters/hf_embedder.py`, its module docstring); this
wrapper adds one on every side, the index's and the checked code's alike, for the instruction
experiment (`experiments/logs/2026-12-07-e4-embedding-instruction.md`). It lives in
`experiments/`, the second composition root (ADR-0033, decision 5), and is passed to the runner's
`embedder` seam; nothing under `src/` changes.
"""

import hashlib
from collections.abc import Sequence

from toki.model import Vector
from toki.ports import Embedder


def instructed(instruction: str, text: str) -> str:
    """`text` with `instruction` in front, in the model card's format."""
    return f"Instruct: {instruction}\nQuery:{text}"


def identity_suffix(instruction: str) -> str:
    """What `InstructedEmbedder` adds to its inner identity: the hash of what goes in front of
    a text, the instruction in its format."""
    digest = hashlib.sha256(instructed(instruction, "").encode("utf-8")).hexdigest()[:16]
    return f"+instruct-{digest}"


class InstructedEmbedder:
    """`inner` with `instruction` in front of every text.

    `name` stays the model's (the pipeline checks it against `Config.embedding_model`);
    `identity` is the inner one plus the hash of what goes in front of a text (the
    instruction in its format), so the vector cache and the build key never hand back
    vectors made without it or with another wording or format. `count_tokens` counts the instructed
    text, so `stages.embed.split` cuts a long unit to fit with the instruction in place, and
    every piece of a split unit gets it. `embed_nodes` is not offered: its spans are offsets
    into the bare text, and alignment is off in the configs this wrapper serves.
    """

    def __init__(self, inner: Embedder, instruction: str) -> None:
        self._inner = inner
        self.instruction = instruction
        self._identity = inner.identity + identity_suffix(instruction)

    @property
    def name(self) -> str:
        return self._inner.name

    @property
    def identity(self) -> str:
        return self._identity

    @property
    def max_tokens(self) -> int:
        return self._inner.max_tokens

    def count_tokens(self, text: str) -> int:
        return self._inner.count_tokens(instructed(self.instruction, text))

    def embed(self, texts: Sequence[str]) -> Vector:
        return self._inner.embed([instructed(self.instruction, t) for t in texts])

    def embed_nodes(self, text: str, spans: Sequence[tuple[int, int]]) -> Vector:
        raise NotImplementedError("InstructedEmbedder does not embed nodes: alignment is off")
