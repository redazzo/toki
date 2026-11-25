"""The Claude judge adapter: the request it sends and how it reads the structured answer,
against a stubbed client (no network); one live call, skipped without an API key
(`ANTHROPIC_API_KEY` or `CLAUDE_API_KEY`)."""

import json
import os
import subprocess
import sys
from dataclasses import replace
from types import SimpleNamespace
from typing import Any, cast

import anthropic
import httpx2
import pytest

from yotadiff.adapters.anthropic_key import API_KEY_VARS, api_key, find_api_key
from yotadiff.adapters.claude_judge import (
    PROMPT_VERSION,
    ClaudeJudge,
    parse_response,
    request_text,
    response_schema,
)
from yotadiff.model import (
    JUDGE_VERDICTS,
    RANGE_IMPOSSIBLE,
    AdapterError,
    Confidence,
    Config,
    JudgeRefusedError,
    Level,
    LineRange,
    MatchedRange,
    Pair,
    Scores,
    Unit,
    Verdict,
)
from yotadiff.ports import Judge

NEW = Unit(
    "src/a/new.ts",
    "fresh",
    Level.FUNCTION,
    LineRange(10, 12),
    "function fresh(x) {\n  return x + 1\n}",
)
MATCH = Unit(
    "src/a/old.ts",
    "kept",
    Level.FUNCTION,
    LineRange(40, 42),
    "function kept(y) {\n  return y + 1\n}",
)
PAIR = Pair(NEW, MATCH, Scores(0.95))

ANSWER = {
    "reasoning": "Both add one.",
    "verdict": "reuse_existing",
    "confidence": "high",
    "matched_ranges": [{"new_start": 10, "new_end": 12, "match_start": 40, "match_end": 42}],
    "proposed_change": "Call kept from fresh's callers.",
}


def _with_range(**ends: object) -> dict[str, object]:
    """ANSWER with one matched range, its ends overridden by `ends`."""
    r: dict[str, object] = {"new_start": 10, "new_end": 12, "match_start": 40, "match_end": 42}
    return dict(ANSWER, matched_ranges=[r | ends])


def _response(
    answer: object = ANSWER, stop: str = "end_turn", text: str | None = None
) -> SimpleNamespace:
    body = json.dumps(answer) if text is None else text
    return SimpleNamespace(
        stop_reason=stop,
        stop_details=None,
        content=[
            SimpleNamespace(type="thinking", thinking=""),
            SimpleNamespace(type="text", text=body),
        ],
    )


class _StubClient:
    """Stands in for `anthropic.Anthropic`: records each `messages.create` call."""

    def __init__(self, reply: object) -> None:
        self.reply = reply
        self.requests: list[dict[str, Any]] = []
        self.messages = self

    def create(self, **kwargs: Any) -> object:
        self.requests.append(kwargs)
        if isinstance(self.reply, Exception):
            raise self.reply
        return self.reply


# The model and effort always come from Config (N4); the adapter keeps no defaults.
_DEFAULTS = Config("v1")
_MODEL_ARGS: dict[str, Any] = {
    "model": _DEFAULTS.judge_model,
    "effort": _DEFAULTS.judge_effort,
}


def _judge(reply: object, **kwargs: Any) -> tuple[ClaudeJudge, _StubClient]:
    stub = _StubClient(reply)
    args = {**_MODEL_ARGS, **kwargs}
    return ClaudeJudge(client=cast(anthropic.Anthropic, stub), **args), stub


# --- Construction -----------------------------------------------------------------------


def test_it_is_a_judge_with_the_current_prompt_version() -> None:
    judge, _ = _judge(_response())
    assert isinstance(judge, Judge)
    assert judge.prompt_version == PROMPT_VERSION == Config("v1").prompt_version


def test_a_missing_api_key_fails_at_construction(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in API_KEY_VARS:
        monkeypatch.delenv(name, raising=False)
    with pytest.raises(AdapterError, match=r"ANTHROPIC_API_KEY is not set \(nor CLAUDE_API_KEY\)"):
        ClaudeJudge(**_MODEL_ARGS)


@pytest.mark.parametrize("name", API_KEY_VARS)
def test_the_key_is_read_from_either_variable(name: str, monkeypatch: pytest.MonkeyPatch) -> None:
    for other in API_KEY_VARS:
        monkeypatch.delenv(other, raising=False)
    monkeypatch.setenv(name, "sk-test")
    assert ClaudeJudge(**_MODEL_ARGS).prompt_version == PROMPT_VERSION  # no call made


@pytest.mark.parametrize(
    ("environ", "key"),
    [
        ({"ANTHROPIC_API_KEY": "a", "CLAUDE_API_KEY": "c"}, "a"),
        ({"ANTHROPIC_API_KEY": "", "CLAUDE_API_KEY": "c"}, "c"),
        ({"ANTHROPIC_API_KEY": "", "CLAUDE_API_KEY": ""}, None),
    ],
)
def test_anthropic_api_key_falls_back_to_claude_api_key(
    environ: dict[str, str], key: str | None, monkeypatch: pytest.MonkeyPatch
) -> None:
    for name, value in environ.items():
        monkeypatch.setenv(name, value)
    assert find_api_key() == key
    if key is None:
        with pytest.raises(AdapterError, match="ANTHROPIC_API_KEY") as caught:
            api_key("some_script")
        assert caught.value.adapter == "some_script"


def test_importing_the_adapter_needs_no_key() -> None:
    env = {k: v for k, v in os.environ.items() if k not in API_KEY_VARS}
    code = "import yotadiff.adapters.claude_judge"
    subprocess.run([sys.executable, "-c", code], check=True, env=env)


def test_unknown_prompt_version_or_effort_is_refused() -> None:
    with pytest.raises(AdapterError, match="prompt version"):
        _judge(_response(), prompt_version="p0")
    with pytest.raises(AdapterError, match="effort"):
        _judge(_response(), effort="extreme")


# --- The request ------------------------------------------------------------------------


def test_the_request_is_structured_cached_and_has_no_sampling_parameters() -> None:
    judge, stub = _judge(_response(), model="claude-sonnet-5-5", effort="low")
    judge.classify(PAIR, JUDGE_VERDICTS, want_ranges=True)
    [req] = stub.requests
    assert req["model"] == "claude-sonnet-5-5"
    assert "temperature" not in req and "top_p" not in req and "top_k" not in req
    [system] = req["system"]
    assert system["cache_control"] == {"type": "ephemeral"}
    for verdict in ("reuse_existing", "extract_shared", "intentional", "not_similar"):
        assert verdict in system["text"]
    assert "conservative" in system["text"].lower()
    assert req["output_config"]["effort"] == "low"
    fmt = req["output_config"]["format"]
    assert fmt["type"] == "json_schema"
    assert fmt["schema"] == response_schema(JUDGE_VERDICTS)
    assert req["messages"][0]["content"] == request_text(PAIR, JUDGE_VERDICTS, True)


def test_the_system_prompt_is_the_same_for_every_pair() -> None:
    judge, stub = _judge(_response())
    judge.classify(PAIR, JUDGE_VERDICTS, True)
    judge.classify(Pair(MATCH, NEW, Scores(0.5)), JUDGE_VERDICTS, False)
    assert stub.requests[0]["system"] == stub.requests[1]["system"]


def test_the_schema_limits_verdicts_to_the_allowed_set() -> None:
    schema = response_schema(JUDGE_VERDICTS)
    assert "consolidate_cluster" not in schema["properties"]["verdict"]["enum"]
    assert schema["properties"]["confidence"]["enum"] == ["low", "medium", "high"]
    assert schema["additionalProperties"] is False


def test_units_are_shown_with_absolute_line_numbers() -> None:
    text = request_text(PAIR, JUDGE_VERDICTS, True)
    assert "10 | function fresh(x) {" in text
    assert "12 | }" in text
    assert "41 |   return y + 1" in text
    assert 'lines="40-42"' in text
    assert "Matched ranges: required" in text
    assert "consolidate_cluster" not in text
    assert "not needed" in request_text(PAIR, JUDGE_VERDICTS, False)


def test_line_numbers_count_newlines_only() -> None:
    # U+2028 inside a string is a line break to `str.splitlines`, not to the parser.
    odd = replace(NEW, code="function fresh(x) {\n  const s = 'a\u2028b'\n}")
    text = request_text(replace(PAIR, new=odd), JUDGE_VERDICTS, True)
    assert "12 | }" in text


# --- Reading the answer -----------------------------------------------------------------


def test_a_good_answer_becomes_a_judgement() -> None:
    judge, _ = _judge(_response())
    j = judge.classify(PAIR, JUDGE_VERDICTS, want_ranges=True)
    assert j.verdict is Verdict.REUSE_EXISTING
    assert j.confidence is Confidence.HIGH
    assert j.reasoning == "Both add one."
    assert j.proposed_change.startswith("Call kept")
    assert j.matched_ranges == (MatchedRange(LineRange(10, 12), LineRange(40, 42)),)


def test_ranges_are_left_out_when_not_wanted() -> None:
    assert parse_response(_response(), JUDGE_VERDICTS, want_ranges=False).matched_ranges == ()


def test_an_impossible_range_empties_the_ranges() -> None:
    bad = _with_range(new_start=12, new_end=10)
    judgement = parse_response(_response(bad), JUDGE_VERDICTS, True)
    assert judgement.matched_ranges == ()
    assert judgement.failed_guardrail == RANGE_IMPOSSIBLE
    assert parse_response(_response(bad), JUDGE_VERDICTS, False).failed_guardrail is None


def test_a_refusal_raises_judge_refused() -> None:
    resp = _response(stop="refusal")
    resp.stop_details = SimpleNamespace(category="cyber")
    with pytest.raises(JudgeRefusedError, match="cyber"):
        parse_response(resp, JUDGE_VERDICTS, True)


@pytest.mark.parametrize(
    ("response", "message"),
    [
        (_response(stop="max_tokens"), "max_tokens"),
        (SimpleNamespace(stop_reason="end_turn", content=[]), "no text"),
        (_response(text="not json"), "not JSON"),
        (_response(text="[1, 2]"), "not a JSON object"),
        (_response(dict(ANSWER, verdict="maybe")), "bad answer"),
        (_response(dict(ANSWER, verdict="consolidate_cluster")), "not allowed"),
        (_response(dict(ANSWER, confidence="certain")), "bad answer"),
        (_response({k: v for k, v in ANSWER.items() if k != "reasoning"}), "reasoning"),
        (_response(dict(ANSWER, proposed_change=3)), "proposed_change"),
        (_response(dict(ANSWER, matched_ranges="10-12")), "matched_ranges"),
        (_response(dict(ANSWER, matched_ranges=[[10, 12, 40, 42]])), "not an object"),
        (
            _response(_with_range(new_end="12")),
            "new_end",
        ),
        (
            _response(_with_range(new_start=True)),
            "new_start",
        ),
    ],
)
def test_a_malformed_answer_raises_adapter_error(response: object, message: str) -> None:
    with pytest.raises(AdapterError, match=message):
        parse_response(response, JUDGE_VERDICTS, True)


def test_no_allowed_verdicts_is_refused() -> None:
    judge, stub = _judge(_response())
    with pytest.raises(AdapterError, match="no verdicts"):
        judge.classify(PAIR, frozenset(), True)
    assert stub.requests == []


# --- API errors -------------------------------------------------------------------------

_REQUEST = httpx2.Request("POST", "https://api.anthropic.com/v1/messages")


@pytest.mark.parametrize(
    ("error", "message"),
    [
        (
            anthropic.RateLimitError(
                "slow down", response=httpx2.Response(429, request=_REQUEST), body=None
            ),
            "API error 429",
        ),
        (
            anthropic.BadRequestError(
                "bad schema", response=httpx2.Response(400, request=_REQUEST), body=None
            ),
            "API error 400",
        ),
        (anthropic.APIConnectionError(request=_REQUEST), "connection failed"),
        (anthropic.APITimeoutError(request=_REQUEST), "connection failed"),
    ],
)
def test_api_errors_become_adapter_errors(error: Exception, message: str) -> None:
    judge, _ = _judge(error)
    with pytest.raises(AdapterError, match=message) as caught:
        judge.classify(PAIR, JUDGE_VERDICTS, True)
    assert caught.value.adapter == "claude_judge"
    assert not isinstance(caught.value, JudgeRefusedError)


# --- Live -------------------------------------------------------------------------------


# Paid: runs only with YOTADIFF_LIVE=1 and a key, whatever `-m` the command line passes.
@pytest.mark.live
@pytest.mark.skipif(
    os.environ.get("YOTADIFF_LIVE") != "1" or find_api_key() is None,
    reason="set YOTADIFF_LIVE=1 and ANTHROPIC_API_KEY (or CLAUDE_API_KEY) to run",
)
def test_live_judge_classifies_a_copy() -> None:
    j = ClaudeJudge(_DEFAULTS.judge_model, "low").classify(PAIR, JUDGE_VERDICTS, want_ranges=True)
    assert j.verdict in JUDGE_VERDICTS
    assert j.reasoning
    for r in j.matched_ranges:
        assert NEW.lines.contains(r.new) and MATCH.lines.contains(r.match)
