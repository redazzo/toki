"""The `Parser` port for Python, over py-tree-sitter and tree-sitter-python.

A **function unit** is a `def` or `async def`, at any depth: a top-level function, a method,
or a function nested in a function. A decorated one starts at its first decorator. A stub
body (`...`) is still a unit; the statement floor drops it. A lambda is part of the unit
around it.

A **sub-block** is a `for` or `while` loop (header and body), an `if` or `elif` (condition
and consequence), an `else` body (of an `if`, a loop or a `try`), a `try`, `except` or
`finally` body, a `with` statement, or a `case` of a `match`, inside a function unit. It
belongs to the nearest enclosing function unit.

A docstring (a string statement first in a function, class or module body) is treated like
a comment: no token, no statement, no node count.

Indentation and line ends are Python's syntax but give no token, so each indented body
(`block`) gives structure tokens of no width: `<indent>` at its start, `<newline>` after each
statement in it and `<dedent>` at its end (`tree_sitter_common.TokenRules.block`). They are
hashed, so code that differs only in what a body holds does not hash as a copy, and are left
out of the normalised text, so they do not move the vectors.

**Exported**: a top-level name (not inside a function or class) is exported when it is in
`__all__`, if `__all__` is assigned once a literal list or tuple of strings and no other
top-level statement uses it (`__all__.append`, `+=`); otherwise when it
does not start with `_`. A method is exported when its class is and it is a dunder or has no
leading `_`. A function nested in a function is not. `exports` gives the file's own exported
top-level names; an imported name is never one (re-exports wait for a Python module map).

The walk, the token loop and the building of units are `tree_sitter_common`'s; this module
holds Python's rules.
"""

from collections.abc import Iterator, Sequence

import tree_sitter_python
from tree_sitter import Language, Node
from tree_sitter import Parser as TSParser

from toki.adapters import tree_sitter_common as tsc
from toki.model import FileExports, Unit

_LITERALS = {
    "string": "string",
    "format_specifier": "string",
    "integer": "number",
    "float": "number",
    "true": "boolean",
    "false": "boolean",
    "none": "null",
}
_SKIPPED = frozenset({"comment", "line_continuation"})
_STRING_DELIMITERS = frozenset({"string_start", "string_end"})
# Named nodes not counted, to keep counts comparable with TypeScript's: a string's delimiters
# are no nodes there, and a `block` has no braces, so it is left out everywhere: around a
# single statement it would count that statement twice. (A statement holding a body, such as
# a nested `def`, counts one node fewer than TypeScript's `statement_block` would give.)
_UNCOUNTED = frozenset({"block"}) | _STRING_DELIMITERS
_LOOPS = {"for_statement": "for", "while_statement": "while"}
_CONDITIONS = frozenset({"if_statement", "elif_clause"})
# Sub-blocks that are a whole clause or statement, by kind.
_CLAUSES = {
    "else_clause": "else",
    "except_clause": "except",
    "finally_clause": "finally",
    "with_statement": "with",
    "case_clause": "case",
}
_DEFINITIONS = frozenset({"function_definition", "class_definition"})
# Compound statements whose bodies still count as top level, for export status.
_COMPOUND = frozenset(
    {
        "if_statement",
        "elif_clause",
        "else_clause",
        "try_statement",
        "except_clause",
        "finally_clause",
        "with_statement",
        "for_statement",
        "while_statement",
        "block",
        "decorated_definition",
    }
)


_TOKENS = tsc.TokenRules(
    _SKIPPED,
    _LITERALS,
    frozenset({"identifier"}),
    "string",
    _STRING_DELIMITERS,
    "interpolation",
    uncounted=_UNCOUNTED,
    skip_if=("expression_statement", lambda node: _is_docstring(node)),
    block="block",
)
_skip = _TOKENS.skips


class PythonParser:
    """Parses `.py` and `.pyi` files into function units and sub-blocks."""

    def __init__(self) -> None:
        self._parser = TSParser(Language(tree_sitter_python.language()))

    def supports(self, path: str) -> bool:
        return path.endswith((".py", ".pyi"))

    def parse(self, path: str, source: str) -> Sequence[Unit]:
        """Every function unit in the file by position, then every sub-block by position.

        tree-sitter recovers from syntax errors, so a file that does not parse cleanly still
        gives the units it can find.
        """
        data = source.encode("utf-8")
        return _FileParse(path, source, data).run(self._parser.parse(data).root_node)

    def exports(self, path: str, source: str) -> FileExports:
        """The file's own exported top-level names, each as (name, name)."""
        root = self._parser.parse(source.encode("utf-8")).root_node
        public = _all_names(root)
        names = dict.fromkeys(_top_level_names(root))
        order = names if public is None else [n for n in public if n in names]
        own = [n for n in order if _top_public(n, public)]
        return FileExports(tuple((n, n) for n in own))


class _FileParse(tsc.TreeWalk):
    rules = _TOKENS

    def __init__(self, path: str, source: str, data: bytes) -> None:
        super().__init__(path, source, data)
        self.public: frozenset[str] | None = None  # `__all__`, when it is a literal

    def run(self, root: Node) -> list[Unit]:
        public = _all_names(root)
        self.public = None if public is None else frozenset(public)
        return super().run(root)

    def _exported(self, frame: tsc.Frame, name: str) -> bool:
        """Whether the function or class `name` at `frame` is exported."""
        if frame.owner is not None:
            return False
        if not frame.scope:  # top level
            return _top_public(name, self.public)
        return frame.exported and _member_public(name)

    # --- the hooks --------------------------------------------------------------------

    def function_unit(self, frame: tsc.Frame) -> tsc.Pending | None:
        node = frame.node
        if node.type != "function_definition":
            return None
        name = tsc.name(node.child_by_field_name("name"))
        parent = node.parent
        decorated = parent is not None and parent.type == "decorated_definition"
        start = parent.start_byte if parent and decorated else node.start_byte
        return tsc.Pending(name, start, node.end_byte, node, self._exported(frame, name))

    def function_statements(self, p: tsc.Pending) -> list[tsc.RawStatement]:
        body = p.function.child_by_field_name("body")
        return [] if body is None else list(_statements(body, self.data))

    def block(self, node: Node) -> tsc.RawBlock | None:
        t = node.type
        start, end = node.start_byte, node.end_byte
        if t in _LOOPS or t in _CONDITIONS:
            body = _body(node)
            if body is None:
                return None
            stmts = list(_header(node, self.data)) + list(_statements(body, self.data))
            return _LOOPS.get(t, "if"), start, body.end_byte, stmts
        if t == "try_statement":
            body = node.child_by_field_name("body")
            if body is None:
                return None
            return "try", start, body.end_byte, list(_statements(body, self.data))
        if t not in _CLAUSES:
            return None
        return _CLAUSES[t], start, end, list(_statements(node, self.data))

    def scope_name(self, node: Node) -> str | None:
        if node.type != "class_definition":
            return None
        return tsc.text(node.child_by_field_name("name"))

    def container_exported(self, frame: tsc.Frame) -> bool:
        return self._exported(frame, tsc.text(frame.node.child_by_field_name("name")))


# --- helpers over Python nodes --------------------------------------------------------


def _top_public(name: str, public: frozenset[str] | list[str] | None) -> bool:
    """A top-level name is public when `__all__` (`public`) names it, or, without one, when
    it does not start with `_`."""
    return not name.startswith("_") if public is None else name in public


def _member_public(name: str) -> bool:
    """A class member is public when it is a dunder or does not start with `_`."""
    dunder = len(name) > 4 and name.startswith("__") and name.endswith("__")
    return dunder or not name.startswith("_")


def _is_docstring(node: Node) -> bool:
    """True for a string statement first in a function, class or module body."""
    if node.type != "expression_statement" or node.named_child_count != 1:
        return False
    value = node.named_children[0]
    if value.type not in ("string", "concatenated_string"):
        return False
    parent = node.parent
    if parent is None:
        return False
    if parent.type == "block":
        owner = parent.parent
        if owner is None or owner.type not in _DEFINITIONS:
            return False
    elif parent.type != "module":
        return False
    first = next((c for c in parent.named_children if c.type not in _SKIPPED), None)
    return first is not None and first.start_byte == node.start_byte


def _body(node: Node) -> Node | None:
    """The body of a loop, or the consequence of an `if` or `elif`."""
    return node.child_by_field_name("consequence" if node.type in _CONDITIONS else "body")


def _header(node: Node, data: bytes) -> Iterator[tsc.RawStatement]:
    """A compound statement's header, from its start through its `:`."""
    colon = next((c for c in node.children if c.type == ":"), None)
    if colon is not None:
        yield from tsc.header(node.type, node.start_byte, colon.end_byte, data)


def _statements(node: Node, data: bytes) -> Iterator[tsc.RawStatement]:
    """The statement nodes under `node`, in order and without overlap: (kind, start, end).

    A simple statement is one node. A compound statement gives a node for its header (from
    its keyword through its `:`, e.g. `if x:`, `for a in b:`, `except E as e:`, `case 1:`),
    then the statements of its bodies; `try:`, `else:` and `finally:` give no header, as a
    bare `except:` does not. A nested function or class definition is one node, decorators
    included. A docstring is no statement.
    """
    t = node.type
    if t in ("block", "try_statement", "else_clause", "finally_clause"):
        for child in node.named_children:
            if not _skip(child):
                yield from _statements(child, data)
    elif t in _LOOPS or t in _CONDITIONS:
        body = _body(node)
        yield from _header(node, data)
        if body is not None:
            yield from _statements(body, data)
        for alt in node.children_by_field_name("alternative"):
            yield from _statements(alt, data)
    elif t in ("except_clause", "with_statement", "match_statement", "case_clause"):
        # A bare `except:` gives no header.
        if t != "except_clause" or any(
            c.is_named and c.type not in ("block", *_SKIPPED) for c in node.children
        ):
            yield from _header(node, data)
        for child in node.named_children:
            if child.type == "block":
                yield from _statements(child, data)
    elif not _skip(node):
        yield t, node.start_byte, node.end_byte


def _top_level_names(root: Node) -> Iterator[str]:
    """The names the module binds outside any function or class: its functions, classes and
    assigned identifiers, also under top-level `if`, `try`, `with` and loops. Not imports."""
    stack = list(reversed(root.named_children))
    while stack:
        node = stack.pop()
        t = node.type
        if t in _DEFINITIONS:
            yield tsc.text(node.child_by_field_name("name"))
        elif t == "expression_statement":
            # `a = b = 1` nests the second assignment on the right
            value = node.named_children[0] if node.named_children else None
            while value is not None and value.type == "assignment":
                yield from _target_names(value.child_by_field_name("left"))
                value = value.child_by_field_name("right")
        elif t in _COMPOUND:
            stack.extend(reversed(node.named_children))


def _target_names(target: Node | None) -> Iterator[str]:
    """The identifiers an assignment target binds: a name, or the names in a tuple or list
    of targets (`a, b = ...`, `[a, *b] = ...`); not an attribute or a subscript."""
    if target is None:
        return
    if target.type == "identifier":
        yield tsc.text(target)
    elif target.type in ("pattern_list", "tuple_pattern", "list_pattern", "list_splat_pattern"):
        for child in target.named_children:
            yield from _target_names(child)


def _all_names(root: Node) -> list[str] | None:
    """The names in `__all__` when the module assigns it once, at top level, a literal list
    or tuple of plain strings, and no other top-level statement uses it (`__all__.append`,
    `+=`); None otherwise."""
    if root.text is None or b"__all__" not in root.text:
        return None
    users = [stmt for stmt in root.named_children if _mentions_all(stmt)]
    if len(users) != 1 or users[0].type != "expression_statement":
        return None
    assigned = users[0].named_children[0] if users[0].named_children else None
    if (
        assigned is None
        or assigned.type != "assignment"
        or tsc.text(assigned.child_by_field_name("left")) != "__all__"
    ):
        return None
    value = assigned.child_by_field_name("right")
    if value is None or value.type not in ("list", "tuple"):
        return None
    names: list[str] = []
    for item in value.named_children:
        if item.type == "comment":
            continue
        parts = [c for c in item.named_children if c.type not in _STRING_DELIMITERS]
        if item.type != "string" or any(c.type != "string_content" for c in parts):
            return None
        names.append("".join(tsc.text(c) for c in parts))
    return names


def _mentions_all(node: Node) -> bool:
    """Whether the name `__all__` appears anywhere in `node`."""
    stack = [node]
    while stack:
        n = stack.pop()
        if n.type == "identifier" and n.text == b"__all__":
            return True
        stack.extend(n.named_children)
    return False


__all__ = ["PythonParser"]
