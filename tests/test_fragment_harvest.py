"""The fragment harvest (`experiments/fragment_harvest.py`): runs, shapes, the cap, groups."""

import random

import pytest

from experiments import fragment_harvest as fh
from experiments.target import HONO
from yotadiff.adapters.ts_parser import TypeScriptParser
from yotadiff.model import Config, Unit

CONFIG = Config(version="t")
# Four flat statements, over 20 named nodes together.
RUN = "  const v = load(key, 1)\n  cache.set(key, v)\n  emit('set', key, v)\n  log.info(key)\n"
# Five statements that normalise unlike each other and unlike the run's.
OTHER = ["  go(1)\n", "  let s = 'x'\n", "  stop()\n", "  w += 2\n", "  t.u.v = []\n"]


def _parse(path: str, source: str) -> list[Unit]:
    return list(TypeScriptParser().parse(path, source))


def _fn(name: str, body: str, params: str = "key") -> str:
    return f"function {name}({params}) {{\n{body}}}\n"


def test_a_run_copied_into_two_functions_is_one_duplication_of_shape_run() -> None:
    units = _parse("src/a.ts", _fn("a", OTHER[0] + RUN + OTHER[1]))
    renamed = RUN.replace("key", "k").replace("v", "w")
    units += _parse("src/b.ts", _fn("b", OTHER[2] + renamed + OTHER[3], "k"))
    doc = fh.harvest(HONO, CONFIG, units)
    (d,) = doc["duplications"]
    assert (d["shape"], d["form"], d["statements"]) == ("run", "renamed", 4)
    assert d["a"]["lines"] == [3, 6] and d["b"]["lines"] == [3, 6]
    assert doc["counts"]["groups"] == 1


def test_overlapping_runs_merge_into_the_longest_and_need_the_node_floor() -> None:
    long = RUN + "  done(key)\n"
    units = _parse("src/a.ts", _fn("a", OTHER[0] + long))
    units += _parse("src/b.ts", _fn("b", long + OTHER[1]))
    (d,) = fh.harvest(HONO, CONFIG, units)["duplications"]
    assert d["statements"] == 5
    tiny = "  a()\n  b()\n  c()\n  d()\n"
    small = _parse("src/a.ts", _fn("a", tiny + OTHER[0])) + _parse("src/b.ts", _fn("b", tiny))
    assert fh.harvest(HONO, CONFIG, small)["duplications"] == []


def test_whole_on_one_side_is_inline_and_on_both_is_dropped() -> None:
    body = RUN + "  done(key)\n"  # five statements: a function that passes F4
    host = _parse("src/a.ts", _fn("a", OTHER[0] + body + OTHER[1]))
    whole = _parse("src/b.ts", _fn("b", body))
    (d,) = fh.harvest(HONO, CONFIG, host + whole)["duplications"]
    assert d["shape"] == "inline" and d["b"]["whole"]
    doc = fh.harvest(HONO, CONFIG, whole + _parse("src/c.ts", _fn("c", body)))
    assert doc["duplications"] == [] and doc["counts"]["whole_both"] == 1


def test_an_edited_copy_is_two_equal_runs_around_an_unequal_statement() -> None:
    head, tail = RUN[: RUN.index("  emit")], RUN[RUN.index("  emit") :]
    units = _parse("src/a.ts", _fn("a", OTHER[3] + head + OTHER[0] + tail))
    units += _parse("src/b.ts", _fn("b", head + OTHER[1] + OTHER[2] + tail))
    doc = fh.harvest(HONO, CONFIG, units)
    assert doc["duplications"] == []
    (e,) = doc["edited"]
    assert e["a"]["statements"] == [1, 6] and e["b"]["statements"] == [0, 6]
    assert e["shape"] == "inline"  # b's whole body


def test_the_cap_keeps_two_matches_per_file_pair_and_groups_share_a_function() -> None:
    source = "".join(_fn(f"f{i}", OTHER[i] + RUN) for i in range(4))
    units = _parse("src/a.ts", source) + _parse("src/b.ts", _fn("b", RUN + OTHER[4]))
    doc = fh.harvest(HONO, CONFIG, units)
    counts = doc["counts"]
    assert counts["before_cap"] == 10  # five functions, every pair
    assert counts["duplications"] == 4  # two in a.ts with itself, two across
    assert counts["groups"] == 1
    ms = [fh.Match(fh.Side(u, 0, 1), fh.Side(u, 0, 1)) for u in units]
    assert len(fh.cap(ms, random.Random(1))) == 3  # a.ts with itself twice, b.ts once


def test_excluded_globs_and_files_outside_the_roots_are_left_out(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    units = _parse("src/a.ts", _fn("a", OTHER[0] + RUN))
    units += _parse("lib/b.ts", _fn("b", OTHER[1] + RUN))
    units += _parse("pkg/x/src/mirror/c.ts", _fn("c", OTHER[2] + RUN))
    assert fh.harvest(HONO, CONFIG, units)["counts"]["duplications"] == 1
    monkeypatch.setitem(fh.EXCLUDE, HONO.name, ("**/mirror/**",))
    assert fh.harvest(HONO, CONFIG, units)["counts"]["duplications"] == 0


def test_a_side_is_balanced_unless_it_opens_or_closes_a_block() -> None:
    body = "  const s = `x${key}y`\n  if (key) {\n    go(key)\n  }\n  stop()\n"
    (f, *_) = _parse("src/a.ts", _fn("a", body))
    assert [s.kind for s in f.statements][:2] == ["lexical_declaration", "if_statement"]
    assert fh.Side(f, 0, 4).balanced  # the declaration, the if with its body, stop()
    assert not fh.Side(f, 0, 2).balanced  # ends on the if's header
    assert not fh.Side(f, 2, 4).balanced  # starts inside the if's body


def test_a_run_is_trimmed_to_whole_statements() -> None:
    units = _parse("src/a.ts", _fn("a", OTHER[0] + RUN + "  if (key) {\n    go(1)\n  }\n"))
    units += _parse("src/b.ts", _fn("b", OTHER[1] + RUN + "  if (key) {\n    stop()\n  }\n"))
    doc = fh.harvest(HONO, CONFIG, units)
    (d,) = doc["duplications"]
    assert d["statements"] == 4 and d["a"]["lines"] == [3, 6]  # the if's header left out
    assert doc["counts"]["not_whole_statements"] == 0
