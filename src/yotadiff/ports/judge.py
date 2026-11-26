"""The `Judge` port: the LLM that classifies a pair (stage 7, F7)."""

from typing import Protocol, runtime_checkable

from yotadiff.model import Judgement, Pair, Verdict


@runtime_checkable
class Judge(Protocol):
    """The LLM judge. A failure of its service raises `AdapterError`; a refusal of one pair
    raises `JudgeRefusedError` (a subclass)."""

    @property
    def prompt_version(self) -> str:
        """The version of the prompt, recorded in `Config.prompt_version` (N4)."""
        ...

    def classify(self, pair: Pair, verdicts: frozenset[Verdict], want_ranges: bool) -> Judgement:
        """Classify `pair` into one of `verdicts`.

        With `want_ranges` (alignment off), the judgement carries matched line ranges; the
        `judge` stage checks they lie within both units (N3). When one of them cannot exist (below
        line 1, or ending before it starts), the judgement carries none and its
        `failed_guardrail` is `RANGE_IMPOSSIBLE`.
        """
        ...
