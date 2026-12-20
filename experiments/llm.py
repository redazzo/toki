"""One structured model call for the experiment scripts that generate data, through a chosen
backend (D15; ADR-0034, decision 6): `cli`, the `claude` CLI in print mode on the user's
subscription (D14), or `api`, the Anthropic Messages API with the key `find_api_key` finds (D13).

Both take a system prompt, a user prompt and a JSON schema, and return the answer that
matches the schema with the model that gave it. Source code sent here leaves the machine
(N5): ADR-0034 lets it go from any target the person running the script names, who
answers for it (decision 7); data from a non-public repository stays outside toki's
working tree (decision 8).

The `cli` call is blind (no tools, files, settings or MCP servers) and on the subscription:
`experiments/claude_cli.py` does it, and owns the details. The `api` call has no
tools either.
"""

import json
import os
from collections.abc import Callable, Mapping
from typing import Any

from experiments import claude_cli
from toki.model import AdapterError

BACKENDS = ("cli", "api")
# The default model per backend: the same model, named as each backend takes it (D14).
DEFAULT_MODEL = {"cli": "sonnet", "api": "claude-sonnet-5-5"}
TIMEOUT_S = claude_cli.TIMEOUT_S
API_MAX_TOKENS = 16000
# Looked up in this order; the first non-empty one wins (D13).
API_KEY_VARS = ("ANTHROPIC_API_KEY", "CLAUDE_API_KEY")


class LlmError(RuntimeError):
    """The call failed, timed out, was refused, or gave no structured output."""


# The structured output, matching the schema, and the model the backend reports it used.
Answer = claude_cli.CliAnswer


# (system, prompt, schema) -> Answer
Ask = Callable[[str, str, Mapping[str, object]], Answer]


def cli_ask(
    system: str, prompt: str, schema: Mapping[str, object], model: str, effort: str | None = None
) -> Answer:
    """Asks through the `claude` CLI, blind, on the subscription (`claude_cli`), at `effort`
    (the CLI's default if None)."""
    try:
        return claude_cli.cli_ask(system, prompt, schema, model, effort)
    except AdapterError as e:
        raise LlmError(str(e)) from e


def find_api_key() -> str | None:
    """The key from the first non-empty variable in `API_KEY_VARS`, or `None`."""
    return next((os.environ[name] for name in API_KEY_VARS if os.environ.get(name)), None)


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
    system: str,
    prompt: str,
    schema: Mapping[str, object],
    model: str,
    client: Any = None,
    effort: str | None = None,
) -> Answer:
    """Asks through the Messages API, at `effort` (the API's default if None); `client` is
    for tests."""
    import anthropic

    if client is None:
        key = find_api_key()
        if key is None:
            raise LlmError(f"no API key: set {' or '.join(API_KEY_VARS)}")
        client = anthropic.Anthropic(api_key=key, timeout=TIMEOUT_S)
    output: dict[str, Any] = {"format": {"type": "json_schema", "schema": dict(schema)}}
    if effort is not None:
        output["effort"] = effort
    try:
        response = client.messages.create(
            model=model,
            max_tokens=API_MAX_TOKENS,
            system=system,
            messages=[{"role": "user", "content": prompt}],
            output_config=output,
        )
    except anthropic.AnthropicError as e:
        raise LlmError(f"{type(e).__name__}: {e}") from e
    return parse_api(response)


def make_ask(backend: str, model: str | None = None, effort: str | None = None) -> tuple[Ask, str]:
    """The ask function of `backend` bound to `model` (its default if None) and `effort`, and
    that model."""
    if backend not in BACKENDS:
        raise ValueError(f"unknown backend {backend!r}; choose one of {', '.join(BACKENDS)}")
    chosen = model or DEFAULT_MODEL[backend]
    call = cli_ask if backend == "cli" else api_ask

    def ask(system: str, prompt: str, schema: Mapping[str, object]) -> Answer:
        return call(system, prompt, schema, chosen, effort=effort)

    return ask, chosen
