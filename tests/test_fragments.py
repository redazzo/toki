"""The fragment generator (`experiments/fragments.py`): what may be a donor in each shape, how
a donor is planted, which plants `verified` refuses, and the document `generate` writes. Small
TypeScript files stand in for the target; the real parser reads them."""

import dataclasses
import random
from collections.abc import Sequence
from pathlib import Path
from typing import Any

import pytest
from fixtures import GitFixture

from experiments import common, fragments, partial_clones, runner
from experiments.fragments import NEW, SPLIT_NAMES, Donor, Planted
from yotadiff.adapters.git_repo import GitRepo
from yotadiff.adapters.ts_parser import TypeScriptParser
from yotadiff.model import Config, Level, LineRange, Unit, module_of

CONFIG = Config("v0")
PARSER = TypeScriptParser()

# Four simple statements, an `if` sub-block of five and two statements after it: lines 2-5,
# 6-12 and 13-14.
MIXED = """\
export function total(cart) {
  const net = cart.lines.length
  const tax = net * cart.rate
  cart.seen = true
  cart.count += 1
  if (tax > 10) {
    cart.flag = net
    cart.note = 'taxed'
    cart.audit(tax)
    cart.owner.notify(net, tax)
    cart.dirty = true
  }
  cart.save(net)
  return net + tax
}
"""
# Simple statements only: ten of them, on lines 2-11.
FLAT = """\
export function connect(url) {
  const socket = open(url)
  socket.retries = 3
  socket.timeout = 1000
  const key = derive(url, socket)
  socket.key = key
  socket.on('end', close)
  trace('open', url)
  socket.flush(key, 1)
  count(socket)
  return socket
}
"""
# `FLAT` with a nested function.
NESTED = FLAT.replace("socket.on('end', close)", "socket.end = () => {\n    close(url)\n  }")
HOST = """\
export function render(page) {
  const title = page.title
  if (title) {
    page.a(title)
  }
  page.b(title)
  page.c(title)
  return page.d(title)
}
"""


def parse(files: dict[str, str]) -> list[Unit]:
    return [u for path, text in files.items() for u in PARSER.parse(path, text)]


def cells(files: dict[str, str]) -> dict[tuple[str, int], list[Donor]]:
    return fragments.donors(parse(files), PARSER, CONFIG)


def ranges(donors: Sequence[Donor]) -> list[list[int]]:
    return [d.piece.lines.to_list() for d in donors]


# --- donors -----------------------------------------------------------------------------


def test_a_run_is_consecutive_top_level_statements_that_touch_no_unit() -> None:
    found = cells({"src/cart/total.ts": MIXED})
    # Not 4-6 or 12-14, which would take in the `if`.
    assert ranges(found["run", 3]) == [[2, 4], [3, 5]]
    assert found["run", 5] == []
    ten = cells({"src/net/connect.ts": FLAT})
    assert ranges(ten["run", 8]) == [[2, 9], [3, 10], [4, 11]]
    for d in ten["run", 8]:
        assert len(d.piece.statements) == 8 and d.length == 8
        assert d.piece.code == "\n".join(FLAT.splitlines()[d.piece.lines.start - 1 :][:8])
        for t in d.piece.tokens:  # offsets moved with the code
            assert 0 <= t.start < t.end <= len(d.piece.code)


def test_a_run_is_never_the_whole_body() -> None:
    five = "\n".join([*FLAT.splitlines()[:6], "}", ""])
    assert cells({"src/net/five.ts": five})["run", 5] == []


def test_a_partial_block_is_part_of_a_sub_blocks_body() -> None:
    found = cells({"src/cart/total.ts": MIXED})
    assert ranges(found["partial_block", 3]) == [[7, 9], [8, 10], [9, 11]]  # not the header
    assert found["partial_block", 5] == []  # the whole body
    assert all(d.function.symbol == "total" for d in found["partial_block", 3])


def test_an_inline_is_a_whole_body_without_a_nested_function() -> None:
    found = cells({"src/cart/total.ts": MIXED, "src/fn/outer.ts": NESTED})
    inlines = [d for n in fragments.LENGTHS for d in found["inline", n]]
    assert [(d.function.symbol, d.piece.lines.to_list()) for d in inlines] == [("total", [2, 14])]
    # The length is the cell's lower bound of the statements, the `if` header included.
    (d,) = inlines
    assert (d.length, len(d.piece.statements)) == (12, 12)


def test_an_inline_needs_braces_on_their_own_lines_and_few_statements() -> None:
    tight = FLAT.replace("{\n  const socket", "{ const socket")
    assert all(not v for (s, _), v in cells({"src/a/t.ts": tight}).items() if s == "inline")
    row = "  count(socket)\n"
    long = FLAT.replace(row, row * 11)  # 20 statements
    assert cells({"src/a/long.ts": long})["inline", 12] == []


def test_a_split_cuts_a_body_at_the_statement_nearest_the_middle() -> None:
    (d,) = cells({"src/net/connect.ts": FLAT})["split", 5]
    assert d.piece.lines == LineRange(2, 11)
    assert [p.lines.to_list() for p in d.parts] == [[2, 6], [7, 11]]
    # 12 statements: the middle is inside the `if`, so the cut moves back to its first line.
    (d,) = cells({"src/cart/total.ts": MIXED})["split", 3]
    assert [p.lines.to_list() for p in d.parts] == [[2, 5], [6, 14]]
    assert (d.length, [len(p.statements) for p in d.parts]) == (3, [4, 8])


def test_a_donor_passes_f4_is_under_the_roots_and_unique_in_its_cell() -> None:
    small = "\n".join([*FLAT.splitlines()[:4], "  return socket", "}", ""])  # 4 statements
    assert not any(cells({"src/net/s.ts": small}).values())
    assert not any(cells({"lib/net/connect.ts": FLAT}).values())
    # A renamed copy has the same normalised fingerprints, so neither is a donor.
    copy = FLAT.replace("connect", "attach").replace("socket", "wire")
    assert not any(cells({"src/net/connect.ts": FLAT, "src/web/attach.ts": copy}).values())


# --- planting ---------------------------------------------------------------------------


@pytest.mark.parametrize("eol", ["\n", "\r\n"])
@pytest.mark.parametrize("last", [True, False])
def test_split_parts_become_two_functions_at_the_files_end(eol: str, last: bool) -> None:
    (donor,) = cells({"src/cart/total.ts": MIXED})["split", 3]
    host = HOST.replace("\n", eol)
    host = host if last else host.removesuffix(eol)
    planted = fragments.append_split(donor, MIXED, host)
    assert planted.text.startswith(host)
    assert "\n" not in planted.text.replace(eol, "")
    rows = planted.text.split(eol)
    source = MIXED.splitlines()
    for name, part, lines in zip(SPLIT_NAMES, donor.parts, planted.parts, strict=True):
        assert rows[lines.start - 2] == f"function {name}() {{"
        assert rows[lines.start - 1 : lines.end] == source[part.lines.start - 1 : part.lines.end]
        assert rows[lines.end] == "}"
    assert planted.lines == LineRange(planted.parts[0].start, planted.parts[1].end)
    before, after = (PARSER.parse("src/view/page.ts", t) for t in (host, planted.text))
    assert fragments.verified("split", donor, None, planted, before, after)


@pytest.mark.parametrize("donor_eol", ["\n", "\r\n"])
@pytest.mark.parametrize("eol", ["\n", "\r\n"])
def test_a_plant_takes_its_hosts_line_ending(donor_eol: str, eol: str) -> None:
    files = {
        "src/net/connect.ts": FLAT.replace("\n", donor_eol),
        "src/cart/total.ts": MIXED,
        "src/view/page.ts": HOST.replace("\n", eol),
    }
    g = fragments.Generator(parse(files), files.__getitem__, PARSER, CONFIG)
    (place,) = [p for p in g.hosts if p.file == "src/view/page.ts"]
    made = g.plant("run", g.cells["run", 8][0], place)
    assert made is not None
    planted, blocks = made
    assert (place.band, planted.lines, blocks) == ("5-9", LineRange(3, 10), 0)
    assert planted.text.split(eol)[2:10] == FLAT.splitlines()[1:9]
    assert "\r" not in planted.text.replace(eol, "") and "\r\r" not in planted.text
    inline = g.plant("inline", g.cells["inline", 12][0], place)
    assert inline is not None and inline[1] == 1  # MIXED's `if`


# --- verified ---------------------------------------------------------------------------


def check(shape: str, donor: Donor, text: str, lines: LineRange) -> bool:
    """`verified` for `text`, a patched `HOST` that should hold `donor` on `lines`."""
    before, after = (PARSER.parse("src/view/page.ts", t) for t in (HOST, text))
    host = next(u for u in before if u.level is Level.FUNCTION)
    return fragments.verified(shape, donor, host, Planted(text, lines), before, after)


def test_verified_takes_a_sound_plant_and_refuses_bad_ones() -> None:
    donor = cells({"src/net/connect.ts": FLAT})["run", 3][0]
    text, lines = partial_clones.plant(donor.piece, FLAT, 2, HOST)
    assert check("run", donor, text, lines)
    rows = text.splitlines(keepends=True)
    # A statement is lost; one is added.
    assert not check("run", donor, "".join(rows[:3] + rows[4:]), LineRange(3, 4))
    assert not check("run", donor, "".join([*rows[:5], "  extra()\n", *rows[5:]]), lines)
    # The host is another function.
    assert not check("run", donor, text.replace("render", "paint"), lines)
    # Another function comes with it.
    assert not check("run", donor, text + "function more() {\n  return 1\n}\n", lines)
    # The plant is sound, but not where it is said to be: the host's `if` is on lines 6-8.
    assert not check("run", donor, text, LineRange(6, 8))  # exactly the `if`
    assert not check("run", donor, text, LineRange(5, 6))  # into it
    assert not check("run", donor, text, LineRange(5, 9))  # around it


def test_verified_lets_only_an_inline_hold_a_sub_block() -> None:
    (donor,) = cells({"src/cart/total.ts": MIXED})["inline", 12]
    text, lines = partial_clones.plant(donor.piece, MIXED, 2, HOST)
    assert check("inline", donor, text, lines)
    assert not check("run", donor, text, lines)
    # A function inside is refused even in an `inline`.
    nested = MIXED.replace(
        "    cart.owner.notify(net, tax)\n", "    cart.owner = () => {\n      go()\n    }\n"
    )
    piece = dataclasses.replace(donor.piece, code="\n".join(nested.splitlines()[1:-1]))
    text, lines = partial_clones.plant(piece, MIXED, 2, HOST)
    assert not check("inline", donor, text, lines)


def test_verified_refuses_a_split_whose_functions_are_not_the_parts() -> None:
    (donor,) = cells({"src/net/connect.ts": FLAT})["split", 5]
    planted = fragments.append_split(donor, FLAT, HOST)
    before = PARSER.parse("src/view/page.ts", HOST)

    def ok(text: str, parts: tuple[LineRange, ...] = planted.parts) -> bool:
        p = dataclasses.replace(planted, text=text, parts=parts)
        return fragments.verified("split", donor, None, p, before, PARSER.parse("p.ts", text))

    one, two = planted.parts
    assert ok(planted.text)
    assert not ok(planted.text, (one, LineRange(two.start, two.end - 1)))
    assert not ok(planted.text.replace("  trace('open', url)\n", ""))
    assert not ok(planted.text.replace("  page.c(title)\n", "\n"))  # the old function shrank
    assert not ok(planted.text + "function more() {\n  return 1\n}\n")


# --- the dataset ------------------------------------------------------------------------

MODULES = ("auth", "cart", "jsx", "net", "view")


def calls(name: str, size: int) -> list[str]:
    """`size` calls with argument counts drawn from `name`: names and values do not survive
    normalisation, and the arguments keep the fingerprints apart."""
    rng = random.Random(name)
    return [f"  api.{name}({', '.join('1' * rng.randint(1, 9))})" for _ in range(size)]


def target() -> dict[str, str]:
    """Per module: a file with one function in each host band, and one with an `if`."""
    out = {}
    for n, m in enumerate(MODULES, 1):
        sizes = {"small": 5 + n % 3, "middle": 12, "large": 24}
        out[f"src/{m}/{m}.ts"] = "\n".join(
            "\n".join([f"export function {m}_{k}(api) {{", *calls(m + k, size), "}", ""])
            for k, size in sizes.items()
        )
        a, b, *rows = calls(m + "if", 7)
        branch = ["  if (api.on) {", *("  " + r for r in rows), "  }"]
        out[f"src/{m}/if.ts"] = "\n".join(
            [f"export function {m}_if(api) {{", a, *branch, b, "}", ""]
        )
    return out


FILES = target()


def generate(count: int = 3, seed: int = 1) -> tuple[dict[str, Any], dict[str, str]]:
    return fragments.generate(parse(FILES), FILES.__getitem__, PARSER, count, seed, CONFIG)


DOC, PATCHES = generate()


def test_generating_is_deterministic_and_the_seed_matters() -> None:
    assert generate() == (DOC, PATCHES)
    assert generate(seed=2)[1] != PATCHES


def test_the_document_counts_its_cells_and_cases() -> None:
    cases = DOC["cases"]
    assert DOC["count"] == len(cases) == sum(c["cases"] for c in DOC["cells"])
    assert [(c["shape"], c["length"]) for c in DOC["cells"]] == [
        (s, n) for s in fragments.SHAPES for n in fragments.LENGTHS
    ]
    by_cell = {(c["shape"], c["length"]): c for c in DOC["cells"]}
    assert {c["shape"] for c in cases} == set(fragments.SHAPES)
    assert by_cell["run", 3]["cases"] == 3  # the count
    assert by_cell["partial_block", 5] == {
        "shape": "partial_block", "length": 5, "donors": 0, "cases": 0
    }  # fmt: skip
    assert len(PATCHES) == 2 * len(cases)


def test_a_cell_takes_a_donor_function_once_and_the_bands_in_turn() -> None:
    for shape, length in {(c["shape"], c["length"]) for c in DOC["cases"]}:
        cases = [c for c in DOC["cases"] if (c["shape"], c["length"]) == (shape, length)]
        donors = [(c["donor"]["file"], c["donor"]["symbol"]) for c in cases]
        assert len(set(donors)) == len(donors)
        bands = [c["host_band"] for c in cases]
        if shape == "split":
            assert set(bands) == {NEW}
        else:
            names = [b for b, _ in fragments.HOST_BANDS]
            assert bands == names[: len(bands)]
            assert all(fragments.host_band(c["host_statements"]) == c["host_band"] for c in cases)
            assert len({c["host"]["symbol"] for c in cases}) == len(cases)


def test_donor_host_and_control_come_from_three_modules() -> None:
    for c in DOC["cases"]:
        files = (c["donor"]["file"], c["host"]["file"], c["control"]["donor"]["file"])
        assert len({module_of(f) for f in files}) == 3
        assert c["original"]["file"] == files[0]
        assert c["planted"]["file"] == c["control"]["planted"]["file"] == files[1]
        assert c["control"]["original"]["file"] == files[2]
        if c["shape"] in ("run", "partial_block"):
            assert c["statements"] == c["control"]["statements"] == c["length"]


def test_the_control_is_from_a_third_module_and_nearest_in_statements() -> None:
    g = fragments.Generator(parse(FILES), FILES.__getitem__, PARSER, CONFIG)
    pool = g.cells["inline", 5]
    donor = next(d for d in pool if d.function.symbol == "auth_small")
    place = next(p for p in g.hosts if p.file == "src/cart/cart.ts")
    other = g.control("inline", donor, place, pool)
    assert other is not None
    # Six statements, as the donor has; jsx's has five and view's seven.
    assert other[0].function.symbol == "net_small"
    two = [d for d in pool if d.function.file.startswith(("src/auth", "src/cart"))]
    assert g.control("inline", donor, place, two) is None


def test_the_patches_apply_and_put_the_donors_lines_at_planted(tmp_path: Path) -> None:
    fx = GitFixture(tmp_path / "repo")
    for path, text in FILES.items():
        fx.write(path, text)
    base = fx.commit("base")
    out = tmp_path / "ds"
    common.write_dataset(out, {**DOC, "target": {"commit": base}}, PATCHES)
    assert len(runner.load_dataset(out / "dataset.json").cases) == DOC["count"]
    # One case per shape, and its control.
    for shape in fragments.SHAPES:
        c = next(c for c in DOC["cases"] if c["shape"] == shape)
        for side in (c, c["control"]):
            head = runner.commit_patch(fx.root, base, PATCHES[side["patch"]], c["id"])
            new = GitRepo(fx.root).read_file(head, c["host"]["file"])
            for region in side.get("parts", [side]):
                assert stripped(new, region["planted"]["lines"]) == stripped(
                    FILES[region["original"]["file"]], region["original"]["lines"]
                )
        if shape == "split":
            assert c["host_statements"] == min(p["statements"] for p in c["parts"])


def stripped(text: str, lines: list[int]) -> list[str]:
    return [row.strip() for row in text.splitlines()[lines[0] - 1 : lines[1]]]
