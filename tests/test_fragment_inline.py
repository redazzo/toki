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
START = len(FORMAT_NAME.splitlines()) + 2  # the appended function's line: after a blank one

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
INSERT = "  const tax = base * 0.2\n"
STOP = "  delete order.cache\n"
EDITED = INLINED.replace(INSERT, INSERT + STOP)  # one statement of its own inside the copy
SPLIT = INLINED.replace(INSERT, INSERT + STOP + STOP)  # two: the run breaks into 2 and 3
CALLS = INLINED.replace("order.id.toString()", "priceLine(item)")
COMMENTED = INLINED.replace("  const base", "  // as priceLine does\n  const base")
DOCUMENTED = "/** The priceLine sum, in a row. */\n" + INLINED
LEADING = "/* priceLine */ " + INLINED
TRAILING = INLINED + " // like priceLine"
# The donor's name where it is no use of the donor: a property, an object key, a local.
PROPERTY = INLINED.replace("order.id", "order.priceLine")
KEYED = INLINED.replace("order.id.toString()", "String({ priceLine: order.id })")
LOCAL = INLINED.replace("header", "priceLine")
PARAMETER = INLINED.replace("(order, item)", "(order, item, priceLine: number)")
# A donor that ends in a block, and a copy of all of it between two other statements.
BLOCK_DONOR = """export function flagged(item) {
  const base = item.price * item.count
  const tax = base * 0.2
  const total = base + tax
  if (item.flag) {
    log(base)
    log(tax)
    log(total)
  }
}
"""
BLOCK_COPY = """export function receiptRow(order, item) {
  const header = order.id.toString()
  const base = item.price * item.count
  const tax = base * 0.2
  const total = base + tax
  if (item.flag) {
    log(base)
    log(tax)
    log(total)
  }
  return header + order.note.trim()
}"""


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
        system == fi.PROMPTS[fi.VERSION]
        and DONOR.removeprefix("export ").strip() in prompt
        and f"`{HOST}`" in prompt
    )
    assert case["planted"]["file"] == HOST  # same module, not src/view
    # The five renamed statements, not the header line or the changed return.
    assert case["planted"]["lines"] == [START + 2, START + 6] and case["statements"] == 5
    assert case["original"] == {"file": "src/cart/line.ts", "lines": [2, 6]}
    assert case["function_statements"] == 7 and case["sub_blocks"] == 0
    assert case["method"] is False
    assert case["purpose"] == "A receipt row." and 0 < case["similarity"] < 1
    assert patches[case["patch"]].count("\n+") >= 9


@pytest.mark.parametrize(
    ("code", "imports", "reason"),
    [
        (WHOLE, [], "whole_function"),
        (SHORT, [], "short_run"),
        (SPLIT, [], "short_run"),
        (CALLS, [], "calls_donor"),
        (INLINED, ["import { priceLine } from './line'"], "calls_donor"),
        (INLINED.replace("receiptRow", "priceLine"), [], "calls_donor"),
        (COMMENTED, [], "mentions_donor"),
        (DOCUMENTED, [], "mentions_donor"),
        (LEADING, [], "mentions_donor"),
        (TRAILING, [], "mentions_donor"),
        ("const x = 1", [], "no_unit"),
    ],
)
def test_answers_the_rules_drop_are_counted_by_reason(
    code: str, imports: list[str], reason: str
) -> None:
    doc, _ = generate(Model(code, imports))
    assert doc["count"] == 0 and doc["rejected"] == {reason: 1}
    (failed,) = cast(list[dict[str, Any]], doc["failed"])
    assert failed["reason"] == reason and failed["detail"] and failed["method"] is False


def test_a_donor_alone_in_its_module_has_no_host() -> None:
    files = {"src/solo/a.ts": DONOR}
    doc, _ = fi.generate(parsed(files), files.__getitem__, Model(), TypeScriptParser(), CONFIG)
    assert doc["rejected"] == {"no_host": 1}
    assert cast(list[dict[str, Any]], doc["failed"])[0]["detail"] == "solo"


def test_a_failed_call_raises_and_writes_nothing() -> None:
    def fail(system: str, prompt: str, schema: Mapping[str, object]) -> llm.Answer:
        raise llm.LlmError("timed out")

    with pytest.raises(llm.LlmError, match="1 model call"):
        fi.generate(parsed(), FILES.__getitem__, fail, TypeScriptParser(), CONFIG)


@pytest.mark.parametrize(
    ("code", "imports"),
    [
        (PROPERTY, []),
        (KEYED, []),
        (LOCAL, []),
        (PARAMETER, []),
        (INLINED, ["import { pad } from './priceLine'"]),
    ],
)
def test_the_donors_name_as_a_property_key_local_parameter_or_module_path_is_no_call(
    code: str, imports: list[str]
) -> None:
    doc, _ = generate(Model(code, imports))
    assert doc["count"] == 1 and doc["rejected"] == {}


def test_a_run_that_ends_a_block_takes_its_closing_brace() -> None:
    files = {**FILES, "src/cart/flag.ts": BLOCK_DONOR}
    (donor,) = [u for u in parsed(files) if u.symbol == "flagged"]
    case, _ = fi.make_case(
        donor, HOST, files.__getitem__, Model(BLOCK_COPY), TypeScriptParser(),
        reimplement.Cache(None), 1, CONFIG,
    )  # fmt: skip
    # Seven statements, through the `}` of the `if`: the block is inside `planted`.
    assert case["statements"] == 7 and case["planted"]["lines"] == [START + 2, START + 9]
    assert case["original"]["lines"] == [2, 9] and case["sub_blocks"] == 1


@pytest.mark.parametrize(
    "argv", [["--limit", "0"], ["--limit", "0", "--out", "x"], ["--limit", "3"]]
)
def test_a_trial_run_needs_a_limit_of_one_or_more_and_its_own_output_directory(
    argv: list[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("sys.argv", ["fragment_inline", *argv])
    with pytest.raises(SystemExit) as stopped:
        fi.main()
    assert stopped.value.code == 2


def test_donors_fit_the_statement_range_and_may_hold_a_sub_block() -> None:
    long = DONOR.replace("priceLine", "longLine").replace(
        "  return", "".join(f"  const v{n} = item.x{n}\n" for n in range(10)) + "  return"
    )
    looped = SUM_PRICES.replace("count += 1", "count += 1\n    a()\n    b()")  # a 5-statement for
    files = {**FILES, "src/cart/total.ts": looped, "src/cart/long.ts": long}
    assert [u.symbol for u in fi.donors(parsed(files), CONFIG)] == ["priceLine", "sumPrices"]


def test_answers_are_cached_so_a_rerun_makes_no_call(tmp_path: Path) -> None:
    cache = reimplement.Cache(tmp_path)
    first, second = Model(), Model()
    assert generate(first, cache) == generate(second, cache)
    assert len(first.prompts) == 1 and second.prompts == []


def test_a_donor_the_review_drops_is_counted_with_its_reason() -> None:
    donor = fi.donors(parsed(), CONFIG)[0].id
    review = {donor: "makes no sense in a formatter"}
    doc, patches = fi.generate(
        parsed(), FILES.__getitem__, Model(), TypeScriptParser(), CONFIG, review=review
    )
    assert doc["count"] == 0 and patches == {} and doc["rejected"] == {"review": 1}
    assert cast(list[dict[str, Any]], doc["failed"])[0]["detail"] == review[donor]
    with pytest.raises(ValueError, match="no case"):
        fi.generate(
            parsed(), FILES.__getitem__, Model(), TypeScriptParser(), CONFIG, review={"x": "y"}
        )


def cases(clean: int, other: int) -> list[dict[str, Any]]:
    return [{"id": f"i{n:03d}", "sub_blocks": int(n >= clean)} for n in range(clean + other)]


def test_parts_are_drawn_by_seed_with_both_strata_in_proportion() -> None:
    kept = cases(70, 80)
    part = fi.parts(kept, 7)
    assert part == fi.parts(kept, 7) and part != fi.parts(kept, 8)
    sizes = {name: [cid for cid, p in part.items() if p == name] for name in set(part.values())}
    assert {name: len(ids) for name, ids in sizes.items()} == {
        "in_sample": 30, "labels": 50, "held_out": 70
    }  # fmt: skip
    clean = {c["id"] for c in kept if c["sub_blocks"] == 0}
    assert sum(cid in clean for cid in sizes["in_sample"]) in (13, 14, 15)
    assert sum(cid in clean for cid in sizes["labels"]) in (22, 23, 24)


def test_short_of_all_three_sizes_the_first_two_shrink_then_it_fails() -> None:
    part = fi.parts(cases(60, 70), 7)
    assert sorted(set(part.values())) == ["held_out", "in_sample", "labels"]
    assert list(part.values()).count("in_sample") == 20
    assert list(part.values()).count("labels") == 40
    with pytest.raises(ValueError, match="under the 120"):
        fi.parts(cases(60, 59), 7)


def test_a_run_holds_one_statement_of_its_own_between_copied_ones() -> None:
    doc, _ = generate(Model(EDITED))
    (case,) = cast(list[dict[str, Any]], doc["cases"])
    assert case["statements"] == 5 and case["edited"] == 1
    assert case["planted"]["lines"] == [START + 2, START + 7]


def test_v2_asks_for_the_copy_in_the_functions_own_body() -> None:
    assert "not inside a local function" in fi.PROMPTS[2]
    assert "not inside a local function" not in fi.PROMPTS[1]
