"""The real copied-fragments set (`experiments/fragment_cases.py`): the synthetic base, the
re-adding patch, the split and the labels."""

import json
import random
from collections import defaultdict

import pytest
from test_fragment_harvest import CONFIG, OTHER, RUN, _fn

from experiments import fragment_cases as fc
from experiments import fragment_harvest as fh
from experiments.common import newline_lines
from experiments.target import HONO, REPO_ROOT
from toki.adapters.ts_parser import TypeScriptParser
from toki.model import Level, LineRange, Unit


def _units(sources: dict[str, str]) -> list[Unit]:
    return [u for path, text in sources.items() for u in TypeScriptParser().parse(path, text)]


def _items(sources: dict[str, str]) -> tuple[list[fc.Item], list[Unit]]:
    units = _units(sources)
    return fc.items(HONO, fh.harvest(HONO, CONFIG, units), units), units


def test_a_side_is_line_exclusive_only_when_its_lines_hold_nothing_else() -> None:
    (f, *_) = _units({"src/a.ts": _fn("a", OTHER[0] + RUN + "  stop(); go(2)\n")})
    assert fc.line_exclusive(fh.Side(f, 1, 5))
    assert not fc.line_exclusive(fh.Side(f, 5, 6))  # shares its line with go(2)


def test_lines_removed_shift_the_lines_after_them() -> None:
    lines = [f"{n}\n" for n in range(1, 11)]
    gone = [LineRange(2, 3), LineRange(7, 7)]
    assert fc.without(lines, gone) == [f"{n}\n" for n in (1, 4, 5, 6, 8, 9, 10)]
    assert fc.base_line(gone, 5) == 3 and fc.base_line(gone, 9) == 6
    assert fc.base_line(gone, 7) == 5  # a removed range's start: where it goes back


def test_a_removal_that_breaks_the_parse_or_overlaps_a_taken_range_is_refused() -> None:
    source = _fn("a", OTHER[0] + RUN)
    plan = fc.Plan({"src/a.ts": source.splitlines(keepends=True)})
    assert plan.removable("src/a.ts", LineRange(3, 6))
    assert not plan.removable("src/a.ts", LineRange(6, 7))  # takes the closing brace
    plan.kept["src/a.ts"].append(LineRange(4, 4))
    assert not plan.removable("src/a.ts", LineRange(3, 6))


def test_a_case_is_removed_from_the_base_and_its_patch_puts_it_back() -> None:
    sources = {"src/a.ts": _fn("a", OTHER[0] + RUN + OTHER[1]) + _fn("c", "".join(OTHER[2:])),
               "src/b.ts": _fn("b", OTHER[2] + RUN + OTHER[3])}  # fmt: skip
    found, units = _items(sources)
    functions = [u for u in units if u.level is Level.FUNCTION]
    plan = fc.Plan({p: t.splitlines(keepends=True) for p, t in sources.items()})
    (b,), dropped = fc.build(found, functions, plan, CONFIG, random.Random(1))
    assert dropped == []
    file = b.host.function.file
    assert plan.removed[file][0] == b.removed
    assert plan.kept[b.donor.function.file] == [b.donor.lines]
    units_at: defaultdict[str, list[Unit]] = defaultdict(list)
    for u in units:
        units_at[u.file].append(u)
    fc.check_base(plan, units_at)  # every untouched function survives, the file parses
    patch, at = fc.readd(plan, file, b.removed)
    assert at == fc.base_line(plan.removed[file], b.removed.start)
    added = [ln[1:] for ln in patch.splitlines(keepends=True)[3:] if ln.startswith("+")]
    assert added == plan.source[file][b.removed.start - 1 : b.removed.end]


def test_items_that_share_a_function_are_one_group_in_one_part() -> None:
    sources = {"src/a.ts": _fn("a", OTHER[0] + RUN),
               "src/b.ts": _fn("b", OTHER[1] + RUN),
               "src/c.ts": _fn("c", OTHER[2] + RUN)}  # fmt: skip
    found, _ = _items(sources)
    assert len(found) == 3  # a-b, a-c, b-c
    parts = fc.split(found, random.Random(1))
    assert len({g for g, _ in parts.values()}) == 1
    assert len({p for _, p in parts.values()}) == 1


def test_the_audit_replaces_the_blind_label_and_keeps_it() -> None:
    blind = {"worth": False, "kind": "idiom", "reason": "shape only"}
    labels = {"labels": {"x": blind, "y": blind, "z": blind},
              "audit": {"by": "the user", "cases": {
                  "x": {"worth": True, "kind": "copy", "reason": "shared logic"},
                  "y": {"worth": False}}}}  # fmt: skip
    x = fc.label_of("x", labels)
    assert x["worth"] and x["label"]["kind"] == "copy" and x["label"]["blind"] == blind
    assert x["label"]["flipped"] and x["label"]["by"] == "the user"
    y, z = fc.label_of("y", labels), fc.label_of("z", labels)
    assert not y["worth"] and y["label"]["audited"] and not y["label"]["flipped"]
    assert not z["label"]["audited"] and z["label"]["reason"] == "shape only"
    assert fc.label_of("x", None) == {}


def test_worth_is_counted_per_part_and_kind() -> None:
    cases = [{"part": "held_out", "kind": "duplication", "worth": True},
             {"part": "held_out", "kind": "duplication", "worth": False},
             {"part": "development", "kind": "edited", "worth": True}]  # fmt: skip
    assert fc.worth_counts(cases) == {
        "development": {"edited": {"worth": 1, "not": 0}},
        "held_out": {"duplication": {"worth": 1, "not": 1}},
    }
    assert fc.worth_counts([{"part": "held_out", "kind": "edited"}]) == {}


# The scripts that build the set may change for good reasons; the set and its inputs may not.
# `config/v1.toml` is the manifest's key: where v1's config was when the set was frozen.
_CHANGEABLE = {"experiments/fragment_cases.py", "config/v1.toml"}


def test_the_frozen_set_matches_its_manifest() -> None:
    manifest = json.loads((fc.OUT / "manifest.json").read_text(encoding="utf-8"))
    hashes = manifest["sha256"]
    for rel, digest in hashes.items():
        if rel not in _CHANGEABLE:
            assert fc.sha256(REPO_ROOT / rel) == digest, rel
    on_disk = {str(p.relative_to(REPO_ROOT)) for p in fc.OUT.rglob("*")
               if p.is_file() and p.name != "manifest.json"}  # fmt: skip
    assert on_disk <= hashes.keys()


@pytest.mark.parametrize("argv", [
    ["--labels", "x.json", "--targets", "typeorm"],
    ["--labels", "x.json", "--out", "/nowhere/set"],
])  # fmt: skip
def test_freezing_refuses_a_partial_set_or_a_path_outside_the_repository(
    argv: list[str], capsys: pytest.CaptureFixture[str]
) -> None:
    with pytest.raises(SystemExit) as e:
        fc.main(argv)
    assert e.value.code == 2 and "--labels" in capsys.readouterr().err


def test_lines_split_on_newlines_only() -> None:
    assert newline_lines("a\x0cb\n\u2028c\nd") == ["a\x0cb\n", "\u2028c\n", "d"]
    assert newline_lines("a\n") == ["a\n"] and newline_lines("") == []
