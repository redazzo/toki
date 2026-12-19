"""The `Embedder` port over any hosted embedding API with OpenAI's `/embeddings` request shape
(ADR-0030): OpenRouter, OpenAI, Voyage AI, or a local server such as Ollama.

The one module in the package that sends code to an embedding service, and only to the
service the config names (`embedding_url`, `embedding_model`, `embedding_key_env`). Voyage is
this adapter with Voyage's address and key variable (`VOYAGE`), chosen by
`embedding_model = "voyage-code-3"` with no address, or by Voyage's address. Texts are sent
with no `input_type`, so the service adds no retrieval prompt, and `Config` refuses
`embedding_instruction` with a hosted model: no instruction is built for it.

Voyage's truncation is off, so an over-long text is an error rather than silently cut, and
its tokens are counted with its published tokenizer (`MongoDB/voyage-code-3` on Hugging Face,
at a pinned revision) through transformers, loaded on first use. Any other service's tokens
are counted as UTF-8 bytes, a safe upper bound for the byte-level tokenizers embedding models
use, under a limit of `MAX_TOKENS` (8192, the shortest context among the code models of the
configuration reference's preferred list); stage 3 splits longer units first. `embed_nodes`
is not available: an API returns no token states, so alignment cannot run here.
"""

import contextlib
import http.client
import json
import os
import time
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable, Sequence
from dataclasses import dataclass, replace
from typing import Any

import numpy as np

from toki.adapters.hf_embedder import INSTALL_HINT
from toki.model import AdapterError, Config, Vector

_NAME = "openai_embedder"
# The token limit of a service other than Voyage, counted in UTF-8 bytes.
MAX_TOKENS = 8192
# Per request: well inside OpenAI's (2048 texts, 300k tokens) and Voyage's (1000, 120k).
BATCH_TEXTS = 128
BATCH_TOKENS = 100_000
# For rate limits (429), server errors (5xx) and dropped connections: backoff 2, 4, 8, 16 and
# 32 s (about a minute, as services' limits are per minute), or the server's `Retry-After`.
# A timeout is not retried, so a hung API costs one `TIMEOUT_S`.
RETRIES = 5
MAX_WAIT_S = 60.0
# Per request. The pipeline checks its time budget between stages, not between requests, so
# one slow request can run a check past its budget before it fails open (N2).
TIMEOUT_S = 60.0


@dataclass(frozen=True, slots=True)
class Service:
    """Where and how an embedding API is called. `key_env` names the environment variable
    holding the bearer key, empty for a server that takes none. `tokenizer` is a Hugging Face
    tokenizer and its revision, or None to count UTF-8 bytes. `dim` pins the vectors' width;
    None takes it from the first response. `label` starts the identity: the URL's host, or a
    fixed name. `extra` is added to every request body."""

    url: str
    key_env: str
    label: str
    max_tokens: int = MAX_TOKENS
    tokenizer: tuple[str, str] | None = None
    dim: int | None = None
    extra: tuple[tuple[str, object], ...] = ()


# voyage-code-3's context is 32000 tokens; a margin, in case the server counts a few more than
# the local tokenizer (truncation is off, so one token over fails the whole request). 1024 is
# its default output dimension.
VOYAGE = Service(
    url="https://api.voyageai.com/v1/embeddings",
    key_env="VOYAGE_API_KEY",
    label="voyage",
    max_tokens=31_900,
    tokenizer=("MongoDB/voyage-code-3", "fc45be56eee91614eb32585585acf252197b53a1"),
    dim=1024,
    extra=(("truncation", False),),
)

# Sends one request body to a URL and returns the response body; a test passes a fake.
Post = Callable[[str, bytes, dict[str, str]], bytes]


def _post(url: str, body: bytes, headers: dict[str, str]) -> bytes:
    request = urllib.request.Request(url, body, headers, method="POST")
    with urllib.request.urlopen(request, timeout=TIMEOUT_S) as response:
        data: bytes = response.read()
        return data


def service_for(config: Config) -> Service:
    """The service `config` names: `VOYAGE` for `voyage-code-3` with no `embedding_url`, or for
    Voyage's own address (its key variable `embedding_key_env` if set), else `embedding_url`
    with `embedding_key_env`. Raises `AdapterError` for a config that names no hosted API."""
    if not config.hosted_embedder:
        raise AdapterError(_NAME, f"{config.embedding_model!r} is not a hosted embedding model")
    if not config.embedding_url:
        return VOYAGE
    if config.embedding_url == VOYAGE.url:
        return replace(VOYAGE, key_env=config.embedding_key_env or VOYAGE.key_env)
    return Service(config.embedding_url, config.embedding_key_env, _host(config.embedding_url))


def _host(url: str) -> str:
    """The URL's host and port, without any user or password it carries."""
    parts = urllib.parse.urlsplit(url)
    return f"{parts.hostname}:{parts.port}" if parts.port else str(parts.hostname)


def identity_of(model: str, service: Service) -> str:
    """The `identity` an `OpenAICompatibleEmbedder(model, service)` has, with no key and no
    request (ADR-0022, decision 4): the service's label and the model, and Voyage's pinned
    width (`voyage:voyage-code-3/1024`). An API pins no revision: a model a service changes
    under one name is not noticed (ADR-0030, decision 3)."""
    width = "" if service.dim is None else f"/{service.dim}"
    return f"{service.label}:{model}{width}"


def api_key(service: Service) -> str | None:
    """The key from `service.key_env`, None for a service that takes none. Raises
    `AdapterError` saying how to set it when the variable is unset or empty."""
    if not service.key_env:
        return None
    key = os.environ.get(service.key_env)
    if not key:
        raise AdapterError(
            _NAME, f"{service.key_env} is not set: set it to your key for {_host(service.url)}"
        )
    return key


def _wait(attempt: int, retry_after: str | None) -> float:
    """Seconds to wait before retry `attempt + 1`: the server's `Retry-After` when it gives
    one in seconds, else 2, 4, 8, ... s; never over `MAX_WAIT_S`."""
    wait = 2.0 ** (attempt + 1)
    if retry_after is not None:
        with contextlib.suppress(ValueError):  # an HTTP date: not worth parsing here
            wait = float(retry_after)
    return min(max(wait, 0.0), MAX_WAIT_S)


class OpenAICompatibleEmbedder:
    """`model` at `service` over HTTP(S). Raises `AdapterError` without its key."""

    def __init__(self, model: str, service: Service, post: Post = _post) -> None:
        key = api_key(service)
        self._name = model
        self._service = service
        self._post = post
        self._headers = {"Content-Type": "application/json"}
        if key is not None:
            self._headers["Authorization"] = f"Bearer {key}"
        self._dim = service.dim
        self._tokenizer: Any = None

    @property
    def name(self) -> str:
        return self._name

    @property
    def identity(self) -> str:
        return identity_of(self._name, self._service)

    @property
    def max_tokens(self) -> int:
        return self._service.max_tokens

    def count_tokens(self, text: str) -> int:
        if self._service.tokenizer is None:
            return len(text.encode("utf-8"))
        if self._tokenizer is None:
            name, revision = self._service.tokenizer
            try:
                from transformers import AutoTokenizer
            except ImportError as e:
                raise AdapterError(_NAME, f"{e.name} is not installed; {INSTALL_HINT}") from e
            try:
                self._tokenizer = AutoTokenizer.from_pretrained(name, revision=revision)
            except (OSError, ValueError) as e:
                raise AdapterError(_NAME, f"cannot load the tokenizer {name}: {e}") from e
        return len(self._tokenizer.encode(text, add_special_tokens=False, verbose=False))

    def embed(self, texts: Sequence[str]) -> Vector:
        limit = self.max_tokens
        parts: list[Vector] = []
        batch: list[str] = []
        tokens = 0
        for i, text in enumerate(texts):
            n = self.count_tokens(text)
            if n > limit:
                raise AdapterError(_NAME, f"text {i} has {n} tokens, over {limit}; split it")
            if batch and (len(batch) == BATCH_TEXTS or tokens + n > BATCH_TOKENS):
                parts.append(self._request(batch))
                batch, tokens = [], 0
            batch.append(text)
            tokens += n
        if batch:
            parts.append(self._request(batch))
        if not parts:
            return np.zeros((0, self._dim or 0), np.float32)
        return np.concatenate(parts)

    def _request(self, texts: list[str]) -> Vector:
        doc = {"input": texts, "model": self._name, **dict(self._service.extra)}
        body = json.dumps(doc).encode("utf-8")
        for attempt in range(RETRIES + 1):
            try:
                raw = self._post(self._service.url, body, self._headers)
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
            reply = json.loads(raw)
            rows = sorted(reply["data"], key=lambda r: r["index"])
            vectors = np.array([r["embedding"] for r in rows], np.float32)
        except (ValueError, KeyError, TypeError) as e:
            raise AdapterError(_NAME, f"unexpected response: {e}") from e
        # The width is the service's pinned one, else the first response's; later ones must match.
        dim = self._dim or (vectors.shape[1] if vectors.ndim == 2 else 0)
        if dim == 0 or vectors.shape != (len(texts), dim):
            shape = vectors.shape
            raise AdapterError(_NAME, f"expected {len(texts)} vectors of {dim}, got {shape}")
        self._dim = dim
        return vectors

    def embed_nodes(self, text: str, spans: Sequence[tuple[int, int]]) -> Vector:
        raise AdapterError(_NAME, "an embedding API gives no token states; turn alignment off")
