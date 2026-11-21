"""The `Embedder` port over UniXcoder (`microsoft/unixcoder-base`) with Hugging Face transformers.

torch and transformers come from the optional `models` dependency group (D3) and are
imported only when an embedder is built, so the package imports without them. The weights
download to the Hugging Face cache on first use, never into the repository.

A text is encoded as UniXcoder's encoder-only input, `<s> <encoder-only> </s> code </s>`,
and its vector is the mean of the last layer's token states, as the UniXcoder authors embed
code. Vectors are raw: not normalised, not transformed (stage 3 does both).

`embed_nodes` gives alignment (stage 6) one vector per statement node (D9): the mean of the
last-layer states of the tokens that start inside the node's span, from one pass over the
whole unit, so each node keeps its context.
"""

from collections.abc import Sequence
from typing import Any

import numpy as np
import numpy.typing as npt

from yotadiff.model import AdapterError, Vector

_NAME = "unixcoder"
# UniXcoder's encoder-only input adds four special tokens around the code.
_SPECIALS = 4


class UniXcoderEmbedder:
    """UniXcoder on the GPU when torch sees CUDA, else on the CPU.

    `device` forces one (`"cuda"`, `"cpu"`). `batch_size` changes speed and memory, not the
    vectors (up to floating-point noise).
    """

    def __init__(
        self,
        model: str = "microsoft/unixcoder-base",
        device: str | None = None,
        batch_size: int = 16,
    ) -> None:
        try:
            import torch
            from transformers import AutoModel, AutoTokenizer
        except ImportError as e:
            raise AdapterError(
                _NAME, f"{e.name} is not installed; run `uv sync --group models`"
            ) from e
        self._torch: Any = torch
        self._name = model
        self.device: str = device or ("cuda" if torch.cuda.is_available() else "cpu")
        self.batch_size = batch_size
        try:
            self._tokenizer: Any = AutoTokenizer.from_pretrained(model)
            self._model: Any = AutoModel.from_pretrained(model).to(self.device).eval()
        except (OSError, ValueError) as e:
            raise AdapterError(_NAME, f"cannot load {model}: {e}") from e
        # RoBERTa keeps two position slots for padding, so 1026 positions take 1024 tokens.
        positions = int(self._model.config.max_position_embeddings) - 2
        self._max_tokens = positions - _SPECIALS
        self._prefix = [
            self._tokenizer.cls_token_id,
            self._tokenizer.convert_tokens_to_ids("<encoder-only>"),
            self._tokenizer.sep_token_id,
        ]
        self._suffix = [self._tokenizer.sep_token_id]
        self._pad = int(self._tokenizer.pad_token_id)

    @property
    def name(self) -> str:
        return self._name

    @property
    def max_tokens(self) -> int:
        return self._max_tokens

    @property
    def dim(self) -> int:
        return int(self._model.config.hidden_size)

    def _ids(self, text: str) -> list[int]:
        # verbose=False: a long text is expected here; the stage splits it before embedding.
        ids: list[int] = self._tokenizer.encode(text, add_special_tokens=False, verbose=False)
        return ids

    def count_tokens(self, text: str) -> int:
        return len(self._ids(text))

    def embed(self, texts: Sequence[str]) -> Vector:
        ids = [self._ids(t) for t in texts]
        for i, seq in enumerate(ids):
            if len(seq) > self._max_tokens:
                raise AdapterError(
                    _NAME, f"text {i} has {len(seq)} tokens, over {self._max_tokens}; split it"
                )
        out = np.zeros((len(ids), self.dim), np.float32)
        # Batches of similar length waste less padding.
        order = sorted(range(len(ids)), key=lambda i: len(ids[i]))
        for b in range(0, len(order), self.batch_size):
            batch = order[b : b + self.batch_size]
            out[batch] = self._forward([self._prefix + ids[i] + self._suffix for i in batch])
        return out

    def _forward(self, seqs: list[list[int]]) -> Vector:
        torch = self._torch
        width = max(len(s) for s in seqs)
        padded = [s + [self._pad] * (width - len(s)) for s in seqs]
        input_ids = torch.tensor(padded, device=self.device)
        mask = input_ids.ne(self._pad)
        try:
            with torch.inference_mode():
                states = self._model(input_ids=input_ids, attention_mask=mask).last_hidden_state
                m = mask.unsqueeze(-1).to(states.dtype)
                pooled = (states * m).sum(1) / m.sum(1)
        except RuntimeError as e:  # CUDA out of memory, among others
            raise AdapterError(_NAME, f"forward pass failed: {e}") from e
        result: Vector = pooled.float().cpu().numpy()
        return result

    def _token_states(self, ids: list[int]) -> Vector:
        """The last-layer state of each of `ids`, encoded with the encoder-only specials."""
        torch = self._torch
        input_ids = torch.tensor([self._prefix + ids + self._suffix], device=self.device)
        try:
            with torch.inference_mode():
                states = self._model(input_ids=input_ids).last_hidden_state[0]
        except RuntimeError as e:
            raise AdapterError(_NAME, f"forward pass failed: {e}") from e
        result: Vector = states[len(self._prefix) : -len(self._suffix)].float().cpu().numpy()
        return result

    def embed_nodes(self, text: str, spans: Sequence[tuple[int, int]]) -> Vector:
        """One raw vector per character span of `text`: the mean state of its tokens (D9).

        A token belongs to the span its first character falls in; whitespace-only tokens are
        left out. A span with no token gets a zero vector. A text longer than `max_tokens`
        is run in consecutive windows, each cut where a span starts when one fits, so only
        a statement longer than a window is pooled across two passes; tokens near a cut see
        no context past it.
        """
        out = np.zeros((len(spans), self.dim), np.float32)
        if not spans:
            return out
        enc = self._tokenizer(
            text, add_special_tokens=False, return_offsets_mapping=True, verbose=False
        )
        ids: list[int] = enc["input_ids"]
        offsets: list[tuple[int, int]] = enc["offset_mapping"]
        if not ids:
            return out
        starts = np.array([a for a, _ in offsets])
        states = np.zeros((len(ids), self.dim), np.float32)
        for lo, hi in self._windows(starts, spans):
            states[lo:hi] = self._token_states(ids[lo:hi])
        content = np.array([bool(text[a:b].strip()) for a, b in offsets])
        for k, (a, b) in enumerate(spans):
            inside = content & (starts >= a) & (starts < b)
            if inside.any():
                out[k] = states[inside].mean(axis=0)
        return out

    def _windows(
        self, starts: npt.NDArray[np.int64], spans: Sequence[tuple[int, int]]
    ) -> list[tuple[int, int]]:
        """Token index ranges `[lo, hi)` of at most `max_tokens`, covering every token."""
        n = len(starts)
        # The first token of each span: a window may start there.
        cuts = sorted({int(np.searchsorted(starts, a)) for a, _ in spans} - {0, n})
        windows: list[tuple[int, int]] = []
        lo = 0
        while lo < n:
            hi = min(n, lo + self._max_tokens)
            if hi < n:
                fits = [c for c in cuts if lo < c <= hi]
                hi = fits[-1] if fits else hi
            windows.append((lo, hi))
            lo = hi
        return windows
