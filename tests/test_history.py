"""`toki history`'s `tally` and its text: counts over saved runs, written here by hand."""

import json
from pathlib import Path
from typing import Any

import pytest

from toki import cli, commands

Flags = dict[str, object]


def save(
    runs: Path,
    name: str,
    answers: dict[str, Flags] | None = None,
    *,
    version: str | None = "v2",
    status: str | None = "ok",
    branch: str = "feat/a",
    checked: int = 3,
) -> Path:
    """A saved run as `toki check` leaves it, less the files the history does not read."""
    run_dir = runs / name
    run_dir.mkdir(parents=True)
    run: dict[str, Any] = {"config_version": version, "branch": branch, "head_commit": "c0ffee"}
    if status is not None:
        run["status"] = status
    if status == "ok":
        findings = [{"finding_id": i, "verdict": "reuse_existing"} for i in answers or {}]
        findings.append({"finding_id": "f-not-shown", "verdict": "not_similar"})
        document = {"counts": {"units_checked": checked}, "findings": findings}
        (run_dir / "findings.json").write_text(json.dumps(document))
        room = commands._answers(commands._shown(findings))
        for answer in room["findings"]:
            answer["user"].update((answers or {})[answer["finding_id"]])
        (run_dir / "answers.json").write_text(json.dumps(room))
    (run_dir / "run.json").write_text(json.dumps(run))
    return run_dir


def rows(runs: Path) -> list[str]:
    """The tally's lines after its heading."""
    return [
        line.strip()
        for line in cli._history_text(commands.tally(runs, ("v2", None))).splitlines()[1:]
    ]


def unanswered(runs: Path) -> list[str]:
    """The findings no person answered: in `--json` only, since no one need answer (ADR-0044)."""
    listed = commands.tally(runs, ("v2", None)).to_dict()["not_yet_read"]
    assert isinstance(listed, list)
    return [f["finding_id"] for f in listed]


COUNT_ONE = "to count one, name it with --config, or a file that extends it and sets the same"
NOTHING_COUNTS = "nothing counts them, so fix each by hand or delete its folder"
NO_RUN = "run.json is missing, cannot be read or is not a JSON object"


def branches_row(branches: int, tests: int = 0) -> str:
    return (
        f"branches: {branches} (with a run that checked a function;"
        f" {tests} more showed only findings planted as tests, left out)"
    )


def test_counts_branches_and_only_runs_that_checked_a_function(tmp_path: Path) -> None:
    save(tmp_path, "1", branch="feat/a")
    save(tmp_path, "2", branch="feat/a")  # a second round on the same branch
    save(tmp_path, "3", branch="feat/b")
    save(tmp_path, "4", branch="feat/c", checked=0)
    save(tmp_path, "5", branch="feat/d", status="not_checked")
    save(tmp_path, "6", branch="feat/e", status="failed_open")
    save(tmp_path, "7", branch="feat/f", status=None)  # still running, or killed
    save(tmp_path, "8", branch="feat/g", version="v1")
    heading = cli._history_text(commands.tally(tmp_path, ("v2", None))).splitlines()[0]
    assert heading == f"toki history: config v2, saved runs in {tmp_path}"
    assert rows(tmp_path) == [
        "runs: 7 (1 failed, 1 unfinished, 2 with no function to check)",
        branches_row(2),
        "findings shown: 0 (0 more planted as tests, left out)",
        "answered by a person: 0, real copies: 0",
        "led to an approved change: 0",
        f"other configs, not counted: v1 (1 run); {COUNT_ONE}",
    ]


def test_runs_of_other_configs_are_named_not_counted(tmp_path: Path) -> None:
    save(tmp_path, "1", {"f-a": {"right": True}}, version="v1")
    save(tmp_path, "2", version="v1")
    save(tmp_path, "3", version="t1")
    save(tmp_path, "4", version=None, status="failed_open")  # its config could not be read
    save(tmp_path, "5")
    assert rows(tmp_path)[0].startswith("runs: 1 ")
    assert rows(tmp_path)[2] == "findings shown: 0 (0 more planted as tests, left out)"
    assert rows(tmp_path)[-2:] == [
        f"other configs, not counted: t1 (1 run); v1 (2 runs); {COUNT_ONE}",
        # the walk-through: --config cannot name a config that could not be read
        "not counted: 1 run whose config could not be read, which no config counts",
    ]


def test_a_run_that_recorded_a_judge_key_override_counts_under_its_config(tmp_path: Path) -> None:
    """ADR-0035, decision 11: a judge key is dropped from the config, so a run saved before
    with it among its overrides is grouped without it, and still counts."""
    run = save(tmp_path, "1", {"f-a": {"right": True}})
    data = json.loads((run / "run.json").read_text())
    data["config_overrides"] = {"judge_backend": "api", "source_roots": ["lib"]}
    (run / "run.json").write_text(json.dumps(data))
    result = commands.tally(tmp_path, ("v2", commands.overrides_id({"source_roots": ["lib"]})))
    assert result.to_dict()["other_configs"] == []


def test_a_detached_head_counts_as_a_branch_of_its_commit(tmp_path: Path) -> None:
    save(tmp_path, "1", branch="")
    save(tmp_path, "2", branch="")
    assert rows(tmp_path)[1].startswith("branches: 1 ")


def test_a_finding_counts_once_with_its_latest_answers(tmp_path: Path) -> None:
    save(tmp_path, "1", {"f-a": {"right": False}, "f-b": {"right": True}, "f-c": {}})
    save(tmp_path, "2", {"f-a": {"right": True, "led_to_change": True}, "f-b": {}})
    assert rows(tmp_path)[2:] == [
        "findings shown: 3 (0 more planted as tests, left out)",
        "answered by a person: 2, real copies: 2",
        "led to an approved change: 1",
    ]
    assert unanswered(tmp_path) == ["f-c"]


def test_a_change_counts_only_for_a_finding_marked_a_copy(tmp_path: Path) -> None:
    answers = {
        "f-a": {"led_to_change": True},  # nobody has said it is right
        "f-b": {"right": False, "led_to_change": True},
        "f-c": {"right": True, "led_to_change": True},
    }
    save(tmp_path, "1", answers)

    def marked(i: str) -> str:
        return (
            f"warning: {i} is marked as leading to an approved change but not as a real copy, so"
            f" it is not counted as leading to a change; if it is a real copy, record it with"
            f" `toki answer {i} copy --changed`"
        )

    assert rows(tmp_path)[3:] == [
        "answered by a person: 2, real copies: 1",
        "led to an approved change: 1",
        marked("f-a"),
        marked("f-b"),
    ]
    assert unanswered(tmp_path) == ["f-a"]


def test_a_planted_copy_is_left_out(tmp_path: Path) -> None:
    planted = {"right": True, "led_to_change": True, "planted": True}
    save(tmp_path, "1", {"f-a": planted, "f-b": {"right": False, "planted": False}})
    assert rows(tmp_path)[1:] == [
        branches_row(1),
        "findings shown: 1 (1 more planted as tests, left out)",
        "answered by a person: 1, real copies: 0",
        "led to an approved change: 0",
    ]


def test_a_branch_that_showed_only_planted_findings_is_left_out(tmp_path: Path) -> None:
    save(tmp_path, "1", {"f-a": {"planted": True}}, branch="test/plant")
    save(tmp_path, "2", {"f-a": {}}, branch="test/plant")  # the same copy, shown again
    save(tmp_path, "3", branch="feat/nothing-found")  # a real branch may show nothing
    assert rows(tmp_path)[1:3] == [
        branches_row(1, 1),
        "findings shown: 0 (1 more planted as tests, left out)",
    ]


def test_answers_saved_before_the_flags_existed_are_not_yet_answered(tmp_path: Path) -> None:
    run_dir = save(tmp_path, "1", {"f-a": {}})
    old = {"finding_id": "f-a", "llm": {}, "user": {"decision": None, "note": None}}
    (run_dir / "answers.json").write_text(json.dumps({"findings": [old]}))
    assert "answered by a person: 0, real copies: 0" in rows(tmp_path)
    assert unanswered(tmp_path) == ["f-a"]


@pytest.mark.parametrize(
    ("text", "why"),
    [
        (
            '{"findings": [{"finding_id": "f-a", "user": null}]}',
            "entry 1 of its findings has no finding_id or no user answer",
        ),
        (
            '{"findings": [{"finding_id": "f-a", "user": {"right": "yes"}}]}',  # not a boolean
            'f-a\'s right is "yes", not true, false or null',
        ),
        ("{", "no list of findings"),
        ("", "no list of findings"),
    ],
)
def test_answers_that_cannot_be_read_leave_their_findings_not_yet_answered(
    tmp_path: Path, text: str, why: str
) -> None:
    run_dir = save(tmp_path, "1", {"f-a": {"right": True}})
    (run_dir / "answers.json").write_text(text)
    assert rows(tmp_path)[2:] == [
        "findings shown: 1 (0 more planted as tests, left out)",
        "answered by a person: 0, real copies: 0",
        "led to an approved change: 0",
        f"warning: cannot read 1/answers.json ({why}), so its answers are not counted;"
        " fix it by hand, in the shape `toki check` wrote it",
    ]
    assert unanswered(tmp_path) == ["f-a"]


def test_the_findings_shown_come_from_the_findings_not_the_answers(tmp_path: Path) -> None:
    run_dir = save(tmp_path, "1", {"f-a": {"right": True}, "f-b": {"right": True}})
    answers = json.loads((run_dir / "answers.json").read_text())
    answers["findings"][0]["finding_id"] = "f-made-up"  # f-a's entry lost in an edit
    (run_dir / "answers.json").write_text(json.dumps(answers))
    assert rows(tmp_path)[2:] == [
        "findings shown: 2 (0 more planted as tests, left out)",
        "answered by a person: 1, real copies: 1",
        "led to an approved change: 0",
    ]
    assert unanswered(tmp_path) == ["f-a"]


NO_FINDINGS = "findings.json is missing or is not a findings document"
NO_STATUS = "run.json holds a status this toki does not know"


@pytest.mark.parametrize(
    ("name", "text", "why"),
    [
        ("findings.json", None, NO_FINDINGS),
        ("findings.json", '{"counts": null}', NO_FINDINGS),
        ("findings.json", '{"counts": {}, "findings": [7]}', NO_FINDINGS),
        (
            "run.json",
            '{"config_version": "v2", "status": "ok", "branch": []}',
            "run.json names no branch or commit",
        ),
        ("run.json", '{"config_version": "v2", "status": 7}', NO_STATUS),
        ("run.json", '{"config_version": "v2", "status": "unreadable"}', NO_STATUS),
        ("run.json", "{", NO_RUN),  # cut off mid-write
        ("run.json", None, NO_RUN),
    ],
)
def test_a_run_that_cannot_be_read_is_skipped_in_one_line_and_the_rest_still_count(
    tmp_path: Path, name: str, text: str | None, why: str
) -> None:
    save(tmp_path, "1", {"f-a": {"right": True}}, branch="feat/a")
    run_dir = save(tmp_path, "2", {"f-b": {"right": True}}, branch="feat/b")
    if text is None:
        (run_dir / name).unlink()
    else:
        (run_dir / name).write_text(text)
    report = rows(tmp_path)
    assert report[:3] == [
        "runs: 1 (0 failed, 0 unfinished, 0 with no function to check)",
        branches_row(1),
        "findings shown: 1 (0 more planted as tests, left out)",
    ]
    assert report[-1] == (
        f"skipped: 1 run that cannot be read (left by an older toki, or damaged), first 2: {why};"
        f" {NOTHING_COUNTS}"
    )


def test_unreadable_runs_take_one_line_whatever_their_number(tmp_path: Path) -> None:
    for name in ("1", "2", "3"):
        (tmp_path / name).mkdir()  # no run.json: left by something else
    save(tmp_path, "4")
    skipped = [line for line in rows(tmp_path) if line.startswith("skipped:")]
    assert skipped == [
        "skipped: 3 runs that cannot be read (left by an older toki, or damaged),"
        f" first 1: {NO_RUN}; {NOTHING_COUNTS}"
    ]


def test_no_runs_is_all_zeros(tmp_path: Path) -> None:
    assert rows(tmp_path / "none")[0].startswith("runs: 0 ")
