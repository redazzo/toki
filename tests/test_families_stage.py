"""The families stage (`stages/families.py`, ADR-0025) on fakes: mirrored twins read at the
base, co-change from line histories, bulk commits, the candidate cap, a shallow clone, the
budget, and importability."""

from collections.abc import Callable, Sequence

from fakes import FakeParser, FakeRepo

from toki.model import (
    Confidence,
    Config,
    Delivery,
    Dependency,
    FamilyFacts,
    Finding,
    Level,
    LineCommit,
    LineRange,
    LinkBasis,
    ModuleMap,
    RangeSource,
    Scope,
    Scores,
    UnitRef,
    Verdict,
)
from toki.stages.families import family_facts

LINE = ["c1", "c2", "c3", "c4", "c5", "s"]  # oldest first; "s" is the snapshot after base "c5"
BASE, HEAD = "c5", "s"
PARENTS = {sha: (LINE[i - 1],) if i else () for i, sha in enumerate(LINE)}
MAP = ModuleMap.fallback(("src",))


def source(*functions: tuple[str, int]) -> str:
    """Toy TypeScript: each `(name, statements)` a function of that many one-line statements."""
    return "".join(f"function {name}() {{\n" + "  x();\n" * n + "}\n" for name, n in functions)


def ref(file: str, symbol: str, start: int, statements: int) -> UnitRef:
    return UnitRef(file, symbol, LineRange(start, start + statements + 1), Level.FUNCTION)


def commit(sha: str, path: str, files: int = 1) -> LineCommit:
    names = (path, *(f"other/{i}.ts" for i in range(files - 1)))
    return LineCommit(
        sha, f"2026-01-0{LINE.index(sha) + 1}T00:00:00+00:00", PARENTS[sha], path, names
    )


def hist(path: str, *shas: str, bulk: Sequence[str] = ()) -> tuple[LineCommit, ...]:
    """A line history newest first, from shas given oldest first; `bulk` ones touch 31 files."""
    return tuple(commit(s, path, 31 if s in bulk else 1) for s in reversed(shas))


def finding(
    fid: str, new: UnitRef, match: UnitRef, verdict: Verdict = Verdict.EXTRACT_SHARED
) -> Finding:
    return Finding(
        fid,
        new,
        match,
        (),
        RangeSource.JUDGE,
        Scores(0.9),
        verdict,
        Confidence.HIGH,
        "",
        "",
        Scope.SAME_MODULE,
        False,
        Delivery.LOG,
        "t",
    )


def config(**values: object) -> Config:
    return Config(version="t", **values)  # type: ignore[arg-type]


# One file with four functions, each five statements long (seven lines): a one-file family.
FAMILY_FILE = "src/p.ts"
FAMILY_SRC = source(("v1", 5), ("v2", 5), ("alb", 5), ("other", 5))
V1, V2, ALB, OTHER = (
    ref(FAMILY_FILE, s, 1 + 7 * i, 5) for i, s in enumerate(["v1", "v2", "alb", "other"])
)
MATCH = ref("src/q.ts", "z", 1, 5)
TREE = {FAMILY_FILE: FAMILY_SRC, "src/q.ts": source(("z", 5))}


def key(rev: str, unit: UnitRef) -> tuple[str, str, int, int]:
    return (rev, unit.file, unit.lines.start, unit.lines.end)


def run(
    repo: FakeRepo,
    findings: Sequence[Finding],
    cfg: Config | None = None,
    budget_left: Callable[[], bool] = lambda: True,
) -> FamilyFacts:
    parser, cfg = FakeParser(), cfg or config()
    return family_facts(findings, repo, parser, cfg, MAP, BASE, HEAD, budget_left=budget_left)


def test_a_mirrored_twin_under_the_statement_floor_is_a_member() -> None:
    """A3: the twin is parsed from the base, not taken from the index, so a two-statement
    twin is found; the two sit in different modules, so neither is known importable."""
    a, b = "src/a/x.ts", "src/b/x.ts"
    trees = {
        BASE: {a: source(("foo", 6)), b: source(("foo", 2)), "src/q.ts": source(("z", 5))},
        HEAD: {a: source(("foo", 7)), "src/q.ts": source(("z", 5))},
    }
    new = ref(a, "foo", 1, 7)
    facts = run(
        FakeRepo(trees), [finding("f-1", new, MATCH)], config(mirror_roots=(("src/a", "src/b"),))
    )
    assert facts.not_read == ()
    (family,) = facts.families
    assert [m.unit for m in family.members] == [new, ref(b, "foo", 1, 2)]
    assert [m.in_diff for m in family.members] == [True, False]
    assert family.by(LinkBasis.MIRROR) == (0, 1)
    assert family.finding_ids == ("f-1",)
    assert [m.importable for m in family.members] == [Dependency.UNKNOWN] * 2


def test_a_one_file_family_by_co_change_with_its_hole() -> None:
    """A4: v2 shares two commits with v1 and is a member; alb shares one and is not. c3
    changed v2 and not v1, which existed then: a hole naming v1."""
    histories = {
        key(HEAD, V1): hist(FAMILY_FILE, "c2", "c4"),
        key(BASE, V2): hist(FAMILY_FILE, "c2", "c3", "c4"),
        key(BASE, ALB): hist(FAMILY_FILE, "c4"),
        key(BASE, OTHER): hist(FAMILY_FILE, "c1"),
    }
    repo = FakeRepo({BASE: TREE, HEAD: TREE}, parents=PARENTS, histories=histories)
    (family,) = run(repo, [finding("f-1", V1, MATCH)]).families
    assert [m.unit.symbol for m in family.members] == ["v1", "v2"]
    (link,) = family.links
    assert (link.basis, link.commits) == (LinkBasis.COCHANGE, ("c4", "c2"))
    (hole,) = family.holes
    assert (hole.sha, hole.changed, hole.missed, hole.branch) == ("c3", (1,), (0,), False)
    assert [m.importable for m in family.members] == [Dependency.ALLOWED] * 2  # one module


def test_a_bulk_commit_does_not_count_as_shared() -> None:
    """A4: c4 touched 31 files, so v1 and v2 share only c2, under the two it takes."""
    histories = {
        key(HEAD, V1): hist(FAMILY_FILE, "c2", "c3", "c4", bulk=["c4"]),
        key(BASE, V2): hist(FAMILY_FILE, "c2", "c4", bulk=["c4"]),
    }
    repo = FakeRepo({BASE: TREE, HEAD: TREE}, parents=PARENTS, histories=histories)
    assert run(repo, [finding("f-1", V1, MATCH)]).families == ()
    histories[key(BASE, V2)] = hist(FAMILY_FILE, "c2", "c3", "c4", bulk=["c4"])  # c3 shared too
    repo = FakeRepo({BASE: TREE, HEAD: TREE}, parents=PARENTS, histories=histories)
    assert len(run(repo, [finding("f-1", V1, MATCH)]).families) == 1


def test_candidates_are_capped_nearest_first_in_the_units_own_file() -> None:
    names = [f"g{i}" for i in range(9)]
    tree = {FAMILY_FILE: source(*((n, 5) for n in names)), "src/q.ts": source(("z", 5))}
    units = [ref(FAMILY_FILE, n, 1 + 7 * i, 5) for i, n in enumerate(names)]
    seed = units[4]
    repo = FakeRepo(
        {BASE: tree, HEAD: tree}, histories={key(HEAD, seed): hist(FAMILY_FILE, "c2", "c4")}
    )
    run(repo, [finding("f-1", seed, MATCH)], config(cochange_max_candidates=3))
    read = [c for c in repo.history_calls if c[0] == BASE and c[1] == FAMILY_FILE]
    assert read == [key(BASE, u) for u in (units[3], units[5], units[2])]


def test_a_shallow_clone_reads_no_history_and_never_says_no_hole() -> None:
    """A5: in a shallow clone every member's history is marked not read."""
    histories = {
        key(HEAD, V1): hist(FAMILY_FILE, "c4", "c5"),
        key(BASE, V2): hist(FAMILY_FILE, "c4", "c5"),
    }
    repo = FakeRepo({BASE: TREE, HEAD: TREE}, parents=PARENTS, histories=histories, shallow=True)
    (family,) = run(repo, [finding("f-1", V1, MATCH)]).families
    assert [m.history_read for m in family.members] == [False, False]
    assert not family.history_read


def test_not_similar_findings_are_not_read() -> None:
    repo = FakeRepo({BASE: TREE, HEAD: TREE})
    facts = run(repo, [finding("f-1", V1, MATCH, Verdict.NOT_SIMILAR)])
    assert facts.families == () and repo.history_calls == []


def test_a_spent_budget_leaves_the_lowest_ranked_findings_unread() -> None:
    """N2: the finding being read when the budget runs out loses what was read for it."""
    histories = {
        key(HEAD, V1): hist(FAMILY_FILE, "c2", "c4"),
        key(BASE, V2): hist(FAMILY_FILE, "c2", "c4"),
    }
    repo = FakeRepo({BASE: TREE, HEAD: TREE}, parents=PARENTS, histories=histories)
    findings = [finding("f-1", V1, MATCH), finding("f-2", ALB, OTHER)]
    calls = iter(range(100))
    facts = run(repo, findings, budget_left=lambda: next(calls) < 5)  # f-1 reads five histories
    assert facts.not_read == ("f-2",)
    (family,) = facts.families
    assert [m.unit.symbol for m in family.members] == ["v1", "v2"]
    assert run(repo, findings, budget_left=lambda: False).not_read == ("f-1", "f-2")
