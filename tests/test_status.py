"""`toki status` (A12): real git and SQLite; the embedder's readiness faked, so no model is
loaded and nothing is called. There is no judge to report (ADR-0035, A8)."""

import json
import os
import sqlite3
from pathlib import Path
from typing import Any

import pytest
from fakes import FakeEmbedder, FakeParser
from fixtures import GitFixture
from test_check import CONFIG
from test_pipeline import SUM_PRICES

from toki import cli, commands, pipeline
from toki.adapters import hf_embedder, home
from toki.model import Config


class Repo:
    def __init__(self, tmp: Path) -> None:
        self.fx = GitFixture(tmp / "repo")
        self.fx.write("src/cart/total.ts", SUM_PRICES)
        self.base = self.fx.commit("base")
        self.home = tmp / "home"
        self.config = tmp / "t1.toml"
        self.config.write_text(CONFIG)

    def args(self, *extra: str) -> list[str]:
        where = ["-C", str(self.fx.root), "--home", str(self.home), "--config", str(self.config)]
        return [*where, *extra]

    def status(self, *extra: str) -> int:
        return cli.main(["status", *self.args(*extra)])

    def document(self, capsys: pytest.CaptureFixture[str], *extra: str) -> tuple[int, Any]:
        code = self.status("--json", *extra)
        return code, json.loads(capsys.readouterr().out)

    def data(self) -> Path:
        return home.repo_home_for(self.fx.root, self.home, create=False)[1] / "data"


@pytest.fixture
def repo(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, fake_embedder: None) -> Repo:
    """A repository whose embedder looks ready, and which fails the test if status makes an
    embedder."""

    def made(*_: object, **__: object) -> None:
        raise AssertionError("toki status made an embedder")

    monkeypatch.setattr(pipeline, "make_embedder", made)
    monkeypatch.setattr(pipeline, "embedder_readiness", lambda config: (True, None))
    return Repo(tmp_path)


def test_a_ready_repository_reports_each_thing_and_no_judge_or_anthropic(
    repo: Repo, capsys: pytest.CaptureFixture[str]
) -> None:
    assert repo.status() == 0
    out = capsys.readouterr().out
    assert out.startswith("toki status: ready")
    for label in ("repository:", "main branch:", "config:", "home:", "index:"):
        assert f"\n  {label}" in out
    words = " ".join(out.split())  # long lines wrap
    assert "not made yet" in words and "none made yet" in words
    assert "judge" not in words and "Anthropic" not in words  # A8; ADR-0034, decision 2

    code, document = repo.document(capsys)
    assert code == 0 and document["status"] == "ok"
    assert document["repository"] == str(repo.fx.root)
    assert "judge_sends_code_to" not in document
    items = document["items"]
    assert list(items) == [
        "repository",
        "main_branch",
        "config",
        "home",
        "index",
        "embedding_model",
        "source_roots",
    ]
    assert items["repository"]["found"] == f"{repo.fx.root}, branch main at {repo.base[:12]}"
    assert items["main_branch"]["found"] == f"main; your work is compared with {repo.base[:12]}"
    assert items["config"]["found"] == f"t1, from {repo.config}"
    assert items["source_roots"]["problem"] is None  # v0's defaults name src
    assert all(i["problem"] is None for i in items.values())
    assert not repo.home.exists()  # it writes nothing


def test_it_says_whether_the_index_the_work_is_compared_with_is_built(
    repo: Repo, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(pipeline, "make_embedder", lambda config, **_: FakeEmbedder())
    monkeypatch.setattr(pipeline, "make_parser", FakeParser)
    assert cli.main(["index", *repo.args("--rev", "main")]) == 0
    capsys.readouterr()
    before = _files(repo.data())

    _, document = repo.document(capsys)
    assert document["items"]["index"]["found"] == (
        f"1 index in {repo.data()}; the commit your work is compared with has one"
    )
    assert _files(repo.data()) == before  # the store only read

    repo.fx.write("src/b.ts", "export const b = 2;\n")
    repo.fx.commit("more")
    repo.fx._git("checkout", "-q", "-b", "other")
    repo.fx._git("branch", "-f", "main", "HEAD")
    _, document = repo.document(capsys)
    assert "none yet of" in document["items"]["index"]["found"]
    assert "the next check makes it" in document["items"]["index"]["found"]


def _files(data: Path) -> dict[str, bytes]:
    """The files under `data` and what they hold, but SQLite's own `-wal` and `-shm` beside the
    store, which a reader may leave."""
    return {
        str(p.relative_to(data)): p.read_bytes()
        for p in sorted(data.rglob("*"))
        if p.is_file() and not p.name.endswith(("-wal", "-shm"))
    }


def test_a_store_of_another_schema_is_reported_with_how_to_delete_it(
    repo: Repo, capsys: pytest.CaptureFixture[str]
) -> None:
    data = repo.data()
    data.mkdir(parents=True)
    with sqlite3.connect(data / "store.sqlite") as conn:
        conn.execute("CREATE TABLE schema_version (version INTEGER NOT NULL)")
        conn.execute("INSERT INTO schema_version VALUES (1)")
    conn.close()
    code, document = repo.document(capsys)
    assert code == 0 and document["status"] == "problems"
    index = document["items"]["index"]
    assert index["found"] == f"the store in {data} cannot be used"
    assert "format version 1" in index["problem"] and index["problem"].endswith("store.sqlite-shm`")


def test_no_main_branch_is_a_problem_that_names_main(
    repo: Repo, capsys: pytest.CaptureFixture[str]
) -> None:
    repo.fx._git("branch", "-m", "main", "trunk")
    code, document = repo.document(capsys)
    main = document["items"]["main_branch"]
    assert code == 0 and main["found"] == "not found"
    assert main["problem"].endswith(
        "with --main, or save it as `main` under [repository] in .toki/config.toml"
    )

    code, document = repo.document(capsys, "--main", "trunk")
    assert code == 0 and document["status"] == "ok"
    assert document["items"]["main_branch"]["found"].startswith("trunk; ")


def test_the_main_branch_the_repositorys_config_saves_is_used_without_main(
    repo: Repo, capsys: pytest.CaptureFixture[str]
) -> None:
    repo.fx._git("branch", "-m", "main", "trunk")
    repo.fx.write(".toki/config.toml", 'extends = "v2"\n\n[repository]\nmain = "trunk"\n')
    code, document = repo.document(capsys)  # its --config names another config: still read
    assert code == 0 and document["items"]["main_branch"]["found"].startswith("trunk; ")
    code, document = repo.document(capsys, "--main", "nowhere")  # --main comes first
    assert document["items"]["main_branch"]["problem"].startswith("no main branch 'nowhere'")


def test_status_text_never_splits_a_path_so_a_command_can_be_copied() -> None:
    path = "/tmp/claude-0/s/0123456789/home/shop-9ac68a78/data/store.sqlite-wal"
    item = commands.StatusItem("index", "cannot be used", f"to delete it: rm -f {path} {path}")
    text = cli._status_text(commands.Status(Path("/r"), (item,), bad_setup=False))
    assert all(path in line for line in text.splitlines()[-2:])


def test_a_bad_config_or_a_refused_home_is_reported_with_the_rest_and_exits_2(
    repo: Repo, capsys: pytest.CaptureFixture[str], toki_checkout: Path
) -> None:
    repo.config.write_text('version = "t1"\ntop_k = 0\n')
    code, document = repo.document(capsys)
    assert code == 2 and document["status"] == "problems"
    config = document["items"]["config"]
    assert config["found"] == "cannot be read"
    assert config["problem"].endswith("fix it, or name another with --config")
    assert "home" in document["items"] and "embedding_model" not in document["items"]

    repo.config.write_text(CONFIG)
    code, document = repo.document(capsys, "--home", str(toki_checkout / "h"))
    assert code == 2 and document["items"]["home"]["problem"].endswith("--home or TOKI_HOME")
    assert "index" not in document["items"]


@pytest.mark.skipif(os.geteuid() == 0, reason="root writes in any folder")
def test_a_home_that_cannot_be_written_is_a_problem_not_ready(
    repo: Repo, capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    """The walk-through: a home in a folder this user cannot write was "ready", and "the first
    check makes it", and the first check then failed."""
    locked = tmp_path / "locked"
    locked.mkdir(mode=0o555)
    try:
        code, document = repo.document(capsys, "--home", str(locked))
    finally:
        locked.chmod(0o755)
    item = document["items"]["home"]
    assert (code, document["status"]) == (0, "problems")
    assert item["found"].endswith(", not made yet")
    assert item["problem"] == (
        f"{locked} cannot be written, so a check cannot save its index or runs there; make it"
        " writable, or name another home with --home or TOKI_HOME"
    )


def test_a_repositorys_own_config_is_named_with_what_it_sets(
    repo: Repo, capsys: pytest.CaptureFixture[str]
) -> None:
    repo.fx.write(".toki/config.toml", 'extends = "v2"\nsource_roots = ["lib"]\n')
    code = cli.main(["status", "--json", "-C", str(repo.fx.root), "--home", str(repo.home)])
    items = json.loads(capsys.readouterr().out)["items"]
    assert code == 0
    assert items["config"]["found"] == (
        'v2, from the repository\'s .toki/config.toml; it sets source_roots = ["lib"]'
    )
    roots = items["source_roots"]
    assert roots["found"] == "lib: 0 of the 1 file at HEAD are under them"
    assert "name this repository's source folders in source_roots" in roots["problem"]

    _, document = repo.document(capsys)  # --config names another
    assert document["items"]["config"]["found"] == (
        f"t1, from {repo.config}; the repository's .toki/config.toml is not used, as --config"
        " names another"
    )


def test_a_judge_key_in_the_repositorys_config_is_a_problem_in_status_and_setup(
    repo: Repo, capsys: pytest.CaptureFixture[str]
) -> None:
    """ADR-0035, decision 11: the warning reaches `status --json` and `setup`, not only stderr."""
    repo.fx.write(".toki/config.toml", 'extends = "v6"\njudge_backend = "api"\n')
    where = ["-C", str(repo.fx.root), "--home", str(repo.home)]
    cli.main(["status", "--json", *where])
    out = capsys.readouterr()
    problem = json.loads(out.out)["items"]["config"]["problem"]
    assert "sets judge_backend, which toki no longer uses" in problem and problem.endswith(
        "delete the line"
    )
    assert "judge_backend" not in out.err  # said once, in the item
    cli.main(["setup", "--json", "--yes", *where])
    checks = json.loads(capsys.readouterr().out)["checks"]
    assert "sets judge_backend, which toki no longer uses" in checks["items"]["config"]["problem"]


def test_it_counts_the_files_toki_parses_and_says_when_none_is_under_the_roots(
    repo: Repo, capsys: pytest.CaptureFixture[str]
) -> None:
    """A4: a file under the roots counts when a parser reads it and exclude_globs keeps it."""
    repo.fx.write("src/cart/total.py", "def total(items):\n    return sum(items)\n")
    repo.fx.write("src/cart/total.test.ts", "export const t = 1;\n")  # tests are left out
    repo.fx.write("src/notes.md", "Notes.\n")
    repo.fx.commit("more")
    _, document = repo.document(capsys)
    roots = document["items"]["source_roots"]
    assert roots == {
        "found": "src: 4 of the 4 files at HEAD are under them, 2 of them in a language toki reads",
        "problem": None,
    }

    repo.fx.delete("src/cart/total.ts")
    repo.fx.delete("src/cart/total.py")
    repo.fx.commit("no code")
    code, document = repo.document(capsys)
    roots = document["items"]["source_roots"]
    assert code == 0 and document["status"] == "problems"
    assert roots["found"] == (
        "src: 2 of the 2 files at HEAD are under them, 0 of them in a language toki reads"
    )
    # toki parses the test file, but a glob drops it: the problem names the glob.
    assert roots["problem"].startswith(
        "exclude_globs drops every file at HEAD that toki reads, by **/*.test.* (1 file), so"
        " a check has nothing to compare your work with. If they are your code, set"
        " exclude_globs in the repository's .toki/config.toml so that it keeps them"
    )


def test_outside_a_repository_it_exits_2(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert cli.main(["status", "-C", str(tmp_path)]) == 2
    assert "is not in a git repository" in capsys.readouterr().err


def test_a_repository_with_no_commit_says_to_commit_first(
    tmp_path: Path, repo: Repo, capsys: pytest.CaptureFixture[str]
) -> None:
    empty = GitFixture(tmp_path / "empty")
    code = cli.main(["status", "--json", "-C", str(empty.root), "--home", str(repo.home)])
    items = json.loads(capsys.readouterr().out)["items"]
    assert code == 0 and items["repository"]["problem"].endswith("commit some code first")
    assert "source_roots" not in items


def test_embedder_readiness_looks_at_the_cache_and_loads_nothing(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _, unknown = pipeline.embedder_readiness(Config("t1", embedding_model="nosuch/model"))
    assert unknown is not None and "unknown model" in unknown
    looked: list[str] = []
    monkeypatch.setattr(hf_embedder, "weights_cached", lambda model: looked.append(model) or False)
    assert pipeline.embedder_readiness(Config("t1")) == (False, None)
    assert looked == [Config("t1").embedding_model]
    monkeypatch.delenv("VOYAGE_API_KEY", raising=False)
    downloaded, problem = pipeline.embedder_readiness(Config("t1", embedding_model="voyage-code-3"))
    assert downloaded is None and problem is not None and "VOYAGE_API_KEY" in problem


def test_embedder_readiness_names_an_instruction_the_model_cannot_take(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A4: a model with no instruction format refuses one before anything loads."""
    monkeypatch.setattr(hf_embedder, "weights_cached", lambda model: True)
    task = "Find code that does the same."
    downloaded, problem = pipeline.embedder_readiness(
        Config("t1", embedding_model="microsoft/unixcoder-base", embedding_instruction=task)
    )
    assert downloaded is None and problem is not None
    assert "takes no instruction" in problem and "Qwen/Qwen3-Embedding-0.6B" in problem
    qwen = Config("t1", embedding_model="Qwen/Qwen3-Embedding-0.6B", embedding_instruction=task)
    assert pipeline.embedder_readiness(qwen) == (True, None)


def test_weights_cached_is_false_for_a_model_not_downloaded(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("HF_HUB_CACHE", str(tmp_path))
    monkeypatch.setattr("huggingface_hub.constants.HF_HUB_CACHE", str(tmp_path))
    assert hf_embedder.weights_cached("microsoft/unixcoder-base") is False


def test_a_config_naming_no_source_folder_says_what_a_module_is_in_a_sentence(
    repo: Repo, capsys: pytest.CaptureFixture[str]
) -> None:
    repo.fx.write(".toki/config.toml", 'extends = "v2"\nsource_roots = []\n')
    cli.main(["status", "--json", "-C", str(repo.fx.root), "--home", str(repo.home)])
    found = json.loads(capsys.readouterr().out)["items"]["source_roots"]["found"]
    assert found == (
        "none named, so a file's module (the files toki treats as one part of the code) is its"
        " whole top-level folder; 1 of the 1 file at HEAD is in a language toki reads"
    )
