"""The `Judge` port over Claude through the `claude` CLI on the user's subscription
(`Config.judge_backend = "cli"`, D18).

The same versioned prompt, request, schema and answer checks as `claude_judge`, which owns
them (`PromptJudge`); only the transport differs. Each pair is one blind CLI call
(`claude_cli`): no tools, files or settings, and no API key, so it bills the subscription,
not the API. There is no
prompt caching across calls and each call starts a CLI process, so it is slower per pair than
the API judge. Source code leaves the environment only through this adapter, `claude_judge`
or `claude_cli` (N5).
"""

import shutil
from typing import Any

from yotadiff.adapters.claude_cli import cli_ask
from yotadiff.adapters.claude_judge import PROMPT_VERSION, PromptJudge
from yotadiff.model import AdapterError


class ClaudeCliJudge(PromptJudge):
    """Classifies a pair with one blind `claude -p` call.

    A missing `claude` on the PATH raises `AdapterError` when the judge is built. Every
    failure of a call raises `AdapterError`; a refusal raises `JudgeRefusedError`, so stage 7
    drops that one pair.
    """

    adapter = "claude_cli_judge"

    def __init__(
        self,
        model: str,
        effort: str,
        prompt_version: str = PROMPT_VERSION,
        timeout: float = 120.0,
    ) -> None:
        super().__init__(model, effort, prompt_version)
        if shutil.which("claude") is None:
            raise AdapterError(self.adapter, "no `claude` CLI on the PATH")
        self._timeout = timeout

    def _ask(self, prompt: str, schema: dict[str, Any]) -> object:
        answer = cli_ask(self._system, prompt, schema, self._model, self._effort, self._timeout)
        return answer.data
