"""The Voyage embedder adapter (ADR-0005), with the HTTP call faked."""

import http.client
import io
import json
import urllib.error

import numpy as np
import pytest

from toki import pipeline
from toki.adapters import voyage_embedder
from toki.adapters.voyage_embedder import DIM, VoyageEmbedder
from toki.model import AdapterError, Config
from toki.ports import Embedder


class FakeApi:
    """Answers each request with one vector per text (`[index of the text, 0, …]`), after
    failing with what `fail` lists: an HTTP code, or an exception to raise."""

    def __init__(self, fail: tuple[int | Exception, ...] = (), retry_after: str | None = None):
        self.fail = list(fail)
        self.retry_after = retry_after
        self.bodies: list[dict[str, object]] = []

    def __call__(self, body: bytes, headers: dict[str, str]) -> bytes:
        assert headers["Authorization"] == "Bearer k"
        if self.fail:
            code = self.fail.pop(0)
            if isinstance(code, Exception):
                raise code
            hdrs = {} if self.retry_after is None else {"Retry-After": self.retry_after}
            raise urllib.error.HTTPError("u", code, "x", hdrs, io.BytesIO(b"slow down"))  # type: ignore[arg-type]
        doc = json.loads(body)
        self.bodies.append(doc)
        texts = doc["input"]
        data = [{"index": i, "embedding": [float(t.count("x"))] + [0.0] * (DIM - 1)}
                for i, t in enumerate(texts)]  # fmt: skip
        return json.dumps({"data": data[::-1], "usage": {"total_tokens": len(texts)}}).encode()


@pytest.fixture
def key(monkeypatch: pytest.MonkeyPatch) -> list[float]:
    """Sets the key; the sleeps are recorded, not slept."""
    monkeypatch.setenv("VOYAGE_API_KEY", "k")
    sleeps: list[float] = []
    monkeypatch.setattr(voyage_embedder.time, "sleep", sleeps.append)
    return sleeps


def embedder(api: FakeApi) -> VoyageEmbedder:
    e = VoyageEmbedder(post=api)
    e.count_tokens = len  # type: ignore[method-assign]
    return e


def test_it_needs_a_key(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("VOYAGE_API_KEY", raising=False)
    with pytest.raises(AdapterError, match="VOYAGE_API_KEY"):
        VoyageEmbedder()
    with pytest.raises(AdapterError, match="VOYAGE_API_KEY"):
        pipeline.make_embedder(Config("v", embedding_model="voyage-code-3"))


def test_its_identity_names_the_model(key: list[float]) -> None:
    assert VoyageEmbedder().identity != VoyageEmbedder("voyage-4").identity


def test_its_identity_needs_no_key(monkeypatch: pytest.MonkeyPatch) -> None:
    """ADR-0022, decision 4: a sweep finds its build by key without a key or a request."""
    monkeypatch.setenv("VOYAGE_API_KEY", "k")
    identity = VoyageEmbedder().identity
    monkeypatch.delenv("VOYAGE_API_KEY")
    assert pipeline.embedder_identity(Config("v", embedding_model="voyage-code-3")) == identity


@pytest.mark.usefixtures("key")
def test_it_embeds_documents_in_order_and_batches_by_tokens(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(voyage_embedder, "BATCH_TOKENS", 5)
    api = FakeApi()
    e = embedder(api)
    assert isinstance(e, Embedder)

    v = e.embed(["x", "xx", "xxx", "xxxx"])

    assert v.shape == (4, DIM) and v.dtype == np.float32
    assert list(v[:, 0]) == [1.0, 2.0, 3.0, 4.0]  # rows back in input order
    assert [b["input"] for b in api.bodies] == [["x", "xx"], ["xxx"], ["xxxx"]]
    # No input_type: Voyage adds no retrieval prompt, like the local models.
    assert "input_type" not in api.bodies[0] and api.bodies[0]["truncation"] is False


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
    e = VoyageEmbedder(post=lambda body, headers: reply)
    e.count_tokens = len  # type: ignore[method-assign]
    with pytest.raises(AdapterError, match=r"unexpected response|expected 1 vectors"):
        e.embed(["x"])


def test_a_config_refuses_voyage_with_alignment_on() -> None:
    from toki.model import ConfigError

    with pytest.raises(ConfigError, match="alignment off"):
        Config("v", embedding_model="voyage-code-3", alignment_enabled=True)


@pytest.mark.usefixtures("key")
def test_an_over_long_text_and_node_vectors_are_errors(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(voyage_embedder, "MAX_TOKENS", 3)
    e = embedder(FakeApi())
    with pytest.raises(AdapterError, match="split"):
        e.embed(["xxxx"])
    with pytest.raises(AdapterError, match="alignment off"):
        e.embed_nodes("x", [(0, 1)])
