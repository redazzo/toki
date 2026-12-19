"""The blind `claude` CLI call of `experiments/claude_cli.py` (D14; ADR-0034, decision 6), with
`subprocess.run` scripted. No model."""

import json
import subprocess
from pathlib import Path
from typing import Any

import pytest

from experiments import claude_cli
from toki.model import AdapterError


def test_the_call_is_blind_and_off_the_api_key(monkeypatch: pytest.MonkeyPatch) -> None:
    dropped = (
        "ANTHROPIC_API_KEY",
        "CLAUDE_API_KEY",
        "ANTHROPIC_AUTH_TOKEN",
        "ANTHROPIC_BASE_URL",
        "CLAUDE_CODE_USE_BEDROCK",
        "CLAUDE_CODE_USE_VERTEX",
    )
    for name in dropped:
        monkeypatch.setenv(name, "x")
    monkeypatch.setenv("CLAUDE_CODE_OAUTH_TOKEN", "subscription")
    seen: dict[str, Any] = {}

    def run(cmd: list[str], **kw: Any) -> subprocess.CompletedProcess[str]:
        seen.update(cmd=cmd, **kw)
        assert list(Path(kw["cwd"]).iterdir()) == []  # an empty directory
        out = {"structured_output": {"a": 1}, "modelUsage": {"claude-x": {}}}
        return subprocess.CompletedProcess(cmd, 0, json.dumps(out), "")

    monkeypatch.setattr(subprocess, "run", run)
    answer = claude_cli.cli_ask("sys", "the prompt", {"type": "object"}, "claude-x")

    assert answer == claude_cli.CliAnswer({"a": 1}, "claude-x")
    cmd = seen["cmd"]
    assert cmd[cmd.index("--tools") + 1] == "" and "--strict-mcp-config" in cmd
    assert cmd[cmd.index("--setting-sources") + 1] == "" and "--bare" not in cmd
    assert "--effort" not in cmd
    assert seen["input"] == "the prompt"
    assert seen["encoding"] == "utf-8"
    assert not set(dropped) & set(seen["env"])
    assert seen["env"]["CLAUDE_CODE_OAUTH_TOKEN"] == "subscription"


def test_effort_is_passed_when_given() -> None:
    cmd = claude_cli.cli_command("sys", {}, "claude-x", "low")
    assert cmd[cmd.index("--effort") + 1] == "low"


def test_a_result_without_structured_output_raises() -> None:
    with pytest.raises(AdapterError):
        claude_cli.parse_cli(json.dumps({"is_error": True, "result": "rate limited"}))
    with pytest.raises(AdapterError):
        claude_cli.parse_cli("not json")
    with pytest.raises(AdapterError, match="not a JSON object"):
        claude_cli.parse_cli("[1]")


def test_a_refusal_raises_refused() -> None:
    with pytest.raises(claude_cli.RefusedError):
        claude_cli.parse_cli(json.dumps({"stop_reason": "refusal", "is_error": True}))


def test_the_answer_names_the_model_that_wrote_most_of_it() -> None:
    usage = {"claude-small": {"outputTokens": 5}, "claude-big": {"outputTokens": 900}}
    out = {"structured_output": {}, "modelUsage": usage}
    assert claude_cli.parse_cli(json.dumps(out)).model == "claude-big"
    assert claude_cli.parse_cli(json.dumps({"structured_output": {}})).model == "unknown"


@pytest.mark.parametrize(
    ("error", "message"),
    [
        (FileNotFoundError("claude"), "cannot run the `claude` command"),
        (subprocess.TimeoutExpired("claude", 5), "no answer within 5 s"),
        (UnicodeEncodeError("utf-8", "\ud800", 0, 1, "surrogates not allowed"), "not UTF-8"),
    ],
)
def test_a_failed_run_raises_adapter_error(
    error: Exception, message: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    def run(cmd: list[str], **kw: Any) -> subprocess.CompletedProcess[str]:
        raise error

    monkeypatch.setattr(subprocess, "run", run)
    with pytest.raises(AdapterError, match=message):
        claude_cli.cli_ask("sys", "p", {"type": "object"}, "sonnet", timeout=5)


def test_a_non_zero_exit_with_no_output_raises(monkeypatch: pytest.MonkeyPatch) -> None:
    def run(cmd: list[str], **kw: Any) -> subprocess.CompletedProcess[str]:
        return subprocess.CompletedProcess(cmd, 1, "", "not logged in")

    monkeypatch.setattr(subprocess, "run", run)
    with pytest.raises(AdapterError, match="not logged in"):
        claude_cli.cli_ask("sys", "p", {"type": "object"}, "sonnet")
