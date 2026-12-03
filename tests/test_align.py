"""Stage 6, `align`: Smith-Waterman over node vectors, and the UniXcoder `embed_nodes`."""

from collections.abc import Sequence
from dataclasses import replace

import numpy as np
import pytest
from fakes import FakeEmbedder
from fixtures import cos

from yotadiff.model import (
    Config,
    FittedTransform,
    Level,
    LineRange,
    MatchedRange,
    Pair,
    Proof,
    ProofForm,
    RangeSource,
    Scores,
    StageError,
    StatementNode,
    TransformKind,
    Unit,
)
from yotadiff.stages.align import align, normalised_score, smith_waterman

D = 64
CONFIG = Config(version="t", alignment_tau=0.5, gap_open=1.0, gap_extend=0.5)


def _basis(*ks: int) -> np.ndarray:
    """Rows of the identity: mutually orthogonal node vectors, cosine 1 with themselves."""
    return np.eye(D, dtype=np.float32)[list(ks)]


def _score(a: np.ndarray, b: np.ndarray, config: Config = CONFIG) -> float:
    return normalised_score(a, b, config)[0]


# --- smith_waterman and the normalised score, on hand-built sequences ----------------------


def test_identical_sequences_score_one_and_align_end_to_end() -> None:
    a = _basis(0, 1, 2, 3, 4)
    score, found = normalised_score(a, a.copy(), CONFIG)
    assert score == pytest.approx(1.0)
    assert found.a == (0, 4) and found.b == (0, 4)


def test_a_partial_clone_aligns_only_the_cloned_run() -> None:
    clone = _basis(0, 1, 2, 3)
    host = _basis(10, 11, 12, 0, 1, 2, 3, 13, 14)  # the clone sits inside unrelated nodes
    score, found = normalised_score(clone, host, CONFIG)
    assert score == pytest.approx(1.0)  # normalised by the shorter (the clone)
    assert found.a == (0, 3) and found.b == (3, 6)
    # Either way round
    _, back = normalised_score(host, clone, CONFIG)
    assert back.a == (3, 6) and back.b == (0, 3)


def test_unrelated_sequences_score_zero_with_no_range() -> None:
    score, found = normalised_score(_basis(0, 1, 2, 3, 4), _basis(10, 11, 12, 13, 14), CONFIG)
    assert score == 0.0 and found.a is None and found.b is None


def test_random_sequences_score_near_zero_with_at_most_a_tiny_range() -> None:
    rng = np.random.default_rng(0)
    a = rng.normal(size=(12, D)).astype(np.float32)
    b = rng.normal(size=(15, D)).astype(np.float32)
    score, found = normalised_score(a, b, Config(version="t", alignment_tau=0.3))
    assert score < 0.1
    if found.a is not None and found.b is not None:
        assert found.a[1] - found.a[0] <= 1 and found.b[1] - found.b[0] <= 1


def test_a_short_gap_is_bridged_and_a_long_one_is_not() -> None:
    a = _basis(0, 1, 2, 3, 4, 5)
    # One inserted node: six matches (6 x 0.5) less one gap opening (1.0) beats three alone.
    one = smith_waterman(a, _basis(0, 1, 2, 20, 3, 4, 5), 0.5, 1.0, 0.5)
    assert one.score == pytest.approx(2.0)
    assert one.a == (0, 5) and one.b == (0, 6)
    assert _score(a, _basis(0, 1, 2, 20, 3, 4, 5)) == pytest.approx(2.0 / 3.0)
    # Three inserted nodes cost 1.0 + 2 x 0.5 = 2.0, more than the three matches they join.
    three = smith_waterman(a, _basis(0, 1, 2, 20, 21, 22, 3, 4, 5), 0.5, 1.0, 0.5)
    assert three.score == pytest.approx(1.5)
    assert three.a == (0, 2) and three.b == (0, 2)


def test_gaps_are_affine_a_longer_gap_costs_less_per_node() -> None:
    a = _basis(0, 1, 2, 3, 4, 5, 6, 7)
    b = _basis(0, 1, 2, 3, 20, 21, 22, 4, 5, 6, 7)
    # Affine: 8 x 0.5 - (1.0 + 2 x 0.25) = 2.5 > 2.0 (four matches alone): bridged.
    affine = smith_waterman(a, b, 0.5, 1.0, 0.25)
    assert affine.score == pytest.approx(2.5) and affine.b == (0, 10)
    # Linear (open = extend = 1.0) at the same opening cost: 3.0 for the gap, not bridged.
    linear = smith_waterman(a, b, 0.5, 1.0, 1.0)
    assert linear.score == pytest.approx(2.0) and linear.b in ((0, 3), (7, 10))


def test_without_tau_weak_similarity_spans_end_to_end() -> None:
    """Why τ matters: raw cosine is positive for nearly every pair of code vectors, so with
    τ = 0 every node adds to the score and the alignment spans both units. A τ above that
    background cosine makes the same pair score nothing."""
    common = np.ones(D, np.float32) / np.sqrt(D)
    a = np.stack([common + v for v in _basis(0, 1, 2, 3, 4)])
    b = np.stack([common + v for v in _basis(10, 11, 12, 13, 14, 15, 16)])
    cos = float(a[0] @ b[0] / np.linalg.norm(a[0]) / np.linalg.norm(b[0]))
    assert 0.4 < cos < 0.6  # nodes unrelated but for the shared direction
    loose, found = normalised_score(a, b, Config(version="t", alignment_tau=0.0))
    assert found.a == (0, 4) and found.b is not None and found.b[1] - found.b[0] == 4
    assert loose == pytest.approx(cos, abs=1e-6)  # five matches of `cos` over five of 1.0
    assert _score(a, b, Config(version="t", alignment_tau=0.6)) == 0.0


def test_empty_sequences_and_tau_one_score_zero() -> None:
    empty = np.zeros((0, D), np.float32)
    assert _score(empty, _basis(0, 1)) == 0.0
    assert smith_waterman(empty, _basis(0), 0.5, 1.0, 0.5).a is None
    assert _score(_basis(0, 1), _basis(0, 1), Config(version="t", alignment_tau=1.0)) == 0.0


def test_the_dp_matches_a_plain_python_reference() -> None:
    rng = np.random.default_rng(3)
    for _ in range(20):
        a = rng.normal(size=(rng.integers(1, 9), 8)).astype(np.float32)
        b = rng.normal(size=(rng.integers(1, 9), 8)).astype(np.float32)
        expected = _reference_score(a, b, 0.1, 0.4, 0.2)
        assert smith_waterman(a, b, 0.1, 0.4, 0.2).score == pytest.approx(expected, abs=1e-6)


def _reference_score(a: np.ndarray, b: np.ndarray, tau: float, go: float, ge: float) -> float:
    """Gotoh's recurrences cell by cell, the obvious way."""
    an = a / np.linalg.norm(a, axis=1, keepdims=True)
    bn = b / np.linalg.norm(b, axis=1, keepdims=True)
    n, m = len(a), len(b)
    inf = float("-inf")
    h = [[0.0] * (m + 1) for _ in range(n + 1)]
    e = [[inf] * (m + 1) for _ in range(n + 1)]
    f = [[inf] * (m + 1) for _ in range(n + 1)]
    best = 0.0
    for i in range(1, n + 1):
        for j in range(1, m + 1):
            e[i][j] = max(h[i][j - 1] - go, e[i][j - 1] - ge)
            f[i][j] = max(h[i - 1][j] - go, f[i - 1][j] - ge)
            match = h[i - 1][j - 1] + float(an[i - 1] @ bn[j - 1]) - tau
            h[i][j] = max(0.0, match, e[i][j], f[i][j])
            best = max(best, h[i][j])
    return best


# --- the stage, with the fake embedder -----------------------------------------------------


class _CountingEmbedder(FakeEmbedder):
    def __init__(self) -> None:
        super().__init__(dim=FAKE_D)
        self.calls = 0

    def embed_nodes(self, text: str, spans: Sequence[tuple[int, int]]) -> np.ndarray:
        self.calls += 1
        return super().embed_nodes(text, spans)


def _unit(symbol: str, first_line: int, statements: list[str]) -> Unit:
    """A unit with one statement node per line, starting at `first_line`."""
    code, nodes, offset = "", [], 0
    for k, text in enumerate(statements):
        line = first_line + k
        nodes.append(StatementNode("expression", LineRange(line, line), offset, offset + len(text)))
        code += text + "\n"
        offset += len(text) + 1
    lines = LineRange(first_line, first_line + max(len(statements), 1) - 1)
    return Unit("src/a.ts", symbol, Level.FUNCTION, lines, code, statements=tuple(nodes))


# Wide enough that the fake's hashed buckets do not collide for the words used here.
FAKE_D = 1024
NO_TRANSFORM = FittedTransform(TransformKind.NONE, np.zeros(FAKE_D, np.float32))
CLONE = ["alpha beta", "gamma delta", "epsilon zeta", "eta theta"]


def _pair(new: Unit, match: Unit) -> Pair:
    return Pair(new, match, Scores(embedding_cosine=0.8))


def test_align_sets_the_score_and_the_matched_lines() -> None:
    new = _unit("f", 10, CLONE)
    match = _unit("g", 100, ["one two", "three four", *CLONE, "five six"])
    (out,) = align([_pair(new, match)], FakeEmbedder(dim=FAKE_D), NO_TRANSFORM, CONFIG)
    assert out.scores.embedding_cosine == 0.8
    assert out.scores.alignment == pytest.approx(1.0)
    assert out.matched_ranges == (MatchedRange(LineRange(10, 13), LineRange(102, 105)),)
    assert out.ranges_source is RangeSource.ALIGNMENT
    assert out.new is new and out.match is match


def test_align_passes_a_proven_pair_unchanged() -> None:
    """ADR-0017, decision 9: its ranges are the proof's; its units are not embedded."""
    new = _unit("f", 10, CLONE)
    match = _unit("g", 100, ["one two", *CLONE])
    proof_ranges = (MatchedRange(LineRange(10, 13), LineRange(101, 104)),)
    proven = replace(
        _pair(new, match),
        scores=Scores(None),
        matched_ranges=proof_ranges,
        ranges_source=RangeSource.PROOF,
        proof=Proof(ProofForm.RENAMED, 1, proof_ranges[0], (("one", "two"),)),
    )
    embedder = _CountingEmbedder()
    assert align([proven], embedder, NO_TRANSFORM, CONFIG) == (proven,)
    assert embedder.calls == 0


def test_align_gives_no_range_for_an_unrelated_pair_and_keeps_it() -> None:
    new = _unit("f", 1, CLONE)
    other = _unit("g", 1, ["one two", "three four", "five six", "seven eight"])
    (out,) = align([_pair(new, other)], FakeEmbedder(dim=FAKE_D), NO_TRANSFORM, CONFIG)
    assert out.scores.alignment == 0.0
    assert out.matched_ranges == () and out.ranges_source is RangeSource.ALIGNMENT


def test_align_embeds_each_unit_once_and_keeps_pair_order() -> None:
    new = _unit("f", 1, CLONE)
    a, b = _unit("a", 1, CLONE), _unit("b", 50, ["x y", *CLONE])
    embedder = _CountingEmbedder()
    out = align([_pair(new, a), _pair(new, b)], embedder, NO_TRANSFORM, CONFIG)
    assert [p.match.symbol for p in out] == ["a", "b"]
    assert embedder.calls == 3


def test_align_puts_node_vectors_through_the_transform() -> None:
    new = _unit("f", 1, CLONE)
    # A transform that sends every vector to the same direction makes any pair a full match.
    collapse = FittedTransform(
        TransformKind.WHITEN, np.zeros(FAKE_D, np.float32), np.ones((FAKE_D, 1), np.float32)
    )
    other = _unit("g", 1, ["one two", "three four", "five six", "seven eight"])
    (out,) = align([_pair(new, other)], FakeEmbedder(dim=FAKE_D), collapse, CONFIG)
    assert out.scores.alignment == pytest.approx(1.0)


def test_align_scores_a_unit_without_statements_zero() -> None:
    pair = _pair(_unit("f", 1, []), _unit("g", 1, CLONE))
    (out,) = align([pair], FakeEmbedder(dim=FAKE_D), NO_TRANSFORM, CONFIG)
    assert out.scores.alignment == 0.0 and out.matched_ranges == ()


def test_align_refuses_a_transform_of_another_width() -> None:
    wide = FittedTransform(TransformKind.NONE, np.zeros(2 * FAKE_D, np.float32))
    with pytest.raises(StageError, match="align"):
        pair = _pair(_unit("f", 1, CLONE), _unit("g", 1, CLONE))
        align([pair], FakeEmbedder(FAKE_D), wide, CONFIG)


# --- the UniXcoder adapter ------------------------------------------------------------------


@pytest.mark.models
def test_unixcoder_embeds_nodes_in_context(unixcoder) -> None:  # type: ignore[no-untyped-def]
    code = "function f(xs) {\n  let s = 0;\n  for (const x of xs) s += x;\n  return s;\n}"
    spans = [(code.index(t), code.index(t) + len(t)) for t in ("let s = 0;", "return s;")]
    v = unixcoder.embed_nodes(code, [*spans, (0, 0)])
    assert v.shape == (3, 768) and v.dtype == np.float32
    assert not v[2].any()  # an empty span has no tokens
    again = unixcoder.embed_nodes(code, spans)
    assert np.allclose(v[:2], again, atol=1e-4)
    # Context counts: the same statement in another function gets another vector.
    other = "function g(name) {\n  let s = 0;\n  console.log(name);\n}"
    o = unixcoder.embed_nodes(other, [(other.index("let s"), other.index("let s") + 10)])
    assert 0.5 < cos(v[0], o[0]) < 0.9999


@pytest.mark.models
def test_unixcoder_embeds_nodes_of_a_text_longer_than_the_model(unixcoder) -> None:  # type: ignore[no-untyped-def]
    lines = [f"  total = total + values[{i}] * weights[{i}];" for i in range(300)]
    code = "function f(values, weights) {\n  let total = 0;\n" + "\n".join(lines) + "\n}"
    assert unixcoder.count_tokens(code) > unixcoder.max_tokens
    spans = [(code.index(t), code.index(t) + len(t)) for t in lines]
    v = unixcoder.embed_nodes(code, spans)
    assert v.shape == (300, 768) and np.all(np.linalg.norm(v, axis=1) > 0)
