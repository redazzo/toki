"""Stage 1, `map_units`: touched units with changed lines, and the exclusion set (F1, F3)."""

from pathlib import Path

import pytest
from fakes import FakeParser, FakeRepo
from fixtures import GitFixture

from toki.adapters.git_repo import GitRepo
from toki.adapters.ts_parser import TypeScriptParser
from toki.model import BasePlace, Change, Config, DiffUnits, FileDiff, Hunk, Level, LineRange
from toki.stages.map_units import map_units

# Lines 1-9: `total` (a `for` block on 3-5); lines 11-14: `label`.
UTIL = """\
export function total(xs: number[]): number {
  let sum = 0;
  for (const x of xs) {
    sum += x;
  }
  return sum;
  // end
  // of total
}

function label(n: number): string {
  const s = String(n);
  return s;
}
"""

EXTRA = """\
export function double(n: number): number {
  return n * 2;
}
"""


def _ids(result: DiffUnits) -> dict[str, tuple[Change | None, tuple[LineRange, ...]]]:
    return {u.id: (u.change, u.changed_lines) for u in result.units}


def _check(diff: FileDiff, old: str, new: str) -> DiffUnits:
    repo = FakeRepo({"b": {"src/util.ts": old}, "h": {"src/util.ts": new}}, {("b", "h"): [diff]})
    return map_units(repo, FakeParser(), "b", "h")


TOTAL = "src/util.ts:total:function:1-9"
FOR = "src/util.ts:total.for@1:block:3-5"
LABEL = "src/util.ts:label:function:11-14"


def test_a_changed_line_in_a_block_touches_the_block_and_its_function() -> None:
    new = UTIL.replace("sum += x;", "sum = sum + x;")
    result = _check(FileDiff("src/util.ts", "src/util.ts", (Hunk(4, 1, 4, 1),)), UTIL, new)
    assert _ids(result) == {
        TOTAL: (Change.MODIFIED, (LineRange(4, 4),)),
        FOR: (Change.MODIFIED, (LineRange(4, 4),)),
    }
    assert result.excluded == {TOTAL, FOR}


def test_an_untouched_unit_is_not_checked_but_is_excluded_inside_a_changed_one() -> None:
    new = UTIL.replace("  // end\n", "  // END\n")
    result = _check(FileDiff("src/util.ts", "src/util.ts", (Hunk(7, 1, 7, 1),)), UTIL, new)
    assert set(_ids(result)) == {TOTAL}
    # The `for` block is untouched, but its code is part of head `total`, which would
    # otherwise find base `for` as a near-duplicate of itself.
    assert result.excluded == {TOTAL, FOR}


def test_an_untouched_unit_outside_changed_ones_is_not_excluded() -> None:
    new = UTIL.replace("  return s;\n", "  return s; // s\n")
    result = _check(FileDiff("src/util.ts", "src/util.ts", (Hunk(13, 1, 13, 1),)), UTIL, new)
    assert result.excluded == {LABEL}


def test_an_insertion_inside_a_function_excludes_its_pre_change_version() -> None:
    new = UTIL.replace("  return s;\n", "  void s;\n  return s;\n")
    # git: one line inserted after old line 12, at new line 13.
    result = _check(FileDiff("src/util.ts", "src/util.ts", (Hunk(12, 0, 13, 1),)), UTIL, new)
    assert _ids(result) == {
        "src/util.ts:label:function:11-15": (Change.MODIFIED, (LineRange(13, 13),))
    }
    assert result.excluded == {LABEL}


def test_an_insertion_after_a_function_does_not_exclude_it() -> None:
    new = UTIL + "\n" + EXTRA
    result = _check(FileDiff("src/util.ts", "src/util.ts", (Hunk(14, 0, 15, 4),)), UTIL, new)
    assert _ids(result) == {
        "src/util.ts:double:function:16-18": (Change.ADDED, (LineRange(16, 18),))
    }
    assert result.excluded == frozenset()


def test_a_unit_that_only_lost_lines_is_excluded_but_not_checked() -> None:
    new = UTIL.replace("  // of total\n", "")
    result = _check(FileDiff("src/util.ts", "src/util.ts", (Hunk(8, 1, 7, 0),)), UTIL, new)
    assert result.units == ()
    assert result.excluded == {TOTAL, FOR}


def test_unsupported_files_are_skipped() -> None:
    repo = FakeRepo(
        {"b": {}, "h": {"README.md": "function f() {\n}\n"}},
        {("b", "h"): [readme := FileDiff(None, "README.md", (Hunk(0, 0, 1, 2),))]},
    )
    # The diff's files are kept whatever the parser reads: stage 8 moves lines through them.
    assert map_units(repo, FakeParser(), "b", "h") == DiffUnits((), frozenset(), (readme,))


# Against real git history: GitRepo, the fixture builder and the toy parser together.


@pytest.fixture
def fx(tmp_path: Path) -> GitFixture:
    fx = GitFixture(tmp_path / "repo")
    fx.write("src/util.ts", UTIL)
    fx.write("src/other/extra.ts", EXTRA)
    fx.write("README.md", "# fixture\n")
    return fx


def _run(fx: GitFixture, base: str, head: str) -> DiffUnits:
    return map_units(GitRepo(fx.root), FakeParser(), base, head)


def test_new_file_units_are_added_in_full(fx: GitFixture) -> None:
    base = fx.commit()
    fx.write("src/fresh.ts", UTIL)
    result = _run(fx, base, fx.commit())
    assert {u.symbol: u.change for u in result.units} == {
        "total": Change.ADDED,
        "total.for@1": Change.ADDED,
        "label": Change.ADDED,
    }
    assert all(u.changed_lines == (u.lines,) for u in result.units)
    assert result.excluded == frozenset()


def test_modified_function_carries_its_changed_lines(fx: GitFixture) -> None:
    base = fx.commit()
    fx.write("src/util.ts", UTIL.replace("let sum = 0;", "let sum = 0;\n  const n = 1;"))
    result = _run(fx, base, fx.commit())
    total = next(u for u in result.units if u.symbol == "total")
    assert (total.change, total.changed_lines, total.lines) == (
        Change.MODIFIED,
        (LineRange(3, 3),),
        LineRange(1, 10),
    )
    assert result.excluded == {TOTAL, FOR}


def test_function_moved_to_another_file_excludes_the_old_one(fx: GitFixture) -> None:
    base = fx.commit()
    label = UTIL[UTIL.index("function label") :]
    fx.write("src/util.ts", UTIL[: UTIL.index("\nfunction label")])
    fx.write("src/other/extra.ts", EXTRA + "\n" + label)
    result = _run(fx, base, fx.commit())
    assert [(u.file, u.symbol, u.change) for u in result.units] == [
        ("src/other/extra.ts", "label", Change.ADDED)
    ]
    assert result.excluded == {LABEL}


def test_deleted_and_renamed_files_exclude_all_their_units(fx: GitFixture) -> None:
    base = fx.commit()
    fx.delete("src/other/extra.ts")
    fx.move("src/util.ts", "src/lib/util.ts")
    result = _run(fx, base, fx.commit())
    assert result.units == ()
    assert result.excluded == {
        TOTAL,
        FOR,
        LABEL,
        "src/other/extra.ts:double:function:1-3",
    }


def test_renamed_and_edited_file_checks_only_the_edited_units(fx: GitFixture) -> None:
    base = fx.commit()
    fx.move("src/util.ts", "src/lib/util.ts")
    fx.write("src/lib/util.ts", UTIL.replace("String(n)", "`${n}`"))
    result = _run(fx, base, fx.commit())
    assert [(u.id, u.level) for u in result.units] == [
        ("src/lib/util.ts:label:function:11-14", Level.FUNCTION)
    ]
    assert result.excluded == {TOTAL, FOR, LABEL}


def test_a_modified_unit_carries_its_place_in_the_base(fx: GitFixture) -> None:
    """Lines added above `label` move it down: `git log -L` on the base needs the old lines."""
    base = fx.commit()
    fx.move("src/util.ts", "src/lib/util.ts")
    fx.write(
        "src/lib/util.ts", EXTRA + "\n" + UTIL.replace("  return s;", "  void s;\n  return s;")
    )
    result = _run(fx, base, fx.commit())
    assert {u.symbol: (u.lines, u.base) for u in result.units} == {
        "double": (LineRange(1, 3), None),  # added: the base holds none of it
        "label": (LineRange(15, 19), BasePlace("src/util.ts", LineRange(11, 14), "label")),
    }


def _bases(diff: FileDiff, old: str, new: str) -> dict[str, BasePlace | None]:
    return {u.symbol: u.base for u in _check(diff, old, new).units}


def test_a_base_place_is_the_base_unit_not_the_whole_rewritten_hunk() -> None:
    """`gone` is deleted and `tail`'s first line rewritten in one hunk: the mapped lines
    take in `gone` too, but `tail`'s base place is its own base lines."""
    old = "function keep() {\n  a();\n}\nfunction gone() {\n  b();\n  b();\n}\n"
    old += "function tail() {\n  c();\n}\n"
    new = "function keep() {\n  a();\n}\nfunction tail(x) {\n  c();\n}\n"
    diff = FileDiff("src/util.ts", "src/util.ts", (Hunk(4, 5, 4, 1),))
    assert diff.base_lines(LineRange(4, 6)) == LineRange(4, 10)
    assert _bases(diff, old, new) == {"tail": BasePlace("src/util.ts", LineRange(8, 10), "tail")}


def test_a_renamed_unit_is_placed_by_its_unchanged_lines_not_the_rewritten_hunk() -> None:
    """`tail` renamed as its signature changes: `gone`, deleted in the same hunk, shares
    more of the mapped lines, but `tail` holds the unchanged ones."""
    old = "function keep() {\n  a();\n}\nfunction gone() {\n  b();\n  b();\n  b();\n}\n"
    old += "function tail() {\n  c();\n}\n"
    new = "function keep() {\n  a();\n}\nfunction last(x) {\n  c();\n}\n"
    diff = FileDiff("src/util.ts", "src/util.ts", (Hunk(4, 6, 4, 1),))
    assert _bases(diff, old, new) == {"last": BasePlace("src/util.ts", LineRange(9, 11), "tail")}


def test_a_base_place_names_the_base_unit_when_it_is_another() -> None:
    """`gamma` replaces `alpha` in place, sharing its last two lines: alpha's place, named."""
    old = "function alpha() {\n  a();\n  return 1;\n}\n"
    new = "function gamma() {\n  z();\n  return 1;\n}\n"
    diff = FileDiff("src/util.ts", "src/util.ts", (Hunk(1, 2, 1, 2),))
    assert _bases(diff, old, new) == {"gamma": BasePlace("src/util.ts", LineRange(1, 4), "alpha")}


def test_a_base_place_with_no_base_unit_there_is_the_mapped_lines() -> None:
    """Code the base had outside any function, now wrapped in one: no symbol to name."""
    old, new = "  a();\n  b();\n", "function f() {\n  a();\n  b();\n}\n"
    diff = FileDiff("src/util.ts", "src/util.ts", (Hunk(0, 0, 1, 1), Hunk(2, 0, 4, 1)))
    assert _bases(diff, old, new) == {"f": BasePlace("src/util.ts", LineRange(1, 2), None)}


def test_keep_drops_units_on_both_sides() -> None:
    old = "export function each(xs) {\n  xs.forEach((x) => {\n    use(x)\n  })\n}\n"
    new = old.replace("use(x)", "use(x + 1)")
    diff = FileDiff("src/each.ts", "src/each.ts", (Hunk(3, 1, 3, 1),))
    repo = FakeRepo({"b": {"src/each.ts": old}, "h": {"src/each.ts": new}}, {("b", "h"): [diff]})
    every = map_units(repo, TypeScriptParser(), "b", "h")
    assert len(every.units) == len(every.excluded) == 2  # `each` and its callback
    kept = map_units(repo, TypeScriptParser(), "b", "h", Config("t").keeps_kind)
    assert [u.symbol for u in kept.units] == ["each"]
    assert len(kept.excluded) == 1
