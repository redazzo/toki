"""The Voyage embedder adapter (ADR-0005), with the HTTP call faked."""

import io
import json
import urllib.error

import numpy as np
import pytest

from yotadiff import pipeline
from yotadiff.adapters import voyage_embedder
from yotadiff.adapters.voyage_embedder import DIM, VoyageEmbedder
from yotadiff.model import AdapterError, Config
from yotadiff.ports import Embedder


class FakeApi:
    """Answers each request with one vector per text (`[index of the text, 0, …]`), after
    failing with the HTTP codes in `fail`."""

    def __init__(self, fail: tuple[int, ...] = ()) -> None:
        self.fail = list(fail)
        self.bodies: list[dict[str, object]] = []

    def __call__(self, body: bytes, headers: dict[str, str]) -> bytes:
        assert headers["Authorization"] == "Bearer k"
        if self.fail:
            code = self.fail.pop(0)
            raise urllib.error.HTTPError("u", code, "x", {}, io.BytesIO(b"slow down"))  # type: ignore[arg-type]
        doc = json.loads(body)
        self.bodies.append(doc)
        texts = doc["input"]
        data = [{"index": i, "embedding": [float(t.count("x"))] + [0.0] * (DIM - 1)}
                for i, t in enumerate(texts)]  # fmt: skip
        return json.dumps({"data": data[::-1], "usage": {"total_tokens": len(texts)}}).encode()


@pytest.fixture
def key(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("VOYAGE_API_KEY", "k")
    monkeypatch.setattr(voyage_embedder.time, "sleep", lambda s: None)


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
    assert api.bodies[0]["input_type"] == "document" and api.bodies[0]["truncation"] is False


@pytest.mark.usefixtures("key")
def test_it_retries_rate_limits_but_not_client_errors() -> None:
    api = FakeApi(fail=(429, 503))
    assert embedder(api).embed(["x"]).shape == (1, DIM)
    with pytest.raises(AdapterError, match="HTTP 400: slow down"):
        embedder(FakeApi(fail=(400,))).embed(["x"])


def test_a_config_refuses_voyage_with_alignment_on() -> None:
    from yotadiff.model import ConfigError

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
