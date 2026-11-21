"""One structured model call for the experiment scripts that generate data, through a chosen
backend (D15, ADR-0003): `cli`, the `claude` CLI in print mode on the user's subscription
(D14), or `api`, the Anthropic Messages API with the key `anthropic_key` finds (D13).

Both take a system prompt, a user prompt and a JSON schema, and return the answer that
matches the schema with the model that gave it. Source code sent here leaves the machine
(N5): ADR-0003 allows it for the public pinned target only.

The `cli` call is blind: it runs in a fresh empty directory with no built-in tools, no
settings files, no MCP servers, its own system prompt and no saved session, so the model sees
only the prompt. Every `ANTHROPIC_*` and `CLAUDE_CODE_USE_*` variable and `CLAUDE_API_KEY`
are removed from its environment, so the CLI signs in with the subscription login and calls
Claude directly: with an API key or auth token set it would bill the API, and a base URL or a
Bedrock or Vertex switch would send the call elsewhere (`--bare` is not used for the same
reason). The `api` call has no tools either.
"""

import json
import os
import subprocess
import tempfile
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import Any

BACKENDS = ("cli", "api")
# The default model per backend: the same model, named as each backend takes it (D14).
DEFAULT_MODEL = {"cli": "sonnet", "api": "claude-sonnet-5-5"}
TIMEOUT_S = 600
API_MAX_TOKENS = 16000
_API_KEYS = ("ANTHROPIC_API_KEY", "CLAUDE_API_KEY")
# Variables that would bill the API or route a CLI call away from the subscription.
_CLI_DROP_PREFIXES = ("ANTHROPIC_", "CLAUDE_CODE_USE_", "CLAUDE_API_KEY")


class LlmError(RuntimeError):
    """The call failed, timed out, was refused, or gave no structured output."""


@dataclass(frozen=True, slots=True)
class Answer:
    data: dict[str, Any]  # the structured output, matching the schema
    model: str  # the model the backend reports it used


# (system, prompt, schema) -> Answer
Ask = Callable[[str, str, Mapping[str, object]], Answer]


def cli_command(system: str, schema: Mapping[str, object], model: str) -> list[str]:
    """The argument list of a blind CLI call; the prompt goes in on stdin."""
    return [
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


def parse_cli(stdout: str) -> Answer:
    """The structured output and model of the CLI's JSON result."""
    try:
        result = json.loads(stdout)
    except json.JSONDecodeError as e:
        raise LlmError(f"not JSON: {stdout[:200]!r}") from e
    if not isinstance(result, dict):
        raise LlmError(f"not a JSON object: {stdout[:200]!r}")
    data = result.get("structured_output")
    if result.get("is_error") or not isinstance(data, dict):
        raise LlmError(f"no structured output: {str(result.get('result'))[:200]!r}")
    return Answer(data, _main_model(result.get("modelUsage")))


def _main_model(usage: object) -> str:
    """The model that wrote the answer: of those `modelUsage` lists, the one with the most
    output tokens."""
    if not isinstance(usage, dict) or not usage:
        return "unknown"

    def output_tokens(name: str) -> int:
        entry = usage[name]
        return int(entry.get("outputTokens", 0)) if isinstance(entry, dict) else 0

    return str(max(usage, key=output_tokens))


def cli_ask(system: str, prompt: str, schema: Mapping[str, object], model: str) -> Answer:
    """Asks through the `claude` CLI, blind, on the subscription."""
    env = {k: v for k, v in os.environ.items() if not k.startswith(_CLI_DROP_PREFIXES)}
    with tempfile.TemporaryDirectory(prefix="yotadiff-blind-") as cwd:
        try:
            done = subprocess.run(
                cli_command(system, schema, model),
                input=prompt,
                capture_output=True,
                text=True,
                cwd=cwd,
                env=env,
                timeout=TIMEOUT_S,
                check=False,
            )
        except subprocess.TimeoutExpired as e:
            raise LlmError(f"timed out after {TIMEOUT_S}s") from e
        except OSError as e:  # e.g. no `claude` on the PATH
            raise LlmError(f"could not run the CLI: {e}") from e
    if done.returncode != 0 and not done.stdout:
        raise LlmError(f"exit {done.returncode}: {done.stderr[:200]!r}")
    return parse_cli(done.stdout)


def parse_api(response: Any) -> Answer:
    """The structured output and model of a Messages API response."""
    if response.stop_reason == "refusal":
        raise LlmError("refused")
    text = next((b.text for b in response.content if b.type == "text"), None)
    try:
        data = json.loads(text or "")
    except json.JSONDecodeError as e:
        raise LlmError(f"no structured output (stop {response.stop_reason})") from e
    if not isinstance(data, dict):
        raise LlmError("structured output is not an object")
    return Answer(data, response.model)


def api_ask(
    system: str, prompt: str, schema: Mapping[str, object], model: str, client: Any = None
) -> Answer:
    """Asks through the Messages API; `client` is for tests."""
    import anthropic

    from yotadiff.adapters.anthropic_key import find_api_key

    if client is None:
        key = find_api_key()
        if key is None:
            raise LlmError(f"no API key: set {' or '.join(_API_KEYS)}")
        client = anthropic.Anthropic(api_key=key, timeout=TIMEOUT_S)
    try:
        response = client.messages.create(
            model=model,
            max_tokens=API_MAX_TOKENS,
            system=system,
            messages=[{"role": "user", "content": prompt}],
            output_config={"format": {"type": "json_schema", "schema": dict(schema)}},
        )
    except anthropic.AnthropicError as e:
        raise LlmError(f"{type(e).__name__}: {e}") from e
    return parse_api(response)


def make_ask(backend: str, model: str | None = None) -> tuple[Ask, str]:
    """The ask function of `backend` bound to `model` (its default if None), and that model."""
    if backend not in BACKENDS:
        raise ValueError(f"unknown backend {backend!r}; choose one of {', '.join(BACKENDS)}")
    chosen = model or DEFAULT_MODEL[backend]
    call = cli_ask if backend == "cli" else api_ask

    def ask(system: str, prompt: str, schema: Mapping[str, object]) -> Answer:
        return call(system, prompt, schema, chosen)

    return ask, chosen
