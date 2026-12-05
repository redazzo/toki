"""`toki review` (A3-A6): real git, index and store; fake parser, embedder and judge."""

import fcntl
import hashlib
import json
import os
import shutil
import subprocess
import sys
import threading
import time
from datetime import UTC, datetime
from importlib.metadata import version
from pathlib import Path
from typing import Any

import pytest
from fakes import FakeEmbedder, FakeJudge, FakeParser
from fixtures import GitFixture, mr
from test_pipeline import SUM_PRICES, reuse_sum_prices

from toki import cli, pipeline, review
from toki.adapters import review_home
from toki.model import AdapterError, Config, Proof, ProofForm

CONFIG = 'version = "t1"\nembedding_model = "fake-bag-of-tokens"\nprompt_version = "fake-p1"\n'
COPY = SUM_PRICES.replace("sumPrices", "orderTotal")


class Setup:
    def __init__(self, tmp: Path) -> None:
        self.fx = GitFixture(tmp / "repo")
        self.fx.write("src/cart/total.ts", SUM_PRICES)
        self.fx.write(".gitignore", "ignored.ts\n")
        self.base = self.fx.commit("base")
        self.home = tmp / "home"
        self.config = tmp / "t1.toml"
        self.config.write_text(CONFIG)

    def run(self, *extra: str) -> int:
        where = ["--home", str(self.home), "--config", str(self.config)]
        return cli.main(["review", str(self.fx.root), *where, *extra])

    def runs(self) -> list[Path]:
        return sorted(self.home.glob("*/runs/*"))

    def saved(self, name: str) -> Any:
        return json.loads((self.runs()[-1] / name).read_text())

    def git(self, *args: str) -> str:
        cmd = ["git", "-C", str(self.fx.root), *args]
        return subprocess.run(cmd, capture_output=True, text=True, check=True).stdout


@pytest.fixture
def setup(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Setup:
    monkeypatch.setattr(pipeline, "make_parser", FakeParser)
    monkeypatch.setattr(pipeline, "make_embedder", lambda config: FakeEmbedder())
    monkeypatch.setattr(pipeline, "make_judge", lambda config: FakeJudge(reuse_sum_prices))
    return Setup(tmp_path)


def state(s: Setup) -> tuple[bytes, str, str, dict[str, bytes]]:
    index = (s.fx.root / ".git/index").read_bytes()
    files = {
        str(p.relative_to(s.fx.root)): p.read_bytes()
        for p in s.fx.root.rglob("*")
        if p.is_file() and ".git" not in p.parts
    }
    refs = s.git("for-each-ref") + s.git("reflog", "--all") + s.git("rev-parse", "HEAD")
    return index, refs, s.git("stash", "list"), files


@pytest.mark.parametrize("staged", [False, True])
def test_checks_uncommitted_work_and_changes_nothing(
    setup: Setup, capsys: pytest.CaptureFixture[str], staged: bool
) -> None:
    setup.fx.write("src/orders/sum.ts", COPY)  # untracked, or staged
    setup.fx.write("src/cart/total.ts", SUM_PRICES + "\n// edited\n")  # tracked, unstaged
    if staged:
        setup.git("add", "src/orders/sum.ts")
    before = state(setup)
    assert setup.run() == 0
    assert state(setup) == before
    out = capsys.readouterr().out
    assert "reuse_existing" in out and "src/orders/sum.ts" in out and "Call sumPrices." in out
    patch = (setup.runs()[-1] / "snapshot.patch").read_text()
    assert "src/orders/sum.ts" in patch and "// edited" in patch


def test_snapshot_leaves_ignored_files_out(setup: Setup) -> None:
    setup.fx.write("ignored.ts", COPY)
    commit = review_home.snapshot(setup.fx.root)
    assert "ignored.ts" not in setup.git("ls-tree", "-r", "--name-only", commit).split()


def test_the_base_is_the_merge_base(setup: Setup) -> None:
    setup.git("switch", "-q", "-c", "work")
    setup.fx.write("src/orders/sum.ts", COPY)
    head = setup.fx.commit("work")
    setup.git("switch", "-q", "main")
    setup.fx.write("src/later.ts", "export const x = 1;\n")
    setup.fx.commit("main moved on")
    setup.git("switch", "-q", "work")
    setup.run()
    run = setup.saved("run.json")
    assert (run["base"], run["head_commit"], run["branch"]) == (setup.base, head, "work")


def test_prints_none(setup: Setup, capsys: pytest.CaptureFixture[str]) -> None:
    assert setup.run() == 0
    out = capsys.readouterr().out
    assert "toki review: none" in out and "Record each finding's answers" not in out
    assert setup.saved("answers.json") == {"findings": []}


def test_not_similar_is_not_printed(
    setup: Setup, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    finding = {"finding_id": "f-not-shown", "verdict": "not_similar"}
    document = {"findings": [finding], "failure": None}
    monkeypatch.setattr(review, "_index_and_check", lambda *a: document)
    setup.run()
    out = capsys.readouterr().out
    assert "toki review: none" in out and "f-not-shown" not in out


@pytest.mark.parametrize(
    ("proof", "expected"),
    [
        (None, []),
        (
            Proof(ProofForm.VERBATIM, 1, mr((1, 9), (1, 9))),
            ["  proof: the largest matched run is a verbatim copy"],
        ),
        (
            Proof(ProofForm.RENAMED, 1, mr((1, 9), (1, 9))),
            ["  proof: the largest matched run is a copy with identifiers or literals changed"],
        ),
    ],
)
def test_prints_a_proven_pairs_form(proof: Proof | None, expected: list[str]) -> None:
    unit = {"file": "src/a.ts", "lines": [1, 9], "symbol": "f"}
    finding = {
        "finding_id": "f-1",
        "verdict": "reuse_existing",
        "confidence": 0.9,
        "new_unit": unit,
        "match_unit": unit,
        "matched_ranges": [],
        "proof": None if proof is None else proof.to_dict(),
        "proposed_change": "",
        "reasoning": "same",
    }
    proof_lines = [line for line in review._findings([finding]).splitlines() if "proof:" in line]
    assert proof_lines == expected


def test_says_when_the_check_fails_open(
    setup: Setup, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    def broken(config: Config) -> None:
        raise AdapterError("claude_cli", "logged out")

    monkeypatch.setattr(pipeline, "make_judge", broken)
    assert setup.run() == 0
    out = capsys.readouterr().out
    run = setup.saved("run.json")
    assert run["status"] == "failed_open" and "logged out" in run["failure"]["message"]
    assert f"failed open at {run['failure']['stage']}: " in out and "none" not in out
    assert "without `--if-missing`" not in out


def test_a_reused_build_with_its_files_gone_says_how_to_rebuild(
    setup: Setup, capsys: pytest.CaptureFixture[str]
) -> None:
    setup.fx.write("src/orders/sum.ts", COPY)
    assert setup.run() == 0
    shutil.rmtree(next(setup.home.glob("repo-*/data/index")))
    capsys.readouterr()
    assert setup.run() == 0
    out = capsys.readouterr().out
    assert "failed open at load_index" in out
    assert "rebuild it with `toki index` without `--if-missing`" in out


def test_says_when_the_index_fails_and_unlocks(
    setup: Setup, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    def broken(config: Config) -> None:
        raise RuntimeError("no model")

    with monkeypatch.context() as m:
        m.setattr(pipeline, "make_embedder", broken)
        assert setup.run() == 0
    out = capsys.readouterr().out
    assert "failed open at index: RuntimeError: no model" in out
    assert "(answers.json, run.json)" in out  # no findings.json to point at
    assert setup.saved("run.json")["status"] == "failed_open"
    with next(setup.home.glob("*/lock")).open("w") as f:
        fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)  # raises if still held


def test_a_bad_config_or_main_branch_fails_open(
    setup: Setup, capsys: pytest.CaptureFixture[str]
) -> None:
    assert setup.run("--main", "nope") == 0
    out = capsys.readouterr().out
    assert "failed open at git" in out
    assert out.splitlines() == [
        "toki review: failed open at git: no main branch 'nope', locally or on origin: nothing"
        " was checked; name this repository's main branch with --main"
    ]
    assert setup.runs() == []
    setup.config.write_text("nonsense = 1\n")
    assert setup.run() == 0
    assert "failed open at index: toki: bad config" in capsys.readouterr().out


def test_a_base_with_nothing_to_index_is_not_checked(
    setup: Setup, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    docs = GitFixture(tmp_path / "docs")
    docs.write("README.md", "No code here.\n")
    base = docs.commit("docs")
    docs.write("src/orders/sum.ts", COPY)
    where = ["--home", str(setup.home), "--config", str(setup.config)]
    assert cli.main(["review", str(docs.root), *where]) == 0
    out = capsys.readouterr().out
    assert f"toki review: not checked: no function at the base, {base[:12]}" in out
    assert "not even against itself" in out
    assert "failed open" not in out and "(answers.json, run.json)" in out
    run_dir = next(setup.home.glob("docs-*/runs/*"))
    run = json.loads((run_dir / "run.json").read_text())
    assert (run["status"], run["failure"]) == ("not_checked", None)


def test_a_repository_with_no_source_root_says_so_in_one_line(
    setup: Setup, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    lib = GitFixture(tmp_path / "lib")
    lib.write("lib/cart/total.ts", SUM_PRICES)
    lib.commit("base")
    lib.write("lib/orders/sum.ts", COPY)
    where = ["--home", str(setup.home), "--config", str(setup.config)]
    assert cli.main(["review", str(lib.root), *where]) == 0
    said = [line for line in capsys.readouterr().out.splitlines() if "source_roots" in line]
    assert len(said) == 1
    assert said[0].startswith(
        "toki review: warning: no file is under a source_roots directory (src)"
    )
    run = json.loads((next(setup.home.glob("lib-*/runs/*")) / "run.json").read_text())
    assert run["status"] == "ok" and run["warnings"] == [said[0].split("warning: ", 1)[1]]


def test_a_source_root_at_any_depth_or_a_config_naming_none_gets_no_warning(
    setup: Setup, capsys: pytest.CaptureFixture[str]
) -> None:
    assert review._no_source_root(str(setup.config), ["packages/api/src/a.ts", "README.md"]) == []
    assert len(review._no_source_root(str(setup.config), ["src", "lib/a.ts"])) == 1
    setup.config.write_text(CONFIG + "source_roots = []\n")
    assert review._no_source_root(str(setup.config), ["lib/a.ts"]) == []
    setup.config.write_text("nonsense = 1\n")
    assert review._no_source_root(str(setup.config), ["lib/a.ts"]) == []
    setup.config.write_text(CONFIG)
    setup.run()
    assert "warning" not in capsys.readouterr().out
    assert setup.saved("run.json")["warnings"] == []


def test_a_clone_with_only_origin_main_uses_it(setup: Setup, tmp_path: Path) -> None:
    clone = tmp_path / "clone"
    subprocess.run(["git", "clone", "-q", str(setup.fx.root), str(clone)], check=True)
    subprocess.run(["git", "-C", str(clone), "switch", "-q", "-c", "work"], check=True)
    subprocess.run(["git", "-C", str(clone), "branch", "-q", "-D", "main"], check=True)
    (clone / "src/orders").mkdir(parents=True)
    (clone / "src/orders/sum.ts").write_text(COPY)
    where = ["--home", str(setup.home), "--config", str(setup.config)]
    assert cli.main(["review", str(clone), *where]) == 0
    run_dir = next(setup.home.glob("clone-*/runs/*"))
    run = json.loads((run_dir / "run.json").read_text())
    assert (run["status"], run["base"]) == ("ok", setup.base)
    assert run["main_ref"] == "refs/remotes/origin/main"


def test_the_local_main_branch_comes_first(setup: Setup) -> None:
    setup.run()
    assert setup.saved("run.json")["main_ref"] == "refs/heads/main"


@pytest.fixture
def fast_poll(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(review_home, "_POLL_S", 0.02)


def test_a_second_run_waits_for_the_first(tmp_path: Path, fast_poll: None) -> None:
    lock = tmp_path / "lock"
    order: list[str] = []

    def second() -> None:
        with review_home.locked(lock, 5):
            order.append("second")

    with review_home.locked(lock, 5):
        thread = threading.Thread(target=second)
        thread.start()
        time.sleep(0.2)
        order.append("first")
    thread.join(5)
    assert not thread.is_alive() and order == ["first", "second"]


def test_a_queue_of_healthy_runs_does_not_time_out(tmp_path: Path, fast_poll: None) -> None:
    """Three runs of 0.4 s each, a 0.6 s limit: the last waits 0.8 s, but no run is stuck."""
    lock = tmp_path / "lock"
    errors: list[Exception] = []

    def run() -> None:
        try:
            with review_home.locked(lock, 0.6):
                time.sleep(0.4)
        except Exception as e:
            errors.append(e)

    threads = [threading.Thread(target=run) for _ in range(3)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(10)
    assert not any(t.is_alive() for t in threads) and errors == []


@pytest.mark.parametrize("value", ["nan", "inf", "-1", "soon"])
def test_a_bad_wait_is_a_bad_command_line(setup: Setup, value: str) -> None:
    with pytest.raises(SystemExit) as e:
        setup.run("--wait", value)
    assert e.value.code == 2


def test_a_run_held_up_too_long_fails_open(
    setup: Setup, capsys: pytest.CaptureFixture[str], fast_poll: None
) -> None:
    assert setup.run() == 0  # creates the repository's directory and lock
    capsys.readouterr()
    with next(setup.home.glob("*/lock")).open("w") as f:
        fcntl.flock(f, fcntl.LOCK_EX)
        assert setup.run("--wait", "0.3") == 0
    assert "failed open at lock: one run has held" in capsys.readouterr().out
    assert setup.saved("run.json")["failure"]["stage"] == "lock"


def test_runs_in_the_same_microsecond_get_their_own_directory(
    setup: Setup, monkeypatch: pytest.MonkeyPatch
) -> None:
    frozen = datetime(2026, 11, 27, tzinfo=UTC)

    class Clock:
        @staticmethod
        def now(tz: object = None) -> datetime:
            return frozen

    monkeypatch.setattr(review, "datetime", Clock)
    setup.run()
    setup.run()
    assert len(setup.runs()) == 2
    assert all(json.loads((r / "run.json").read_text())["status"] == "ok" for r in setup.runs())


def test_two_runs_at_once_both_finish(setup: Setup, tmp_path: Path) -> None:
    """Two processes re-index one base in one data directory; neither fails open."""
    setup.fx.write("src/orders/sum.ts", COPY)
    tests = Path(__file__).parent
    code = (
        "import sys\n"
        "from fakes import FakeEmbedder, FakeJudge, FakeParser\n"
        "from test_pipeline import reuse_sum_prices\n"
        "from toki import cli, pipeline\n"
        "pipeline.make_parser = FakeParser\n"
        "pipeline.make_embedder = lambda c: FakeEmbedder()\n"
        "pipeline.make_judge = lambda c: FakeJudge(reuse_sum_prices)\n"
        "cli.main(['review', *sys.argv[1:]])\n"
    )
    args = [str(setup.fx.root), "--home", str(setup.home), "--config", str(setup.config)]
    env = {**os.environ, "PYTHONPATH": f"{tests}{os.pathsep}{tests.parent}"}
    procs = [
        subprocess.Popen(
            [sys.executable, "-c", code, *args],
            env=env,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        for _ in range(2)
    ]
    results = [p.communicate(timeout=60) for p in procs]
    if not all("reuse_existing" in out for out, _ in results):
        # Spelled out, as pytest would cut the middle.
        pytest.fail("\n---\n".join(f"stdout:\n{out}\nstderr:\n{err}" for out, err in results))
    statuses = [json.loads((r / "run.json").read_text())["status"] for r in setup.runs()]
    assert statuses == ["ok", "ok"]


def test_saves_the_run_with_room_for_answers(setup: Setup) -> None:
    setup.fx.write("src/orders/sum.ts", COPY)
    setup.run()
    run = setup.saved("run.json")
    assert run["base"] == run["head_commit"] == setup.base and run["snapshot"] != setup.base
    ids = [f["finding_id"] for f in setup.saved("findings.json")["findings"]]
    answers = setup.saved("answers.json")["findings"]
    assert ids and [a["finding_id"] for a in answers] == ids
    assert set(answers[0]) == {"finding_id", "llm", "user"}
    assert answers[0]["user"] == {
        "decision": None,
        "note": None,
        "right": None,
        "led_to_change": None,
        "planted": None,
    }
    assert setup.fx.root not in setup.runs()[-1].parents
    assert run["config_version"] == "t1" and run["warnings"] == []
    assert run["toki"]["version"] == version("toki")  # the version alone repeats between releases


def test_a_closed_output_still_saves_the_whole_run(
    setup: Setup, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    class Gone:
        """A reader that has gone away, as with `| head`."""

        def __init__(self) -> None:
            self.sink = (tmp_path / "sink").open("w")

        def write(self, text: str) -> int:
            raise BrokenPipeError

        def flush(self) -> None:
            raise BrokenPipeError

        def fileno(self) -> int:
            return self.sink.fileno()

    setup.fx.write("src/orders/sum.ts", COPY)
    monkeypatch.setattr(sys, "stdout", Gone())
    assert setup.run() == 0
    assert setup.saved("run.json")["status"] == "ok"
    assert setup.saved("answers.json")["findings"]


def test_a_rejected_cli_argument_fails_open() -> None:
    with pytest.raises(review.ReviewError) as e:
        review._toki(cli.main, "index", "--no-such-flag")
    assert e.value.stage == "index"


def test_a_hooks_git_variables_do_not_redirect_it(
    setup: Setup, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    other = GitFixture(tmp_path / "other")
    other.write("x.ts", "export const x = 1;\n")
    other.commit("other")
    monkeypatch.setenv("GIT_DIR", str(other.root / ".git"))
    monkeypatch.setenv("GIT_INDEX_FILE", str(other.root / ".git" / "index"))
    assert review_home._git(setup.fx.root, "rev-parse", "HEAD") == setup.base


def test_a_base_already_indexed_is_reused_not_rebuilt(
    setup: Setup, monkeypatch: pytest.MonkeyPatch
) -> None:
    """ADR-0013: each run indexes with `--if-missing`, so the base is built once."""
    published: list[str] = []
    real = pipeline.build_index

    def counted(*args: Any) -> pipeline.IndexResult:
        result = real(*args)
        published.append(result.info.build)
        return result

    monkeypatch.setattr(pipeline, "build_index", counted)
    setup.fx.write("src/orders/sum.ts", COPY)
    assert setup.run() == 0
    assert setup.run() == 0
    assert len(published) == 1 and len(setup.runs()) == 2
    assert all(json.loads((r / "run.json").read_text())["status"] == "ok" for r in setup.runs())


def test_keeps_what_a_successful_index_warns(
    setup: Setup, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    real = review._toki

    def warns(toki: review.Toki, *argv: str) -> tuple[int, str]:
        code, err = real(toki, *argv)
        return (code, "old builds were not pruned") if argv[0] == "index" else (code, err)

    monkeypatch.setattr(review, "_toki", warns)
    setup.run()
    assert "warning: old builds were not pruned" in capsys.readouterr().out
    assert setup.saved("run.json")["warnings"] == ["old builds were not pruned"]


def test_git_paths_do_not_need_git_2_31(
    setup: Setup, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Git before 2.31 echoes `--path-format=absolute` back, so it is never passed."""
    real, copied = review_home._git, []

    def old_git(root: Path, *args: str, env: dict[str, str] | None = None) -> str:
        return (
            "--path-format=absolute"
            if "--path-format=absolute" in args
            else real(root, *args, env=env)
        )

    def copy2(source: Path, target: Path) -> None:
        copied.append(source)

    monkeypatch.setattr(review_home, "_git", old_git)
    monkeypatch.setattr(review_home.shutil, "copy2", copy2)
    tree = tmp_path / "tree"
    setup.git("worktree", "add", "-q", "-b", "side", str(tree))
    common = os.fsencode(setup.fx.root / ".git")
    assert review_home.repo_key(setup.fx.root) == f"repo-{hashlib.sha256(common).hexdigest()[:8]}"
    assert review_home.repo_key(tree) == review_home.repo_key(setup.fx.root)
    review_home.snapshot(setup.fx.root)
    review_home.snapshot(tree)
    assert copied == [setup.fx.root / ".git/index", setup.fx.root / ".git/worktrees/tree/index"]


def test_a_symlinked_git_directory_is_shared_with_its_worktrees(
    setup: Setup, tmp_path: Path
) -> None:
    """In the main checkout git prints `.git` unresolved, in a worktree the link's target."""
    store = tmp_path / "gitstore"
    (setup.fx.root / ".git").rename(store)
    (setup.fx.root / ".git").symlink_to(store)
    tree = tmp_path / "tree"
    setup.git("worktree", "add", "-q", "-b", "side", str(tree))
    assert review_home.repo_key(tree) == review_home.repo_key(setup.fx.root)


def test_worktrees_share_a_directory_and_namesakes_do_not(setup: Setup, tmp_path: Path) -> None:
    tree = tmp_path / "tree"
    setup.git("worktree", "add", "-q", "-b", "side", str(tree))
    other = GitFixture(tmp_path / "elsewhere" / "repo")
    assert review_home.repo_key(tree) == review_home.repo_key(setup.fx.root)
    assert review_home.repo_key(other.root) != review_home.repo_key(setup.fx.root)


def test_tally_counts_a_real_runs_answers_and_checks_nothing(
    setup: Setup,
    capsys: pytest.CaptureFixture[str],
) -> None:
    setup.fx.write("src/orders/sum.ts", COPY)
    setup.run()
    assert "Record each finding's answers in answers.json" in capsys.readouterr().out
    answers = setup.saved("answers.json")
    answers["findings"][0]["user"]["right"] = True
    (setup.runs()[-1] / "answers.json").write_text(json.dumps(answers))

    assert setup.run("--tally") == 0
    out = capsys.readouterr().out
    assert "config t1" in out and "sessions: 1 " in out and "findings shown: 1 " in out
    assert "read by a person: 1, right: 1" in out and "not yet read" not in out
    assert len(setup.runs()) == 1  # the tally saved no run


def test_tally_fails_open_on_a_config_with_no_version(
    setup: Setup,
    capsys: pytest.CaptureFixture[str],
) -> None:
    setup.config.write_text("")
    assert setup.run("--tally") == 0
    assert "failed open at config" in capsys.readouterr().out


def test_tally_says_why_a_config_cannot_be_read(
    setup: Setup, capsys: pytest.CaptureFixture[str]
) -> None:
    where = [str(setup.fx.root), "--home", str(setup.home), "--tally"]
    assert cli.main(["review", *where, "--config", "nosuch"]) == 0
    out = capsys.readouterr().out
    assert "failed open at config: no shipped config named 'nosuch'" in out
    assert "give its path" in out


def test_review_defaults_to_the_shipped_name_and_reads_no_home_at_start() -> None:
    args = cli._parser().parse_args(["review"])
    assert args.config == "v2" and args.home is None
    # No command needs a home directory to start (`Path.home()` raises with no HOME and no
    # passwd entry): the default is read when a review runs, never at import.
    code = (
        "import pathlib\n"
        "def no_home(): raise RuntimeError('Could not determine home directory.')\n"
        "pathlib.Path.home = staticmethod(no_home)\n"
        "import toki.cli\n"
    )
    subprocess.run([sys.executable, "-c", code], check=True)


def test_config_takes_a_shipped_name(setup: Setup, capsys: pytest.CaptureFixture[str]) -> None:
    where = [str(setup.fx.root), "--home", str(setup.home), "--tally"]
    assert cli.main(["review", *where, "--config", "v1"]) == 0
    assert "toki review tally: config v1, " in capsys.readouterr().out
    assert cli.main(["review", *where]) == 0  # the default
    assert "toki review tally: config v2, " in capsys.readouterr().out


def test_config_keeps_a_file_whose_path_shortens_to_a_shipped_name(
    setup: Setup, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(setup.home.parent)
    Path("v2").write_text('version = "mine"\n', encoding="utf-8")
    where = [str(setup.fx.root), "--home", str(setup.home), "--tally"]
    assert cli.main(["review", *where, "--config", "./v2"]) == 0
    assert "toki review tally: config mine, " in capsys.readouterr().out


def test_a_config_that_is_not_text_fails_open_and_the_run_is_still_saved(
    setup: Setup, capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    bad = tmp_path / "bad.toml"
    bad.write_bytes(b"\xff\xfe")
    assert setup.run("--config", str(bad)) == 0
    assert "failed open" in capsys.readouterr().out
    assert cli.main(["review", str(setup.fx.root), "--home", str(setup.home), "--tally"]) == 0
    assert " 0 unreadable" in capsys.readouterr().out
