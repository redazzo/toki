"""The `Embedder` port over Voyage AI's embedding API (`voyage-code-3`), for E4 (D8).

Cleared for public target code only (ADR-0005): this is the one module that sends code to
Voyage. The key comes from `VOYAGE_API_KEY`. Texts are sent as documents (`input_type`), with
truncation off, so an over-long text is an error rather than silently cut; stage 3 splits
long units first, by `count_tokens`.

Tokens are counted with Voyage's published tokenizer (`MongoDB/voyage-code-3` on Hugging
Face, at a pinned revision), which needs transformers from the optional `models` group (D3)
and is loaded on first use. `embed_nodes` is not available: the API returns no token states,
so alignment cannot run on this embedder (ADR-0005).
"""

import json
import os
import time
import urllib.error
import urllib.request
from collections.abc import Callable, Sequence
from typing import Any

import numpy as np

from yotadiff.model import AdapterError, Vector

_NAME = "voyage_embedder"
URL = "https://api.voyageai.com/v1/embeddings"
KEY_VAR = "VOYAGE_API_KEY"
TOKENIZER = "MongoDB/voyage-code-3"
TOKENIZER_REVISION = "fc45be56eee91614eb32585585acf252197b53a1"
MAX_TOKENS = 32000  # voyage-code-3's context length
# Per request: voyage-code-3 takes up to 1000 texts and 120k tokens; kept well inside both.
BATCH_TEXTS = 128
BATCH_TOKENS = 100_000
DIM = 1024  # the default output dimension
RETRIES = 3  # for rate limits (429) and server errors (5xx); backoff 2 s, 4 s, 8 s
TIMEOUT_S = 120.0

# Sends one request body and returns the response body; a test passes a fake.
Post = Callable[[bytes, dict[str, str]], bytes]


def _post(body: bytes, headers: dict[str, str]) -> bytes:
    request = urllib.request.Request(URL, body, headers, method="POST")
    with urllib.request.urlopen(request, timeout=TIMEOUT_S) as response:
        data: bytes = response.read()
        return data


class VoyageEmbedder:
    """voyage-code-3 over HTTPS. Raises `AdapterError` without a key."""

    def __init__(self, model: str = "voyage-code-3", post: Post = _post) -> None:
        key = os.environ.get(KEY_VAR)
        if not key:
            raise AdapterError(_NAME, f"{KEY_VAR} is not set")
        self._name = model
        self._post = post
        self._headers = {"Authorization": f"Bearer {key}", "Content-Type": "application/json"}
        self._tokenizer: Any = None

    @property
    def name(self) -> str:
        return self._name

    @property
    def max_tokens(self) -> int:
        return MAX_TOKENS

    def count_tokens(self, text: str) -> int:
        if self._tokenizer is None:
            try:
                from transformers import AutoTokenizer
            except ImportError as e:
                raise AdapterError(
                    _NAME, f"{e.name} is not installed; run `uv sync --group models`"
                ) from e
            try:
                self._tokenizer = AutoTokenizer.from_pretrained(
                    TOKENIZER, revision=TOKENIZER_REVISION
                )
            except (OSError, ValueError) as e:
                raise AdapterError(_NAME, f"cannot load the tokenizer {TOKENIZER}: {e}") from e
        return len(self._tokenizer.encode(text, add_special_tokens=False, verbose=False))

    def embed(self, texts: Sequence[str]) -> Vector:
        out = np.zeros((len(texts), DIM), np.float32)
        batch: list[int] = []
        tokens = 0
        for i, text in enumerate(texts):
            n = self.count_tokens(text)
            if n > MAX_TOKENS:
                raise AdapterError(_NAME, f"text {i} has {n} tokens, over {MAX_TOKENS}; split it")
            if batch and (len(batch) == BATCH_TEXTS or tokens + n > BATCH_TOKENS):
                out[batch] = self._request([texts[j] for j in batch])
                batch, tokens = [], 0
            batch.append(i)
            tokens += n
        if batch:
            out[batch] = self._request([texts[j] for j in batch])
        return out

    def _request(self, texts: list[str]) -> Vector:
        body = json.dumps(
            {"input": texts, "model": self._name, "input_type": "document", "truncation": False}
        ).encode("utf-8")
        for attempt in range(RETRIES + 1):
            try:
                raw = self._post(body, self._headers)
                break
            except urllib.error.HTTPError as e:
                if attempt < RETRIES and (e.code == 429 or e.code >= 500):
                    time.sleep(2 ** (attempt + 1))
                    continue
                detail = e.read().decode("utf-8", "replace")[:500]
                raise AdapterError(_NAME, f"HTTP {e.code}: {detail}") from e
            except (urllib.error.URLError, TimeoutError) as e:
                raise AdapterError(_NAME, f"request failed: {e}") from e
        try:
            doc = json.loads(raw)
            rows = sorted(doc["data"], key=lambda r: r["index"])
            vectors = np.array([r["embedding"] for r in rows], np.float32)
        except (ValueError, KeyError, TypeError) as e:
            raise AdapterError(_NAME, f"unexpected response: {e}") from e
        if vectors.shape != (len(texts), DIM):
            shape = vectors.shape
            raise AdapterError(_NAME, f"expected {len(texts)} vectors of {DIM}, got {shape}")
        return vectors

    def embed_nodes(self, text: str, spans: Sequence[tuple[int, int]]) -> Vector:
        raise AdapterError(_NAME, "the Voyage API gives no token states; turn alignment off")
