"""Stage 3, `embed`: block-by-block splitting, the transforms and structural features."""

import dataclasses
import os
import subprocess
import sys
from collections.abc import Sequence
from typing import Any

import numpy as np
import pytest
from conftest import Terminal, need_weights
from fakes import FakeEmbedder, FakeStore
from fixtures import cos

from toki.adapters.hf_embedder import MODELS, HuggingFaceEmbedder, batches
from toki.adapters.ts_parser import TypeScriptParser
from toki.model import (
    AdapterError,
    Config,
    ConfigError,
    FittedTransform,
    Level,
    LineRange,
    Representation,
    StageError,
    StatementNode,
    Structure,
    TransformKind,
    Unit,
    Vector,
    apply_transform,
    normalise_rows,
)
from toki.stages import embed as embed_stage
from toki.stages.embed import (
    VectorCache,
    embed,
    embed_raw,
    fit_transform,
    split,
    structure,
)
from toki.stages.prepare import prepare

CONFIG = Config(version="t")


def _unit(code: str, statements: tuple[StatementNode, ...] = ()) -> Unit:
    return Unit("src/a.ts", "f", Level.FUNCTION, LineRange(1, 9), code, statements=statements)


def _lines(n: int) -> tuple[str, tuple[StatementNode, ...]]:
    """`n` lines of four words each, with one statement node per line."""
    lines = [f"a{i} b{i} c{i} d{i}" for i in range(n)]
    code = "\n".join(lines)
    starts = [sum(len(x) + 1 for x in lines[:i]) for i in range(n)]
    nodes = tuple(
        StatementNode("expression_statement", LineRange(i + 1, i + 1), s, s + len(lines[i]))
        for i, s in enumerate(starts)
    )
    return code, nodes


# --- splitting ------------------------------------------------------------------------


def test_a_text_that_fits_is_one_piece() -> None:
    assert split("a b c", FakeEmbedder(max_tokens=3)) == ["a b c"]


def test_a_long_text_splits_into_pieces_that_fit_and_lose_nothing() -> None:
    code, nodes = _lines(10)
    e = FakeEmbedder(max_tokens=12)
    pieces = split(code, e, [n.start for n in nodes])
    assert "".join(pieces) == code
    assert all(e.count_tokens(p) <= 12 for p in pieces)
    assert len(pieces) == 4  # 40 tokens halved twice
    # Pieces start at statements.
    assert all(p.startswith("a") for p in pieces)


def test_without_breaks_line_starts_are_used_then_spaces_then_the_middle() -> None:
    e = FakeEmbedder(max_tokens=2)
    assert split("a b\nc d", e) == ["a b\n", "c d"]
    assert split("a b c d", e) == ["a b ", "c d"]
    with pytest.raises(StageError, match="one character is over"):
        split("abcd", FakeEmbedder(max_tokens=0))  # halved down to one character


def test_a_long_unit_gets_the_mean_of_its_pieces() -> None:
    code, nodes = _lines(10)
    e = FakeEmbedder(max_tokens=12)
    (row,) = embed_raw([_unit(code, nodes)], e, CONFIG)
    expected = e.embed(split(code, e, [n.start for n in nodes])).mean(axis=0)
    np.testing.assert_allclose(row, expected, rtol=1e-6)


def test_a_short_unit_is_embedded_whole() -> None:
    e = FakeEmbedder()
    raw = embed_raw([_unit("x y"), _unit("p q r")], e, CONFIG)
    np.testing.assert_array_equal(raw, e.embed(["x y", "p q r"]))
    assert raw.dtype == np.float32


class _RecordingEmbedder(FakeEmbedder):
    """Records the texts of each `embed` call; `fail_at` makes that call fail."""

    def __init__(self, variant: str = "a", fail_at: int | None = None, max_tokens: int = 512):
        super().__init__(max_tokens=max_tokens)
        self.variant, self.fail_at = variant, fail_at
        self.calls: list[list[str]] = []

    @property
    def identity(self) -> str:
        return f"rec/{self.variant}"

    def embed(self, texts: Sequence[str]) -> Vector:
        if self.fail_at == len(self.calls):
            raise RuntimeError("out of memory")
        self.calls.append(list(texts))
        return super().embed(texts)


def test_a_cache_embeds_each_text_once_and_gives_the_same_vectors() -> None:
    code, nodes = _lines(10)
    units = [_unit("x y"), _unit(code, nodes), _unit("x y"), _unit("p q r")]
    store, first = FakeStore(), _RecordingEmbedder(max_tokens=12)
    cache = VectorCache(store, first)
    raw = embed_raw(units, cache, CONFIG)
    np.testing.assert_array_equal(raw, embed_raw(units, FakeEmbedder(max_tokens=12), CONFIG))
    (texts,) = first.calls
    assert len(texts) == len(set(texts)) == cache.misses and cache.hits == 0
    # A later build embeds only the text that changed.
    again = _RecordingEmbedder(max_tokens=12)
    cache = VectorCache(store, again)
    embed_raw([*units, _unit("p q s")], cache, CONFIG)
    assert again.calls == [["p q s"]]
    assert (cache.hits, cache.misses) == (len(texts), 1)
    # Nothing to embed: no call at all.
    cache = VectorCache(store, again)
    np.testing.assert_array_equal(embed_raw(units, cache, CONFIG), raw)
    assert len(again.calls) == 1 and cache.misses == 0
    assert embed_raw([], cache, CONFIG).shape[0] == 0
    assert cache.embed([]).shape == FakeEmbedder().embed([]).shape


def test_a_cached_vector_is_not_reused_under_another_identity() -> None:
    store, other = FakeStore(), _RecordingEmbedder("b")
    VectorCache(store, _RecordingEmbedder("a")).embed(["x y"])
    VectorCache(store, other).embed(["x y"])
    assert other.calls == [["x y"]]


def test_a_stopped_build_keeps_the_chunks_it_finished(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(embed_stage, "_CACHE_CHUNK", 2)
    store, texts = FakeStore(), ["a", "b b", "c c c", "d d d d"]
    with pytest.raises(RuntimeError):
        VectorCache(store, _RecordingEmbedder(fail_at=1)).embed(texts)
    again = _RecordingEmbedder()
    out = VectorCache(store, again).embed(texts)
    assert again.calls == [["c c c", "d d d d"]]
    np.testing.assert_array_equal(out, FakeEmbedder().embed(texts))


def test_a_vector_that_is_not_finite_is_never_cached(monkeypatch: pytest.MonkeyPatch) -> None:
    store, e = FakeStore(), FakeEmbedder()
    monkeypatch.setattr(e, "embed", lambda texts: np.full((len(texts), 4), np.nan, np.float32))
    with pytest.raises(StageError, match="not a number"):
        VectorCache(store, e).embed(["x"])
    assert store.vectors == {}


def test_both_representations_sit_side_by_side() -> None:
    unit = dataclasses.replace(_unit("let a = b"), normalised="let ID1 = ID2")
    config = dataclasses.replace(CONFIG, representation=Representation.BOTH)
    e = FakeEmbedder(dim=16)
    (row,) = embed_raw([unit], e, config)
    np.testing.assert_array_equal(row, e.embed(["let a = b", "let ID1 = ID2"]).reshape(32))


def test_no_units_no_vectors() -> None:
    assert embed_raw([], FakeEmbedder(), CONFIG).shape[0] == 0


def test_hash_only_units_are_skipped() -> None:
    """ADR-0036: a hash-only unit has no vector; the rows follow the other units."""
    short = dataclasses.replace(_unit("p q"), hash_only=True)
    e = FakeEmbedder()
    raw = embed_raw([_unit("x y"), short, _unit("r s")], e, CONFIG)
    np.testing.assert_array_equal(raw, e.embed(["x y", "r s"]))
    transform = FittedTransform(TransformKind.NONE, np.zeros(raw.shape[1], np.float32))
    assert embed([short], e, CONFIG, transform).shape == (0, transform.width)


# --- transforms -----------------------------------------------------------------------


def _raw(n: int = 200, d: int = 32, seed: int = 0) -> np.ndarray:
    rng = np.random.default_rng(seed)
    # Every vector shares a large common direction: the cosine inflation to remove.
    return (rng.normal(size=(n, d)) + 5.0).astype(np.float32)


@pytest.mark.parametrize("kind", list(TransformKind))
def test_transformed_vectors_have_unit_length(kind: TransformKind) -> None:
    raw = _raw()
    t = fit_transform(raw, dataclasses.replace(CONFIG, transform=kind))
    out = apply_transform(raw, t, parts=1)
    assert out.dtype == np.float32
    np.testing.assert_allclose(np.linalg.norm(out, axis=1), 1.0, rtol=1e-5)


def test_none_only_normalises() -> None:
    raw = _raw()
    out = apply_transform(
        raw, fit_transform(raw, dataclasses.replace(CONFIG, transform=TransformKind.NONE)), parts=1
    )
    np.testing.assert_allclose(out, raw / np.linalg.norm(raw, axis=1, keepdims=True), rtol=1e-5)


@pytest.mark.parametrize("kind", [TransformKind.MEAN_CENTRE, TransformKind.WHITEN])
def test_centring_and_whitening_remove_cosine_inflation(kind: TransformKind) -> None:
    raw = _raw()
    assert cos(raw[0], raw[1]) > 0.9
    t = fit_transform(raw, dataclasses.replace(CONFIG, transform=kind))
    out = apply_transform(raw, t, parts=1)
    assert abs(float(out[0] @ out[1])) < 0.5
    assert abs(float(np.mean(out @ out.T))) < 0.05


def test_whitening_gives_unit_variance_in_the_kept_directions() -> None:
    raw = _raw()
    t = fit_transform(raw, dataclasses.replace(CONFIG, whiten_dims=8))
    assert t.matrix is not None and t.matrix.shape == (32, 8)
    unit = raw / np.linalg.norm(raw, axis=1, keepdims=True)
    cov = np.cov((unit - t.mean) @ t.matrix, rowvar=False)
    np.testing.assert_allclose(cov, np.eye(8), atol=1e-3)


def test_whitening_drops_directions_with_no_variance() -> None:
    raw = _raw(n=10, d=32)  # 10 vectors span at most 9 directions about their mean
    t = fit_transform(raw, CONFIG)
    assert t.matrix is not None and t.matrix.shape[1] <= 9
    assert np.isfinite(apply_transform(_raw(seed=1), t, parts=1)).all()


def test_the_same_code_gives_cosine_one_after_the_transform() -> None:
    e = FakeEmbedder()
    units = [_unit(f"t{i} u{i % 3} v{i % 5} w") for i in range(40)] + [_unit("t1 u1 v1 w")]
    raw = embed_raw(units, e, CONFIG)
    out = embed(units, e, CONFIG, fit_transform(raw, CONFIG))
    assert float(out[1] @ out[-1]) == pytest.approx(1.0, abs=1e-5)


@pytest.mark.parametrize("kind", list(TransformKind))
def test_both_scores_the_mean_of_the_two_cosines(kind: TransformKind) -> None:
    first, second = _raw(seed=0), _raw(seed=1) * 3.0  # halves of different scale
    joined = np.hstack([first, second])
    one = dataclasses.replace(CONFIG, transform=kind, whiten_dims=8)
    both = dataclasses.replace(one, representation=Representation.BOTH)
    out = apply_transform(joined, fit_transform(joined, both), parts=2)
    np.testing.assert_allclose(np.linalg.norm(out, axis=1), 1.0, rtol=1e-5)
    a = apply_transform(first, fit_transform(first, one), parts=1)
    b = apply_transform(second, fit_transform(second, one), parts=1)
    assert float(out[0] @ out[1]) == pytest.approx(float(a[0] @ a[1] + b[0] @ b[1]) / 2, abs=1e-5)


@pytest.mark.parametrize("kind", list(TransformKind))
def test_embed_under_both_scores_the_mean_of_the_two_cosines(kind: TransformKind) -> None:
    e = FakeEmbedder()
    units = [
        dataclasses.replace(_unit(f"t{i} u{i % 3} v{i % 5}"), normalised=f"ID{i % 4} w{i % 7}")
        for i in range(40)
    ]
    one = dataclasses.replace(CONFIG, transform=kind, whiten_dims=8)
    both = dataclasses.replace(one, representation=Representation.BOTH)
    out = embed(units, e, both, fit_transform(embed_raw(units, e, both), both))
    halves = []
    for rep in (Representation.ORIGINAL, Representation.NORMALISED):
        cfg = dataclasses.replace(one, representation=rep)
        halves.append(embed(units, e, cfg, fit_transform(embed_raw(units, e, cfg), cfg)))
    mean = sum(h[0] @ h[1] for h in halves) / 2
    assert float(out[0] @ out[1]) == pytest.approx(float(mean), abs=1e-5)


def test_normalising_no_rows_gives_no_rows() -> None:
    for parts in (1, 2):
        out = normalise_rows(np.zeros((0, 6), np.float32), parts)
        assert out.shape == (0, 6)


def test_fitting_needs_two_vectors() -> None:
    with pytest.raises(StageError, match="embed"):
        fit_transform(_raw(n=1), CONFIG)


def test_whiten_dims_must_be_positive() -> None:
    with pytest.raises(ConfigError, match="whiten_dims"):
        Config(version="t", whiten_dims=0)


# --- structural features --------------------------------------------------------------


def test_structure_of_a_typescript_function() -> None:
    source = """\
export function route(app: App, paths: string[]): number {
  const opts = { strict: true, nested: { deep: 1 } }
  let n = 0
  for (const p of paths) {
    if (p.startsWith("/")) {
      app.add(normalise(p), opts)
    } else {
      do { n++ } while (n < 3)
    }
  }
  paths.forEach((p) => { log(p) })
  return new Counter(n).value
}
"""
    fn = TypeScriptParser().parse("src/a.ts", source)[0]
    # for > if/else > do; calls: startsWith, add, normalise, forEach, log, Counter.
    assert structure(fn) == Structure(nesting_depth=3, loops=2, calls=6)


def test_a_method_declaration_is_not_a_call() -> None:
    source = """\
class A {
  run(x: number): number {
    return helper(x)
  }
}
"""
    method = TypeScriptParser().parse("src/a.ts", source)[0]
    assert structure(method) == Structure(nesting_depth=0, loops=0, calls=1)


def test_structure_of_real_units_after_prepare() -> None:
    code = "function f(a) {\n" + "  g(a)\n" * 5 + "}\n"
    (fn,) = prepare(TypeScriptParser().parse("src/a.ts", code), CONFIG)
    assert structure(fn) == Structure(nesting_depth=0, loops=0, calls=5)


# --- the Hugging Face adapter ---------------------------------------------------------


def test_the_adapter_imports_without_torch() -> None:
    code = "import sys, toki.adapters.hf_embedder; print('torch' in sys.modules)"
    out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, check=True)
    assert out.stdout.strip() == "False"


def test_the_adapter_refuses_a_model_it_has_no_spec_for() -> None:
    from toki.adapters.hf_embedder import HuggingFaceEmbedder
    from toki.model import AdapterError

    with pytest.raises(AdapterError, match="unknown model"):
        HuggingFaceEmbedder("someone/some-model")


def test_the_identity_is_known_without_loading_a_model(monkeypatch: pytest.MonkeyPatch) -> None:
    """ADR-0040, decision 7: a sweep or a reused index finds its build by its key before any
    model loads; the identity names the revision, dtype and device."""
    import transformers

    from toki import pipeline
    from toki.adapters.hf_embedder import identity_of

    def no_model(*args: object, **kwargs: object) -> None:
        raise AssertionError("no model may load")

    monkeypatch.setattr(transformers.AutoModel, "from_pretrained", no_model)
    monkeypatch.setattr(transformers.AutoTokenizer, "from_pretrained", no_model)
    model = "Qwen/Qwen3-Embedding-0.6B"
    cpu, gpu = identity_of(model, "cpu"), identity_of(model, "cuda")
    assert MODELS[model].revision in cpu and "/float32/cpu/" in cpu and "/bfloat16/cuda/" in gpu
    assert pipeline.embedder_identity(Config("v")) == identity_of(Config("v").embedding_model)


def test_an_empty_instruction_leaves_the_identity_as_it_was() -> None:
    """The stores of configs with no instruction (v0-v3) hold vectors and builds under these
    strings: they must not change (ADR-0040, decision 1)."""
    from toki.adapters.hf_embedder import identity_of

    head = "hf:Qwen/Qwen3-Embedding-0.6B@97b0c614be4d77ee51c0cef4e5f07c00f9eb65b3"
    feed = "()('<|endoftext|>',)/last"
    assert identity_of("Qwen/Qwen3-Embedding-0.6B", "cpu") == f"{head}/float32/cpu/{feed}"
    assert identity_of("Qwen/Qwen3-Embedding-0.6B", "cuda") == f"{head}/bfloat16/cuda/{feed}"


# The instruction the instruction experiment measured, and its identity's suffix (its log, Arms).
E4_TASK = "Given a piece of code, retrieve code that implements the same behaviour"
E4_SUFFIX = "+instruct-30efc0352efa0305"
QWEN3 = "Qwen/Qwen3-Embedding-0.6B"


class _CharTokenizer:
    """One token per character: enough to see what the adapter tokenises."""

    unk_token_id = 0
    pad_token_id = 1

    def __init__(self) -> None:
        self.encoded: list[str] = []

    def convert_tokens_to_ids(self, token: str) -> int:
        return 2

    def encode(self, text: str, **kwargs: object) -> list[int]:
        self.encoded.append(text)
        return [ord(c) for c in text]


class _NoModel:
    config = dataclasses.make_dataclass("C", [("hidden_size", int, 4)])()

    def to(self, device: str) -> "_NoModel":
        return self

    def eval(self) -> "_NoModel":
        return self


def _stub_embedder(monkeypatch: pytest.MonkeyPatch, instruction: str) -> HuggingFaceEmbedder:
    """A Qwen3 `HuggingFaceEmbedder` on the CPU over a character tokenizer and no model."""
    import transformers

    tokenizer = _CharTokenizer()
    monkeypatch.setattr(transformers.AutoTokenizer, "from_pretrained", lambda *a, **k: tokenizer)
    monkeypatch.setattr(transformers.AutoModel, "from_pretrained", lambda *a, **k: _NoModel())
    return HuggingFaceEmbedder(QWEN3, device="cpu", instruction=instruction)


def test_an_instruction_goes_in_front_of_every_text_as_one_string(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A2: the model card's format, tokenised as one string, counted and fed alike."""
    e: Any = _stub_embedder(monkeypatch, E4_TASK)
    front = f"Instruct: {E4_TASK}\nQuery:"
    assert e.count_tokens("x = 1") == len(front + "x = 1")
    assert e._tokenizer.encoded == [front + "x = 1"]
    fed: list[list[int]] = []

    def forward(seqs: list[list[int]]) -> Vector:
        fed.extend(seqs)
        return np.zeros((len(seqs), 4), np.float32)

    monkeypatch.setattr(e, "_forward", forward)
    e.embed(["a", "bc"])
    end = e._suffix
    assert sorted(fed) == sorted([[ord(c) for c in front + t] + end for t in ("a", "bc")])
    # The instruction counts against the input length: a text that fits bare may not fit.
    with pytest.raises(AdapterError, match="toki splits longer code"):
        e.embed(["y" * (e.max_tokens - len(front) + 1)])
    with pytest.raises(AdapterError, match="no node vectors with an instruction"):
        e.embed_nodes("a = 1", [(0, 5)])


def test_no_instruction_feeds_the_bare_text(monkeypatch: pytest.MonkeyPatch) -> None:
    e: Any = _stub_embedder(monkeypatch, "")
    assert e.count_tokens("x = 1") == 5 and e._tokenizer.encoded == ["x = 1"]
    assert "+instruct-" not in e.identity


def test_the_identity_names_the_instruction_as_the_experiment_did(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A3: the adapter, `identity_of`, `embedder_identity` and `build_key` carry the suffix the
    instruction experiment's arm had, without loading a model."""
    from experiments.instructed_embedder import identity_suffix
    from experiments.instruction_check import INSTRUCTION
    from toki import pipeline
    from toki.adapters.hf_embedder import identity_of

    assert INSTRUCTION == E4_TASK
    assert identity_suffix(E4_TASK) == E4_SUFFIX
    plain = identity_of(QWEN3, "cpu")
    assert identity_of(QWEN3, "cpu", E4_TASK) == plain + E4_SUFFIX
    assert identity_of(QWEN3, "cpu", "another task").startswith(plain + "+instruct-")
    assert identity_of(QWEN3, "cpu", "another task") != plain + E4_SUFFIX
    assert _stub_embedder(monkeypatch, E4_TASK).identity == plain + E4_SUFFIX
    config = Config("v", embedding_model=QWEN3, embedding_instruction=E4_TASK)
    assert pipeline.embedder_identity(config) == identity_of(QWEN3, None, E4_TASK)
    assert pipeline.embedder_identity(config).endswith(E4_SUFFIX)
    assert pipeline.build_key(config).embedder == pipeline.embedder_identity(config)


def test_the_pipeline_refuses_an_embedder_without_the_config_instruction() -> None:
    """An embedder built without `instruction=` under an instructed config would embed bare
    text under that config's version: the pipeline refuses it before it embeds."""
    from types import SimpleNamespace

    from toki import pipeline
    from toki.adapters.hf_embedder import identity_of

    config = Config("v", embedding_model=QWEN3, embedding_instruction=E4_TASK)
    bare: Any = SimpleNamespace(name=QWEN3, identity=identity_of(QWEN3, "cpu"))
    instructed: Any = SimpleNamespace(name=QWEN3, identity=identity_of(QWEN3, "cpu", E4_TASK))
    with pytest.raises(StageError, match=r"does not carry Config\.embedding_instruction"):
        pipeline._check_embedder(bare, config)
    pipeline._check_embedder(instructed, config)
    pipeline._check_embedder(bare, Config("v", embedding_model=QWEN3))


def test_a_model_with_no_instruction_format_refuses_an_instruction() -> None:
    """A4: from the constructor and from `identity_of`, before any model loads."""
    from toki.adapters.hf_embedder import HuggingFaceEmbedder, identity_of

    unixcoder = "microsoft/unixcoder-base"
    with pytest.raises(AdapterError, match="takes no instruction"):
        HuggingFaceEmbedder(unixcoder, instruction=E4_TASK)
    with pytest.raises(AdapterError, match="takes no instruction"):
        identity_of(unixcoder, "cpu", E4_TASK)
    assert "+instruct-" not in identity_of(unixcoder, "cpu", "")


def test_make_embedder_hands_the_config_instruction_to_the_adapter(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from toki import pipeline
    from toki.adapters import hf_embedder

    made: list[dict[str, object]] = []

    class Spy:
        def __init__(self, model: str, **kwargs: object) -> None:
            made.append({"model": model, **kwargs})

    monkeypatch.setattr(hf_embedder, "HuggingFaceEmbedder", Spy)
    pipeline.make_embedder(Config("v", embedding_model=QWEN3, embedding_instruction=E4_TASK))
    pipeline.make_embedder(Config("v", embedding_model=QWEN3))
    assert [m["instruction"] for m in made] == [E4_TASK, ""]


@pytest.mark.models
def test_the_adapter_embeds_an_instruction_as_the_experiment_did() -> None:
    """A2: the adapter's vectors and identity equal the experiment wrapper's, on two texts in
    no dataset."""
    need_weights(QWEN3)
    from experiments.instructed_embedder import InstructedEmbedder
    from toki.adapters.hf_embedder import HuggingFaceEmbedder

    texts = [
        "def area(w, h):\n    if w < 0 or h < 0:\n        raise ValueError(w, h)\n    return w * h",
        "function shout(s: string) { return s.trim().toUpperCase() + '!' }",
    ]
    plain = HuggingFaceEmbedder(QWEN3)
    wrapped = InstructedEmbedder(plain, E4_TASK)
    built = HuggingFaceEmbedder(QWEN3, instruction=E4_TASK)
    assert built.identity == wrapped.identity and built.identity.endswith(E4_SUFFIX)
    assert [built.count_tokens(t) for t in texts] == [wrapped.count_tokens(t) for t in texts]
    np.testing.assert_array_equal(built.embed(texts), wrapped.embed(texts))
    assert cos(built.embed(texts)[0], plain.embed(texts)[0]) < 0.9999  # it did change


def test_a_missing_model_package_says_the_install_is_broken_and_how_to_repair_it(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from toki.adapters.hf_embedder import HuggingFaceEmbedder
    from toki.model import AdapterError

    monkeypatch.setitem(sys.modules, "torch", None)  # makes `import torch` raise ImportError
    with pytest.raises(AdapterError) as e:
        HuggingFaceEmbedder()
    message = str(e.value)
    assert "torch is not installed" in message
    assert "install is incomplete" in message
    assert "uv tool install --reinstall git+https://" in message
    # The checkout's command comes second, for the developer; no extra or group is named.
    assert message.index("uv tool install") < message.index("`uv sync`")
    assert "toki[" not in message and "--group" not in message


@pytest.mark.models
def test_progress_bars_are_off_when_stderr_is_not_a_terminal() -> None:
    # A coding session captures stderr, where bars are noise. With the Hub's variable
    # set to keep its bars on, the Hub warns instead of switching them off: no warning either.
    need_weights("microsoft/unixcoder-base")
    code = (
        "from transformers.utils import logging\n"
        "from toki.adapters.hf_embedder import HuggingFaceEmbedder\n"
        "HuggingFaceEmbedder()\n"
        "print(logging.is_progress_bar_enabled())"
    )
    # On the CPU: the models earlier tests loaded can fill a small GPU.
    env = {**os.environ, "HF_HUB_DISABLE_PROGRESS_BARS": "0", "CUDA_VISIBLE_DEVICES": ""}
    out = subprocess.run(
        [sys.executable, "-c", code], capture_output=True, text=True, check=True, env=env
    )
    assert out.stdout.strip() == "False"
    assert "Cannot disable" not in out.stderr


def test_progress_bars_stay_on_in_a_terminal(monkeypatch: pytest.MonkeyPatch) -> None:
    import transformers
    from transformers.utils import logging as hf_logging

    from toki.adapters.hf_embedder import HuggingFaceEmbedder
    from toki.model import AdapterError

    def no_model(*args: object, **kwargs: object) -> None:
        raise OSError("not loaded in this test")

    was_on = hf_logging.is_progress_bar_enabled()
    hf_logging.enable_progress_bar()
    monkeypatch.setattr(sys, "stderr", Terminal())
    monkeypatch.setattr(transformers.AutoTokenizer, "from_pretrained", no_model)
    try:
        with pytest.raises(AdapterError, match="cannot load"):
            HuggingFaceEmbedder()  # the switch comes before the model loads
        assert hf_logging.is_progress_bar_enabled()
    finally:
        if not was_on:
            hf_logging.disable_progress_bar()


@pytest.mark.models
@pytest.mark.parametrize("model", ["Qwen/Qwen3-Embedding-0.6B", "Alibaba-NLP/gte-modernbert-base"])
def test_the_e4_models_embed_code(model: str) -> None:
    need_weights(model)
    from toki import pipeline
    from toki.adapters.hf_embedder import HuggingFaceEmbedder

    e = HuggingFaceEmbedder(model)
    a = "function sum(xs: number[]) { let s = 0; for (const x of xs) s += x; return s }"
    b = "function total(values: number[]) { let t = 0; for (const v of values) t += v; return t }"
    c = "function greet(name: string) { console.log(`hello ${name}`) }"
    assert MODELS[model].revision in e.identity and e.device in e.identity
    assert ("bfloat16" in e.identity) == (MODELS[model].bf16 and e.device.startswith("cuda"))
    assert e.identity == pipeline.embedder_identity(Config("v", embedding_model=model))
    v = e.embed([a, b, c])
    alone = e.embed([a])[0]
    assert v.shape[0] == 3 and v.dtype == np.float32 and e.max_tokens > 2000
    assert cos(v[0], v[1]) > cos(v[0], v[2])
    assert cos(alone, v[0]) > 0.999  # padding in a batch does not move a vector (bf16 noise)


def test_batches_group_similar_lengths_within_both_limits() -> None:
    ids = [[0] * n for n in (5, 1, 3, 1, 9)]
    # Sorted by length (1, 3, 4, 0, 2); at most 3 texts and 12 padded tokens (2 specials each).
    assert batches(ids, 2, 3, 12) == [[1, 3], [2], [0], [4]]
    assert batches(ids, 0, 2, 1000) == [[1, 3], [2, 0], [4]]
    assert batches([[0] * 50], 2, 3, 12) == [[0]]  # one text even over the token budget
    assert batches([], 2, 3, 12) == []


@pytest.mark.models
def test_unixcoder_embeds_code(unixcoder) -> None:  # type: ignore[no-untyped-def]
    from toki.model import AdapterError
    from toki.ports import Embedder

    assert isinstance(unixcoder, Embedder)
    assert unixcoder.max_tokens == 1020
    a = "function sum(xs: number[]) { let s = 0; for (const x of xs) s += x; return s }"
    b = "function total(values: number[]) { let t = 0; for (const v of values) t += v; return t }"
    c = "function greet(name: string) { console.log(`hello ${name}`) }"
    v = unixcoder.embed([a, b, c, a])
    assert v.shape == (4, 768) and v.dtype == np.float32
    assert cos(v[0], v[3]) == pytest.approx(1.0, abs=1e-4)
    assert cos(v[0], v[1]) > cos(v[0], v[2])
    with pytest.raises(AdapterError, match="split"):
        unixcoder.embed(["x " * 2000])
