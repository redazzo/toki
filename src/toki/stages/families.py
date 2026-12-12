"""The families stage (ADR-0025; the build plan for stages 4 and 5 in
`docs/backlog/abstractions-design.md`): facts about the families of copies that a check's
shown findings belong to, proposed by path or history and judged by no model.

It runs after stage 8 (`merge_emit`) on the units of both sides of each shown finding
(`is_shown`), in shown order: the new unit's lines at `head`, the match's at `base`. For each
such unit it proposes members two ways:

- **Mirrored twins.** Each path `mirror_paths` gives under `Config.mirror_roots` is read at
  the base through `Repo` and parsed through `Parser`, and the unit of the same symbol and
  level is its twin, under the statement floor or not.
- **Co-change.** The unit's line history (`Repo.line_history`) names the files to look in
  (`cochange_files`: its own file first, then files two or more of its commits touched); the
  units of its level in them, at the base, are the candidates, the nearest first in its own
  file and in line order in the others, at most `Config.cochange_max_candidates`. A candidate
  whose own line history shares `Config.cochange_min_commits` non-bulk commits with the
  unit's is a member.

Every member but the findings' own units is read at the base. `model.families` joins them
into families with their commits and holes, and each member gets its importability
(`ModuleMap.importable`). The stage reads only through ports and calls no judge.
"""

from collections.abc import Callable, Sequence
from dataclasses import replace

from toki.model import (
    Config,
    Family,
    FamilyFacts,
    FamilyMember,
    Finding,
    LineCommit,
    LineRange,
    Link,
    LinkBasis,
    ModuleMap,
    Unit,
    UnitRef,
    cochange_files,
    families,
    history_was_read,
    is_shown,
    mirror_paths,
    place_of,
    shared_commits,
)
from toki.ports import Parser, Repo


def family_facts(
    findings: Sequence[Finding],
    repo: Repo,
    parser: Parser,
    config: Config,
    module_map: ModuleMap,
    base: str,
    head: str,
    *,
    budget_left: Callable[[], bool] = lambda: True,
) -> FamilyFacts:
    """The families of `findings`' shown ones, from `base` (the commit the check compares
    with) and `head` (the commit, or snapshot, that holds the new units' lines).

    `budget_left` is asked before each line history is read; once it says no, the finding
    being read loses what was read for it, and it and every later one are `not_read`, so the
    lowest-ranked findings lose their families first (N2). A failure of a port (`AdapterError`)
    is raised for the caller to fail open on.
    """
    shown = [f for f in findings if is_shown(f.verdict)]
    if not shown:
        return FamilyFacts()
    reader = _Reader(repo, parser, config, base, budget_left)
    seeds: list[FamilyMember] = []
    others: list[FamilyMember] = []
    links: list[Link] = []
    read: set[tuple[str, str, str]] = set()
    not_read: tuple[str, ...] = ()
    for n, finding in enumerate(shown):
        kept = (len(seeds), len(others), len(links))
        try:
            for unit, rev, in_diff in (
                (finding.new_unit, head, True),
                (finding.match_unit, base, False),
            ):
                if place_of(unit) in read:
                    continue
                read.add(place_of(unit))
                found = reader.proposals(unit, rev)
                seeds.append(reader.member(unit, rev, in_diff, module_map))
                for link in found:
                    links.append(link)
                    others.append(reader.member(link.member, base, False, module_map))
        except _OutOfBudgetError:
            del seeds[kept[0] :], others[kept[1] :], links[kept[2] :]
            not_read = tuple(f.finding_id for f in shown[n:])
            break
    found_families = families(
        [*seeds, *others],
        links,
        [(f.finding_id, f.new_unit, f.match_unit) for f in shown],
        base=base,
        is_ancestor=repo.is_ancestor,
        bulk_files=config.cochange_bulk_files,
    )
    return FamilyFacts(tuple(_importable(f, module_map) for f in found_families), not_read)


class _OutOfBudgetError(Exception):
    """`budget_left` said no before a line history was read."""


class _Reader:
    """The stage's reads, each made once: line histories by revision and range, and the
    base's units by file."""

    def __init__(
        self,
        repo: Repo,
        parser: Parser,
        config: Config,
        base: str,
        budget_left: Callable[[], bool],
    ) -> None:
        self.repo, self.parser, self.config, self.base = repo, parser, config, base
        self.budget_left = budget_left
        self.shallow = repo.is_shallow()
        self._base_files: frozenset[str] | None = None
        self._units: dict[str, tuple[Unit, ...]] = {}
        self._histories: dict[tuple[str, str, int, int], tuple[LineCommit, ...]] = {}

    def history(self, rev: str, unit: UnitRef) -> tuple[LineCommit, ...]:
        key = (rev, unit.file, unit.lines.start, unit.lines.end)
        if key not in self._histories:
            if not self.budget_left():
                raise _OutOfBudgetError
            self._histories[key] = tuple(self.repo.line_history(*key))
        return self._histories[key]

    def member(self, unit: UnitRef, rev: str, in_diff: bool, module_map: ModuleMap) -> FamilyMember:
        history = self.history(rev, unit)
        read = history_was_read(history, self.shallow)
        return FamilyMember(unit, module_map.module_of(unit.file), in_diff, history, read)

    def proposals(self, unit: UnitRef, rev: str) -> list[Link]:
        """The links from `unit`, read at `rev`: its mirrored twins, then its co-changing
        candidates. Every member's history is read here, so `member` finds it cached."""
        links = []
        for twin in self.twins(unit):
            self.history(self.base, twin.ref)
            links.append(Link(unit, twin.ref, LinkBasis.MIRROR))
        history = self.history(rev, unit)
        for candidate in self.candidates(unit, history):
            theirs = self.history(self.base, candidate.ref)
            shared = shared_commits(history, theirs, self.config.cochange_bulk_files)
            if len(shared) >= self.config.cochange_min_commits:
                links.append(Link(unit, candidate.ref, LinkBasis.COCHANGE, shared))
        return links

    def twins(self, unit: UnitRef) -> list[Unit]:
        """The unit of `unit`'s symbol and level at each path that mirrors its file, at the
        base, in `mirror_paths`' order."""
        out = []
        for path in mirror_paths(unit.file, self.config.mirror_roots):
            key = (unit.symbol, unit.level)
            twin = next((u for u in self.units_at_base(path) if (u.symbol, u.level) == key), None)
            if twin is not None:
                out.append(twin)
        return out

    def candidates(self, unit: UnitRef, history: Sequence[LineCommit]) -> list[Unit]:
        """The co-change candidates of `unit`: the base's units of its level in the files
        `cochange_files` names, less the unit itself and the functions or blocks nested in
        it or around it; in its own file the nearest first, in the others in line order; at
        most `cochange_max_candidates`."""
        files = cochange_files(
            unit.file,
            history,
            min_shared=self.config.cochange_min_commits,
            bulk_files=self.config.cochange_bulk_files,
        )
        out: list[Unit] = []
        for path in files:
            found = [
                u
                for u in self.units_at_base(path)
                if u.level is unit.level
                and not (path == unit.file and _nested(u.symbol, unit.symbol))
            ]
            if path == unit.file:
                found.sort(key=lambda u: (_gap(u.lines, unit.lines), u.lines.start))
            out += found
        return out[: self.config.cochange_max_candidates]

    def units_at_base(self, path: str) -> tuple[Unit, ...]:
        """The units of `path` at the base that `Config.dropped` keeps, in the parser's order
        (functions by line, then blocks); none when the base has no such file or no parser
        reads it."""
        if path not in self._units:
            if self._base_files is None:
                self._base_files = frozenset(self.repo.files_at(self.base))
            units: tuple[Unit, ...] = ()
            if path in self._base_files and self.parser.supports(path):
                parsed = self.parser.parse(path, self.repo.read_file(self.base, path))
                units = tuple(u for u in parsed if not self.config.dropped(u))
            self._units[path] = units
        return self._units[path]


def _nested(symbol: str, other: str) -> bool:
    """Whether two symbols of one file name one unit or one inside the other (`f`, `f.g`)."""
    return symbol == other or symbol.startswith(other + ".") or other.startswith(symbol + ".")


def _gap(a: LineRange, b: LineRange) -> int:
    """The lines between two ranges; 0 when they touch or overlap."""
    return max(0, a.start - b.end, b.start - a.end)


def _importable(family: Family, module_map: ModuleMap) -> Family:
    """`family` with each member's `importable`: whether every other member's module may
    depend on its module (`ModuleMap.importable`)."""
    modules = [m.module for m in family.members]
    members = tuple(
        replace(m, importable=module_map.importable(m.module, modules[:i] + modules[i + 1 :]))
        for i, m in enumerate(family.members)
    )
    return replace(family, members=members)
