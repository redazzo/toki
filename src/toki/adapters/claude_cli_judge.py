"""The `Judge` port over Claude through the `claude` CLI on the user's subscription
(`Config.judge_backend = "cli"`, D18).

The same versioned prompt, request, schema and answer checks as `claude_judge`, which owns
them (`PromptJudge`); only the transport differs. Each pair is one blind CLI call
(`claude_cli`): no tools, files or settings, and no API key, so it bills the subscription,
not the API. There is no prompt caching across calls and each call starts a CLI process,
so it is slower per pair than the API judge. Source code leaves the environment only
through this adapter, `claude_judge` or `claude_cli` (N5).
"""

import shutil
from typing import Any

from toki.adapters.claude_cli import cli_ask
from toki.adapters.claude_judge import PROMPT_VERSION, PromptJudge
from toki.adapters.files import REPOSITORY_CONFIG
from toki.model import AdapterError

RETRIES = 2  # as many as the API judge's client makes


def require_claude() -> None:
    """Raises `AdapterError`, saying how to fix it, when the `claude` command is not on the
    PATH. Runs nothing: whether Claude Code is signed in is seen only by calling it."""
    if shutil.which("claude") is None:
        raise AdapterError(
            ClaudeCliJudge.adapter,
            "the `claude` command is not on the PATH, and this config judges through it:"
            " install Claude Code and sign in, or judge through the Anthropic API instead"
            f' with judge_backend = "api" in the repository\'s {REPOSITORY_CONFIG} and'
            " ANTHROPIC_API_KEY set",
        )


class ClaudeCliJudge(PromptJudge):
    """Classifies a pair with one blind `claude -p` call.

    A missing `claude` on the PATH raises `AdapterError` when the judge is built. A call
    that fails transiently (an error result, or a non-zero exit with no output) is tried
    again up to `retries` times; any failure left raises `AdapterError`. A timeout is not
    retried, so one pair costs at most one `timeout`. A refusal raises `JudgeRefusedError`
    at once, so stage 7 drops that one pair. When `model` is a full id
    (`claude-...`), an answer from another model raises `AdapterError`, so a verdict never
    comes from a model its config does not name (N4); an alias such as `sonnet` is not
    checked.
    """

    adapter = "claude_cli_judge"

    def __init__(
        self,
        model: str,
        effort: str,
        prompt_version: str = PROMPT_VERSION,
        timeout: float = 120.0,
        retries: int = RETRIES,
    ) -> None:
        super().__init__(model, effort, prompt_version)
        require_claude()
        self._timeout = timeout
        self._retries = retries

    def _ask(self, prompt: str, schema: dict[str, Any]) -> object:
        answer = cli_ask(
            self._system, prompt, schema, self._model, self._effort, self._timeout, self._retries
        )
        if self._model.startswith("claude-") and not answer.model.startswith(self._model):
            raise AdapterError(
                self.adapter, f"asked for {self._model}, the CLI answered with {answer.model}"
            )
        return answer.data
