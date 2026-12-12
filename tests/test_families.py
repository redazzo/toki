"""The family facts in `model/families.py` (ADR-0025): the mirror mapping, co-change, holes
and "history not read", and the shown rule they hang on."""

from collections.abc import Sequence

import pytest

from toki.model import (
    Dependency,
    Family,
    FamilyMember,
    Level,
    LineCommit,
    LineRange,
    Link,
    LinkBasis,
    UnitRef,
    Verdict,
    cochange_files,
    families,
    history_was_read,
    is_bulk,
    is_shown,
    mirror_paths,
    shared_commits,
)

# A line of commits, oldest first; "s" is the branch's snapshot, after the base "c5".
LINE = ["c1", "c2", "c3", "c4", "c5", "s"]
BASE = "c5"


def ancestor(a: str, b: str) -> bool:
    return LINE.index(a) <= LINE.index(b)


def commit(
    sha: str,
    path: str = "a.py",
    files: tuple[str, ...] = (),
    renames: tuple[tuple[str, str], ...] = (),
) -> LineCommit:
    day = LINE.index(sha) + 1 if sha in LINE else 9
    return LineCommit(sha, f"2026-01-0{day}T00:00:00+00:00", (), path, files or (path,), renames)


def history(*shas: str, path: str = "a.py") -> tuple[LineCommit, ...]:
    """A history newest first, from shas given oldest first."""
    return tuple(commit(s, path) for s in reversed(shas))


def ref(file: str, symbol: str = "f", start: int = 1) -> UnitRef:
    return UnitRef(file, symbol, LineRange(start, start + 4), Level.FUNCTION)


def member(unit: UnitRef, hist: tuple[LineCommit, ...], *, in_diff: bool = False) -> FamilyMember:
    return FamilyMember(unit, "m", in_diff, hist, history_was_read(hist, shallow=False))


Shown = tuple[str, UnitRef, UnitRef]


def build(
    members: list[FamilyMember], links: list[Link], findings: Sequence[Shown] = ()
) -> tuple[Family, ...]:
    return families(members, links, findings, base=BASE, is_ancestor=ancestor, bulk_files=30)


# --- the shown rule ---------------------------------------------------------------------


def test_every_verdict_but_not_similar_is_shown() -> None:
    assert [v for v in Verdict if not is_shown(v)] == [Verdict.NOT_SIMILAR]
    assert not is_shown("not_similar")
    assert is_shown("intentional")
    assert is_shown(None)  # a saved finding without a verdict is printed, as before


# --- the mirror mapping -----------------------------------------------------------------


def test_a_path_mirrors_to_the_same_part_under_the_groups_other_roots() -> None:
    groups = [["packages/react-query/src", "packages/preact-query/src", "packages/vue-query/src"]]
    assert mirror_paths("packages/react-query/src/useBaseQuery.ts", groups) == (
        "packages/preact-query/src/useBaseQuery.ts",
        "packages/vue-query/src/useBaseQuery.ts",
    )


def test_nested_roots_mirror_both_ways_under_the_longest_root() -> None:
    groups = [["redis", "redis/asyncio"]]
    assert mirror_paths("redis/client.py", groups) == ("redis/asyncio/client.py",)
    assert mirror_paths("redis/asyncio/client.py", groups) == ("redis/client.py",)
    assert mirror_paths("redis/_parsers/resp3.py", groups) == ("redis/asyncio/_parsers/resp3.py",)


def test_roots_match_whole_segments_from_the_top_and_never_the_file_name() -> None:
    groups = [["redis", "redis/asyncio"]]
    assert mirror_paths("redisx/client.py", groups) == ()
    assert mirror_paths("lib/redis/client.py", groups) == ()
    assert mirror_paths("redis", groups) == ()
    assert mirror_paths("src/a.ts", []) == ()


def test_every_group_holding_a_path_gives_its_twins_once() -> None:
    groups = [["a/", "b"], ["a", "c"], ["b", "a"]]
    assert mirror_paths("a/x.ts", groups) == ("b/x.ts", "c/x.ts")


# --- bulk commits and history not read --------------------------------------------------


def test_a_commit_over_the_file_limit_is_bulk() -> None:
    files = tuple(f"f{i}.py" for i in range(31))
    assert is_bulk(commit("c1", files=files), 30)
    assert not is_bulk(commit("c1", files=files[:30]), 30)


def test_history_is_not_read_when_shallow_empty_or_renamed_at_its_oldest_commit() -> None:
    born = history("c1", "c3")
    assert history_was_read(born, shallow=False)
    assert not history_was_read(born, shallow=True)
    assert not history_was_read((), shallow=False)
    moved = (commit("c3"), commit("c2", renames=(("old.py", "a.py"),)))
    assert not history_was_read(moved, shallow=False)
    # a rename of another file in its oldest commit does not cut this one's history
    other = (commit("c3"), commit("c2", files=("a.py", "b.py"), renames=(("x.py", "b.py"),)))
    assert history_was_read(other, shallow=False)


# --- co-change --------------------------------------------------------------------------


def test_cochange_files_are_the_own_file_then_files_two_commits_touched() -> None:
    hist = (
        commit("c4", files=("a.py", "b.py", "c.py")),
        commit("c3", files=("a.py", "c.py")),
        commit("c2", files=("a.py", "b.py", "c.py", "d.py")),
    )
    assert cochange_files("a.py", hist, min_shared=2, bulk_files=30) == ("a.py", "c.py", "b.py")
    assert cochange_files("a.py", hist, min_shared=1, bulk_files=30)[-1] == "d.py"


def test_cochange_files_leave_bulk_commits_out() -> None:
    bulk = tuple(f"f{i}.py" for i in range(40))
    hist = (commit("c3", files=("a.py", "b.py")), commit("c2", files=("a.py", "b.py", *bulk)))
    assert cochange_files("a.py", hist, min_shared=2, bulk_files=30) == ()
    assert cochange_files("a.py", hist, min_shared=1, bulk_files=30) == ("a.py", "b.py")


def test_cochange_files_follow_older_names_to_the_current_ones() -> None:
    hist = (
        commit("c4", path="a.py", files=("a.py", "new_b.py"), renames=(("b.py", "new_b.py"),)),
        commit("c3", path="old_a.py", files=("old_a.py", "b.py")),
        commit("c2", path="old_a.py", files=("old_a.py", "b.py")),
    )
    assert cochange_files("a.py", hist, min_shared=2, bulk_files=30) == ("a.py", "new_b.py")


def test_shared_commits_are_the_non_bulk_commits_of_both_histories() -> None:
    bulk = tuple(f"f{i}.py" for i in range(40))
    mine = (commit("c4"), commit("c3", files=("a.py", *bulk)), commit("c2"), commit("c1"))
    theirs = (commit("c4", "b.py"), commit("c3", "b.py"), commit("c1", "b.py"))
    assert shared_commits(mine, theirs, 30) == ("c4", "c1")


# --- families and holes -----------------------------------------------------------------


def test_linked_units_make_one_family_and_unlinked_ones_none() -> None:
    a, b, c, lone = ref("a.py"), ref("b.py"), ref("c.py"), ref("z.py")
    members = [member(u, history("c1", "c3")) for u in (a, b, c, lone)]
    links = [Link(a, b, LinkBasis.MIRROR), Link(b, c, LinkBasis.COCHANGE, ("c1", "c3"))]
    (family,) = build(members, links, [("f-1", a, lone), ("f-2", lone, ref("q.py"))])
    assert [m.unit for m in family.members] == [a, b, c]
    assert family.finding_ids == ("f-1",)
    assert family.by(LinkBasis.MIRROR) == (0, 1)
    assert family.by(LinkBasis.COCHANGE) == (1, 2)
    assert family.family_id.startswith("y-") and len(family.family_id) == 18


def test_a_pair_linked_from_both_sides_keeps_one_link_a_basis() -> None:
    a, b = ref("a.py"), ref("b.py")
    members = [member(u, history("c1", "c3")) for u in (a, b)]
    links = [
        Link(a, b, LinkBasis.COCHANGE, ("c3", "c1")),
        Link(b, a, LinkBasis.COCHANGE, ("c3", "c1")),
        Link(b, a, LinkBasis.MIRROR),
        Link(a, b, LinkBasis.MIRROR),
    ]
    (family,) = build(members, links)
    assert family.links == (links[0], links[2])


def test_commits_together_are_kept_and_a_member_missing_one_is_a_hole() -> None:
    a, b, c = ref("a.py"), ref("b.py"), ref("c.py")
    members = [
        member(a, history("c1", "c2", "c4")),
        member(b, history("c1", "c2", "c4", path="b.py")),
        member(c, history("c1", "c2", path="c.py")),  # c4 reached a and b, not c
    ]
    links = [Link(a, b, LinkBasis.MIRROR), Link(a, c, LinkBasis.MIRROR)]
    (family,) = build(members, links)
    assert [(k.sha, k.changed, k.missed, k.branch) for k in family.commits] == [
        ("c4", (0, 1), (2,), False),
        ("c2", (0, 1, 2), (), False),
        ("c1", (0, 1, 2), (), False),
    ]
    assert [h.sha for h in family.holes] == ["c4"]


def test_a_member_born_after_a_commit_is_not_a_hole_of_it() -> None:
    a, b = ref("a.py"), ref("b.py")
    members = [member(a, history("c1", "c2")), member(b, history("c3", path="b.py"))]
    (family,) = build(members, [Link(a, b, LinkBasis.MIRROR)])
    # c1 and c2 changed a before b existed; c3 made b and did not touch a, which existed
    assert [(k.sha, k.missed) for k in family.commits] == [("c3", (0,))]


def test_a_branch_commit_to_one_member_is_a_hole_marked_as_the_branchs() -> None:
    a, b = ref("a.py"), ref("b.py")
    members = [
        member(a, history("c1", "s"), in_diff=True),
        member(b, history("c1", path="b.py")),
    ]
    (family,) = build(members, [Link(a, b, LinkBasis.MIRROR)])
    (hole,) = family.holes
    assert (hole.sha, hole.changed, hole.missed, hole.branch) == ("s", (0,), (1,), True)


def test_bulk_commits_make_no_hole_and_count_for_nothing() -> None:
    a, b = ref("a.py"), ref("b.py")
    bulk = commit("c3", files=tuple(f"f{i}.py" for i in range(40)))
    members = [member(a, (bulk, *history("c1"))), member(b, history("c1", path="b.py"))]
    (family,) = build(members, [Link(a, b, LinkBasis.MIRROR)])
    assert [k.sha for k in family.commits] == ["c1"]
    assert family.holes == ()


def test_a_member_with_no_history_misses_nothing_and_is_not_read() -> None:
    a, b = ref("a.py"), ref("b.py")
    members = [member(a, history("c1", "c2")), member(b, ())]
    (family,) = build(members, [Link(a, b, LinkBasis.MIRROR)])
    assert family.holes == ()
    assert not family.history_read
    assert family.to_dict()["history_read"] is False


def test_a_unit_read_at_the_head_and_the_base_is_one_member_the_first_given() -> None:
    a_head, a_base, b = ref("a.py", start=10), ref("a.py", start=3), ref("b.py")
    members = [
        member(a_head, history("c1", "s"), in_diff=True),
        member(b, history("c1", path="b.py")),
        member(a_base, history("c1")),
    ]
    links = [Link(a_head, b, LinkBasis.MIRROR), Link(b, a_base, LinkBasis.MIRROR)]
    (family,) = build(members, links)
    assert [m.unit for m in family.members] == [a_head, b]


def test_a_link_to_a_unit_with_no_member_is_refused() -> None:
    a = ref("a.py")
    with pytest.raises(ValueError, match="no member"):
        build([member(a, ())], [Link(a, ref("b.py"), LinkBasis.MIRROR)])


def test_ancestry_is_asked_once_a_pair_of_commits() -> None:
    asked: list[tuple[str, str]] = []

    def counting(x: str, y: str) -> bool:
        asked.append((x, y))
        return ancestor(x, y)

    a, b, c = ref("a.py"), ref("b.py"), ref("c.py")
    members = [
        member(a, history("c1", "c3")),
        member(b, history("c1", path="b.py")),
        member(c, history("c1", path="c.py")),
    ]
    links = [Link(a, b, LinkBasis.MIRROR), Link(a, c, LinkBasis.MIRROR)]
    families(members, links, [], base=BASE, is_ancestor=counting, bulk_files=30)
    assert len(asked) == len(set(asked))


def test_the_json_names_members_by_position_with_their_flags() -> None:
    a, b = ref("a.py"), ref("b.py")
    members = [
        member(a, history("c1", "c4"), in_diff=True),
        FamilyMember(b, "m", False, history("c1", path="b.py"), True, Dependency.ALLOWED),
    ]
    (family,) = build(members, [Link(a, b, LinkBasis.COCHANGE, ("c1",))], [("f-1", a, b)])
    d = family.to_dict()
    assert d["family_id"] == family.family_id
    assert d["proposed_by"] == "path or history, not judged"
    assert d["finding_ids"] == ["f-1"]
    assert d["members"] == [
        {
            **a.to_dict(),
            "module": "m",
            "in_diff": True,
            "mirrored": False,
            "co_changed": True,
            "history_read": True,
            "importable": None,
        },
        {
            **b.to_dict(),
            "module": "m",
            "in_diff": False,
            "mirrored": False,
            "co_changed": True,
            "history_read": True,
            "importable": "allowed",
        },
    ]
    day1, day4 = "2026-01-01T00:00:00+00:00", "2026-01-04T00:00:00+00:00"
    assert d["links"] == [{"unit": 0, "member": 1, "basis": "cochange", "commits": ["c1"]}]
    assert d["commits"] == [
        {"sha": "c4", "date": day4, "changed": [0], "missed": [1], "branch": False},
        {"sha": "c1", "date": day1, "changed": [0, 1], "missed": [], "branch": False},
    ]
    assert d["holes"] == 1


def test_the_family_id_is_the_same_whatever_the_members_order_or_lines() -> None:
    a, b = ref("a.py"), ref("b.py")
    one = build([member(a, ()), member(b, ())], [Link(a, b, LinkBasis.MIRROR)])
    moved = ref("a.py", start=40)
    two = build([member(b, ()), member(moved, ())], [Link(b, moved, LinkBasis.MIRROR)])
    assert one[0].family_id == two[0].family_id
