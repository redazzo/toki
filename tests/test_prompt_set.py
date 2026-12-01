"""The labelled sweep pair set of a judge-prompt check (`experiments/prompt_set.py`), and
`prompt_check`'s use of it."""

import json
from pathlib import Path

import pytest

from experiments import prompt_check
from experiments import prompt_set as ps
from experiments.prompt_set import Labelled
from yotadiff.model import Level, LineRange, Unit


def _unit(name: str, code: str, line: int = 1) -> Unit:
    return Unit(f"src/{name}.ts", name, Level.BLOCK, LineRange(line, line + 1), code)


def test_new_is_the_unit_the_run_judged_as_new_else_the_later_id() -> None:
    assert ps.oriented("a", "b", {"a ~ b"}) == ("a", "b")
    assert ps.oriented("b", "a", {"a ~ b"}) == ("a", "b")
    assert ps.oriented("a", "b", set()) == ("b", "a")


def test_run_pairs_keep_two_unit_reads_of_the_three_layers() -> None:
    labels = {
        "copies": {"c1": {"worth": True}},
        "near_copies": {"n1": {"worth": False}, "n2": {"worth": True}},
        "containers": {"k1": {"worth": False}},
    }
    keys = {
        "copies": {"c1": {"read": ["x", "y"], "delivered": True}},
        "near_copies": {"n1": {"read": ["p", "q", "r"]}, "n2": {"read": ["p", "q"]}},
    }

    pairs = ps.run_pairs("run", labels, keys, ["x ~ y"])

    assert pairs == [
        Labelled("x", "y", "copies", True, "run/c1", delivered=True),
        Labelled("q", "p", "near_copies", True, "run/n2"),
    ]
    assert [p.kind for p in pairs] == ["right", "near"]
    assert Labelled("a", "b", "grey_band", True, "s").kind is None
    assert Labelled("a", "b", "grey_band", False, "s").kind == "wrong"


def test_baseline_delivered_counts_the_held_out_copies_the_runs_already_confirmed() -> None:
    rows = [{"part": "held_out", "kind": "right", "delivered": True},
            {"part": "held_out", "kind": "right", "delivered": None},
            {"part": "held_out", "kind": "wrong", "delivered": True},
            {"part": "development", "kind": "right", "delivered": True}]  # fmt: skip

    assert ps.baseline_delivered(rows) == (1, 1, 2)


def test_a_pair_labelled_twice_keeps_its_first_label() -> None:
    first = Labelled("a", "b", "copies", True, "one/c1")
    again = Labelled("b", "a", "copies", False, "two/c4")

    assert ps.pool([[first], [again]]) == [first]


def test_form_ignores_indentation_and_blank_lines() -> None:
    units = {"a": _unit("a", "if (x) {\n  y()\n}"), "b": _unit("b", "if (x) {\n\n    y()\n}"),
             "c": _unit("c", "if (z) {\n  y()\n}")}  # fmt: skip

    assert ps.form_of(Labelled("a", "b", "copies", True, "s"), units) == "verbatim"
    assert ps.form_of(Labelled("a", "c", "copies", True, "s"), units) == "renamed"
    assert ps.form_of(Labelled("a", "c", "near_copies", True, "s"), units) is None


def _pairs() -> list[Labelled]:
    right = [Labelled(f"r{i}", f"s{i}", "copies", True, "s", "verbatim") for i in range(4)]
    wrong = [Labelled(f"w{i}", f"v{i}", layer, False, "s")
             for i, layer in enumerate(["copies", "near_copies", "grey_band"] * 5)]  # fmt: skip
    near = [Labelled(f"n{i}", f"m{i}", "near_copies", True, "s") for i in range(5)]
    return right + wrong + near


def test_read_pairs_go_to_development_and_the_draw_is_seeded() -> None:
    pairs = _pairs()
    groups = [frozenset({"r0", "s0", "other"})]

    chosen = ps.split(pairs, groups, seed=7)

    parts = {(part, p.kind): 0 for part, p in chosen}
    for part, p in chosen:
        parts[part, p.kind] += 1
    assert ("development", Labelled("r0", "s0", "copies", True, "s", "verbatim")) in chosen
    assert parts == {("held_out", "right"): 3, ("held_out", "wrong"): ps.HELD_WRONG,
                     ("development", "right"): 1, ("development", "wrong"): ps.DEV_EXTRA,
                     ("development", "near"): ps.DEV_EXTRA}  # fmt: skip
    held_wrong = [p.layer for part, p in chosen if part == "held_out" and p.kind == "wrong"]
    assert {held_wrong.count(layer) for layer in ps.LAYERS} <= {3, 4}  # round robin by layer
    assert len({(p.new, p.match) for _, p in chosen}) == len(chosen)
    assert chosen == ps.split(pairs, groups, seed=7)
    assert chosen != ps.split(pairs, groups, seed=8)


def test_the_set_round_trips_into_prompt_check_pairs() -> None:
    units = {"a": _unit("a", "x()", 3), "b": _unit("b", "x()", 9)}
    chosen = [("held_out", Labelled("a", "b", "copies", True, "run/c1", "verbatim")),
              ("development", Labelled("b", "a", "grey_band", False, "run/g2"))]  # fmt: skip
    doc = {"target": {"name": "t"}, "pairs": ps.set_rows(chosen, units)}

    rows, by_id = prompt_check.set_pairs(doc, ["held_out"])

    assert [r["id"] for r in rows] == ["held_out_right-01"]
    assert rows[0]["stratum"] == "held_out_right" and rows[0]["new"] == units["a"].id
    pair = by_id["held_out_right-01"].pair
    assert pair is not None and (pair.new, pair.match) == (units["a"], units["b"])
    assert by_id["held_out_right-01"].right


def test_by_form_counts_the_pairs_with_a_form_per_stratum_and_form() -> None:
    pairs = [{"id": "v", "stratum": "held_out_right", "form": "verbatim"},
             {"id": "r", "stratum": "held_out_right", "form": "renamed"},
             {"id": "g", "stratum": "held_out_wrong", "form": None}]  # fmt: skip
    answers = (("v", "intentional"), ("r", "extract_shared"), ("g", "not_similar"))
    calls = [{"pair": i, "n": 1, "prompt": "p1", "verdict": v, "usable": False, "ranges": []}
             for i, v in answers]  # fmt: skip

    strata = prompt_check.by_form(pairs, calls, ["p1"])

    assert set(strata) == {"held_out_right/verbatim", "held_out_right/renamed"}
    assert strata["held_out_right/renamed"]["p1"]["majority_actionable"] == 1


def test_a_private_set_stays_outside_the_repository(tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    repo.mkdir()
    candidates = tmp_path / "c.json"
    candidates.write_text(json.dumps({"target": {"name": "repo", "private": True}}))
    inside = ps.REPO_ROOT / ".scratch-prompt-set.json"
    argv = [str(candidates), str(inside), "--runs", str(tmp_path), "--data", str(tmp_path),
            "--repo", str(repo)]  # fmt: skip
    with pytest.raises(SystemExit, match="inside"):
        ps.main(argv)
    assert not inside.exists()
