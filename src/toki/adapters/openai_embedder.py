"""The `Embedder` port over any hosted embedding API with OpenAI's `/embeddings` request shape
(ADR-0046, decision 1): OpenRouter, OpenAI, or a local server such as Ollama.

The one module in the package that sends code to an embedding service, and only to the
service the config names (`embedding_url`, `embedding_model`, `embedding_key_env`), which
the commands name before any code is sent, as `address_of` gives it (ADR-0034, decision 4).
It knows no service by name: no address, key variable or request field is built in. An
`http://` address with a key is refused unless its host is this machine (loopback), and no
redirect is followed, so a key goes only, and never in clear, to the address the config
names. Texts are sent with no `input_type`, so the service adds no retrieval prompt, and
`Config` refuses `embedding_instruction` with a hosted model: no instruction is built for it.

A model's tokens are counted as UTF-8 bytes, a safe upper bound for the byte-level tokenizers
embedding models use, under the limit `embedding_max_tokens` sets, else the model's context
in `KNOWN_CONTEXTS` (ADR-0046, decision 3); a model in neither is refused rather than
guessed, as a guess too long would be truncated in silence. Stage 3 splits longer units
first. `embed_nodes` is not available: an API returns no token states, so alignment cannot
run here.
"""

import contextlib
import http.client
import ipaddress
import json
import os
import time
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable, Sequence
from dataclasses import dataclass, replace
from email.message import Message
from typing import IO

import numpy as np

from toki.adapters.hf_embedder import too_long
from toki.model import (
    AdapterError,
    Config,
    Vector,
    count,
    words_of,
)

_NAME = "openai_embedder"
# The suggested token limits (ADR-0046, decision 3): the contexts of the models of the
# configuration reference's preferred list, as OpenRouter lists them (2026-12-19), by the
# model's name after its last `/` (`qwen/qwen3-embedding-8b` and `qwen3-embedding-8b` alike).
# Counted against UTF-8 bytes, which are never fewer than a byte-level tokenizer's tokens.
KNOWN_CONTEXTS = {
    "codestral-embed-2505": 8_192,
    "qwen3-embedding-8b": 40_960,
    "text-embedding-3-large": 8_191,
}
# Per request, unless the config sets them: well inside OpenAI's (2048 texts, 300k tokens).
# The token batch grows to the limit when the limit is larger.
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
    holding the bearer key, empty for a server that takes none. `label` starts the identity:
    the URL's host. `max_tokens` is the most tokens one text may have, counted as UTF-8
    bytes, and `limit_from` says where it came from; `batch_texts` and `batch_tokens` bound
    one request. `extra` is added to every request body; no config sets it (an experiment
    does, to pin a host)."""

    url: str
    key_env: str
    label: str
    max_tokens: int
    extra: tuple[tuple[str, object], ...] = ()
    limit_from: str = "embedding_max_tokens"
    batch_texts: int = BATCH_TEXTS
    batch_tokens: int = BATCH_TOKENS


# Sends one request body to a URL and returns the response body; a test passes a fake.
Post = Callable[[str, bytes, dict[str, str]], bytes]


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    """Follows no redirect: urllib would resend the body, and the `Authorization` header, to
    any host a reply names. The 3xx reply is raised as an `HTTPError` instead."""

    def redirect_request(
        self,
        req: urllib.request.Request,
        fp: IO[bytes],
        code: int,
        msg: str,
        headers: Message,
        newurl: str,
    ) -> urllib.request.Request | None:
        return None


_OPENER = urllib.request.build_opener(_NoRedirect)


def _post(url: str, body: bytes, headers: dict[str, str]) -> bytes:
    request = urllib.request.Request(url, body, headers, method="POST")
    with _OPENER.open(request, timeout=TIMEOUT_S) as response:
        data: bytes = response.read()
        return data


def service_for(config: Config) -> Service:
    """The service `config` names: `embedding_url` with `embedding_key_env`, under the limits
    `_limited` gives. Raises `AdapterError` for a config that names no hosted API, an address
    with no host or a bad port, an `http://` address with a key to a host that is not this
    machine, and limits `_limited` refuses."""
    return _limited(_unlimited(config), config)


def address_of(config: Config) -> tuple[str, str, str]:
    """The address `config`'s hosted service is called at, its host (as `toki status` and a
    run name it) and its key variable, as a run names them (ADR-0034, decision 4),
    whatever its limits. Raises `AdapterError` as `service_for` does for the address."""
    service = _unlimited(config)
    return service.url, _host(_split(service.url)), service.key_env


def _unlimited(config: Config) -> Service:
    """The service `config` names (`service_for`), before its limits are set."""
    if not config.hosted_embedder:
        raise AdapterError(_NAME, f"{config.embedding_model!r} is not a hosted embedding model")
    parts = _split(config.embedding_url)
    if parts.scheme.lower() == "http" and config.embedding_key_env and not _loopback(parts):
        raise AdapterError(
            _NAME,
            f"embedding_url would send {config.embedding_key_env} in clear text to"
            f" {_host(parts)}: use https://, or http:// only for a server on this machine",
        )
    return Service(config.embedding_url, config.embedding_key_env, _host(parts), 0)


def _limited(service: Service, config: Config) -> Service:
    """`service` under `config`'s limits (ADR-0046, decision 3): `embedding_max_tokens`, else
    `KNOWN_CONTEXTS`' entry for the model, else raises `AdapterError` saying to set it. The
    batch sizes are the config's, else the defaults, the token batch never under the limit; a
    set one under it raises `AdapterError`, as a text at the limit could not be sent."""
    if config.embedding_max_tokens:
        limit, source = config.embedding_max_tokens, "embedding_max_tokens"
    elif known := KNOWN_CONTEXTS.get(config.embedding_model.rsplit("/", 1)[-1]):
        limit, source = known, "toki's table of known models' contexts"
    else:
        raise AdapterError(
            _NAME,
            f"toki does not know how long a text {config.embedding_model} takes: set"
            " embedding_max_tokens in the config to its limit in tokens, as the service's"
            " documentation gives it",
        )
    tokens = config.embedding_batch_tokens or max(BATCH_TOKENS, limit)
    if tokens < limit:
        raise AdapterError(
            _NAME,
            f"embedding_batch_tokens {tokens} is under the token limit {limit}, so a long"
            " text could not be sent: raise it, or lower embedding_max_tokens",
        )
    texts = config.embedding_batch_texts or BATCH_TEXTS
    return replace(
        service,
        max_tokens=limit,
        limit_from=source,
        batch_texts=texts,
        batch_tokens=tokens,
    )


def _split(url: str) -> urllib.parse.SplitResult:
    """`url`'s parts. Raises `AdapterError` for an address with no host or a bad port."""
    try:
        parts = urllib.parse.urlsplit(url)
        parts.port  # noqa: B018 -- raises ValueError for a port that is not a number in range
    except ValueError as e:
        raise AdapterError(
            _NAME,
            f"embedding_url is not a valid address ({words_of(e)}): give the service's full"
            " address, such as https://api.example.com/v1/embeddings",
        ) from e
    if not parts.hostname:
        raise AdapterError(_NAME, "embedding_url names no host: give the service's full address")
    return parts


def _host(parts: urllib.parse.SplitResult) -> str:
    """The address's host and port, without any user or password it carries."""
    return f"{parts.hostname}:{parts.port}" if parts.port else str(parts.hostname)


def _loopback(parts: urllib.parse.SplitResult) -> bool:
    """Whether the address's host is this machine: `localhost` or a loopback IP address."""
    if parts.hostname == "localhost":
        return True
    try:
        return ipaddress.ip_address(parts.hostname or "").is_loopback
    except ValueError:
        return False


def identity_of(model: str, service: Service) -> str:
    """The `identity` an `OpenAICompatibleEmbedder(model, service)` has, with no key and no
    request (ADR-0040, decision 7): the service's label, the model and its token limit, as a
    limit that changes which texts are split changes the vectors
    (`openrouter.ai:qwen/qwen3-embedding-8b/max40960`; ADR-0046, decision 2). The batch sizes
    change no vector, so they are not in it. An API pins no revision: a model a service
    changes under one name is not noticed."""
    return f"{service.label}:{model}/max{service.max_tokens}"


def api_key(service: Service) -> str | None:
    """The key from `service.key_env`, without the whitespace around it; None for a service
    that takes none. Raises `AdapterError` saying how to set it when the variable is unset or
    empty, or holds a character a key cannot have (the message never quotes the value)."""
    if not service.key_env:
        return None
    key = os.environ.get(service.key_env, "").strip()
    host = _host(_split(service.url))
    if not key:
        raise AdapterError(_NAME, f"{service.key_env} is not set: set it to your key for {host}")
    if not all("!" <= c <= "~" for c in key):
        raise AdapterError(
            _NAME,
            f"{service.key_env} holds a space, a control character or a non-ASCII character"
            f" inside the key: set it to your key for {host} alone",
        )
    return key


def _http_step(code: int, key_env: str, host: str) -> str:
    """What to do about HTTP status `code` from `host`, after any retries."""
    if code in (401, 403):
        if not key_env:
            return "it wants a key: set embedding_key_env to the variable that holds it"
        return f"check that {key_env} holds a valid key for {host}"
    if code == 404:
        return "check embedding_url, the service's embeddings address, and embedding_model"
    if code == 429:
        return "the service limits how often it is asked: wait a while, then run it again"
    if code >= 500:
        return "the service is failing: run it again later"
    return "check embedding_model and embedding_url in the config"


def _timed_out(error: BaseException) -> bool:
    """Whether `error`, or the reason it wraps (`URLError.reason`), is a timeout."""
    return isinstance(error, TimeoutError) or isinstance(
        getattr(error, "reason", None), TimeoutError
    )


def _network_words(error: BaseException) -> str:
    """What went wrong on the way to a service, in words: a timeout, the system's words for
    a failure to connect (`Temporary failure in name resolution`), or the connection's end."""
    reason = getattr(error, "reason", error)
    if _timed_out(error):
        return f"no answer within {TIMEOUT_S:.0f} seconds"
    if isinstance(error, http.client.IncompleteRead):  # its text is its own repr
        return "the connection closed before the whole answer came"
    if isinstance(reason, BaseException):
        return words_of(reason) if str(reason) else "the connection failed"
    return str(reason) or "the connection failed"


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
        self._host = _host(_split(service.url))
        self._headers = {"Content-Type": "application/json"}
        if key is not None:
            self._headers["Authorization"] = f"Bearer {key}"
        self._dim: int | None = None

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
        return len(text.encode("utf-8"))

    def embed(self, texts: Sequence[str]) -> Vector:
        limit = self.max_tokens
        parts: list[Vector] = []
        batch: list[str] = []
        tokens = 0
        for text in texts:
            n = self.count_tokens(text)
            if n > limit:
                raise AdapterError(_NAME, too_long(n, limit))
            full = len(batch) == self._service.batch_texts
            if batch and (full or tokens + n > self._service.batch_tokens):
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
                said = f"the service at {self._host} answered HTTP {e.code}"
                if 300 <= e.code < 400:
                    to = e.headers.get("Location") if e.headers else None
                    raise AdapterError(
                        _NAME,
                        f"{said}, a redirect to {to}; toki follows no redirect: set"
                        " embedding_url to the service's own address",
                    ) from e
                answer = " ".join(e.read().decode("utf-8", "replace").split())[:500]
                step = _http_step(e.code, self._service.key_env, self._host)
                raise AdapterError(_NAME, f"{said}{': ' + answer if answer else ''}; {step}") from e
            # OSError covers URLError, timeouts and dropped connections; HTTPException covers
            # what `getresponse()` and `read()` raise unwrapped (RemoteDisconnected,
            # IncompleteRead).
            except (OSError, http.client.HTTPException) as e:
                if attempt < RETRIES and not _timed_out(e):
                    time.sleep(_wait(attempt, None))
                    continue
                raise AdapterError(
                    _NAME,
                    f"cannot reach the service at {self._host}: {_network_words(e)}; check the"
                    " network connection and embedding_url, then run it again",
                ) from e
        try:
            reply = json.loads(raw)
            if isinstance(reply, dict) and (error := reply.get("error")):
                text = error.get("message", error) if isinstance(error, dict) else error
                raise AdapterError(
                    _NAME,
                    f"the service at {self._host} answered with an error: {text!s:.500}; check"
                    " embedding_model and embedding_url in the config, and your account with"
                    " the service",
                )
            rows = sorted(reply["data"], key=lambda r: r["index"])
            vectors = np.array([r["embedding"] for r in rows], np.float32)
        except (ValueError, KeyError, TypeError) as e:
            raise AdapterError(
                _NAME,
                f"the service at {self._host} gave an answer that is not a list of embeddings;"
                " check that embedding_url is the service's embeddings address, such as"
                " https://api.example.com/v1/embeddings",
            ) from e
        # The width is the first response's; later ones must match.
        dim = self._dim or (vectors.shape[1] if vectors.ndim == 2 else 0)
        if dim == 0 or vectors.shape != (len(texts), dim):
            if not vectors.size:
                got = "no vectors"
            elif vectors.ndim == 2:
                rows, width = vectors.shape
                got = f"{count(rows, 'vector')} of {count(width, 'number')}"
            else:
                got = "numbers that are not a list of vectors"
            wanted = count(len(texts), "vector")
            if dim:
                wanted += f" of {count(dim, 'number')}"
            raise AdapterError(
                _NAME,
                f"the service at {self._host} gave {got} for {count(len(texts), 'text')},"
                f" where toki expected {wanted}; check that embedding_model names an embedding"
                " model, then run it again",
            )
        self._dim = dim
        return vectors

    def embed_nodes(self, text: str, spans: Sequence[tuple[int, int]]) -> Vector:
        raise AdapterError(
            _NAME,
            "a hosted embedding model gives no vectors for single statements, which alignment"
            " needs: set alignment_enabled = false in the config",
        )
