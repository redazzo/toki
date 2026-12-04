"""`scripts/review.py`'s `tally`: counts over saved runs, written here by hand."""

import json
from pathlib import Path
from typing import Any

import pytest

from scripts import review

Flags = dict[str, object]


def save(
    runs: Path,
    name: str,
    answers: dict[str, Flags] | None = None,
    *,
    version: str = "v2",
    status: str | None = "ok",
    branch: str = "feat/a",
    checked: int = 3,
) -> Path:
    """A saved run as `review.py` leaves it, less the files the tally does not read."""
    run_dir = runs / name
    run_dir.mkdir(parents=True)
    run: dict[str, Any] = {"config_version": version, "branch": branch, "head_commit": "c0ffee"}
    if status is not None:
        run["status"] = status
    if status == "ok":
        (run_dir / "findings.json").write_text(json.dumps({"counts": {"units_checked": checked}}))
        document = review._answers([{"finding_id": i} for i in answers or {}])
        for answer in document["findings"]:
            answer["user"].update((answers or {})[answer["finding_id"]])
        (run_dir / "answers.json").write_text(json.dumps(document))
    (run_dir / "run.json").write_text(json.dumps(run))
    return run_dir


def counts(report: str) -> list[str]:
    return [line.strip() for line in report.splitlines()[1:]]


def test_counts_sessions_by_branch_and_only_runs_that_checked_a_function(tmp_path: Path) -> None:
    save(tmp_path, "1", branch="feat/a")
    save(tmp_path, "2", branch="feat/a")  # a second round of the same session
    save(tmp_path, "3", branch="feat/b")
    save(tmp_path, "4", branch="feat/c", checked=0)
    save(tmp_path, "5", branch="feat/d", status="not_checked")
    save(tmp_path, "6", branch="feat/e", status="failed_open")
    save(tmp_path, "7", branch="feat/f", status=None)  # still running, or killed
    save(tmp_path, "8", branch="feat/g", version="v1")
    report = review.tally(tmp_path, "v2")
    assert report.splitlines()[0] == f"yotadiff review tally: config v2, {tmp_path}"
    assert counts(report)[:2] == [
        "runs: 7 (1 failed open, 1 unfinished, 2 with no function to check)",
        "sessions: 2 (branches with a run that checked a function)",
    ]


def test_a_detached_head_is_a_session_of_its_commit(tmp_path: Path) -> None:
    save(tmp_path, "1", branch="")
    save(tmp_path, "2", branch="")
    assert "sessions: 1 " in review.tally(tmp_path, "v2")


def test_a_finding_counts_once_with_its_latest_answers(tmp_path: Path) -> None:
    save(tmp_path, "1", {"f-a": {"right": False}, "f-b": {"right": True}, "f-c": {}})
    save(tmp_path, "2", {"f-a": {"right": True, "led_to_change": True}, "f-b": {}})
    assert counts(review.tally(tmp_path, "v2"))[2:] == [
        "findings shown: 3 (0 more planted, left out)",
        "read by a person: 2, right: 2",
        "led to an approved change: 1",
        "not yet read: f-c, last shown in 1",
    ]


def test_a_planted_copy_is_left_out(tmp_path: Path) -> None:
    planted = {"right": True, "led_to_change": True, "planted": True}
    save(tmp_path, "1", {"f-a": planted, "f-b": {"right": False, "planted": False}})
    assert counts(review.tally(tmp_path, "v2"))[2:] == [
        "findings shown: 1 (1 more planted, left out)",
        "read by a person: 1, right: 0",
        "led to an approved change: 0",
    ]


def test_answers_saved_before_the_flags_existed_are_not_yet_read(tmp_path: Path) -> None:
    run_dir = save(tmp_path, "1", {"f-a": {}})
    old = {"finding_id": "f-a", "llm": {}, "user": {"decision": None, "note": None}}
    (run_dir / "answers.json").write_text(json.dumps({"findings": [old]}))
    assert "not yet read: f-a, last shown in 1" in review.tally(tmp_path, "v2")


@pytest.mark.parametrize(
    "text",
    [
        '{"findings": [{"finding_id": "f-a", "user": null}]}',
        '{"findings": [{"finding_id": "f-a", "user": {"right": "yes"}}]}',  # not a boolean
        "{",
        "",
    ],
)
def test_answers_that_cannot_be_read_are_named_not_counted(tmp_path: Path, text: str) -> None:
    run_dir = save(tmp_path, "1", {"f-a": {"right": True}})
    (run_dir / "answers.json").write_text(text)
    assert counts(review.tally(tmp_path, "v2"))[1:] == [
        "sessions: 1 (branches with a run that checked a function)",
        "findings shown: 0 (0 more planted, left out)",
        "read by a person: 0, right: 0",
        "led to an approved change: 0",
        "warning: cannot read 1/answers.json: its answers are not counted",
    ]


def test_no_runs_is_all_zeros(tmp_path: Path) -> None:
    assert "runs: 0 " in review.tally(tmp_path / "none", "v2")
