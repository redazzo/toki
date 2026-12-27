"""A hosted embedding service is reported, not approved (ADR-0034, decision 4): `toki status`
names its host, address and key variable, and `check`, `index` and `sweep` name them before
they send code. Real git in a temporary repository; the embedder is faked, so nothing is
sent."""

from pathlib import Path

import pytest
from fakes import FakeEmbedder
from fixtures import CliRepo
from test_pipeline import SUM_PRICES

from toki import commands, pipeline
from toki.model import Config

URL = "https://embed.example.com/v1/embeddings"
HOSTED = f"""\
version = "t1"
embedding_model = "some-embedder"
embedding_url = "{URL}"
embedding_key_env = "EXAMPLE_KEY"
embedding_max_tokens = 512
"""
HOST = "embed.example.com"
NAMED = f"{HOST} ({URL}, the key in EXAMPLE_KEY)"


class NamedEmbedder(FakeEmbedder):
    """The fake under the hosted model's name, which the pipeline checks the config against."""

    @property
    def name(self) -> str:
        return "some-embedder"


@pytest.fixture
def repo(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> CliRepo:
    monkeypatch.setattr(pipeline, "make_embedder", lambda config, **_: NamedEmbedder())
    monkeypatch.setattr(pipeline, "embedder_identity", lambda config: NamedEmbedder().identity)
    monkeypatch.setattr(pipeline, "embedder_readiness", lambda config: (None, None))
    return CliRepo(tmp_path, {"src/cart/total.ts": SUM_PRICES, ".toki/config.toml": HOSTED})


def test_a_run_names_the_host_the_address_and_the_key_variable_loopback_too() -> None:
    keyed = Config(
        "t1",
        embedding_model="m",
        embedding_url="https://api.example.com/v1/embeddings",
        embedding_key_env="EXAMPLE_API_KEY",
    )
    local = Config("t1", embedding_model="m", embedding_url="http://localhost:11434/v1/embeddings")
    assert commands.sending_to(Config("t1")) is None  # a local model sends nothing
    said = commands.sending_to(keyed)
    assert said is not None and said.startswith("sending code to api.example.com (https://")
    assert "the key in EXAMPLE_API_KEY" in said
    assert commands.sending_to(local) == (
        "sending code to localhost:11434 (http://localhost:11434/v1/embeddings, no key),"
        " to embed it"
    )


def test_status_names_the_service_and_finds_no_problem_in_it(
    repo: CliRepo, capsys: pytest.CaptureFixture[str]
) -> None:
    _, document = repo.document_of(capsys, "status")
    assert document["items"]["embedding_service"] == {"found": NAMED, "problem": None}


def test_check_names_the_service_before_it_sends_code(
    repo: CliRepo, capsys: pytest.CaptureFixture[str]
) -> None:
    repo.fx.write("src/cart/copy.ts", SUM_PRICES.replace("sumPrices", "orderTotal"))
    code, document = repo.document_of(capsys, "check")
    assert code == 0 and document["status"] == "ok", document["failure"]
    repo.toki("check")
    assert f"toki check: sending code to {NAMED}, to embed it" in capsys.readouterr().err


@pytest.mark.parametrize("command", ["index", "sweep"])
def test_index_and_sweep_name_the_service_before_they_send_code(
    repo: CliRepo, command: str, capsys: pytest.CaptureFixture[str]
) -> None:
    assert repo.toki(command, "--rev", "main") == 0
    assert f"toki {command}: sending code to {NAMED}, to embed it" in capsys.readouterr().err


def test_setup_asks_about_no_service_and_keeps_nothing_in_the_home(
    repo: CliRepo, capsys: pytest.CaptureFixture[str]
) -> None:
    _, document = repo.document_of(capsys, "setup", "--yes")
    assert "approved_service" not in document
    assert document["checks"]["items"]["embedding_service"]["problem"] is None
