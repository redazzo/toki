"""`toki index`, `toki check` and `toki sweep` end to end (A1, A2, A6), and what every command
shares: the global options, the home, exit codes and help (A3, A10, A15).

Real git, FAISS index and SQLite store in a temp dir; the parser and embedder are fakes
swapped in for `pipeline`'s factories.
"""

import dataclasses
import io
import json
import os
import sys
import threading
import time
from collections.abc import Sequence
from pathlib import Path
from typing import Any
from unittest.mock import ANY

import pytest
from conftest import CountedBuilds, Terminal
from fakes import FakeEmbedder, FakeParser
from fixtures import GitFixture
from test_pipeline import SUM_PRICES

from toki import cli, commands, pipeline
from toki.adapters import files, home
from toki.adapters.files import load_config, read_config
from toki.adapters.sqlite_store import SqliteStore
from toki.model import INDEX_FORMAT, AdapterError, BuildKey, Config, FailureEvent, Vector

CONFIGS = Path(__file__).resolve().parents[1] / "src" / "toki" / "configs"
FAKE_CONFIG = """
version = "t1"
embedding_model = "fake-bag-of-tokens"
"""


@pytest.fixture
def setup(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, fake_embedder: None) -> dict[str, str]:
    fx = GitFixture(tmp_path / "repo")
    fx.write("src/cart/total.ts", SUM_PRICES)
    fx.write("src/util/other.ts", SUM_PRICES.replace("sumPrices", "other").replace("+", "-"))
    base = fx.commit("base")
    fx.write("src/orders/sum.ts", SUM_PRICES.replace("sumPrices", "orderTotal"))
    head = fx.commit("head")
    config = tmp_path / "t1.toml"
    config.write_text(FAKE_CONFIG)
    monkeypatch.setattr(pipeline, "make_parser", FakeParser)
    return {
        "repo": str(fx.root),
        "home": str(tmp_path / "home"),
        # The data directory `check` uses under the home, so `index` and `sweep` share it.
        "data": str(home.repo_home(tmp_path / "home", fx.root) / "data"),
        "config": str(config),
        "base": base,
        "head": head,
        "sweep_out": str(tmp_path / "out" / "sweep.json"),
    }


def index(s: dict[str, str], *extra: str) -> int:
    """`toki index --json` of `s`'s base."""
    args = ["index", "-C", s["repo"], "--rev", s["base"], "--home", s["home"], "--json"]
    return cli.main([*args, "--config", s["config"], *extra])


def builds(data: str) -> list[str]:
    with SqliteStore(Path(data) / "store.sqlite") as store:
        return [i.build for i in store.get_builds()]


def check(s: dict[str, str], *extra: str) -> int:
    args = ["check", "-C", s["repo"], "--commits", f"{s['base']}..{s['head']}"]
    return cli.main([*args, "--home", s["home"], "--config", s["config"], *extra])


def findings(s: dict[str, str]) -> dict[str, Any]:
    """The findings document of the last check `check` ran on `s`'s repository."""
    run = sorted(Path(s["data"]).parent.glob("runs/*"))[-1]
    document: dict[str, Any] = json.loads((run / "findings.json").read_text())
    return document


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
    assert (summary["embedder"], summary["index_format"]) == (FakeEmbedder().identity, INDEX_FORMAT)
    data = Path(setup["data"])
    with SqliteStore(data / "store.sqlite") as store:
        info = store.get_builds()[0]
        assert info is not None and info.commit == setup["base"]
        assert (data / "index" / info.build / "function.faiss").exists()
        assert info.key == BuildKey("t1", FakeEmbedder().identity)
        assert store.get_transform(info.key) is not None


def test_index_says_when_pruning_failed_and_still_succeeds(
    setup: dict[str, str], prune_fails: None, capsys: pytest.CaptureFixture[str]
) -> None:
    assert index(setup) == 0
    out = capsys.readouterr()
    assert "indexed, but old indexes were not deleted" in out.err and "locked" in out.err
    assert "locked" in json.loads(out.out)["prune_error"]
    assert check(setup) == 0
    assert findings(setup)["status"] == "ok"


def test_index_reuses_the_published_build_and_loads_no_model(
    setup: dict[str, str], monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    assert index(setup) == 0
    first = json.loads(capsys.readouterr().out)
    assert first["reused"] is False and builds(setup["data"]) == [first["build"]]

    def no_model(config: Config, **_: object) -> FakeEmbedder:
        raise AssertionError("a reuse must not make the embedder")

    with monkeypatch.context() as m:
        m.setattr(pipeline, "make_embedder", no_model)
        assert index(setup) == 0
    again = json.loads(capsys.readouterr().out)
    assert again["reused"] is True and again["build"] == first["build"]
    assert again["builds_pruned"] == 0 and again["functions"] == first["functions"]
    assert set(again["latency_s"]) == {"lookup", "lock", "total"}
    assert builds(setup["data"]) == [first["build"]]
    assert index(setup, "--rebuild") == 0  # builds anew, and prunes the first
    rebuilt = json.loads(capsys.readouterr().out)
    assert rebuilt["reused"] is False and rebuilt["build"] != first["build"]
    assert builds(setup["data"]) == [rebuilt["build"]] and rebuilt["builds_pruned"] == 1


@pytest.mark.parametrize("reuse", [True, False], ids=["reuse", "rebuild"])
def test_a_check_survives_an_index_of_its_base(
    setup: dict[str, str],
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    reuse: bool,
) -> None:
    """A4: a check holds the lock shared while it uses its base build, so an index of that base
    meanwhile reuses it or, with `--rebuild`, builds anew and leaves it unpruned (ADR-0040,
    decision 11). The index runs at the check's embed step, after its build loaded and before
    search reads its units."""
    assert index(setup) == 0
    first = builds(setup["data"])
    capsys.readouterr()
    indexed: list[int] = []

    class IndexingEmbedder(FakeEmbedder):
        def embed(self, texts: Sequence[str]) -> Vector:
            if not indexed:
                indexed.append(index(setup, *([] if reuse else ["--rebuild"])))
            return super().embed(texts)

    monkeypatch.setattr(pipeline, "make_embedder", lambda config, **_: IndexingEmbedder())
    assert check(setup) == 0
    assert indexed == [0]
    doc = findings(setup)
    assert doc["status"] == "ok" and doc["findings"]
    out = capsys.readouterr().out  # the index's summary, then the check's report
    assert json.loads(out[: out.index("toki check: ")])["builds_pruned"] == 0
    assert builds(setup["data"])[-1:] == first and len(builds(setup["data"])) == 2 - reuse


def test_check_saves_findings_json(setup: dict[str, str]) -> None:
    assert index(setup) == 0
    assert check(setup) == 0
    doc = findings(setup)
    assert doc["status"] == "ok"
    found = {(f["new_unit"]["symbol"], f["kind"]) for f in doc["findings"]}
    assert ("orderTotal", "cosine") in found
    assert doc["base"] == setup["base"] and doc["config_version"] == "t1"


def test_check_prints_readable_findings(
    setup: dict[str, str], capsys: pytest.CaptureFixture[str]
) -> None:
    """A1: with no index yet, the check builds one and prints its findings as text."""
    assert check(setup) == 0
    out = capsys.readouterr().out
    assert out.startswith("toki check: 1 finding\n")
    assert "  cosine " in out and "src/orders/sum.ts" in out and "Run saved in" in out


def test_a_failing_adapter_exits_0_with_no_findings_and_a_failure_event(
    setup: dict[str, str], monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    assert index(setup) == 0

    def no_model(config: Config, **kwargs: object) -> FakeEmbedder:
        raise AdapterError("hf_embedder", "the model cannot load")

    monkeypatch.setattr(pipeline, "make_embedder", no_model)
    assert check(setup) == 0
    doc = findings(setup)
    assert doc["status"] == "failed_open" and doc["findings"] == []
    assert doc["failure"]["stage"] == "setup"
    out = capsys.readouterr().out
    assert "toki check: failed while starting up, so your work was not checked\n" in out
    assert "\n  the model cannot load\n" in out
    (event,) = failures(setup["data"])
    assert event.error_type == "AdapterError" and "cannot load" in event.message


def test_a_tiny_budget_exits_0_with_no_findings_and_a_failure_event(
    setup: dict[str, str],
) -> None:
    assert index(setup) == 0
    Path(setup["config"]).write_text(FAKE_CONFIG + "time_budget_s = 1e-9\n")
    assert check(setup) == 0
    doc = findings(setup)
    assert doc["status"] == "failed_open" and doc["findings"] == []
    (event,) = failures(setup["data"])
    assert event.error_type == "BudgetExceededError"


def test_check_without_an_index_builds_the_base_first(setup: dict[str, str]) -> None:
    """A1: the base's build is made on demand, then reused by the next check."""
    assert check(setup) == 0
    doc = findings(setup)
    assert doc["status"] == "ok" and doc["base"] == setup["base"] and doc["findings"]
    (made,) = builds(setup["data"])
    assert check(setup) == 0
    assert builds(setup["data"]) == [made]


def test_check_of_a_base_with_nothing_to_index_is_not_checked(
    setup: dict[str, str], tmp_path: Path
) -> None:
    empty = GitFixture(tmp_path / "empty")
    empty.write("README.md", "No code here.\n")
    base = empty.commit("docs")
    empty.write("src/orders/sum.ts", SUM_PRICES)
    head = empty.commit("code")
    data = str(home.repo_home(Path(setup["home"]), empty.root) / "data")
    assert check({**setup, "repo": str(empty.root), "data": data, "base": base, "head": head}) == 0
    doc = findings({**setup, "data": data})
    assert (doc["status"], doc["failure"], doc["findings"]) == ("not_checked", None, [])
    assert builds(data) == [] and failures(data) == []


def test_a_check_whose_lock_wait_runs_out_fails_open(
    setup: dict[str, str], fast_poll: None, capsys: pytest.CaptureFixture[str]
) -> None:
    Path(setup["data"]).mkdir()
    with home.locked(Path(setup["data"]) / "lock", 5):  # a run pruning, say
        assert check(setup, "--wait", "0.2") == 0
    doc = findings(setup)
    assert doc["status"] == "failed_open" and doc["failure"]["stage"] == "lock"
    assert "waiting for another run on this index" in capsys.readouterr().err


def test_a_base_build_is_outside_the_checks_time_budget(
    setup: dict[str, str], monkeypatch: pytest.MonkeyPatch, counted_builds: CountedBuilds
) -> None:
    """ADR-0040, decision 9: the budget starts once the base build is made. The build moves
    the pipeline's clock on by 1000 s, so a budget of 10 s started before it runs out."""
    real, offset = time.monotonic, [0.0]
    monkeypatch.setattr(pipeline.time, "monotonic", lambda: real() + offset[0])

    def take_1000_s() -> None:
        offset[0] += 1000.0

    counted_builds.before = take_1000_s
    Path(setup["config"]).write_text(FAKE_CONFIG + "time_budget_s = 10\n")
    assert check(setup) == 0
    assert counted_builds.commits == [setup["base"]]
    assert findings(setup)["status"] == "ok"


def test_index_failure_exits_1(setup: dict[str, str], capsys: pytest.CaptureFixture[str]) -> None:
    assert index({**setup, "base": "no-such-rev"}) == 1
    assert capsys.readouterr().err.startswith(
        "toki index: no commit named 'no-such-rev' in this repository: give a branch, tag or"
    )


def test_index_with_no_unit_past_the_filter_reports_it_and_exits_0(
    setup: dict[str, str], tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """ADR-0040, decision 8: nothing to index is an outcome, not an exit code."""
    empty = GitFixture(tmp_path / "empty")
    empty.write("README.md", "No code here.\n")
    rev = empty.commit("docs")
    for extra in ([], ["--rebuild"]):
        assert index({**setup, "repo": str(empty.root), "base": rev}, *extra) == 0
        out, err = capsys.readouterr()
        assert json.loads(out) == {"status": "nothing_to_index", "rev": rev, "reason": ANY}
        assert json.loads(out)["reason"] == f"{rev[:12]} has {pipeline.NO_CODE_TO_INDEX}"
        assert err == build_line("index", rev[:12])
    args = ["index", "-C", str(empty.root), "--rev", rev, "--home", setup["home"]]
    assert cli.main([*args, "--config", setup["config"]]) == 0
    assert capsys.readouterr().out.startswith("toki index: nothing to index: ")


def test_a_bad_config_exits_2_but_fails_a_check_open(
    setup: dict[str, str], capsys: pytest.CaptureFixture[str]
) -> None:
    Path(setup["config"]).write_text('version = "t1"\nno_such_key = 1\n')
    assert index(setup) == 2
    assert "unknown config keys: no_such_key" in capsys.readouterr().err
    assert check(setup) == 0  # report-only (ADR-0039, decision 5)
    out = capsys.readouterr().out
    assert out.startswith("toki check: failed while reading the config")
    assert f"\n  {setup['config']}: unknown config keys: no_such_key" in out


def test_a_bare_config_name_loads_the_shipped_config(tmp_path: Path) -> None:
    from toki.adapters.files import load_config, read_config, shipped_config_versions

    assert shipped_config_versions() == ["v0", "v1", "v2", "v3", "v4", "v5", "v6", "v6-cpu"]
    assert read_config("v2").config == load_config(CONFIGS / "v2.toml")
    # A path still loads that file, whatever it is called.
    own = tmp_path / "v2.toml"
    own.write_text(FAKE_CONFIG)
    assert read_config(str(own)).config.version == "t1"


def test_an_unknown_config_name_exits_2_and_names_the_shipped_ones(
    setup: dict[str, str], capsys: pytest.CaptureFixture[str]
) -> None:
    from toki.adapters.files import shipped_config_versions

    assert index({**setup, "config": "v9"}) == 2
    shipped = ", ".join(shipped_config_versions())
    assert f"no shipped config named 'v9'; shipped: {shipped}" in capsys.readouterr().err


def test_without_config_or_a_repository_config_the_commands_run_under_the_shipped_default(
    tmp_path: Path,
) -> None:
    GitFixture(tmp_path / "repo").commit("empty")
    for where in (tmp_path / "repo", tmp_path):  # a repository without one, and no repository
        for command in ("index", "check", "sweep", "history"):
            args = cli._parse(["-C", str(where), command])
            assert args.config is None
            loaded = cli._config_of(args.config, cli._repo_root(args.repo))
            assert loaded.source == cli.DEFAULT_CONFIG == "v6"


def test_with_the_cpu_only_torch_the_default_is_the_cpu_config_and_a_named_one_still_wins(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """ADR-0048, decision 2: the installed torch build chooses between the two defaults;
    `--config` and a repository's own config come first, as before."""
    monkeypatch.setattr(cli, "torch_is_cpu_only", lambda: True)
    assert cli._config_of(None, None).source == cli.CPU_CONFIG == "v6-cpu"
    assert cli._config_of("v6", None).source == "v6"
    repo = GitFixture(tmp_path / "repo")
    repo.write(".toki/config.toml", 'extends = "v6"\n')
    assert cli._config_of(None, repo.root).config.version == "v6"


def test_the_cpu_config_is_v6_but_for_its_model_instruction_and_cut() -> None:
    from dataclasses import asdict

    from toki.adapters.files import load_shipped_config

    v6, cpu = asdict(load_shipped_config("v6")), asdict(load_shipped_config("v6-cpu"))
    assert {k: cpu[k] for k in v6 if v6[k] != cpu[k]} == {
        "version": "v6-cpu",
        "embedding_model": "Alibaba-NLP/gte-modernbert-base",
        "embedding_instruction": "",
        "embedding_threshold": 0.75,
    }


def test_the_cpu_only_torch_is_read_from_the_installed_version(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from importlib import metadata

    from toki.adapters import files

    def missing(name: str) -> str:
        raise metadata.PackageNotFoundError(name)

    for found, cpu_only in (("2.16.0+cpu", True), ("2.16.0", False), ("2.16.0+cu132", False)):
        monkeypatch.setattr(files.metadata, "version", lambda name, v=found: v)
        assert files.torch_is_cpu_only() is cpu_only
    monkeypatch.setattr(files.metadata, "version", missing)
    assert files.torch_is_cpu_only() is False
    # An install cut off part way: a dist-info folder with no METADATA gives None, or raises.
    monkeypatch.setattr(files.metadata, "version", lambda name: None)
    assert files.torch_is_cpu_only() is False
    monkeypatch.setattr(files.metadata, "version", lambda name: {}["Version"])
    assert files.torch_is_cpu_only() is False


def test_shipped_v0_config_equals_the_built_in_defaults() -> None:
    from toki.adapters.files import load_config

    assert load_config(CONFIGS / "v0.toml") == Config("v0")


def test_shipped_v1_config_pins_every_phase_0_choice() -> None:
    from toki.adapters.files import load_config
    from toki.model import Representation, TransformKind

    # A changed value needs a new version (N4), so the whole config is pinned here.
    assert load_config(CONFIGS / "v1.toml") == Config(
        "v1",
        representation=Representation.ORIGINAL,
        embedding_model="Qwen/Qwen3-Embedding-0.6B",
        transform=TransformKind.NONE,
        embedding_threshold=0.65,
        alignment_enabled=False,
        alignment_tau=0.7,
        time_budget_s=1800.0,
    )


def test_shipped_v2_config_is_v1_with_hash_proof_and_p4() -> None:
    from toki.adapters.files import load_config

    # ADR-0036, decision 11: the hash setting, the cap and p4 together, nothing else changed
    # (p4 is a judge key, ignored since ADR-0027).
    v1 = load_config(CONFIGS / "v1.toml")
    assert load_config(CONFIGS / "v2.toml") == dataclasses.replace(
        v1, version="v2", hash_min_nodes=30, hash_max_pairs=3
    )


def test_shipped_v3_config_is_v2_with_python_globs_and_p5() -> None:
    # v3 appends Python globs to v2's exclude_globs and changes the prompt (a judge key,
    # ignored since ADR-0027), nothing else.
    v2 = load_config(CONFIGS / "v2.toml")
    v3 = load_config(CONFIGS / "v3.toml")
    assert v3.exclude_globs[: len(v2.exclude_globs)] == v2.exclude_globs
    assert dataclasses.replace(v3, version="v2", exclude_globs=v2.exclude_globs) == v2
    # A glob matches a path in full, so one ending in .py or .pyi drops no TypeScript file.
    added = v3.exclude_globs[len(v2.exclude_globs) :]
    assert all(g.endswith((".py", ".pyi")) for g in added)


def test_shipped_v4_config_is_v3_with_the_instruction_and_its_cut() -> None:
    # v4 sets the embedding instruction (2026-12-07-e4-embedding-instruction) and the cut chosen
    # under it (2026-12-08-phase1-v4-cut), nothing else changed.
    v3 = load_config(CONFIGS / "v3.toml")
    assert load_config(CONFIGS / "v4.toml") == dataclasses.replace(
        v3,
        version="v4",
        embedding_instruction=(
            "Given a piece of code, retrieve code that implements the same behaviour"
        ),
        embedding_threshold=0.70,
    )


def test_v3_drops_python_tests_and_stubs_and_no_typescript_file_v2_keeps() -> None:
    from toki.model import path_excluded

    v2 = load_config(CONFIGS / "v2.toml").exclude_globs
    v3 = load_config(CONFIGS / "v3.toml").exclude_globs
    dropped = ["src/test_a.py", "src/a_test.py", "src/conftest.py", "app/migrations/0001.py"]
    dropped += ["src/a_pb2.py", "src/a_pb2_grpc.py", "src/a.pyi", ".venv/lib/x.py"]
    dropped += ["venv/x.py", "lib/site-packages/x.py", "build/lib/toki/x.py"]
    kept = ["src/toki/cli.py", "src/toki/stages/embed.py", "src/testing.py"]
    for path in dropped:
        assert path_excluded(path, v3) and not path_excluded(path, v2), path
    for path in kept:
        assert not path_excluded(path, v3), path
    typescript = ["src/migrations/1.ts", "build/x.ts", "src/test_a.ts", "conftest.ts"]
    typescript += ["venv/x.ts", "src/a_pb2.ts", "src/a.ts", "src/a.test.ts", "src/a.d.ts"]
    for path in typescript:
        assert path_excluded(path, v3) == path_excluded(path, v2), path


# v4's two globs and what v5 puts in their place (2026-12-10-phase1-v5-globs).
V4_BROAD = ("**/migrations/**/*.py", "**/build/**/*.py")
V5_NARROW = (
    "**/migrations/0*.py",
    "**/migrations/versions/**/*.py",
    "**/build/lib/**/*.py",
    "**/build/lib.*/**/*.py",
    "**/build/bdist.*/**/*.py",
)


def test_shipped_v5_config_is_v4_with_narrower_build_and_migrations_globs() -> None:
    v4 = load_config(CONFIGS / "v4.toml")
    v5 = load_config(CONFIGS / "v5.toml")
    assert set(v4.exclude_globs) - set(v5.exclude_globs) == set(V4_BROAD)
    assert set(v5.exclude_globs) - set(v4.exclude_globs) == set(V5_NARROW)
    assert dataclasses.replace(v5, version="v4", exclude_globs=v4.exclude_globs) == v4


def test_shipped_v6_config_is_v5_without_its_judge_keys() -> None:
    """ADR-0035, decision 11; the cut stays 0.70 (2026-12-14-phase1-v6-cut)."""
    import tomllib

    from toki.model import JUDGE_KEYS

    v5_text = tomllib.loads((CONFIGS / "v5.toml").read_text(encoding="utf-8"))
    v6_text = tomllib.loads((CONFIGS / "v6.toml").read_text(encoding="utf-8"))
    assert set(v5_text) - set(v6_text) == JUDGE_KEYS - {"sweep_judge_budget"}  # v5 left it out
    assert not JUDGE_KEYS & set(v6_text)
    v6 = load_config(CONFIGS / "v6.toml")
    assert v6.embedding_threshold == 0.70
    assert dataclasses.replace(v6, version="v5") == load_config(CONFIGS / "v5.toml")


def test_v5_keeps_a_build_package_and_migration_code_and_drops_their_output() -> None:
    from toki.model import path_excluded

    v4 = load_config(CONFIGS / "v4.toml").exclude_globs
    v5 = load_config(CONFIGS / "v5.toml").exclude_globs
    kept = ["src/build/env.py", "django/db/migrations/executor.py", "app/migrations/__init__.py"]
    for path in kept:
        assert path_excluded(path, v4) and not path_excluded(path, v5), path
    dropped = ["app/migrations/0001_initial.py", "db/migrations/versions/ab12_add.py"]
    dropped += ["build/lib/toki/x.py", "build/lib.linux-x86_64-cpython-312/x.py"]
    dropped += ["pkg/build/bdist.linux-x86_64/x.py"]
    for path in dropped:
        assert path_excluded(path, v5), path
    # Each narrow glob matches only what the broad one it replaces did: v5 keeps every file v4
    # keeps.
    for path in ["src/a.py", "build/x.ts", "src/migrations/1.ts"]:
        assert not path_excluded(path, v4) and not path_excluded(path, v5), path


def test_instructions_prints_the_shipped_section(capsys: pytest.CaptureFixture[str]) -> None:
    """ADR-0042 d2: when to run `toki check`, that it only reports, to follow the rules it
    prints, what to do when it prints none, that the model decides and acts, and what it
    reports (ADR-0044 d5); short, and none of the decision rules."""
    assert cli.main(["instructions"]) == 0
    out, err = capsys.readouterr()
    assert out == (CONFIGS.parent / "instructions.md").read_text(encoding="utf-8")
    assert err == ""
    # A blank line first, so `>> CLAUDE.md` starts a heading even after a last line with no newline.
    assert out.startswith("\n## Duplicate check (toki)\n") and out.endswith("\n")
    assert len(out.strip("\n").splitlines()) <= 25
    prose = " ".join(out.split())
    for needed in (
        "start `toki check`",
        "--main <branch>",
        "It reports only",
        "Never commit, or treat the branch as blocked or cleared, because of it.",
        "`toki check: failed` or `toki check: not checked`",
        "`compared with` line",
        "follow those rules",
        "`toki instructions --decide`",
        "older than this section",
        "a code change included, is your decision; the user need not review them",
        "Report what you changed because of a finding",
    ):
        assert needed in prose, needed
    for rule in ("Keep both is the default", "git log -L", "--agent", "Families"):
        assert rule not in out
    for barred in ("the judge", "judge's", "verdict", "scope", "Anthropic"):
        assert barred not in out


def test_instructions_decide_prints_the_shipped_rules(capsys: pytest.CaptureFixture[str]) -> None:
    """ADR-0042 d3, ADR-0044 d1 to d4: the decision rules alone; keep by default, the two
    conditions, the history question, acting without a yes, both `toki answer` forms and the
    report."""
    assert cli.main(["instructions", "--decide"]) == 0
    out, err = capsys.readouterr()
    assert out == (CONFIGS.parent / "deciding.md").read_text(encoding="utf-8")
    assert err == "" and out.endswith("\n") and "## Duplicate check" not in out
    prose = " ".join(out.split())
    for needed in (
        "Decide each finding",
        "Keep both is the default.",
        "Choose reuse or extract only when both hold, with evidence",
        "Decide each finding on its pair.",
        "you may extract that part, when (1) and (2) hold for the part",
        "you may make one abstraction for the family, but only when both hold",
        "toki asks for no one's yes",
        "this repository's own rules on changes, tests, commits and merges, hold",
        "run the tests that cover what it touched",
        "do not ask the user to go through the findings",
        "git log -L <start>,<end>:<file> <base>",
        "Say what you could not verify.",
        "toki answer <finding> --agent --decision reuse|extract|keep",
        "toki answer <finding> copy|not-copy",
        "List each finding you changed code for",
    ):
        assert needed in prose, needed
    # ADR-0035 d2: findings are facts; ADR-0034 d2: no command sends code to a model.
    assert "without the user's yes" not in prose
    for fact in ("compared with", "proof", "cosine <score> (<model>)", "company:"):
        assert fact in out
    for barred in ("the judge", "judge's", "verdict", "scope", "Anthropic"):
        assert barred not in out
    # The decisions the rules name are the ones `toki answer --decision` accepts.
    assert "|".join(commands.DECISIONS) in out


@pytest.mark.parametrize("extra", [[], ["--decide"]])
def test_the_instruction_texts_name_no_checkout_and_no_harness(
    extra: list[str], capsys: pytest.CaptureFixture[str]
) -> None:
    """A6: the installed command only, so the texts fit any repository on any machine."""
    cli.main(["instructions", *extra])
    out = capsys.readouterr().out
    for barred in ("~/", "/home/", "Projects", ".venv", "scripts/", "review.py", "uv run"):
        assert barred not in out
    for barred in ("yotamake", "yotate", "harness", "/simplify", "plugin"):
        assert barred not in out.lower()


def sweep(s: dict[str, str], rev: str, *extra: str) -> int:
    args = ["sweep", "-C", s["repo"], "--rev", rev, "--home", s["home"], "--config", s["config"]]
    return cli.main([*args, "--out", s["sweep_out"], *extra])


def test_the_sweep_report_records_the_config_overrides(
    setup: dict[str, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """ADR-0039 d6: a file that extends a shipped config (here t1, standing in for v2)."""
    t1 = load_config(Path(setup["config"]))
    monkeypatch.setattr(files, "load_shipped_config", lambda name: t1)
    Path(setup["config"]).write_text('extends = "v2"\ntime_budget_s = 60\n')
    assert sweep(setup, setup["head"]) == 0
    report = json.loads(Path(setup["sweep_out"]).read_text())
    keys = list(report)
    assert report["config_version"] == "t1"
    assert report["config_overrides"] == {"time_budget_s": 60}
    assert keys.index("config_overrides") == keys.index("config_version") + 1


def test_sweep_reuses_the_build_a_check_made_and_builds_one_otherwise(
    setup: dict[str, str], counted_builds: CountedBuilds
) -> None:
    """A2: one build serves the check of a base and the sweep of that commit."""
    commits = counted_builds.commits
    assert check(setup) == 0
    (made,) = builds(setup["data"])
    commits.clear()
    assert sweep(setup, setup["base"]) == 0
    assert commits == [] and builds(setup["data"]) == [made]
    assert sweep(setup, setup["head"]) == 0
    assert commits == [setup["head"]] and len(builds(setup["data"])) == 2


def test_sweep_says_when_pruning_after_its_build_failed(
    setup: dict[str, str], prune_fails: None, capsys: pytest.CaptureFixture[str]
) -> None:
    assert sweep(setup, setup["head"]) == 0
    err = capsys.readouterr().err
    assert "toki sweep: indexed, but old indexes were not deleted" in err and "locked" in err
    assert "locked" in json.loads(Path(setup["sweep_out"]).read_text())["prune_error"]


def test_sweep_of_a_commit_with_nothing_to_index_reports_no_group(
    setup: dict[str, str], tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    empty = GitFixture(tmp_path / "empty")
    empty.write("README.md", "No code here.\n")
    rev = empty.commit("docs")
    assert sweep({**setup, "repo": str(empty.root)}, rev) == 0
    report = json.loads(Path(setup["sweep_out"]).read_text())
    assert (report["built"], report["groups"]) == ({"function": 0, "block": 0}, [])
    out, err = capsys.readouterr()
    assert out.startswith(f"toki sweep: nothing to sweep: {rev[:12]} has no function large enough")
    assert err == build_line("sweep", rev[:12])  # the first line says it, once


def test_a_sweep_report_that_cannot_be_written_says_it_failed(
    setup: dict[str, str], tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The report is still printed, its status `failed` and the reason in `error`."""
    blocker = tmp_path / "a-file"
    blocker.write_text("")
    s = {**setup, "sweep_out": str(blocker / "sweep.json")}
    assert sweep(s, setup["head"], "--json") == 1
    out, err = capsys.readouterr()
    doc = json.loads(out)
    assert doc["status"] == "failed" and doc["error"] == err.strip().splitlines()[-1]
    assert doc["error"].startswith(f"toki sweep: cannot write {blocker / 'sweep.json'} (")
    assert doc["error"].endswith("; give --out a path you can write")
    assert "groups" in doc
    assert sweep(s, setup["head"]) == 1
    assert capsys.readouterr().out.startswith("toki sweep: cannot write ")


def test_two_first_builds_of_one_key_at_once_build_once(
    setup: dict[str, str], fast_poll: None, counted_builds: CountedBuilds
) -> None:
    """A4: the second waits on the key's lock, then uses the first's build. The build goes
    on only once the other run has started waiting, so the two certainly overlap."""
    other_waits = threading.Event()

    def hold() -> None:
        if not other_waits.wait(timeout=30):
            raise TimeoutError("the other run never waited on the key's lock")

    counted_builds.before = hold
    config = read_config(setup["config"]).config
    repo, data = Path(setup["repo"]), Path(setup["data"])
    results: list[pipeline.IndexResult] = []

    def run() -> None:
        results.append(
            pipeline.run_index(repo, data, config, setup["base"], waiting=other_waits.set)
        )

    threads = [threading.Thread(target=run) for _ in range(2)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=30)
    assert counted_builds.commits == [setup["base"]] and len(results) == 2
    assert {r.info.build for r in results} == set(builds(setup["data"]))
    assert sorted(r.reused for r in results) == [False, True]
    # The builder prunes only if the other run had let go of the lock by then; a rebuild
    # alone prunes the first build, and the key lock goes with it.
    counted_builds.before = None
    rebuilt = pipeline.run_index(repo, data, config, setup["base"], rebuild=True)
    assert rebuilt.builds_pruned == 1 and builds(setup["data"]) == [rebuilt.info.build]
    assert list((data / "locks").iterdir()) == []


def test_the_global_options_go_before_the_command_or_after_it(
    setup: dict[str, str], capsys: pytest.CaptureFixture[str]
) -> None:
    """A3: one home for every command, whichever side of it `-C`, `--home` and `--config` are."""
    where = ["-C", setup["repo"], "--home", setup["home"], "--config", setup["config"]]
    assert cli.main([*where, "--json", "index", "--rev", setup["base"]]) == 0
    before = json.loads(capsys.readouterr().out)
    assert cli.main(["index", "--rev", setup["base"], *where, "--json"]) == 0
    after = json.loads(capsys.readouterr().out)
    assert after["reused"] and after["build"] == before["build"]
    assert builds(setup["data"]) == [before["build"]]
    # One after the command overrides one before it.
    assert cli.main(["--config", "v9", "index", "--rev", setup["base"], *where]) == 0


@pytest.mark.parametrize(
    "argv",
    [
        ["index", "--data", "d"],
        ["index", "."],
        ["sweep", "--data", "d"],
        ["sweep", "."],
        ["check", "."],
        ["index", "--if-missing"],
    ],
)
def test_no_command_takes_a_data_directory_or_a_repository_argument(argv: list[str]) -> None:
    """A3 (D11): `--home` and `-C` name them, for every command."""
    assert cli.main(argv) == 2


@pytest.mark.parametrize("command", ["check", "history", "index", "sweep"])
def test_a_home_inside_tokis_checkout_is_a_bad_command_line(
    setup: dict[str, str],
    command: str,
    capsys: pytest.CaptureFixture[str],
    toki_checkout: Path,
) -> None:
    """ADR-0043, decision 1: exit 2 for every command, `check` too, and nothing written."""
    inside = str(toki_checkout / ".home")
    argv = [command, "-C", setup["repo"], "--home", inside, "--config", setup["config"]]
    assert cli.main(argv) == 2
    out, err = capsys.readouterr()
    assert out == "" and err.startswith(f"toki {command}: bad home: the home ")
    assert "inside toki's checkout" in err and "--home or TOKI_HOME" in err
    assert not Path(inside).exists()


def test_toki_alone_prints_a_start_guide_and_exits_0(capsys: pytest.CaptureFixture[str]) -> None:
    """A15: what to run first, and that no command sends code to a model (ADR-0034)."""
    assert cli.main([]) == 0
    out, err = capsys.readouterr()
    assert out == cli.START_GUIDE and err == ""
    for needed in ("toki check", "toki sweep", "toki history", "-C PATH", "--help"):
        assert needed in out
    assert "send code\nonly to the embedding model" in out
    assert "ADR" not in out


def test_json_covers_toki_alone_and_a_command_line_argparse_refuses(
    capsys: pytest.CaptureFixture[str],
) -> None:
    assert cli.main(["--json"]) == 0
    assert json.loads(capsys.readouterr().out) == {"status": "ok", "guide": cli.START_GUIDE}
    assert cli.main(["check", "--commits", "main", "--json"]) == 2
    out, err = capsys.readouterr()
    error = "toki check: error: argument --commits: not two commits as A..B: 'main'"
    assert json.loads(out) == {"status": "bad_command_line", "error": error}
    assert err.startswith("usage: toki check ") and err.endswith(error + "\n")
    assert cli.main(["check", "--commits", "main"]) == 2
    assert capsys.readouterr().out == ""


@pytest.mark.parametrize(
    "command", [None, "check", "history", "answer", "index", "sweep", "instructions"]
)
def test_help_lists_exit_codes_and_examples_and_no_adr(
    command: str | None, capsys: pytest.CaptureFixture[str]
) -> None:
    """A10, A15: each command's help ends with examples, then the exit codes."""
    with pytest.raises(SystemExit) as e:
        cli.main([*([command] if command else []), "--help"])
    assert e.value.code == 0
    out = capsys.readouterr().out
    for barred in ("ADR", "F4", "N6", "D11"):
        assert barred not in out
    assert "Exit codes: 0 " in out
    if command is not None:
        assert "\nExamples:\n  toki " in out
        assert out.index("Examples:") < out.index("Exit codes:")
    if command == "check":
        assert "0 after any valid command line" in out


def test_each_command_prints_text_or_one_json_document(
    setup: dict[str, str], capsys: pytest.CaptureFixture[str]
) -> None:
    """A7: text by default, the outcome first; with `--json` one document, the outcome in
    `status`."""
    where = ["-C", setup["repo"], "--home", setup["home"], "--config", setup["config"]]
    assert check(setup) == 0
    first = capsys.readouterr().out.splitlines()[0]
    assert first == "toki check: 1 finding"
    assert check(setup, "--json") == 0
    doc = json.loads(capsys.readouterr().out)
    assert (doc["status"], doc["base"], doc["failure"]) == ("ok", setup["base"], None)
    assert doc["config_version"] == "t1"
    assert doc["findings"][0]["kind"] == "cosine" and "findings.json" in doc["saved"]

    assert cli.main(["history", *where]) == 0
    assert capsys.readouterr().out.startswith("toki history: config t1, ")
    assert cli.main(["history", *where, "--json"]) == 0
    doc = json.loads(capsys.readouterr().out)
    assert (doc["status"], doc["config"], doc["runs"]["total"]) == ("ok", "t1", 2)

    assert cli.main(["index", "--rev", setup["base"], *where]) == 0
    reused = f"toki index: {setup['base'][:12]} is already indexed (2 functions and 2 blocks)"
    assert capsys.readouterr().out.startswith(reused)
    assert cli.main(["index", "--rev", setup["base"], "--rebuild", *where]) == 0
    built = f"toki index: indexed {setup['base'][:12]}: 2 functions and 2 blocks from 2 files in "
    assert capsys.readouterr().out.startswith(built)

    assert cli.main(["sweep", "--rev", setup["head"], *where]) == 0
    assert capsys.readouterr().out.startswith("toki sweep: ")
    out = Path(setup["sweep_out"])
    assert cli.main(["sweep", "--rev", setup["head"], *where, "--json", "--out", str(out)]) == 0
    printed = json.loads(capsys.readouterr().out)
    assert printed["status"] == "ok" and printed == json.loads(out.read_text())


def test_a_failure_with_json_is_one_document_too(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert cli.main(["history", "-C", str(tmp_path), "--home", str(tmp_path / "h"), "--json"]) == 2
    out, err = capsys.readouterr()
    assert json.loads(out) == {"status": "bad_command_line", "error": err.strip()}
    assert err.startswith(f"toki history: {tmp_path} is not in a git repository: ")


def test_the_outcome_is_coloured_on_a_terminal_unless_no_color(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    text = "toki check: none\nRun saved in …"
    monkeypatch.delenv("NO_COLOR", raising=False)
    monkeypatch.setattr(sys, "stdout", Terminal())
    assert cli._painted(text, "good") == "\033[32mtoki check: none\033[0m\nRun saved in …"
    monkeypatch.setenv("NO_COLOR", "1")
    assert cli._painted(text, "good") == text
    monkeypatch.delenv("NO_COLOR")
    monkeypatch.setattr(sys, "stdout", io.StringIO())
    assert cli._painted(text, "good") == text


def build_line(command: str, of: str) -> str:
    """The one line a command prints on stderr when it starts a new index build of `of`."""
    return f"toki {command}: making an index of {of}, which can take a few minutes\n"


@pytest.mark.parametrize(("terminal", "as_json"), [(True, False), (True, True), (False, False)])
def test_progress_shows_on_a_terminal_and_a_first_build_says_so_anywhere(
    setup: dict[str, str], monkeypatch: pytest.MonkeyPatch, terminal: bool, as_json: bool
) -> None:
    """A8: the steps on a terminal, redrawn in one line and cleared at the end; with `--json`
    or off a terminal, only the one plain line a first build prints (ADR-0039, d4; ADR-0033, d6).
    The embedder shows its download bars only when the progress line shows."""
    bars: list[bool | None] = []

    def embedder(config: Config, show_bars: bool | None = None) -> FakeEmbedder:
        bars.append(show_bars)
        return FakeEmbedder()

    monkeypatch.setattr(pipeline, "make_embedder", embedder)
    err = Terminal() if terminal else io.StringIO()
    monkeypatch.setattr(sys, "stderr", err)
    assert check(setup, *(["--json"] if as_json else [])) == 0
    said = err.getvalue()
    line = build_line("check", setup["base"][:12])
    if terminal and not as_json:
        assert said.count(line) == 1 and said.endswith("\r\033[K")
        steps = ["loading the embedding model", "reading files 1 of 2", "embedding code"]
        assert all(f"\r\033[Ktoki check: {step}" in said for step in steps)
        assert said.index(steps[0]) < said.index(line) < said.index(steps[1])
    else:
        assert said == line
    assert bars == [terminal and not as_json]


def test_a_sweep_report_gets_the_mode_of_a_file_of_ones_own(tmp_path: Path) -> None:
    """F54: `sweep --out` writes the mode the umask gives a new file, not the home's user-only
    one, and keeps the mode of a file it replaces."""
    umask = os.umask(0o022)
    try:
        new, kept = tmp_path / "new" / "sweep.json", tmp_path / "kept.json"
        kept.write_text("{}")
        kept.chmod(0o640)
        files.write_report(new, {"status": "ok"})
        files.write_report(kept, {"status": "ok"})
    finally:
        os.umask(umask)
    assert (new.stat().st_mode & 0o777, kept.stat().st_mode & 0o777) == (0o644, 0o640)
    assert json.loads(new.read_text()) == {"status": "ok"}
