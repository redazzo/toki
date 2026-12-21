"""`toki answer` (A11): an answer written into the run that last showed the finding, and
counted by `toki history`. Runs are written by hand, as in `test_history.py`."""

import json
import multiprocessing
import sys
from pathlib import Path
from typing import Any

import pytest
from fixtures import GitFixture
from test_history import save

from toki import cli, commands
from toki.adapters import home


class Runs:
    def __init__(self, tmp: Path) -> None:
        self.fx = GitFixture(tmp / "repo")
        self.fx.write("a.ts", "export const a = 1;\n")
        self.fx.commit("first")
        self.home = tmp / "home"
        _, own = home.repo_home_for(self.fx.root, self.home)
        self.dir = own / "runs"

    def answer(self, *args: str) -> int:
        return cli.main(["answer", "-C", str(self.fx.root), "--home", str(self.home), *args])

    def entry(self, run: str, finding: str) -> dict[str, Any]:
        document = json.loads((self.dir / run / "answers.json").read_text())
        return next(e for e in document["findings"] if e["finding_id"] == finding)


@pytest.fixture
def runs(tmp_path: Path) -> Runs:
    return Runs(tmp_path)


def test_records_the_users_answer_in_the_latest_run_that_showed_it(
    runs: Runs, capsys: pytest.CaptureFixture[str]
) -> None:
    save(runs.dir, "1", {"f-aaaa": {}})
    save(runs.dir, "2", {"f-aaaa": {}, "f-bbbb": {}})
    save(runs.dir, "3", {"f-bbbb": {}})  # the latest run did not show it

    assert runs.answer("f-aaaa", "right", "--changed", "--note", "same rule") == 0
    out = capsys.readouterr().out
    assert out.splitlines() == [
        "toki answer: recorded the user's answer to f-aaaa",
        "  a real copy: yes",
        "  led to an approved change: yes",
        "  planted as a test: not answered",
        "  decision: not answered",
        "  note: same rule",
        f"Saved in {runs.dir / '2' / 'answers.json'}; `toki history` counts it under config v2",
    ]
    assert runs.entry("2", "f-aaaa")["user"]["right"] is True
    assert runs.entry("1", "f-aaaa")["user"]["right"] is None
    assert runs.entry("2", "f-aaaa")["llm"] == {"decision": None, "evidence": None}

    counted = commands.tally(runs.dir, ("v2", None))
    assert (counted.answered, counted.copies, counted.led_to_change) == (1, 1, 1)


def test_a_later_answer_keeps_the_fields_it_does_not_give(runs: Runs) -> None:
    save(runs.dir, "1", {"f-aaaa": {}})
    assert runs.answer("f-aaaa", "right", "--note", "same rule", "--decision", "extract") == 0
    assert runs.answer("f-aaaa", "wrong", "--no-change") == 0
    user = runs.entry("1", "f-aaaa")["user"]
    assert user == {
        "decision": "extract",
        "note": "same rule",
        "right": False,
        "led_to_change": False,
        "planted": None,
    }


def test_a_second_answer_says_what_it_changed(
    runs: Runs, capsys: pytest.CaptureFixture[str]
) -> None:
    """F40: an answer given again says which fields it changed, and what they held."""
    save(runs.dir, "1", {"f-aaaa": {}})
    assert runs.answer("f-aaaa", "right", "--note", "same rule") == 0
    capsys.readouterr()
    assert runs.answer("f-aaaa", "wrong", "--note", "same rule", "--changed") == 0
    assert capsys.readouterr().out.splitlines()[:6] == [
        "toki answer: recorded the user's answer to f-aaaa, changing what an earlier answer said",
        "  a real copy: no (was yes)",
        "  led to an approved change: yes",
        "  planted as a test: not answered",
        "  decision: not answered",
        "  note: same rule",
    ]


@pytest.mark.parametrize(
    ("version", "planted", "said"),
    [
        ("v1", False, "`toki history` counts it under config v1"),
        ("v2", True, "`toki history` leaves it out of its counts, as a copy planted as a test"),
        (None, False, "`toki history` cannot count it, as that run's config is not known"),
    ],
)
def test_the_answer_says_how_history_counts_it(
    runs: Runs,
    capsys: pytest.CaptureFixture[str],
    version: str | None,
    planted: bool,
    said: str,
) -> None:
    """F41: an answer goes to the run that showed the finding, under that run's config, which
    may not be the one `toki history` counts by default; the last line says which."""
    save(runs.dir, "1", {"f-aaaa": {}}, version=version)
    assert runs.answer("f-aaaa", "right", *(["--planted"] if planted else [])) == 0
    assert capsys.readouterr().out.splitlines()[-1].endswith(said)


def test_records_the_agents_answer_as_json(runs: Runs, capsys: pytest.CaptureFixture[str]) -> None:
    save(runs.dir, "1", {"f-aaaa": {}})
    evidence = "src/a.ts:3 checks the cart, src/b.ts:9 the order"
    code = runs.answer("f-aa", "--agent", "--decision", "keep", "--evidence", evidence, "--json")
    assert code == 0
    assert json.loads(capsys.readouterr().out) == {
        "status": "ok",
        "finding_id": "f-aaaa",
        "run_dir": str(runs.dir / "1"),
        "answers_file": str(runs.dir / "1" / "answers.json"),
        "who": "llm",
        "answer": {"decision": "keep", "evidence": evidence},
        "replaced": {},
        "counted_under": "v2",
    }
    assert runs.entry("1", "f-aaaa")["user"]["right"] is None


def test_run_names_the_run_to_answer_in(runs: Runs, capsys: pytest.CaptureFixture[str]) -> None:
    save(runs.dir, "1", {"f-aaaa": {}})
    save(runs.dir, "2", {"f-aaaa": {}})
    assert runs.answer("f-aaaa", "right", "--run", str(runs.dir / "1")) == 0
    assert runs.entry("1", "f-aaaa")["user"]["right"] is True
    assert runs.entry("2", "f-aaaa")["user"]["right"] is None

    capsys.readouterr()
    assert runs.answer("f-aaaa", "right", "--run", "9") == 1
    assert "no saved run '9'" in capsys.readouterr().err


def test_a_start_shared_by_two_findings_or_by_none_is_refused(
    runs: Runs, capsys: pytest.CaptureFixture[str]
) -> None:
    save(runs.dir, "1", {"f-aaaa": {}, "f-aabb": {}})
    assert runs.answer("f-aa", "right") == 1
    assert capsys.readouterr().err == (
        "toki answer: 'f-aa' starts the ids of 2 findings (f-aaaa, f-aabb); give more of the id\n"
    )
    assert runs.answer("f-cc", "right", "--json") == 1
    out, err = capsys.readouterr()
    assert "no saved run of this repository showed a finding 'f-cc'" in err
    assert json.loads(out) == {"status": "failed", "error": err.strip()}
    assert runs.answer("f-cc", "right", "--run", "1") == 1
    assert "that run showed no finding 'f-cc'" in capsys.readouterr().err
    assert runs.entry("1", "f-aaaa")["user"]["right"] is None


@pytest.mark.parametrize(
    ("args", "said"),
    [
        (
            ["right", "--agent", "--decision", "keep", "--evidence", "x"],
            "takes no copy or not-copy",
        ),
        (["--agent", "--decision", "keep"], "needs both --decision and --evidence"),
        (["--changed"], "say whether the finding is a real copy (copy or not-copy)"),
        (["right", "--evidence", "x"], "--evidence records the agent's answer: add --agent"),
    ],
)
def test_a_command_line_that_mixes_the_two_answers_is_refused(
    args: list[str], said: str, runs: Runs, capsys: pytest.CaptureFixture[str]
) -> None:
    save(runs.dir, "1", {"f-aaaa": {}})
    assert runs.answer("f-aaaa", *args) == 2
    err = capsys.readouterr().err
    assert said in err and err.endswith("`toki answer --help` shows both forms\n")
    assert runs.entry("1", "f-aaaa")["user"]["right"] is None


def test_a_bad_repository_config_does_not_stop_an_answer(runs: Runs) -> None:
    save(runs.dir, "1", {"f-aaaa": {}})
    runs.fx.write(".toki/config.toml", "nonsense = 1\n")
    assert runs.answer("f-aaaa", "right") == 0


def test_an_answers_file_history_cannot_read_is_not_written(
    runs: Runs, capsys: pytest.CaptureFixture[str]
) -> None:
    save(runs.dir, "1", {"f-aaaa": {}})
    save(runs.dir, "2", {"f-aaaa": {"right": "yes"}})  # history refuses a flag not a boolean
    damaged = (runs.dir / "2" / "answers.json").read_text()

    assert runs.answer("f-aaaa", "right", "--run", "2") == 1
    err = capsys.readouterr().err
    assert f"cannot read {runs.dir / '2' / 'answers.json'}" in err
    assert err.rstrip().endswith("or answer in another run with --run")
    assert (runs.dir / "2" / "answers.json").read_text() == damaged

    assert runs.answer("f-aaaa", "right") == 0  # the latest run history can read
    assert runs.entry("1", "f-aaaa")["user"]["right"] is True
    assert commands.tally(runs.dir, ("v2", None)).copies == 1


def test_answers_given_side_by_side_are_all_kept(runs: Runs) -> None:
    ids = [f"f-{c * 4}" for c in "abcdef"]
    save(runs.dir, "1", {i: {} for i in ids})
    fork = multiprocessing.get_context("fork")
    calls = [
        fork.Process(target=lambda i=i: sys.exit(runs.answer(i, "right", "--note", i))) for i in ids
    ]
    for call in calls:
        call.start()
    for call in calls:
        call.join(60)
    assert [call.exitcode for call in calls] == [0] * len(ids)
    assert [runs.entry("1", i)["user"]["note"] for i in ids] == ids


@pytest.mark.parametrize(
    ("word", "copy"), [("copy", True), ("not-copy", False), ("right", True), ("wrong", False)]
)
def test_the_answer_words_say_copy_or_not_and_the_old_words_are_still_taken(
    runs: Runs, capsys: pytest.CaptureFixture[str], word: str, copy: bool
) -> None:
    """`right` read as "the agent is right"; `copy` and `not-copy` cannot. Both pairs are
    stored as `right`, as before, so saved runs and `--json` do not change."""
    save(runs.dir, "1", {"f-aaaa": {}})
    assert runs.answer("f-aaaa", word) == 0
    assert runs.entry("1", "f-aaaa")["user"]["right"] is copy
    assert f"  a real copy: {'yes' if copy else 'no'}" in capsys.readouterr().out
