"""The free readings of the Python threshold check (`experiments/python_grammar.py`), on
fixtures: no target clone."""

import pytest

from experiments import python_grammar
from toki.adapters.py_parser import PythonParser
from toki.model import Config

SOURCE = """def five(xs):
    total = 0
    for x in xs:
        total += x
        print(x)
    return total
"""


def test_spread_gives_quantiles_and_the_share_under_the_floor() -> None:
    out = python_grammar.spread([1, 2, 3, 4, 10], 3)

    assert (out["n"], out["mean"], out["under_floor"]) == (5, 4, pytest.approx(0.4))
    assert out["quantiles"] == {"0.1": 1, "0.25": 2, "0.5": 3, "0.75": 4, "0.9": 10}
    assert python_grammar.spread([], 3) == {
        "n": 0,
        "mean": None,
        "quantiles": {},
        "floor": 3,
        "under_floor": None,
    }


def test_grammar_reads_only_units_under_the_source_roots() -> None:
    parser = PythonParser()
    units = [*parser.parse("src/pkg/a/m.py", SOURCE), *parser.parse("tests/test_m.py", SOURCE)]
    config = Config("t", source_roots=("src/pkg",))

    out = python_grammar.grammar(units, config)

    assert out["files"] == 1
    funcs, blocks, runs = out["function_statements"], out["block_statements"], out["run_nodes"]
    assert (funcs["n"], funcs["mean"], funcs["under_floor"]) == (1, 5, 0)  # type: ignore[index]
    assert (blocks["n"], blocks["mean"]) == (1, 3)  # type: ignore[index]
    # The function's 5 statements give 2 runs of 4; the 3-statement `for` gives none.
    assert runs["n"] == 2  # type: ignore[index]
    assert runs["floor"] == config.hash_min_nodes  # type: ignore[index]


def test_glob_check_lists_each_globs_files_and_those_under_the_roots() -> None:
    files = ["src/pkg/test_x.py", "tests/test_y.py", "src/pkg/m.py"]

    out = python_grammar.glob_check(files, ["**/test_*.py", "**/*.pyi"], ["src/pkg"])

    assert out == [
        {
            "glob": "**/test_*.py",
            "files": ["src/pkg/test_x.py", "tests/test_y.py"],
            "under_roots": ["src/pkg/test_x.py"],
        },
        {"glob": "**/*.pyi", "files": [], "under_roots": []},
    ]
