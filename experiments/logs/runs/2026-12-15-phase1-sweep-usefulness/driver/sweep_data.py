"""The sweep usefulness entry's scoring of the sweeps
(experiments/logs/2026-12-15-phase1-sweep-usefulness.md): no model, embedder or git call. A
one-off driver, kept as it ran. It reads only this run folder.

    sweep_data.py recall OUT
    sweep_data.py sample OUT

`recall` reads ground-truth.json, every sweep-<case>-r<run>.json.gz and sweep-times.tsv, and
writes for each case and run the report's volume (groups by layer and level, units in scope,
exit code, wall time), the groups that hit the case's target with their rank, and for each case
the agreement of its two runs by group id. A group hits a target when two different members
overlap two different sides of it: the same file, at least one line in common.

`sample` draws the user's review sample (D3) from the run-1 reports of one commit per
repository (SAMPLE_CASES), stratified by repository and layer, with a fixed seed.
"""

from __future__ import annotations

import argparse
import gzip
import json
import random
from collections import Counter
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parents[1]
RUNS = (1, 2)
SAMPLE_CASES = {"hono": "E1", "redis-py": "L1", "toki": "L2"}  # one commit per repository
SAMPLE_SIZE = 100
SAMPLE_SEED = 20261215
LAYER_MIN = 3  # each layer of a repository gets at least this many, when it has them
LAYERS = ("copies", "near_copies")


def report(case: str, run: int) -> dict[str, Any] | None:
    path = HERE / f"sweep-{case}-r{run}.json.gz"
    if not path.exists():
        return None
    with gzip.open(path, "rt", encoding="utf-8") as f:
        data: dict[str, Any] = json.load(f)
    return data


def overlaps(member: dict[str, Any], side: dict[str, Any]) -> bool:
    lo, hi = member["lines"]
    s_lo, s_hi = side["lines"]
    return bool(member["file"] == side["file"] and lo <= s_hi and s_lo <= hi)


def hits(group: dict[str, Any], sides: list[dict[str, Any]]) -> bool:
    """Two different members on two different sides."""
    cover = [{j for j, s in enumerate(sides) if overlaps(m, s)} for m in group["members"]]
    return any(
        a != b
        for i, ca in enumerate(cover)
        for k, cb in enumerate(cover)
        if i != k
        for a in ca
        for b in cb
    )


def times() -> dict[tuple[str, int], dict[str, Any]]:
    path = HERE / "sweep-times.tsv"
    out: dict[tuple[str, int], dict[str, Any]] = {}
    if path.exists():
        for line in path.read_text(encoding="utf-8").splitlines():
            case, run, rc, wall, left = line.split("\t")
            out[(case, int(run))] = {"exit": int(rc), "wall_s": int(wall), "clone": left}
    return out


def roll_up_index(data: dict[str, Any], group_id: str) -> int | None:
    for i, finding in enumerate(data.get("roll_up", {}).get("findings", []), 1):
        if group_id in finding["groups"]:
            return i
    return None


def recall(out: Path) -> None:
    truth = json.loads((HERE / "ground-truth.json").read_text(encoding="utf-8"))
    timed = times()
    cases: list[dict[str, Any]] = []
    for target in truth["targets"]:
        case = target["case"]
        runs: list[dict[str, Any]] = []
        ids: dict[int, set[str]] = {}
        for run in RUNS:
            data = report(case, run)
            entry: dict[str, Any] = {"run": run, **timed.get((case, run), {})}
            if data is None:
                runs.append({**entry, "report": None})
                continue
            groups = data.get("groups", [])
            ids[run] = {g["group_id"] for g in groups}
            found = [
                {
                    "group_id": g["group_id"],
                    "rank": rank,
                    "rank_in_layer": 1
                    + sum(1 for h in groups[: rank - 1] if h["layer"] == g["layer"]),
                    "roll_up_finding": roll_up_index(data, g["group_id"]),
                    "layer": g["layer"],
                    "level": g["level"],
                    "best_cosine": g["best_cosine"],
                    "members_on_sides": [
                        [m["file"], m["symbol"], m["lines"]]
                        for m in g["members"]
                        if any(overlaps(m, s) for s in target["sides"])
                    ],
                }
                for rank, g in enumerate(groups, 1)
                if hits(g, target["sides"])
            ]
            levels = Counter(f"{g['layer']} {g['level']}" for g in groups)
            runs.append(
                {
                    **entry,
                    "report": f"sweep-{case}-r{run}.json.gz",
                    "status": data.get("status"),
                    "commit": data.get("commit"),
                    "config_version": data.get("config_version"),
                    "in_scope": data.get("in_scope"),
                    "groups": len(groups),
                    "by_layer_level": dict(sorted(levels.items())),
                    "roll_up_findings": len(data.get("roll_up", {}).get("findings", [])),
                    "hits": found,
                    "best_rank": min((f["rank"] for f in found), default=None),
                }
            )
        both = ids.get(1, set()) & ids.get(2, set())
        either = ids.get(1, set()) | ids.get(2, set())
        cases.append(
            {
                "case": case,
                "kind": target["kind"],
                "commit": target["commit"],
                "runs": runs,
                "listed_in_both": all(r.get("hits") for r in runs),
                "agreement": {
                    "both": len(both),
                    "only_r1": len(ids.get(1, set()) - both),
                    "only_r2": len(ids.get(2, set()) - both),
                    "jaccard": round(len(both) / len(either), 4) if either else None,
                },
            }
        )
    out.write_text(json.dumps({"cases": cases}, indent=1) + "\n", encoding="utf-8")


def allocate(counts: dict[str, dict[str, int]]) -> dict[str, dict[str, int]]:
    """SAMPLE_SIZE split over repositories as evenly as their sizes allow (smallest first,
    the rest to the larger), then over a repository's layers in proportion to their counts
    (largest remainder), each layer at least min(its count, LAYER_MIN)."""
    left = SAMPLE_SIZE
    order = sorted(counts, key=lambda r: (sum(counts[r].values()), r))
    per_repo: dict[str, int] = {}
    for i, repo in enumerate(order):
        per_repo[repo] = min(sum(counts[repo].values()), left // (len(order) - i))
        left -= per_repo[repo]
    out: dict[str, dict[str, int]] = {}
    for repo, n in per_repo.items():
        total = sum(counts[repo].values())
        quota = {la: n * counts[repo][la] / total if total else 0.0 for la in LAYERS}
        take = {la: int(quota[la]) for la in LAYERS}
        for la in sorted(LAYERS, key=lambda la: quota[la] - take[la], reverse=True):
            if sum(take.values()) < n:
                take[la] += 1
        for la in LAYERS:
            floor = min(counts[repo][la], LAYER_MIN)
            other = LAYERS[1 - LAYERS.index(la)]
            while take[la] < floor and take[other] > min(counts[repo][other], LAYER_MIN):
                take[la] += 1
                take[other] -= 1
        out[repo] = take
    return out


def sample(out: Path) -> None:
    by_stratum: dict[tuple[str, str], list[tuple[int, dict[str, Any]]]] = {}
    for repo, case in SAMPLE_CASES.items():
        data = report(case, 1)
        if data is None:
            raise SystemExit(f"sweep-{case}-r1.json.gz missing")
        for la in LAYERS:
            by_stratum[(repo, la)] = []
        for rank, g in enumerate(data["groups"], 1):
            by_stratum[(repo, g["layer"])].append((rank, g))
    counts = {r: {la: len(by_stratum[(r, la)]) for la in LAYERS} for r in SAMPLE_CASES}
    plan = allocate(counts)
    rng = random.Random(SAMPLE_SEED)
    drawn: list[dict[str, Any]] = []
    for repo in SAMPLE_CASES:  # a fixed order, so the seed gives one sample
        for la in LAYERS:
            pool = by_stratum[(repo, la)]
            for rank, g in sorted(rng.sample(pool, plan[repo][la]), key=lambda x: x[0]):
                drawn.append(
                    {"repo": repo, "case": SAMPLE_CASES[repo], "layer": la}
                    | {"rank": rank, "group": g}
                )
    out.write_text(
        json.dumps(
            {
                "seed": SAMPLE_SEED,
                "frame": {r: f"sweep-{c}-r1.json.gz" for r, c in SAMPLE_CASES.items()},
                "population": counts,
                "allocation": plan,
                "groups": drawn,
            },
            indent=1,
        )
        + "\n",
        encoding="utf-8",
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("command", choices=("recall", "sample"))
    parser.add_argument("out", type=Path)
    args = parser.parse_args()
    if args.command == "recall":
        recall(args.out)
    else:
        sample(args.out)


if __name__ == "__main__":
    main()
