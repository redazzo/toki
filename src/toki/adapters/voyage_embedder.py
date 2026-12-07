"""The `Embedder` port over Voyage AI's embedding API (`voyage-code-3`), for E4 (D8).

Cleared for public target code only (ADR-0005): this is the one module that sends code to
Voyage. The key comes from `VOYAGE_API_KEY`. Texts are sent with no `input_type`, so Voyage
adds no retrieval prompt, and `Config` refuses `embedding_instruction` with this model: no
instruction is built for it. Truncation is off, so an over-long text is an error rather
than silently cut; stage 3 splits long units first, by `count_tokens`.

Tokens are counted with Voyage's published tokenizer (`MongoDB/voyage-code-3` on Hugging
Face, at a pinned revision) through transformers, loaded on first use. `embed_nodes` is
not available: the API returns no token states, so alignment cannot run on this embedder
(ADR-0005).
"""

import contextlib
import http.client
import json
import os
import time
import urllib.error
import urllib.request
from collections.abc import Callable, Sequence
from typing import Any

import numpy as np

from toki.adapters.hf_embedder import INSTALL_HINT
from toki.model import AdapterError, Vector

_NAME = "voyage_embedder"
URL = "https://api.voyageai.com/v1/embeddings"
KEY_VAR = "VOYAGE_API_KEY"
TOKENIZER = "MongoDB/voyage-code-3"
TOKENIZER_REVISION = "fc45be56eee91614eb32585585acf252197b53a1"
# voyage-code-3's context is 32000 tokens; a margin, in case the server counts a few more than
# the local tokenizer (truncation is off, so one token over fails the whole request).
MAX_TOKENS = 31_900
# Per request: voyage-code-3 takes up to 1000 texts and 120k tokens; kept well inside both.
BATCH_TEXTS = 128
BATCH_TOKENS = 100_000
DIM = 1024  # the default output dimension
# For rate limits (429), server errors (5xx) and dropped connections: backoff 2, 4, 8, 16 and
# 32 s (about a minute, as Voyage's limits are per minute), or the server's `Retry-After`.
# A timeout is not retried, so a hung API costs one `TIMEOUT_S`.
RETRIES = 5
MAX_WAIT_S = 60.0
# Per request. The pipeline checks its time budget between stages, not between requests, so
# one slow request can run a check past its budget before it fails open (N2).
TIMEOUT_S = 60.0

# Sends one request body and returns the response body; a test passes a fake.
Post = Callable[[bytes, dict[str, str]], bytes]


def _post(body: bytes, headers: dict[str, str]) -> bytes:
    request = urllib.request.Request(URL, body, headers, method="POST")
    with urllib.request.urlopen(request, timeout=TIMEOUT_S) as response:
        data: bytes = response.read()
        return data


def _wait(attempt: int, retry_after: str | None) -> float:
    """Seconds to wait before retry `attempt + 1`: the server's `Retry-After` when it gives
    one in seconds, else 2, 4, 8, ... s; never over `MAX_WAIT_S`."""
    wait = 2.0 ** (attempt + 1)
    if retry_after is not None:
        with contextlib.suppress(ValueError):  # an HTTP date: not worth parsing here
            wait = float(retry_after)
    return min(max(wait, 0.0), MAX_WAIT_S)


def identity_of(model: str) -> str:
    """The `identity` a `VoyageEmbedder(model)` has, with no key and no request (ADR-0022,
    decision 4). The API pins no revision: a model Voyage changes under one name is not
    noticed."""
    return f"voyage:{model}/{DIM}"


def voyage_key() -> str:
    """The Voyage AI key from `KEY_VAR`. Raises `AdapterError` saying how to set it when there
    is none."""
    key = os.environ.get(KEY_VAR)
    if not key:
        raise AdapterError(_NAME, f"{KEY_VAR} is not set: set it to your Voyage AI key")
    return key


class VoyageEmbedder:
    """voyage-code-3 over HTTPS. Raises `AdapterError` without a key."""

    def __init__(self, model: str = "voyage-code-3", post: Post = _post) -> None:
        key = voyage_key()
        self._name = model
        self._post = post
        self._headers = {"Authorization": f"Bearer {key}", "Content-Type": "application/json"}
        self._tokenizer: Any = None

    @property
    def name(self) -> str:
        return self._name

    @property
    def identity(self) -> str:
        return identity_of(self._name)

    @property
    def max_tokens(self) -> int:
        return MAX_TOKENS

    def count_tokens(self, text: str) -> int:
        if self._tokenizer is None:
            try:
                from transformers import AutoTokenizer
            except ImportError as e:
                raise AdapterError(_NAME, f"{e.name} is not installed; {INSTALL_HINT}") from e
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
        body = json.dumps({"input": texts, "model": self._name, "truncation": False}).encode(
            "utf-8"
        )
        for attempt in range(RETRIES + 1):
            try:
                raw = self._post(body, self._headers)
                break
            except urllib.error.HTTPError as e:
                if attempt < RETRIES and (e.code == 429 or e.code >= 500):
                    time.sleep(_wait(attempt, e.headers.get("Retry-After") if e.headers else None))
                    continue
                detail = e.read().decode("utf-8", "replace")[:500]
                raise AdapterError(_NAME, f"HTTP {e.code}: {detail}") from e
            # OSError covers URLError, timeouts and dropped connections; HTTPException covers
            # what `getresponse()` and `read()` raise unwrapped (RemoteDisconnected,
            # IncompleteRead).
            except (OSError, http.client.HTTPException) as e:
                timed_out = isinstance(e, TimeoutError) or isinstance(
                    getattr(e, "reason", None), TimeoutError
                )
                if attempt < RETRIES and not timed_out:
                    time.sleep(_wait(attempt, None))
                    continue
                raise AdapterError(_NAME, f"request failed: {e!r}") from e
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
