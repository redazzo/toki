"""A9: the messages a person can see. Each failure below is raised as a user meets it, and
its text must name no internal term (a stage, a requirement or decision number, a Python
error class) and must end with the step that fixes it. The list is the one
`docs/records/2026/2026-12-06-cli-redesign/messages.md` lists for review; a new failure a
person can meet belongs here too.
"""

import ast
import io
import json
import re
import shutil
import sqlite3
import sys
import time
from collections.abc import Callable
from pathlib import Path

import anthropic
import httpx2
import pytest
from fixtures import GitFixture
from test_claude_judge import PAIR, _judge
from test_history import save

from toki import cli, pipeline
from toki.adapters import anthropic_key, claude_cli, files, home
from toki.adapters.claude_cli_judge import ClaudeCliJudge
from toki.adapters.git_repo import GitRepo
from toki.adapters.sqlite_store import SqliteStore
from toki.model import JUDGE_VERDICTS, Config, TokiError, reason_of

# What no message may say: a stage's or a step's internal name, a requirement, decision or
# filter number, an ADR, a Python error class, a "(s)" plural, or the old "failed open".
_INTERNAL = re.compile(
    r"\b(?:[FNDA]\d+|ADR|stage|load_index|map_units|merge_emit|pipeline|noise filter"
    r"|failed open|[A-Z]\w*Error)\b|\(s\)"
)


def _reason(raise_it: Callable[[], object]) -> str:
    """The reason of the `TokiError` (or `home.StepError`) `raise_it` raises."""
    try:
        raise_it()
    except TokiError as e:
        return reason_of(e)
    except home.StepError as e:  # not a `TokiError`
        return str(e)
    raise AssertionError("nothing was raised")


def _git(tmp_path: Path) -> GitFixture:
    fx = GitFixture(tmp_path / "repo")
    fx.write("a.ts", "export const a = 1;\n")
    fx.commit("first")
    return fx


def _no_key(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> str:
    for name in anthropic_key.API_KEY_VARS:
        monkeypatch.delenv(name, raising=False)
    return _reason(lambda: anthropic_key.api_key("claude_judge"))


def _no_claude(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> str:
    monkeypatch.setattr(shutil, "which", lambda name: None)
    return _reason(lambda: ClaudeCliJudge("sonnet", "low"))


def _claude_fails(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> str:
    return _reason(lambda: claude_cli.parse_cli('{"is_error": true, "result": "Not logged in"}'))


def _api_refuses_key(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> str:
    request = httpx2.Request("POST", "https://api.anthropic.com/v1/messages")
    response = httpx2.Response(401, request=request)
    refused = anthropic.AuthenticationError("invalid x-api-key", response=response, body=None)
    judge, _ = _judge(refused)
    return _reason(lambda: judge.classify(PAIR, JUDGE_VERDICTS, True))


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
    root = _git(tmp_path).root
    return _reason(lambda: home.home_for(root / "data", root))


def _lock_held(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> str:
    monkeypatch.setattr(home, "_POLL_S", 0.01)
    lock = tmp_path / "lock"
    with home.locked(lock, 5):
        # flock locks per open file, so a second open in this process waits on the first.
        return _reason(lambda: home.locked(lock, 0.05).__enter__())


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


def _out_of_time(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> str:
    run = pipeline._Run(Config("t1", time_budget_s=1.0), time.monotonic() - 10)
    return _reason(lambda: run.check_budget("judge"))


def _bad_config_file(tmp_path: Path) -> str:
    path = tmp_path / "bad.toml"
    path.write_text('version = "t1"\ntop_k = 0\n')
    return str(path)


def _bad_config(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> str:
    path = _bad_config_file(tmp_path)
    said = io.StringIO()
    monkeypatch.setattr(sys, "stderr", said)
    assert cli.main(["index", "-C", str(_git(tmp_path).root), "--config", path]) == 2
    return said.getvalue().rstrip("\n")


def _check_bad_config(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> str:
    path = _bad_config_file(tmp_path)
    said = io.StringIO()
    monkeypatch.setattr(sys, "stdout", said)
    where = ["-C", str(_git(tmp_path).root), "--home", str(tmp_path / "h")]
    assert cli.main(["check", *where, "--config", path, "--json"]) == 0
    message: str = json.loads(said.getvalue())["failure"]["message"]
    return message


def _setup_says(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, *extra: str) -> str:
    said = io.StringIO()
    monkeypatch.setattr(sys, "stderr", said)
    cli.main(["setup", "-C", str(_git(tmp_path).root), "--home", str(tmp_path / "h"), *extra])
    return said.getvalue().rstrip("\n")


def _setup_config_file(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> str:
    return _setup_says(tmp_path, monkeypatch, "--config", "./mine.toml")


def _setup_cannot_write(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> str:
    def refused(root: Path, name: str, text: str) -> Path:
        raise PermissionError(13, "Permission denied", str(root / name))

    monkeypatch.setattr(files, "write_repository_file", refused)
    return _setup_says(tmp_path, monkeypatch, "--yes")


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
    said = io.StringIO()
    monkeypatch.setattr(sys, "stderr", said)
    cli.main(["answer", "-C", str(root), "--home", str(tmp_path / "home"), *args])
    return said.getvalue().rstrip("\n")


def _answer_no_such_finding(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> str:
    return _answer_says(tmp_path, monkeypatch, "f-cc", "right")


def _answer_two_findings(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> str:
    return _answer_says(tmp_path, monkeypatch, "f-aa", "right")


def _answer_no_such_run(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> str:
    return _answer_says(tmp_path, monkeypatch, "f-aaaa", "right", "--run", "9")


def _answer_mixed(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> str:
    return _answer_says(tmp_path, monkeypatch, "f-aaaa", "right", "--agent")


def _status_says(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, name: str, repo: Path) -> str:
    """The problem `toki status` reports for `name` in the repository at `repo`."""
    said = io.StringIO()
    monkeypatch.setattr(sys, "stdout", said)
    cli.main(["status", "--json", "-C", str(repo), "--home", str(tmp_path / "home")])
    problem: str = json.loads(said.getvalue())["items"][name]["problem"]
    return problem


def _status_no_commit(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> str:
    return _status_says(tmp_path, monkeypatch, "repository", GitFixture(tmp_path / "repo").root)


def _status_no_main(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> str:
    fx = _git(tmp_path)
    fx._git("branch", "-m", "main", "trunk")
    return _status_says(tmp_path, monkeypatch, "main_branch", fx.root)


# Each failure, and the words of the step that fixes it, at its end.
FAILURES = {
    "no API key": (_no_key, 'judge_backend = "cli" in the repository\'s .toki/config.toml'),
    "no claude command": (_no_claude, "ANTHROPIC_API_KEY set"),
    "claude command fails": (_claude_fails, "works and is signed in"),
    "API refuses the key": (_api_refuses_key, "check ANTHROPIC_API_KEY"),
    "not a repository": (_not_a_repository, "name one with -C PATH"),
    "no such commit": (_no_such_commit, "(`git log --oneline` lists them)"),
    "git not installed, naming a commit": (_no_git_for_a_commit, "install git"),
    "git not installed, reading a revision": (_no_git_for_a_rev, "install git"),
    "no merge base": (_no_merge_base, "check two commits with --commits A..B"),
    "home inside the repository": (_home_inside, "--home or TOKI_HOME"),
    "lock held too long": (_lock_held, "wait longer with --wait SECONDS"),
    "store of another schema": (_store_of_another_schema, "store.sqlite-shm"),
    "no index of the commit": (_no_build, "no commit is indexed yet"),
    "out of time": (_out_of_time, "in the repository's .toki/config.toml"),
    "bad config": (_bad_config, "fix it, or name another with --config"),
    "check, bad config": (_check_bad_config, "fix it, or name another with --config"),
    "a bug": (_a_bug, "please report it"),
    "sweep report not writable": (_sweep_out_unwritable, "give --out a path you can write"),
    "answer to no such finding": (_answer_no_such_finding, "lists the findings not yet read)"),
    "answer to two findings": (_answer_two_findings, "give more of the id"),
    "answer in no such run": (_answer_no_such_run, "the latest run that showed the finding"),
    "answer that mixes the forms": (_answer_mixed, "`toki answer --help` shows both forms"),
    "status, no commit yet": (_status_no_commit, "commit some code first"),
    "status, no main branch": (_status_no_main, "under [repository] in .toki/config.toml"),
    "setup, --config names a file": (_setup_config_file, "or leave --config out"),
    "setup cannot write a file": (_setup_cannot_write, "then run toki setup again"),
}


@pytest.mark.parametrize("name", FAILURES)
def test_a_failure_says_what_happened_and_ends_with_the_fix(
    name: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    make, fix = FAILURES[name]
    message = make(tmp_path, monkeypatch)
    assert message.endswith(fix), message
    assert _INTERNAL.search(message) is None or name == "a bug", message


def test_the_start_guide_and_every_help_name_no_internal_term(
    capsys: pytest.CaptureFixture[str],
) -> None:
    texts = [cli.START_GUIDE, cli.REVIEW_REPLACED, cli.EXIT_CODES, cli.CHECK_EXIT_CODES]
    commands = ["check", "status", "setup", "history", "answer", "index", "sweep", "instructions"]
    for command in ([], *([c] for c in commands)):
        with pytest.raises(SystemExit):
            cli.main([*command, "--help"])
        texts.append(capsys.readouterr().out)
    for text in texts:
        assert _INTERNAL.search(text) is None, text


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
    assert {"setup", "index", "lock", "load_index", "judge", "merge_emit"} <= steps
    assert steps - cli._DOING.keys() == set()
