"""One structured model call through the `claude` CLI in print mode, on the user's Claude
subscription (D14), shared by the CLI judge and `experiments/llm.py` (ADR-0007).

The call is blind: it runs in a fresh empty directory with no built-in tools, no settings
files, no MCP servers, its own system prompt and no saved session, so the model sees only the
prompt. Every `ANTHROPIC_*` and `CLAUDE_CODE_USE_*` variable and `CLAUDE_API_KEY` are removed
from its environment, so the CLI signs in with the subscription login and calls Claude
directly: with an API key or auth token set it would bill the API, and a base URL or a
Bedrock or Vertex switch would send the call elsewhere (`--bare` is not used for the same
reason). The prompt and the reply are UTF-8 whatever the locale. Source code sent here leaves
the machine (N5).
"""

import json
import os
import subprocess
import tempfile
import time
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from toki.model import AdapterError, JudgeRefusedError

_ADAPTER = "claude_cli"
TIMEOUT_S = 600.0
# Variables that would bill the API or route a call away from the subscription.
_DROP_PREFIXES = ("ANTHROPIC_", "CLAUDE_CODE_USE_", "CLAUDE_API_KEY")
_ERROR_RESULT, _EXIT = "error result:", "exit "
# What to try when a call fails, said after the failure.
_HINT = "; run `claude -p hello` to see whether Claude Code works and is signed in"
# How this adapter words its own failures in an error's text (`_TransientError`): an error
# result, or a failed exit with no output. Its other errors quote the model's reply.
FAILURE_PREFIXES = (f"{_ADAPTER}: {_ERROR_RESULT}", f"{_ADAPTER}: {_EXIT}")


class _TransientError(AdapterError):
    """A failure a second try may not repeat: an error result, or a non-zero exit with no
    output (a rate limit, an overload, a dropped connection)."""


@dataclass(frozen=True, slots=True)
class CliAnswer:
    data: dict[str, Any]  # the structured output, matching the schema
    model: str  # the model the CLI reports it used


def cli_command(
    system: str, schema: Mapping[str, object], model: str, effort: str | None = None
) -> list[str]:
    """The argument list of a blind call; the prompt goes in on stdin."""
    cmd = [
        "claude", "-p",
        "--model", model,
        "--tools", "",
        "--setting-sources", "",
        "--strict-mcp-config",
        "--no-session-persistence",
        "--system-prompt", system,
        "--output-format", "json",
        "--json-schema", json.dumps(schema),
    ]  # fmt: skip
    if effort is not None:
        cmd += ["--effort", effort]
    return cmd


def parse_cli(stdout: str) -> CliAnswer:
    """The structured output and model of the CLI's JSON result.

    Raises `JudgeRefusedError` when the model refused, and `AdapterError` when the result is
    not JSON, is an error, or has no structured output.
    """
    try:
        result = json.loads(stdout)
    except json.JSONDecodeError as e:
        raise AdapterError(_ADAPTER, f"not JSON: {stdout[:200]!r}") from e
    if not isinstance(result, dict):
        raise AdapterError(_ADAPTER, f"not a JSON object: {stdout[:200]!r}")
    if result.get("stop_reason") == "refusal":
        raise JudgeRefusedError(_ADAPTER, "model refused")
    data = result.get("structured_output")
    if result.get("is_error"):
        said = str(result.get("result"))[:200]
        raise _TransientError(_ADAPTER, f"{_ERROR_RESULT} {said!r}{_HINT}")
    if not isinstance(data, dict):
        raise AdapterError(_ADAPTER, f"no structured output: {str(result.get('result'))[:200]!r}")
    return CliAnswer(data, _main_model(result.get("modelUsage")))


def _main_model(usage: object) -> str:
    """The model that wrote the answer: of those `modelUsage` lists, the one with the most
    output tokens."""
    if not isinstance(usage, dict) or not usage:
        return "unknown"

    def output_tokens(name: str) -> int:
        entry = usage[name]
        return int(entry.get("outputTokens", 0)) if isinstance(entry, dict) else 0

    return str(max(usage, key=output_tokens))


def cli_ask(
    system: str,
    prompt: str,
    schema: Mapping[str, object],
    model: str,
    effort: str | None = None,
    timeout: float = TIMEOUT_S,
    retries: int = 0,
) -> CliAnswer:
    """Asks through the `claude` CLI, blind, on the subscription. Failures raise
    `AdapterError` (or `JudgeRefusedError` on a refusal). A transient failure (an error
    result, or a non-zero exit with no output) is tried again up to `retries` times, after
    1 s, 2 s, 4 s, ...; a timeout, a refusal or a malformed result is not."""
    for attempt in range(retries):
        try:
            return _ask_once(system, prompt, schema, model, effort, timeout)
        except _TransientError:
            time.sleep(2**attempt)
    return _ask_once(system, prompt, schema, model, effort, timeout)


def _ask_once(
    system: str,
    prompt: str,
    schema: Mapping[str, object],
    model: str,
    effort: str | None,
    timeout: float,
) -> CliAnswer:
    env = {k: v for k, v in os.environ.items() if not k.startswith(_DROP_PREFIXES)}
    with tempfile.TemporaryDirectory(prefix="toki-blind-") as cwd:
        try:
            done = subprocess.run(
                cli_command(system, schema, model, effort),
                input=prompt,
                capture_output=True,
                text=True,
                encoding="utf-8",
                cwd=cwd,
                env=env,
                timeout=timeout,
                check=False,
            )
        except subprocess.TimeoutExpired as e:
            raise AdapterError(
                _ADAPTER, f"Claude Code gave no answer within {timeout:g} s; try again later"
            ) from e
        except OSError as e:  # e.g. no `claude` on the PATH
            raise AdapterError(
                _ADAPTER, f"cannot run the `claude` command ({e}): install Claude Code"
            ) from e
        except UnicodeError as e:  # e.g. a lone surrogate in the prompt, or a bad reply
            raise AdapterError(_ADAPTER, f"not UTF-8: {e}") from e
    if done.returncode != 0 and not done.stdout:
        said = done.stderr[:200]
        raise _TransientError(_ADAPTER, f"{_EXIT}{done.returncode}: {said!r}{_HINT}")
    return parse_cli(done.stdout)
