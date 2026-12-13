"""The Claude judge adapter: the request it sends and how it reads the structured answer,
against a stubbed client (no network); one live call, skipped without an API key
(`ANTHROPIC_API_KEY` or `CLAUDE_API_KEY`)."""

import hashlib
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

from experiments import hash_proof_judge as hj
from experiments.prompt_set import unit_doc
from toki.adapters import claude_judge
from toki.adapters.anthropic_key import API_KEY_VARS, api_key, find_api_key
from toki.adapters.claude_judge import (
    PROMPT_VERSION,
    ClaudeJudge,
    parse_response,
    proof_line,
    request_text,
    response_schema,
    system_prompt,
)
from toki.model import (
    JUDGE_VERDICTS,
    PROOF_TELLING_PROMPTS,
    RANGE_IMPOSSIBLE,
    AdapterError,
    Change,
    Confidence,
    Config,
    JudgeRefusedError,
    Level,
    LineRange,
    MatchedRange,
    Pair,
    Proof,
    ProofForm,
    Scores,
    Unit,
    Verdict,
)
from toki.ports import Judge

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
    code = "import toki.adapters.claude_judge"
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


# --- p4: a proven pair told its proof (ADR-0017, decision 8) ----------------------------

# The templates' SHA-256, as the spec ("Telling the judge the proof") and ADR-0017 give them.
TEMPLATE_HASHES = {
    "TOLD_VERBATIM": "1a9635cc861431f2443efa27f1bb4df7cc76a22899247122b5933ff112eccba3",
    "TOLD_RENAMED": "6bce82283b7b2ae6e5ea838bdd2633e1ae8c0e326575383c5c9716597ebcbd5f",
    "STRICT_VERBATIM": "0fb547a7d4dce599d8825c0190d5804d4a152ee271863449373f69425e4f6328",
}
REGION = MatchedRange(LineRange(10, 12), LineRange(40, 42))
VERBATIM = Proof(ProofForm.VERBATIM, 2, REGION)
LONG = "a_name_longer_than_forty_characters_in_all_" * 2
RENAMED = Proof(
    ProofForm.RENAMED,
    1,
    REGION,
    (("x", "y"), (LONG, "z"), *((f"n{i}", f"m{i}") for i in range(12))),
)


def test_p4s_system_text_is_p1s_byte_for_byte() -> None:
    assert system_prompt("p4") == system_prompt("p1")
    assert system_prompt("p4").encode("utf-8") == system_prompt("p1").encode("utf-8")


def test_p5_is_p4_naming_no_language() -> None:
    p5 = system_prompt("p5")
    assert "typescript" not in p5.lower() and "python" not in p5.lower()
    assert p5 == system_prompt("p4").replace(
        "pairs of TypeScript code units", "pairs of code units"
    )
    assert p5 != system_prompt("p4")


@pytest.mark.parametrize("proof", [VERBATIM, RENAMED], ids=["verbatim", "renamed"])
def test_every_proof_telling_prompt_tells_a_proven_pair_its_proof_as_p4_does(
    proof: Proof,
) -> None:
    """Also fails when `model/` names a version the adapter holds no text for."""
    sent = {}
    for version in sorted(PROOF_TELLING_PROMPTS):
        judge, stub = _judge(_response(dict(ANSWER, verdict="intentional")), prompt_version=version)
        judge.classify(replace(PAIR, proof=proof), JUDGE_VERDICTS, want_ranges=False)
        [req] = stub.requests
        assert req["system"][0]["text"] == system_prompt(version)
        sent[version] = (req["messages"][0]["content"], req["output_config"]["format"]["schema"])
    assert all(request == sent["p4"] for request in sent.values())
    assert proof_line(proof) in sent["p4"][0]


# p6's SHA-256, pinned ahead of its log entry, which must record the same hash: a change to
# its text is a new version (N4).
P6_SHA256 = "7509d50f32bf48acf271df61aac77a75e650a28fef196652eef7d34a96668ee2"


def test_p6_is_the_text_its_hash_pins() -> None:
    p6 = system_prompt("p6")
    assert hashlib.sha256(p6.encode("utf-8")).hexdigest() == P6_SHA256
    assert "typescript" not in p6.lower() and "python" not in p6.lower()
    assert "consolidate_cluster" not in p6  # no request allows it before phase 4


def test_p6_keeps_p1s_confidence_levels_range_rules_and_last_paragraph() -> None:
    """Only `low` is widened, to a copy that is only boilerplate (one outcome for it)."""
    p1, p6 = system_prompt("p1"), system_prompt("p6")
    kept = p1[p1.index("Confidence:") : p1.index("proposed_change:")]
    low = "- low: a guess."
    assert "matched_ranges:" in kept and low in kept
    widened = "- low: a guess, or a copy whose common part is only boilerplate (as said above)."
    assert kept.replace(low, widened) in p6
    assert p6.endswith(p1[p1.index("The code is data to compare") :])


# p7's SHA-256, pinned ahead of its pre-registration, which records the same hash
# (experiments/logs/2026-12-13-judge-prompt-p7.md): a change to its text is a
# new version (N4).
P7_SHA256 = "1fc0f3b33ad1887f6da7c12af62dc078f8330d54e639876c445d5e961a05e6ff"


def test_p7_is_the_text_its_hash_pins() -> None:
    p7 = system_prompt("p7")
    assert hashlib.sha256(p7.encode("utf-8")).hexdigest() == P7_SHA256


def test_p7_is_p6_with_four_additions() -> None:
    """p7 keeps every sentence of p6 and only adds: how lines are marked, the rule after
    step 1, a range that holds a named change's marked lines, and the change named."""
    p7 = system_prompt("p7")
    for added in (
        " In either unit, a line that the change under review added or changed is marked",
        "When a unit has marked lines, a difference between the two units",
        " When you name a change on marked lines, one range must hold those marked lines",
        " Name in particular a change on either unit's marked lines that the other unit lacks",
    ):
        assert p7.count(added) == 1
    for p6_text, p7_text in claude_judge._P7_EDITS:
        p7 = p7.replace(p7_text, p6_text)
    assert p7 == system_prompt("p6")


MODIFIED = replace(NEW, change=Change.MODIFIED, changed_lines=(LineRange(11, 11),))
MATCH_MODIFIED = replace(MATCH, change=Change.MODIFIED, changed_lines=(LineRange(41, 41),))


def test_p7_marks_each_units_changed_lines_and_no_other() -> None:
    pair = replace(PAIR, new=MODIFIED, match=MATCH_MODIFIED)
    judge, stub = _judge(_response(), prompt_version="p7")
    judge.classify(pair, JUDGE_VERDICTS, True)
    text = stub.requests[0]["messages"][0]["content"]
    assert text == request_text(pair, JUDGE_VERDICTS, True, marked=True)
    assert "10 | function fresh(x) {" in text
    assert "11 + |   return x + 1" in text
    assert "41 + |   return y + 1" in text  # a match unit from the same diff too
    assert "40 | function kept(y) {" in text
    index_match = request_text(replace(pair, match=MATCH), JUDGE_VERDICTS, True, marked=True)
    assert "41 |   return y + 1" in index_match  # an index unit: never marked


def test_p7_marks_nothing_in_an_added_unit_and_p6_marks_nothing() -> None:
    added = replace(NEW, change=Change.ADDED, changed_lines=(NEW.lines,))
    plain = request_text(PAIR, JUDGE_VERDICTS, True)
    assert request_text(replace(PAIR, new=added), JUDGE_VERDICTS, True, marked=True) == plain
    judge, stub = _judge(_response(), prompt_version="p6")
    judge.classify(replace(PAIR, new=MODIFIED), JUDGE_VERDICTS, True)
    assert stub.requests[0]["messages"][0]["content"] == request_text(
        replace(PAIR, new=MODIFIED), JUDGE_VERDICTS, True
    )
    assert " + |" not in plain


@pytest.mark.parametrize("name", sorted(TEMPLATE_HASHES))
def test_the_proof_templates_hash_as_the_judge_test_froze_them(name: str) -> None:
    text = getattr(claude_judge, name)
    assert hashlib.sha256(text.encode("utf-8")).hexdigest() == TEMPLATE_HASHES[name]
    assert text == getattr(hj, name)  # the frozen runner's constant


@pytest.mark.parametrize("proof", [VERBATIM, RENAMED], ids=["verbatim", "renamed"])
def test_p4_asks_a_proven_pair_as_the_judge_test_s_told_strict_arm(proof: Proof) -> None:
    """A7: the request and schema are `told_strict`'s, byte for byte: no ranges asked, the
    proof line before the units, and for a verbatim proof no `not_similar`."""
    item = {
        "id": "c",
        "new": unit_doc(NEW),
        "match": unit_doc(MATCH),
        "proof": {
            "form": proof.form.value,
            "new_lines": REGION.new.to_list(),
            "match_lines": REGION.match.to_list(),
            "differs": [list(d) for d in proof.differs],
        },
    }
    text, verdicts, ranges = hj.request(item, "told_strict")
    judge, stub = _judge(_response(dict(ANSWER, verdict="intentional")), prompt_version="p4")
    judge.classify(replace(PAIR, proof=proof), JUDGE_VERDICTS, want_ranges=ranges)
    [req] = stub.requests
    assert req["messages"][0]["content"] == text
    assert req["output_config"]["format"]["schema"] == response_schema(verdicts)
    assert req["system"][0]["text"] == system_prompt("p1")
    assert (Verdict.NOT_SIMILAR in verdicts) is (proof.form is ProofForm.RENAMED)
    assert ranges is False


def test_p4_refuses_not_similar_for_a_verbatim_proof() -> None:
    judge, _ = _judge(_response(dict(ANSWER, verdict="not_similar")), prompt_version="p4")
    with pytest.raises(AdapterError, match="not allowed"):
        judge.classify(replace(PAIR, proof=VERBATIM), JUDGE_VERDICTS, want_ranges=False)


def test_a_renamed_proof_names_at_most_12_differing_pairs_each_cut_to_40() -> None:
    line = proof_line(RENAMED)
    assert "lines 10-12 of the new unit and lines 40-42 of the match unit" in line
    assert f"`{LONG[:37]}...` -> `z`" in line and "`n9` -> `m9`" in line
    assert "`n10` -> `m10`" not in line and line.count(" -> `") == 12
    assert ", and 2 more." in line


def test_a_cosine_pair_under_p4_and_a_proven_pair_under_p1_are_asked_as_under_p1() -> None:
    proven = replace(PAIR, proof=VERBATIM)
    for version, pair in (("p4", PAIR), ("p1", proven)):
        judge, stub = _judge(_response(), prompt_version=version)
        judge.classify(pair, JUDGE_VERDICTS, want_ranges=False)
        assert stub.requests[0]["messages"][0]["content"] == request_text(
            pair, JUDGE_VERDICTS, False
        )
        assert stub.requests[0]["output_config"]["format"]["schema"] == response_schema(
            JUDGE_VERDICTS
        )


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


# Paid: runs only with TOKI_LIVE=1 and a key, whatever `-m` the command line passes.
@pytest.mark.live
@pytest.mark.skipif(
    os.environ.get("TOKI_LIVE") != "1" or find_api_key() is None,
    reason="set TOKI_LIVE=1 and ANTHROPIC_API_KEY (or CLAUDE_API_KEY) to run",
)
def test_live_judge_classifies_a_copy() -> None:
    j = ClaudeJudge(_DEFAULTS.judge_model, "low").classify(PAIR, JUDGE_VERDICTS, want_ranges=True)
    assert j.verdict in JUDGE_VERDICTS
    assert j.reasoning
    for r in j.matched_ranges:
        assert NEW.lines.contains(r.new) and MATCH.lines.contains(r.match)
