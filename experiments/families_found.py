"""Stage 4 of the abstractions design (`experiments/logs/2026-12-13-abstractions-families.md`):
does the families stage, by mirrored paths (arm M), by co-change (arm C) or by both (arm MC),
find the families of copies that were named before it, and call few sibling groups families?
No model, no embedder, no judge call; it builds nothing and writes nothing in the clones.

    uv run python -m experiments.families_found pin CONFIG SETS_OUT
    uv run python -m experiments.families_found run SETS CONFIG OUT_DIR

`pin` freezes the sets before any run, from the trial repeat's archive
(`logs/runs/2026-12-12-judge-prompt-p6-trial-repeat/repeat.tar.gz`), which it reads in place:

- *Known*: stage 3's four families (`company_size.FAMILIES`, the same sweep groups in the
  repeat's sweeps), with stage 3's membership (`company_size.in_family`).
- *Named*: the families the repeat's reviewers named (`NAMED`), each from the sweep group or
  check finding whose evidence names it, with its copies: the units the reviewers named, and
  the units nested in them.
- *Siblings*: the units the repeat's reviewers called siblings (`SIBLINGS`).
- *Hand read*: every unit of the repeat's shown check findings that is at its project's swept
  commit, shuffled with the seed; the first 8 a project are drawn (a shortfall made up
  from redis-py), the next 8 kept for the extra draw.

A family's *listed member* is its source's first member by file, start line and symbol (stage
3's rule), read at the swept commit by file, symbol and level. Every unit is so read; one that
is not there, or not once, is reported as not at the swept commit.

`run` calls the built stage, `toki.stages.families.family_facts`, from each listed unit, as
the one shown finding of a check whose base and head are the swept commit, through the real
`GitRepo` and `MultiParser`, once per arm (CONFIG's `arms` set on each project's config). It
writes every family it proposes (`families.json`), the entry's counts (`metrics.json`), and
the hand read's groups, pooled over the arms M, C and MC, duplicates merged, shuffled, without
their arm (`hand-read-groups.md`), with the arm map apart (`hand-read-arms.json`).
"""

import argparse
import functools
import gzip
import json
import random
import tarfile
import time
import tomllib
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from experiments.company_size import FAMILIES as STAGE3_FAMILIES
from experiments.company_size import LIT_FILES, RECORDERS, Ref, in_family, ref
from toki.adapters.files import load_shipped_config, shipped_config_versions, write_json
from toki.adapters.git_repo import GitRepo
from toki.adapters.multi_parser import MultiParser
from toki.model import (
    Confidence,
    Config,
    Delivery,
    Finding,
    Level,
    LineRange,
    ModuleMap,
    RangeSource,
    Scope,
    Scores,
    Unit,
    UnitRef,
    Verdict,
)
from toki.model.config import resolve_config
from toki.stages.families import family_facts

REPO_ROOT = Path(__file__).resolve().parent.parent
ARCHIVE = REPO_ROOT / "experiments/logs/runs/2026-12-12-judge-prompt-p6-trial-repeat/repeat.tar.gz"
PROJECTS = ("toki", "hono", "query", "redis-py")  # the repeat archive's names
STAGE3_PROJECT = {"query": "tanstack-query"}  # company_size's name, where it differs
DECIDING_ARMS = ("M", "C", "MC")
HAND_READ_UNITS = 8  # a project, and 8 more a project for the extra draw (B5)
HAND_READ_MIN_GROUPS = 12

type Doc = dict[str, Any]
type Place = tuple[str, str, str]


@dataclass(frozen=True, slots=True)
class Named:
    """A named family: its project, the group or finding its evidence names (`source`, an
    id's start), its copies as `(file, symbol)` roots, how the reviewers named it, and, for a
    late commit, the hole it marks: the commit (a sha's start) and the copies it missed."""

    name: str
    project: str
    source: str
    copies: tuple[tuple[str, str], ...]
    named_by: str
    hole: tuple[str, tuple[tuple[str, str], ...]] | None = None


H = "adapters/aws-lambda/src/handler.ts"
JWT, JWK = "src/middleware/jwt/jwt.ts", "src/middleware/jwk/jwk.ts"
TS = "src/middleware/trailing-slash/index.ts"
RQ, PQ = "packages/react-query/src/", "packages/preact-query/src/"
RD, PD = "packages/react-query-devtools/src/", "packages/preact-query-devtools/src/"
QD = "packages/query-devtools/src/"

# The named set (B5): the families the trial repeat's reviewers named in
# `repeat/s3/review/verdicts-*.md`, the known four left out. Sources are the rows whose
# evidence names the family; copies are the units those rows name.
NAMED: tuple[Named, ...] = (
    Named(
        "hono getHeaders V1, V2 and ALB",
        "hono",
        "g-near_copies-da6364fd0c940270",  # hono-tg025 (and tg024, t001-t005, d002)
        (
            (H, "EventV1Processor.getHeaders"),
            (H, "EventV2Processor.getHeaders"),
            (H, "ALBProcessor.getHeaders"),
        ),
        "late commit: 38f756dd sanitised V1 and ALB, not V2; 8b7f9e97 fixed V2 later",
        ("38f756dd", ((H, "EventV2Processor.getHeaders"),)),
    ),
    Named(
        "hono BOM fix's createResult copies",
        "hono",
        "f-a3f04d6753381ce7",  # hono-t006 (and t007-t010)
        (
            (H, "EventProcessor.createResult"),
            ("adapters/lambda-edge/src/handler.ts", "createResult"),
        ),
        "lockstep: 64d4cd22 made the BOM fix in all four copies (two left at the swept commit)",
    ),
    Named(
        "hono jwt and jwk",
        "hono",
        "g-copies-76b0a841318de596",  # hono-tg004 (and tg002, tg009, tg026)
        ((JWT, "jwt.jwt"), (JWK, "jwk.jwk")),
        "lockstep: 5463db27 (bearer check) and 30277aee (realm) changed both",
    ),
    Named(
        "hono trailing-slash",
        "hono",
        "g-near_copies-0ead6259b644a613",  # hono-tg008
        (
            (TS, "trimTrailingSlash.trimTrailingSlash"),
            (TS, "appendTrailingSlash.appendTrailingSlash"),
        ),
        "lockstep: 02377efd (HEAD) and 034223f1 (alwaysRedirect) changed both",
    ),
    Named(
        "hono client array loop",
        "hono",
        "g-copies-28b7592df5d004ed",  # hono-tg001
        (
            ("src/client/client.ts", "ClientRequestImpl.fetch.if@6"),
            ("src/client/utils.ts", "buildSearchParams.if@3"),
        ),
        "late commit: the same bug fixed in client.ts by 2059584f, then in utils.ts by c4a44071",
        ("2059584f", (("src/client/utils.ts", "buildSearchParams.if@3"),)),
    ),
    Named(
        "TanStack react and preact useBaseQuery",
        "query",
        "f-f3d3c9fbfff8598d",  # query-d007 (and d006, t013-t023)
        ((RQ + "useBaseQuery.ts", "useBaseQuery"), (PQ + "useBaseQuery.ts", "useBaseQuery")),
        "late commit: ed20b6d75 changed react; preact got the change only in 2ce51902",
        ("ed20b6d7", ((PQ + "useBaseQuery.ts", "useBaseQuery"),)),
    ),
    Named(
        "TanStack react and preact devtools",
        "query",
        "f-86f10d1725bfc03e",  # query-t002 (and d002, t004, t008)
        (
            (RD + "ReactQueryDevtools.tsx", "ReactQueryDevtools"),
            (RD + "ReactQueryDevtoolsPanel.tsx", "ReactQueryDevtoolsPanel"),
            (PD + "PreactQueryDevtools.tsx", "PreactQueryDevtools"),
            (PD + "PreactQueryDevtoolsPanel.tsx", "PreactQueryDevtoolsPanel"),
        ),
        "late commit: 0992a929 gave both React components the lazy useState the Preact ones had",
        (
            "0992a929",
            (
                (PD + "PreactQueryDevtools.tsx", "PreactQueryDevtools"),
                (PD + "PreactQueryDevtoolsPanel.tsx", "PreactQueryDevtoolsPanel"),
            ),
        ),
    ),
    Named(
        "TanStack HydrationBoundary, suspense and useMutationState",
        "query",
        "g-copies-72cd0970047064a4",  # query-dg003 (and dg004, dg005, dg016, t010, tg005)
        (
            (RQ + "HydrationBoundary.tsx", "HydrationBoundary"),
            (PQ + "HydrationBoundary.tsx", "HydrationBoundary"),
            (RQ + "suspense.ts", "ensureSuspenseTimers"),
            (PQ + "suspense.ts", "ensureSuspenseTimers"),
            (RQ + "useMutationState.ts", "createSnapshotFactory"),
            (PQ + "useMutationState.ts", "createSnapshotFactory"),
        ),
        "lockstep: a1119e5a3, 1f8d134ea and c7a77c623 changed react and preact together",
    ),
    Named(
        "TanStack query-devtools panels",
        "query",
        "g-near_copies-ea4eb9e71a1008af",  # query-tg049
        (
            (QD + "TanstackQueryDevtools.tsx", "TanstackQueryDevtools.mount"),
            (QD + "TanstackQueryDevtoolsPanel.tsx", "TanstackQueryDevtoolsPanel.mount"),
        ),
        "lockstep: 7b19d49e6, 0e9d5b565 and fd62c9583 each put a feature into both",
    ),
    Named(
        "redis-py sync and async cluster",
        "redis-py",
        "g-copies-6dd60368cc0e0790",  # redis-py-tg026 (and dg003)
        (
            ("redis/cluster.py", "NodesManager.initialize.if@48"),
            ("redis/asyncio/cluster.py", "NodesManager.initialize.if@42"),
        ),
        "lockstep: 547efc33, 8a8cb8a5 and f9a7a35b changed the error classification in both",
    ),
    Named(
        "redis-py sync and async connection",
        "redis-py",
        "g-copies-4224fb0f127714fb",  # redis-py-dg001
        (
            (
                "redis/connection.py",
                "MaintNotificationsAbstractConnectionPool.update_connections_settings.if@4",
            ),
            (
                "redis/asyncio/connection.py",
                "AsyncMaintNotificationsAbstractConnectionPool._update_connections_settings_without_locking.if@3",
            ),
        ),
        "mirrored pair read as one rule (pure logic, the async module imports the sync one);"
        " no commit cited",
    ),
    Named(
        "redis-py sync and async client",
        "redis-py",
        "g-copies-ceb182dadc0ac003",  # redis-py-tg057
        (
            ("redis/client.py", "add_debug_log_for_operation_failure"),
            ("redis/asyncio/client.py", "add_debug_log_for_operation_failure"),
        ),
        "lockstep: 0ad786ed put the secret-redaction rule into both",
    ),
    Named(
        "redis-py sync and async multidb",
        "redis-py",
        "g-copies-6d27c47e0323387d",  # redis-py-tg025
        (
            ("redis/multidb/client.py", "MultiDBClient._perform_initial_health_check"),
            ("redis/asyncio/multidb/client.py", "MultiDBClient._perform_initial_health_check"),
        ),
        "lockstep: 24974fea renamed the policy rule in both",
    ),
    Named(
        "redis-py _parsers/commands.py get_keys",
        "redis-py",
        "g-copies-45013c3fdecce26c",  # redis-py-tg015 (and tg052)
        (
            ("redis/_parsers/commands.py", "CommandsParser.get_keys.if@11"),
            ("redis/_parsers/commands.py", "AsyncCommandsParser.get_keys.if@11"),
        ),
        "late commit: sync got subcommand key detection in 883fca71, async only in 2c2860dd",
        ("883fca71", (("redis/_parsers/commands.py", "AsyncCommandsParser.get_keys.if@11"),)),
    ),
    Named(
        "redis-py asyncio/sentinel.py master_for and slave_for",
        "redis-py",
        "g-copies-66e21213c0427984",  # redis-py-tg021
        (
            ("redis/asyncio/sentinel.py", "Sentinel.master_for"),
            ("redis/asyncio/sentinel.py", "Sentinel.slave_for"),
        ),
        "lockstep: 19b55c62, 012f7cf7 and 408806c8 each went to both",
    ),
    Named(
        "redis-py commands/metadata.py resolvers",
        "redis-py",
        "g-copies-228546e5d29f680e",  # redis-py-tg011
        (
            ("redis/commands/metadata.py", "BaseMetadataResolver.__init__"),
            ("redis/commands/metadata.py", "AsyncBaseMetadataResolver.__init__"),
        ),
        "lockstep: 081923b8, 5b3c8719 and d8da3826 changed both",
    ),
    Named(
        "redis-py cluster retry step",
        "redis-py",
        "g-copies-7551da2729e92e81",  # redis-py-tg029
        (
            ("redis/cluster.py", "RedisCluster._internal_execute_command.if@7"),
            ("redis/cluster.py", "PipelineStrategy.send_cluster_commands.if@4"),
        ),
        "lockstep: 42b3784b and 2669787b fixed the retry-outage rule in both",
    ),
    Named(
        "redis-py serializer pack",
        "redis-py",
        "g-copies-f0f47373efdf5228",  # redis-py-tg069 (and dg017)
        (
            ("redis/connection.py", "PythonRespSerializer.pack.if@4"),
            ("redis/asyncio/connection.py", "AbstractConnection._pack_command_python.if@4"),
        ),
        "drift seen in the code (an assert only the async copy has); no commit cited",
    ),
)

# The known set's files, where stage 3's membership (`in_family`) can hold a copy.
KNOWN_FILES = {
    "recorder": tuple(sorted(RECORDERS)),
    "lit-query": tuple(sorted(LIT_FILES)),
    "re-auth": ("redis/event.py",),
    "scan_iter": ("redis/commands/core.py",),
}
KNOWN_NAMED_BY = "the family entry (stage 3's positives), named before path or history was tried"

# The sibling set (B5): the units the repeat's read of `existing` called `noise (sibling)`
# (`verdicts-existing-ns1.md`: ex-040 to ex-060, ex-082 to ex-085), both sides of each such
# row, and the RESP2 and RESP3 parsers B5 names (`redis-py-tg009`, "sibling parsers").
SIBLINGS: tuple[tuple[str, str, str, str, str], ...] = (
    ("hono", "src/router/linear-router/router.ts", "LinearRouter.match", "function", "ex-040"),
    ("hono", "src/router/trie-router/node.ts", "Node.search", "function", "ex-040"),
    ("hono", "src/router/pattern-router/router.ts", "PatternRouter.match", "function", "ex-041"),
    ("hono", "src/router/pattern-router/router.ts", "PatternRouter.add", "function", "ex-056"),
    ("hono", "src/router/reg-exp-router/router.ts", "RegExpRouter.add", "function", "ex-056"),
    (
        "hono",
        "src/router/reg-exp-router/prepared-router.ts",
        "PreparedRegExpRouter.add",
        "function",
        "ex-057",
    ),
    ("query", "packages/solid-query/src/useBaseQuery.ts", "useBaseQuery", "function", "ex-082"),
    ("query", "packages/react-query/src/useBaseQuery.ts", "useBaseQuery", "function", "ex-082"),
    (
        "query",
        "packages/svelte-query/src/createBaseQuery.svelte.ts",
        "createBaseQuery",
        "function",
        "ex-083",
    ),
    (
        "redis-py",
        "redis/_parsers/resp2.py",
        "_AsyncRESP2Parser.read_response.if@2",
        "block",
        "redis-py-tg009",
    ),
    (
        "redis-py",
        "redis/_parsers/resp3.py",
        "_AsyncRESP3Parser.read_response.if@2",
        "block",
        "redis-py-tg009",
    ),
)


# --- the archive and the clones -------------------------------------------------------------


@functools.cache
def read_archive() -> Mapping[str, bytes]:
    with tarfile.open(ARCHIVE) as tar:
        return {
            m.name.removeprefix("repeat/"): f.read()
            for m in tar.getmembers()
            if m.isfile() and (f := tar.extractfile(m)) is not None
        }


def sweep_groups(project: str) -> dict[str, Doc]:
    """Every group the repeat's sweep of `project` listed with its members, by id."""
    doc = json.loads(read_archive()[f"s2/out/{project}/sweep.json"])
    groups: dict[str, Doc] = {}
    for value in doc.values():
        if isinstance(value, list):
            for g in value:
                if isinstance(g, dict) and "group_id" in g and "members" in g:
                    groups.setdefault(g["group_id"], g)
    return groups


def check_findings(project: str) -> dict[str, Doc]:
    """Every finding of the repeat's saved checks of `project`, by id, oldest check first."""
    files = read_archive()
    found: dict[str, Doc] = {}
    for name in sorted(files):
        parts = name.split("/")
        if parts[0] == "saved-runs" and parts[1] == project and parts[-1] == "findings.json":
            for f in json.loads(files[name])["findings"]:
                found.setdefault(f["finding_id"], {**f, "check": parts[2]})
    return found


def source_members(project: str, source: str) -> list[Ref]:
    """The members of the sweep group or check finding whose id starts with `source`."""
    pool = sweep_groups(project) if source.startswith("g-") else check_findings(project)
    hits = [i for i in pool if i.startswith(source)]
    if len(hits) != 1:
        raise ValueError(f"{len(hits)} ids in {project} start with {source}")
    doc = pool[hits[0]]
    if source.startswith("g-"):
        return [ref(m) for m in doc["members"]]
    return [ref(doc["new_unit"]), ref(doc["match_unit"])]


def first_member(members: Sequence[Ref]) -> Ref:
    """Stage 3's rule: the first member by file, start line and symbol."""
    return min(members, key=lambda r: (r.file, r.lines[0], r.symbol))


@dataclass(frozen=True, slots=True)
class Project:
    name: str
    clone: Path
    commit: str
    config: Doc  # the project's config table, before an arm is set on it


def projects(config: Path) -> tuple[dict[str, Doc], dict[str, Project], int]:
    doc = tomllib.loads(config.read_text(encoding="utf-8"))
    return (
        doc["arms"],
        {
            name: Project(name, Path(p["clone"]).expanduser(), p["commit"], p["config"])
            for name, p in doc["projects"].items()
        },
        doc["seed"],
    )


def arm_config(project: Project, arm: str, arms: Mapping[str, Doc]) -> Config:
    data = {**project.config, **arms[arm], "version": f"{project.config['version']}-{arm}"}
    shipped = {n: load_shipped_config(n) for n in shipped_config_versions()}
    return resolve_config(data, shipped)[0]


class Swept:
    """One clone's units at its swept commit, each file parsed once."""

    def __init__(self, project: Project) -> None:
        self.project = project
        self.repo = GitRepo(project.clone)
        self.parser = MultiParser()
        self.files = frozenset(self.repo.files_at(project.commit))
        self._units: dict[str, tuple[Unit, ...]] = {}

    def units(self, path: str) -> tuple[Unit, ...]:
        if path not in self._units:
            ok = path in self.files and self.parser.supports(path)
            source = self.repo.read_file(self.project.commit, path) if ok else ""
            self._units[path] = tuple(self.parser.parse(path, source)) if ok else ()
        return self._units[path]

    def find(self, file: str, symbol: str, level: str) -> UnitRef | None:
        """The one unit of that file, symbol and level at the swept commit, or None."""
        hits = [u for u in self.units(file) if u.symbol == symbol and u.level.value == level]
        return hits[0].ref if len(hits) == 1 else None


def unit_doc(u: UnitRef) -> Doc:
    return {**u.to_dict(), "place": f"{u.file}:{u.symbol}:{u.lines.start}-{u.lines.end}"}


def from_doc(d: Mapping[str, Any]) -> UnitRef:
    return UnitRef(d["file"], d["symbol"], LineRange(*d["lines"]), Level(d["level"]))


# --- pin ----------------------------------------------------------------------------------


def pin(config: Path) -> Doc:
    _, by_name, seed = projects(config)
    swept = {name: Swept(p) for name, p in by_name.items()}
    families: list[Doc] = []

    def listed(project: str, source: str) -> Doc:
        members = source_members(project, source)
        first = first_member(members)
        found = swept[project].find(first.file, first.symbol, first.level)
        return {
            "source": next(
                i for i in (sweep_groups(project) | check_findings(project)) if i.startswith(source)
            ),
            "source_members": [m.to_dict() for m in members],
            "listed": first.to_dict(),
            "listed_at_swept": None if found is None else unit_doc(found),
        }

    for name, (project3, gid) in STAGE3_FAMILIES.items():
        project = next(p for p in PROJECTS if STAGE3_PROJECT.get(p, p) == project3)
        families.append(
            {
                "set": "known",
                "name": name,
                "project": project,
                "membership": "stage 3's: experiments.company_size.in_family",
                "files": list(KNOWN_FILES[name]),
                "named_by": KNOWN_NAMED_BY,
                "hole": None,
                **listed(project, gid),
            }
        )
    for n in NAMED:
        families.append(
            {
                "set": "named",
                "name": n.name,
                "project": n.project,
                "copies": [list(c) for c in n.copies],
                "named_by": n.named_by,
                "hole": None
                if n.hole is None
                else {"commit": n.hole[0], "missed": [list(c) for c in n.hole[1]]},
                **listed(n.project, n.source),
            }
        )
    siblings = []
    for project, file, symbol, level, origin in SIBLINGS:
        found = swept[project].find(file, symbol, level)
        siblings.append(
            {
                "project": project,
                "unit": {"file": file, "symbol": symbol, "level": level},
                "origin": origin,
                "at_swept": None if found is None else unit_doc(found),
            }
        )
    return {
        "archive": str(ARCHIVE.relative_to(REPO_ROOT)),
        "commits": {p: by_name[p].commit for p in PROJECTS},
        "families": families,
        "siblings": siblings,
        "hand_read": hand_read_draw(swept, seed),
    }


def shown_units(project: str) -> list[Place]:
    """The places of both units of every shown finding (verdict not `not_similar`) of the
    repeat's checks of `project`, once each, sorted."""
    places = {
        (u["file"], u["symbol"], u["level"])
        for f in check_findings(project).values()
        if f["verdict"] != "not_similar"
        for u in (f["new_unit"], f["match_unit"])
    }
    return sorted(places)


def hand_read_draw(swept: Mapping[str, Swept], seed: int) -> Doc:
    """B5's draw: each project's shown units at the swept commit, shuffled with the seed in
    project order; the first 8 drawn (a shortfall made up from redis-py's next), the
    next 8 kept for the extra draw."""
    rng = random.Random(seed)
    order: dict[str, list[Doc]] = {}
    missing: dict[str, list[str]] = {}
    for project in PROJECTS:
        pool, gone = [], []
        for file, symbol, level in shown_units(project):
            found = swept[project].find(file, symbol, level)
            if found is None:
                gone.append(f"{file}:{symbol}:{level}")
            else:
                pool.append(unit_doc(found))
        order[project] = rng.sample(pool, len(pool))
        missing[project] = gone
    # B5 makes toki's shortfall up from redis-py; any other project's is made up the same
    # way, so that 32 units are drawn.
    shortfall = {p: max(0, HAND_READ_UNITS - len(order[p])) for p in PROJECTS if p != "redis-py"}
    takes = {p: HAND_READ_UNITS - shortfall.get(p, 0) for p in PROJECTS}
    takes["redis-py"] += sum(shortfall.values())
    draws = {p: order[p][: takes[p]] for p in PROJECTS}
    extra = {p: order[p][takes[p] : takes[p] + HAND_READ_UNITS] for p in PROJECTS}
    return {
        "seed": seed,
        "rule": "shown units at the swept commit, shuffled per project in project order;"
        " the first 8 drawn, a project's shortfall made up from redis-py's next; the next 8"
        " for the extra draw",
        "pool_sizes": {p: len(order[p]) for p in PROJECTS},
        "not_at_swept": missing,
        "shortfall_from_redis_py": shortfall,
        "draw": draws,
        "extra": extra,
    }


# --- run ----------------------------------------------------------------------------------


def seed_finding(unit: UnitRef, version: str) -> Finding:
    """A shown finding whose two sides are the listed unit, so the stage reads it once."""
    return Finding(
        "f-seed",
        unit,
        unit,
        (),
        RangeSource.JUDGE,
        Scores(1.0),
        Verdict.EXTRACT_SHARED,
        Confidence.HIGH,
        "",
        "",
        Scope.SAME_MODULE,
        False,
        Delivery.LOG,
        version,
    )


def propose(swept: Swept, config: Config, unit: UnitRef) -> Doc:
    """The family the stage proposes from `unit` under `config`, and its seconds."""
    commit = swept.project.commit
    module_map = ModuleMap.fallback(config.source_roots)
    start = time.perf_counter()
    try:
        facts = family_facts(
            [seed_finding(unit, config.version)],
            swept.repo,
            swept.parser,
            config,
            module_map,
            commit,
            commit,
        )
    except Exception as e:  # reported per unit; the run goes on
        return {"error": f"{type(e).__name__}: {e}", "seconds": time.perf_counter() - start}
    seconds = time.perf_counter() - start
    family = facts.families[0].to_dict() if facts.families else None
    return {"family": family, "seconds": round(seconds, 3)}


def run(sets_path: Path, config: Path, out: Path) -> None:
    arms, by_name, seed = projects(config)
    sets = json.loads(sets_path.read_text(encoding="utf-8"))
    seeds: dict[str, dict[str, UnitRef]] = {p: {} for p in PROJECTS}
    for f in sets["families"]:
        if f["listed_at_swept"]:
            seeds[f["project"]][f["listed_at_swept"]["place"]] = from_doc(f["listed_at_swept"])
    for s in sets["siblings"]:
        if s["at_swept"]:
            seeds[s["project"]][s["at_swept"]["place"]] = from_doc(s["at_swept"])
    for kind in ("draw", "extra"):
        for project, units in sets["hand_read"][kind].items():
            for u in units:
                seeds[project][u["place"]] = from_doc(u)
    results: dict[str, dict[str, dict[str, Doc]]] = {}
    for project in PROJECTS:
        swept = Swept(by_name[project])
        results[project] = {}
        for arm in arms:
            cfg = arm_config(by_name[project], arm, arms)
            results[project][arm] = {
                place: propose(swept, cfg, unit) for place, unit in seeds[project].items()
            }
            print(f"{project} {arm}: {len(seeds[project])} units", flush=True)
    out.mkdir(parents=True, exist_ok=True)
    write_json(
        out / "families.json",
        {
            "config": tomllib.loads(config.read_text(encoding="utf-8")),
            "sets_file": str(sets_path),
            "results": results,
        },
    )
    sw = {p: Swept(by_name[p]) for p in PROJECTS}
    mc = {p: arm_config(by_name[p], "MC", arms) for p in PROJECTS}
    write_json(out / "metrics.json", metrics(sets, results, sw, mc))
    hand_read(sets, results, by_name, seed, out)


# --- metrics ------------------------------------------------------------------------------


def function_of(symbol: str) -> str:
    """A block's function: its symbol without the block segments (`f.if@2` -> `f`)."""
    parts = symbol.split(".")
    while parts and "@" in parts[-1]:
        parts.pop()
    return ".".join(parts)


def copy_of(family: Doc, file: str, symbol: str) -> tuple[str, str] | None:
    """The copy of `family` a unit belongs to: a named family's copy whose root is the unit's
    symbol or holds it; for a known family, the unit's function, when stage 3's membership
    holds it."""
    if family["set"] == "known":
        project: str = family["project"]
        if in_family(STAGE3_PROJECT.get(project, project), file, symbol) == family["name"]:
            return (file, function_of(symbol))
        return None
    for f, root in family["copies"]:
        if f == file and (symbol == root or symbol.startswith(root + ".")):
            return (f, root)
    return None


def copies_at_swept(family: Doc, swept: Swept, config: Config) -> int:
    """How many of the family's copies hold a unit of the listed member's level at the swept
    commit, among the units the stage reads (not `Config.dropped`)."""
    level = family["listed"]["level"]
    files = (
        family["files"] if family["set"] == "known" else sorted({f for f, _ in family["copies"]})
    )
    keys = {
        k
        for path in files
        for u in swept.units(path)
        if u.level.value == level
        and not config.dropped(u)
        and (k := copy_of(family, u.file, u.symbol)) is not None
    }
    return len(keys)


def family_reading(family: Doc, got: Doc | None) -> Doc:
    """Whether an arm's proposal from the listed member found the family, and the reported
    figures: copies proposed, members whose history was not read, and the late commit's hole."""
    if got is None or "error" in got:
        return {"found": False, "error": None if got is None else got.get("error")}
    fam = got["family"]
    listed = family["listed_at_swept"]
    mine = copy_of(family, listed["file"], listed["symbol"])
    if fam is None:
        return {"found": False, "members": 0, "copies_proposed": 0, "seconds": got["seconds"]}
    keys = [copy_of(family, m["file"], m["symbol"]) for m in fam["members"]]
    others = {k for k in keys if k is not None and k != mine}
    out: Doc = {
        "found": bool(others),
        "members": len(fam["members"]),
        "copies_proposed": len(others),
        "outside_family": sum(1 for k in keys if k is None),
        "history_not_read": [
            f"{m['file']}:{m['symbol']}" for m in fam["members"] if not m["history_read"]
        ],
        "holes": fam["holes"],
        "seconds": got["seconds"],
    }
    if family["hole"]:
        sha = family["hole"]["commit"]
        missed = {tuple(c) for c in family["hole"]["missed"]}
        commits = [c for c in fam["commits"] if c["sha"].startswith(sha)]
        out["late_commit"] = {
            "commit": sha,
            "among_family_commits": bool(commits),
            "hole_names_missed_member": any(
                keys[i] in missed for c in commits for i in c["missed"]
            ),
        }
    return out


def metrics(
    sets: Doc,
    results: Mapping[str, Mapping[str, Mapping[str, Doc]]],
    swept: Mapping[str, Swept],
    mc: Mapping[str, Config],
) -> Doc:
    arms = list(next(iter(results.values())))
    per_family = []
    for family in sets["families"]:
        listed = family["listed_at_swept"]
        row: Doc = {
            "set": family["set"],
            "name": family["name"],
            "project": family["project"],
            "listed": None if listed is None else listed["place"],
        }
        if listed is not None:
            row["copies_at_swept"] = copies_at_swept(
                family, swept[family["project"]], mc[family["project"]]
            )
            row["arms"] = {
                arm: family_reading(family, results[family["project"]][arm].get(listed["place"]))
                for arm in arms
            }
        per_family.append(row)
    found: Doc = {}
    for arm in arms:
        for kind in ("known", "named"):
            rows = [r for r in per_family if r["set"] == kind]
            by_project: dict[str, list[int]] = {}
            for r in rows:
                hit = int(bool(r.get("arms", {}).get(arm, {}).get("found")))
                by_project.setdefault(r["project"], [0, 0])
                by_project[r["project"]][0] += hit
                by_project[r["project"]][1] += 1
            found.setdefault(arm, {})[kind] = {
                "found": sum(v[0] for v in by_project.values()),
                "of": len(rows),
                "by_project": {p: f"{v[0]}/{v[1]}" for p, v in by_project.items()},
            }
    sibling_places = {
        (s["project"], s["unit"]["file"], s["unit"]["symbol"], s["unit"]["level"])
        for s in sets["siblings"]
    }
    sib_rows = []
    for s in sets["siblings"]:
        row = {"project": s["project"], "unit": s["at_swept"]["place"] if s["at_swept"] else None}
        if s["at_swept"]:
            mine = (s["project"], s["unit"]["file"], s["unit"]["symbol"], s["unit"]["level"])
            row["arms"] = {}
            for arm in arms:
                got = results[s["project"]][arm].get(s["at_swept"]["place"], {})
                fam = got.get("family")
                held = sorted(
                    f"{m['file']}:{m['symbol']}"
                    for m in (fam or {}).get("members", [])
                    if (s["project"], m["file"], m["symbol"], m["level"]) in sibling_places - {mine}
                )
                row["arms"][arm] = {
                    "against": bool(held),
                    "members": len(fam["members"]) if fam else 0,
                    "siblings_held": held,
                    "error": got.get("error"),
                }
        sib_rows.append(row)

    def against(r: Doc, arm: str) -> bool:
        return bool(r.get("arms", {}).get(arm, {}).get("against"))

    sibling_count = {
        arm: {
            "against": sum(1 for r in sib_rows if against(r, arm)),
            "of": len(sib_rows),
            "by_project": {
                p: f"{sum(1 for r in rows if against(r, arm))}/{len(rows)}"
                for p in PROJECTS
                if (rows := [r for r in sib_rows if r["project"] == p])
            },
        }
        for arm in arms
    }
    cost = {p: {arm: _cost(results[p][arm]) for arm in arms} for p in PROJECTS}
    not_read = {
        p: {
            arm: sorted(
                {
                    f"{m['file']}:{m['symbol']}"
                    for got in results[p][arm].values()
                    for m in ((got.get("family") or {}).get("members") or [])
                    if not m["history_read"]
                }
            )
            for arm in arms
        }
        for p in PROJECTS
    }
    errors = {
        p: {
            arm: {k: v["error"] for k, v in results[p][arm].items() if "error" in v} for arm in arms
        }
        for p in PROJECTS
    }
    return {
        "found": found,
        "siblings": sibling_count,
        "families": per_family,
        "sibling_units": sib_rows,
        "seconds_per_unit": cost,
        "history_not_read": {
            p: {arm: len(v) for arm, v in by_arm.items()} for p, by_arm in not_read.items()
        },
        "history_not_read_members": not_read,
        "errors": errors,
    }


def _cost(by_place: Mapping[str, Doc]) -> Doc:
    secs = sorted(v["seconds"] for v in by_place.values())
    if not secs:
        return {"units": 0}
    return {
        "units": len(secs),
        "mean": round(sum(secs) / len(secs), 3),
        "median": secs[len(secs) // 2],
        "max": secs[-1],
    }


# --- the hand read ------------------------------------------------------------------------


def hand_read(
    sets: Doc,
    results: Mapping[str, Mapping[str, Mapping[str, Doc]]],
    by_name: Mapping[str, Project],
    seed: int,
    out: Path,
) -> None:
    """The groups the arms M, C and MC propose for the drawn units, pooled, duplicates (the
    same members) merged, shuffled with the seed and written without their arm; the arm map
    apart. With fewer than 12 groups the extra draw joins; with still fewer, the read is not
    measurable (B5), which the file says."""
    draws = [("draw", sets["hand_read"]["draw"])]
    groups = _pool(draws, results)
    if len(groups) < HAND_READ_MIN_GROUPS:
        draws.append(("extra", sets["hand_read"]["extra"]))
        groups = _pool(draws, results)
    ids = _group_ids(groups, seed)
    keys = sorted(groups, key=ids.__getitem__)
    lines = [
        "# Stage 4 hand read: groups to classify",
        "",
        "Each group below is a set of units proposed as one family. Read each against the code",
        "of its project at the commit given and sort it into exactly one class (B5):",
        "",
        "- *family*: one rule or behaviour kept in step by hand;",
        "- *sibling*: one role done in different ways;",
        "- *unrelated*: no shared job.",
        "",
        "Read a file with `git -C <clone> show <commit>:<file>`. Lines are at that commit.",
        "",
        f"Units drawn: {', '.join(name for name, _ in draws)}. Groups: {len(keys)}.",
    ]
    if len(keys) < HAND_READ_MIN_GROUPS:
        lines += ["", "Fewer than 12 groups after the extra draw: the read is not measurable (B5)."]
    for k in keys:
        project, members = k
        p = by_name[project]
        lines += [
            "",
            f"## {ids[k]}",
            "",
            f"- project: {project}; clone `{p.clone}`; commit `{p.commit}`",
            "- members:",
            *(f"  - `{m}`" for m in sorted(members, key=_member_order)),
        ]
    (out / "hand-read-groups.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    write_json(
        out / "hand-read-arms.json",
        {
            "draws": [name for name, _ in draws],
            "groups": {ids[k]: sorted(groups[k]) for k in keys},
        },
    )


def _member_order(member: str) -> tuple[str, int]:
    file, _, rest = member.partition(":")
    return file, int(rest.rsplit(":", 1)[1].split("-")[0])


def _pool(
    draws: Sequence[tuple[str, Mapping[str, Sequence[Doc]]]],
    results: Mapping[str, Mapping[str, Mapping[str, Doc]]],
    arms: Sequence[str] = DECIDING_ARMS,
) -> dict[tuple[str, frozenset[str]], set[str]]:
    groups: dict[tuple[str, frozenset[str]], set[str]] = {}
    for _, by_project in draws:
        for project, units in by_project.items():
            for u in units:
                for arm in arms:
                    fam = results[project][arm].get(u["place"], {}).get("family")
                    if fam:
                        members = frozenset(
                            f"{m['file']}:{m['symbol']}:{m['lines'][0]}-{m['lines'][1]}"
                            for m in fam["members"]
                        )
                        groups.setdefault((project, members), set()).add(arm)
    return groups


def read_classes(path: Path) -> dict[str, str]:
    """The hand read's class of each group, from the table rows of its classes file."""
    classes: dict[str, str] = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cells) >= 2 and cells[0].startswith("h") and cells[0][1:].isdigit():
            classes[cells[0]] = cells[1]
    return classes


def shares(run_dir: Path) -> Doc:
    """Each arm's groups in the hand read by class, and the share sibling or unrelated
    (B5's last test). The deciding arms' groups come from the arm map; C1's and MC1's are
    pooled again from the run's families over the same draws, and classed where they equal a
    read group, the rest counted as not read."""
    classes = read_classes(run_dir / "hand-read-classes.md")
    arm_map = json.loads((run_dir / "hand-read-arms.json").read_text(encoding="utf-8"))
    sets = json.loads((run_dir / "sets.json").read_text(encoding="utf-8"))
    with gzip.open(run_dir / "families.json.gz", "rt", encoding="utf-8") as f:
        results = json.load(f)["results"]
    draws = [(name, sets["hand_read"][name]) for name in arm_map["draws"]]
    read = _pool(draws, results)
    ids = _group_ids(read, sets["hand_read"]["seed"])
    if {ids[k]: sorted(arms) for k, arms in read.items()} != arm_map["groups"]:
        raise SystemExit("the pooled groups differ from the arm map; the run is not this one")
    by_arm: dict[str, list[str]] = {arm: [] for arm in (*DECIDING_ARMS, "C1", "MC1")}
    for gid, arms in arm_map["groups"].items():
        for arm in arms:
            by_arm[arm].append(gid)
    unread: dict[str, int] = {}
    for arm in ("C1", "MC1"):
        groups = _pool(draws, results, (arm,))
        by_arm[arm] = sorted(ids[k] for k in groups if k in ids)
        unread[arm] = sum(1 for k in groups if k not in ids)
    out: Doc = {"classes": classes, "arms": {}}
    for arm, gids in by_arm.items():
        count = {
            c: sum(1 for g in gids if classes[g] == c) for c in ("family", "sibling", "unrelated")
        }
        against = count["sibling"] + count["unrelated"]
        out["arms"][arm] = {
            "groups": sorted(gids),
            "read": len(gids),
            **count,
            "sibling_or_unrelated": against,
            "share": round(against / len(gids), 3) if gids else None,
            "not_read": unread.get(arm, 0),
            "deciding": arm in DECIDING_ARMS,
        }
    return out


def _group_ids(
    groups: Mapping[tuple[str, frozenset[str]], set[str]], seed: int
) -> dict[tuple[str, frozenset[str]], str]:
    """The hand read's ids (`h01`, ...): the groups sorted, shuffled with the seed, numbered."""
    keys = sorted(groups, key=lambda k: (k[0], sorted(k[1])))
    random.Random(seed).shuffle(keys)
    return {k: f"h{i + 1:02d}" for i, k in enumerate(keys)}


def main(argv: Sequence[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    sub = p.add_subparsers(dest="command", required=True)
    a = sub.add_parser("pin")
    a.add_argument("config", type=Path)
    a.add_argument("out", type=Path)
    b = sub.add_parser("run")
    b.add_argument("sets", type=Path)
    b.add_argument("config", type=Path)
    b.add_argument("out", type=Path)
    c = sub.add_parser("shares")
    c.add_argument("run_dir", type=Path)
    args = p.parse_args(argv)
    if args.command == "pin":
        write_json(args.out, pin(args.config))
        return 0
    if args.command == "shares":
        write_json(args.run_dir / "hand-read-shares.json", shares(args.run_dir))
        return 0
    run(args.sets, args.config, args.out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
