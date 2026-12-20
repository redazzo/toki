"""Stage 3: embed units, with structural features and the versioned transform (spec stage 3).

A unit's text, in the configured representation (F5), goes to the `Embedder` whole when it
fits the model's input. A longer text is split block by block, never truncated, and its
vector is the mean of the pieces' vectors. Raw vectors are L2-normalised, then the transform
fitted once per config version (N4) is applied against cosine inflation, and the result is
normalised again, so an inner product is a cosine.

The pipeline fits the transform on the whole index build (`fit_transform`) and keeps it
through the `Store`; a check applies the stored one (`embed`).

An index build passes a `VectorCache` as the embedder, so a piece embedded by an earlier build
is read back from the `Store` instead.
"""

import hashlib
from collections.abc import Sequence

import numpy as np

from toki.model import (
    Config,
    FittedTransform,
    StageError,
    Structure,
    Token,
    TokenKind,
    TransformKind,
    Unit,
    Vector,
    apply_transform,
    has_width,
    normalise_rows,
    with_vectors,
)
from toki.ports import Embedder, Store

_STAGE = "embed"
# Vectors are cached after every this many pieces, so a stopped build loses few of them.
_CACHE_CHUNK = 256


class VectorCache:
    """An `Embedder` over another, which keeps the raw vectors of embedded pieces in `store`
    under `embedder.identity` and the sha256 of the piece's text.

    A vector depends a little on the batch it was embedded in, so a cached one differs from
    a fresh one by that noise. `hits` and `misses` count the distinct pieces of each call.
    """

    def __init__(self, store: Store, embedder: Embedder) -> None:
        self._store = store
        self._embedder = embedder
        self.hits = 0
        self.misses = 0

    @property
    def name(self) -> str:
        return self._embedder.name

    @property
    def identity(self) -> str:
        return self._embedder.identity

    @property
    def max_tokens(self) -> int:
        return self._embedder.max_tokens

    def count_tokens(self, text: str) -> int:
        return self._embedder.count_tokens(text)

    def embed_nodes(self, text: str, spans: Sequence[tuple[int, int]]) -> Vector:
        """Passed on: statement nodes are not cached."""
        return self._embedder.embed_nodes(text, spans)

    def embed(self, texts: Sequence[str]) -> Vector:
        """One raw vector per text, embedding each one the store lacks once."""
        if not texts:
            return self._embedder.embed([])
        identity = self._embedder.identity
        hashes = [hashlib.sha256(t.encode("utf-8")).hexdigest() for t in texts]
        by_hash = dict(zip(hashes, texts, strict=True))
        found = dict(self._store.get_vectors(identity, by_hash))
        # Shortest first, so a chunk holds texts of similar length (less padding).
        missing = sorted((h for h in by_hash if h not in found), key=lambda h: len(by_hash[h]))
        self.hits += len(found)
        self.misses += len(missing)
        for start in range(0, len(missing), _CACHE_CHUNK):
            chunk = missing[start : start + _CACHE_CHUNK]
            vectors = self._embedder.embed([by_hash[h] for h in chunk])
            if not np.isfinite(vectors).all():  # would be reused by every later build
                raise StageError(
                    _STAGE,
                    "the embedding model gave a vector holding a value that is not a number, so"
                    " none of this batch was kept; run it again, and if it happens again, please"
                    " report it",
                )
            new = dict(zip(chunk, vectors, strict=True))
            self._store.put_vectors(identity, new)
            found.update(new)
        return np.stack([found[h] for h in hashes])


def embed(
    units: Sequence[Unit],
    embedder: Embedder,
    config: Config,
    transform: FittedTransform,
) -> Vector:
    """The units' vectors after `transform`, unit length, one row per unit with a vector
    (`with_vectors`: hash-only units are skipped), in order.

    No such units give no rows: shape `(0, transform.width)`.
    """
    units = with_vectors(units)
    if not units:  # e.g. the diff touched no unit that passed the filter
        return np.zeros((0, transform.width), np.float32)
    return apply_transform(
        embed_raw(units, embedder, config), transform, parts=config.representation.parts
    )


def embed_raw(units: Sequence[Unit], embedder: Embedder, config: Config) -> Vector:
    """One raw vector per unit with a vector, before any transform, shape `(n, d)`: hash-only
    units (ADR-0036) are skipped (`with_vectors`), the others keep their order.

    With `Representation.BOTH` a unit's row is its original and normalised vectors side by
    side (`2d` wide); the transform treats each half on its own, so a score is the mean of
    the two cosines (D30).
    """
    units = with_vectors(units)
    if not units:
        return np.zeros((0, 0), np.float32)
    pieces: list[str] = []
    owners: list[tuple[int, int]] = []  # (unit index, text index within the unit)
    parts = config.representation.parts
    for i, unit in enumerate(units):
        for j, text in enumerate(config.representation.texts(unit)):
            for piece in split(text, embedder, _breaks(unit, text)):
                pieces.append(piece)
                owners.append((i, j))
    vectors = embedder.embed(pieces)
    d = vectors.shape[1]
    sums = np.zeros((len(units), parts, d), np.float64)
    counts = np.zeros((len(units), parts, 1))
    for (i, j), v in zip(owners, vectors, strict=True):
        sums[i, j] += v
        counts[i, j] += 1
    return (sums / counts).reshape(len(units), parts * d).astype(np.float32)


def split(text: str, embedder: Embedder, breaks: Sequence[int] = ()) -> list[str]:
    """`text` cut into pieces that each fit `embedder.max_tokens`, in order, losing nothing.

    A long text is halved at the break nearest its middle, and each half again until it fits.
    `breaks` are character offsets where a piece may start (statement starts); without one
    inside a piece, line starts are used, then spaces, and a text with neither is cut in the
    middle.
    """
    if embedder.count_tokens(text) <= embedder.max_tokens:
        return [text]
    inner = [b for b in breaks if 0 < b < len(text)]
    if not inner:
        inner = [i + 1 for i, c in enumerate(text[:-1]) if c == "\n"]
    if not inner:
        inner = [i + 1 for i, c in enumerate(text[:-1]) if c.isspace()]
    if not inner:
        if len(text) < 2:
            raise StageError(
                _STAGE,
                f"one character is over the {embedder.max_tokens} tokens the embedding model"
                " takes in one text, so the code cannot be split to fit; raise"
                " embedding_max_tokens in the config if it sets one, else please report it",
            )
        inner = [len(text) // 2]
    cut = min(inner, key=lambda b: abs(b - len(text) / 2))
    rest = [b - cut for b in inner if b > cut]
    return split(text[:cut], embedder, [b for b in inner if b < cut]) + split(
        text[cut:], embedder, rest
    )


def _breaks(unit: Unit, text: str) -> list[int]:
    """Statement starts, where a piece of the original code may begin.

    Statement offsets point into `unit.code`; the normalised text gets line starts instead.
    """
    if text != unit.code:
        return []
    return [s.start for s in unit.statements]


def fit_transform(raw: Vector, config: Config) -> FittedTransform:
    """Fit `config.transform` on raw vectors (the whole index build), after L2-normalising.

    Whitening keeps the top `config.whiten_dims` principal directions, scaled to unit
    variance, and fewer when the vectors span fewer (directions with no variance are
    dropped, never blown up). Mean-centring and whitening need at least two vectors. With
    `Representation.BOTH` each half is fitted on its own (a block-diagonal transform, both
    halves kept to the same width), so `apply_transform` can score the mean of two cosines.
    """
    parts = config.representation.parts
    x = normalise_rows(raw, parts).astype(np.float64)
    if config.transform is TransformKind.NONE:
        return FittedTransform(TransformKind.NONE, np.zeros(x.shape[1], np.float32))
    if len(x) < 2:
        raise StageError(
            _STAGE,
            "the commit has only one function or block toki can index, and an index needs two"
            " or more to compare: commit more code, or index another commit",
        )
    mean = x.mean(axis=0)
    if config.transform is TransformKind.MEAN_CENTRE:
        return FittedTransform(TransformKind.MEAN_CENTRE, mean.astype(np.float32))
    d = x.shape[1] // parts
    fits = [
        np.linalg.svd(np.cov(x[:, p * d : (p + 1) * d], rowvar=False))[:2] for p in range(parts)
    ]
    keep = min(config.whiten_dims, *(int(np.sum(s > s[0] * 1e-6)) for _, s in fits))
    matrix = np.zeros((x.shape[1], parts * keep))
    for p, (u, s) in enumerate(fits):
        matrix[p * d : (p + 1) * d, p * keep : (p + 1) * keep] = u[:, :keep] / np.sqrt(s[:keep])
    return FittedTransform(TransformKind.WHITEN, mean.astype(np.float32), matrix.astype(np.float32))


def structure(unit: Unit) -> Structure:
    """Nesting depth, loop count and call count, from the parser's tokens.

    The unit's first brace is its body, at depth 0. Any later brace that follows `)`, `=>`,
    `else`, `try`, `finally` or `do` opens a nested block; object literals do not count. A
    `case` sub-block has no body brace, so its first nested block is taken as its body.
    Loops are the `for` and `while` keywords (a `do` loop has one `while`). A call is a name
    followed by `(` whose closing `)` is not followed by `{` or `:` (a declaration).
    Structure tokens (no width) are left out.
    """
    tokens = [t for t in unit.tokens if has_width(t)]
    depth = deepest = loops = calls = 0
    stack: list[bool] = []
    for i, t in enumerate(tokens):
        prev = tokens[i - 1].text if i else ""
        if t.kind is TokenKind.LITERAL:
            continue
        if t.kind is TokenKind.KEYWORD and t.text in ("for", "while"):
            loops += 1
        elif t.text == "{":
            block = bool(stack) and prev in (")", "=>", "else", "try", "finally", "do")
            stack.append(block)
            depth += block
            deepest = max(deepest, depth)
        elif t.text == "}" and stack:
            depth -= stack.pop()
        elif t.kind is TokenKind.IDENTIFIER and _next(tokens, i) == "(" and prev != "function":
            calls += _next(tokens, _closing(tokens, i + 1)) not in ("{", ":")
    return Structure(nesting_depth=deepest, loops=loops, calls=calls)


def _next(tokens: Sequence[Token], i: int) -> str:
    return tokens[i + 1].text if i + 1 < len(tokens) else ""


def _closing(tokens: Sequence[Token], open_at: int) -> int:
    """The index of the `)` matching the `(` at `open_at`, or the last token."""
    level = 0
    for k in range(open_at, len(tokens)):
        level += (tokens[k].text == "(") - (tokens[k].text == ")")
        if level == 0:
            return k
    return len(tokens) - 1
