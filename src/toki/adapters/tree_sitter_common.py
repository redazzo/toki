"""The language-generic half of a tree-sitter `Parser`: the walk, the token loop, and turning
byte ranges into `Unit`s.

A language's parser subclasses `TreeWalk` and says, through its hooks, what is a function
unit, a sub-block, a scope and a statement, and gives `TokenRules` for its grammar's
literals, identifiers and interpolating strings. `TreeWalk` walks the tree, names
sub-blocks `<function>.<kind>@<n>`, and returns function units then sub-blocks; `UnitMaker`
builds each `Unit` from byte offsets: its code, tokens and statement nodes as character
offsets into that code, line ranges, and each statement's count of named nodes. The helpers
below read tree-sitter nodes without knowing their grammar.
"""

import bisect
import re
from collections.abc import Callable, Iterator, Mapping
from dataclasses import dataclass

from tree_sitter import Node

from toki.model import (
    CALLBACK_KIND,
    Level,
    LineRange,
    StatementNode,
    Token,
    TokenKind,
    Unit,
    block_symbol,
    in_span,
)

# A token of the file: (start byte, end byte, kind, literal type, text). The text is None
# but for a structure token, which has no width and so no text in the file.
RawToken = tuple[int, int, TokenKind, str | None, str | None]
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
                self.data[s:e].decode("utf-8", "replace") if marker is None else marker,
                kind,
                self.char(s) - base,
                self.char(e) - base,
                literal_type,
            )
            for s, e, kind, literal_type, marker in self.tokens[first:last]
            if in_span(s, e, start, end)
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


# --- the walk -------------------------------------------------------------------------


@dataclass
class Pending:
    """A function unit found by the walk, before it becomes a `Unit`."""

    symbol: str
    start: int  # byte offset of the unit's first byte (decorators included)
    end: int
    function: Node  # the node whose children the walk visits next
    exported: bool
    blocks: int = 0  # sub-blocks numbered so far, but callbacks'
    callbacks: int = 0  # callbacks' sub-blocks numbered so far
    unit_id: str = ""  # the id of the `Unit` it became, for its sub-blocks' `parent`


@dataclass(frozen=True)
class Frame:
    """One node still to visit, with what the walk knows about where it is."""

    node: Node
    scope: tuple[str, ...]  # names of the enclosing classes, objects and units
    exported: bool  # the enclosing class or object is reachable from outside the file
    owner: Pending | None  # the nearest enclosing function unit


# A sub-block a language's `block` hook finds: (kind, start byte, end byte, statements).
RawBlock = tuple[str, int, int, list[RawStatement]]


class TreeWalk(UnitMaker):
    """Walks one file's tree into function units and sub-blocks, through a language's hooks.

    A sub-block belongs to the nearest enclosing function unit, and is numbered from 1 within
    it in source order; a callback's sub-block (`CALLBACK_KIND`) is numbered apart, so that
    the other sub-blocks' numbers stay what they were before callbacks had any. `classes` are
    node types that pass export status to their members even when they add no name to the
    scope (an anonymous class).
    """

    classes: frozenset[str] = frozenset()
    rules: "TokenRules"

    def run(self, root: Node) -> list[Unit]:
        """Index the file's tokens and named nodes by `rules`, then `walk` it."""
        self.index(tokens(root, self.rules), named_spans(root, self.rules))
        return self.walk(root)

    def walk(self, root: Node) -> list[Unit]:
        """Every function unit by position, then every sub-block by position. Call `index`
        first."""
        functions: list[Unit] = []
        blocks: list[Unit] = []
        stack = [Frame(root, (), False, None)]
        while stack:
            frame = stack.pop()
            stack.extend(reversed(self._visit(frame, functions, blocks)))
        functions.sort(key=lambda u: (u.lines.start, u.lines.end))
        blocks.sort(key=lambda u: (u.lines.start, u.lines.end))
        return functions + blocks

    def _visit(self, frame: Frame, functions: list[Unit], blocks: list[Unit]) -> list[Frame]:
        """Record the unit or sub-block at `frame.node`, if any; return the frames under it."""
        node, scope, exported, owner = frame.node, frame.scope, frame.exported, frame.owner
        found = self.function_unit(frame)
        if found is not None:
            parent = (*scope, found.symbol)
            found.symbol = ".".join(parent)
            stmts = self.function_statements(found)
            unit = self.make(
                found.symbol, Level.FUNCTION, found.start, found.end, stmts, found.exported, None
            )
            found.unit_id = unit.id
            functions.append(unit)
            # Walk the function's own children, so its node is not found a second time.
            return [Frame(c, parent, False, found) for c in found.function.children]
        if owner is not None:
            block = self.block(node)
            if block is not None:
                kind, start, end, stmts = block
                if kind == CALLBACK_KIND:
                    owner.callbacks += 1
                    n = owner.callbacks
                else:
                    owner.blocks += 1
                    n = owner.blocks
                symbol = block_symbol(owner.symbol, kind, n)
                blocks.append(
                    self.make(symbol, Level.BLOCK, start, end, stmts, False, owner.unit_id)
                )
        name = self.scope_name(node)
        if name is not None:
            scope = (*scope, name)
        if name is not None or node.type in self.classes:
            # An anonymous class adds no name, but its export status still passes to its
            # members.
            exported = self.container_exported(frame)
        return [Frame(c, scope, exported, owner) for c in node.children]

    # --- a language's hooks -------------------------------------------------------------

    def function_unit(self, frame: Frame) -> Pending | None:
        """The function unit `frame.node` defines, with its name and export status."""
        raise NotImplementedError

    def function_statements(self, p: Pending) -> list[RawStatement]:
        """The statement nodes of a function unit's body."""
        raise NotImplementedError

    def block(self, node: Node) -> RawBlock | None:
        """The sub-block `node` opens inside a function unit, or None."""
        raise NotImplementedError

    def scope_name(self, node: Node) -> str | None:
        """The name `node` adds to its members' symbols (a class), or None."""
        raise NotImplementedError

    def container_exported(self, frame: Frame) -> bool:
        """Whether the members of the class or object at `frame.node` are exported."""
        raise NotImplementedError


# --- tokens ---------------------------------------------------------------------------


@dataclass(frozen=True)
class TokenRules:
    """What the token loop and the node count need from a grammar: the node types to leave
    out with everything under them (`skipped`, comments), which are literals (node type ->
    literal type), which leaves are identifiers, its interpolating string (the `template`
    node type, the `delimiters` that open and close it and its `substitution`), the named
    node types not counted though what is under them is (`uncounted`), and an optional test
    (`skip_if`: a node type and a predicate) that leaves out some nodes of that one type.

    `block` is the node type of a grammar whose layout is syntax (Python's indented body),
    whose structure no token would otherwise carry: around each such node the token loop
    adds structure tokens (`INDENT`, `DEDENT`, and `NEWLINE` after each statement in it).
    They have no width, so they are hashed but are not in the normalised text."""

    skipped: frozenset[str]
    literals: Mapping[str, str]
    identifiers: frozenset[str]
    template: str
    delimiters: frozenset[str]
    substitution: str
    uncounted: frozenset[str] = frozenset()
    skip_if: tuple[str, Callable[[Node], bool]] | None = None
    block: str | None = None

    def skips(self, node: Node) -> bool:
        """Whether `node` and everything under it are left out."""
        t = node.type
        return t in self.skipped or (
            self.skip_if is not None and t == self.skip_if[0] and self.skip_if[1](node)
        )


# The structure tokens of a `TokenRules.block`: no text a grammar's tokens could have.
INDENT, DEDENT, NEWLINE = "<indent>", "<dedent>", "<newline>"


def tokens(root: Node, rules: TokenRules) -> Iterator[RawToken]:
    """Every token under `root` in order: (start byte, end byte, kind, literal type, text).

    Skipped nodes (comments) are left out. A literal node is one literal token; an
    interpolating string with substitutions gives literal tokens for its text, its delimiters
    as other tokens, and ordinary tokens inside the substitutions. A `rules.block` node gives
    `INDENT` at its start, `NEWLINE` at the end of each statement in it and `DEDENT` at its
    end, each of no width.
    """
    # `rules.skips`, inlined with its fields bound to locals: this loop visits every node of
    # every file, and a call per node costs a few percent of parse time.
    skipped, literals, identifiers = rules.skipped, rules.literals, rules.identifiers
    template, substitution = rules.template, rules.substitution
    skip_type, skip_test = rules.skip_if or ("", None)
    block = rules.block
    stack: list[Node | RawToken] = [root]
    while stack:
        node = stack.pop()
        if isinstance(node, tuple):  # a structure token, pushed with its block
            yield node
            continue
        t = node.type
        if t in skipped or (t == skip_type and skip_test is not None and skip_test(node)):
            continue
        if t == template and any(c.type == substitution for c in node.children):
            yield from _template(node, rules)
            continue
        if t in literals and node.is_named:  # a keyword spelled like a literal type is not
            yield node.start_byte, node.end_byte, TokenKind.LITERAL, literals[t], None
            continue
        if node.child_count == 0:
            if node.end_byte > node.start_byte:
                yield node.start_byte, node.end_byte, leaf_kind(node, identifiers), None, None
            continue
        if t == block:
            yield _marker(node.start_byte, INDENT)
            stack.append(_marker(node.end_byte, DEDENT))
            for child in reversed(node.children):
                if not rules.skips(child):
                    stack.append(_marker(child.end_byte, NEWLINE))
                    stack.append(child)
            continue
        stack.extend(reversed(node.children))


def _marker(at: int, text: str) -> RawToken:
    return at, at, TokenKind.OTHER, None, text


def _template(node: Node, rules: TokenRules) -> Iterator[RawToken]:
    """An interpolating string: literal text tokens, its delimiters, and the tokens in its
    substitutions."""
    prev = node.start_byte
    for child in node.children:
        if child.type in rules.delimiters or child.type == rules.substitution:
            if child.start_byte > prev:
                yield prev, child.start_byte, TokenKind.LITERAL, "string", None
            if child.type in rules.delimiters:
                yield child.start_byte, child.end_byte, TokenKind.OTHER, None, None
            else:
                yield from tokens(child, rules)
            prev = child.end_byte


# --- helpers over tree-sitter nodes ---------------------------------------------------


def text(node: Node | None) -> str:
    if node is None or node.text is None:
        return ""
    return node.text.decode("utf-8", "replace")


def name(node: Node | None) -> str:
    """A unit's name as written (e.g. `this.on` in TypeScript), on one line."""
    return " ".join(text(node).split())


def named_spans(root: Node, rules: TokenRules) -> Iterator[tuple[int, int]]:
    """(start byte, end byte) of every named, non-empty node under `root`, leaving out the
    nodes `rules` skips (comments) and everything under them, and its `uncounted` node types
    but not what is under them."""
    # `rules.skips` inlined, as in `tokens`.
    skipped, uncounted = rules.skipped, rules.uncounted
    skip_type, skip_test = rules.skip_if or ("", None)
    stack = [root]
    while stack:
        node = stack.pop()
        t = node.type
        if t in skipped or (t == skip_type and skip_test is not None and skip_test(node)):
            continue
        if node.is_named and node.end_byte > node.start_byte and t not in uncounted:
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
