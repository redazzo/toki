"""`toki check` (A1, A3): real git, index and store; fake parser and embedder; no judge
(ADR-0035).

Also `toki review`, now an unknown command; and `toki history` over the runs `check` saves."""

import dataclasses
import fcntl
import hashlib
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
from datetime import UTC, datetime
from importlib.metadata import version
from pathlib import Path
from typing import Any

import pytest
from conftest import CountedBuilds
from fakes import FakeParser
from fixtures import GitFixture, mr
from test_pipeline import SUM_PRICES

from toki import cli, commands, pipeline
from toki.adapters import files, home
from toki.adapters.files import read_config
from toki.adapters.sqlite_store import SqliteStore
from toki.model import (
    AdapterError,
    Company,
    CompanyBasis,
    Level,
    LineRange,
    Member,
    Proof,
    ProofForm,
    UnitRef,
)

CONFIG = 'version = "t1"\nembedding_model = "fake-bag-of-tokens"\n'
COPY = SUM_PRICES.replace("sumPrices", "orderTotal")
# The decision rules' first line, which `toki check` prints only after findings (ADR-0042, d3).
RULES = files.decision_rules_text().splitlines()[0]


class Setup:
    def __init__(self, tmp: Path) -> None:
        self.fx = GitFixture(tmp / "repo")
        self.fx.write("src/cart/total.ts", SUM_PRICES)
        self.fx.write(".gitignore", "ignored.ts\n")
        self.base = self.fx.commit("base")
        self.home = tmp / "home"
        self.config = tmp / "t1.toml"
        self.config.write_text(CONFIG)

    def run(self, *extra: str, repo: Path | None = None) -> int:
        where = ["--home", str(self.home), "--config", str(self.config)]
        return cli.main(["check", "-C", str(repo or self.fx.root), *where, *extra])

    def history(self, *extra: str) -> int:
        where = ["--home", str(self.home), "--config", str(self.config)]
        return cli.main(["history", "-C", str(self.fx.root), *where, *extra])

    def runs(self) -> list[Path]:
        return sorted(self.home.glob("*/runs/*"))

    def saved(self, name: str) -> Any:
        return json.loads((self.runs()[-1] / name).read_text())

    def git(self, *args: str) -> str:
        return self.fx._git(*args)  # the fixture's own config: CI has no git identity


@pytest.fixture
def setup(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, fake_embedder: None) -> Setup:
    monkeypatch.setattr(pipeline, "make_parser", FakeParser)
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
    assert "src/orders/sum.ts" in out and "  match: src/cart/total.ts:1-10 sumPrices" in out
    assert re.search(r"\nf-[0-9a-f]{16}  cosine [01]\.\d{3} \(fake-bag-of-tokens\)\n", out)
    assert f"  compared with {setup.base[:12]}, where your branch left main, under config " in out
    patch = (setup.runs()[-1] / "snapshot.patch").read_text()
    assert "src/orders/sum.ts" in patch and "// edited" in patch


def test_snapshot_leaves_ignored_files_out(setup: Setup) -> None:
    setup.fx.write("ignored.ts", COPY)
    commit = home.snapshot(setup.fx.root)
    assert "ignored.ts" not in setup.git("ls-tree", "-r", "--name-only", commit).split()


def test_a_home_inside_the_repository_never_enters_the_work_checked(setup: Setup) -> None:
    """ADR-0043: allowed, and its indexes and runs stay out of every snapshot."""
    setup.home = setup.fx.root / ".toki-home"
    setup.fx.write("src/orders/sum.ts", COPY)
    assert setup.run() == 0
    assert setup.run() == 0  # the second snapshot meets the first run's files
    run = setup.saved("run.json")
    listed = setup.git("ls-tree", "-r", "--name-only", run["snapshot"]).split()
    assert "src/orders/sum.ts" in listed and not any(".toki-home" in f for f in listed)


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
    assert "toki check: none" in out and RULES not in out  # ADR-0042 d3: no finding, no rules
    assert setup.saved("answers.json") == {"findings": []}


def test_every_finding_is_printed_with_no_judge(
    setup: Setup, capsys: pytest.CaptureFixture[str]
) -> None:
    """A1, ADR-0035: the pipeline has no judge to make, and every finding saved is printed,
    with no verdict."""
    assert not hasattr(pipeline, "make_judge")
    setup.fx.write("src/orders/sum.ts", COPY)
    setup.run()
    out = capsys.readouterr().out
    findings = setup.saved("findings.json")["findings"]
    assert findings and all("verdict" not in f for f in findings)
    assert all(f["finding_id"] in out for f in findings)
    assert "reasoning:" not in out and "proposed:" not in out


def test_json_carries_no_decision_rules(setup: Setup, capsys: pytest.CaptureFixture[str]) -> None:
    """ADR-0042 d3: the rules are for the text a session reads; `--json` is facts only."""
    setup.fx.write("src/orders/sum.ts", COPY)
    setup.run("--json")
    document = json.loads(capsys.readouterr().out)
    assert document["findings"] and RULES not in json.dumps(document)


def _printed(**fields: Any) -> list[str]:
    """The lines printed for one cosine finding, with `fields` set on it."""
    unit = {"file": "src/a.ts", "lines": [1, 9], "symbol": "f"}
    finding = {
        "finding_id": "f-1",
        "kind": "cosine",
        "new_unit": unit,
        "match_unit": unit,
        "matched_ranges": [],
        "scores": {"embedding_cosine": 0.9, "alignment": None},
        "embedding_model": "m",
        "proof": None,
        **fields,
    }
    return cli._findings([finding], "").splitlines()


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
    shown = _printed(proof=None if proof is None else proof.to_dict())
    proof_lines = [line for line in shown if "proof:" in line]
    assert proof_lines == expected


@pytest.mark.parametrize(
    ("base", "suffix"),
    [
        ({"file": "src/a.ts", "lines": [1, 9]}, ""),  # the same place there
        ({"file": "src/a.ts", "lines": [43, 60]}, " (base 43-60)"),
        ({"file": "src/b.ts", "lines": [1, 9]}, " (base src/b.ts:1-9)"),
        (None, " (all lines new)"),
        ({"file": "src/a.ts", "lines": [1, 9], "symbol": "f"}, ""),
        ({"file": "src/a.ts", "lines": [1, 9], "symbol": "g"}, " (base 1-9 g)"),  # other code
        ({"file": "src/a.ts", "lines": [43, 60], "symbol": None}, " (base 43-60)"),
    ],
)
def test_prints_where_each_side_is_in_the_base(base: dict[str, Any] | None, suffix: str) -> None:
    assert _printed(new_base=base, match_base=base)[-2:] == [
        f"  new:   src/a.ts:1-9 f{suffix}",
        f"  match: src/a.ts:1-9 f{suffix}",
    ]


def test_prints_no_base_place_for_a_finding_saved_without_one() -> None:
    assert _printed()[-2:] == ["  new:   src/a.ts:1-9 f", "  match: src/a.ts:1-9 f"]


def _member(file: str, module: str) -> Member:
    return Member(UnitRef(file, "f", LineRange(1, 9), Level.FUNCTION), module, in_diff=False)


@pytest.mark.parametrize(
    ("company", "expected"),
    [
        (None, []),
        (Company(CompanyBasis.HITS, ()), []),
        # a proven pair's company holds its match: alone, it says nothing the pair does not
        (Company(CompanyBasis.RUN, (_member("src/a.ts", "a"),), run=mr((3, 6), (10, 13))), []),
        (
            Company(
                CompanyBasis.RUN,
                (_member("src/a.ts", "a"), _member("src/a.ts", "a"), _member("src/b.ts", "b")),
                run=mr((3, 6), (10, 13)),
            ),
            [
                "  company: the match and 2 other functions share the run at new lines 3-6,"
                " 3 functions in 2 files and 2 modules"
            ],
        ),
        (
            Company(CompanyBasis.HITS, (_member("src/a.ts", "a"),), at_least=True),
            ["  company: at least 1 other unit near the new one, in 1 file and 1 module"],
        ),
    ],
)
def test_prints_a_findings_company(company: Company | None, expected: list[str]) -> None:
    """The abstractions design, stage 1: a company with nothing beyond the pair prints
    nothing."""
    shown = _printed(company=None if company is None else company.to_dict())
    lines = [line for line in shown if "company:" in line]
    assert lines == expected


def test_says_when_the_check_fails_open(
    setup: Setup, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    def broken(root: Path) -> None:
        raise AdapterError("git", "logged out")

    monkeypatch.setattr(pipeline, "make_repo", broken)
    assert setup.run() == 0
    out = capsys.readouterr().out
    run = setup.saved("run.json")
    assert run["status"] == "failed_open" and "logged out" in run["failure"]["message"]
    assert out.startswith("toki check: failed while starting up, so your work was not checked\n")
    assert "\n  logged out\n" in out and "none" not in out
    assert "rebuild it with" not in out and RULES not in out


def test_a_reused_build_with_its_files_gone_says_how_to_rebuild(
    setup: Setup, capsys: pytest.CaptureFixture[str]
) -> None:
    setup.fx.write("src/orders/sum.ts", COPY)
    assert setup.run() == 0
    shutil.rmtree(next(setup.home.glob("repo-*/data/index")))
    capsys.readouterr()
    assert setup.run() == 0
    out = capsys.readouterr().out
    assert out.startswith("toki check: failed while loading the index of the commit your work")
    rebuild = (
        f"toki index -C {setup.fx.root} --rev {setup.base} --rebuild --config {setup.config}"
        f" --home {setup.home}"
    )
    assert f"rebuild it with {rebuild}\n" in out
    assert cli.main(shlex.split(rebuild)[1:]) == 0  # the command runs as printed
    capsys.readouterr()
    assert setup.run() == 0
    assert setup.saved("run.json")["status"] == "ok"


def test_says_when_the_index_fails_and_unlocks(
    setup: Setup, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    def broken(*args: object, **kwargs: object) -> None:
        raise RuntimeError("no model")

    with monkeypatch.context() as m:
        m.setattr(pipeline, "build_index", broken)
        assert setup.run() == 0
    out = capsys.readouterr().out
    assert out.startswith("toki check: failed while finding or making the index")
    assert "a bug in toki stopped it (RuntimeError: no model); please report it" in out
    assert setup.saved("run.json")["status"] == "failed_open"
    assert setup.saved("findings.json")["status"] == "failed_open"
    with next(setup.home.glob("*/data/lock")).open("w") as f:
        fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)  # raises if still held


def test_a_bad_config_or_main_branch_fails_open(
    setup: Setup, capsys: pytest.CaptureFixture[str]
) -> None:
    assert setup.run("--main", "nope") == 0
    out = capsys.readouterr().out
    assert out.splitlines() == [
        "toki check: failed while reading the repository, so your work was not checked",
        "  no main branch 'nope', locally or on origin; name a branch that exists with --main,"
        " or save it as `main` under [repository] in .toki/config.toml",
        "  The check only reports, so carry on with your work.",
    ]
    assert setup.runs() == []
    setup.config.write_text("nonsense = 1\n")
    assert setup.run() == 0
    out = capsys.readouterr().out
    assert out.startswith("toki check: failed while reading the config") and "nonsense" in out
    assert (
        "(answers.json, run.json, snapshot.patch)" in out
    )  # nothing was checked, so no findings.json
    run = setup.saved("run.json")
    assert (run["status"], run["config_version"]) == ("failed_open", None)


def test_a_base_with_nothing_to_index_is_not_checked(
    setup: Setup, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    docs = GitFixture(tmp_path / "docs")
    docs.write("README.md", "No code here.\n")
    base = docs.commit("docs")
    docs.write("src/orders/sum.ts", COPY)
    assert setup.run(repo=docs.root) == 0
    out = capsys.readouterr().out
    assert out.startswith(
        f"toki check: not checked: the commit your work is compared with, {base[:12]}, has no"
        " function large enough to index in a file toki reads"
    )
    assert "nothing to compare your work with" in out
    assert "failed" not in out and "(answers.json, findings.json, run.json, snapshot.patch)" in out
    assert RULES not in out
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
    assert setup.run(repo=lib.root) == 0
    said = [line for line in capsys.readouterr().out.splitlines() if "source_roots" in line]
    assert len(said) == 1
    assert said[0].startswith("toki check: warning: no file is under a source_roots folder (src)")
    run = json.loads((next(setup.home.glob("lib-*/runs/*")) / "run.json").read_text())
    assert run["status"] == "ok" and run["warnings"] == [said[0].split("warning: ", 1)[1]]


def test_a_source_root_at_any_depth_or_a_config_naming_none_gets_no_warning(
    setup: Setup, capsys: pytest.CaptureFixture[str]
) -> None:
    config = read_config(str(setup.config)).config
    assert commands._source_warnings(config, ["packages/api/src/a.ts", "README.md"]) == []
    assert len(commands._source_warnings(config, ["src", "lib/a.ts"])) == 1
    no_roots = dataclasses.replace(config, source_roots=())
    assert commands._source_warnings(no_roots, ["lib/a.ts"]) == []
    # A4: files under the roots, but none that toki parses and exclude_globs keeps: only the
    # modules are wrong when one elsewhere is, as the index holds it; else nothing is indexed.
    (said,) = commands._source_warnings(config, ["src/a.md", "lib/a.py", "lib/b.ts"])
    assert said.startswith("no file under a source_roots folder (src) is one toki reads")
    assert "module" in said and "nothing to compare" not in said
    for named, paths in ((config, ["src/a.md"]), (no_roots, ["a.md"])):
        said = commands._source_warnings(named, paths)
        assert len(said) == 1
        assert said[0].startswith("no file in the work checked is one toki reads")
    # A file toki parses that a glob drops: the warning names the glob, and whether code
    # outside the roots is left to compare with.
    (said,) = commands._source_warnings(config, ["src/a.md", "src/a.test.ts"])
    assert said.startswith(
        "exclude_globs drops every file in the work checked that toki reads, by"
        " **/*.test.* (1 file), so a check has nothing to compare your work with"
    )
    (said,) = commands._source_warnings(config, ["src/a.test.ts", "src/b.spec.ts", "lib/b.ts"])
    assert "by **/*.test.* (1 file), **/*.spec.* (1 file), so a check compares your" in said
    # The roots may hold only tests while the code is elsewhere: the source_roots advice stays.
    assert "if your code is outside them, a file's module" in said and "source_roots, in" in said
    (said,) = commands._source_warnings(no_roots, ["a.test.ts"])
    assert said.startswith("exclude_globs drops every file in the work checked that toki")
    # Nothing under the roots, and a glob drops every file toki parses outside them.
    (said,) = commands._source_warnings(config, ["lib/a.test.ts"])
    assert said.startswith(
        "exclude_globs drops every file in the work checked that toki reads, by **/*.test.*"
    )
    setup.run()
    assert "warning" not in capsys.readouterr().out
    assert setup.saved("run.json")["warnings"] == []


def test_a_repository_config_is_recorded_and_history_groups_runs_by_its_overrides(
    setup: Setup, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """A6 and ADR-0039 d6: found without --config, its overrides saved with the run, and the
    runs under other overrides named, not counted. t1 stands in for the shipped v2."""
    t1 = files.load_config(setup.config)
    monkeypatch.setattr(files, "load_shipped_config", lambda name: t1)
    setup.fx.write(".toki/config.toml", 'extends = "v2"\nsource_roots = ["src", "lib"]\n')
    setup.fx.write("src/orders/sum.ts", COPY)
    where = ["-C", str(setup.fx.root), "--home", str(setup.home)]
    assert cli.main(["check", *where]) == 0
    assert "  cosine " in capsys.readouterr().out
    overrides = {"source_roots": ["src", "lib"]}
    run, document = setup.saved("run.json"), setup.saved("findings.json")
    assert run["config"] == str(setup.fx.root / ".toki" / "config.toml")
    assert (run["config_version"], run["config_overrides"]) == ("t1", overrides)
    assert document["config_overrides"] == overrides
    assert setup.run() == 0  # --config t1.toml: the same version, no overrides
    assert setup.saved("run.json")["config_overrides"] == {}
    capsys.readouterr()
    assert cli.main(["history", *where]) == 0
    out = capsys.readouterr().out.splitlines()
    assert out[0].startswith('toki history: config t1 with source_roots = ["src", "lib"],')
    assert any(line.startswith("  other configs, not counted: t1 (1 run); ") for line in out)
    assert setup.history() == 0
    out = capsys.readouterr().out.splitlines()
    assert out[0].startswith("toki history: config t1,")
    assert 't1 with source_roots = ["src", "lib"] (1 run)' in out[-1]


def test_a_clone_with_only_origin_main_uses_it(setup: Setup, tmp_path: Path) -> None:
    clone = setup.fx.clone(tmp_path / "clone")
    clone._git("switch", "-q", "-c", "work")
    clone._git("branch", "-q", "-D", "main")
    clone.write("src/orders/sum.ts", COPY)
    assert setup.run(repo=clone.root) == 0
    run_dir = next(setup.home.glob("clone-*/runs/*"))
    run = json.loads((run_dir / "run.json").read_text())
    assert (run["status"], run["base"]) == ("ok", setup.base)
    assert run["main_ref"] == "refs/remotes/origin/main"


def test_the_local_main_branch_comes_first(setup: Setup) -> None:
    setup.run()
    assert setup.saved("run.json")["main_ref"] == "refs/heads/main"


def test_a_local_main_branch_left_behind_gives_way_to_origins(setup: Setup, tmp_path: Path) -> None:
    """The base is the nearer ancestor of HEAD: origin's main after a fetch the local main
    did not follow, the local main when it is ahead."""
    clone = setup.fx.clone(tmp_path / "clone")
    setup.fx.write("src/later.ts", "export const x = 1;\n")
    moved = setup.fx.commit("main moved on")
    clone._git("fetch", "-q")
    clone._git("switch", "-q", "-c", "work", "origin/main")
    assert setup.run(repo=clone.root) == 0
    run = setup.saved("run.json")  # only the clone has runs
    assert (run["main_ref"], run["base"]) == ("refs/remotes/origin/main", moved)
    clone._git("switch", "-q", "main")
    clone._git("merge", "-q", "--ff-only", "origin/main")
    clone.commit("local only")
    assert setup.run(repo=clone.root) == 0
    assert setup.saved("run.json")["main_ref"] == "refs/heads/main"


def test_the_main_branch_is_the_one_origin_head_points_at(setup: Setup, tmp_path: Path) -> None:
    """A5: a clone's `origin/HEAD` names its main branch, before a local `main`."""
    setup.git("branch", "-q", "-m", "main", "trunk")
    clone = setup.fx.clone(tmp_path / "clone")
    clone._git("switch", "-q", "-c", "main")
    clone.commit("x")
    assert setup.run(repo=clone.root) == 0
    run = json.loads((next(setup.home.glob("clone-*/runs/*")) / "run.json").read_text())
    assert (run["status"], run["main_ref"]) == ("ok", "refs/heads/trunk")


def test_without_origin_head_the_main_branch_is_main_else_master(setup: Setup) -> None:
    """A5: no remote, so `main`, else `master`; `--main` overrides both."""
    setup.git("branch", "-q", "-m", "main", "master")
    assert setup.run() == 0
    assert setup.saved("run.json")["main_ref"] == "refs/heads/master"
    setup.git("branch", "-q", "main")
    assert setup.run() == 0
    assert setup.saved("run.json")["main_ref"] == "refs/heads/main"
    assert setup.run("--main", "master") == 0
    assert setup.saved("run.json")["main_ref"] == "refs/heads/master"


def test_no_main_branch_found_names_main_and_fails_open(
    setup: Setup, capsys: pytest.CaptureFixture[str]
) -> None:
    """A5: the message names `--main`; nothing was checked, and no run saved."""
    setup.git("branch", "-q", "-m", "main", "dev")
    assert setup.run() == 0
    assert capsys.readouterr().out.splitlines() == [
        "toki check: failed while reading the repository, so your work was not checked",
        "  no main branch found: origin/HEAD names none, and there is no main or master branch,"
        " locally or on origin; name this repository's main branch with --main, or save it as"
        " `main` under [repository] in .toki/config.toml",
        "  The check only reports, so carry on with your work.",
    ]
    assert setup.runs() == []


@pytest.mark.parametrize("value", ["nan", "inf", "-1", "soon"])
def test_a_bad_wait_is_a_bad_command_line(setup: Setup, value: str) -> None:
    assert setup.run("--wait", value) == 2


def test_a_run_held_up_too_long_fails_open(
    setup: Setup, capsys: pytest.CaptureFixture[str], fast_poll: None
) -> None:
    assert setup.run() == 0  # creates the repository's directory and lock
    capsys.readouterr()
    with next(setup.home.glob("*/data/lock")).open("w") as f:
        fcntl.flock(f, fcntl.LOCK_EX)
        assert setup.run("--wait", "0.3") == 0
    out, err = capsys.readouterr()
    assert err == "toki check: waiting for another run on this index\n"  # said as it waited
    assert out.startswith("toki check: failed while waiting for another toki run")
    assert "wait longer with --wait SECONDS" in out
    assert setup.saved("run.json")["failure"]["stage"] == "lock"


def test_runs_in_the_same_microsecond_get_their_own_directory(
    setup: Setup, monkeypatch: pytest.MonkeyPatch
) -> None:
    frozen = datetime(2026, 11, 27, tzinfo=UTC)

    class Clock:
        @staticmethod
        def now(tz: object = None) -> datetime:
            return frozen

    monkeypatch.setattr(commands, "datetime", Clock)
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
        "from fakes import FakeEmbedder, FakeParser\n"
        "from toki import cli, pipeline\n"
        "pipeline.make_parser = FakeParser\n"
        "pipeline.make_embedder = lambda c, **_: FakeEmbedder()\n"
        "pipeline.embedder_identity = lambda c: FakeEmbedder().identity\n"
        "cli.main(['check', *sys.argv[1:]])\n"
    )
    args = ["-C", str(setup.fx.root), "--home", str(setup.home), "--config", str(setup.config)]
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
    if not all("  cosine " in out for out, _ in results):
        # Spelled out, as pytest would cut the middle.
        pytest.fail("\n---\n".join(f"stdout:\n{out}\nstderr:\n{err}" for out, err in results))
    statuses = [json.loads((r / "run.json").read_text())["status"] for r in setup.runs()]
    assert statuses == ["ok", "ok"]


def test_saves_the_run_with_room_for_answers(setup: Setup) -> None:
    setup.fx.write("src/orders/sum.ts", COPY)
    setup.run()
    run = setup.saved("run.json")
    assert run["base"] == run["head_commit"] == setup.base and run["snapshot"] != setup.base
    assert run["head"] == run["snapshot"] and run["main_ref"] == "refs/heads/main"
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


def test_a_hooks_git_variables_do_not_redirect_it(
    setup: Setup, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    other = GitFixture(tmp_path / "other")
    other.write("x.ts", "export const x = 1;\n")
    other.commit("other")
    monkeypatch.setenv("GIT_DIR", str(other.root / ".git"))
    monkeypatch.setenv("GIT_INDEX_FILE", str(other.root / ".git" / "index"))
    assert home._git(setup.fx.root, "rev-parse", "HEAD") == setup.base


def test_a_base_already_indexed_is_reused_not_rebuilt(
    setup: Setup, counted_builds: CountedBuilds
) -> None:
    """ADR-0040: each run reuses the base's build, so the base is built once."""
    setup.fx.write("src/orders/sum.ts", COPY)
    assert setup.run() == 0
    assert setup.run() == 0
    assert len(counted_builds.commits) == 1 and len(setup.runs()) == 2
    assert all(json.loads((r / "run.json").read_text())["status"] == "ok" for r in setup.runs())


def test_keeps_what_a_successful_build_warns(
    setup: Setup, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    def broken(*args: object) -> None:
        raise AdapterError("sqlite", "database is locked")

    monkeypatch.setattr(SqliteStore, "remove_builds", broken)
    setup.run()
    warning = (
        "indexed, but old indexes were not deleted (database is locked); they only take disk"
        " space, and the next new index tries again"
    )
    assert f"toki check: warning: {warning}" in capsys.readouterr().out
    assert setup.saved("run.json")["status"] == "ok"
    assert setup.saved("run.json")["warnings"] == [warning]


def test_commits_checks_one_commit_against_another(
    setup: Setup, capsys: pytest.CaptureFixture[str]
) -> None:
    setup.fx.write("src/orders/sum.ts", COPY)
    head = setup.fx.commit("copy")
    setup.fx.write("src/later.ts", "export const x = 1;\n")  # uncommitted: not checked
    assert setup.run("--commits", f"{setup.base[:10]}..HEAD") == 0
    assert "  cosine " in capsys.readouterr().out
    run = setup.saved("run.json")
    assert (run["base"], run["head"], run["snapshot"], run["main_ref"]) == (
        setup.base,
        head,
        None,
        None,
    )
    patch = (setup.runs()[-1] / "snapshot.patch").read_text()
    assert "src/orders/sum.ts" in patch and "later.ts" not in patch


def test_commits_naming_no_commit_fails_open(
    setup: Setup, capsys: pytest.CaptureFixture[str]
) -> None:
    assert setup.run("--commits", "main..nosuch") == 0
    out = capsys.readouterr().out
    assert out.startswith("toki check: failed while reading the repository")
    assert "no commit named 'nosuch' in this repository" in out
    assert setup.runs() == []


@pytest.mark.parametrize("value", ["main", "..HEAD", "main..", "main...HEAD"])
def test_commits_not_written_as_a_range_is_a_bad_command_line(setup: Setup, value: str) -> None:
    assert setup.run("--commits", value) == 2


def test_main_with_commits_is_a_bad_command_line(
    setup: Setup, capsys: pytest.CaptureFixture[str]
) -> None:
    """--commits A..B checks B against A, so a --main would be ignored: it is refused."""
    assert setup.run("--commits", "main..HEAD", "--main", "main", "--json") == 2
    out, err = capsys.readouterr()
    message = (
        "toki check: --commits A..B compares B with A, not with the main branch; leave out"
        " --main, or --commits"
    )
    assert json.loads(out) == {"status": "bad_command_line", "error": message}
    assert err == message + "\n" and setup.runs() == []


def test_a_run_that_cannot_be_saved_leaves_no_folder(
    setup: Setup, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    def no_space(*args: object) -> None:
        raise OSError(28, "No space left on device")

    monkeypatch.setattr(home, "save_patch", no_space)
    assert setup.run() == 0
    out = capsys.readouterr().out
    assert "  a file or folder cannot be used: no space left on device; free some space" in out
    assert setup.runs() == []


def test_a_check_of_two_commits_records_no_branch(setup: Setup) -> None:
    assert setup.run("--commits", "main..main") == 0
    assert setup.saved("run.json")["branch"] is None


def test_review_is_an_unknown_command(setup: Setup, capsys: pytest.CaptureFixture[str]) -> None:
    """The hidden `review` is removed (ADR-0039, decision 1): a bad command line, exit 2."""
    assert cli.main(["review"]) == 2
    out, err = capsys.readouterr()
    assert out == "" and "invalid choice: 'review'" in err
    assert setup.runs() == []


def test_git_paths_do_not_need_git_2_31(
    setup: Setup, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Git before 2.31 echoes `--path-format=absolute` back, so it is never passed."""
    real, copied = home._git, []

    def old_git(root: Path, *args: str, **kwargs: Any) -> str:
        return (
            "--path-format=absolute"
            if "--path-format=absolute" in args
            else real(root, *args, **kwargs)
        )

    def copy2(source: Path, target: Path) -> None:
        copied.append(source)

    monkeypatch.setattr(home, "_git", old_git)
    monkeypatch.setattr(home.shutil, "copy2", copy2)
    tree = tmp_path / "tree"
    setup.git("worktree", "add", "-q", "-b", "side", str(tree))
    common = os.fsencode(setup.fx.root / ".git")
    assert home.repo_key(setup.fx.root) == f"repo-{hashlib.sha256(common).hexdigest()[:8]}"
    assert home.repo_key(tree) == home.repo_key(setup.fx.root)
    home.snapshot(setup.fx.root)
    home.snapshot(tree)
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
    assert home.repo_key(tree) == home.repo_key(setup.fx.root)


def test_worktrees_share_a_directory_and_namesakes_do_not(setup: Setup, tmp_path: Path) -> None:
    tree = tmp_path / "tree"
    setup.git("worktree", "add", "-q", "-b", "side", str(tree))
    other = GitFixture(tmp_path / "elsewhere" / "repo")
    assert home.repo_key(tree) == home.repo_key(setup.fx.root)
    assert home.repo_key(other.root) != home.repo_key(setup.fx.root)


def test_history_counts_a_real_runs_recorded_answer_and_checks_nothing(
    setup: Setup,
    capsys: pytest.CaptureFixture[str],
) -> None:
    setup.fx.write("src/orders/sum.ts", COPY)
    setup.run()
    out = capsys.readouterr().out
    # ADR-0042 d3: the text ends with the decision rules, after the line naming the saved run.
    assert out.endswith("\n\n" + files.decision_rules_text())
    assert out.index("\nRun saved in ") < out.index(RULES)
    finding = setup.saved("answers.json")["findings"][0]["finding_id"]
    where = ["-C", str(setup.fx.root), "--home", str(setup.home)]
    assert cli.main(["answer", *where, finding[:8], "right"]) == 0  # A11
    assert capsys.readouterr().out.startswith(
        f"toki answer: recorded the user's answer to {finding}"
    )

    assert setup.history() == 0
    out = capsys.readouterr().out
    assert out.startswith("toki history: config t1, ")
    assert "branches: 1 " in out and "findings shown: 1 " in out
    assert "answered by a person: 1, real copies: 1" in out and "not yet answered" not in out
    assert len(setup.runs()) == 1  # the history saved no run


def test_history_refuses_a_config_with_no_version(
    setup: Setup,
    capsys: pytest.CaptureFixture[str],
) -> None:
    setup.config.write_text("")
    assert setup.history() == 2
    assert capsys.readouterr().err.startswith("toki history: bad config: ")


def test_history_says_why_a_config_cannot_be_read(
    setup: Setup, capsys: pytest.CaptureFixture[str]
) -> None:
    where = ["-C", str(setup.fx.root), "--home", str(setup.home)]
    assert cli.main(["history", *where, "--config", "nosuch"]) == 2
    err = capsys.readouterr().err
    assert "no shipped config named 'nosuch'" in err and "give its path" in err


def test_history_outside_a_repository_is_a_bad_command_line(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    (tmp_path / "plain").mkdir()
    assert cli.main(["history", "-C", str(tmp_path / "plain"), "--home", str(tmp_path)]) == 2
    assert capsys.readouterr().err == (
        f"toki history: {tmp_path / 'plain'} is not in a git repository: run toki inside a"
        " repository, or name one with -C PATH\n"
    )


def test_history_that_cannot_read_its_runs_fails_in_one_line(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    def unreadable(*_: object, **__: object) -> str:
        raise PermissionError(13, "Permission denied", "runs")

    monkeypatch.setattr(commands, "history", unreadable)
    assert cli.main(["history", "-C", str(tmp_path), "--home", str(tmp_path)]) == 1
    assert capsys.readouterr().err == (
        "toki history: cannot use runs: permission denied; check that you can read and write"
        " it, then run it again\n"
    )


def test_check_defaults_to_the_shipped_name_and_reads_no_home_at_start() -> None:
    args = cli._parse(["check"])
    assert (args.config, args.home, args.repo, args.commits) == (None, None, Path("."), None)
    # No command needs a home directory to start (`Path.home()` raises with no HOME and no
    # passwd entry): the default is read when a check runs, never at import.
    code = (
        "import pathlib\n"
        "def no_home(): raise RuntimeError('Could not determine home directory.')\n"
        "pathlib.Path.home = staticmethod(no_home)\n"
        "import toki.cli\n"
    )
    subprocess.run([sys.executable, "-c", code], check=True)


def test_config_takes_a_shipped_name(setup: Setup, capsys: pytest.CaptureFixture[str]) -> None:
    where = ["-C", str(setup.fx.root), "--home", str(setup.home)]
    assert cli.main(["history", *where, "--config", "v1"]) == 0
    assert "toki history: config v1, " in capsys.readouterr().out
    assert cli.main(["history", *where]) == 0  # the default
    assert "toki history: config v6, " in capsys.readouterr().out


def test_config_keeps_a_file_whose_path_shortens_to_a_shipped_name(
    setup: Setup, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(setup.home.parent)
    Path("v2").write_text('version = "mine"\n', encoding="utf-8")
    where = ["-C", str(setup.fx.root), "--home", str(setup.home)]
    assert cli.main(["history", *where, "--config", "./v2"]) == 0
    assert "toki history: config mine, " in capsys.readouterr().out


def test_a_config_that_is_not_text_fails_open_and_the_run_is_still_saved(
    setup: Setup, capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    bad = tmp_path / "bad.toml"
    bad.write_bytes(b"\xff\xfe")
    assert setup.run("--config", str(bad)) == 0
    assert capsys.readouterr().out.startswith("toki check: failed while reading the config")
    assert cli.main(["history", "-C", str(setup.fx.root), "--home", str(setup.home)]) == 0
    out = capsys.readouterr().out
    assert "not counted: 1 run whose config could not be read" in out and "skipped" not in out
    assert "other configs" not in out  # nothing to name with --config
