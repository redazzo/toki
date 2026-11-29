"""`yotadiff index` and `yotadiff check` end to end (A1, A2, A6).

Real git, FAISS index and SQLite store in a temp dir; the parser, embedder and judge are
fakes swapped in for `pipeline`'s factories.
"""

import json
from collections.abc import Sequence
from pathlib import Path

import pytest
from fakes import FakeEmbedder, FakeJudge, FakeParser
from fixtures import GitFixture
from test_pipeline import SUM_PRICES, reuse_sum_prices

from yotadiff import cli, pipeline
from yotadiff.adapters.sqlite_store import SqliteStore
from yotadiff.model import AdapterError, Config, FailureEvent, Vector

ROOT = Path(__file__).resolve().parents[1]
FAKE_CONFIG = """
version = "t1"
embedding_model = "fake-bag-of-tokens"
prompt_version = "fake-p1"
"""


@pytest.fixture
def setup(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> dict[str, str]:
    fx = GitFixture(tmp_path / "repo")
    fx.write("src/cart/total.ts", SUM_PRICES)
    fx.write("src/util/other.ts", SUM_PRICES.replace("sumPrices", "other").replace("+", "-"))
    base = fx.commit("base")
    fx.write("src/orders/sum.ts", SUM_PRICES.replace("sumPrices", "orderTotal"))
    head = fx.commit("head")
    config = tmp_path / "t1.toml"
    config.write_text(FAKE_CONFIG)
    monkeypatch.setattr(pipeline, "make_parser", FakeParser)
    monkeypatch.setattr(pipeline, "make_embedder", lambda config: FakeEmbedder())
    monkeypatch.setattr(pipeline, "make_judge", lambda config: FakeJudge(reuse_sum_prices))
    return {
        "repo": str(fx.root),
        "data": str(tmp_path / "data"),
        "config": str(config),
        "base": base,
        "head": head,
        "out": str(tmp_path / "out" / "findings.json"),
    }


def index(s: dict[str, str], *extra: str) -> int:
    args = ["index", s["repo"], "--rev", s["base"], "--data", s["data"]]
    return cli.main([*args, "--config", s["config"], *extra])


def builds(data: str) -> list[str]:
    with SqliteStore(Path(data) / "store.sqlite") as store:
        return [i.build for i in store.get_builds()]


def check(s: dict[str, str], *extra: str) -> int:
    args = ["check", s["repo"], "--base", s["base"], "--head", s["head"], "--data", s["data"]]
    return cli.main([*args, "--config", s["config"], "--out", s["out"], *extra])


def failures(data: str) -> list[FailureEvent]:
    with SqliteStore(Path(data) / "store.sqlite") as store:
        return [e for e in store.events if isinstance(e, FailureEvent)]


def test_index_builds_and_persists_the_index(
    setup: dict[str, str], capsys: pytest.CaptureFixture[str]
) -> None:
    assert index(setup) == 0
    summary = json.loads(capsys.readouterr().out)
    assert summary["commit"] == setup["base"] and summary["config_version"] == "t1"
    assert summary["functions"] == 2 and summary["blocks"] == 2
    data = Path(setup["data"])
    with SqliteStore(data / "store.sqlite") as store:
        info = store.get_builds()[0]
        assert info is not None and info.commit == setup["base"]
        assert (data / "index" / info.build / "function.faiss").exists()
        assert store.get_transform("t1") is not None


def test_index_says_when_pruning_failed_and_still_succeeds(
    setup: dict[str, str], monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    def broken(*args: object) -> None:
        raise AdapterError("sqlite", "database is locked")

    monkeypatch.setattr(SqliteStore, "remove_builds", broken)
    assert index(setup) == 0
    out = capsys.readouterr()
    assert "indexed, but old builds were not pruned" in out.err and "locked" in out.err
    assert "locked" in json.loads(out.out)["prune_error"]
    assert check(setup) == 0
    assert json.loads(Path(setup["out"]).read_text())["status"] == "ok"


def test_index_if_missing_reuses_the_published_build_and_loads_no_model(
    setup: dict[str, str], monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    assert index(setup) == 0
    first = json.loads(capsys.readouterr().out)
    assert first["reused"] is False and builds(setup["data"]) == [first["build"]]

    def no_model(config: Config) -> FakeEmbedder:
        raise AssertionError("a reuse must not make the embedder")

    with monkeypatch.context() as m:
        m.setattr(pipeline, "make_embedder", no_model)
        assert index(setup, "--if-missing") == 0
    again = json.loads(capsys.readouterr().out)
    assert again["reused"] is True and again["build"] == first["build"]
    assert again["builds_pruned"] == 0 and again["functions"] == first["functions"]
    assert set(again["latency_s"]) == {"lookup", "total"}
    assert builds(setup["data"]) == [first["build"]]
    assert index(setup) == 0  # plain `index` still rebuilds, and prunes the first
    rebuilt = json.loads(capsys.readouterr().out)
    assert rebuilt["reused"] is False and rebuilt["build"] != first["build"]
    assert builds(setup["data"]) == [rebuilt["build"]] and rebuilt["builds_pruned"] == 1


def test_index_if_missing_builds_what_is_not_there_or_lacks_windows(
    setup: dict[str, str], capsys: pytest.CaptureFixture[str]
) -> None:
    assert index(setup, "--if-missing") == 0
    first = json.loads(capsys.readouterr().out)
    assert first["reused"] is False and first["windows"] is None
    Path(setup["config"]).write_text(FAKE_CONFIG + "windows_enabled = true\n")  # same version
    assert index(setup, "--if-missing") == 0
    windowed = json.loads(capsys.readouterr().out)
    assert windowed["reused"] is False and windowed["windows"] is not None
    assert builds(setup["data"]) == [windowed["build"]]
    assert check(setup) == 0
    assert json.loads(Path(setup["out"]).read_text())["status"] == "ok"


@pytest.mark.parametrize("if_missing", [True, False], ids=["if-missing", "plain"])
def test_a_check_survives_an_if_missing_index_of_its_base(
    setup: dict[str, str], monkeypatch: pytest.MonkeyPatch, if_missing: bool
) -> None:
    """ADR-0013: indexing the base again while a check of it runs fails the check open only
    without `--if-missing`. The index runs at the check's embed step, after its build loaded
    and before search reads its units."""
    assert index(setup) == 0
    indexed: list[int] = []

    class IndexingEmbedder(FakeEmbedder):
        def embed(self, texts: Sequence[str]) -> Vector:
            if not indexed:
                indexed.append(index(setup, *(["--if-missing"] if if_missing else [])))
            return super().embed(texts)

    monkeypatch.setattr(pipeline, "make_embedder", lambda config: IndexingEmbedder())
    assert check(setup) == 0
    assert indexed == [0]
    doc = json.loads(Path(setup["out"]).read_text())
    if if_missing:
        assert doc["status"] == "ok" and doc["findings"]
    else:
        assert doc["status"] == "failed_open" and doc["failure"]["stage"] == "search"


def test_check_writes_findings_json(setup: dict[str, str]) -> None:
    assert index(setup) == 0
    assert check(setup) == 0
    doc = json.loads(Path(setup["out"]).read_text())
    assert doc["status"] == "ok"
    verdicts = {(f["new_unit"]["symbol"], f["verdict"]) for f in doc["findings"]}
    assert ("orderTotal", "reuse_existing") in verdicts
    assert doc["base"] == setup["base"] and doc["config_version"] == "t1"


def test_check_prints_to_stdout_without_out(
    setup: dict[str, str], capsys: pytest.CaptureFixture[str]
) -> None:
    assert index(setup) == 0
    capsys.readouterr()
    args = ["check", setup["repo"], "--base", setup["base"], "--head", setup["head"]]
    assert cli.main([*args, "--data", setup["data"], "--config", setup["config"]]) == 0
    assert json.loads(capsys.readouterr().out)["status"] == "ok"


def test_a_failing_adapter_exits_0_with_no_findings_and_a_failure_event(
    setup: dict[str, str], monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    assert index(setup) == 0

    def no_key(config: Config) -> FakeJudge:
        raise AdapterError("claude_judge", "ANTHROPIC_API_KEY is not set")

    monkeypatch.setattr(pipeline, "make_judge", no_key)
    assert check(setup) == 0
    doc = json.loads(Path(setup["out"]).read_text())
    assert doc["status"] == "failed_open" and doc["findings"] == []
    assert doc["failure"]["stage"] == "setup"
    assert "failed open at setup" in capsys.readouterr().err
    (event,) = failures(setup["data"])
    assert event.error_type == "AdapterError" and "ANTHROPIC_API_KEY" in event.message


def test_a_tiny_budget_exits_0_with_no_findings_and_a_failure_event(
    setup: dict[str, str],
) -> None:
    assert index(setup) == 0
    Path(setup["config"]).write_text(FAKE_CONFIG + "time_budget_s = 1e-9\n")
    assert check(setup) == 0
    doc = json.loads(Path(setup["out"]).read_text())
    assert doc["status"] == "failed_open" and doc["findings"] == []
    (event,) = failures(setup["data"])
    assert event.error_type == "BudgetExceededError"


def test_check_without_an_index_exits_0(setup: dict[str, str]) -> None:
    assert check(setup) == 0
    doc = json.loads(Path(setup["out"]).read_text())
    assert doc["status"] == "failed_open"
    assert "yotadiff index" in doc["failure"]["message"]


def test_index_failure_exits_1(setup: dict[str, str], capsys: pytest.CaptureFixture[str]) -> None:
    args = ["index", setup["repo"], "--rev", "no-such-rev", "--data", setup["data"]]
    assert cli.main([*args, "--config", setup["config"]]) == 1
    assert "yotadiff index: git_repo: git rev-parse failed" in capsys.readouterr().err


def test_index_with_no_unit_past_the_filter_exits_3(
    setup: dict[str, str], tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    empty = GitFixture(tmp_path / "empty")
    empty.write("README.md", "No code here.\n")
    args = ["index", str(empty.root), "--rev", empty.commit("docs"), "--data", setup["data"]]
    assert cli.EXIT_NOTHING_TO_INDEX == 3
    for extra in ([], ["--if-missing"]):
        assert cli.main([*args, "--config", setup["config"], *extra]) == 3
        err = capsys.readouterr().err
        assert "yotadiff index: nothing to index: " in err and "passes the F4 filter" in err


def test_a_bad_config_exits_2(setup: dict[str, str], capsys: pytest.CaptureFixture[str]) -> None:
    Path(setup["config"]).write_text('version = "t1"\nno_such_key = 1\n')
    assert check(setup) == 2
    assert "unknown config keys: no_such_key" in capsys.readouterr().err


def test_shipped_v0_config_equals_the_built_in_defaults() -> None:
    from yotadiff.adapters.files import load_config

    assert load_config(ROOT / "config" / "v0.toml") == Config(cli.DEFAULT_CONFIG_VERSION)


def test_shipped_v1_config_pins_every_phase_0_choice() -> None:
    from yotadiff.adapters.files import load_config
    from yotadiff.model import JudgeBackend, Representation, TransformKind

    # A changed value needs a new version (N4), so the whole config is pinned here.
    assert load_config(ROOT / "config" / "v1.toml") == Config(
        "v1",
        representation=Representation.ORIGINAL,
        embedding_model="Qwen/Qwen3-Embedding-0.6B",
        transform=TransformKind.NONE,
        embedding_threshold=0.65,
        alignment_enabled=False,
        alignment_tau=0.7,
        judge_backend=JudgeBackend.CLI,
        judge_model="claude-sonnet-5-5",
        enabled_verdicts=frozenset(),
        time_budget_s=1800.0,
    )
