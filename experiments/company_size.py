"""Stage 3 of the abstractions design, arm (i)
(`experiments/logs/2026-12-12-abstractions-company-size.md`): does a pair's company, as
`search` builds it, put the four families of the p6 field replay above the boilerplate copies
that have a run? No model, no embedder, no judge call; it builds nothing.

    uv run python -m experiments.company_size pin ITEMS_OUT
    uv run python -m experiments.company_size run ITEMS CONFIG OUT

`pin` fixes the set before any store is read, from the replay's archive
(`logs/runs/2026-12-12-judge-prompt-p6-trial-replay/replay.tar.gz`): its review files give
the labels, its sweep outputs and saved checks the units. Positives are the four families,
each pinned to one sweep group (`FAMILIES`). Negatives are every copy verdict the review read
as boilerplate (`boilerplate_ids`, one rule per chunk, because the four reviewers wrote their
counts in different shapes) and the named negatives (`NAMED`), less any item with a member
in a family (`in_family`). An item's unit is its first member by path, then start line.

`run` reads each trial home's store at its build of the swept commit (CONFIG names them),
through `SqliteStore` read-only, and computes each item's company as `search._matches` keeps
it: the runs at or above the floor held by the unit's function or its sub-blocks (for a
block unit, those overlapping it), each run's bucket of other functions sharing its
fingerprint (`Store.runs_by_fingerprint`), and of the buckets that hold another member of
the item, the largest. Its count is the functions in it, the unit's own function left out;
its files and modules are the members' (`module_of`, as `Member.module` spells it). Then the
decision by the entry's rule (`decide`).
"""

import argparse
import contextlib
import functools
import json
import re
import sqlite3
import tarfile
import tomllib
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from toki.adapters.files import write_json
from toki.adapters.sqlite_store import SqliteStore
from toki.model import module_of

REPO_ROOT = Path(__file__).resolve().parent.parent
ARCHIVE = REPO_ROOT / "experiments/logs/runs/2026-12-12-judge-prompt-p6-trial-replay/replay.tar.gz"
# The archive's project names; the review chunks' projects.
PROJECTS = ("toki", "hono", "tanstack-query", "redis-py")
CHUNK_PROJECT = {"B": "tanstack-query", "C": "redis-py", "D": "redis-py"}

type Doc = dict[str, Any]

LIT = "packages/lit-query/src/"
LIT_FILES = {
    LIT + f
    for f in (
        "controllers/BaseController.ts",
        "createQueryController.ts",
        "createInfiniteQueryController.ts",
        "createMutationController.ts",
        "createQueriesController.ts",
        "useIsFetching.ts",
        "useIsMutating.ts",
        "useMutationState.ts",
    )
}
RECORDERS = {"redis/observability/recorder.py", "redis/asyncio/observability/recorder.py"}
SCAN_ITER = re.compile(r"(Async)?ScanCommands\.\w*scan_iter(\.|$)")


def in_family(project: str, file: str, symbol: str) -> str | None:
    """The family a unit belongs to, by the family entry's description, or None."""
    if project == "redis-py" and file in RECORDERS:
        return "recorder"
    if project == "tanstack-query" and file in LIT_FILES:
        return "lit-query"
    if project == "redis-py" and file == "redis/event.py" and symbol.startswith("RegisterReAuth"):
        return "re-auth"
    if project == "redis-py" and file == "redis/commands/core.py" and SCAN_ITER.match(symbol):
        return "scan_iter"
    return None


# Each family pinned to one sweep group: the group the family entry or findings name, and for
# the recorder (none named) the one the review read (chunk D, "recorder wrapper boilerplate").
FAMILIES = {
    "recorder": ("redis-py", "g-copies-722838b69dd34fa4"),
    "lit-query": ("tanstack-query", "g-copies-86172c4392fe29c6"),
    "re-auth": ("redis-py", "g-near_copies-9dac6434ecb32c01"),
    "scan_iter": ("redis-py", "g-near_copies-706417b129658832"),
}
# The named negatives the review's boilerplate rows may miss (the family entry's three kinds).
NAMED = (
    ("toki", "f-f74458d0"),  # per-grammar child loop
    ("toki", "f-5fd08723"),
    ("redis-py", "g-a7f1f05a"),  # one-line flatten comprehension, helpers.py:1674/1734
    ("redis-py", "g-b8ec4703"),  # the same, core.py:11114/11237
    ("tanstack-query", "g-ce764dc3"),  # dev-only skipToken guard
    ("tanstack-query", "g-7b8459e8"),
    ("tanstack-query", "g-c75d1c63"),  # Vue 2/3 devtools guard
)

ID = re.compile(r"\b([fg])-(?:[a-z_]+-)?([0-9a-f]{4,16})\b")


@dataclass(frozen=True, slots=True)
class Ref:
    file: str
    symbol: str
    lines: tuple[int, int]
    level: str

    @property
    def id(self) -> str:
        return f"{self.file}:{self.symbol}:{self.level}:{self.lines[0]}-{self.lines[1]}"

    def to_dict(self) -> Doc:
        return {
            "file": self.file,
            "symbol": self.symbol,
            "lines": list(self.lines),
            "level": self.level,
        }


def ref(d: Mapping[str, Any]) -> Ref:
    return Ref(d["file"], d["symbol"], (d["lines"][0], d["lines"][1]), d["level"])


# --- pin ----------------------------------------------------------------------------------


@functools.cache
def read_archive() -> Mapping[str, bytes]:
    with tarfile.open(ARCHIVE) as tar:
        return {
            m.name.removeprefix("replay/"): f.read()
            for m in tar.getmembers()
            if m.isfile() and (f := tar.extractfile(m)) is not None
        }


def table_rows(text: str) -> list[list[str]]:
    """The cells of each Markdown table row that is not a header or a rule."""
    rows = []
    for line in text.splitlines():
        if line.startswith("|") and not re.match(r"\|\s*-", line):
            cells = [c.strip() for c in line.strip().strip("|").split("|")]
            if (
                cells
                and cells[0] not in ("item", "group id", "kind")
                and not cells[0].startswith("item (")
            ):
                rows.append(cells)
    return rows


def short_ids(text: str) -> list[tuple[str, str]]:
    return [(m.group(1), m.group(2)) for m in ID.finditer(text)]


def boilerplate_ids(files: Mapping[str, bytes]) -> list[tuple[str, str, str, str]]:
    """(chunk, project, kind, hex prefix) of each item a review chunk read as boilerplate.

    A: rows whose `better` cell says `p6 noise`. B: rows whose `share?` cell is
    `boilerplate`. C: the ids its count lists under "Boilerplate noise". D: the rows of its
    `intentional -> delivered` table that its counts list neither as real shareable copies
    nor as real copies better kept."""
    out: list[tuple[str, str, str, str]] = []
    a = files["review/verdicts-A.md"].decode()
    for cells in table_rows(a.split("## Missed fixes")[0]):
        if len(cells) >= 6 and "p6 noise" in cells[5]:
            project = "toki" if cells[0].endswith(" toki") else "hono"
            (k, h), *_ = short_ids(cells[0])
            out.append(("A", project, k, h))
    b = files["review/verdicts-B.md"].decode()
    for cells in table_rows(b.split("## Missed fixes")[0]):
        if len(cells) >= 5 and cells[4] == "boilerplate":
            (k, h), *_ = short_ids(cells[0])
            out.append(("B", "tanstack-query", k, h))
    c = files["review/verdicts-C.md"].decode()
    line = next(x for x in c.splitlines() if x.startswith("- **Boilerplate noise"))
    # The list gives 4 hex digits; the chunk's table gives the item's 8, which the list's
    # prefix picks out (its 4 digits alone match two redis-py groups).
    rows_c = [short_ids(cells[0])[0] for cells in table_rows(c.split("## Missed fixes")[0])]
    for k, h in short_ids(line.split("**", 2)[2].split(". ")[0]):
        full = [x for kk, x in rows_c if kk == k and x.startswith(h)]
        out.append(("C", "redis-py", k, full[0] if len(full) == 1 else h))
    d = files["review/verdicts-D.md"].decode()
    table = d.split("## intentional -> delivered")[1].split("## same status")[0]
    counts = d.split("## Counts")[1].split("**Same status")[0]
    named = {
        h
        for x in counts.splitlines()
        if x.startswith(("- real shareable copies", "- real copies better kept"))
        for h in re.findall(r"\b[0-9a-f]{8}\b", x)
    }
    for cells in table_rows(table):
        (k, h), *_ = short_ids(cells[0])
        if h[:8] not in named:
            out.append(("D", "redis-py", k, h))
    return out


def item_of(members: Sequence[Ref]) -> Doc:
    """An item's unit, its first member by file, start line and symbol, and its members."""
    unit = min(members, key=lambda r: (r.file, r.lines[0], r.symbol))
    return {"unit": unit.to_dict(), "members": [m.to_dict() for m in members]}


def sweep_groups(files: Mapping[str, bytes], project: str) -> dict[str, Doc]:
    """Every group either arm's sweep listed with its members, by id."""
    groups: dict[str, Doc] = {}
    for arm in ("p5", "p6"):
        doc = json.loads(files[f"out/{project}/{arm}/sweep.json"])
        for value in doc.values():
            if isinstance(value, list):
                for g in value:
                    if isinstance(g, dict) and "group_id" in g and "members" in g:
                        groups.setdefault(g["group_id"], g)
    return groups


def check_findings(files: Mapping[str, bytes], project: str) -> dict[str, Doc]:
    """Every finding either arm's saved checks hold, by id, with the check it came from."""
    found: dict[str, Doc] = {}
    for name in sorted(files):
        parts = name.split("/")
        if parts[0] == "saved-runs" and parts[1] == project and parts[-1] == "findings.json":
            doc = json.loads(files[name])
            for f in doc["findings"]:
                found.setdefault(f["finding_id"], {**f, "check": parts[3]})
    return found


def resolve(kind: str, hex_: str, groups: Mapping[str, Doc], findings: Mapping[str, Doc]) -> Doc:
    """The one group or finding whose id's hex starts with `hex_`, as an item's source."""
    pool: Mapping[str, Doc] = groups if kind == "g" else findings
    hits = [i for i in pool if i.rsplit("-", 1)[1].startswith(hex_)]
    if len(hits) != 1:
        return {"error": f"{len(hits)} ids match {kind}-{hex_}"}
    doc = pool[hits[0]]
    if kind == "g":
        members = [ref(m) for m in doc["members"]]
        return {
            "id": hits[0],
            "source": "sweep",
            "verdicts": _group_verdicts(doc),
            "members": members,
        }
    return {
        "id": hits[0],
        "source": doc["check"],
        "verdicts": f"{doc['verdict']}/{doc['confidence']}",
        "members": [ref(doc["new_unit"]), ref(doc["match_unit"])],
    }


def _group_verdicts(g: Doc) -> str:
    return ", ".join(
        sorted({f"{p.get('verdict')}/{p.get('confidence')}" for p in g.get("pairs", [])})
    )


def pin() -> Doc:
    files = read_archive()
    groups = {p: sweep_groups(files, p) for p in PROJECTS}
    findings = {p: check_findings(files, p) for p in PROJECTS}
    items: list[Doc] = []

    def add(label: str, project: str, kind: str, hex_: str, origin: str) -> None:
        got = resolve(kind, hex_, groups[project], findings[project])
        if "error" in got and len(hex_) > 4:  # a reviewer's typo past the first 4 digits
            got = resolve(kind, hex_[:4], groups[project], findings[project]) | {"typo": hex_}
        item: Doc = {
            "label": label,
            "project": project,
            "origin": origin,
            "short": f"{kind}-{hex_}",
        }
        if "error" in got:
            items.append({**item, "excluded": got["error"]})
            return
        if any(i.get("id") == got["id"] for i in items):
            return  # named twice (a named negative the review also read as boilerplate)
        members: list[Ref] = got.pop("members")
        item |= got | item_of(members)
        families = {f for m in members if (f := in_family(project, m.file, m.symbol))}
        if label == "negative" and families:
            item["excluded"] = f"member of the {', '.join(sorted(families))} family"
        items.append(item)

    for family, (project, gid) in FAMILIES.items():
        kind, hex_ = "g", gid.rsplit("-", 1)[1]
        add("family", project, kind, hex_, f"family: {family}")
    for chunk, project, kind, hex_ in boilerplate_ids(files):
        add("negative", project, kind, hex_, f"review chunk {chunk}")
    for project, short in NAMED:
        kind, hex_ = short.split("-")
        add("negative", project, kind, hex_, "named negative")
    others = {
        family: sorted(
            gid
            for gid, g in groups[project].items()
            if gid != pinned
            and all(in_family(project, m["file"], m["symbol"]) == family for m in g["members"])
        )
        for family, (project, pinned) in FAMILIES.items()
    }
    return {
        "archive": str(ARCHIVE.relative_to(REPO_ROOT)),
        "rule": __doc__,
        "items": items,
        "family_groups": others,
    }


# --- run ----------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class Home:
    store: Path
    build: str
    commit: str
    source_roots: tuple[str, ...]


def homes(config: Path) -> tuple[int, dict[str, Home]]:
    doc = tomllib.loads(config.read_text(encoding="utf-8"))
    return doc["hash_min_nodes"], {
        name: Home(
            Path(h["home"]).expanduser() / "data" / "store.sqlite",
            h["build"],
            h["commit"],
            tuple(h["source_roots"]),
        )
        for name, h in doc["homes"].items()
    }


@dataclass(slots=True)
class Build:
    """One build's units, read once: each id's parent, its blocks, and each held run."""

    home: Home
    store: SqliteStore
    parent: dict[str, str]  # unit id -> the id of its function (itself for a function)
    blocks: dict[str, list[str]]  # function id -> its sub-blocks' ids
    lines: dict[str, tuple[int, int]]

    def runs_of(self, unit: str, floor: int) -> list[tuple[str, int, int, int, str]]:
        """(holder, start, end, nodes, fingerprint) of every run at the floor that the unit's
        function or its sub-blocks hold; for a block unit, those overlapping it."""
        fn = self.parent[unit]
        holders = [fn, *self.blocks.get(fn, ())]
        rows = _query(
            self.home.store,
            "SELECT unit, start_line, end_line, nodes, fingerprint FROM hashes WHERE build = ?"
            f" AND nodes >= ? AND unit IN ({','.join('?' * len(holders))})",
            [self.home.build, floor, *holders],
        )
        if unit != fn:
            a, b = self.lines[unit]
            rows = [r for r in rows if r[1] <= b and r[2] >= a]
        return sorted(rows, key=lambda r: (r[1], r[2], r[4], r[0]))


def _query(store: Path, sql: str, params: Sequence[Any]) -> list[Any]:
    """The rows of one query on a store opened read-only (what `SqliteStore` has no call for:
    a build's units with their parents and lines, and a unit's runs)."""
    with contextlib.closing(
        sqlite3.connect(f"{store.resolve().as_uri()}?mode=ro", uri=True)
    ) as conn:
        return conn.execute(sql, params).fetchall()


def open_build(home: Home) -> Build:
    if not home.store.is_file():
        raise FileNotFoundError(f"no store at {home.store}")
    store = SqliteStore(home.store, read_only=True)
    if not any(b.build == home.build and b.commit == home.commit for b in store.get_builds()):
        raise ValueError(f"{home.store} has no build {home.build} of {home.commit}")
    store.use_build(home.build)
    rows = _query(
        home.store,
        "SELECT id, json_extract(data, '$.parent'), json_extract(data, '$.lines') FROM units"
        " WHERE build = ?",
        [home.build],
    )
    parent: dict[str, str] = {}
    blocks: dict[str, list[str]] = {}
    lines: dict[str, tuple[int, int]] = {}
    for uid, par, span in rows:
        parent[uid] = par or uid
        if par:
            blocks.setdefault(par, []).append(uid)
        a, b = json.loads(span)
        lines[uid] = (a, b)
    return Build(home, store, parent, blocks, lines)


def find(build: Build, r: Mapping[str, Any]) -> str | None:
    """The id of a unit of the build: by its exact id, else the one unit of its file, symbol
    and level (a check's unit, whose lines may have moved by the swept commit)."""
    exact = ref(r).id
    if exact in build.parent:
        return exact
    prefix = f"{r['file']}:{r['symbol']}:{r['level']}:"
    hits = [u for u in build.parent if u.startswith(prefix)]
    return hits[0] if len(hits) == 1 else None


def company(item: Doc, build: Build, floor: int) -> Doc:
    ids = [find(build, m) for m in item["members"]]
    if any(i is None for i in ids):
        return {
            "pinned": False,
            "missing": [m for m, i in zip(item["members"], ids, strict=True) if i is None],
        }
    unit = find(build, item["unit"])
    assert unit is not None
    fn = build.parent[unit]
    others = {build.parent[i] for i in ids if i is not None} - {fn}
    runs = build.runs_of(unit, floor)
    found = build.store.runs_by_fingerprint({r[4] for r in runs})
    buckets: list[Doc] = []
    for holder, start, end, nodes, fp in runs:
        members = sorted(
            {build.parent[uid] for uid, run in found.get(fp, ()) if run.nodes >= floor} - {fn}
        )
        buckets.append(
            {
                "run": [start, end],
                "holder": holder,
                "nodes": nodes,
                "fingerprint": fp,
                "count": len(members),
                "holds_other_member": bool(others & set(members)),
                "members": members,
            }
        )
    kept = [b for b in buckets if b["holds_other_member"]]
    best = max(kept, key=lambda b: b["count"], default=None)  # the first largest, as `_matches`
    out: Doc = {
        "pinned": True,
        "unit_id": unit,
        "function": fn,
        "other_member_functions": sorted(others),
        "runs_at_floor": len(runs),
        "largest_bucket_any": max((b["count"] for b in buckets), default=None),
    }
    if best is None:
        return out | {"company": None}
    files = {m.split(":", 1)[0] for m in best["members"]}
    roots = build.home.source_roots
    return out | {
        "company": {
            "count": best["count"],
            "files": len(files),
            "modules": len({module_of(f, roots) for f in files}),
            "run": best["run"],
            "nodes": best["nodes"],
            "fingerprint": best["fingerprint"],
            "members": best["members"],
        }
    }


def decide(rows: Sequence[Doc]) -> Doc:
    """The entry's rule: not measurable, unseen, separates or overlaps, in that order."""
    families = [r for r in rows if r["label"] == "family"]
    negatives = [r for r in rows if r["label"] == "negative" and "excluded" not in r]
    scored = [r for r in negatives if (r.get("reading") or {}).get("company")]
    fam_counts = {r["origin"]: (r.get("reading") or {}).get("company") for r in families}
    summary: Doc = {
        "families": {k: (v or {}).get("count") for k, v in fam_counts.items()},
        "negatives": len(negatives),
        "negatives_pinned": sum(1 for r in negatives if r["reading"]["pinned"]),
        "negatives_scored": len(scored),
        "negative_counts": sorted((r["reading"]["company"]["count"] for r in scored), reverse=True),
    }
    if len(scored) < 3:
        return summary | {"outcome": "not measurable"}
    if any(v is None for v in fam_counts.values()):
        return summary | {"outcome": "unseen"}
    low = min(v["count"] for v in fam_counts.values() if v is not None)
    high = max(summary["negative_counts"])
    margin = low - high
    return summary | {
        "lowest_family": low,
        "highest_negative": high,
        "margin": margin,
        "outcome": "separates" if margin >= 2 else "overlaps",
    }


def run(items_path: Path, config: Path) -> Doc:
    floor, by_project = homes(config)
    pinned = json.loads(items_path.read_text(encoding="utf-8"))
    builds = {p: open_build(h) for p, h in by_project.items()}
    rows = []
    try:
        for item in pinned["items"]:
            row = dict(item)
            if "unit" in item:
                row["reading"] = company(item, builds[item["project"]], floor)
            rows.append(row)
        groups = {
            p: sweep_groups(read_archive(), p)
            for p in {FAMILIES[f][0] for f in pinned["family_groups"]}
        }
        family_groups = {
            family: [
                _group_reading(builds[FAMILIES[family][0]], groups[FAMILIES[family][0]][gid], floor)
                for gid in gids
            ]
            for family, gids in pinned["family_groups"].items()
        }
    finally:
        for b in builds.values():
            b.store.close()
    return {
        "config": tomllib.loads(config.read_text(encoding="utf-8")),
        "items_file": str(items_path),
        "decision": decide(rows),
        "rows": rows,
        "family_groups": family_groups,
    }


def _group_reading(build: Build, g: Doc, floor: int) -> Doc:
    """A family's other sweep group, read the same way: reported, not decided on."""
    members = [ref(m) for m in g["members"]]
    reading = company(item_of(members), build, floor)
    c = reading.get("company")
    return {
        "id": g["group_id"],
        "level": g["level"],
        "size": len(members),
        "pinned": reading["pinned"],
        "runs_at_floor": reading.get("runs_at_floor"),
        "count": None if not c else c["count"],
        "files": None if not c else c["files"],
        "modules": None if not c else c["modules"],
    }


def table(rows: Iterable[Doc]) -> str:
    """A Markdown table of the readings, for the log entry."""
    out = [
        "| Label | Item | Unit | Runs at 30 | Company (files, modules) |",
        "|---|---|---|---|---|",
    ]
    for r in rows:
        if "unit" not in r:
            out.append(f"| {r['label']} | {r['short']} | — | excluded: {r['excluded']} | |")
            continue
        g = r["reading"]
        unit = f"`{r['unit']['file']}` `{r['unit']['symbol']}`"
        if not g["pinned"]:
            cell = "not at the swept commit"
            out.append(f"| {r['label']} | {r['id']} | {unit} | {cell} | |")
            continue
        c = g["company"]
        comp = "—" if c is None else f"{c['count']} ({c['files']}, {c['modules']})"
        note = f" ({r['excluded']})" if "excluded" in r else ""
        out.append(f"| {r['label']}{note} | {r['id']} | {unit} | {g['runs_at_floor']} | {comp} |")
    return "\n".join(out)


def main(argv: Sequence[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    sub = p.add_subparsers(dest="command", required=True)
    a = sub.add_parser("pin")
    a.add_argument("out", type=Path)
    b = sub.add_parser("run")
    b.add_argument("items", type=Path)
    b.add_argument("config", type=Path)
    b.add_argument("out", type=Path)
    b.add_argument("--table", type=Path, help="also write the readings as a Markdown table")
    args = p.parse_args(argv)
    if args.command == "pin":
        write_json(args.out, pin())
        return 0
    doc = run(args.items, args.config)
    write_json(args.out, doc)
    if args.table:
        args.table.write_text(table(doc["rows"]) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
