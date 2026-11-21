from collections.abc import Callable

from yotadiff.model import Confidence, Judgement, Pair, Verdict


class FakeJudge:
    """Answers with `decide(pair)`, or a fixed `not_similar` at low confidence.

    `calls` lists the pairs asked about, in order; `asks` the `(verdicts, want_ranges)` each
    call passed. `prompt_version` is settable, so a test can match its `Config`.
    """

    def __init__(
        self, decide: Callable[[Pair], Judgement] | None = None, prompt_version: str = "fake-p1"
    ) -> None:
        self.decide = decide
        self.calls: list[Pair] = []
        self.asks: list[tuple[frozenset[Verdict], bool]] = []
        self._prompt_version = prompt_version

    @property
    def prompt_version(self) -> str:
        return self._prompt_version

    def classify(self, pair: Pair, verdicts: frozenset[Verdict], want_ranges: bool) -> Judgement:
        self.calls.append(pair)
        self.asks.append((verdicts, want_ranges))
        if self.decide is not None:
            return self.decide(pair)
        return Judgement(Verdict.NOT_SIMILAR, Confidence.LOW, "", "fake judge default")
