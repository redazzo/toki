"""Stage 2, `prepare`: the F4 noise filter, the normaliser (F5) and the fingerprint (F10)."""

import dataclasses

import pytest
from fakes.parser import toy_ts_units

from toki.adapters.ts_parser import TypeScriptParser
from toki.model import (
    RUN_LENGTH,
    Config,
    Level,
    LineRange,
    Representation,
    StatementNode,
    Unit,
    is_callback,
)
from toki.stages.prepare import prepare

PARSER = TypeScriptParser()
CONFIG = Config(version="t")

FIVE = """\
export function total(items: Item[], rate: number): number {
  let sum = 0
  for (const item of items) {
    sum += item.price * item.qty
    if (item.taxed) {
      sum += item.price * rate
    }
  }
  return sum
}
"""


def _units(source: str, path: str = "src/cart/total.ts") -> list[Unit]:
    return list(PARSER.parse(path, source))


def _unit(path: str = "src/a.ts", statements: int = 5, level: Level = Level.FUNCTION) -> Unit:
    stmt = StatementNode("expression_statement", LineRange(1, 1), 0, 1)
    return Unit(path, "f", level, LineRange(1, 9), "x", statements=(stmt,) * statements)


# --- F4 filter ------------------------------------------------------------------------


def test_functions_under_min_statements_are_dropped() -> None:
    kept = prepare([_unit(statements=4), _unit(statements=5)], CONFIG)
    assert [len(u.statements) for u in kept] == [5]
    assert prepare([_unit(statements=4)], dataclasses.replace(CONFIG, min_statements=4))


def test_sub_blocks_use_their_own_floor() -> None:
    blocks = [_unit(statements=n, level=Level.BLOCK) for n in (2, 3)]
    assert [len(u.statements) for u in prepare(blocks, CONFIG)] == [3]


def test_a_real_function_and_its_blocks() -> None:
    kept = {u.symbol for u in prepare(_units(FIVE), CONFIG)}
    # total: let, for header, +=, if header, +=, return = 6 statements; the loop holds 4,
    # the if 2 (below the block floor of 3).
    assert kept == {"total", "total.for@1"}


def test_getters_and_one_line_arrows_are_trivial() -> None:
    source = """\
export class Box {
  get size() { return this.items.length }
  set size(n: number) { this.n = n }
}
export const double = (x: number) => x * 2
"""
    assert prepare(_units(source), CONFIG) == ()


@pytest.mark.parametrize(
    ("path", "excluded"),
    [
        ("src/cart/total.ts", False),
        ("src/cart/total.test.ts", True),
        ("src/cart/total.spec.tsx", True),
        ("src/jsx/dom.test.mts", True),
        ("src/types.d.ts", True),
        ("test/helpers.ts", True),
        ("adapters/aws-lambda/test/mock.ts", True),
        ("src/__tests__/x.ts", True),
        ("build/fixtures/index.tsx", True),
        ("node_modules/pkg/index.ts", True),
        ("lib/vendor/util.ts", True),
        ("src/api.generated.ts", True),
        ("src/helper/testing/index.ts", False),
        ("src/latest.ts", False),
    ],
)
def test_default_globs_drop_tests_generated_and_vendored_paths(path: str, excluded: bool) -> None:
    assert (prepare([_unit(path)], CONFIG) == ()) is excluded


def test_exclude_globs_are_configurable() -> None:
    config = dataclasses.replace(CONFIG, exclude_globs=("bench*/**", "src/*.ts"))
    paths = ["benchmarks/a/b.ts", "src/a.ts", "src/x/a.ts", "src/x/a.test.ts"]
    assert [u.file for u in prepare([_unit(p) for p in paths], config)] == [
        "src/x/a.ts",
        "src/x/a.test.ts",  # the defaults are replaced, not extended
    ]


# --- normaliser -----------------------------------------------------------------------


def _normalised(unit: Unit) -> str:
    """`unit`'s normalised code, as `prepare` sets it with no filter in the way."""
    (out,) = prepare([unit], dataclasses.replace(CONFIG, min_statements=1, exclude_globs=()))
    assert out.normalised is not None
    return out.normalised


def test_identifiers_become_numbered_placeholders_and_literals_their_type() -> None:
    source = """\
function greet(name: string) {
  // say hello
  const msg = `hi ${name}` + "!" + 1 + true + null
  return msg.length > 0 ? msg : /x/.source
}
"""
    (fn,) = (u for u in _units(source) if u.level is Level.FUNCTION)
    assert _normalised(fn) == (
        "function ID1(ID2: string) {\n"
        "  const ID3 = `STRING${ID2}` + STRING + NUMBER + BOOLEAN + NULL\n"
        "  return ID3.ID4 > NUMBER ? ID3 : REGEX.ID5\n"
        "}"
    )


def test_placeholders_are_numbered_within_each_unit() -> None:
    blocks = [u for u in _units(FIVE) if u.level is Level.BLOCK]
    loop = next(u for u in blocks if u.symbol == "total.for@1")
    assert _normalised(loop).startswith("  for (const ID1 of ID2) {\n    ID3 += ID1.ID4 * ID1.ID5")


def test_a_unit_without_tokens_is_left_as_written() -> None:
    assert _normalised(_unit()) == "x"


def test_prepare_sets_normalised_whatever_the_representation() -> None:
    config = dataclasses.replace(CONFIG, representation=Representation.ORIGINAL)
    (fn, _) = prepare(_units(FIVE), config)
    assert fn.normalised == _normalised(fn) and fn.fingerprint is not None


def test_representation_texts() -> None:
    (fn, _) = prepare(_units(FIVE), CONFIG)
    assert fn.normalised is not None
    assert Representation.ORIGINAL.texts(fn) == (fn.code,)
    assert Representation.NORMALISED.texts(fn) == (fn.normalised,)
    assert Representation.BOTH.texts(fn) == (fn.code, fn.normalised)
    with pytest.raises(ValueError, match="prepare"):
        Representation.NORMALISED.texts(_unit())


# --- fingerprint ----------------------------------------------------------------------


def _fingerprint(source: str, path: str = "src/cart/total.ts") -> str | None:
    return prepare(_units(source, path), CONFIG)[0].fingerprint


def test_fingerprint_survives_renames_moves_layout_and_comments() -> None:
    renamed = (
        FIVE.replace("total", "sumUp")
        .replace("item", "it")
        .replace("sum ", "acc ")
        .replace("sum\n", "acc\n")
    )
    relaid = FIVE.replace("sum += item.price * item.qty", "sum+=item.price*item.qty // c")
    base = _fingerprint(FIVE)
    assert _fingerprint(renamed) == base
    assert _fingerprint(FIVE, "src/other/place.ts") == base
    assert _fingerprint("\n\n" + relaid) == base


def test_fingerprint_changes_with_the_logic() -> None:
    assert _fingerprint(FIVE.replace("item.price * rate", "item.price + rate")) != _fingerprint(
        FIVE
    )
    # The same name reused where a different one was is a different data flow.
    assert _fingerprint(FIVE.replace("item.qty", "item.price")) != _fingerprint(FIVE)


# --- the toy parser feeds prepare too -------------------------------------------------


def test_toy_parser_units_pass_the_filter() -> None:
    source = """\
function f(a) {
  const b = a + 1
  const c = b * 2
  log("x", c)
  for (const d of a) {
    use(d)
    use(d + 1)
    use(d + 2)
  }
}
"""
    kept = prepare(toy_ts_units("src/a.ts", source), CONFIG)
    assert [u.symbol for u in kept] == ["f", "f.for@1"]
    assert kept[0].normalised is not None
    assert kept[0].normalised.splitlines()[1] == "  const ID3 = ID2 + NUMBER"


# --- hash proof: statement runs (ADR-0017) --------------------------------------------

# Four statements, 45 named nodes: under F4's floor of 5, one run.
SHORT = """\
export function keep(rows: Row[], key: string): Row[] {
  const seen = new Set<string>()
  const out = rows.filter((r) => !seen.has(r[key]) && r.active === true)
  out.forEach((r) => seen.add(r[key]))
  return out.map((r) => ({ ...r, key: r[key] }))
}
"""
TOLD = dataclasses.replace(CONFIG, prompt_version="p4")  # hash proof needs a telling prompt
HASHING = dataclasses.replace(TOLD, hash_min_nodes=30)


def _function(source: str, config: Config = HASHING, path: str = "src/a.ts") -> Unit:
    (fn,) = (u for u in prepare(_units(source, path), config) if u.level is Level.FUNCTION)
    return fn


def test_hash_proof_off_hashes_nothing_and_keeps_only_what_f4_keeps() -> None:
    assert prepare(_units(SHORT), CONFIG) == ()
    kept = prepare(_units(FIVE), CONFIG)
    assert all(u.runs == () and not u.hash_only for u in kept)


def test_a_function_under_the_floor_with_a_run_over_the_node_floor_is_hash_only() -> None:
    fn = _function(SHORT)
    assert fn.hash_only and fn.fingerprint is not None and fn.normalised is not None
    (run,) = fn.runs
    assert run.lines == LineRange(2, 5) and run.nodes >= 30
    assert prepare(_units(SHORT), dataclasses.replace(TOLD, hash_min_nodes=run.nodes + 1)) == ()


def test_a_unit_over_the_floor_gets_its_runs_and_is_not_hash_only() -> None:
    fn = _function(FIVE, dataclasses.replace(TOLD, hash_min_nodes=1))
    assert not fn.hash_only
    # 6 statements, so runs from the first three; a compound statement's lines are its header's.
    assert [r.lines for r in fn.runs] == [LineRange(2, 5), LineRange(3, 6), LineRange(4, 9)]


def test_excluded_files_are_never_kept_for_their_runs() -> None:
    assert prepare(_units(SHORT, "src/a.test.ts"), HASHING) == ()


CALLBACK = """\
export function load(ids: string[]) {
  ids.forEach((id) => {
    const row = cache.get(id) ?? fetchRow(id, { retries: 3, timeout: 500 })
    const name = row.name.trim().toLowerCase()
    if (!name) { throw new Error(`empty name for ${id}`) }
    index.set(name, { id, row, seen: Date.now() })
  })
}
"""


@pytest.mark.parametrize("config", [CONFIG, HASHING], ids=["plain", "hashing"])
def test_callback_sub_blocks_are_dropped_unless_callback_blocks_is_on(config: Config) -> None:
    loose = dataclasses.replace(config, min_statements=1)
    assert [u.symbol for u in prepare(_units(CALLBACK), loose)] == ["load"]
    kept = prepare(_units(CALLBACK), dataclasses.replace(loose, callback_blocks=True))
    assert [u.symbol for u in kept] == ["load", "load.callback@1"]


def test_a_callbacks_sub_block_gets_the_runs_its_function_lacks() -> None:
    config = dataclasses.replace(HASHING, callback_blocks=True)
    by_symbol = {u.symbol: u for u in prepare(_units(CALLBACK), config)}
    # 5 statements (the `if` gives its header, then its `throw`): two runs.
    assert [r.lines for r in by_symbol["load.callback@1"].runs] == [
        LineRange(3, 5),
        LineRange(4, 6),
    ]
    # One statement, under the floor and with no run, but kept hash-only as the runs' owner.
    load = by_symbol["load"]
    assert load.hash_only and load.runs == ()


def test_a_block_level_piece_named_callback_is_no_callbacks_sub_block() -> None:
    (fn,) = (u for u in _units(CALLBACK) if u.level is Level.FUNCTION)
    for symbol in ("callback", "Emitter.callback", "load.callback@x"):
        assert not is_callback(dataclasses.replace(fn, level=Level.BLOCK, symbol=symbol))
    assert is_callback(dataclasses.replace(fn, level=Level.BLOCK, symbol="load.callback@2"))


def test_runs_without_node_counts_are_not_hashed() -> None:
    (fn,) = prepare([_unit(statements=4)], dataclasses.replace(HASHING, min_statements=4))
    assert fn.runs == ()
    assert prepare([_unit(statements=4)], HASHING) == ()


def test_a_rename_keeps_the_run_hash_and_changes_the_raw_hash() -> None:
    (run,) = _function(SHORT).runs
    (renamed,) = _function(SHORT.replace("seen", "known"), path="src/b.ts").runs
    (moved,) = _function("// note\n" + SHORT.replace("  ", "    "), path="src/c.ts").runs
    assert renamed.fingerprint == run.fingerprint and renamed.raw != run.raw
    assert (moved.fingerprint, moved.raw) == (run.fingerprint, run.raw)  # layout, comments


def test_identifiers_are_numbered_within_each_run() -> None:
    # A statement with new names before the loop renumbers the function, not the later runs.
    longer = FIVE.replace("  let sum = 0\n", "  let sum = 0\n  const unused = other\n")
    loose = dataclasses.replace(TOLD, hash_min_nodes=1)
    later = [r.fingerprint for r in _function(FIVE, loose).runs][1:]
    assert set(later) <= {r.fingerprint for r in _function(longer, loose).runs}
    assert _function(FIVE, loose).fingerprint != _function(longer, loose).fingerprint


def test_runs_hash_as_the_hash_proof_experiment_does() -> None:
    from experiments.hash_proof import RUN, _span
    from experiments.statement_runs import prepare_runs, statement_runs

    assert RUN == RUN_LENGTH
    loose = dataclasses.replace(TOLD, hash_min_nodes=1)
    for unit in prepare(_units(FIVE + SHORT), loose):
        expected = {
            (s.unit.lines, s.nodes, s.fingerprint, s.raw)
            for r in prepare_runs(statement_runs(unit, RUN, any_level=True), CONFIG)
            for s in [_span(r, unit)]
        }
        assert {(r.lines, r.nodes, r.fingerprint, r.raw) for r in unit.runs} == expected
