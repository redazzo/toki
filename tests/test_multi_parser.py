"""The parser that serves TypeScript and Python together (F1, A2): dispatch by suffix, parsers
built on first use, and a repository of both languages through `map_units` and the build."""

import subprocess
import sys
from collections.abc import Sequence
from pathlib import Path

import pytest
from fakes import FakeEmbedder, FakeParser, FakeStore, FakeVectorIndex
from fixtures import GitFixture
from test_pipeline import CONFIG, SUM_PRICES

from toki import pipeline
from toki.adapters.git_repo import GitRepo
from toki.adapters.multi_parser import LANGUAGES, Language, MultiParser
from toki.adapters.py_parser import PythonParser
from toki.adapters.ts_parser import TypeScriptParser
from toki.model import Level
from toki.ports import Parser
from toki.stages.map_units import map_units

SUM_PRICES_PY = """\
def sum_prices(items):
    total = 0
    count = 0
    for item in items:
        total += item.price
        count += 1
    tax = total * 0.2
    return total + tax
"""


def test_it_is_a_parser_and_sends_each_file_to_its_languages_parser() -> None:
    made: list[str] = []

    def language(name: str, suffix: str) -> Language:
        def build() -> Parser:
            made.append(name)
            return FakeParser(lambda path, source: [])

        return (suffix,), build

    parser = MultiParser([language("a", ".a"), language("b", ".b")])
    assert isinstance(parser, Parser)
    assert parser.supports("x.a") and parser.supports("x.b") and not parser.supports("x.c")
    assert made == []  # supports builds nothing
    parser.parse("x.b", "")
    parser.exports("y.b", "")
    parser.parse("x.a", "")
    assert made == ["b", "a"]  # each built once, on first use
    with pytest.raises(ValueError, match=r"no parser reads x\.c"):
        parser.parse("x.c", "")


@pytest.mark.parametrize(
    "path", ["a.ts", "a.mts", "a.cts", "a.tsx", "a.d.ts", "a.py", "a.pyi", "a.js", "a.pyc"]
)
def test_its_languages_take_the_files_each_parser_supports(path: str) -> None:
    parsers: Sequence[Parser] = (TypeScriptParser(), PythonParser())
    assert len(parsers) == len(LANGUAGES)
    for (suffixes, _), parser in zip(LANGUAGES, parsers, strict=True):
        assert path.endswith(suffixes) == parser.supports(path)


def test_telling_a_files_language_loads_no_grammar() -> None:
    """`toki status` counts parseable files through `make_parser`, and stays light."""
    code = (
        "import sys\n"
        "from toki import pipeline\n"
        "p = pipeline.make_parser()\n"
        "assert p.supports('a.ts') and p.supports('a.py')\n"
        "assert not [m for m in sys.modules if m.startswith('tree_sitter')], sys.modules\n"
    )
    subprocess.run([sys.executable, "-c", code], check=True)


@pytest.fixture
def mixed(tmp_path: Path) -> tuple[GitRepo, str, str]:
    """A repository of TypeScript and Python, and a head commit that copies a function in
    each language."""
    fx = GitFixture(tmp_path / "repo")
    fx.write("src/cart/total.ts", SUM_PRICES)
    fx.write("src/cart/total.py", SUM_PRICES_PY)
    base = fx.commit("base")
    fx.write("src/orders/sum.ts", SUM_PRICES.replace("sumPrices", "orderTotal"))
    fx.write("src/orders/sum.py", SUM_PRICES_PY.replace("sum_prices", "order_total"))
    return GitRepo(fx.root), base, fx.commit("head")


def test_a_check_maps_the_changed_units_of_both_languages(
    mixed: tuple[GitRepo, str, str],
) -> None:
    repo, base, head = mixed
    units = map_units(repo, pipeline.make_parser(), base, head).units
    functions = {(u.file, u.symbol) for u in units if u.level is Level.FUNCTION}
    assert functions == {("src/orders/sum.ts", "orderTotal"), ("src/orders/sum.py", "order_total")}


def test_an_index_build_takes_both_languages(mixed: tuple[GitRepo, str, str]) -> None:
    repo, base, _ = mixed
    index = FakeVectorIndex()
    result = pipeline.build_index(
        repo, pipeline.make_parser(), FakeEmbedder(), index, FakeStore(), CONFIG, base
    )
    indexed = {i.split(":")[0] for i in index.ids(Level.FUNCTION)}
    assert indexed == {"src/cart/total.ts", "src/cart/total.py"}
    assert result.info.functions == 2
