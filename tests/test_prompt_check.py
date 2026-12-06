"""The judge-prompt check's pair sample, call log and summary (`experiments/prompt_check.py`)."""

import hashlib
import json
from pathlib import Path
from typing import Any

import pytest
from fakes import FakeJudge
from test_align import CLONE, _unit

from experiments import prompt_check
from experiments.judge_check import Row
from experiments.prompt_check import UsageLimitError
from experiments.runner import Case, Dataset, Region, sample
from experiments.target import REPO_ROOT
from toki.adapters.claude_judge import PROMPT_VERSION, system_prompt
from toki.model import (
    AdapterError,
    Confidence,
    Judgement,
    LineRange,
    MatchedRange,
    Pair,
    Scores,
    Verdict,
)


def test_p1_is_frozen_and_p2_keeps_everything_after_the_verdict_rules() -> None:
    p1, p2 = system_prompt("p1"), system_prompt("p2")
    digest = hashlib.sha256(p1.encode()).hexdigest()
    assert digest == "c91195d0a55a4e08a1ba9eb065a904e7b4f0fde8759322d2b7b4c3a4473607ad"
    assert p1[p1.index("Confidence:") :] == p2[p2.index("Confidence:") :]  # the range rules too
    assert p1 != p2


def test_p3_is_known_not_the_default_and_keeps_p1s_text_around_the_verdict_rules() -> None:
    p1, p3 = system_prompt("p1"), system_prompt("p3")
    assert PROMPT_VERSION != "p3"
    assert p1[: p1.index("- intentional:")] == p3[: p3.index("- intentional:")]
    assert p1[p1.index("Confidence:") :] == p3[p3.index("Confidence:") :]  # the range rules too
    assert p3 not in (p1, system_prompt("p2"))


def _case(case_id: str) -> Case:
    region = Region("src/a.ts", LineRange(1, 4))
    return Case(case_id, "", Region("src/b.ts", LineRange(100, 103)), region)


def _row(case: str, right: bool, cosine: float, first_line: int = 1) -> Row:
    pair = Pair(_unit("f", first_line, CLONE), _unit("g", 100, CLONE), Scores(cosine))
    return Row("partial-v1", case, right, cosine, None, None, pair)


def _dataset(n: int) -> Dataset:
    return Dataset("partial-v1", 1, "c", tuple(_case(f"c{i}") for i in range(n)))


def test_held_out_cases_are_those_the_sample_leaves_out() -> None:
    ds = _dataset(10)

    held = prompt_check.held_out_cases(ds, 3, seed=1)

    sampled = {c.id for c in sample(ds, 3, 1).cases}
    assert {c.id for c in held.cases} == {c.id for c in ds.cases} - sampled


def test_held_out_pairs_take_each_cases_best_right_pair_and_best_wrong_pair_over_the_cut() -> None:
    ds = _dataset(3)
    rows = [
        _row("c0", True, 0.9),
        _row("c0", True, 0.8),
        _row("c0", False, 0.7),
        _row("c0", False, 0.75),
        _row("c1", True, 0.95, first_line=3),  # its unit does not hold the planted lines 1-4
        _row("c1", True, 0.9),
        _row("c2", False, 0.6),  # under the cut
    ]

    picked = prompt_check.select_held_out(ds, rows, seed=1)

    assert picked == [("held_out_right", rows[0]), ("held_out_wrong", rows[3])]


def _summary_call(pair: str, prompt: str, verdict: str, n: int) -> dict[str, Any]:
    flagged = verdict in prompt_check.ACTIONABLE
    return {
        "pair": pair, "n": n, "prompt": prompt, "verdict": verdict,
        "usable": flagged, "ranges": [[1, 2, 1, 2]] if flagged else [],
    }  # fmt: skip


def test_summarise_counts_calls_majorities_and_applies_the_rule() -> None:
    pairs = [
        {"id": "r", "stratum": "held_out_right"},
        {"id": "w", "stratum": "held_out_wrong"},
    ]
    p1 = {"r": ["intentional"] * 3, "w": ["not_similar"] * 3}
    p2 = {"r": ["reuse_existing", "reuse_existing", "intentional"], "w": ["not_similar"] * 3}
    calls = [
        _summary_call(pair, prompt, v, n)
        for prompt, answers in (("p1", p1), ("p2", p2))
        for pair, verdicts in answers.items()
        for n, v in enumerate(verdicts, 1)
    ]

    s = prompt_check.summarise(pairs, calls, ["p1", "p2"])

    right = s["strata"]["held_out_right"]["p2"]
    assert (right["actionable_calls"], right["majority_actionable"]) == (2, 1)
    assert (right["unstable_pairs"], right["usable_ranges"]) == (1, 2)
    assert s["passes"] == {"actionable_calls": True, "majority_actionable": True}


def test_agreement_sets_two_prompts_against_one_prompts_repeated_calls() -> None:
    answers = {
        ("a", "p4"): ["extract_shared"] * 3, ("a", "p5"): ["extract_shared"] * 3,
        ("b", "p4"): ["intentional", "intentional", "extract_shared"],
        ("b", "p5"): ["intentional"] * 3,
        ("c", "p4"): ["not_similar"] * 3, ("c", "p5"): ["reuse_existing"] * 3,
    }  # fmt: skip
    calls = [
        _summary_call(pair, prompt, v, n)
        for (pair, prompt), verdicts in answers.items()
        for n, v in enumerate(verdicts, 1)
    ]
    pairs = [{"id": p, "stratum": "held_out_right"} for p in "abc"]

    s = prompt_check.summarise(pairs, calls, ["p4", "p5"])

    act = s["agreement"]["actionable"]
    # Within p4: a 1, b 1/3, c 1; within p5: all 1. Across: a 1, b 6/9, c 0.
    assert act["within"] == {"p4": round(7 / 9, 6), "p5": 1.0}
    assert act["cross"] == round((1 + 6 / 9) / 3, 6)
    assert act["gap"] == round((7 / 9 + 1) / 2 - (1 + 6 / 9) / 3, 6)
    assert (act["pairs"], act["unanimous_flips"]) == (3, ["c"])
    assert s["agreement"]["verdict"]["unanimous_flips"] == ["c"]


def test_a_wrong_pair_turned_actionable_fails_the_rule() -> None:
    pairs = [{"id": "r", "stratum": "held_out_right"}, {"id": "w", "stratum": "held_out_wrong"}]
    calls = [
        _summary_call("r", "p1", "intentional", 1), _summary_call("w", "p1", "not_similar", 1),
        _summary_call("r", "p2", "extract_shared", 1),
        _summary_call("w", "p2", "extract_shared", 1),
    ]  # fmt: skip

    s = prompt_check.summarise(pairs, calls, ["p1", "p2"])

    assert s["passes"] == {"actionable_calls": False, "majority_actionable": False}


_RANGE = MatchedRange(LineRange(1, 4), LineRange(100, 103))


def test_calls_are_logged_retried_within_the_cap_and_resumed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    row = _row("c0", True, 0.9)
    failures = iter([True])

    def answer(pair: Pair) -> Judgement:
        if next(failures, False):
            raise AdapterError("fake", "boom")
        return Judgement(Verdict.REUSE_EXISTING, Confidence.HIGH, "", "r", (_RANGE,))

    judge = FakeJudge(answer)
    pairs = [{"id": "a", "stratum": "held_out_right"}]
    path = tmp_path / "calls.json"
    monkeypatch.setattr(prompt_check, "CAP", 3)  # one failed attempt and two answers

    with pytest.raises(prompt_check.CapReachedError):  # no summary from incomplete calls
        prompt_check.run_calls(pairs, {"a": row}, {"p1": judge}, path)

    calls = json.loads(path.read_text())
    assert [c["verdict"] for c in calls] == [None, "reuse_existing", "reuse_existing"]
    assert calls[1]["usable"] and calls[1]["ranges"] == [[1, 4, 100, 103]]
    monkeypatch.setattr(prompt_check, "CAP", 4)
    again = prompt_check.run_calls(pairs, {"a": row}, {"p1": judge}, path)
    assert len(again) == 4  # only the missing third call was asked


def test_a_usage_limit_stops_the_run(tmp_path: Path) -> None:
    def answer(pair: Pair) -> Judgement:
        raise AdapterError("fake", "error result: 'You have hit your limit'")

    with pytest.raises(UsageLimitError):
        prompt_check.run_calls(
            [{"id": "a"}], {"a": _row("c0", True, 0.9)}, {"p1": FakeJudge(answer)},
            tmp_path / "calls.json",
        )  # fmt: skip


def test_a_private_set_keeps_its_output_outside_this_repository_and_the_target(
    tmp_path: Path,
) -> None:
    repo = tmp_path / "repo"
    repo.mkdir()
    path = tmp_path / "set.json"
    path.write_text(json.dumps({"target": {"name": "repo", "private": True}, "pairs": []}))
    with pytest.raises(SystemExit, match="need --repo"):
        prompt_check.main([str(tmp_path / "out"), "--set", str(path)])
    for inside in (repo / "out", REPO_ROOT / ".scratch-prompt-check"):
        with pytest.raises(SystemExit, match="inside"):
            prompt_check.main([str(inside), "--set", str(path), "--repo", str(repo)])
        assert not inside.exists()


def test_calls_resume_only_into_the_run_that_made_them(tmp_path: Path) -> None:
    pair_set = tmp_path / "set.json"
    pair_set.write_text(json.dumps({"target": {"name": "t"}, "pairs": []}))
    out = tmp_path / "out"
    out.mkdir()
    (out / "run.json").write_text(json.dumps({"set_sha256": "another set"}))
    with pytest.raises(SystemExit, match="another run"):
        prompt_check.main([str(out), "--set", str(pair_set)])
    (out / "run.json").unlink()
    (out / "calls.json").write_text("[]")
    with pytest.raises(SystemExit, match="unrecorded run"):
        prompt_check.main([str(out), "--set", str(pair_set)])
