"""The Anthropic API key, looked up the same way by every adapter and script that calls the
API (D13): `ANTHROPIC_API_KEY`, or `CLAUDE_API_KEY` when that is missing or empty."""

import os

from toki.adapters.files import REPOSITORY_CONFIG
from toki.model import AdapterError

# Looked up in this order; the first non-empty one wins.
API_KEY_VARS = ("ANTHROPIC_API_KEY", "CLAUDE_API_KEY")


def find_api_key() -> str | None:
    """The key from the first non-empty variable in `API_KEY_VARS`, or `None`."""
    return next((os.environ[name] for name in API_KEY_VARS if os.environ.get(name)), None)


def api_key(adapter: str) -> str:
    """The key `find_api_key` finds. Raises `AdapterError` for `adapter` when there is none."""
    key = find_api_key()
    if key is None:
        first, *rest = API_KEY_VARS
        raise AdapterError(
            adapter,
            f"no Anthropic API key: {first} is not set (nor {', '.join(rest)}); set it to your"
            ' key, or judge through Claude Code instead with judge_backend = "cli" in the'
            f" repository's {REPOSITORY_CONFIG}",
        )
    return key
