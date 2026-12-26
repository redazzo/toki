"""A9: the messages a person can see. Each failure below is raised as a user meets it, and
its text must name no internal term (a stage, a requirement or decision number, a Python
error class, type or error number, a part of toki), must name only options the commands that
show it take, and must end with the step that fixes it. The list is the one
`docs/records/2026/2026-12-06-cli-redesign/messages.md` lists for review; a new failure a
person can meet belongs here too. No command prints a traceback: a file it cannot use, a full
disk and Ctrl-C each give one line, and with `--json` one document.
"""

import ast
import errno
import io
import json
import re
import socket
import sqlite3
import sys
import time
import urllib.error
from collections.abc import Callable
from email.message import Message
from pathlib import Path
from typing import Any

import numpy as np
import pytest
from fakes import FakeEmbedder, FakeStore, FakeVectorIndex
from fixtures import GitFixture
from test_check import CONFIG
from test_group import unit
from test_history import save

from toki import cli, commands, pipeline
from toki.adapters import files, hf_embedder, home, openai_embedder
from toki.adapters.faiss_index import FaissVectorIndex
from toki.adapters.git_repo import GitRepo
from toki.adapters.openai_embedder import VOYAGE, OpenAICompatibleEmbedder, Service
from toki.adapters.sqlite_store import SqliteStore
from toki.adapters.sweep_file import read_deliberate_copies
from toki.model import WAIT, Config, Level, TokiError, first_sentence, reason_of, words_of
from toki.stages.embed import VectorCache, fit_transform, split
from toki.stages.group import group
from toki.stages.suppress import suppress

# What no message may say: a stage's or a step's internal name, a requirement, decision or
# filter number, an ADR, a Python error class, type name, error number or traceback, the
# name of a part of toki before a colon, a "(s)" plural, or the old "failed open".
_INTERNAL = re.compile(
    r"\b(?:[FNDA]\d+|ADR|stage|load_index|map_units|merge_emit|pipeline|noise filter"
    r"|failed open|[A-Z]\w*Error|Traceback|int|str|float|bool|dict|NoneType)\b|\(s\)"
    r"|\[Errno|\b(?:git_repo|faiss|faiss_index|sqlite_store|hf_embedder|openai_embedder"
    r"|sweep_file|module_map|tree_sitter):"
)
# An option a text names: `-C` or `--wait`, not the `-shm` of a file name; a command quoted
# for toki, whose options are its command's; and one quoted for another program (`git log
# --oneline`, the store's `rm -f`), whose options are not toki's.
_OPTION = re.compile(r"(?<![\w./-])(-[A-Za-z]|--[a-z][\w-]*)\b")
_TOKI_COMMAND = re.compile(r"`toki (\w+)([^`]*)`")
_OTHER_PROGRAM = re.compile(r"`[^`]*`")


def _options_named(text: str, command: str) -> set[tuple[str, str]]:
    """Each option of toki that `text`, shown by `command`, names, with the command it is
    named for."""
    quoted = {(c, o) for c, rest in _TOKI_COMMAND.findall(text) for o in _OPTION.findall(rest)}
    return quoted | {(command, o) for o in _OPTION.findall(_OTHER_PROGRAM.sub("", text))}


# The commands that work on a repository, those that build or read an index, and those that
# name what is wrong with the embedding model's config.
_ON_A_REPOSITORY = ("check", "status", "setup", "history", "answer", "index", "sweep")
_INDEXED = ("check", "index", "sweep")
_EMBEDDING = (*_INDEXED, "status")


def _reason(raise_it: Callable[[], object]) -> str:
    """The reason of the `TokiError` `raise_it` raises."""
    try:
        raise_it()
    except TokiError as e:
        return reason_of(e)
    raise AssertionError("nothing was raised")


def _run(monkeypatch: pytest.MonkeyPatch, *argv: str) -> tuple[int, str, str]:
    """`toki argv`'s exit code and the whole text it printed on stdout and on stderr."""
    out, err = io.StringIO(), io.StringIO()
    monkeypatch.setattr(sys, "stdout", out)
    monkeypatch.setattr(sys, "stderr", err)
    code = cli.main(list(argv))
    return code, out.getvalue(), err.getvalue()


def _failed(monkeypatch: pytest.MonkeyPatch, code: int, *argv: str) -> str:
    """The line `toki argv` prints last on stderr as it fails with `code` (a line it printed
    as it waited may come before), after checking that it printed no traceback, and that with
    `--json` it prints that line as a document's `error` too."""
    exit_code, out, err = _run(monkeypatch, *argv)
    assert (exit_code, out) == (code, ""), (exit_code, out, err)
    assert "Traceback" not in err, err
    line = err.rstrip("\n").splitlines()[-1]
    exit_code, out, _ = _run(monkeypatch, *argv, "--json")
    assert exit_code == code
    assert json.loads(out)["error"] == line
    return line


def _git(tmp_path: Path) -> GitFixture:
    fx = GitFixture(tmp_path / "repo")
    fx.write("a.ts", "export const a = 1;\n")
    fx.commit("first")
    return fx


def _not_a_repository(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> str:
    return _reason(lambda: home.repo_root(tmp_path))


def _no_such_commit(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> str:
    return _reason(lambda: home.commit_of(_git(tmp_path).root, "nosuch"))


def _no_git_for_a_commit(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> str:
    root = _git(tmp_path).root
    monkeypatch.setenv("PATH", str(tmp_path / "empty"))
    return _reason(lambda: home.commit_of(root, "HEAD"))


def _no_git_for_a_rev(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> str:
    root = _git(tmp_path).root
    monkeypatch.setenv("PATH", str(tmp_path / "empty"))
    return _reason(lambda: GitRepo(root).resolve("HEAD"))


def _no_merge_base(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> str:
    fx = _git(tmp_path)
    fx._git("checkout", "-q", "--orphan", "other")
    fx.commit("unrelated")
    return _reason(lambda: home.merge_base(fx.root, "refs/heads/main"))


def _home_inside(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> str:
    checkout = (tmp_path / "toki").resolve()  # a case function, so not the fixture
    monkeypatch.setattr(home, "_toki_checkout", lambda: checkout)
    return _reason(lambda: home.home_for(checkout / "data"))


def _lock_held(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> str:
    """What `toki index` says when another run holds the lock past its `--wait`."""
    monkeypatch.setattr(home, "_POLL_S", 0.01)
    monkeypatch.setattr(pipeline, "embedder_identity", lambda config: FakeEmbedder().identity)
    root, data = _git(tmp_path).root, tmp_path / "home"
    _, own = home.repo_home_for(root, data)
    (own / "data").mkdir(parents=True, exist_ok=True)
    with home.locked(own / "data" / "lock", 5):
        # flock locks per open file, so a second open in this process waits on the first.
        where = ["-C", str(root), "--home", str(data), "--config", _config_file(tmp_path)]
        return _failed(monkeypatch, 1, "index", *where, "--wait", "0.05")


def _answer_lock_held(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> str:
    """What `toki answer`, which takes no `--wait`, says when another answer holds its lock."""
    monkeypatch.setattr(home, "_POLL_S", 0.01)
    monkeypatch.setattr(commands, "ANSWER_WAIT_S", 0.05)
    root = _git(tmp_path).root
    _, own = home.repo_home_for(root, tmp_path / "home")
    save(own / "runs", "1", {"f-aaaa": {}})
    with home.locked(own / commands.ANSWERS_LOCK, 5):
        where = ["-C", str(root), "--home", str(tmp_path / "home")]
        return _failed(monkeypatch, 1, "answer", *where, "f-aaaa", "right")


def _store_of_another_schema(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> str:
    path = tmp_path / "store.sqlite"
    SqliteStore(path).close()
    with sqlite3.connect(path) as conn:
        conn.execute("UPDATE schema_version SET version = 1")
    conn.close()
    return _reason(lambda: SqliteStore(path))


def _no_build(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> str:
    with SqliteStore(tmp_path / "store.sqlite") as store:
        key = pipeline.build_key(Config("t1"), "fake")
        return _reason(lambda: pipeline._require_build(store, key, "c" * 40))


def _checked_with(
    failing: Callable[[], object], *config: str
) -> Callable[[Path, pytest.MonkeyPatch], dict[str, Any]]:
    """`toki check --json`'s document when its check fails as `failing` does, at the embed
    step, run with `config` (`--config` and its value, or nothing), in a repository whose
    index is made."""

    def make(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
        def run_check(root: Path, data: Path, cfg: Config, *_: object, **__: object) -> object:
            run = pipeline._Run(cfg, time.monotonic())
            try:
                with run.stage("embed"):
                    failing()
            except Exception as e:
                return run.failed(e, None)
            raise AssertionError("nothing was raised")

        monkeypatch.setattr(pipeline, "run_check", run_check)
        fx = _git(tmp_path)
        fx.write("b.ts", "export const b = 2;\n")
        where = ["-C", str(fx.root), "--home", str(tmp_path / "h"), *config]
        code, out, _ = _run(monkeypatch, "check", *where, "--json")
        assert code == 0
        document: dict[str, Any] = json.loads(out)
        return document

    return make


def _out_of_time(*config: str) -> Callable[[Path, pytest.MonkeyPatch], str]:
    """What `toki check` says when its time ran out, under `config`."""

    def spent() -> None:
        raise pipeline.BudgetExceededError("search", 30)

    def make(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> str:
        given = [c.format(file=_config_file(tmp_path)) for c in config]
        document = _checked_with(spent, *given)(tmp_path, monkeypatch)
        assert document["failure"]["stage"] == "embed"  # the step that used the time
        message: str = document["failure"]["message"]
        return message

    return make


def _damaged(tmp_path: Path) -> None:
    """Load an index one of whose files is gone."""
    FaissVectorIndex(tmp_path / "index").load("gone")


def test_a_check_names_the_rebuild_for_a_damaged_index_at_any_step(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    document = _checked_with(lambda: _damaged(tmp_path))(tmp_path, monkeypatch)
    assert "is missing its file" in document["failure"]["message"]
    assert document["rebuild"].startswith("toki index -C ")
    assert document["rebuild"].endswith(f"--rebuild --home {tmp_path / 'h'}")


def _sweep_failing(
    failing: Callable[[Path], object],
) -> Callable[[Path, pytest.MonkeyPatch], str]:
    """What `toki sweep` says when its sweep fails as `failing` (given a scratch folder)
    does."""

    def make(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> str:
        monkeypatch.setattr(pipeline, "run_sweep", lambda *_, **__: failing(tmp_path))
        where = ["-C", str(_git(tmp_path).root), "--home", str(tmp_path / "h")]
        return _failed(monkeypatch, 1, "sweep", *where, "--config", _config_file(tmp_path))

    return make


def _no_vector(tmp_path: Path) -> object:
    """Group a function the index holds no vector for."""
    return group([unit("src/a.ts", "a")], {}, Config("t1"))


def _counted_by_no_one(tmp_path: Path) -> object:
    """Group functions from an index an older toki made, which counted no nodes."""
    old = unit("src/b.ts", "b", nodes=None)  # type: ignore[arg-type]
    return group([old], {old.id: np.ones(4, np.float32) / 2}, Config("t1"))


def _git_fails(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> str:
    return _reason(lambda: GitRepo(_git(tmp_path).root).diff("HEAD", "no-such-thing"))


def _store_cannot_be_used(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> str:
    """What the store says when SQLite cannot use it: here another program holds it."""
    with SqliteStore(tmp_path / "store.sqlite") as store:
        error = sqlite3.OperationalError("database is locked")
        error.sqlite_errorcode = sqlite3.SQLITE_BUSY  # type: ignore[attr-defined]

        def locked(*_: object) -> object:
            raise error

        held = type("C", (), {"execute": staticmethod(locked), "close": lambda self: None})
        monkeypatch.setattr(store, "_conn", held())
        return _reason(lambda: store.get_builds())


def _index_cannot_be_saved(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> str:
    def full(*_: object, **__: object) -> None:
        raise OSError(errno.ENOSPC, "No space left on device", str(tmp_path / "index" / "b"))

    index = FaissVectorIndex(tmp_path / "index")
    index.add(Level.FUNCTION, ["a"], np.ones((1, 4), np.float32) / 2)
    monkeypatch.setattr(Path, "mkdir", full)
    return _reason(lambda: index.save("b"))


def _sweep_file(text: str) -> Callable[[Path, pytest.MonkeyPatch], str]:
    """What a sweep says of a `.toki/sweep.toml` holding `text`."""

    def make(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> str:
        fx = _git(tmp_path)
        fx.write(".toki/sweep.toml", text)
        fx.commit("sweep file")
        return _reason(lambda: read_deliberate_copies(GitRepo(fx.root), "HEAD"))

    return make


def _sweep_file_unreadable(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> str:
    """What a sweep says when git cannot read its `.toki/sweep.toml`."""
    fx = _git(tmp_path)
    fx.write(".toki/sweep.toml", "")
    fx.commit("sweep file")
    repo = GitRepo(fx.root)
    monkeypatch.setattr(repo, "read_file", lambda rev, path: repo._git("show", "nosuch:x"))
    return _reason(lambda: read_deliberate_copies(repo, "HEAD"))


def _suppressed_with_another_model(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> str:
    """What a check says when a pair set aside was saved with vectors of another width."""
    from test_suppress import MATCH, NEW, B, _entry, _pair

    index = FakeVectorIndex()
    index.add(Level.FUNCTION, [MATCH.id], np.stack([B]))
    store = FakeStore()
    store.add_suppression(_entry())
    wide = np.ones(16, np.float32) / 4
    return _reason(lambda: suppress([_pair()], {NEW.id: wide}, index, store, Config("v1")))


def _config_file(tmp_path: Path) -> str:
    """A config whose embedding model is the tests' fake: no model is loaded or named."""
    path = tmp_path / "fake.toml"
    path.write_text(CONFIG)
    return str(path)


def _bad_config_file(tmp_path: Path) -> str:
    path = tmp_path / "bad.toml"
    path.write_text('version = "t1"\ntop_k = 0\n')
    return str(path)


def _bad_config(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> str:
    path = _bad_config_file(tmp_path)
    code, _, err = _run(monkeypatch, "index", "-C", str(_git(tmp_path).root), "--config", path)
    assert code == 2
    return err.rstrip("\n")


def _check_bad_config(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> str:
    path = _bad_config_file(tmp_path)
    where = ["-C", str(_git(tmp_path).root), "--home", str(tmp_path / "h")]
    code, out, _ = _run(monkeypatch, "check", *where, "--config", path, "--json")
    assert code == 0
    message: str = json.loads(out)["failure"]["message"]
    return message


def _setup_says(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, *extra: str) -> str:
    where = ["-C", str(_git(tmp_path).root), "--home", str(tmp_path / "h")]
    _, _, err = _run(monkeypatch, "setup", *where, *extra)
    return err.rstrip("\n")


def _setup_config_file(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> str:
    return _setup_says(tmp_path, monkeypatch, "--config", "./mine.toml")


def _setup_cannot_write(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> str:
    def refused(root: Path, name: str, text: str) -> Path:
        raise PermissionError(13, "Permission denied", str(root / name))

    monkeypatch.setattr(files, "write_repository_file", refused)
    return _setup_says(tmp_path, monkeypatch, "--yes")


def _setup_not_utf8(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> str:
    fx = _git(tmp_path)
    (fx.root / "CLAUDE.md").write_bytes(b"# \xff\n")
    return _failed(monkeypatch, 1, "setup", "-C", str(fx.root), "--home", str(tmp_path / "h"))


def _config_says(text: str, given: str = "") -> Callable[[Path, pytest.MonkeyPatch], str]:
    """What `toki index --config` says of a config file that holds `text`, or, with `given`,
    of that `--config` value instead."""

    def make(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> str:
        path = tmp_path / "mine.toml"
        path.write_text(text)
        where = ["-C", str(_git(tmp_path).root), "--home", str(tmp_path / "h")]
        return _failed(monkeypatch, 2, "index", *where, "--config", given or str(path))

    return make


def _setup_no_such_config(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> str:
    where = ["-C", str(_git(tmp_path).root), "--home", str(tmp_path / "h")]
    return _failed(monkeypatch, 2, "setup", *where, "--config", "v99")


def _a_bug(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> str:
    return reason_of(KeyError("units"))


def _sweep_out_unwritable(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> str:
    (tmp_path / "a-file").write_text("")
    error = cli._write_error("sweep", {}, tmp_path / "a-file" / "sweep.json")
    assert error is not None
    return error


def _answer_says(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, *args: str) -> str:
    """What `toki answer` says on stderr, run with `args` in a repository whose one saved run
    showed findings f-aaaa and f-aabb."""
    root = _git(tmp_path).root
    _, own = home.repo_home_for(root, tmp_path / "home")
    save(own / "runs", "1", {"f-aaaa": {}, "f-aabb": {}})
    _, _, err = _run(
        monkeypatch, "answer", "-C", str(root), "--home", str(tmp_path / "home"), *args
    )
    return err.rstrip("\n")


def _answer_no_such_finding(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> str:
    return _answer_says(tmp_path, monkeypatch, "f-cc", "right")


def _answer_two_findings(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> str:
    return _answer_says(tmp_path, monkeypatch, "f-aa", "right")


def _answer_no_such_run(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> str:
    return _answer_says(tmp_path, monkeypatch, "f-aaaa", "right", "--run", "9")


def _answer_mixed(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> str:
    return _answer_says(tmp_path, monkeypatch, "f-aaaa", "right", "--agent")


def _answer_not_right_or_wrong(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> str:
    """D6: the user's answer needs right or wrong, as its help says."""
    return _answer_says(tmp_path, monkeypatch, "f-aaaa", "--changed")


def _status_says(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, name: str, repo: Path) -> str:
    """The problem `toki status` reports for `name` in the repository at `repo`."""
    _, out, _ = _run(
        monkeypatch, "status", "--json", "-C", str(repo), "--home", str(tmp_path / "home")
    )
    problem: str = json.loads(out)["items"][name]["problem"]
    return problem


def _status_no_commit(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> str:
    return _status_says(tmp_path, monkeypatch, "repository", GitFixture(tmp_path / "repo").root)


def _status_no_main(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> str:
    fx = _git(tmp_path)
    fx._git("branch", "-m", "main", "trunk")
    return _status_says(tmp_path, monkeypatch, "main_branch", fx.root)


def _home_under_a_file(command: str) -> Callable[[Path, pytest.MonkeyPatch], str]:
    """What `toki command` says when its home cannot be made: a file stands in its way."""

    def make(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> str:
        (tmp_path / "a-file").write_text("")
        where = ["-C", str(_git(tmp_path).root), "--home", str(tmp_path / "a-file" / "home")]
        return _failed(monkeypatch, 1, command, *where, "--config", _config_file(tmp_path))

    return make


def _history_cannot_read(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> str:
    runs = tmp_path / "home" / "runs"

    def refused(_: Path) -> list[Path]:
        raise PermissionError(errno.EACCES, "Permission denied", str(runs))

    monkeypatch.setattr(home, "run_dirs", refused)
    where = ["-C", str(_git(tmp_path).root), "--home", str(tmp_path / "home")]
    return _failed(monkeypatch, 1, "history", *where, "--config", _config_file(tmp_path))


def _answer_disk_full(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> str:
    root = _git(tmp_path).root
    _, own = home.repo_home_for(root, tmp_path / "home")
    save(own / "runs", "1", {"f-aaaa": {}})

    def full(path: Path, document: object) -> None:
        raise OSError(errno.ENOSPC, "No space left on device", str(path))

    monkeypatch.setattr(home, "write_json", full)
    where = ["-C", str(root), "--home", str(tmp_path / "home")]
    return _failed(monkeypatch, 1, "answer", *where, "f-aaaa", "right")


_SERVICE = Service("https://emb.example/v1/embeddings", "TOKI_TEST_KEY", "emb.example", 1000)
_HOSTED = "https://emb.example/v1/embeddings"


def _hosted_says(answer: BaseException | bytes) -> Callable[[Path, pytest.MonkeyPatch], str]:
    """What the hosted embedder says when every request it sends is answered by `answer`: an
    error to raise, or the body of a reply."""

    def make(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> str:
        monkeypatch.setenv("TOKI_TEST_KEY", "k")
        monkeypatch.setattr(openai_embedder.time, "sleep", lambda s: None)

        def post(url: str, body: bytes, headers: dict[str, str]) -> bytes:
            if isinstance(answer, BaseException):
                raise answer
            return answer

        return _reason(lambda: OpenAICompatibleEmbedder("m", _SERVICE, post=post).embed(["x"]))

    return make


def _http(code: int, body: bytes) -> urllib.error.HTTPError:
    return urllib.error.HTTPError(_HOSTED, code, "refused", Message(), io.BytesIO(body))


def _hosted_config_says(**fields: Any) -> Callable[[Path, pytest.MonkeyPatch], str]:
    """What the hosted embedder says of a config with `fields`, before any request."""

    def make(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> str:
        return _reason(lambda: openai_embedder.service_for(Config("t1", **fields)))

    return make


def _over_the_input(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> str:
    e = OpenAICompatibleEmbedder("m", Service(_HOSTED, "", "emb.example", 1))
    return _reason(lambda: e.embed(["xx"]))


def _voyage_tokenizer_missing(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> str:
    import transformers

    def offline(*_: object, **__: object) -> None:
        raise OSError("We couldn't connect to 'https://huggingface.co' to load this file.\nMore")

    monkeypatch.setattr(transformers.AutoTokenizer, "from_pretrained", offline)
    monkeypatch.setenv("VOYAGE_API_KEY", "k")
    return _reason(lambda: OpenAICompatibleEmbedder("voyage-code-3", VOYAGE).count_tokens("x"))


class _Tokenizer:
    """One token per character."""

    unk_token_id = 0
    pad_token_id = 1

    def convert_tokens_to_ids(self, token: str) -> int:
        return 2

    def encode(self, text: str, **_: object) -> list[int]:
        return [ord(c) for c in text]


class _FailingModel:
    """A model that loads, and fails with `said` when it runs."""

    def __init__(self, said: str) -> None:
        self.said = said
        self.config = type("C", (), {"hidden_size": 4})()

    def to(self, device: str) -> "_FailingModel":
        return self

    def eval(self) -> "_FailingModel":
        return self

    def __call__(self, **_: object) -> object:
        raise RuntimeError(self.said)


def _local_model_says(
    tokenizer: object, model: object
) -> Callable[[Path, pytest.MonkeyPatch], str]:
    """What the local embedder says as it loads and runs: `tokenizer` and `model` are what
    loading gives, or an error it raises."""

    def make(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> str:
        import transformers

        def load(given: object) -> Callable[..., object]:
            def loaded(*_: object, **__: object) -> object:
                if isinstance(given, BaseException):
                    raise given
                return given

            return loaded

        monkeypatch.setattr(transformers.AutoTokenizer, "from_pretrained", load(tokenizer))
        monkeypatch.setattr(transformers.AutoModel, "from_pretrained", load(model))
        name = "microsoft/unixcoder-base"
        return _reason(lambda: hf_embedder.HuggingFaceEmbedder(name, device="cpu").embed(["ab"]))

    return make


def _one_function(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> str:
    return _reason(lambda: fit_transform(np.ones((1, 4), np.float32), Config("t1")))


def _not_a_number(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> str:
    e = FakeEmbedder()
    monkeypatch.setattr(e, "embed", lambda texts: np.full((len(texts), 4), np.nan, np.float32))
    return _reason(lambda: VectorCache(FakeStore(), e).embed(["x"]))


def _one_character_over(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> str:
    return _reason(lambda: split("x", FakeEmbedder(max_tokens=0)))


_OUT_OF_MEMORY = "CUDA out of memory. Tried to allocate 20.00 MiB"
_AGAIN = "then run it again"
# The end of a sweep's step for a damaged index, in the scratch folder `{tmp}`.
_REBUILT = "--rev HEAD --rebuild --config {tmp}/fake.toml --home {tmp}/h`"

# Each failure, the words of the step that fixes it, at its end, and the commands that show
# it, whose options are the only ones it may name.
FAILURES: dict[str, tuple[Callable[[Path, pytest.MonkeyPatch], str], str, tuple[str, ...]]] = {
    "not a repository": (_not_a_repository, "name one with -C PATH", _ON_A_REPOSITORY),
    "no such commit": (_no_such_commit, "(`git log --oneline` lists them)", _INDEXED),
    "git not installed, naming a commit": (_no_git_for_a_commit, "install git", _ON_A_REPOSITORY),
    "git not installed, reading a revision": (_no_git_for_a_rev, "install git", _INDEXED),
    "no merge base": (
        _no_merge_base,
        "check two commits with `toki check --commits A..B`",
        ("check",),
    ),
    "home inside toki's checkout": (_home_inside, "--home or TOKI_HOME", _ON_A_REPOSITORY),
    "lock held too long": (_lock_held, "wait longer with --wait SECONDS", ("index",)),
    "answer, lock held too long": (_answer_lock_held, "run again once it ends", ("answer",)),
    "store of another schema": (_store_of_another_schema, "store.sqlite-shm`", _INDEXED),
    "store SQLite cannot use": (_store_cannot_be_used, "run again once that ends", _INDEXED),
    "index cannot be saved": (
        _index_cannot_be_saved,
        "free some space on that disk, then run it again",
        _INDEXED,
    ),
    "index damaged, a file lost": (_sweep_failing(_damaged), _REBUILT, ("sweep",)),
    "index damaged, a vector lost": (_sweep_failing(_no_vector), _REBUILT, ("sweep",)),
    "index made by an older toki": (_sweep_failing(_counted_by_no_one), _REBUILT, ("sweep",)),
    "git fails": (_git_fails, "works in this repository, then run it again", _ON_A_REPOSITORY),
    "no index of the commit": (_no_build, "and --config as this run", ("check", "sweep")),
    "out of time, a config file": (_out_of_time("--config", "{file}"), "fake.toml", ("check",)),
    "out of time, a shipped config named": (
        _out_of_time("--config", "v6"),
        "and a larger time_budget_s, and name it with --config",
        ("check",),
    ),
    "out of time, no config": (_out_of_time(), "then raise time_budget_s in it", ("check",)),
    "pair set aside under another embedding model": (
        _suppressed_with_another_model,
        "give this config a version of its own",
        ("check", "sweep"),
    ),
    "sweep file, not TOML": (
        _sweep_file("deliberate = ["),
        "commit it and sweep again",
        ("sweep",),
    ),
    "sweep file, an entry not a table": (
        _sweep_file("deliberate = [1]"),
        "commit it and sweep again",
        ("sweep",),
    ),
    "sweep file, one path": (
        _sweep_file('[[deliberate]]\npaths = ["a"]\nreason = "r"\n'),
        "commit it and sweep again",
        ("sweep",),
    ),
    "sweep file cannot be read": (_sweep_file_unreadable, "then run it again", ("sweep",)),
    "bad config": (_bad_config, "fix it, or name another with --config", ("index",)),
    "check, bad config": (_check_bad_config, "fix it, or name another with --config", ("check",)),
    "config, a value of the wrong kind": (
        _config_says('version = "t1"\ntop_k = "10"\n'),
        'top_k: expected a whole number, got the text "10"; ' + commands.FIX_CONFIG,
        ("index",),
    ),
    "config, a list holding a wrong item": (
        _config_says('version = "t1"\nsource_roots = ["src", 1]\n'),
        "expected a list of text, got a list holding 1; " + commands.FIX_CONFIG,
        ("index",),
    ),
    "config, out of range": (
        _config_says('version = "t1"\nalignment_tau = 2\n'),
        "alignment_tau is 2; it must lie between -1 and 1; " + commands.FIX_CONFIG,
        ("index",),
    ),
    "config, a gap penalty below 0": (
        _config_says('version = "t1"\ngap_extend = -0.5\n'),
        "gap_extend is -0.5; it must be 0 or more; " + commands.FIX_CONFIG,
        ("index",),
    ),
    "config, alignment with a hosted model": (
        _config_says(
            'version = "t1"\nembedding_model = "voyage-code-3"\nalignment_enabled = true\n'
        ),
        "set alignment_enabled = false; " + commands.FIX_CONFIG,
        ("index",),
    ),
    "config, no version": (
        _config_says("top_k = 3\n"),
        "or give it a version of its own; " + commands.FIX_CONFIG,
        ("index",),
    ),
    "config, [repository] not a table": (
        _config_says('extends = "v6"\nrepository = "main"\n'),
        'with main = "<branch>" on the line after it; ' + commands.FIX_CONFIG,
        ("index",),
    ),
    "config, extends no shipped config": (
        _config_says('extends = "v99"\n'),
        "extends: no shipped config named 'v99'; shipped: "
        + ", ".join(files.shipped_config_versions())
        + "; "
        + commands.FIX_CONFIG,
        ("index",),
    ),
    "--config names no shipped config": (
        _config_says("", given="v99"),
        "give its path, such as ./my.toml); " + commands.FIX_CONFIG,
        ("index",),
    ),
    "setup, --config names no shipped config": (
        _setup_no_such_config,
        "name one of them with --config, or leave it out",
        ("setup",),
    ),
    "a bug": (_a_bug, "please report it", ()),
    "sweep report not writable": (
        _sweep_out_unwritable,
        "give --out a path you can write",
        ("sweep",),
    ),
    "answer to no such finding": (
        _answer_no_such_finding,
        "lists the findings no person answered, in `not_yet_read`)",
        ("answer",),
    ),
    "answer to two findings": (_answer_two_findings, "give more of the id", ("answer",)),
    "answer in no such run": (
        _answer_no_such_run,
        "the latest run that showed the finding",
        ("answer",),
    ),
    "answer that mixes the forms": (
        _answer_mixed,
        "`toki answer --help` shows both forms",
        ("answer",),
    ),
    "answer with no right or wrong": (
        _answer_not_right_or_wrong,
        "`toki answer --help` shows both forms",
        ("answer",),
    ),
    "answer, the disk is full": (
        _answer_disk_full,
        "free some space on that disk, then run it again",
        ("answer",),
    ),
    "index, a file where its home goes": (
        _home_under_a_file("index"),
        "move it, then run it again",
        ("index",),
    ),
    "sweep, a file where its home goes": (
        _home_under_a_file("sweep"),
        "move it, then run it again",
        ("sweep",),
    ),
    "history, a saved run cannot be read": (
        _history_cannot_read,
        "check that you can read and write it, then run it again",
        ("history",),
    ),
    "status, no commit yet": (_status_no_commit, "commit some code first", ("status",)),
    "status, no main branch": (
        _status_no_main,
        "under [repository] in .toki/config.toml",
        ("status",),
    ),
    "setup, --config names a file": (_setup_config_file, "or leave --config out", ("setup",)),
    "setup cannot write a file": (
        _setup_cannot_write,
        "so it wrote nothing; check that you can read and write it, then run it again",
        ("setup",),
    ),
    "setup, an instruction file is not UTF-8 text": (
        _setup_not_utf8,
        ": not UTF-8 text at byte 3, so it wrote nothing; save it as UTF-8 text, then run it again",
        ("setup",),
    ),
    "embedding, an unknown local model": (
        lambda tmp_path, monkeypatch: _reason(lambda: hf_embedder.identity_of("no/such-model")),
        "set embedding_model to one of them",
        _EMBEDDING,
    ),
    "embedding, the local model cannot be downloaded": (
        _local_model_says(_Tokenizer(), OSError("We couldn't connect to 'https://huggingface.co'")),
        _AGAIN,
        _INDEXED,
    ),
    "embedding, out of memory as the model loads": (
        _local_model_says(_Tokenizer(), RuntimeError(_OUT_OF_MEMORY)),
        _AGAIN,
        _INDEXED,
    ),
    "embedding, out of memory as the model runs": (
        _local_model_says(_Tokenizer(), _FailingModel(_OUT_OF_MEMORY)),
        _AGAIN,
        _INDEXED,
    ),
    "embedding, the model fails as it runs": (
        _local_model_says(_Tokenizer(), _FailingModel("expected scalar type Float")),
        "please report it",
        _INDEXED,
    ),
    "embedding, the service cannot be reached": (
        _hosted_says(
            urllib.error.URLError(socket.gaierror(-3, "Temporary failure in name resolution"))
        ),
        "check the network connection and embedding_url, then run it again",
        _INDEXED,
    ),
    "embedding, the service does not answer in time": (
        _hosted_says(TimeoutError()),
        "check the network connection and embedding_url, then run it again",
        _INDEXED,
    ),
    "embedding, the service refuses the key": (
        _hosted_says(_http(401, b'{"error": "invalid key"}')),
        "check that TOKI_TEST_KEY holds a valid key for emb.example",
        _INDEXED,
    ),
    "embedding, the service has no such address": (
        _hosted_says(_http(404, b"")),
        "and embedding_model",
        _INDEXED,
    ),
    "embedding, the service is failing": (
        _hosted_says(_http(503, b"<html>down</html>")),
        "run it again later",
        _INDEXED,
    ),
    "embedding, the service answers with an error": (
        _hosted_says(b'{"error": {"message": "no such model"}}'),
        "and your account with the service",
        _INDEXED,
    ),
    "embedding, the service's answer is not embeddings": (
        _hosted_says(b"<html>hello</html>"),
        "such as https://api.example.com/v1/embeddings",
        _INDEXED,
    ),
    "embedding, the service gives the wrong number of vectors": (
        _hosted_says(b'{"data": []}'),
        _AGAIN,
        _INDEXED,
    ),
    "embedding, code over the model's input": (_over_the_input, "please report it", _INDEXED),
    "embedding, the tokens of voyage-code-3 cannot be counted": (
        _voyage_tokenizer_missing,
        _AGAIN,
        _INDEXED,
    ),
    "embedding, a hosted model of unknown length": (
        _hosted_config_says(embedding_model="acme/embed-1", embedding_url=_HOSTED),
        "as the service's documentation gives it",
        _EMBEDDING,
    ),
    "embedding, a limit set for voyage-code-3": (
        _hosted_config_says(embedding_model="voyage-code-3", embedding_max_tokens=8192),
        "delete embedding_max_tokens from the config",
        _EMBEDDING,
    ),
    "embedding, an address with a bad port": (
        _hosted_config_says(
            embedding_model="acme/embed-1", embedding_url="https://emb.example:99999/v1"
        ),
        "such as https://api.example.com/v1/embeddings",
        _EMBEDDING,
    ),
    "embedding, one function to index": (_one_function, "or index another commit", _INDEXED),
    "embedding, a value that is not a number": (_not_a_number, "please report it", _INDEXED),
    "embedding, one character over the input": (
        _one_character_over,
        "else please report it",
        _INDEXED,
    ),
}


@pytest.mark.parametrize("name", FAILURES)
def test_a_failure_says_what_happened_and_ends_with_the_fix(
    name: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    make, fix, shown_by = FAILURES[name]
    message = make(tmp_path, monkeypatch)
    assert message.endswith(fix.format(tmp=tmp_path)), message
    assert _INTERNAL.search(message) is None or name == "a bug", message
    for command in shown_by:  # what it suggests works (A4)
        for named_for, option in _options_named(message, command):
            assert option in cli._options_of(named_for), (named_for, option, message)


@pytest.mark.parametrize(
    ("command", "patched", "argv"),
    [
        ("index", (pipeline, "run_index"), ["--config", "{config}"]),
        ("sweep", (pipeline, "run_sweep"), ["--config", "{config}"]),
        ("history", (commands, "history"), ["--config", "{config}"]),
        ("answer", (commands, "answer"), ["f-aaaa", "right"]),
        ("status", (commands, "status"), ["--config", "{config}"]),
        ("check", (commands, "check"), ["--config", "{config}"]),
    ],
)
def test_ctrl_c_stops_a_command_in_one_line_with_exit_130(
    command: str,
    patched: tuple[object, str],
    argv: list[str],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def stopped(*_: object, **__: object) -> object:
        raise KeyboardInterrupt

    monkeypatch.setattr(*patched, stopped)
    config = _config_file(tmp_path)
    where = ["-C", str(_git(tmp_path).root), "--home", str(tmp_path / "home")]
    given = [command, *where, *(a.format(config=config) for a in argv)]
    assert _failed(monkeypatch, 130, *given) == f"toki {command}: stopped"
    assert json.loads(_run(monkeypatch, *given, "--json")[1])["status"] == "stopped"


def test_a_path_is_suggested_only_where_a_path_is_taken(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """`--config` of `index` takes a file's path; `setup --config` and `extends` take only a
    shipped config's name, so their messages suggest no path."""
    said = []
    for name, make in (
        ("a", _config_says("", given="v99")),
        ("b", _config_says('extends = "v99"\n')),
        ("c", _setup_no_such_config),
    ):
        (tmp_path / name).mkdir()
        said.append("give its path" in make(tmp_path / name, monkeypatch))
    assert said == [True, False, False]


def test_the_ignored_judge_keys_are_said_in_words_with_their_step(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A config made for an older toki: a file's keys are to be deleted; a shipped config's
    need nothing done."""
    path = tmp_path / "old.toml"
    path.write_text('extends = "v6"\njudge_backend = "api"\nprompt_version = "p4"\n')
    where = ["-C", str(_git(tmp_path).root), "--home", str(tmp_path / "h")]
    for given, end in ((str(path), "delete the lines"), ("v5", "and nothing needs doing")):
        code, _, err = _run(monkeypatch, "history", *where, "--config", given)
        warning = next(line for line in err.splitlines() if "no longer uses" in line)
        assert code == 0 and warning.startswith("toki history: warning: ") and warning.endswith(end)
        assert _INTERNAL.search(warning) is None and "judge or delivery" not in warning


def test_the_lock_step_names_wait_only_to_a_command_that_takes_it() -> None:
    error = home.StepError(
        "lock", "another toki run has held the lock: run again once it ends", WAIT
    )
    assert commands.said(error, cli._steps("index", None)).endswith("--wait SECONDS")
    assert commands.said(error, cli._steps("answer", None)).endswith("run again once it ends")


def test_a_model_that_cannot_load_is_said_in_its_first_sentence() -> None:
    """transformers puts its advice to its own callers on the line that says what failed."""
    said = (
        "Can't load the configuration of 'Qwen/Qwen3-Embedding-0.6B'. If you were trying to"
        " load it from 'https://huggingface.co/models', make sure you don't have a local"
        " directory with the same name. Otherwise, make sure it is the correct path."
    )
    words = words_of(OSError(said))
    assert first_sentence(words) == "can't load the configuration of 'Qwen/Qwen3-Embedding-0.6B'"
    assert first_sentence("version 1.2 of the model. then more") == (
        "version 1.2 of the model. then more"
    )
    assert words_of(ValueError("one. Two")) == "one. Two"  # other libraries keep their words


def test_a_file_toki_cannot_use_is_said_in_words() -> None:
    said = reason_of(OSError(errno.ENOSPC, "No space left on device", "/h/index"))
    assert said == (
        "cannot use /h/index: no space left on device; free some space on that disk, then run"
        " it again"
    )
    assert reason_of(OSError(errno.EIO, "Input/output error", "/h/a", None, "/h/b")).startswith(
        "cannot use /h/a or /h/b: input/output error; "
    )
    assert reason_of(OSError("no such thing")) == (
        "a file or folder cannot be used: no such thing; fix that, then run it again"
    )


def test_a_file_written_whole_that_cannot_be_written_is_named_not_its_temporary_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The walk-through: `toki answer` in a run folder it cannot write named the temporary
    file beside `answers.json`, which no one sees."""

    def refused(**_: object) -> None:
        raise PermissionError(errno.EACCES, "Permission denied", str(tmp_path / ".a.json.x.tmp"))

    monkeypatch.setattr(files.tempfile, "mkstemp", refused)
    with pytest.raises(PermissionError) as raised:
        files.write_json(tmp_path / "a.json", {})
    assert reason_of(raised.value).startswith(f"cannot use {tmp_path / 'a.json'}: permission")


def test_the_start_guide_and_every_help_name_no_internal_term(
    capsys: pytest.CaptureFixture[str],
) -> None:
    texts = [cli.START_GUIDE, cli.EXIT_CODES, cli.CHECK_EXIT_CODES]
    commands = ["check", "status", "setup", "history", "answer", "index", "sweep", "instructions"]
    for command in ([], *([c] for c in commands)):
        with pytest.raises(SystemExit):
            cli.main([*command, "--help"])
        texts.append(capsys.readouterr().out)
    for text in texts:
        assert _INTERNAL.search(text) is None, text


@pytest.mark.parametrize(
    "command", ["check", "status", "setup", "history", "answer", "index", "sweep", "instructions"]
)
def test_a_help_names_only_options_its_command_takes(
    command: str, capsys: pytest.CaptureFixture[str]
) -> None:
    with pytest.raises(SystemExit):
        cli.main([command, "--help"])
    text = capsys.readouterr().out
    for named_for, option in _options_named(text, command):
        assert option in cli._options_of(named_for), (named_for, option)


def _failure_steps() -> set[str]:
    """Every step name `pipeline.py` can record a failure at: each `run.stage(...)`, each
    `run.current = ...`, and `_Run.current`'s default, read from its source."""
    tree = ast.parse(Path(pipeline.__file__).read_text())
    constants = {
        t.id: node.value.value
        for node in tree.body
        if isinstance(node, ast.Assign) and isinstance(node.value, ast.Constant)
        for t in node.targets
        if isinstance(t, ast.Name)
    }

    def named(value: ast.expr) -> set[str]:
        """The step `value` names; none for a parameter (`_Run.stage`'s own `name`)."""
        if isinstance(value, ast.Name):
            return {constants[value.id]} if value.id in constants else set()
        assert isinstance(value, ast.Constant) and isinstance(value.value, str)
        return {value.value}

    steps: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
            if node.func.attr == "stage" and node.args:
                steps |= named(node.args[0])
        elif isinstance(node, ast.Assign | ast.AnnAssign) and node.value is not None:
            targets = node.targets if isinstance(node, ast.Assign) else [node.target]
            if any(
                (isinstance(t, ast.Attribute) and t.attr == "current")
                or (isinstance(t, ast.Name) and t.id == "current")
                for t in targets
            ):
                steps |= named(node.value)
    return steps


def test_every_step_the_check_can_fail_at_has_its_while_wording() -> None:
    steps = _failure_steps()
    assert {"setup", "index", "lock", "load_index", "merge_emit"} <= steps
    assert steps - cli._DOING.keys() == set()


# A value for each global option, as the command line gives it.
_GLOBAL_VALUES = {
    "-C": ["."],
    "--home": ["h"],
    "--config": ["v6"],
    "--main": ["main"],
    "--wait": ["5"],
    "--json": [],
}
# What each command needs on its command line besides the options.
_NEEDS = {"answer": ["f-aaaa", "right"]}
_COMMANDS = ("check", "status", "setup", "history", "answer", "index", "sweep", "instructions")


@pytest.mark.parametrize(
    ("command", "flag"),
    [(c, f) for c in _COMMANDS for f in _GLOBAL_VALUES if f not in cli._options_of(c)],
)
@pytest.mark.parametrize("before", [True, False], ids=["before", "after"])
def test_an_option_a_command_does_not_use_is_refused_before_it_as_after_it(
    command: str, flag: str, before: bool, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A5 (D4): nothing given is taken and ignored, whichever side of the command it is on."""
    given = [flag, *_GLOBAL_VALUES[flag]]
    named = [command, *_NEEDS.get(command, [])]
    code, out, err = _run(monkeypatch, *(given + named if before else named + given))
    assert code == 2 and "Traceback" not in err, (code, err)
    refused = f"unrecognized arguments: {flag if before else ' '.join(given)}"
    assert err.rstrip("\n").splitlines()[-1].endswith(refused), err
    assert out == "" or json.loads(out)["status"] == "bad_command_line"


@pytest.mark.parametrize("command", ["status", "setup", "history", "answer", "index", "sweep"])
@pytest.mark.parametrize("where", ["no directory", "no repository"])
def test_no_repository_is_a_bad_command_line(
    command: str, where: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A6 (D1): a `-C` that names no directory, or a place in no git working tree, exits 2,
    with the step that fixes it, and with `--json` a document with `status` and `error`."""
    place = tmp_path / "plain"
    if where == "no repository":
        place.mkdir()
    argv = [command, *_NEEDS.get(command, []), "-C", str(place), "--home", str(tmp_path / "h")]
    assert _failed(monkeypatch, 2, *argv).endswith(" with -C PATH")
    assert json.loads(_run(monkeypatch, *argv, "--json")[1])["status"] == "bad_command_line"
    assert not (tmp_path / "h").exists()


@pytest.mark.parametrize("where", ["no directory", "no repository"])
def test_a_check_with_no_repository_exits_0_and_its_document_names_the_error(
    where: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A6 and A7 (D1, D5): `check` fails open, exit 0, its first line says so, and its
    `--json` document has `error`, the text of its failure's message."""
    place = tmp_path / "plain"
    if where == "no repository":
        place.mkdir()
    argv = ["check", "-C", str(place), "--home", str(tmp_path / "h")]
    code, out, _ = _run(monkeypatch, *argv)
    assert code == 0 and out.startswith("toki check: failed")
    code, out, _ = _run(monkeypatch, *argv, "--json")
    document = json.loads(out)
    assert (code, document["status"]) == (0, "failed_open")
    assert document["error"] == document["failure"]["message"]
    assert document["error"].endswith(" with -C PATH")


def test_a_check_that_did_not_fail_has_no_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert commands.CheckOutcome().to_dict()["error"] is None


def test_the_help_says_the_real_defaults(capsys: pytest.CaptureFixture[str]) -> None:
    """A8 (F32, F33): `--main`'s default starts with the saved branch, `--wait` is in seconds,
    and `-C` moves no other path."""
    with pytest.raises(SystemExit):
        cli.main(["check", "--help"])
    text = " ".join(capsys.readouterr().out.split())
    assert "(default: the one the repository's .toki/config.toml saves, else" in text
    assert "how many seconds to wait" in text and "(default: 2400, which is 40 minutes)" in text
    assert "a relative path given to another option is still read from the current" in text


@pytest.mark.parametrize("flag", [f for f in _GLOBAL_VALUES if f != "--json"])
def test_toki_alone_refuses_an_option_it_does_not_use(
    flag: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    """D4: `toki -C x`, with no command, does not take the option and print the start guide;
    only `--json` is the start guide's own."""
    code, out, err = _run(monkeypatch, flag, *_GLOBAL_VALUES[flag])
    assert (code, out) == (2, "")
    assert err.rstrip("\n").splitlines()[-1] == f"toki: error: unrecognized arguments: {flag}"


# The words **Terms** (the effort's spec) says to avoid with a person, beside `_INTERNAL`'s.
_AVOIDED = re.compile(
    r"\b(?:base (?:branch|index|commit)|merge base|embedder|units?|pieces?|presets?"
    r"|decision protocol|cutoff|threshold|proven duplicate|data home|home directory"
    r"|data folder|near_copies|build(?:s|ing)? (?:an? |the |its )?(?:commit's )?index"
    r"|build(?:s|ing)? it|build anew)\b"
)


def _said(text: str) -> str:
    """`text` without what this test does not judge: each finding's own lines (ADR-0035),
    the rules printed after them (ADR-0042), and the ids of findings and groups."""
    text = text.replace(files.decision_rules_text().rstrip("\n"), "")
    text = re.sub(r"(?m)^f-[0-9a-f]{16}  .*\n(?:  .*\n?)*", "", text)
    return re.sub(r"\bg-\w+-[0-9a-f]+\b", "", text)


def test_the_start_guide_and_every_help_use_the_words_a_newcomer_knows(
    capsys: pytest.CaptureFixture[str],
) -> None:
    """A2, A8: the words under **Terms**; `check` says it checks the work on your branch,
    committed or not, and its `--commits` example and `index --rev main`'s say what they do."""
    texts = {"guide": cli.START_GUIDE}
    for command in ("", *_COMMANDS):
        with pytest.raises(SystemExit):
            cli.main([command, "--help"] if command else ["--help"])
        texts[command] = capsys.readouterr().out
    for name, text in texts.items():
        assert _AVOIDED.search(text) is None, (name, _AVOIDED.search(text))
    flat = {name: " ".join(text.split()) for name, text in texts.items()}
    assert "check the work on your branch, committed or not" in flat["guide"]
    assert "Check the work on your branch, committed or not" in flat["check"]
    assert "uncommitted" not in flat["check"] + flat["guide"]
    assert "HEAD~1..HEAD the last commit, against the one before it" in flat["check"]
    assert "index the tip of main, which a check uses on a branch cut from it" in flat["index"]
    for name in ("", *(c for c in _COMMANDS if c != "instructions")):  # it uses no home
        assert "home (the folder for indexes and saved runs, --home)" in flat[name], name


def test_the_progress_line_says_what_it_counts(monkeypatch: pytest.MonkeyPatch) -> None:
    said = io.StringIO()
    monkeypatch.setattr(sys, "stderr", said)
    progress = cli._Progress("check", True, "the main branch")
    progress("parse", 1, 2)
    progress("embed", 40, None)
    lines = [line.removeprefix("\033[K") for line in said.getvalue().split("\r")]
    assert "toki check: reading files 1 of 2" in lines
    assert "toki check: embedding code: 40 functions and blocks done" in lines


def test_index_check_and_sweep_say_what_they_did_in_words_a_newcomer_knows(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, fake_embedder: None
) -> None:
    """A2 on success: the whole text `index`, `check` and `sweep` print, both streams, holds
    no internal term and no word **Terms** avoids; and `check` names the main branch it
    compared with (F60c), in its text and its document."""
    from fakes import FakeParser
    from test_cli import FAKE_CONFIG
    from test_pipeline import SUM_PRICES

    monkeypatch.setattr(pipeline, "make_parser", FakeParser)
    fx = GitFixture(tmp_path / "repo")
    fx.write("src/cart/total.ts", SUM_PRICES)
    fx.write("src/util/other.ts", SUM_PRICES.replace("sumPrices", "other").replace("+", "-"))
    base = fx.commit("base")
    config = tmp_path / "t1.toml"
    config.write_text(FAKE_CONFIG)
    where = ["-C", str(fx.root), "--home", str(tmp_path / "h"), "--config", str(config)]
    texts = []
    for argv in (["index"], ["index"], ["sweep"]):
        code, out, err = _run(monkeypatch, *argv, *where)
        assert code == 0, err
        texts.append(out + err)
    fx.write("src/orders/sum.ts", SUM_PRICES.replace("sumPrices", "orderTotal"))
    code, out, err = _run(monkeypatch, "check", *where)
    assert code == 0 and out.startswith("toki check: 1 finding\n"), out
    compared = out.splitlines()[1]
    assert compared.startswith(f"  compared with {base[:12]}, where your branch left main, ")
    texts.append(out + err)
    for text in texts:
        said = _said(text)
        assert _INTERNAL.search(said) is None, said
        assert _AVOIDED.search(said) is None, said
    document = json.loads(_run(monkeypatch, "check", *where, "--json")[1])
    assert document["main"] == "main" and document["base"] == base
    code, out, _ = _run(monkeypatch, "check", *where, "--commits", f"{base}..HEAD")
    assert out.splitlines()[1] == f"  compared with {base[:12]} under config t1"


def test_the_check_says_each_step_it_can_fail_at_in_words_that_are_so() -> None:
    """F42: no step claims what the check does not do (answers are not read by a check), and
    none is vague."""
    doing = " ".join(cli._DOING.values())
    for wrong in ("already answered", "preparing", "lining up"):
        assert wrong not in doing


def test_the_shipped_texts_name_only_what_the_tool_takes_and_prints() -> None:
    """A11 (F60): the section, the rules and the skill can be followed to the letter. Each
    option they quote in a `toki` command is one that command takes, and any other is taken
    by `check` or `answer`, the commands they tell a session to run; their answer words are
    `answer`'s; and the lines they name are lines `toki check` prints."""
    texts = (files.instructions_text(), files.decision_rules_text(), files.skill_text())
    told = cli._options_of("check") | cli._options_of("answer")
    names = "|".join(cli._parser().commands)
    quoted = re.compile(rf"(?m)(?:`|^)toki ({names})\b([^`\n]*)")
    for text in texts:
        for command, rest in quoted.findall(text):
            for option in _OPTION.findall(rest):
                assert option in cli._options_of(command), (command, option)
        rest = re.sub(r"`(?:git|rm) [^`]*`", "", quoted.sub("", text))
        for option in _OPTION.findall(rest):
            assert option in told, option
    rules = files.decision_rules_text()
    answer = cli._parser().commands["answer"]
    (verdict,) = [a for a in answer._actions if a.dest == "answer"]
    # The words the rules teach; the words before 0.10.0 are taken, never taught.
    assert verdict.metavar in rules and "|".join(commands.DECISIONS) in rules
    assert set(verdict.metavar.split("|")) <= set(verdict.choices or ())
    assert "right|wrong" not in rules
    found = cli._check_text(commands.CheckOutcome(base="a" * 40, config_version="v6", main="main"))
    failed = cli._check_text(commands.CheckOutcome(failure=("embed", "the model ran out")))
    empty = cli._check_text(commands.CheckOutcome(base="a" * 40, nothing_to_index=True))
    assert found.splitlines()[1].startswith("  compared with aaaaaaaaaaaa, where your branch")
    assert failed.startswith("toki check: failed") and empty.startswith("toki check: not checked")
    for text in (files.instructions_text(), files.skill_text()):
        flat = " ".join(text.split())
        assert "`toki check: failed` or `toki check: not checked`" in flat
        assert "`compared with` line" in flat and "`--main <branch>`" in flat


def test_a_repository_with_no_code_toki_reads_is_told_what_to_do() -> None:
    """F20: the warning ends with its step."""
    said = commands._none_parseable("at HEAD")
    assert said.endswith("so run it in a repository that holds some")


def test_setup_says_what_it_asks_did_and_left_in_words_a_newcomer_knows(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, fake_embedder: None
) -> None:
    """A2, A4, A9: the whole text `toki setup` prints, its questions included, with a wrong
    answer typed to each kind of question, holds no internal term and no word **Terms**
    avoids, and names only options `setup` takes."""
    monkeypatch.setattr(pipeline, "embedder_readiness", lambda config: (True, None))
    fx = _git(tmp_path)
    where = ["-C", str(fx.root), "--home", str(tmp_path / "h")]
    monkeypatch.setattr(cli, "_is_terminal", lambda stream: True)
    monkeypatch.setenv("NO_COLOR", "1")
    texts = []
    for argv, typed in (([], "x\n1\nmaybe\ny\ny\nn\n"), ([], "\n\n"), (["--yes"], "")):
        monkeypatch.setattr(sys, "stdin", io.StringIO(typed))
        code, out, err = _run(monkeypatch, "setup", *where, *argv)
        assert code == 0, err
        texts.append(out + err)
    monkeypatch.setattr(sys, "stdin", io.StringIO(""))
    texts.append("".join(_run(monkeypatch, "setup", *where, "--main", "main", "--no-skill")[1:]))
    for text in texts:
        said = _said(text.replace(files.instructions_text(), "").replace(files.skill_text(), ""))
        assert _INTERNAL.search(said) is None, said
        assert _AVOIDED.search(said) is None, said
        for named_for, option in _options_named(said, "setup"):
            assert option in cli._options_of(named_for), (named_for, option, said)
    assert "answer 1 for CLAUDE.md" in texts[0] and "answer y or n" in texts[0]
    assert "  next: commit " in texts[0] and "--main main: not saved" in texts[3]


def test_history_answer_and_status_say_what_they_did_in_words_a_newcomer_knows(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A1, A2, A4 (F12, F20, F40, F41): the whole text `history`, `answer` and `status` print
    holds no internal term and no word **Terms** avoids, and names only options its command
    takes; `history` counts branches, not sessions, says "failed" for a check that failed
    open, names a config by what it sets, not by a hash, and ends each line on a run it
    cannot read with a step; `answer` says when it changed an earlier answer and how
    `history` counts it."""
    monkeypatch.setattr(pipeline, "embedder_readiness", lambda config: (True, None))
    root = _git(tmp_path).root
    _, own = home.repo_home_for(root, tmp_path / "home")
    runs = own / "runs"
    save(runs, "1", {"f-aaaa": {"right": True}, "f-bbbb": {}}, version="t1")
    save(runs, "2", {"f-cccc": {"planted": True}}, version="t1", branch="test/plant")
    save(runs, "3", version="t1", status="failed_open")
    bad = save(runs, "4", {"f-dddd": {}}, version="t1")
    (bad / "answers.json").write_text('{"findings": [{"finding_id": "f-dddd", "user": 1}]}')
    (runs / "5").mkdir()  # no run.json
    other = save(runs, "6", version="t1")
    document = json.loads((other / "run.json").read_text())
    (other / "run.json").write_text(json.dumps({**document, "config_overrides": {"cut": 0.8}}))
    config = _config_file(tmp_path)  # version t1
    where = ["-C", str(root), "--home", str(tmp_path / "home")]
    said: dict[str, str] = {}
    for name, argv in {
        "history": ["history", *where, "--config", config],
        "answer": ["answer", *where, "f-aaaa", "wrong", "--changed"],
        "answer again": ["answer", *where, "f-aaaa", "right", "--note", "a guard"],
        "planted": ["answer", *where, "f-bbbb", "right", "--planted"],
        "agent": ["answer", *where, "f-bbbb", "--agent", "--decision", "keep", "--evidence", "x"],
        "status": ["status", *where, "--config", config],
    }.items():
        code, out, err = _run(monkeypatch, *argv)
        assert code == 0, err
        said[name] = out + err
    for name, text in said.items():
        assert _INTERNAL.search(text) is None, text
        assert _AVOIDED.search(text) is None, text
        assert "session" not in text and "overrides" not in text, text
        command = name if name in ("history", "status") else "answer"
        for named_for, option in _options_named(text, command):
            assert option in cli._options_of(named_for), (named_for, option, text)
    history = said["history"].splitlines()
    assert history[1] == "  runs: 4 (1 failed, 0 unfinished, 0 with no function to check)"
    assert history[2].startswith("  branches: 1 (with a run that checked a function; 1 more ")
    assert "t1 with cut = 0.8 (1 run)" in said["history"]
    assert "nothing counts them, so fix each by hand or delete its folder" in said["history"]
    assert "fix it by hand, in the shape `toki check` wrote it" in said["history"]
    assert said["answer"].splitlines()[-1].endswith("`toki history` counts it under config t1")
    assert said["answer again"].startswith(
        "toki answer: recorded the user's answer to f-aaaa, changing what an earlier answer said"
    )
    assert "  a real copy: yes (was no)\n" in said["answer again"]
    assert "  note: a guard\n" in said["answer again"]  # given for the first time: no "was"
    assert (
        said["planted"]
        .rstrip()
        .endswith("leaves it out of its counts, as a copy planted as a test")
    )
    assert "`toki history`" not in said["agent"]  # it counts only the user's answers
