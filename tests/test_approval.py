"""A hosted embedding service sends code only once the user approved it for the repository
(ADR-0031, decision 2): the approvals in the repository's home, `toki status`'s item, `check`
failing open, `index` and `sweep` refusing, and `toki setup`'s question and `--approve`. Real
git in a temporary repository; the embedder is faked, so nothing is sent."""

import json
from pathlib import Path
from typing import Any

import pytest
from fakes import FakeEmbedder
from fixtures import GitFixture
from test_pipeline import SUM_PRICES
from test_setup import _terminal

from toki import cli, commands, pipeline
from toki.adapters import home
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


class NamedEmbedder(FakeEmbedder):
    """The fake under the hosted model's name, which the pipeline checks the config against."""

    @property
    def name(self) -> str:
        return "some-embedder"


class Repo:
    def __init__(self, tmp: Path) -> None:
        self.fx = GitFixture(tmp / "repo")
        self.fx.write("src/cart/total.ts", SUM_PRICES)
        self.fx.write(".toki/config.toml", HOSTED)
        self.base = self.fx.commit("base")
        self.home = tmp / "home"

    def run(self, command: str, *extra: str) -> int:
        return cli.main([command, "-C", str(self.fx.root), "--home", str(self.home), *extra])

    def document(self, capsys: pytest.CaptureFixture[str], *args: str) -> tuple[int, Any]:
        code = self.run(*args, "--json")
        return code, json.loads(capsys.readouterr().out)

    def own(self) -> Path:
        return home.repo_home_for(self.fx.root, self.home)[1]

    def approve(self) -> None:
        home.approve(self.own(), URL, "EXAMPLE_KEY")


@pytest.fixture
def repo(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Repo:
    monkeypatch.setattr(pipeline, "make_embedder", lambda config, **_: NamedEmbedder())
    monkeypatch.setattr(pipeline, "embedder_identity", lambda config: NamedEmbedder().identity)
    monkeypatch.setattr(pipeline, "embedder_readiness", lambda config: (None, None))
    return Repo(tmp_path)


def test_an_approval_names_the_address_and_the_key_variable_and_one_repository(
    tmp_path: Path,
) -> None:
    own, other = tmp_path / "a", tmp_path / "b"
    own.mkdir()
    assert not home.is_approved(own, URL, "EXAMPLE_KEY")  # no file yet
    home.approve(own, URL, "EXAMPLE_KEY")
    home.approve(own, URL, "EXAMPLE_KEY")  # once is enough
    assert home.is_approved(own, URL, "EXAMPLE_KEY")
    assert not home.is_approved(own, URL, "GITHUB_TOKEN")  # another secret
    assert not home.is_approved(own, URL.replace("example", "elsewhere"), "EXAMPLE_KEY")
    assert not home.is_approved(other, URL, "EXAMPLE_KEY")  # another repository
    saved = json.loads((own / home.APPROVALS).read_text())
    assert saved == {"services": [{"url": URL, "key_env": "EXAMPLE_KEY"}]}


def test_every_hosted_service_needs_one_voyage_and_a_keyless_loopback_server_included(
    tmp_path: Path,
) -> None:
    voyage = Config("t1", embedding_model="voyage-code-3")
    local = Config("t1", embedding_model="m", embedding_url="http://localhost:11434/v1/embeddings")
    assert commands.hosted_approval(Config("t1"), tmp_path) is None  # a local model
    for config, host in ((voyage, "api.voyageai.com"), (local, "localhost:11434")):
        approval = commands.hosted_approval(config, tmp_path)
        assert approval is not None and approval[0] == host and approval[1] is not None


def test_status_names_the_host_and_an_unapproved_one_is_a_problem_fixed_by_setup(
    repo: Repo, capsys: pytest.CaptureFixture[str]
) -> None:
    _, document = repo.document(capsys, "status")
    item = document["items"]["embedding_service"]
    assert item["found"] == f"{HOST}, not approved"
    assert HOST in item["problem"] and "EXAMPLE_KEY" in item["problem"]
    assert item["problem"].endswith("run toki setup to approve it")

    repo.approve()
    _, document = repo.document(capsys, "status")
    item = document["items"]["embedding_service"]
    assert item == {"found": f"{HOST}, approved for this repository", "problem": None}


def test_check_fails_open_and_sends_nothing_until_the_service_is_approved(
    repo: Repo, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    def made(*_: object, **__: object) -> None:
        raise AssertionError("an unapproved service was given code")

    monkeypatch.setattr(pipeline, "make_embedder", made)
    repo.fx.write("src/cart/copy.ts", SUM_PRICES.replace("sumPrices", "orderTotal"))
    code, document = repo.document(capsys, "check")
    assert code == 0 and document["status"] == "failed_open"
    assert document["failure"]["stage"] == "approval"
    assert "run toki setup to approve it" in document["failure"]["message"]

    repo.run("check")
    out = capsys.readouterr().out
    assert out.startswith("toki check: failed while looking for your approval")
    assert "so your work was not checked" in out.splitlines()[0]

    monkeypatch.setattr(pipeline, "make_embedder", lambda config, **_: NamedEmbedder())
    repo.approve()
    code, document = repo.document(capsys, "check")
    assert document["status"] == "ok", document["failure"]
    repo.run("check")
    assert f"toki check: sending code to {HOST}" in capsys.readouterr().err


@pytest.mark.parametrize("command", ["index", "sweep"])
def test_index_and_sweep_refuse_an_unapproved_service_and_name_an_approved_one(
    repo: Repo, command: str, capsys: pytest.CaptureFixture[str]
) -> None:
    assert repo.run(command, "--rev", "main") == 1
    err = capsys.readouterr().err
    assert f"toki {command}: the config sends this repository's code to {HOST}" in err
    assert not (repo.own() / "data").exists()

    repo.approve()
    assert repo.run(command, "--rev", "main") == 0
    assert f"toki {command}: sending code to {HOST}" in capsys.readouterr().err


def test_setup_yes_approves_nothing_and_approve_must_name_the_configs_host(
    repo: Repo, capsys: pytest.CaptureFixture[str]
) -> None:
    written = sorted(p.name for p in repo.fx.root.iterdir())
    assert repo.run("setup", "--yes", "--approve", "evil.example.org") == 2
    assert f"sends its code to {HOST}, not evil.example.org" in capsys.readouterr().err
    assert sorted(p.name for p in repo.fx.root.iterdir()) == written  # nothing written

    code, document = repo.document(capsys, "setup", "--yes")
    assert document["approved_service"] is None
    assert document["checks"]["items"]["embedding_service"]["problem"] is not None

    code, document = repo.document(capsys, "setup", "--approve", HOST)
    assert code == 0 and document["approved_service"] == HOST
    assert document["checks"]["items"]["embedding_service"]["problem"] is None
    assert home.is_approved(repo.own(), URL, "EXAMPLE_KEY")


def test_approve_is_refused_when_the_config_names_no_hosted_service(
    repo: Repo, capsys: pytest.CaptureFixture[str]
) -> None:
    repo.fx.write(".toki/config.toml", 'extends = "v6"\n')
    assert repo.run("setup", "--approve", HOST) == 2
    assert "names no hosted embedding service" in capsys.readouterr().err


def test_setup_on_a_terminal_shows_the_host_and_the_key_and_asks(
    repo: Repo, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    err = _terminal(monkeypatch, "n", "n")  # the instruction file, then the service
    repo.run("setup")
    asked = err.getvalue()
    assert f"to {HOST} ({URL}), with the key in EXAMPLE_KEY" in asked
    assert f"Approve {HOST} for this repository? [y/N]" in asked
    assert not home.is_approved(repo.own(), URL, "EXAMPLE_KEY")

    _terminal(monkeypatch, "n", "y")
    repo.run("setup")
    assert f"embedding service: {HOST} approved" in capsys.readouterr().out
    assert home.is_approved(repo.own(), URL, "EXAMPLE_KEY")

    err = _terminal(monkeypatch, "n")  # approved already: not asked again
    repo.run("setup")
    assert "Approve" not in err.getvalue()
