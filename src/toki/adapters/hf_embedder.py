"""The `Embedder` port over local Hugging Face models: UniXcoder, Qwen3-Embedding-0.6B and
gte-modernbert-base (E4, D8, D25).

torch and transformers are the package's `local` extra, and are imported only when an
embedder is built, so every command that embeds nothing starts without loading them. The weights
download to the Hugging Face cache on first use, never into the repository.

Each model is a `ModelSpec` in `MODELS`: the special tokens around the code, the input
length, how token states are pooled into one vector, and a pinned revision. Every model is
natively supported by transformers, so none loads code from its repository (D25). A model
not in `MODELS` is refused.

A text is encoded between the model's specials (UniXcoder's encoder-only input is
`<s> <encoder-only> </s> code </s>`), and pooled as its authors pool: the mean of the last
layer's token states (UniXcoder), the first token's state (gte-modernbert, `[CLS]`) or the
last token's (Qwen3, its end-of-text token). Vectors are raw: not normalised, not
transformed (stage 3 does both).

A text gets no instruction unless the config sets one (`Config.embedding_instruction`). With
one, every text, the index's and the checked code's alike, is the instruction in the model's
format (`ModelSpec.instruction_format`; Qwen3's is `Instruct: {task}\\nQuery:`, from its model
card) followed by the code, tokenised as one string: `count_tokens` counts the instruction,
so stage 3 splits a long unit with it in place and every piece carries it. The identity then
ends `+instruct-` and the hash of what goes in front of a text (ADR-0022's amendment of
2026-12-08). A model with no format refuses an instruction, and `embed_nodes` refuses to run
with one: its spans are offsets into the bare text.

`embed_nodes` gives alignment (stage 6) one vector per statement node (D9): the mean of the
last-layer states of the tokens that start inside the node's span, from one pass over the
whole unit, so each node keeps its context (left context only, in Qwen3's causal model).
"""

import hashlib
import sys
import warnings
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any, Literal

import numpy as np
import numpy.typing as npt

from toki.model import AdapterError, Vector, first_sentence, words_of

_NAME = "hf_embedder"
# What to do when torch or transformers is missing. They are the `local` extra, which an
# install for hosted models leaves out; the installed tool's step comes first, since
# `uv sync` means nothing outside a checkout.
INSTALL_HINT = (
    "this install has no packages for a local model; add them: "
    "`curl -LsSf https://raw.githubusercontent.com/redazzo/toki/main/install.sh"
    " | sh -s -- --local` (in a checkout: `uv sync`), or name a hosted model in the config"
)
# What to try when a model or a file it needs cannot be fetched from Hugging Face.
DOWNLOAD_HINT = (
    "the first run downloads it from Hugging Face, so check the network connection and the"
    " free disk space, then run it again"
)


def too_long(tokens: int, limit: int) -> str:
    """The message for a text over the embedding model's input, which stage 3 should have
    split: a bug, not something a person can fix."""
    return (
        f"code of {tokens} tokens is over the {limit} the embedding model takes in one text,"
        " though toki splits longer code before it embeds it; please report it"
    )


def model_failed(error: BaseException, device: str) -> str:
    """The message for the embedding model failing to load or run on `device`: out of memory
    (several runs at once share one GPU), with its step, or what it said, as a bug."""
    where = "GPU" if device.startswith("cuda") else "CPU"
    if "out of memory" in str(error).lower():
        return (
            f"the embedding model ran out of memory on the {where}; another toki run or"
            " program may be using it: run one check, index or sweep at a time, then run"
            " it again"
        )
    return f"the embedding model failed on the {where}: {words_of(error)}; please report it"


@dataclass(frozen=True, slots=True)
class ModelSpec:
    """How one model is loaded, fed and pooled."""

    prefix: tuple[str, ...]  # special tokens before the code
    suffix: tuple[str, ...]  # special tokens after it
    positions: int  # the longest input, specials included
    revision: str  # a pinned commit of the model's repository; part of `identity`
    pooling: Literal["mean", "first", "last"] = "mean"
    bf16: bool = False  # run in bfloat16 on a GPU, to fit its memory
    # The most padded tokens in one batch (texts times the longest), to fit a 4 GB GPU
    batch_tokens: int = 16 * 1024
    # What goes in front of a text when the config sets an instruction, `{task}` standing for
    # it; empty when the model takes none
    instruction_format: str = ""


# The two newer models take far longer inputs; capped at 2048 tokens so a batch fits a 4 GB
# GPU. Longer units are split by stage 3, as for UniXcoder.
MODELS: dict[str, ModelSpec] = {
    # RoBERTa keeps two of its 1026 position slots for padding.
    "microsoft/unixcoder-base": ModelSpec(
        ("<s>", "<encoder-only>", "</s>"),
        ("</s>",),
        1024,
        revision="5604afdc964f6c53782a6813140ade5216b99006",
    ),
    "Qwen/Qwen3-Embedding-0.6B": ModelSpec(
        (),
        ("<|endoftext|>",),
        2048,
        pooling="last",
        revision="97b0c614be4d77ee51c0cef4e5f07c00f9eb65b3",
        bf16=True,
        batch_tokens=4096,
        # The model card's `get_detailed_instruct`, at the pinned revision: no space after
        # `Query:`. The instruction experiment measured exactly this.
        instruction_format="Instruct: {task}\nQuery:",
    ),
    "Alibaba-NLP/gte-modernbert-base": ModelSpec(
        ("[CLS]",),
        ("[SEP]",),
        2048,
        pooling="first",
        revision="e7f32e3c00f91d699e8c43b53106206bcc72bb22",
        batch_tokens=8192,
    ),
}


def batches(
    ids: Sequence[Sequence[int]], specials: int, batch_size: int, batch_tokens: int
) -> list[list[int]]:
    """Indices of `ids` in batches of similar length (less padding), each at most
    `batch_size` texts and `batch_tokens` padded tokens, `specials` per text included (one
    text at least)."""
    out: list[list[int]] = []
    batch: list[int] = []
    for i in sorted(range(len(ids)), key=lambda i: len(ids[i])):
        # Sorted by length, so text i is the longest of the batch it joins.
        padded = (len(batch) + 1) * (len(ids[i]) + specials)
        if batch and (len(batch) == batch_size or padded > batch_tokens):
            out.append(batch)
            batch = []
        batch.append(i)
    if batch:
        out.append(batch)
    return out


def _spec(model: str) -> ModelSpec:
    spec = MODELS.get(model)
    if spec is None:
        raise AdapterError(
            _NAME,
            f"unknown model {model!r}; known: {', '.join(MODELS)}; set embedding_model to one"
            " of them",
        )
    return spec


def instruction_prefix(model: str, instruction: str) -> str:
    """What goes in front of every text `model` embeds under `instruction`: the instruction in
    the model's format, or nothing for an empty one. Raises `AdapterError` for an unknown
    model, and for a model that has no instruction format when `instruction` is not empty."""
    spec = _spec(model)
    if not instruction:
        return ""
    if not spec.instruction_format:
        takers = ", ".join(m for m, s in MODELS.items() if s.instruction_format)
        raise AdapterError(
            _NAME,
            f"{model} takes no instruction; leave embedding_instruction empty, or use a model"
            f" with an instruction format: {takers}",
        )
    return spec.instruction_format.replace("{task}", instruction)


def identity_of(model: str, device: str | None = None, instruction: str = "") -> str:
    """The `identity` a `HuggingFaceEmbedder(model, device, instruction)` has, without loading
    the model, so a command can find a build by its key before it loads one (ADR-0022,
    decision 4). With no `device`, it imports torch to see whether CUDA is there, as the
    embedder does. An instruction appends `instruction_suffix(model, instruction)`."""
    spec = _spec(model)
    suffix = instruction_suffix(model, instruction)  # refuses before torch is imported
    if device is None:
        try:
            import torch
        except ImportError as e:
            raise AdapterError(_NAME, f"{e.name} is not installed; {INSTALL_HINT}") from e
        device = _default_device(torch)
    feed = f"{spec.prefix}{spec.suffix}/{spec.pooling}"
    return f"hf:{model}@{spec.revision}/{_dtype_name(spec, device)}/{device}/{feed}{suffix}"


def instruction_suffix(model: str, instruction: str) -> str:
    """What `instruction` appends to `model`'s identity: `+instruct-` and the first 16 hex
    digits of the SHA-256 of what goes in front of a text, or nothing for an empty one."""
    front = instruction_prefix(model, instruction)
    if not front:
        return ""
    return "+instruct-" + hashlib.sha256(front.encode("utf-8")).hexdigest()[:16]


def weights_cached(model: str) -> bool:
    """Whether the pinned revision of `model`'s config and weights are in the Hugging Face
    cache, so loading it downloads nothing. A look at files only: no model is loaded and
    nothing is fetched."""
    spec = _spec(model)
    try:
        from huggingface_hub import try_to_load_from_cache
    except ImportError as e:
        raise AdapterError(_NAME, f"{e.name} is not installed; {INSTALL_HINT}") from e

    def cached(name: str) -> bool:
        return isinstance(try_to_load_from_cache(model, name, revision=spec.revision), str)

    # The config and the weights both: a partial download can leave the config alone.
    return cached("config.json") and (cached("model.safetensors") or cached("pytorch_model.bin"))


def _default_device(torch: Any) -> str:
    return "cuda" if torch.cuda.is_available() else "cpu"


def _dtype_name(spec: ModelSpec, device: str) -> str:
    """The torch dtype a model runs in on `device`, by its name in `torch`."""
    return "bfloat16" if spec.bf16 and device.startswith("cuda") else "float32"


class HuggingFaceEmbedder:
    """A model of `MODELS` on the GPU when torch sees CUDA, else on the CPU.

    `device` forces one (`"cuda"`, `"cpu"`). `instruction` goes in front of every text, in
    the model's format (`instruction_prefix`); empty for none. `batch_size` (texts) and the
    spec's `batch_tokens` change speed and memory, not the vectors (up to floating-point
    noise).
    `show_bars` False switches the Hugging Face progress bars off before the model loads;
    None (the default) switches them off unless stderr is a terminal.
    """

    def __init__(
        self,
        model: str = "microsoft/unixcoder-base",
        device: str | None = None,
        batch_size: int = 16,
        show_bars: bool | None = None,
        instruction: str = "",
    ) -> None:
        spec = _spec(model)
        self._instruction = instruction
        self._front = instruction_prefix(model, instruction)
        try:
            import torch
            from transformers import AutoModel, AutoTokenizer
            from transformers.utils import logging as hf_logging
        except ImportError as e:
            raise AdapterError(_NAME, f"{e.name} is not installed; {INSTALL_HINT}") from e
        # No progress bars (weight loading, and the Hub's downloads) unless a person watches:
        # a coding session captures stderr, and bars would fill it. The Hub warns when its
        # environment variable keeps its bars on; that warning would land there too.
        if show_bars is None:
            show_bars = sys.stderr is not None and sys.stderr.isatty()
        if not show_bars:
            with warnings.catch_warnings():
                warnings.simplefilter("ignore")
                hf_logging.disable_progress_bar()
        self._torch: Any = torch
        self._name = model
        self.device: str = device or _default_device(torch)
        self.batch_size = batch_size
        self._spec = spec
        self._dtype: Any = getattr(torch, _dtype_name(spec, self.device))
        try:
            self._tokenizer: Any = AutoTokenizer.from_pretrained(model, revision=spec.revision)
            self._model: Any = (
                AutoModel.from_pretrained(model, revision=spec.revision, dtype=self._dtype)
                .to(self.device)
                .eval()
            )
        except (OSError, ValueError) as e:
            raise AdapterError(
                _NAME,
                f"cannot load the embedding model {model}: {first_sentence(words_of(e))};"
                f" {DOWNLOAD_HINT}",
            ) from e
        except RuntimeError as e:  # CUDA out of memory as the weights move to the GPU
            raise AdapterError(_NAME, model_failed(e, self.device)) from e
        self._prefix = self._token_ids(spec.prefix)
        self._suffix = self._token_ids(spec.suffix)
        self._max_tokens = spec.positions - len(self._prefix) - len(self._suffix)
        self._pad = int(self._tokenizer.pad_token_id)

    def _token_ids(self, tokens: tuple[str, ...]) -> list[int]:
        ids: list[int] = []
        for t in tokens:
            i = self._tokenizer.convert_tokens_to_ids(t)
            if i is None or i == self._tokenizer.unk_token_id:
                raise AdapterError(_NAME, f"{self._name} has no special token {t!r}")
            ids.append(int(i))
        return ids

    @property
    def name(self) -> str:
        return self._name

    @property
    def identity(self) -> str:
        return identity_of(self._name, self.device, self._instruction)

    @property
    def max_tokens(self) -> int:
        return self._max_tokens

    @property
    def dim(self) -> int:
        return int(self._model.config.hidden_size)

    def _ids(self, text: str) -> list[int]:
        # One string, the instruction in front: what `embed` feeds is what `count_tokens`
        # counts. verbose=False: a long text is expected here; the stage splits it first.
        ids: list[int] = self._tokenizer.encode(
            self._front + text, add_special_tokens=False, verbose=False
        )
        return ids

    def count_tokens(self, text: str) -> int:
        return len(self._ids(text))

    def embed(self, texts: Sequence[str]) -> Vector:
        ids = [self._ids(t) for t in texts]
        for seq in ids:
            if len(seq) > self._max_tokens:
                raise AdapterError(_NAME, too_long(len(seq), self._max_tokens))
        out = np.zeros((len(ids), self.dim), np.float32)
        specials = len(self._prefix) + len(self._suffix)
        for batch in batches(ids, specials, self.batch_size, self._spec.batch_tokens):
            out[batch] = self._forward([self._prefix + ids[i] + self._suffix for i in batch])
        return out

    def _forward(self, seqs: list[list[int]]) -> Vector:
        torch = self._torch
        width = max(len(s) for s in seqs)
        # Inside the try: putting the tensors on a full GPU runs out of memory too.
        try:
            # The mask, built from the lengths, keeps padding out.
            input_ids = torch.tensor(
                [s + [self._pad] * (width - len(s)) for s in seqs], device=self.device
            )
            lengths = torch.tensor([len(s) for s in seqs], device=self.device)
            mask = torch.arange(width, device=self.device)[None, :] < lengths[:, None]
            with torch.inference_mode():
                # [0]: the last hidden state, whatever the output class.
                states = self._model(input_ids=input_ids, attention_mask=mask.long())[0]
                if self._spec.pooling == "first":
                    pooled = states[:, 0]
                elif self._spec.pooling == "last":
                    pooled = states[torch.arange(len(seqs), device=self.device), lengths - 1]
                else:
                    m = mask.unsqueeze(-1).to(states.dtype)
                    pooled = (states * m).sum(1) / m.sum(1)
        except RuntimeError as e:  # CUDA out of memory, among others
            raise AdapterError(_NAME, model_failed(e, self.device)) from e
        result: Vector = pooled.float().cpu().numpy()
        return result

    def _token_states(self, ids: list[int]) -> Vector:
        """The last-layer state of each of `ids`, encoded between the model's specials."""
        torch = self._torch
        try:
            input_ids = torch.tensor([self._prefix + ids + self._suffix], device=self.device)
            with torch.inference_mode():
                states = self._model(input_ids=input_ids)[0][0]
        except RuntimeError as e:
            raise AdapterError(_NAME, model_failed(e, self.device)) from e
        start = len(self._prefix)
        result: Vector = states[start : start + len(ids)].float().cpu().numpy()
        return result

    def embed_nodes(self, text: str, spans: Sequence[tuple[int, int]]) -> Vector:
        """One raw vector per character span of `text`: the mean state of its tokens (D9).

        A token belongs to the span its first character falls in; whitespace-only tokens are
        left out. A span with no token gets a zero vector. A text longer than `max_tokens`
        is run in consecutive windows, each cut where a span starts when one fits, so only
        a statement longer than a window is pooled across two passes; tokens near a cut see
        no context past it.
        """
        if self._front:
            # Config refuses alignment with an instruction; this is the adapter's own guard.
            raise AdapterError(
                _NAME, "no node vectors with an instruction: spans are offsets into the bare text"
            )
        out = np.zeros((len(spans), self.dim), np.float32)
        if not spans:
            return out
        enc = self._tokenizer(
            text, add_special_tokens=False, return_offsets_mapping=True, verbose=False
        )
        ids: list[int] = enc["input_ids"]
        offsets: list[tuple[int, int]] = enc["offset_mapping"]
        if not ids:
            return out
        starts = np.array([a for a, _ in offsets])
        states = np.zeros((len(ids), self.dim), np.float32)
        for lo, hi in self._windows(starts, spans):
            states[lo:hi] = self._token_states(ids[lo:hi])
        content = np.array([bool(text[a:b].strip()) for a, b in offsets])
        for k, (a, b) in enumerate(spans):
            inside = content & (starts >= a) & (starts < b)
            if inside.any():
                out[k] = states[inside].mean(axis=0)
        return out

    def _windows(
        self, starts: npt.NDArray[np.int64], spans: Sequence[tuple[int, int]]
    ) -> list[tuple[int, int]]:
        """Token index ranges `[lo, hi)` of at most `max_tokens`, covering every token."""
        n = len(starts)
        # The first token of each span: a window may start there.
        cuts = sorted({int(np.searchsorted(starts, a)) for a, _ in spans} - {0, n})
        windows: list[tuple[int, int]] = []
        lo = 0
        while lo < n:
            hi = min(n, lo + self._max_tokens)
            if hi < n:
                fits = [c for c in cuts if lo < c <= hi]
                hi = fits[-1] if fits else hi
            windows.append((lo, hi))
            lo = hi
        return windows
