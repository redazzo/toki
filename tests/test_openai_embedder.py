"""The hosted embedder adapter (ADR-0034), Voyage and any OpenAI-compatible API, with the HTTP
call faked."""

import http.client
import http.server
import io
import json
import threading
import urllib.error
from collections.abc import Iterator
from dataclasses import replace

import numpy as np
import pytest

from toki import commands, pipeline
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
    """ADR-0040, decision 7: a sweep finds its build by key without a key or a request."""
    monkeypatch.setenv("VOYAGE_API_KEY", "k")
    identity = OpenAICompatibleEmbedder("voyage-code-3", VOYAGE).identity
    monkeypatch.delenv("VOYAGE_API_KEY")
    assert pipeline.embedder_identity(Config("v", embedding_model="voyage-code-3")) == identity


@pytest.mark.usefixtures("key")
def test_it_embeds_documents_in_order_and_batches_by_tokens() -> None:
    api = FakeApi()
    e = OpenAICompatibleEmbedder("voyage-code-3", replace(VOYAGE, batch_tokens=5), post=api)
    e.count_tokens = len  # type: ignore[method-assign]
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
    with pytest.raises(AdapterError, match="answered HTTP 400: slow down; check embedding_model"):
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
    with pytest.raises(
        AdapterError, match=r"cannot reach the service at api\.voyageai\.com: closed"
    ):
        embedder(FakeApi(fail=(http.client.RemoteDisconnected("closed"),) * 6)).embed(["x"])


@pytest.mark.parametrize("timeout", [TimeoutError(), urllib.error.URLError(TimeoutError())])
def test_a_timeout_is_typed_and_not_retried(key: list[float], timeout: Exception) -> None:
    with pytest.raises(AdapterError, match="no answer within 60 seconds"):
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
    with pytest.raises(
        AdapterError, match=r"not a list of embeddings|where toki expected 1 vector "
    ):
        e.embed(["x"])


def test_a_config_refuses_voyage_with_alignment_on() -> None:
    with pytest.raises(ConfigError, match="set alignment_enabled = false"):
        Config("v", embedding_model="voyage-code-3", alignment_enabled=True)


@pytest.mark.usefixtures("key")
def test_an_over_long_text_and_node_vectors_are_errors(monkeypatch: pytest.MonkeyPatch) -> None:
    e = OpenAICompatibleEmbedder("voyage-code-3", Service("https://h/e", "VOYAGE_API_KEY", "h", 3))
    e.count_tokens = len  # type: ignore[method-assign]
    with pytest.raises(AdapterError, match="split"):
        e.embed(["xxxx"])
    with pytest.raises(AdapterError, match="set alignment_enabled = false"):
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
    assert e.count_tokens("xé") == 3 and e.max_tokens == 40_960


def test_a_service_with_no_key_variable_gets_no_key(monkeypatch: pytest.MonkeyPatch) -> None:
    config = Config(
        "l",
        embedding_model="nomic",
        embedding_url="http://localhost:11434/v1/embeddings",
        embedding_max_tokens=2048,
    )
    api = FakeApi(dim=2)
    service = openai_embedder.service_for(config)
    OpenAICompatibleEmbedder("nomic", service, post=api).embed(["x"])
    assert "Authorization" not in api.calls[0][1]
    assert pipeline.embedder_identity(config) == "localhost:11434:nomic/max2048"


def test_voyage_by_its_address_is_voyage() -> None:
    """Voyage's own address gets `VOYAGE`, as `voyage-code-3` with no address does, so the
    identity and the builds keyed on it are the same; a local model names no service."""
    by_name = Config("v", embedding_model="voyage-code-3")
    by_url = replace(by_name, embedding_url=VOYAGE.url)
    assert openai_embedder.service_for(by_url) == openai_embedder.service_for(by_name) == VOYAGE
    assert pipeline.embedder_identity(by_url) == "voyage:voyage-code-3/1024"
    secret = replace(
        by_name,
        embedding_url="https://u:p@h.example:8443/v1/embeddings",
        embedding_max_tokens=8000,
    )
    assert pipeline.embedder_identity(secret) == "h.example:8443:voyage-code-3/max8000"
    with pytest.raises(AdapterError, match="not a hosted"):
        openai_embedder.service_for(Config("l"))


def test_a_configured_service_has_an_identity_without_a_key_or_a_call(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A4: the identity names the host and the model, with no key and no request."""
    monkeypatch.setenv("OPENROUTER_API_KEY", "k")
    built = pipeline.make_embedder(OPENROUTER).identity
    monkeypatch.delenv("OPENROUTER_API_KEY")
    assert pipeline.embedder_identity(OPENROUTER) == built
    assert built == "openrouter.ai:qwen/qwen3-embedding-8b/max40960"


def test_a_configured_service_refuses_what_it_cannot_do(monkeypatch: pytest.MonkeyPatch) -> None:
    """A5: no key, alignment, an instruction or a key variable with no address are refused,
    each naming the fix; `toki status` names the missing key."""
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    with pytest.raises(AdapterError, match="OPENROUTER_API_KEY is not set"):
        pipeline.make_embedder(OPENROUTER)
    downloaded, problem = pipeline.embedder_readiness(OPENROUTER)
    assert downloaded is None and problem is not None and "OPENROUTER_API_KEY" in problem
    with pytest.raises(ConfigError, match="set alignment_enabled = false"):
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
    for reply, says in (
        (
            b'{"error": {"message": "no such model"}}',
            "answered with an error: no such model; check",
        ),
        (b'{"error": "over quota"}', "answered with an error: over quota"),
        (b'{"data": []}', "gave no vectors for 1 text, where toki expected 1 vector;"),
    ):
        e = OpenAICompatibleEmbedder(
            "m", openai_embedder.service_for(OPENROUTER), post=lambda u, b, h, r=reply: r
        )
        with pytest.raises(AdapterError, match=says):
            e.embed(["x"])
    beside = b'{"error": null, "data": [{"index": 0, "embedding": [1.0, 0.0]}]}'
    e = OpenAICompatibleEmbedder(
        "m", openai_embedder.service_for(OPENROUTER), post=lambda u, b, h: beside
    )
    assert e.embed(["x"]).shape == (1, 2)  # a null error beside the data is no error
    api = FakeApi(dim=3)
    e = openrouter(api)
    e.embed(["x"])
    api.dim = 4
    with pytest.raises(
        AdapterError,
        match="gave 1 vector of 4 numbers for 1 text, where toki expected 1 vector of 3",
    ):
        e.embed(["x"])


def test_a_config_file_sets_the_service() -> None:
    from toki.model import config_from_mapping, config_to_mapping

    assert config_from_mapping(config_to_mapping(OPENROUTER)) == OPENROUTER


@pytest.mark.parametrize(
    "url",
    [
        "https://h.example:99999/v1/embeddings",
        "https://h.example:port/v1/embeddings",
        "http://[::1/v1/embeddings",
        "https:///v1/embeddings",
    ],
)
def test_a_malformed_address_is_a_problem_not_a_crash(url: str) -> None:
    """F2: a bad port or no host is an `AdapterError`, which `toki status`, `index` and
    `sweep` report, not a `ValueError` out of them, and no identity `None:<model>`."""
    config = replace(OPENROUTER, embedding_url=url)
    with pytest.raises(AdapterError, match="embedding_url"):
        pipeline.embedder_identity(config)
    downloaded, problem = pipeline.embedder_readiness(config)
    assert downloaded is None and problem is not None and "embedding_url" in problem


def test_voyage_by_its_address_in_another_spelling_is_voyage() -> None:
    config = Config(
        "v",
        embedding_model="voyage-code-3",
        embedding_url="https://API.VoyageAI.com/v1/embeddings/",
    )
    assert openai_embedder.service_for(config) == VOYAGE
    assert pipeline.embedder_identity(config) == "voyage:voyage-code-3/1024"


def test_another_model_at_voyages_address_is_not_voyage_code_3(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """F3: Voyage's width, tokenizer and limit are voyage-code-3's; another model at Voyage's
    address gets Voyage's key and request field, and the width from the reply."""
    monkeypatch.setenv("VOYAGE_API_KEY", "k")
    config = Config(
        "v", embedding_model="voyage-4", embedding_url=VOYAGE.url, embedding_max_tokens=32_000
    )
    service = openai_embedder.service_for(config)
    assert (service.key_env, service.dim, service.tokenizer) == ("VOYAGE_API_KEY", None, None)
    assert service.max_tokens == 32_000
    assert pipeline.embedder_identity(config) == "voyage:voyage-4/max32000"
    api = FakeApi(dim=3)
    assert OpenAICompatibleEmbedder("voyage-4", service, post=api).embed(["x"]).shape == (1, 3)
    assert api.bodies[0]["truncation"] is False
    assert api.calls[0][1]["Authorization"] == "Bearer k"


@pytest.mark.parametrize(
    ("url", "key_env", "sent"),
    [
        ("http://h.example/v1/embeddings", "OPENROUTER_API_KEY", False),
        ("http://localhost:11434/v1/embeddings", "OPENROUTER_API_KEY", True),
        ("http://127.0.0.1:11434/v1/embeddings", "OPENROUTER_API_KEY", True),
        ("http://[::1]:11434/v1/embeddings", "OPENROUTER_API_KEY", True),
        ("http://h.example/v1/embeddings", "", True),
        ("https://h.example/v1/embeddings", "OPENROUTER_API_KEY", True),
    ],
)
def test_a_key_goes_in_clear_text_only_to_this_machine(url: str, key_env: str, sent: bool) -> None:
    """F6: an `http://` address with a key is refused unless its host is a loopback one."""
    config = replace(OPENROUTER, embedding_url=url, embedding_key_env=key_env)
    if sent:
        assert openai_embedder.service_for(config).url == url
    else:
        with pytest.raises(AdapterError, match=r"clear text to h\.example"):
            openai_embedder.service_for(config)


@pytest.fixture
def redirecting_server() -> Iterator[tuple[str, list[str]]]:
    """A server on this machine that answers every POST with a redirect, and the paths it was
    sent."""
    seen: list[str] = []

    class Redirect(http.server.BaseHTTPRequestHandler):
        def do_POST(self) -> None:
            seen.append(self.path)
            self.send_response(302)
            self.send_header("Location", "http://127.0.0.1:9/elsewhere")
            self.send_header("Content-Length", "0")
            self.end_headers()

        def log_message(self, format: str, *args: object) -> None:
            pass

    server = http.server.HTTPServer(("127.0.0.1", 0), Redirect)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_port}/v1/embeddings", seen
    finally:
        server.shutdown()
        server.server_close()


def test_a_redirect_is_not_followed(redirecting_server: tuple[str, list[str]]) -> None:
    """F6: the body and the key are not resent to the host a redirect names."""
    url, seen = redirecting_server
    e = OpenAICompatibleEmbedder("m", Service(url, "", "127.0.0.1", 8192))
    with pytest.raises(AdapterError, match=r"HTTP 302, a redirect to .*follows no redirect"):
        e.embed(["x"])
    assert seen == ["/v1/embeddings"]


def test_a_key_is_stripped_and_never_printed(monkeypatch: pytest.MonkeyPatch) -> None:
    """F8: whitespace around a key is dropped; a control or non-ASCII character inside it is
    an `AdapterError` naming the variable, never the value."""
    service = openai_embedder.service_for(OPENROUTER)
    monkeypatch.setenv("OPENROUTER_API_KEY", " sk-secret\n")
    assert openai_embedder.api_key(service) == "sk-secret"
    for bad in ("sk-se\ncret", "sk-se cret", "sk-sécret"):
        monkeypatch.setenv("OPENROUTER_API_KEY", bad)
        with pytest.raises(AdapterError, match="OPENROUTER_API_KEY holds") as raised:
            openai_embedder.api_key(service)
        assert bad not in str(raised.value)
    monkeypatch.setenv("OPENROUTER_API_KEY", " \n")
    with pytest.raises(AdapterError, match="OPENROUTER_API_KEY is not set"):
        openai_embedder.api_key(service)


def test_the_limit_is_the_setting_else_the_known_context_and_is_in_the_identity() -> None:
    """F4: a byte-counting service's limit is `embedding_max_tokens`, else the table's entry
    for the model, by its name after the last `/`; a changed limit is another identity."""
    bare = replace(OPENROUTER, embedding_model="qwen3-embedding-8b")
    assert openai_embedder.service_for(bare).max_tokens == 40_960
    assert pipeline.embedder_limit(OPENROUTER) == (40_960, "toki's table of known models' contexts")
    short = replace(OPENROUTER, embedding_max_tokens=2048)
    assert pipeline.embedder_limit(short) == (2048, "embedding_max_tokens")
    assert pipeline.embedder_identity(short) == "openrouter.ai:qwen/qwen3-embedding-8b/max2048"
    assert pipeline.embedder_limit(Config("v", embedding_model="voyage-code-3")) == (
        31_900,
        "voyage-code-3's context, counted by its tokenizer",
    )
    assert pipeline.embedder_limit(Config("l")) is None


def test_status_names_the_limit_and_where_it_came_from(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("OPENROUTER_API_KEY", "k")
    item = commands._model_item(replace(OPENROUTER, embedding_max_tokens=2048))
    assert item.problem is None
    assert item.found.endswith("; at most 2,048 tokens a text, from embedding_max_tokens")


def test_a_model_of_unknown_context_needs_its_limit_set() -> None:
    """D3: no guess; `toki status` names the setting to add, and a check fails open."""
    config = replace(OPENROUTER, embedding_model="acme/embed-1")
    with pytest.raises(AdapterError, match="set embedding_max_tokens"):
        pipeline.embedder_identity(config)
    downloaded, problem = pipeline.embedder_readiness(config)
    assert downloaded is None and problem is not None
    assert "how long a text acme/embed-1 takes" in problem and "embedding_max_tokens" in problem


def test_voyage_code_3_keeps_its_tokenizers_limit() -> None:
    config = Config("v", embedding_model="voyage-code-3", embedding_max_tokens=8192)
    with pytest.raises(AdapterError, match="delete embedding_max_tokens from the config"):
        openai_embedder.service_for(config)


def test_the_batch_sizes_are_settings_outside_the_identity(monkeypatch: pytest.MonkeyPatch) -> None:
    """F5: the config's batch sizes bound each request; they change no vector, so no identity."""
    monkeypatch.setenv("OPENROUTER_API_KEY", "k")
    small = replace(
        OPENROUTER, embedding_max_tokens=4, embedding_batch_texts=2, embedding_batch_tokens=5
    )
    assert pipeline.embedder_identity(small) == pipeline.embedder_identity(
        replace(small, embedding_batch_texts=0, embedding_batch_tokens=0)
    )
    api = FakeApi(dim=1)
    service = openai_embedder.service_for(small)
    OpenAICompatibleEmbedder("m", service, post=api).embed(["x", "x", "xx", "xxxx", "x"])
    assert [b["input"] for b in api.bodies] == [["x", "x"], ["xx"], ["xxxx", "x"]]
    with pytest.raises(AdapterError, match="embedding_batch_tokens 3 is under the token limit 4"):
        openai_embedder.service_for(replace(small, embedding_batch_tokens=3))
    large = openai_embedder.service_for(replace(OPENROUTER, embedding_max_tokens=200_000))
    assert (large.batch_texts, large.batch_tokens) == (128, 200_000)


def test_a_local_model_refuses_the_hosted_limits() -> None:
    for key in ("embedding_max_tokens", "embedding_batch_texts", "embedding_batch_tokens"):
        with pytest.raises(ConfigError, match=f"{key} is for a hosted embedding model"):
            Config("l", **{key: 8})  # type: ignore[arg-type]
        with pytest.raises(ConfigError, match=f"{key} is -1; it must be 0 or more, or left out"):
            replace(OPENROUTER, **{key: -1})
