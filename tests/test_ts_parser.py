"""The TypeScript parser adapter: units, export status, sub-blocks, tokens, statements (F11)."""

from pathlib import Path

import pytest
from fixtures import GitFixture

from toki.adapters.git_repo import GitRepo
from toki.adapters.ts_parser import TypeScriptParser
from toki.model import Change, FileExports, Level, LineRange, ReExport, TokenKind, Unit
from toki.ports import Parser
from toki.stages.map_units import map_units

PARSER = TypeScriptParser()


def _parse(source: str, path: str = "src/a.ts") -> dict[str, Unit]:
    return {u.symbol: u for u in PARSER.parse(path, source)}


def _functions(source: str, path: str = "src/a.ts") -> dict[str, bool]:
    """Function symbols with their export status."""
    return {u.symbol: u.exported for u in PARSER.parse(path, source) if u.level is Level.FUNCTION}


def test_it_is_a_parser() -> None:
    assert isinstance(PARSER, Parser)
    assert PARSER.supports("src/a.ts") and PARSER.supports("src/b.tsx")
    assert not PARSER.supports("src/c.js")


def test_declarations_arrows_and_function_expressions_assigned_to_names() -> None:
    source = """\
export function a() { return 1 }
function b() { return 2 }
export const c = async (x: number) => x + 1, d = function named() {}
const e = (() => 3) as () => number
obj.f = function () {}
"""
    assert _functions(source) == {
        "a": True,
        "b": False,
        "c": True,
        "d": True,
        "e": False,
        "obj.f": False,
    }


def test_export_lists_and_default_exports_mark_local_names() -> None:
    source = """\
function a() {}
function b() {}
function c() {}
export { a, b as bee }
export default c
export { d } from './d'
export default function () {}
"""
    assert _functions(source) == {"a": True, "b": True, "c": True, "default": True}


def test_members_of_an_anonymous_default_class_are_exported() -> None:
    source = """\
export default class {
  handle(req: Request) { return req }
}
"""
    assert _functions(source) == {"handle": True}


def test_class_members_take_the_class_name_and_its_export_status() -> None:
    source = """\
export class Router {
  constructor() { this.x = 1 }
  static build() { return new Router() }
  get size() { return 0 }
  handle = (req: Request) => req
  private hidden() {}
  #secret() {}
  abstractLike(): void
}
class Local {
  run() {}
}
"""
    assert _functions(source) == {
        "Router.constructor": True,
        "Router.build": True,
        "Router.size": True,
        "Router.handle": True,
        "Router.hidden": False,
        "Router.#secret": False,
        "Local.run": False,
    }


def test_overload_signatures_are_not_units_and_the_implementation_is() -> None:
    source = """\
export function pick(a: string): string
export function pick(a: number): number
export function pick(a: any): any {
  return a
}
"""
    units = PARSER.parse("src/a.ts", source)
    assert [(u.symbol, u.lines) for u in units] == [("pick", LineRange(3, 5))]


def test_decorators_belong_to_the_method_they_decorate() -> None:
    source = """\
@Controller()
export class Api {
  @Get('/')
  @Auth()
  list() {
    return []
  }
}
"""
    unit = _parse(source)["Api.list"]
    assert unit.lines == LineRange(3, 7)
    assert unit.code.startswith("  @Get('/')")


def test_nested_functions_and_object_methods_get_dotted_symbols() -> None:
    source = """\
export const helpers = {
  join(a: string, b: string) { return a + b },
  split: (s: string) => s.split(','),
}
export function outer() {
  function inner() {
    for (const x of xs) { use(x) }
  }
  xs.forEach((x) => { if (x) { use(x) } })
  return inner
}
"""
    units = _parse(source)
    assert _functions(source) == {
        "helpers.join": True,
        "helpers.split": True,
        "outer": True,
        "outer.inner": False,
    }
    # A block in a nested unit belongs to it; one in an anonymous callback to the outer unit.
    assert units["outer.inner.for@1"].parent == units["outer.inner"].id
    assert units["outer.if@1"].parent == units["outer"].id


def test_sub_blocks_cover_loops_branches_try_and_switch_cases() -> None:
    source = """\
function f(x: number) {
  for (let i = 0; i < x; i++) {
    a(i)
  }
  while (x) { x-- }
  do { x++ } while (x < 3)
  if (x) {
    b()
  } else if (x > 1) {
    c()
  } else {
    d()
  }
  try { e() } catch (err) { g(err) } finally { h() }
  switch (x) {
    case 1:
      k()
      break
    default:
      m()
  }
}
"""
    blocks = [
        (u.symbol, u.lines.start, u.lines.end)
        for u in PARSER.parse("src/a.ts", source)
        if u.level is Level.BLOCK
    ]
    assert blocks == [
        ("f.for@1", 2, 4),
        ("f.while@2", 5, 5),
        ("f.do@3", 6, 6),
        ("f.if@4", 7, 9),
        ("f.if@5", 9, 11),
        ("f.else@6", 11, 13),
        ("f.try@7", 14, 14),
        ("f.catch@8", 14, 14),
        ("f.finally@9", 14, 14),
        ("f.case@10", 16, 18),
        ("f.case@11", 19, 20),
    ]
    assert _parse(source)["f.if@4"].code == "  if (x) {\n    b()\n  }"


def test_an_anonymous_callbacks_body_is_a_sub_block_numbered_apart() -> None:
    source = """\
function f(xs: number[]) {
  if (xs.length) { a() }
  xs.forEach((x) => {
    const y = x + 1
    if (y) { b(y) }
  })
  xs.map((x) => x * 2)
  run(function () { c() })
  for (const x of xs) { d(x) }
}
describe("top", () => { e() })
"""
    units = _parse(source)
    blocks = [(s, u.lines.start, u.lines.end) for s, u in units.items() if u.level is Level.BLOCK]
    # The other kinds keep the numbers they had without callbacks; an arrow with an expression
    # body and a callback outside every function unit give none.
    assert blocks == [
        ("f.if@1", 2, 2),
        ("f.callback@1", 3, 6),
        ("f.if@2", 5, 5),
        ("f.callback@2", 8, 8),
        ("f.for@3", 9, 9),
    ]
    callback = units["f.callback@1"]
    assert callback.parent == units["f"].id
    assert [s.kind for s in callback.statements] == [
        "lexical_declaration",
        "if_statement",
        "expression_statement",
    ]


def test_tokens_are_tagged_and_index_the_unit_code() -> None:
    source = """\
function f(name: string) {
  // a comment
  const n = 42, ok = true, none = null, re = /a+/g
  return `hi ${name}!` + 'x' + this.y
}
"""
    unit = _parse(source)["f"]
    tagged = [(t.text, t.kind, t.literal_type) for t in unit.tokens]
    assert ("// a comment", TokenKind.OTHER, None) not in tagged
    assert ("name", TokenKind.IDENTIFIER, None) in tagged
    assert ("string", TokenKind.KEYWORD, None) in tagged  # the type keyword
    assert ("const", TokenKind.KEYWORD, None) in tagged
    assert ("this", TokenKind.KEYWORD, None) in tagged
    assert ("y", TokenKind.IDENTIFIER, None) in tagged
    assert ("42", TokenKind.LITERAL, "number") in tagged
    assert ("true", TokenKind.LITERAL, "boolean") in tagged
    assert ("null", TokenKind.LITERAL, "null") in tagged
    assert ("/a+/g", TokenKind.LITERAL, "regex") in tagged
    assert ("'x'", TokenKind.LITERAL, "string") in tagged
    # A template with a substitution: literal text, then the tokens inside `${}`.
    assert ("hi ", TokenKind.LITERAL, "string") in tagged
    assert ("!", TokenKind.LITERAL, "string") in tagged
    for t in unit.tokens:
        assert unit.code[t.start : t.end] == t.text


def test_offsets_count_characters_not_bytes() -> None:
    source = "const é = 'ü'\nfunction f() {\n  return 'ñ' + x\n}\n"
    unit = _parse(source)["f"]
    for t in unit.tokens:
        assert unit.code[t.start : t.end] == t.text
    for s in unit.statements:
        assert unit.code[s.start : s.end] == "return 'ñ' + x"


def test_statements_are_ordered_non_overlapping_with_compound_headers() -> None:
    source = """\
function f(xs: number[]) {
  let total = 0
  for (const x of xs) {
    if (x > 0) {
      total += x
    }
  }
  return total
}
const g = (a: number) => a * 2
"""
    units = _parse(source)
    f = units["f"]
    got = [(s.kind, f.code[s.start : s.end], s.lines.start) for s in f.statements]
    assert got == [
        ("lexical_declaration", "let total = 0", 2),
        ("for_in_statement", "for (const x of xs)", 3),
        ("if_statement", "if (x > 0)", 4),
        ("expression_statement", "total += x", 5),
        ("return_statement", "return total", 8),
    ]
    ends = [s.end for s in f.statements]
    starts = [s.start for s in f.statements]
    assert all(e <= s for e, s in zip(ends, starts[1:], strict=False))
    g = units["g"]
    assert [(s.kind, g.code[s.start : s.end]) for s in g.statements] == [("expression", "a * 2")]


def test_statements_count_the_named_nodes_wholly_inside_them() -> None:
    source = """\
function f(a: number) {
  const x = a + 1 // a comment
  if (x > 2) {
    return x
  }
}
"""
    f = _parse(source)["f"]
    # const x = a + 1: declaration, declarator, x, binary expression, a, 1; the comment
    # falls inside the span (no semicolon) but is not counted.
    # if (x > 2): the condition only, not the if statement round its body.
    # return x: the statement and x.
    assert [(f.code[s.start : s.end], s.nodes) for s in f.statements] == [
        ("const x = a + 1 // a comment", 6),
        ("if (x > 2)", 4),
        ("return x", 2),
    ]


def test_tsx_files_parse_with_the_tsx_grammar() -> None:
    source = """\
export const Card = ({ title }: { title: string }) => {
  if (!title) {
    return null
  }
  return <div className="card">{title}</div>
}
"""
    units = _parse(source, "src/card.tsx")
    assert units["Card"].exported
    assert "Card.if@1" in units
    kinds = {(t.text, t.kind) for t in units["Card"].tokens}
    assert ("div", TokenKind.IDENTIFIER) in kinds


def test_map_units_with_the_real_parser_on_a_git_repository(tmp_path: Path) -> None:
    fx = GitFixture(tmp_path / "repo")
    fx.write(
        "src/util.ts",
        "export class Bag {\n  sum(xs: number[]) {\n    let s = 0\n"
        "    for (const x of xs) {\n      s += x\n    }\n    return s\n  }\n}\n",
    )
    base = fx.commit("base")
    fx.write(
        "src/util.ts",
        "export class Bag {\n  sum(xs: number[]) {\n    let s = 0\n"
        "    for (const x of xs) {\n      s = s + x\n    }\n    return s\n  }\n}\n",
    )
    head = fx.commit("head")
    result = map_units(GitRepo(fx.root), PARSER, base, head)
    assert {u.id: (u.change, u.changed_lines) for u in result.units} == {
        "src/util.ts:Bag.sum:function:2-8": (Change.MODIFIED, (LineRange(5, 5),)),
        "src/util.ts:Bag.sum.for@1:block:4-6": (Change.MODIFIED, (LineRange(5, 5),)),
    }
    assert result.excluded == {
        "src/util.ts:Bag.sum:function:2-8",
        "src/util.ts:Bag.sum.for@1:block:4-6",
    }


def test_exports_lists_own_names_and_re_exports() -> None:
    source = """\
export * from './a';
export * as ns from './b';
export { x, y as z } from "./c";
export function f() {}
export default function g() {}
export const h = () => 1, k = 2;
export class C {}
function n() {}
export { n as o };
import { q } from './q';
"""
    assert TypeScriptParser().exports("src/i.ts", source) == FileExports(
        (("f", "f"), ("default", "g"), ("h", "h"), ("k", "k"), ("C", "C"), ("o", "n")),
        (ReExport("./a"), ReExport("./b", None, "ns"), ReExport("./c", (("x", "x"), ("y", "z")))),
    )


def test_an_anonymous_default_export_names_the_default_unit() -> None:
    parser = TypeScriptParser()
    source = "export default function () { return 1 }\n"
    assert parser.exports("src/i.tsx", source).local == (("default", "default"),)
    assert parser.parse("src/i.tsx", source)[0].symbol == "default"


def test_a_function_sharing_a_name_with_an_exported_type_is_not_exported() -> None:
    source = "export type Foo = number;\nfunction Foo() { return 1; }\n"
    (unit,) = TypeScriptParser().parse("src/t.ts", source)
    assert unit.symbol == "Foo" and not unit.exported


@pytest.mark.parametrize(
    "source",
    [
        "export = foo;\n",
        "export namespace N { export function g() {} }\n",
        "export import A = B.C;\n",
    ],
)
def test_an_export_form_the_walk_does_not_model_is_opaque(source: str) -> None:
    assert TypeScriptParser().exports("src/i.ts", source).opaque


def test_an_imported_name_exported_again_is_a_re_export() -> None:
    source = (
        'import d, { a as b } from "./x";\nimport * as ns from "./y";\n'
        'import q = require("./z");\nexport { b, ns, q };\nexport default d;\n'
    )
    assert TypeScriptParser().exports("src/i.ts", source) == FileExports(
        (),
        (
            ReExport("./x", (("a", "b"),)),
            ReExport("./y", None, "ns"),
            ReExport("./z", None, "q"),
            ReExport("./x", (("default", "default"),)),
        ),
    )
