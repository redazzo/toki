"""The language-generic half of a tree-sitter `Parser`: turning byte ranges into `Unit`s.

A language's parser walks its own tree and decides what is a unit, a sub-block, a token and a
statement; `UnitMaker` then builds each `Unit` from byte offsets: its code, tokens and
statement nodes as character offsets into that code, line ranges, and each statement's count
of named nodes. The helpers below read tree-sitter nodes without knowing their grammar.
"""

import bisect
import re
from collections.abc import Iterator

from tree_sitter import Node

from toki.model import Level, LineRange, StatementNode, Token, TokenKind, Unit

# A token of the file: (start byte, end byte, kind, literal type).
RawToken = tuple[int, int, TokenKind, str | None]
# A statement node: (kind, start byte, end byte).
RawStatement = tuple[str, int, int]


class UnitMaker:
    """Builds the `Unit`s of one file from byte offsets into its UTF-8 `data`.

    Call `index` with the file's tokens and named nodes before `make`.
    """

    def __init__(self, path: str, source: str, data: bytes) -> None:
        self.path = path
        self.data = data
        self.chars = _char_index(source, data)
        self.newlines = [m.start() for m in re.finditer(b"\n", data)]
        self.tokens: list[RawToken] = []
        self.token_starts: list[int] = []
        self.nodes: list[tuple[int, int]] = []  # named nodes' (start, end) bytes, by start
        self.node_starts: list[int] = []

    def index(self, tokens: Iterator[RawToken], nodes: Iterator[tuple[int, int]]) -> None:
        """Keep the file's tokens, in order, and its named nodes, which it sorts."""
        self.tokens = list(tokens)
        self.token_starts = [t[0] for t in self.tokens]
        self.nodes = sorted(nodes)
        self.node_starts = [n[0] for n in self.nodes]

    def node_count(self, start: int, end: int) -> int:
        """The named nodes wholly inside bytes `start`..`end`."""
        first = bisect.bisect_left(self.node_starts, start)
        last = bisect.bisect_left(self.node_starts, end)
        return sum(1 for _, e in self.nodes[first:last] if e <= end)

    def make(
        self,
        symbol: str,
        level: Level,
        start: int,
        end: int,
        stmts: list[RawStatement],
        exported: bool,
        parent: str | None,
    ) -> Unit:
        """The unit at bytes `start`..`end`: its code starts at its line's indentation when
        only whitespace comes before it on that line."""
        line_start = self.data.rfind(b"\n", 0, start) + 1
        code_start = line_start if not self.data[line_start:start].strip() else start
        base = self.char(code_start)
        first = bisect.bisect_left(self.token_starts, start)
        last = bisect.bisect_left(self.token_starts, end)
        tokens = tuple(
            Token(
                self.data[s:e].decode("utf-8", "replace"),
                kind,
                self.char(s) - base,
                self.char(e) - base,
                literal_type,
            )
            for s, e, kind, literal_type in self.tokens[first:last]
            if e <= end
        )
        statements = tuple(
            StatementNode(
                kind,
                LineRange(self.line(s), self.line(max(s, e - 1))),
                self.char(s) - base,
                self.char(e) - base,
                self.node_count(s, e),
            )
            for kind, s, e in stmts
        )
        return Unit(
            self.path,
            symbol,
            level,
            LineRange(self.line(start), self.line(max(start, end - 1))),
            self.data[code_start:end].decode("utf-8", "replace"),
            tokens=tokens,
            statements=statements,
            exported=exported,
            parent=parent,
        )

    def char(self, byte: int) -> int:
        return byte if self.chars is None else self.chars[byte]

    def line(self, byte: int) -> int:
        return bisect.bisect_left(self.newlines, byte) + 1


# --- helpers over tree-sitter nodes ---------------------------------------------------


def text(node: Node | None) -> str:
    if node is None or node.text is None:
        return ""
    return node.text.decode("utf-8", "replace")


def name(node: Node | None) -> str:
    """A unit's name as written (e.g. `this.on`, `[Symbol.iterator]`), on one line."""
    return " ".join(text(node).split())


def named_spans(root: Node, skipped: frozenset[str]) -> Iterator[tuple[int, int]]:
    """(start byte, end byte) of every named, non-empty node under `root`, leaving out the
    node types in `skipped` (comments) and everything under them."""
    stack = [root]
    while stack:
        node = stack.pop()
        if node.type in skipped:
            continue
        if node.is_named and node.end_byte > node.start_byte:
            yield node.start_byte, node.end_byte
        stack.extend(node.children)


def leaf_kind(node: Node, identifiers: frozenset[str]) -> TokenKind:
    """The kind of a leaf token: an identifier when its type is in `identifiers`, a keyword
    when it is a word the grammar spells as its own type, otherwise other."""
    if node.type in identifiers:
        return TokenKind.IDENTIFIER
    word = text(node)
    if word == node.type and word.isalpha():
        return TokenKind.KEYWORD  # e.g. `const`, `return`, and the named `this` and `super`
    return TokenKind.OTHER


def header(kind: str, start: int, end: int, data: bytes) -> Iterator[RawStatement]:
    """The header of a compound statement (e.g. `if (x)`), whitespace trimmed."""
    while end > start and data[end - 1 : end].isspace():
        end -= 1
    while start < end and data[start : start + 1].isspace():
        start += 1
    if end > start:
        yield kind, start, end


class _CharIndex:
    """Byte offset -> character offset for UTF-8 text that is not all ASCII.

    Keeps only the non-ASCII characters: each one's byte start, byte end and character
    offset. A byte inside a multi-byte character maps to that character.
    """

    def __init__(self, source: str) -> None:
        self.starts: list[int] = []
        self.ends: list[int] = []
        self.chars: list[int] = []
        extra = 0  # bytes so far beyond one per character
        for i, ch in enumerate(source):
            if ch.isascii():
                continue
            n = len(ch.encode("utf-8"))
            self.starts.append(i + extra)
            self.ends.append(i + extra + n)
            self.chars.append(i)
            extra += n - 1

    def __getitem__(self, byte: int) -> int:
        k = bisect.bisect_right(self.starts, byte) - 1
        if k < 0:
            return byte
        if byte < self.ends[k]:
            return self.chars[k]
        return self.chars[k] + 1 + byte - self.ends[k]


def _char_index(source: str, data: bytes) -> _CharIndex | None:
    """Byte offset -> character offset for UTF-8 `data`, or None when they coincide."""
    if len(data) == len(source):
        return None
    return _CharIndex(source)
