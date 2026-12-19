"""The hosted embedder adapter (ADR-0030), Voyage and any OpenAI-compatible API, with the HTTP
call faked."""

import http.client
import io
import json
import urllib.error
from dataclasses import replace

import numpy as np
import pytest

from toki import pipeline
from toki.adapters import openai_embedder
from toki.adapters.openai_embedder import VOYAGE, OpenAICompatibleEmbedder, Service
from toki.model import AdapterError, Config, ConfigError
from toki.ports import Embedder

DIM = VOYAGE.dim or 0


class FakeApi:
    """Answers each request with one vector per text (`[index of the text, 0, …]`), after
    failing with what `fail` lists: an HTTP code, or an exception to raise."""

    def __init__(
        self,
        fail: tuple[int | Exception, ...] = (),
        retry_after: str | None = None,
        dim: int = DIM,
    ):
        self.fail = list(fail)
        self.retry_after = retry_after
        self.dim = dim
        self.bodies: list[dict[str, object]] = []
        self.calls: list[tuple[str, dict[str, str]]] = []

    def __call__(self, url: str, body: bytes, headers: dict[str, str]) -> bytes:
        self.calls.append((url, headers))
        if self.fail:
            code = self.fail.pop(0)
            if isinstance(code, Exception):
                raise code
            hdrs = {} if self.retry_after is None else {"Retry-After": self.retry_after}
            raise urllib.error.HTTPError("u", code, "x", hdrs, io.BytesIO(b"slow down"))  # type: ignore[arg-type]
        doc = json.loads(body)
        self.bodies.append(doc)
        texts = doc["input"]
        data = [{"index": i, "embedding": [float(t.count("x"))] + [0.0] * (self.dim - 1)}
                for i, t in enumerate(texts)]  # fmt: skip
        return json.dumps({"data": data[::-1], "usage": {"total_tokens": len(texts)}}).encode()


@pytest.fixture
def key(monkeypatch: pytest.MonkeyPatch) -> list[float]:
    """Sets the key; the sleeps are recorded, not slept."""
    monkeypatch.setenv("VOYAGE_API_KEY", "k")
    sleeps: list[float] = []
    monkeypatch.setattr(openai_embedder.time, "sleep", sleeps.append)
    return sleeps


def embedder(api: FakeApi) -> OpenAICompatibleEmbedder:
    e = OpenAICompatibleEmbedder("voyage-code-3", VOYAGE, post=api)
    e.count_tokens = len  # type: ignore[method-assign]
    return e


def test_it_needs_a_key(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("VOYAGE_API_KEY", raising=False)
    with pytest.raises(AdapterError, match="VOYAGE_API_KEY"):
        OpenAICompatibleEmbedder("voyage-code-3", VOYAGE)
    with pytest.raises(AdapterError, match="VOYAGE_API_KEY"):
        pipeline.make_embedder(Config("v", embedding_model="voyage-code-3"))


def test_its_identity_names_the_model(key: list[float]) -> None:
    voyage = OpenAICompatibleEmbedder("voyage-code-3", VOYAGE)
    assert voyage.identity != OpenAICompatibleEmbedder("voyage-4", VOYAGE).identity
    # A2: Voyage's identity is what it was, so its existing indexes are reused.
    assert voyage.identity == "voyage:voyage-code-3/1024"


def test_its_identity_needs_no_key(monkeypatch: pytest.MonkeyPatch) -> None:
    """ADR-0022, decision 4: a sweep finds its build by key without a key or a request."""
    monkeypatch.setenv("VOYAGE_API_KEY", "k")
    identity = OpenAICompatibleEmbedder("voyage-code-3", VOYAGE).identity
    monkeypatch.delenv("VOYAGE_API_KEY")
    assert pipeline.embedder_identity(Config("v", embedding_model="voyage-code-3")) == identity


@pytest.mark.usefixtures("key")
def test_it_embeds_documents_in_order_and_batches_by_tokens(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(openai_embedder, "BATCH_TOKENS", 5)
    api = FakeApi()
    e = embedder(api)
    assert isinstance(e, Embedder)

    v = e.embed(["x", "xx", "xxx", "xxxx"])

    assert v.shape == (4, DIM) and v.dtype == np.float32
    assert list(v[:, 0]) == [1.0, 2.0, 3.0, 4.0]  # rows back in input order
    assert [b["input"] for b in api.bodies] == [["x", "xx"], ["xxx"], ["xxxx"]]
    # No input_type: Voyage adds no retrieval prompt, like the local models.
    assert "input_type" not in api.bodies[0] and api.bodies[0]["truncation"] is False
    assert {url for url, _ in api.calls} == {VOYAGE.url}
    assert all(h["Authorization"] == "Bearer k" for _, h in api.calls)


def test_it_retries_rate_limits_but_not_client_errors(key: list[float]) -> None:
    api = FakeApi(fail=(429, 503))
    assert embedder(api).embed(["x"]).shape == (1, DIM)
    assert key == [2.0, 4.0]
    with pytest.raises(AdapterError, match="HTTP 400: slow down"):
        embedder(FakeApi(fail=(400,))).embed(["x"])


def test_a_rate_limit_waits_as_long_as_the_server_asks_up_to_a_minute(key: list[float]) -> None:
    embedder(FakeApi(fail=(429,), retry_after="30")).embed(["x"])
    embedder(FakeApi(fail=(429,), retry_after="600")).embed(["x"])
    embedder(FakeApi(fail=(429,), retry_after="Wed, 21 Oct 2026 07:28:00 GMT")).embed(["x"])
    assert key == [30.0, 60.0, 2.0]


def test_dropped_connections_are_retried_then_typed(key: list[float]) -> None:
    dropped = (
        http.client.RemoteDisconnected("closed"),
        http.client.IncompleteRead(b""),
        ConnectionResetError(),
        urllib.error.URLError("no route"),
    )
    assert embedder(FakeApi(fail=dropped)).embed(["x"]).shape == (1, DIM)
    assert key == [2.0, 4.0, 8.0, 16.0]
    with pytest.raises(AdapterError, match="RemoteDisconnected"):
        embedder(FakeApi(fail=(http.client.RemoteDisconnected("closed"),) * 6)).embed(["x"])


@pytest.mark.parametrize("timeout", [TimeoutError(), urllib.error.URLError(TimeoutError())])
def test_a_timeout_is_typed_and_not_retried(key: list[float], timeout: Exception) -> None:
    with pytest.raises(AdapterError, match="request failed"):
        embedder(FakeApi(fail=(timeout,))).embed(["x"])
    assert key == []


@pytest.mark.usefixtures("key")
@pytest.mark.parametrize(
    "reply",
    [b"not json", b'{"data": [{"index": 0}]}', b'{"data": [{"index": 0, "embedding": [1.0]}]}'],
)
def test_a_malformed_response_is_an_adapter_error(reply: bytes) -> None:
    e = OpenAICompatibleEmbedder("voyage-code-3", VOYAGE, post=lambda url, body, headers: reply)
    e.count_tokens = len  # type: ignore[method-assign]
    with pytest.raises(AdapterError, match=r"unexpected response|expected 1 vectors"):
        e.embed(["x"])


def test_a_config_refuses_voyage_with_alignment_on() -> None:
    with pytest.raises(ConfigError, match="alignment off"):
        Config("v", embedding_model="voyage-code-3", alignment_enabled=True)


@pytest.mark.usefixtures("key")
def test_an_over_long_text_and_node_vectors_are_errors(monkeypatch: pytest.MonkeyPatch) -> None:
    e = OpenAICompatibleEmbedder("voyage-code-3", Service("https://h/e", "VOYAGE_API_KEY", "h", 3))
    e.count_tokens = len  # type: ignore[method-assign]
    with pytest.raises(AdapterError, match="split"):
        e.embed(["xxxx"])
    with pytest.raises(AdapterError, match="alignment off"):
        e.embed_nodes("x", [(0, 1)])


OPENROUTER = Config(
    "o",
    embedding_model="qwen/qwen3-embedding-8b",
    embedding_url="https://openrouter.ai/api/v1/embeddings",
    embedding_key_env="OPENROUTER_API_KEY",
)


def openrouter(api: FakeApi) -> OpenAICompatibleEmbedder:
    service = openai_embedder.service_for(OPENROUTER)
    return OpenAICompatibleEmbedder(OPENROUTER.embedding_model, service, post=api)


def test_a_configured_service_gets_its_url_model_and_key(monkeypatch: pytest.MonkeyPatch) -> None:
    """A3: each request goes to `embedding_url`, with the model and the key the config names;
    the width comes from the response, and tokens are counted as UTF-8 bytes."""
    monkeypatch.setenv("OPENROUTER_API_KEY", "k")
    api = FakeApi(dim=3)
    e = openrouter(api)

    v = e.embed(["x", "xé"])

    assert v.shape == (2, 3) and list(v[:, 0]) == [1.0, 1.0]
    assert api.calls == [
        (
            "https://openrouter.ai/api/v1/embeddings",
            {"Content-Type": "application/json", "Authorization": "Bearer k"},
        )
    ]
    assert api.bodies == [{"input": ["x", "xé"], "model": "qwen/qwen3-embedding-8b"}]
    assert e.count_tokens("xé") == 3 and e.max_tokens == openai_embedder.MAX_TOKENS


def test_a_service_with_no_key_variable_gets_no_key(monkeypatch: pytest.MonkeyPatch) -> None:
    config = Config(
        "l", embedding_model="nomic", embedding_url="http://localhost:11434/v1/embeddings"
    )
    api = FakeApi(dim=2)
    service = openai_embedder.service_for(config)
    OpenAICompatibleEmbedder("nomic", service, post=api).embed(["x"])
    assert "Authorization" not in api.calls[0][1]
    assert pipeline.embedder_identity(config) == "localhost:11434:nomic"


def test_voyage_by_its_address_is_voyage() -> None:
    """Voyage's own address gets `VOYAGE`, as `voyage-code-3` with no address does, so the
    identity and the builds keyed on it are the same; a local model names no service."""
    by_name = Config("v", embedding_model="voyage-code-3")
    by_url = replace(by_name, embedding_url=VOYAGE.url)
    assert openai_embedder.service_for(by_url) == openai_embedder.service_for(by_name) == VOYAGE
    assert pipeline.embedder_identity(by_url) == "voyage:voyage-code-3/1024"
    secret = replace(by_name, embedding_url="https://u:p@h.example:8443/v1/embeddings")
    assert pipeline.embedder_identity(secret) == "h.example:8443:voyage-code-3"
    with pytest.raises(AdapterError, match="not a hosted"):
        openai_embedder.service_for(Config("l"))


def test_a_configured_service_has_an_identity_without_a_key_or_a_call(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A4: the identity names the host and the model, with no key and no request."""
    monkeypatch.setenv("OPENROUTER_API_KEY", "k")
    built = pipeline.make_embedder(OPENROUTER).identity
    monkeypatch.delenv("OPENROUTER_API_KEY")
    assert (
        pipeline.embedder_identity(OPENROUTER) == built == "openrouter.ai:qwen/qwen3-embedding-8b"
    )


def test_a_configured_service_refuses_what_it_cannot_do(monkeypatch: pytest.MonkeyPatch) -> None:
    """A5: no key, alignment, an instruction or a key variable with no address are refused,
    each naming the fix; `toki status` names the missing key."""
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    with pytest.raises(AdapterError, match="OPENROUTER_API_KEY is not set"):
        pipeline.make_embedder(OPENROUTER)
    downloaded, problem = pipeline.embedder_readiness(OPENROUTER)
    assert downloaded is None and problem is not None and "OPENROUTER_API_KEY" in problem
    with pytest.raises(ConfigError, match="turn alignment off"):
        replace(OPENROUTER, alignment_enabled=True)
    with pytest.raises(ConfigError, match="embedding_instruction is not built for a hosted"):
        replace(OPENROUTER, embedding_instruction="Find code that does the same.")
    with pytest.raises(ConfigError, match="embedding_url is empty"):
        Config("o", embedding_key_env="OPENROUTER_API_KEY")
    with pytest.raises(ConfigError, match="https://"):
        Config("o", embedding_url="openrouter.ai/api/v1/embeddings")


def test_a_configured_service_types_its_failures(monkeypatch: pytest.MonkeyPatch) -> None:
    """A6: an HTTP error past the retries, an error body, or a reply of the wrong shape or a
    changed width raises `AdapterError`, so the check fails open (N6)."""
    monkeypatch.setenv("OPENROUTER_API_KEY", "k")
    monkeypatch.setattr(openai_embedder.time, "sleep", lambda s: None)
    with pytest.raises(AdapterError, match="HTTP 503"):
        openrouter(FakeApi(fail=(503,) * 6)).embed(["x"])
    for reply in (b'{"error": {"message": "no such model"}}', b'{"data": []}'):
        e = OpenAICompatibleEmbedder(
            "m", openai_embedder.service_for(OPENROUTER), post=lambda u, b, h, r=reply: r
        )
        with pytest.raises(AdapterError, match=r"unexpected response|expected 1 vectors"):
            e.embed(["x"])
    api = FakeApi(dim=3)
    e = openrouter(api)
    e.embed(["x"])
    api.dim = 4
    with pytest.raises(AdapterError, match="expected 1 vectors of 3"):
        e.embed(["x"])


def test_a_config_file_sets_the_service() -> None:
    from toki.model import config_from_mapping, config_to_mapping

    assert config_from_mapping(config_to_mapping(OPENROUTER)) == OPENROUTER
