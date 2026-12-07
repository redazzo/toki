"""The Python parser adapter: units, export status, sub-blocks, tokens, statements (F11)."""

from pathlib import Path

import pytest
from fixtures import GitFixture

from toki.adapters.git_repo import GitRepo
from toki.adapters.py_parser import PythonParser
from toki.model import (
    Change,
    FileExports,
    Level,
    LineRange,
    TokenKind,
    Unit,
    raw_fingerprint,
    statement_runs,
)
from toki.ports import Parser
from toki.stages.map_units import map_units

PARSER = PythonParser()


def _parse(source: str, path: str = "src/a.py") -> dict[str, Unit]:
    return {u.symbol: u for u in PARSER.parse(path, source)}


def _functions(source: str, path: str = "src/a.py") -> dict[str, bool]:
    """Function symbols with their export status."""
    return {u.symbol: u.exported for u in PARSER.parse(path, source) if u.level is Level.FUNCTION}


def test_it_is_a_parser() -> None:
    assert isinstance(PARSER, Parser)
    assert PARSER.supports("src/a.py") and PARSER.supports("src/b.pyi")
    assert not PARSER.supports("src/c.ts")


def test_top_level_functions_are_exported_unless_private() -> None:
    source = """\
def a():
    return 1
async def _b():
    return 2
if TYPE_CHECKING:
    def c():
        pass
f = lambda x: x + 1
"""
    assert _functions(source) == {"a": True, "_b": False, "c": True}


def test_a_literal_all_decides_what_is_exported() -> None:
    source = """\
__all__ = ["b", '_c']
def a(): pass
def b(): pass
def _c(): pass
"""
    assert _functions(source) == {"a": False, "b": True, "_c": True}


@pytest.mark.parametrize(
    "assignment",
    [
        "__all__ = names()\n",
        '__all__ = ["a"]\n__all__ += ["b"]\n',
        '__all__ = [f"{x}"]\n',
        '__all__ = ["a"]\n__all__.append("c")\n',
        '__all__ = ["a"]\nif X:\n    __all__.extend(["c"])\n',
    ],
)
def test_an_all_that_is_not_one_literal_falls_back_to_the_underscore_rule(
    assignment: str,
) -> None:
    source = assignment + "def a(): pass\ndef _b(): pass\n"
    assert _functions(source) == {"a": True, "_b": False}


def test_class_members_take_the_class_name_and_its_export_status() -> None:
    source = """\
class Router:
    def __init__(self):
        self.x = 1
    @staticmethod
    def build():
        return Router()
    def _hidden(self): pass
    def __private(self): pass
    class Inner:
        def run(self): pass
class _Local:
    def run(self): pass
    def __len__(self): return 0
"""
    assert _functions(source) == {
        "Router.__init__": True,
        "Router.build": True,
        "Router._hidden": False,
        "Router.__private": False,
        "Router.Inner.run": True,
        "_Local.run": False,
        "_Local.__len__": False,
    }


def test_stub_bodies_are_units() -> None:
    source = """\
class P(Protocol):
    def size(self) -> int: ...
"""
    units = PARSER.parse("src/a.py", source)
    assert [(u.symbol, u.lines) for u in units] == [("P.size", LineRange(2, 2))]


def test_decorators_belong_to_the_function_they_decorate() -> None:
    source = """\
@dataclass
class Api:
    @route('/')
    @auth()
    def list(self):
        return []
"""
    unit = _parse(source)["Api.list"]
    assert unit.lines == LineRange(3, 6)
    assert unit.code.startswith("    @route('/')")


def test_nested_functions_get_dotted_symbols() -> None:
    source = """\
def outer():
    def inner():
        for x in xs:
            use(x)
    xs.sort(key=lambda x: x if x else 0)
    if xs:
        use(xs)
    return inner
"""
    units = _parse(source)
    assert _functions(source) == {"outer": True, "outer.inner": False}
    # A block in a nested unit belongs to it.
    assert units["outer.inner.for@1"].parent == units["outer.inner"].id
    assert units["outer.if@1"].parent == units["outer"].id


def test_sub_blocks_cover_loops_branches_try_with_and_match_cases() -> None:
    source = """\
def f(x):
    for i in range(x):
        a(i)
    else:
        b()
    while x:
        x -= 1
    if x:
        b()
    elif x > 1:
        c()
    else:
        d()
    try:
        e()
    except ValueError as err:
        g(err)
    except:
        pass
    finally:
        h()
    with open(x) as fh:
        k(fh)
    match x:
        case 1:
            m()
        case _:
            n()
"""
    blocks = [
        (u.symbol, u.lines.start, u.lines.end)
        for u in PARSER.parse("src/a.py", source)
        if u.level is Level.BLOCK
    ]
    assert blocks == [
        ("f.for@1", 2, 3),
        ("f.else@2", 4, 5),
        ("f.while@3", 6, 7),
        ("f.if@4", 8, 9),
        ("f.if@5", 10, 11),
        ("f.else@6", 12, 13),
        ("f.try@7", 14, 15),
        ("f.except@8", 16, 17),
        ("f.except@9", 18, 19),
        ("f.finally@10", 20, 21),
        ("f.with@11", 22, 23),
        ("f.case@12", 25, 26),
        ("f.case@13", 27, 28),
    ]
    assert _parse(source)["f.if@4"].code == "    if x:\n        b()"


def test_tokens_are_tagged_and_index_the_unit_code() -> None:
    source = """\
def f(name: str):
    # a comment
    n, ok, none, pi = 42, True, None, 3.14
    return f"hi {name!r:>8}!" + 'x' + self.y
"""
    unit = _parse(source)["f"]
    tagged = [(t.text, t.kind, t.literal_type) for t in unit.tokens]
    assert ("# a comment", TokenKind.OTHER, None) not in tagged
    assert ("name", TokenKind.IDENTIFIER, None) in tagged
    assert ("str", TokenKind.IDENTIFIER, None) in tagged
    assert ("def", TokenKind.KEYWORD, None) in tagged
    assert ("return", TokenKind.KEYWORD, None) in tagged
    assert ("self", TokenKind.IDENTIFIER, None) in tagged
    assert ("y", TokenKind.IDENTIFIER, None) in tagged
    assert ("42", TokenKind.LITERAL, "number") in tagged
    assert ("3.14", TokenKind.LITERAL, "number") in tagged
    assert ("True", TokenKind.LITERAL, "boolean") in tagged
    assert ("None", TokenKind.LITERAL, "null") in tagged
    assert ("'x'", TokenKind.LITERAL, "string") in tagged
    # An f-string with an interpolation: its delimiters, literal text, the tokens in `{}`.
    assert ('f"', TokenKind.OTHER, None) in tagged
    assert ("hi ", TokenKind.LITERAL, "string") in tagged
    assert (":>8", TokenKind.LITERAL, "string") in tagged
    assert ("!", TokenKind.LITERAL, "string") in tagged
    for t in unit.tokens:
        assert unit.code[t.start : t.end] == t.text or t.start == t.end  # structure tokens


def test_a_body_gives_structure_tokens_of_no_width() -> None:
    source = "def f(xs):\n    for x in xs:\n        g(x)\n    h()\n"
    unit = _parse(source)["f"]
    texts = [t.text for t in unit.tokens]
    # The body's last `<newline>` and `<dedent>` are on the unit's edge, so not the unit's.
    assert texts[texts.index(":") + 1 :] == [
        "<indent>", "for", "x", "in", "xs", ":", "<indent>", "g", "(", "x", ")",
        "<newline>", "<dedent>", "<newline>", "h", "(", ")",
    ]  # fmt: skip
    assert all(t.start == t.end for t in unit.tokens if t.text.startswith("<"))


def test_code_that_differs_only_in_nesting_does_not_hash_alike() -> None:
    inside = """\
def f(orders, ledger):
    total = 0
    count = 0
    for o in orders:
        total += o.amount
        count += 1
        ledger.flush(total, orders)
    report(total, count)
    return total
"""
    after = inside.replace("        ledger.flush(total, orders)\n", "").replace(
        "    report(", "    ledger.flush(total, orders)\n    report("
    )

    def hashes(source: str) -> list[str]:
        unit = _parse(source)["f"]
        return [raw_fingerprint(t) for _, t in statement_runs(unit)]

    a, b = hashes(inside), hashes(after)
    assert a[-1] != b[-1] and a[-2] != b[-2]


def test_a_run_hashes_alike_wherever_it_stands_in_its_function() -> None:
    first = "def g():\n    a = 1\n    b = 2\n    if a:\n        c()\n    d(a, b)\n"
    later = "def g():\n    z = 0\n" + first.split("\n", 1)[1] + "    return z\n"

    def hashes(source: str) -> list[str]:
        return [raw_fingerprint(t) for _, t in statement_runs(_parse(source)["g"])]

    assert set(hashes(first)) <= set(hashes(later))


def test_a_docstring_is_no_token_statement_or_node() -> None:
    source = '''\
def f(a):
    """Add one.

    More text.
    """
    return a + 1
'''
    unit = _parse(source)["f"]
    assert "Add" not in " ".join(t.text for t in unit.tokens)
    assert [(unit.code[s.start : s.end], s.nodes) for s in unit.statements] == [("return a + 1", 4)]
    # A string later in the body is an ordinary statement.
    later = _parse("def g():\n    x = 1\n    'not a docstring'\n")["g"]
    assert len(later.statements) == 2


def test_offsets_count_characters_not_bytes() -> None:
    source = "é = 'ü'\ndef f():\n    return 'ñ' + x\n"
    unit = _parse(source)["f"]
    for t in unit.tokens:
        assert unit.code[t.start : t.end] == t.text or t.start == t.end
    for s in unit.statements:
        assert unit.code[s.start : s.end] == "return 'ñ' + x"


def test_statements_are_ordered_non_overlapping_with_compound_headers() -> None:
    source = """\
def f(xs):
    total = 0
    for x in xs:
        if x > 0:
            total += x
    else:
        total = -1
    return total
"""
    f = _parse(source)["f"]
    got = [(s.kind, f.code[s.start : s.end], s.lines.start) for s in f.statements]
    assert got == [
        ("expression_statement", "total = 0", 2),
        ("for_statement", "for x in xs:", 3),
        ("if_statement", "if x > 0:", 4),
        ("expression_statement", "total += x", 5),
        ("expression_statement", "total = -1", 7),
        ("return_statement", "return total", 8),
    ]
    ends = [s.end for s in f.statements]
    starts = [s.start for s in f.statements]
    assert all(e <= s for e, s in zip(ends, starts[1:], strict=False))


def test_statements_count_the_named_nodes_wholly_inside_them() -> None:
    source = """\
def f(a):
    x = a + 1  # a comment
    if x > 2:
        return x
    s = 'k'
"""
    f = _parse(source)["f"]
    # x = a + 1: statement, assignment, x, binary operator, a, 1; not the comment.
    # if x > 2: the condition only (comparison, x, 2), not the if statement round its body.
    # return x: the statement and x, not the block round it alone.
    # s = 'k': statement, assignment, s, string and its content, not its quotes.
    assert [(f.code[s.start : s.end], s.nodes) for s in f.statements] == [
        ("x = a + 1", 6),
        ("if x > 2:", 3),
        ("return x", 2),
        ("s = 'k'", 5),
    ]


def test_map_units_with_the_real_parser_on_a_git_repository(tmp_path: Path) -> None:
    fx = GitFixture(tmp_path / "repo")
    fx.write(
        "src/util.py",
        "class Bag:\n    def sum(self, xs):\n        s = 0\n"
        "        for x in xs:\n            s += x\n        return s\n",
    )
    base = fx.commit("base")
    fx.write(
        "src/util.py",
        "class Bag:\n    def sum(self, xs):\n        s = 0\n"
        "        for x in xs:\n            s = s + x\n        return s\n",
    )
    head = fx.commit("head")
    result = map_units(GitRepo(fx.root), PARSER, base, head)
    assert {u.id: (u.change, u.changed_lines) for u in result.units} == {
        "src/util.py:Bag.sum:function:2-6": (Change.MODIFIED, (LineRange(5, 5),)),
        "src/util.py:Bag.sum.for@1:block:4-5": (Change.MODIFIED, (LineRange(5, 5),)),
    }


def test_exports_lists_own_top_level_names_and_no_imports() -> None:
    source = """\
import os
from .x import y
def f(): pass
class C: pass
a = b = 1
n: int = 2
_hidden = 3
try:
    import fast
    def g(): pass
except ImportError:
    pass
"""
    assert PARSER.exports("src/i.py", source) == FileExports(
        (("f", "f"), ("C", "C"), ("a", "a"), ("b", "b"), ("n", "n"), ("g", "g"))
    )


def test_exports_follow_a_literal_all_and_leave_out_imported_names() -> None:
    source = '__all__ = ("f", "y")\nfrom .x import y\ndef f(): pass\ndef h(): pass\n'
    assert PARSER.exports("src/i.py", source) == FileExports((("f", "f"),))


def test_exports_take_the_names_a_tuple_assignment_binds() -> None:
    source = '__all__ = ["a", "c"]\na, (b, c) = 1, (2, 3)\n[d, *e] = [4, 5]\nx.y = 6\n'
    assert PARSER.exports("src/i.py", source) == FileExports((("a", "a"), ("c", "c")))
    assert PARSER.exports("src/i.py", source.split("\n", 1)[1]) == FileExports(
        (("a", "a"), ("b", "b"), ("c", "c"), ("d", "d"), ("e", "e"))
    )
