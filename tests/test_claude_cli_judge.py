"""The CLI judge (D18): the same prompt, request, schema and answer checks as the API judge,
sent through a scripted `claude` CLI. No model, no network."""

import json
import shutil
import subprocess
import time
from typing import Any

import pytest
from test_claude_judge import ANSWER, PAIR

from yotadiff import pipeline
from yotadiff.adapters.claude_cli_judge import RETRIES, ClaudeCliJudge
from yotadiff.adapters.claude_judge import (
    PROMPT_VERSION,
    ClaudeJudge,
    request_text,
    response_schema,
    system_prompt,
)
from yotadiff.model import (
    JUDGE_VERDICTS,
    AdapterError,
    Config,
    JudgeBackend,
    JudgeRefusedError,
    LineRange,
    MatchedRange,
    Verdict,
)
from yotadiff.ports import Judge


@pytest.fixture
def on_path(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(shutil, "which", lambda name: f"/usr/bin/{name}")


def _script(monkeypatch: pytest.MonkeyPatch, answer: object) -> dict[str, Any]:
    seen: dict[str, Any] = {}

    def run(cmd: list[str], **kw: Any) -> subprocess.CompletedProcess[str]:
        seen.update(cmd=cmd, **kw)
        out = {"structured_output": answer, "modelUsage": {"claude-x": {"outputTokens": 9}}}
        return subprocess.CompletedProcess(cmd, 0, json.dumps(out), "")

    monkeypatch.setattr(subprocess, "run", run)
    return seen


@pytest.mark.usefixtures("on_path")
def test_it_sends_the_api_judges_prompt_and_reads_its_answer(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    seen = _script(monkeypatch, ANSWER)
    judge: Judge = ClaudeCliJudge("claude-x", "low")
    j = judge.classify(PAIR, JUDGE_VERDICTS, want_ranges=True)

    assert judge.prompt_version == PROMPT_VERSION
    assert j.verdict is Verdict.REUSE_EXISTING
    assert j.matched_ranges == (MatchedRange(LineRange(10, 12), LineRange(40, 42)),)
    cmd = seen["cmd"]
    assert cmd[cmd.index("--system-prompt") + 1] == system_prompt(PROMPT_VERSION)
    assert json.loads(cmd[cmd.index("--json-schema") + 1]) == response_schema(JUDGE_VERDICTS)
    assert cmd[cmd.index("--model") + 1] == "claude-x"
    assert cmd[cmd.index("--effort") + 1] == "low"
    assert seen["input"] == request_text(PAIR, JUDGE_VERDICTS, True)


@pytest.mark.usefixtures("on_path")
def test_a_bad_answer_raises_adapter_error_naming_the_cli_judge(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _script(monkeypatch, dict(ANSWER, verdict="maybe"))
    with pytest.raises(AdapterError, match="claude_cli_judge"):
        ClaudeCliJudge("claude-x", "low").classify(PAIR, JUDGE_VERDICTS, want_ranges=True)


@pytest.mark.usefixtures("on_path")
def test_bad_settings_are_refused_at_construction() -> None:
    with pytest.raises(AdapterError, match="effort"):
        ClaudeCliJudge("claude-x", "extreme")
    with pytest.raises(AdapterError, match="prompt version"):
        ClaudeCliJudge("claude-x", "low", prompt_version="p0")
    with pytest.raises(AdapterError, match="no verdicts"):
        ClaudeCliJudge("claude-x", "low").classify(PAIR, frozenset(), want_ranges=True)


def test_a_missing_cli_fails_at_construction(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(shutil, "which", lambda name: None)
    with pytest.raises(AdapterError, match="PATH"):
        ClaudeCliJudge("claude-x", "low")


@pytest.mark.usefixtures("on_path")
def test_make_judge_picks_the_backend(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ANTHROPIC_API_KEY", "x")
    assert isinstance(pipeline.make_judge(Config("v1")), ClaudeJudge)
    cli = pipeline.make_judge(Config("v1", judge_backend=JudgeBackend.CLI))
    assert isinstance(cli, ClaudeCliJudge)


def _scripted_runs(
    monkeypatch: pytest.MonkeyPatch, *outs: subprocess.CompletedProcess[str]
) -> list[int]:
    calls: list[int] = []

    def run(cmd: list[str], **kw: Any) -> subprocess.CompletedProcess[str]:
        calls.append(1)
        return outs[min(len(calls), len(outs)) - 1]

    monkeypatch.setattr(subprocess, "run", run)
    monkeypatch.setattr(time, "sleep", lambda s: None)
    return calls


def _done(result: object) -> subprocess.CompletedProcess[str]:
    return subprocess.CompletedProcess([], 0, json.dumps(result), "")


_OK = {"structured_output": ANSWER, "modelUsage": {"claude-x": {"outputTokens": 9}}}


@pytest.mark.usefixtures("on_path")
def test_a_failed_call_is_tried_again(monkeypatch: pytest.MonkeyPatch) -> None:
    failed = _done({"is_error": True, "result": "rate limited"})
    calls = _scripted_runs(monkeypatch, failed, failed, _done(_OK))
    j = ClaudeCliJudge("claude-x", "low").classify(PAIR, JUDGE_VERDICTS, want_ranges=True)
    assert j.verdict is Verdict.REUSE_EXISTING and len(calls) == 3


@pytest.mark.usefixtures("on_path")
def test_retries_give_up_and_a_refusal_is_not_retried(monkeypatch: pytest.MonkeyPatch) -> None:
    calls = _scripted_runs(monkeypatch, _done({"is_error": True, "result": "down"}))
    with pytest.raises(AdapterError, match="down"):
        ClaudeCliJudge("claude-x", "low").classify(PAIR, JUDGE_VERDICTS, want_ranges=True)
    assert len(calls) == 1 + RETRIES

    calls = _scripted_runs(monkeypatch, _done({"is_error": True, "result": "down"}))
    with pytest.raises(AdapterError, match="down"):
        ClaudeCliJudge("claude-x", "low", retries=0).classify(PAIR, JUDGE_VERDICTS, True)
    assert len(calls) == 1

    calls = _scripted_runs(monkeypatch, _done({"stop_reason": "refusal", "is_error": True}))
    with pytest.raises(JudgeRefusedError):
        ClaudeCliJudge("claude-x", "low").classify(PAIR, JUDGE_VERDICTS, want_ranges=True)
    assert len(calls) == 1

    calls = _scripted_runs(monkeypatch, subprocess.CompletedProcess([], 0, "not json", ""))
    with pytest.raises(AdapterError, match="not JSON"):
        ClaudeCliJudge("claude-x", "low").classify(PAIR, JUDGE_VERDICTS, want_ranges=True)
    assert len(calls) == 1


@pytest.mark.usefixtures("on_path")
def test_a_timeout_is_not_retried(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[int] = []

    def run(cmd: list[str], **kw: Any) -> subprocess.CompletedProcess[str]:
        calls.append(1)
        raise subprocess.TimeoutExpired("claude", 120)

    monkeypatch.setattr(subprocess, "run", run)
    with pytest.raises(AdapterError, match="timed out"):
        ClaudeCliJudge("claude-x", "low").classify(PAIR, JUDGE_VERDICTS, want_ranges=True)
    assert len(calls) == 1


@pytest.mark.usefixtures("on_path")
def test_an_answer_from_another_model_is_refused(monkeypatch: pytest.MonkeyPatch) -> None:
    other = dict(_OK, modelUsage={"claude-y": {"outputTokens": 9}})
    _scripted_runs(monkeypatch, _done(other))
    with pytest.raises(AdapterError, match="answered with claude-y"):
        ClaudeCliJudge("claude-x", "low").classify(PAIR, JUDGE_VERDICTS, want_ranges=True)
    dated = dict(_OK, modelUsage={"claude-x-20261101": {"outputTokens": 9}})
    _scripted_runs(monkeypatch, _done(dated))
    ClaudeCliJudge("claude-x", "low").classify(PAIR, JUDGE_VERDICTS, want_ranges=True)
    _scripted_runs(monkeypatch, _done(other))  # an alias is not checked
    ClaudeCliJudge("sonnet", "low").classify(PAIR, JUDGE_VERDICTS, want_ranges=True)
