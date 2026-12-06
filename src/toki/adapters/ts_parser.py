"""The `Parser` port for TypeScript and TSX, over py-tree-sitter and tree-sitter-typescript.

A **function unit** is a function with a body that has a name: a function declaration, a
class or object method, an arrow function or function expression assigned to a variable,
class field, object key or member (`obj.k = ...`), a named function expression, or an
anonymous `export default function`. Overload and abstract signatures have no body and are
not units; anonymous callbacks are part of the unit around them.

A **sub-block** is a loop, an `if` (condition and consequence), an `else` body, a `try`,
`catch` or `finally` body, or a `case` of a switch, inside a function unit. It belongs to the
nearest enclosing function unit, and sub-blocks of a nested unit belong to that unit only.

`exports` reads only the file's top-level `export` statements: the names it exports, each
with the local symbol it names, and its `export ... from` re-exports.

A unit's node starts at a method's decorators; `tree_sitter_common.UnitMaker` builds its
code and offsets.
"""

from collections.abc import Iterator, Sequence
from dataclasses import dataclass, field

import tree_sitter_typescript
from tree_sitter import Language, Node
from tree_sitter import Parser as TSParser

from toki.adapters import tree_sitter_common as tsc
from toki.model import FileExports, Level, ReExport, TokenKind, Unit

_FUNCTIONS = frozenset(
    {
        "function_declaration",
        "generator_function_declaration",
        "function_expression",
        "generator_function",
        "arrow_function",
        "method_definition",
    }
)
_CLASSES = frozenset({"class_declaration", "abstract_class_declaration", "class"})
# Wrappers around an assigned value that do not change what it is.
_TRANSPARENT = frozenset(
    {"parenthesized_expression", "as_expression", "satisfies_expression", "non_null_expression"}
)
_LOOPS = {
    "for_statement": "for",
    "for_in_statement": "for",
    "while_statement": "while",
    "do_statement": "do",
}
_LITERALS = {
    "string": "string",
    "template_string": "string",
    "jsx_text": "string",
    "number": "number",
    "true": "boolean",
    "false": "boolean",
    "null": "null",
    "undefined": "undefined",
    "regex": "regex",
}
_IDENTIFIERS = frozenset(
    {
        "identifier",
        "property_identifier",
        "private_property_identifier",
        "shorthand_property_identifier",
        "shorthand_property_identifier_pattern",
        "type_identifier",
        "statement_identifier",
        "nested_identifier",
    }
)
_SKIPPED = frozenset({"comment", "html_comment", "hash_bang_line"})


class TypeScriptParser:
    """Parses `.ts`, `.mts`, `.cts` and `.tsx` files into function units and sub-blocks."""

    def __init__(self) -> None:
        self._ts = TSParser(Language(tree_sitter_typescript.language_typescript()))
        self._tsx = TSParser(Language(tree_sitter_typescript.language_tsx()))

    def supports(self, path: str) -> bool:
        return path.endswith((".ts", ".mts", ".cts", ".tsx"))

    def parse(self, path: str, source: str) -> Sequence[Unit]:
        """Every function unit in the file by position, then every sub-block by position.

        tree-sitter recovers from syntax errors, so a file that does not parse cleanly still
        gives the units it can find.
        """
        parser = self._tsx if path.endswith(".tsx") else self._ts
        data = source.encode("utf-8")
        tree = parser.parse(data)
        return _FileParse(path, source, data).run(tree.root_node)

    def exports(self, path: str, source: str) -> FileExports:
        """The names the file's top-level `export` statements export, and its re-exports."""
        parser = self._tsx if path.endswith(".tsx") else self._ts
        return _file_exports(parser.parse(source.encode("utf-8")).root_node)


@dataclass
class _Pending:
    """A function unit found by the walk, before it becomes a `Unit`."""

    symbol: str
    start: int  # byte offset of the unit's first byte (decorators included)
    end: int
    function: Node
    exported: bool
    blocks: int = 0  # sub-blocks numbered so far
    unit: Unit | None = field(default=None, repr=False)


@dataclass(frozen=True)
class _Frame:
    """One node still to visit, with what the walk knows about where it is."""

    node: Node
    scope: tuple[str, ...]  # names of the enclosing classes, objects and units
    exported: bool  # the enclosing class or object is reachable from outside the file
    owner: _Pending | None  # the nearest enclosing function unit


class _FileParse(tsc.UnitMaker):
    def __init__(self, path: str, source: str, data: bytes) -> None:
        super().__init__(path, source, data)
        self.export_names: set[str] = set()

    # --- the walk ---------------------------------------------------------------------

    def run(self, root: Node) -> list[Unit]:
        self.index(_tokens(root), tsc.named_spans(root, _SKIPPED))
        self.export_names = _export_names(root)
        functions: list[Unit] = []
        blocks: list[Unit] = []
        stack = [_Frame(root, (), False, None)]
        while stack:
            frame = stack.pop()
            stack.extend(reversed(self._visit(frame, functions, blocks)))
        functions.sort(key=lambda u: (u.lines.start, u.lines.end))
        blocks.sort(key=lambda u: (u.lines.start, u.lines.end))
        return functions + blocks

    def _visit(self, frame: _Frame, functions: list[Unit], blocks: list[Unit]) -> list[_Frame]:
        """Record the unit or sub-block at `frame.node`, if any; return the frames under it."""
        node, scope, exported, owner = frame.node, frame.scope, frame.exported, frame.owner
        found = self._function_unit(frame)
        if found is not None:
            parent = (*scope, found.symbol)
            found.symbol = ".".join(parent)
            found.unit = self._unit(found)
            functions.append(found.unit)
            # Walk the function's own children, so its node is not found a second time.
            return [_Frame(c, parent, False, found) for c in found.function.children]
        if owner is not None:
            block = self._block(node, owner)
            if block is not None:
                blocks.append(block)
        name = self._scope_name(node)
        if name is not None:
            scope = (*scope, name)
        if name is not None or node.type in _CLASSES:
            # An anonymous class (`export default class { ... }`) adds no name, but its
            # export status still passes to its members.
            exported = self._container_exported(node, exported, owner)
        return [_Frame(c, scope, exported, owner) for c in node.children]

    def _function_unit(self, frame: _Frame) -> _Pending | None:
        """The function unit `frame.node` defines, with its name and export status."""
        node, nested = frame.node, frame.owner is not None
        t = node.type
        if t in ("function_declaration", "generator_function_declaration"):
            name = tsc.name(node.child_by_field_name("name"))
            return _Pending(name, node.start_byte, node.end_byte, node, self._top_level(node))
        if t == "method_definition":
            name = tsc.name(node.child_by_field_name("name"))
            public = frame.exported and not nested and not _is_private(node)
            return _Pending(name, _decorated_start(node), node.end_byte, node, public)
        if t in ("variable_declarator", "public_field_definition", "pair", "assignment_expression"):
            key = {"pair": "key", "assignment_expression": "left"}.get(t, "name")
            value = node.child_by_field_name("right" if t == "assignment_expression" else "value")
            fn = _unwrap(value)
            if fn is None or fn.type not in _FUNCTIONS:
                return None
            name = tsc.name(node.child_by_field_name(key))
            if t == "variable_declarator":
                public = self._top_level(node)
            elif t == "assignment_expression":
                public = False
            else:
                public = frame.exported and not nested and not _is_private(node)
            start = _decorated_start(node) if t == "public_field_definition" else node.start_byte
            return _Pending(name, start, node.end_byte, fn, public)
        if t in ("function_expression", "generator_function"):
            name_node = node.child_by_field_name("name")
            parent = node.parent
            if name_node is not None:
                return _Pending(tsc.name(name_node), node.start_byte, node.end_byte, node, False)
            if parent is not None and parent.type == "export_statement":
                return _Pending("default", node.start_byte, node.end_byte, node, True)
        return None

    def _top_level(self, node: Node) -> bool:
        """True when a top-level declaration is exported, inline or by an `export` list."""
        decl = node.parent if node.type == "variable_declarator" else node
        if decl is None or decl.parent is None:
            return False
        if decl.parent.type == "export_statement":
            return True
        return decl.parent.type == "program" and (
            tsc.text(node.child_by_field_name("name")) in self.export_names
        )

    def _scope_name(self, node: Node) -> str | None:
        """The name a class, or an object assigned to a name, adds to its members' symbols."""
        if node.type in _CLASSES:
            name = node.child_by_field_name("name")
            return tsc.text(name) if name is not None else None
        if node.type in ("variable_declarator", "pair"):
            value = _unwrap(node.child_by_field_name("value"))
            if value is not None and value.type in ("object", "class"):
                return tsc.name(node.child_by_field_name("name" if node.type != "pair" else "key"))
        return None

    def _container_exported(self, node: Node, exported: bool, owner: _Pending | None) -> bool:
        if owner is not None:
            return False
        if node.type in ("class_declaration", "abstract_class_declaration", "variable_declarator"):
            return self._top_level(node)
        if node.parent is not None and node.parent.type == "export_statement":
            return True  # `export default class { ... }`
        return exported  # a class expression or nested object inherits its container's

    # --- building units ---------------------------------------------------------------

    def _unit(self, p: _Pending) -> Unit:
        body = p.function.child_by_field_name("body")
        if body is None:
            stmts: list[tsc.RawStatement] = []
        elif body.type == "statement_block":
            stmts = list(_statements(body, self.data))
        else:  # an arrow function's expression body
            stmts = [("expression", body.start_byte, body.end_byte)]
        return self.make(p.symbol, Level.FUNCTION, p.start, p.end, stmts, p.exported, None)

    def _block(self, node: Node, owner: _Pending) -> Unit | None:
        """The sub-block `node` opens inside `owner`, or None."""
        t = node.type
        start, end = node.start_byte, node.end_byte
        if t in _LOOPS:
            kind, stmts = _LOOPS[t], list(_statements(node, self.data))
        elif t == "if_statement":
            cons = node.child_by_field_name("consequence")
            if cons is None:
                return None
            kind, end = "if", cons.end_byte
            stmts = list(tsc.header(node.type, start, cons.start_byte, self.data))
            stmts += _statements(cons, self.data)
        elif t == "else_clause":
            body = node.named_children[-1] if node.named_children else None
            if body is None or body.type == "if_statement":
                return None  # `else if`: the inner `if` is the block
            kind, stmts = "else", list(_statements(body, self.data))
        elif t == "try_statement":
            body = node.child_by_field_name("body")
            if body is None:
                return None
            kind, end = "try", body.end_byte
            stmts = list(_statements(body, self.data))
        elif t in ("catch_clause", "finally_clause", "switch_case", "switch_default"):
            kind = {"catch_clause": "catch", "finally_clause": "finally"}.get(t, "case")
            stmts = list(_statements(node, self.data))
        else:
            return None
        owner.blocks += 1
        assert owner.unit is not None
        symbol = f"{owner.symbol}.{kind}@{owner.blocks}"
        return self.make(symbol, Level.BLOCK, start, end, stmts, False, owner.unit.id)


# --- helpers over TypeScript nodes ----------------------------------------------------


def _unwrap(node: Node | None) -> Node | None:
    while node is not None and node.type in _TRANSPARENT:
        node = node.named_children[0] if node.named_children else None
    return node


def _is_private(node: Node) -> bool:
    """True for a `private` or `#name` class member."""
    name = node.child_by_field_name("name")
    if name is not None and name.type == "private_property_identifier":
        return True
    return any(
        c.type == "accessibility_modifier" and tsc.text(c) == "private" for c in node.children
    )


def _decorated_start(node: Node) -> int:
    """The start of a class member, moved back over the decorators just before it."""
    start = node.start_byte
    sibling = node.prev_named_sibling
    while sibling is not None and sibling.type == "decorator":
        start = sibling.start_byte
        sibling = sibling.prev_named_sibling
    return start


def _export_names(root: Node) -> set[str]:
    """Local names exported by `export { a, b as c }` or `export default a` (not re-exports).
    Not `export type T`: a type and a function may share a name, and only the type is
    exported then."""
    return _scan_exports(root)[1]


_DECLARATIONS = frozenset(
    {
        "function_declaration",
        "generator_function_declaration",
        "class_declaration",
        "abstract_class_declaration",
        "enum_declaration",
        "interface_declaration",
        "type_alias_declaration",
    }
)
# Exported declarations `_file_exports` does not follow into: the file is then `opaque`.
_OPAQUE = frozenset({"internal_module", "module", "import_alias"})


def _file_exports(root: Node) -> FileExports:
    """Every (exported name, local symbol) and re-export of the top-level `export` statements,
    and whether an export form is `opaque`. An imported name exported again
    (`import { g } from "./g"; export { g }`) is a re-export from the import's source."""
    return _scan_exports(root)[0]


def _scan_exports(root: Node) -> tuple[FileExports, set[str]]:
    """`_file_exports`, and the names `_export_names` gives, in one walk."""
    local: list[tuple[str, str]] = []
    reexports: list[ReExport] = []
    named: set[str] = set()  # from an export clause or `export default <identifier>`
    imports: dict[str, tuple[str, str | None]] = {}
    opaque = False
    for stmt in root.named_children:
        if stmt.type == "import_statement":
            imports |= _imports(stmt)
            continue
        if stmt.type != "export_statement":
            continue
        source = stmt.child_by_field_name("source")
        clause = next((c for c in stmt.named_children if c.type == "export_clause"), None)
        specs = [] if clause is None else [_specifier(s) for s in clause.named_children]
        if source is not None:
            specifier = tsc.text(source)[1:-1]
            ns = next((c for c in stmt.named_children if c.type == "namespace_export"), None)
            if ns is not None:
                reexports.append(ReExport(specifier, None, tsc.text(ns.named_children[0])))
            elif clause is not None:
                reexports.append(ReExport(specifier, tuple(specs)))
            else:
                reexports.append(ReExport(specifier))
            continue
        local += [(alias, name) for name, alias in specs]
        named |= {name for name, _ in specs}
        default = any(c.type == "default" for c in stmt.children)
        decl = stmt.child_by_field_name("declaration")
        value = stmt.child_by_field_name("value")
        if any(c.type == "=" for c in stmt.children) or any(
            c.type in _OPAQUE for c in stmt.named_children
        ):  # `export = x`, `export namespace N {}`, `export import A = B`
            opaque = True
        elif decl is not None and decl.type in _DECLARATIONS:
            name = tsc.text(decl.child_by_field_name("name"))
            local.append(("default" if default else name, name))
        elif decl is not None and decl.type in ("lexical_declaration", "variable_declaration"):
            for d in decl.named_children:
                ident = d.child_by_field_name("name") if d.type == "variable_declarator" else None
                if ident is not None and ident.type == "identifier":
                    local.append((tsc.text(ident), tsc.text(ident)))
        elif value is not None:
            # `export default foo`, or an anonymous `export default function`, unit `default`
            named_value = value.type == "identifier"
            if named_value:
                named.add(tsc.text(value))
            local.append(("default", tsc.text(value) if named_value else "default"))
    own: list[tuple[str, str]] = []
    for exported, name in local:
        if name not in imports:
            own.append((exported, name))
            continue
        specifier, imported = imports[name]
        if imported is None:  # `import * as ns`, then `export { ns }`
            reexports.append(ReExport(specifier, None, exported))
        else:
            reexports.append(ReExport(specifier, ((imported, exported),)))
    return FileExports(tuple(own), tuple(reexports), opaque), named


def _imports(stmt: Node) -> dict[str, tuple[str, str | None]]:
    """Each local name one `import` statement binds, with (specifier, imported name): `d` of
    `import d` is "default", `b` of `{ a as b }` is "a"; None for `* as ns` and
    `import q = require(...)`, which bind the whole module."""
    source = stmt.child_by_field_name("source")
    found: dict[str, tuple[str, str | None]] = {}
    for clause in stmt.named_children:
        if clause.type == "import_require_clause" and clause.named_children:
            req = next((c for c in clause.named_children if c.type == "string"), None)
            if req is not None:
                found[tsc.text(clause.named_children[0])] = (tsc.text(req)[1:-1], None)
        if clause.type != "import_clause" or source is None:
            continue
        specifier = tsc.text(source)[1:-1]
        for part in clause.named_children:
            if part.type == "identifier":
                found[tsc.text(part)] = (specifier, "default")
            elif part.type == "namespace_import" and part.named_children:
                found[tsc.text(part.named_children[0])] = (specifier, None)
            elif part.type == "named_imports":
                for spec in part.named_children:
                    if spec.type == "import_specifier":
                        name, alias = _specifier(spec)
                        found[alias] = (specifier, name)
    return found


def _specifier(spec: Node) -> tuple[str, str]:
    """(name, name exported as) of one `a` or `a as b` in an export clause."""
    name = tsc.text(spec.child_by_field_name("name"))
    alias = spec.child_by_field_name("alias")
    return name, tsc.text(alias) if alias is not None else name


def _tokens(root: Node) -> Iterator[tsc.RawToken]:
    """Every token of the file in order: (start byte, end byte, kind, literal type).

    Comments are left out. A string, number or regex is one literal token; a template string
    with substitutions gives literal tokens for its text and ordinary tokens inside `${}`.
    """
    stack = [root]
    while stack:
        node = stack.pop()
        t = node.type
        if t in _SKIPPED:
            continue
        if t == "template_string" and any(c.type == "template_substitution" for c in node.children):
            yield from _template(node)
            continue
        if t in _LITERALS and node.is_named:  # the type keywords `string` and `number` are not
            yield node.start_byte, node.end_byte, TokenKind.LITERAL, _LITERALS[t]
            continue
        if node.child_count == 0:
            if node.end_byte > node.start_byte:
                yield node.start_byte, node.end_byte, tsc.leaf_kind(node, _IDENTIFIERS), None
            continue
        stack.extend(reversed(node.children))


def _template(node: Node) -> Iterator[tsc.RawToken]:
    """A template string with substitutions: literal text tokens, and the tokens in `${}`."""
    prev = node.start_byte
    for child in node.children:
        if child.type == "`" or child.type == "template_substitution":
            if child.start_byte > prev:
                yield prev, child.start_byte, TokenKind.LITERAL, "string"
            if child.type == "`":
                yield child.start_byte, child.end_byte, TokenKind.OTHER, None
            else:
                yield from _tokens(child)
            prev = child.end_byte


def _statements(node: Node, data: bytes) -> Iterator[tsc.RawStatement]:
    """The statement nodes under `node`, in order and without overlap: (kind, start, end).

    A simple statement is one node. A compound statement gives a node for its header (the
    condition, loop clause, `catch (e)` or `case x:`), then the statements of its bodies.
    A nested function or class declaration is one node.
    """
    t = node.type
    body = node.child_by_field_name("body")
    if t in ("statement_block", "switch_body", "else_clause", "finally_clause"):
        for child in node.named_children:
            if child.type not in _SKIPPED:
                yield from _statements(child, data)
    elif t == "if_statement":
        cons = node.child_by_field_name("consequence")
        alt = node.child_by_field_name("alternative")
        if cons is not None:
            yield from tsc.header(t, node.start_byte, cons.start_byte, data)
            yield from _statements(cons, data)
        if alt is not None:
            yield from _statements(alt, data)
    elif t == "do_statement" and body is not None:
        yield from _statements(body, data)
        yield from tsc.header(t, body.end_byte, node.end_byte, data)
    elif t in ("for_statement", "for_in_statement", "while_statement", "switch_statement"):
        if body is not None:
            yield from tsc.header(t, node.start_byte, body.start_byte, data)
            yield from _statements(body, data)
    elif t == "try_statement":
        for name in ("body", "handler", "finalizer"):
            part = node.child_by_field_name(name)
            if part is not None:
                yield from _statements(part, data)
    elif t == "catch_clause" and body is not None:
        if node.child_by_field_name("parameter") is not None:
            yield from tsc.header(t, node.start_byte, body.start_byte, data)
        yield from _statements(body, data)
    elif t in ("switch_case", "switch_default"):
        colon = next((i for i, c in enumerate(node.children) if c.type == ":"), None)
        rest = node.children[colon + 1 :] if colon is not None else []
        end = node.children[colon].end_byte if colon is not None else node.end_byte
        yield from tsc.header(t, node.start_byte, end, data)
        for child in rest:
            if child.is_named and child.type not in _SKIPPED:
                yield from _statements(child, data)
    elif t == "labeled_statement" and body is not None:
        yield from _statements(body, data)
    elif t not in _SKIPPED:
        yield t, node.start_byte, node.end_byte


__all__ = ["TypeScriptParser"]
