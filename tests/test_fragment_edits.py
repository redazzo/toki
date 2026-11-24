"""The edited-copy generator (`experiments/fragment_edits.py`): each edit kind on small plants,
what `check` refuses, the skip reasons, and the document `generate` writes. Small TypeScript
files stand in for the target; the real parser reads them."""

import functools
import random
from pathlib import Path
from typing import Any

import pytest
from fixtures import GitFixture

from experiments import fragment_edits as edits
from experiments import fragments, runner
from yotadiff.adapters.git_repo import GitRepo
from yotadiff.adapters.ts_parser import TypeScriptParser
from yotadiff.model import Config, Unit, module_of

CONFIG = Config("v0")
PARSER = TypeScriptParser()
FILE = "src/view/page.ts"


def unit(code: str) -> Unit:
    return edits.wrap(PARSER, FILE, code)


def renamed(*codes: str) -> list[str] | None:
    return edits.rename([unit(c) for c in codes], "\n".join(codes))


def literals(*codes: str) -> list[str] | None:
    return edits.literal([unit(c) for c in codes], "\n".join(codes))


def inserted(code: str) -> list[str]:
    return list(edits.inserts(unit(code), ["go()"]))


def deleted(code: str) -> set[str]:
    return set(edits.deletes(unit(code), random.Random(1)))


def without(code: str, *rows: int) -> set[str]:
    """`code` with each one of `rows` (from 0) removed."""
    lines = code.split("\n")
    return {"\n".join(lines[:r] + lines[r + 1 :]) for r in rows}


# --- rename -----------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("code", "expected"),
    [
        ("const a = b\nlet c = a + b", "const value1 = b\nlet value2 = value1 + b"),
        # Property names, object keys and methods are kept.
        ("const a = x.a\nx?.a(a)\nf({ a: a, a() {} })",
         "const value1 = x.a\nx?.a(value1)\nf({ a: value1, a() {} })"),
        ("const a = 1\nf({ a, b }, { ...a }, [a])",
         "const value1 = 1\nf({ a: value1, b }, { ...value1 }, [value1])"),
        ("const { a, b: c, d = 1, ...e } = x\nf(a, b, c, d, e)",
         "const { a: value1, b: value2, d: value3 = 1, ...value4 } = x\n"
         "f(value1, b, value2, value3, value4)"),
        ("const [p, , { q }] = x\nf(p, q)",
         "const [value1, , { q: value2 }] = x\nf(value1, value2)"),
        ("xs.map((m, { n }) => m + n)\nxs.map(k => `${k}`)",
         "xs.map((value1, { n: value2 }) => value1 + value2)\nxs.map(value3 => `${value3}`)"),
        ("try {\n  f()\n} catch (e) {\n  g(e, { e })\n}",
         "try {\n  f()\n} catch (value1) {\n  g(value1, { e: value1 })\n}"),
        # Blocks are not objects, a `case`'s included; the object after it is one.
        ("const a = 1\nif (a) {\n  a(1)\n}", "const value1 = 1\nif (value1) {\n  value1(1)\n}"),
        ("const a = 1\nswitch (a) {\n  case 1: {\n    a(1)\n    f({ a })\n  }\n}",
         "const value1 = 1\nswitch (value1) {\n  case 1: {\n    value1(1)\n"
         "    f({ a: value1 })\n  }\n}"),
        ("const a = 1\nf({ default: { a } })", "const value1 = 1\nf({ default: { a: value1 } })"),
        ("const value1 = 1\nf(value1)", "const value2 = 1\nf(value2)"),  # a new name is fresh
    ],
)  # fmt: skip
def test_rename_changes_declared_names_only(code: str, expected: str) -> None:
    assert renamed(code) == [expected]


def test_rename_is_one_mapping_over_the_parts() -> None:
    assert renamed("const a = 1", "const b = a") == ["const value1 = 1", "const value2 = value1"]
    assert renamed("f(x)", "x.y = z") is None


# --- literal ----------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("code", "expected"),
    [
        ("f(1, 1.5, 0x0f, 10n, 1_000)", "f(2, 2.5, 16, 11n, 1001)"),
        ("f(true, false, null, undefined)", "f(false, true, null, undefined)"),
        ("f('a', \"b\", '')", "f('text1', \"text2\", 'text3')"),
        (r"f(/a\/b/gi)", "f(/text1/gi)"),
        ("f(`a${1}b`)", "f(`text1${2}text2`)"),
        ("f('a', 'b', 'a', 1, 1)", "f('text1', 'text2', 'text1', 2, 2)"),  # equal stay equal
    ],
)
def test_literals_keep_their_type(code: str, expected: str) -> None:
    assert literals(code) == [expected]


def test_literal_is_one_mapping_over_the_parts() -> None:
    assert literals("f('a')", "g('b', 'a')") == ["f('text1')", "g('text2', 'text1')"]
    assert literals("f(null, undefined)") is None


# --- insert and delete ------------------------------------------------------------------

FLAT = "  a()\n  b()\n  c()\n  d()"


def test_insert_takes_the_boundary_nearest_the_middle_first() -> None:
    found = inserted(FLAT)
    assert found[0] == "  a()\n  b()\n  go()\n  c()\n  d()"  # indented as the statement after
    assert len(found) == 3 and all(x.startswith("  a()") and x.endswith("d()") for x in found)
    assert inserted("a()\ngo()\nb()") == []  # the plant has it


def test_insert_keeps_out_of_unbraced_bodies_and_lines_with_other_code() -> None:
    assert (
        inserted("a()\nif (x)\n  b()\nelse\n  c()\nd()")
        == [
            "a()\nif (x)\n  b()\nelse\n  c()\ngo()\nd()",
            "a()\ngo()\nif (x)\n  b()\nelse\n  c()\nd()",
        ][::-1]
    )
    assert inserted("a(); b()") == []
    switch = "switch (x) {\n  case 1:\n    a()\n}"
    assert inserted(switch) == ["switch (x) {\n  case 1:\n    go()\n    a()\n}"]


def test_delete_never_takes_the_first_the_last_or_a_header() -> None:
    assert deleted(FLAT) == without(FLAT, 1, 2)
    braced = "a()\nif (x) {\n  b()\n}\nc()\nd()"
    assert deleted(braced) == without(braced, 2, 4)
    assert deleted("a()\nif (x)\n  b()\nc()") == set()
    assert deleted("a()\nb(); c()\nd()") == set()
    assert deleted("a()\nb()") == set()


# --- check ------------------------------------------------------------------------------

PLANT = "  a(1)\n  b(1)\n  c(1)\n  d(1)\n  e(1)\n  g(1)"


def generator(code: str = PLANT, shape: str = "run", host_if: bool = False) -> edits.Generator:
    """`code` planted before the last statement of a host."""
    tail = "  if (x) {\n    x.f()\n  }\n" if host_if else ""
    head, end = "export function render(x) {\n", f"{tail}  return x\n}}\n"
    raw = {
        "id": "f1", "shape": shape, "sub_blocks": 0, "statements": len(unit(code).statements),
        "host": {"file": FILE, "symbol": "render", "lines": [1, 9]},
        "planted": {"file": FILE, "lines": [2, 1 + len(code.split("\n"))]},
        "donor": {"file": "src/net/net.ts"},
    }  # fmt: skip
    return edits.Generator(raw, head + end, f"{head}{code}\n{end}", PARSER, CONFIG)


def test_check_gives_the_edited_text_and_lines() -> None:
    made = generator().check("delete", ["\n".join(PLANT.split("\n")[1:])])
    assert isinstance(made, dict)
    assert (made["statements"], made["planted"]["lines"]) == (5, [2, 6])
    assert made["text"].split("\n")[:2] == ["export function render(x) {", "  b(1)"]


@pytest.mark.parametrize(
    ("reason", "g", "kind", "code"),
    [
        ("unchanged", generator(), "rename", PLANT),
        ("statement count", generator(), "insert", PLANT + "\n  h()\n  h()"),
        ("not verified", generator(), "literal", PLANT.replace("g(1)", "x.g = function () {}")),
        ("another unit changed", generator(shape="inline", host_if=True), "rename",
         PLANT.replace("  c(1)\n  d(1)", "  if (x) {\n    d(1)\n  }")),
        ("a sub-block passes F4", generator("  h(1)\n" + PLANT, "inline"), "rename",
         "  h(1)\n  if (x) {\n" + PLANT[:-7] + "\n  }"),
    ],
)  # fmt: skip
def test_check_refuses(reason: str, g: edits.Generator, kind: str, code: str) -> None:
    assert g.check(kind, [code]) == reason


def test_the_statements_come_from_a_third_module_and_a_skip_has_its_reason() -> None:
    g = generator()
    pool = [("view", "host()"), ("net", "donor()"), ("cart", "third()")]
    made = g.edit("insert", pool, 1)
    assert isinstance(made, dict) and "  third()\n" in made["text"]
    assert g.edit("insert", pool[:2], 1) == edits.NOTHING["insert"]
    assert g.edit("rename", pool, 1) == g.edit("rename_insert", pool, 1) == "declares no name"
    names = PLANT.replace("(1)", "(x)")
    assert generator(names).edit("literal", pool, 1) == edits.NOTHING["literal"]
    assert generator("  a(1); b(1)").edit("delete", pool, 1) == edits.NOTHING["delete"]
    both = generator(PLANT.replace("a(1)", "const a = 1")).edit("rename_insert", pool, 1)
    assert isinstance(both, dict) and both["statements"] == 7
    assert "const value1 = 1" in both["text"] and "third()" in both["text"]


# --- the dataset ------------------------------------------------------------------------


def body(name: str, size: int) -> list[str]:
    """Declarations and calls in turn; the argument counts keep the fingerprints apart."""
    rng = random.Random(name)
    args = [", ".join(["1"] * rng.randint(1, 9)) for _ in range(size)]
    heads = [f"const k{i} = " if i % 2 == 0 else "" for i in range(size)]
    return [f"  {h}api.{name}({a})" for h, a in zip(heads, args, strict=True)]


FILES = {
    f"src/{m}/{m}.ts": "\n".join(
        "\n".join([f"export function {m}_{k}(api) {{", *body(m + k, n), "}", ""])
        for k, n in (("small", 6), ("middle", 12), ("large", 24))
    )
    for m in ("auth", "cart", "jsx", "net", "view")
}  # fmt: skip


@pytest.fixture(scope="module")
def made(tmp_path_factory: pytest.TempPathFactory) -> dict[str, Any]:
    fx = GitFixture(Path(tmp_path_factory.mktemp("repo")))
    for path, text in FILES.items():
        fx.write(path, text)
    base = fx.commit("base")
    units = [u for p, t in FILES.items() for u in PARSER.parse(p, t)]
    v1, patches = fragments.generate(units, FILES.__getitem__, PARSER, 2, 1, CONFIG)
    rows = [(c, patches[c["patch"]], patches[c["control"]["patch"]]) for c in v1["cases"]]

    @functools.cache
    def patched(file: str, patch: str) -> str:
        return GitRepo(fx.root).read_file(runner.commit_patch(fx.root, base, patch, "p"), file)

    def run(seed: int) -> tuple[dict[str, Any], dict[str, str]]:
        return edits.generate(v1, rows, FILES.__getitem__, patched, PARSER, seed, CONFIG)

    return {"v1": v1, "run": run, "out": run(1), "patched": patched, "old": patches}


def test_generating_is_deterministic_and_the_seed_matters(made: dict[str, Any]) -> None:
    assert made["run"](1) == made["out"]
    assert made["run"](2)[1] != made["out"][1]


def test_the_document_counts_bases_cases_and_skips(made: dict[str, Any]) -> None:
    doc, patches = made["out"]
    bases = {c["id"] for c in made["v1"]["cases"] if c["statements"] >= 5}
    bases -= {c["id"] for c in made["v1"]["cases"] if c.get("host_statements", 9) < 5}
    assert bases == {c["base"] for c in doc["cases"]} and doc["requested"] == len(bases)
    assert [e["edit"] for e in doc["edits"]] == list(edits.EDITS)
    for e in doc["edits"]:
        assert e["cases"] + sum(e["skipped"].values()) == len(bases)
    assert doc["count"] == len(doc["cases"]) and len(patches) == len(doc["cases"]) + len(bases)
    assert all(c["id"] == f"{c['base']}-{c['edit']}" for c in doc["cases"])


def test_only_the_planted_lines_change_and_each_split_part_is_edited(
    made: dict[str, Any],
) -> None:
    doc, patches = made["out"]
    bases = {c["id"]: c for c in made["v1"]["cases"]}
    splits = set()
    for c in doc["cases"]:
        base, file = bases[c["base"]], c["planted"]["file"]
        old = made["patched"](file, made["old"][base["patch"]]).split("\n")
        new = made["patched"](file, patches[c["patch"]]).split("\n")
        assert patches[c["control"]["patch"]] == made["old"][base["control"]["patch"]]
        assert module_of(file) != module_of(c["donor"]["file"])
        pairs = list(zip(edits.regions(base), edits.regions(c), strict=True))
        for was, now in reversed(pairs):
            (a, b), (x, y) = was["planted"]["lines"], now["planted"]["lines"]
            assert old[a - 1 : b] != new[x - 1 : y]  # each part, in a split
            step = {"insert": 1, "rename_insert": 1, "delete": -1}.get(c["edit"], 0)
            assert now["statements"] == was["statements"] + step == y - x + 1
            del old[a - 1 : b], new[x - 1 : y]
        assert old == new
        splits |= {c["edit"]} if c["shape"] == "split" else set()
    assert splits == set(edits.EDITS)


def test_an_object_after_a_case_label_keeps_its_keys() -> None:
    code = "const a = 1\nswitch (a) {\n  case 1:\n    return { a, b: 1 }\n}"
    assert renamed(code) == [
        "const value1 = 1\nswitch (value1) {\n  case 1:\n    return { a: value1, b: 1 }\n}"
    ]
