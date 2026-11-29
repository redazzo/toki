"""The inline-fragment generator (B2), with a scripted model in place of `claude`. No model, no
network."""

from collections.abc import Mapping
from pathlib import Path
from typing import Any, cast

import pytest
from test_pipeline import FORMAT_NAME, SUM_PRICES

from experiments import fragment_inline as fi
from experiments import llm, reimplement
from yotadiff.adapters.ts_parser import TypeScriptParser
from yotadiff.model import Config, Unit

DONOR = """export function priceLine(item) {
  const base = item.price * item.count
  const tax = base * 0.2
  const total = base + tax
  const label = item.name.trim()
  const text = label + ": " + total
  return text.padEnd(40)
}
"""
HOST = "src/cart/format.ts"
FILES = {"src/cart/line.ts": DONOR, HOST: FORMAT_NAME, "src/view/x.ts": FORMAT_NAME}
CONFIG = Config("v0")

INLINED = """export function receiptRow(order, item) {
  const header = order.id.toString()
  const base = item.price * item.count
  const tax = base * 0.2
  const sum = base + tax
  const label = item.name.trim()
  const line = label + ": " + sum
  return header + line.padEnd(40) + order.note.trim()
}"""
WHOLE = DONOR.replace("priceLine", "row").strip()
SHORT = """export function receiptRow(order, item) {
  const header = order.id.toString()
  const base = item.price * item.count
  const tax = base * 0.2
  const total = base + tax
  return header + total
}"""
CALLS = INLINED.replace("order.id.toString()", "priceLine(item)")


class Model:
    def __init__(self, code: str = INLINED, imports: list[str] | None = None) -> None:
        self.code, self.imports = code, imports or []
        self.prompts: list[tuple[str, str]] = []

    def __call__(self, system: str, prompt: str, schema: Mapping[str, object]) -> llm.Answer:
        self.prompts.append((system, prompt))
        data = {"name": "receiptRow", "purpose": "A receipt row.", "imports": self.imports,
                "code": self.code}  # fmt: skip
        return llm.Answer(data, "fake-model")


def parsed(files: Mapping[str, str] = FILES) -> list[Unit]:
    parser = TypeScriptParser()
    return [u for path, text in files.items() for u in parser.parse(path, text)]


def generate(
    model: Model, cache: reimplement.Cache | None = None
) -> tuple[dict[str, Any], dict[str, str]]:
    return fi.generate(parsed(), FILES.__getitem__, model, TypeScriptParser(), CONFIG, cache=cache)


def test_the_copied_run_is_found_by_alignment_and_lands_in_a_neighbour() -> None:
    model = Model()
    doc, patches = generate(model)

    assert doc["count"] == 1 and doc["rejected"] == {} and doc["donor_pool"] == 1
    (case,) = cast(list[dict[str, Any]], doc["cases"])
    ((system, prompt),) = model.prompts
    assert (
        system == fi.PROMPTS[1]
        and DONOR.removeprefix("export ").strip() in prompt
        and f"`{HOST}`" in prompt
    )
    assert case["planted"]["file"] == HOST  # same module, not src/view
    # The five renamed statements, not the header line or the changed return.
    start = len(FORMAT_NAME.splitlines()) + 2  # a blank line, then the function
    assert case["planted"]["lines"] == [start + 2, start + 6] and case["statements"] == 5
    assert case["original"] == {"file": "src/cart/line.ts", "lines": [2, 6]}
    assert case["function_statements"] == 7 and case["sub_blocks"] == 0
    assert case["purpose"] == "A receipt row." and 0 < case["similarity"] < 1
    assert patches[case["patch"]].count("\n+") >= 9


@pytest.mark.parametrize(
    ("code", "imports", "reason"),
    [
        (WHOLE, [], "whole_function"),
        (SHORT, [], "short_run"),
        (CALLS, [], "calls_donor"),
        (INLINED, ["import { priceLine } from './line'"], "calls_donor"),
        ("const x = 1", [], "no_unit"),
    ],
)
def test_answers_the_rules_drop_are_counted_by_reason(
    code: str, imports: list[str], reason: str
) -> None:
    doc, _ = generate(Model(code, imports))
    assert doc["count"] == 0 and doc["rejected"] == {reason: 1}
    (failed,) = cast(list[dict[str, str]], doc["failed"])
    assert failed["reason"] == reason


def test_donors_hold_no_sub_block_and_fit_the_statement_range() -> None:
    long = DONOR.replace("priceLine", "longLine").replace(
        "  return", "".join(f"  const v{n} = item.x{n}\n" for n in range(10)) + "  return"
    )
    looped = SUM_PRICES.replace("count += 1", "count += 1\n    a()\n    b()")  # a 5-statement for
    files = {**FILES, "src/cart/total.ts": looped, "src/cart/long.ts": long}
    assert [u.symbol for u in fi.donors(parsed(files), CONFIG)] == ["priceLine"]


def test_answers_are_cached_so_a_rerun_makes_no_call(tmp_path: Path) -> None:
    cache = reimplement.Cache(tmp_path)
    first, second = Model(), Model()
    assert generate(first, cache) == generate(second, cache)
    assert len(first.prompts) == 1 and second.prompts == []
