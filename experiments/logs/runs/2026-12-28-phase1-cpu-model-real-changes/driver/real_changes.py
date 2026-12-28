"""gte-modernbert on the real changes of the earlier trials
(experiments/logs/2026-12-28-phase1-cpu-model-real-changes.md). A one-off driver, kept as it ran.

    PYTHONPATH=. uv run python real_changes.py capture PROJECT WORK OUT
    PYTHONPATH=. uv run python real_changes.py score CAPTURE... --out SCORE

`capture` fetches each committed check of PROJECT that the v6 cut entry's saved runs hold
(base and head, from the project's public repository, into WORK, which must be outside this
working tree), indexes the base under `v6` with gte-modernbert and no instruction, runs the
check with no cosine cut, and writes the findings stage 8 would give at each cut of `CUTS`.
`score` compares them with the saved runs' findings and their labels. It calls no model.
"""

from __future__ import annotations

import argparse
import importlib.util
import os
import statistics
import subprocess
import sys
import time
from collections import defaultdict
from collections.abc import Iterator, Sequence
from contextlib import closing, contextmanager
from dataclasses import replace
from pathlib import Path
from typing import Any
from unittest.mock import patch

from experiments.common import ensure_build, read_json
from toki import pipeline
from toki.adapters.files import load_shipped_config, write_json
from toki.model import Config, FileDiff, Finding, ModuleMap, Pair
from toki.ports import Store
from toki.stages.merge_emit import merge_emit

ROOT = Path(__file__).resolve().parents[5]
ENTRY = "experiments/logs/2026-12-28-phase1-cpu-model-real-changes.md"
V6_CUT = ROOT / "experiments" / "logs" / "runs" / "2026-12-14-phase1-v6-cut"
MODEL = "Alibaba-NLP/gte-modernbert-base"
CUTS = [round(0.60 + 0.01 * i, 2) for i in range(31)]
RULE_CUTS = (0.75, 0.80)
REFERENCE_CUT = 0.70
COPIES_SHARE = 0.90
FINDINGS_FACTOR = 1.25

REMOTES = {
    "hono": "https://github.com/honojs/hono",
    "query": "https://github.com/TanStack/query",
    "redis-py": "https://github.com/redis/redis-py",
    "toki": "https://github.com/redazzo/toki",
}
# What each trial's `.toki/config.toml` set on top of its shipped config (the trial records,
# docs/records/2026/2026-12-09-*-trial/README.md). query's roots are its `packages/*/src`
# directories, read at each base.
ROOTS: dict[str, tuple[str, ...]] = {
    "hono": ("src", "adapters"),
    "redis-py": ("redis",),
    "toki": ("src/toki",),
}
EXCLUDES: dict[str, tuple[str, ...]] = {
    "hono": ("benchmarks/**", "runtime-tests/**", "perf-measures/**", "build/**"),
    "query": ("examples/**",),
    "toki": ("experiments/**",),
}

Doc = dict[str, Any]


def measure() -> Any:
    """The v6 cut entry's driver, for its reading of the saved runs (`read_pairs`, `distinct`,
    `key_of`, `function_of`)."""
    spec = importlib.util.spec_from_file_location("measure", V6_CUT / "driver" / "measure.py")
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def reference() -> tuple[Any, dict[str, Doc], set[str]]:
    """The saved runs as the v6 cut entry read them: its driver, the distinct pairs with
    their labels (hand reads applied), and the keys of the planted pairs."""
    m = measure()
    pairs = m.distinct(m.read_pairs(V6_CUT / "pairs.json.gz"))
    reads = read_json(V6_CUT / "reads.json")
    for key, r in reads["rule_4"].items():
        pairs[key]["label"] = r["copy"]
    return m, pairs, set(reads["planted"])


def committed_checks(pairs: dict[str, Doc], project: str) -> list[tuple[str, str]]:
    """Every (base, head) of `project` the saved runs checked between two commits."""
    return sorted(
        {
            (o["base"], o["head"])
            for p in pairs.values()
            if p["project"] == project
            for o in p["occ"]
            if not o["snapshot"]
        }
    )


# --- capture -------------------------------------------------------------------------------


def git(clone: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(["git", "-C", str(clone), *args], capture_output=True, text=True)


def fetched(clone: Path, url: str, sha: str) -> bool:
    """True when `sha` is in `clone`, fetched from `url` when it was not."""
    if git(clone, "cat-file", "-e", f"{sha}^{{commit}}").returncode == 0:
        return True
    return git(clone, "fetch", "--quiet", "--depth", "1", url, sha).returncode == 0


def config_for(project: str, clone: Path, base: str) -> Config:
    """`v6` with gte-modernbert, no instruction, no cosine cut, the trial's roots and extra
    exclude globs, and a time budget no CPU check runs out of."""
    v6 = load_shipped_config("v6")
    if project == "query":
        listed = git(clone, "ls-tree", "-d", "--name-only", base, "packages/").stdout.split()
        with_src = [f"{p}/src" for p in listed]
        has = git(clone, "ls-tree", "-d", "--name-only", base, *with_src).stdout.split()
        roots = tuple(sorted(has))
    else:
        roots = ROOTS[project]
    return replace(
        v6,
        version=f"cpu-gte-real-{project}",
        embedding_model=MODEL,
        embedding_instruction="",
        embedding_threshold=0.0,
        source_roots=roots,
        exclude_globs=v6.exclude_globs + EXCLUDES.get(project, ()),
        time_budget_s=7200.0,
    )


class NoStore:
    """Takes stage 8's events and keeps none: the driver calls stage 8 again per cut."""

    def log_event(self, event: object) -> None:
        return None


@contextmanager
def stage8_inputs() -> Iterator[list[tuple[Sequence[Pair], Config, ModuleMap, Sequence[FileDiff]]]]:
    """While open, what each `pipeline.check` hands stage 8 (as `align_grid.capturing_pairs`
    does, with the module map and the diffs too)."""
    got: list[tuple[Sequence[Pair], Config, ModuleMap, Sequence[FileDiff]]] = []

    def capture(
        pairs: Sequence[Pair],
        store: Store,
        config: Config,
        module_map: ModuleMap,
        diffs: Sequence[FileDiff] = (),
    ) -> tuple[Finding, ...]:
        got.append((tuple(pairs), config, module_map, diffs))
        return merge_emit(pairs, store, config, module_map, diffs)

    with patch.object(pipeline, "merge_emit", capture):
        yield got


def finding_row(f: Finding) -> list[Any]:
    new, match = f.new_unit, f.match_unit
    return [
        [new.file, new.symbol, str(new.level)],
        [match.file, match.symbol, str(match.level)],
        f.scores.embedding_cosine,
        f.proof is not None,
    ]


def findings_at(
    pairs: Sequence[Pair], config: Config, module_map: ModuleMap, diffs: Sequence[FileDiff]
) -> Doc:
    """Stage 8's findings from the pairs proven or at or over each cut of `CUTS`: the rows at
    the lowest cut, and for each cut the indexes of the rows it gives (a finding's units can
    change with the cut, as the widest pair of its merge group does)."""
    rows: list[list[Any]] = []
    index: dict[str, int] = {}
    per_cut: dict[str, list[int]] = {}
    for cut in CUTS:
        kept = [
            p
            for p in pairs
            if p.proof is not None
            or (p.scores.embedding_cosine is not None and p.scores.embedding_cosine >= cut)
        ]
        ids = []
        for f in merge_emit(kept, NoStore(), config, module_map, diffs):  # type: ignore[arg-type]
            row = finding_row(f)
            key = repr(row)
            if key not in index:
                index[key] = len(rows)
                rows.append(row)
            ids.append(index[key])
        per_cut[f"{cut:.2f}"] = ids
    return {"rows": rows, "at": per_cut}


def capture(project: str, work: Path, out: Path) -> None:
    work = work.resolve()
    if ROOT in work.parents or work == ROOT:
        raise SystemExit("WORK must be outside this working tree")
    _, pairs, _ = reference()
    checks = committed_checks(pairs, project)
    clone, data = work / project / "clone", work / project / "data"
    if data.exists():
        raise SystemExit(f"{data} holds an earlier run; delete it, so each index is timed")
    clone.mkdir(parents=True, exist_ok=True)
    if not (clone / ".git").exists():
        subprocess.run(["git", "init", "--quiet", str(clone)], check=True)
    url = REMOTES[project]
    reachable = [c for c in checks if all(fetched(clone, url, sha) for sha in c)]
    doc: Doc = {
        "entry": ENTRY,
        "project": project,
        "cpus": os.cpu_count(),
        "unreachable": [list(c) for c in checks if c not in reachable],
        "checks": [],
    }
    embedder = pipeline.make_embedder(config_for(project, clone, reachable[0][0]))
    doc["embedder"] = embedder.identity
    repo, parser = pipeline.make_repo(clone), pipeline.make_parser()
    for base, head in reachable:
        # One index and store per check: the experiments' index holds one build
        each = data / head[:10]
        index = pipeline.make_index(each)
        with closing(pipeline.make_store(each)) as store:
            config = config_for(project, clone, base)
            started = time.perf_counter()
            info = ensure_build(repo, base, config, index, store, embedder, parser)
            index_s = time.perf_counter() - started
            started = time.perf_counter()
            with stage8_inputs() as got:
                result = pipeline.check(repo, parser, embedder, index, store, config, base, head)
            check_s = time.perf_counter() - started
            row: Doc = {
                "base": base,
                "head": head,
                "source_roots": list(config.source_roots),
                "index_seconds": round(index_s, 1),
                "check_seconds": round(check_s, 1),
                "index_units": info.functions + info.blocks,
                "counts": dict(result.counts),
                "failure": None if result.failure is None else str(result.failure),
                "pairs": 0,
                "new_units": [],
                "findings": {"rows": [], "at": {}},
            }
            if got:
                ps, cfg, module_map, diffs = got[0]
                row["pairs"] = len(ps)
                row["new_units"] = sorted(
                    {(p.new.file, p.new.symbol, str(p.new.level)) for p in ps}
                )
                row["findings"] = findings_at(ps, cfg, module_map, diffs)
            doc["checks"].append(row)
            write_json(out, doc)  # after every check, so a stopped run keeps what it has
            print(
                f"{project} {head[:10]}: index {index_s:.0f}s, check {check_s:.0f}s,"
                f" {row['pairs']} pairs",
                file=sys.stderr,
            )
    write_json(out, doc)


# --- score ---------------------------------------------------------------------------------


def functions(m: Any, a: Sequence[str], b: Sequence[str]) -> frozenset[tuple[str, str]]:
    """A pair of units as its two functions, (file, function), in no order."""
    return frozenset({(a[0], m.function_of(a[1])), (b[0], m.function_of(b[1]))})


def score(captures: Sequence[Path], out: Path) -> None:
    m, pairs, planted = reference()
    docs = [read_json(p) for p in captures]
    by_check: dict[tuple[str, str, str], Doc] = {}
    for d in docs:
        for c in d["checks"]:
            if c["failure"] is None:
                by_check[(d["project"], c["base"], c["head"])] = c
    # The reference, per covered check: each saved run's findings (for the count, the median
    # over the check's runs), and the labelled copies any run of it showed.
    runs: dict[tuple[str, str, str], dict[str, set[str]]] = defaultdict(lambda: defaultdict(set))
    copies: dict[str, Doc] = {}
    not_copies: dict[str, Doc] = {}
    ref_new: dict[tuple[str, str, str], set[tuple[str, ...]]] = defaultdict(set)
    for p in pairs.values():
        for o in p["occ"]:
            check = (o["project"], o["base"], o["head"])
            if o["snapshot"] or check not in by_check:
                continue
            if not o["proof"] and o["cosine"] < REFERENCE_CUT:
                continue
            runs[check][o["run"]].add(p["key"])
            ref_new[check].add(tuple(o["new"]))
            if p["label"] is None:
                continue
            side = copies if p["label"] else not_copies
            entry = side.setdefault(
                p["key"],
                {
                    "key": p["key"],
                    "project": p["project"],
                    "planted": p["key"] in planted,
                    "proven": True,
                    "functions": functions(m, o["new"], o["match"]),
                    "checks": set(),
                },
            )
            entry["proven"] = entry["proven"] and bool(o["proof"])
            entry["checks"].add(check)

    def shown(check: tuple[str, str, str], cut: float) -> list[list[Any]]:
        f = by_check[check]["findings"]
        return [f["rows"][i] for i in f["at"][f"{cut:.2f}"]]

    def kept(entry: Doc, cut: float) -> bool:
        """True when, in every covered check that showed the pair, a finding at `cut` is on
        the same two functions."""
        return all(
            any(functions(m, r[0], r[1]) == entry["functions"] for r in shown(c, cut))
            for c in entry["checks"]
        )

    projects = sorted({c[0] for c in by_check})
    ref_count = {
        c: statistics.median(len(keys) for keys in runs[c].values()) if c in runs else 0
        for c in by_check
    }
    route = [e for e in copies.values() if not e["proven"]]
    proven = [e for e in copies.values() if e["proven"]]

    def at(cut: float) -> Doc:
        per: dict[str, Doc] = {}
        for name in projects:
            checks = [c for c in by_check if c[0] == name]
            mine = [e for e in route if e["project"] == name]
            per[name] = {
                "findings": sum(len(shown(c, cut)) for c in checks),
                "reference_findings": sum(ref_count[c] for c in checks),
                "copies": len(mine),
                "copies_kept": sum(1 for e in mine if kept(e, cut)),
                "proven_copies": sum(1 for e in proven if e["project"] == name),
                "proven_copies_kept": sum(
                    1 for e in proven if e["project"] == name and kept(e, cut)
                ),
                "not_copies": sum(1 for e in not_copies.values() if e["project"] == name),
                "not_copies_shown": sum(
                    1 for e in not_copies.values() if e["project"] == name and kept(e, cut)
                ),
            }
        keys = next(iter(per.values())).keys() if per else ()
        pooled = {k: sum(d[k] for d in per.values()) for k in keys}
        return {"cut": cut, **pooled, "projects": per}

    grid = [at(c) for c in CUTS]

    def holds(row: Doc) -> bool:
        return bool(
            row["copies_kept"] >= COPIES_SHARE * row["copies"] - 1e-9
            and row["findings"] <= FINDINGS_FACTOR * row["reference_findings"] + 1e-9
        )

    matched = next((r for r in grid if r["findings"] <= r["reference_findings"]), None)
    covered_new = sum(
        1
        for c, units in ref_new.items()
        for u in units
        if list(u) in [list(x) for x in by_check[c]["new_units"]]
    )
    result = {
        "entry": ENTRY,
        "rule": (
            f"a cut holds when it keeps at least {COPIES_SHARE:.0%} of the reference's"
            f" cosine-route labelled copies and shows at most {FINDINGS_FACTOR} times its findings"
        ),
        "holds": {f"{c:.2f}": holds(next(r for r in grid if r["cut"] == c)) for c in RULE_CUTS},
        "matched_cut": matched,
        "grid": grid,
        "lost_copies": {
            f"{c:.2f}": sorted(e["key"] for e in route + proven if not kept(e, c))
            for c in RULE_CUTS
        },
        "checks": {
            "covered": len(by_check),
            "failed": [
                [d["project"], c["head"], c["failure"]]
                for d in docs
                for c in d["checks"]
                if c["failure"] is not None
            ],
            "unreachable": [[d["project"], *u] for d in docs for u in d["unreachable"]],
        },
        "reference_new_units": {
            "total": sum(len(u) for u in ref_new.values()),
            "in_capture": covered_new,
        },
        "per_check": [
            {
                "project": c[0],
                "head": c[2],
                "reference_findings": ref_count[c],
                "reference_runs": len(runs[c]) if c in runs else 0,
                **{f"findings_{k:.2f}": len(shown(c, k)) for k in (0.70, *RULE_CUTS)},
                "index_seconds": by_check[c]["index_seconds"],
                "check_seconds": by_check[c]["check_seconds"],
                "index_units": by_check[c]["index_units"],
            }
            for c in sorted(by_check)
        ],
        "embedders": sorted({d["embedder"] for d in docs}),
        "cpus": sorted({d["cpus"] for d in docs}),
    }
    write_json(out, result)


def main() -> None:
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("capture")
    c.add_argument("project", choices=sorted(REMOTES))
    c.add_argument("work", type=Path)
    c.add_argument("out", type=Path)
    s = sub.add_parser("score")
    s.add_argument("captures", type=Path, nargs="+")
    s.add_argument("--out", type=Path, required=True)
    a = ap.parse_args()
    if a.cmd == "capture":
        capture(a.project, a.work, a.out)
    else:
        score(a.captures, a.out)


if __name__ == "__main__":
    main()
