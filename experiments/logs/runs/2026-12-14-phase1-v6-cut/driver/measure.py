"""v6's cut on saved runs (experiments/logs/2026-12-14-phase1-v6-cut.md): no judge, model or
embedder call. A one-off driver, kept as it ran.

    measure.py collect PAIRS_OUT
    measure.py todo PAIRS TODO_OUT
    measure.py score PAIRS READS SCORE_OUT

`collect` reads every source's saved check runs (homes in place, archives in memory) and
writes each result as an occurrence: project, units (file, symbol, level), cosine, proof,
verdict, and the answers recorded for it; plus the labels from earlier hand reads. `todo`
lists the distinct pairs the entry's rule 4 and 5 send to a hand read. `score` applies the
labels and the reads, and counts every cut.
"""

from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import random
import re
import sqlite3
import sys
import tarfile
from collections import defaultdict
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[5]
LOGS = ROOT / "experiments" / "logs" / "runs"
HOME = Path.home() / ".local" / "share" / "toki"
INSTRUCTED = "/last+instruct-30efc0352efa0305"
CUTS = [round(0.70 + 0.01 * i, 2) for i in range(11)]
RULE_CUTS = [c for c in CUTS if c <= 0.75]
READ_AT = 0.75
MAX_LOST = 2
SAMPLE_SEED = 20261214
SAMPLE_SIZE = 10

HOMES = {
    "trials": ["toki-f3746e12", "hono-35357456", "query-98c29e8f", "redis-py-302f1889"],
    "repeat": [
        "p6c-repeat/toki-27ada212",
        "p6c-repeat/hono-48ed7916",
        "p6c-repeat/query-c823f1e1",
        "p6c-repeat/redis-py-0e4a6594",
    ],
    "e2e": ["hono-86524a3d", "query-f7d3e2ac", "redis-py-cd365a4a"],
    "own": ["toki-7730a584"],
}
REPLAY = LOGS / "2026-12-12-judge-prompt-p6-trial-replay" / "replay.tar.gz"
P7 = LOGS / "2026-12-13-judge-prompt-p7" / "out.tar.gz"
PROJECTS = ("redis-py", "query", "hono", "toki")

# Rule 2's named pairs: (project, item, both units' functions), each side (file part, function).
# An empty file part matches any file.
NAMED: list[tuple[str, str, tuple[tuple[str, str], tuple[str, str]]]] = [
    ("redis-py", "R1", (("", "parse_client_list"), ("", "parse_client_info"))),
    ("hono", "R2", (("", "EventV1Processor.getHeaders"), ("", "EventV2Processor.getHeaders"))),
    ("hono", "R2", (("", "ALBProcessor.getHeaders"), ("", "EventV2Processor.getHeaders"))),
    ("query", "R3", (("react-query/", "useBaseQuery"), ("preact-query/", "useBaseQuery"))),
    ("redis-py", "R4", (("", "_RESP3Parser.read_response"), ("", "_RESP2Parser.read_response"))),
    (
        "redis-py",
        "K1",
        (
            ("redis/sentinel.py", "Sentinel.discover_master"),
            ("redis/asyncio/sentinel.py", "Sentinel.discover_master"),
        ),
    ),
    (
        "redis-py",
        "K2",
        (
            ("redis/client.py", "Pipeline._execute_pipeline"),
            ("redis/asyncio/client.py", "Pipeline._execute_pipeline"),
        ),
    ),
    (
        "redis-py",
        "E4",
        (
            ("redis/client.py", "PubSub.on_connect"),
            ("redis/asyncio/client.py", "PubSub.on_connect"),
        ),
    ),
    (
        "redis-py",
        "E4",
        (("redis/client.py", "PubSub.on_connect"), ("redis/client.py", "PubSub.on_connect")),
    ),
    (
        "redis-py",
        "E4",
        (
            ("redis/asyncio/client.py", "PubSub.on_connect"),
            ("redis/asyncio/client.py", "PubSub.on_connect"),
        ),
    ),
]


def project_of(name: str) -> str:
    for p in PROJECTS:
        if p in name:
            return p
    raise ValueError(f"no project in {name!r}")


def function_of(symbol: str) -> str:
    """The symbol without its sub-block suffix (`f.if@1.for@2` -> `f`)."""
    parts = symbol.split(".")
    while parts and "@" in parts[-1]:
        parts.pop()
    return ".".join(parts)


def unit(u: dict[str, Any]) -> list[str]:
    return [u["file"], u["symbol"], u["level"]]


def occurrences(
    source: str,
    project: str,
    run_name: str,
    run: dict[str, Any],
    found: dict[str, Any],
    answers: dict[str, Any],
) -> list[dict[str, Any]]:
    by_id = {a["finding_id"]: a for a in answers.get("findings", [])}
    out = []
    for f in found.get("findings", []):
        a = by_id.get(f["finding_id"], {})
        user = a.get("user") or {}
        llm = a.get("llm") or {}
        out.append(
            {
                "source": source,
                "project": project,
                "run": run_name,
                "config_version": run.get("config_version"),
                "base": run.get("base"),
                "head": run.get("head"),
                "snapshot": run.get("snapshot"),
                "finding_id": f["finding_id"],
                "new": unit(f["new_unit"]),
                "new_lines": f["new_unit"]["lines"],
                "match": unit(f["match_unit"]),
                "match_lines": f["match_unit"]["lines"],
                "cosine": (f.get("scores") or {}).get("embedding_cosine"),
                "proof": f.get("proof") is not None,
                "verdict": f.get("verdict"),
                "user_right": user.get("right"),
                "llm_decision": llm.get("decision"),
            }
        )
    return out


def store_embedders(store: Path) -> dict[str, set[str]]:
    con = sqlite3.connect(f"file:{store}?immutable=1", uri=True)
    try:
        rows = con.execute("select config_version, embedder from builds").fetchall()
    finally:
        con.close()
    out: dict[str, set[str]] = defaultdict(set)
    for version, embedder in rows:
        out[version].add(embedder)
    return out


def collect_home(source: str, name: str, report: dict[str, Any]) -> list[dict[str, Any]]:
    home = HOME / name
    project = project_of(name.split("/")[-1])
    occ: list[dict[str, Any]] = []
    for runs in sorted(home.glob("**/runs")):
        store = runs.parent / "data" / "store.sqlite"
        embedders = store_embedders(store) if store.exists() else {}
        for rd in sorted(p for p in runs.iterdir() if (p / "run.json").exists()):
            run = json.loads((rd / "run.json").read_text())
            tally = report.setdefault(f"{source}:{name}", defaultdict(int))
            tally["runs"] += 1
            if run.get("status") != "ok" or not (rd / "findings.json").exists():
                tally["not_ok"] += 1
                continue
            found = embedders.get(run.get("config_version") or "", set())
            if not found or not all(INSTRUCTED in e for e in found):
                tally["other_embedder"] += 1
                continue
            tally["used"] += 1
            fj = json.loads((rd / "findings.json").read_text())
            counts = fj.get("counts") or {}
            tally["pairs_judged"] += counts.get("pairs_judged", 0)
            tally["results"] += len(fj.get("findings", []))
            answers = (
                json.loads((rd / "answers.json").read_text())
                if (rd / "answers.json").exists()
                else {}
            )
            occ += occurrences(source, project, f"{name}/{rd.relative_to(home)}", run, fj, answers)
    return occ


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read_json(tar: tarfile.TarFile, member: str) -> dict[str, Any]:
    f = tar.extractfile(member)
    if f is None:
        raise ValueError(member)
    data: dict[str, Any] = json.loads(f.read())
    return data


def collect_archive(
    source: str, path: Path, pattern: str, report: dict[str, Any]
) -> list[dict[str, Any]]:
    occ: list[dict[str, Any]] = []
    tally = report.setdefault(f"{source}:{path.relative_to(ROOT)}", defaultdict(int))
    tally["sha256"] = sha256(path)
    with tarfile.open(path) as tar:
        names = set(tar.getnames())
        for member in sorted(n for n in names if re.fullmatch(pattern, n)):
            rd = member.rsplit("/", 1)[0]
            run = read_json(tar, f"{rd}/run.json")
            tally["runs"] += 1
            if run.get("status") != "ok":
                tally["not_ok"] += 1
                continue
            tally["used"] += 1
            fj = read_json(tar, member)
            counts = fj.get("counts") or {}
            tally["pairs_judged"] += counts.get("pairs_judged", 0)
            tally["results"] += len(fj.get("findings", []))
            answers = read_json(tar, f"{rd}/answers.json") if f"{rd}/answers.json" in names else {}
            project = project_of(str(run.get("config_version")) + " " + rd)
            occ += occurrences(source, project, f"{path.name}:{rd}", run, fj, answers)
    return occ


def review_labels() -> dict[str, dict[str, Any]]:
    """The p6 replay's hand reads, by finding id prefix (`f-` and 8 hex digits)."""
    labels: dict[str, dict[str, Any]] = {}
    with tarfile.open(REPLAY) as tar:
        for member in sorted(
            n for n in tar.getnames() if re.fullmatch(r"replay/review/verdicts-[A-Z]\.md", n)
        ):
            f = tar.extractfile(member)
            if f is None:
                continue
            for line in f.read().decode().splitlines():
                m = re.match(r"\|\s*(f-[0-9a-f]{8})\b[^|]*\|[^|]*\|[^|]*\|([^|]*)\|", line)
                if not m:
                    continue
                answer = re.sub(r"[^a-z]", "", m.group(2).strip().split(" ")[0].lower())
                copy = True if answer == "yes" else False if answer == "no" else None
                prev = labels.get(m.group(1))
                if prev is not None and prev["copy"] != copy:
                    copy = None  # two reads disagree: no label
                labels[m.group(1)] = {
                    "copy": copy,
                    "from": member.rsplit("/", 1)[1],
                    "same_job": m.group(2).strip(),
                }
    return labels


def write_pairs(out: Path, doc: dict[str, Any]) -> None:
    """`pairs.json`, gzipped when its name ends in `.gz` (it is over 4 MB as text)."""
    text = json.dumps(doc, indent=1) + "\n"
    if out.suffix == ".gz":
        out.write_bytes(gzip.compress(text.encode(), mtime=0))
    else:
        out.write_text(text)


def read_pairs(path: Path) -> dict[str, Any]:
    raw = path.read_bytes()
    doc: dict[str, Any] = json.loads(gzip.decompress(raw) if path.suffix == ".gz" else raw)
    return doc


def collect(out: Path) -> None:
    report: dict[str, Any] = {}
    occ: list[dict[str, Any]] = []
    for source, names in HOMES.items():
        for name in names:
            occ += collect_home(source, name, report)
    occ += collect_archive(
        "replay", REPLAY, r"replay/saved-runs/[^/]+/[^/]+/check-[^/]+/findings\.json", report
    )
    occ += collect_archive("p7", P7, r"out/[^/]+/[^/]+/run\d+/run/findings\.json", report)
    doc = {
        "entry": "experiments/logs/2026-12-14-phase1-v6-cut.md",
        "sources": {k: dict(v) for k, v in report.items()},
        "review_labels": review_labels(),
        "occurrences": occ,
    }
    write_pairs(out, doc)
    print(f"{len(occ)} occurrences from {len(report)} sources", file=sys.stderr)


def key_of(o: dict[str, Any]) -> str:
    a, b = sorted([":".join(o["new"]), ":".join(o["match"])])
    return f"{o['project']}|{a}~{b}"


def named_item(o: dict[str, Any]) -> str | None:
    sides = [(o["new"][0], function_of(o["new"][1])), (o["match"][0], function_of(o["match"][1]))]
    for project, item, (x, y) in NAMED:
        if project != o["project"]:
            continue
        for s, t in (sides, sides[::-1]):
            if x[0] in s[0] and s[1] == x[1] and y[0] in t[0] and t[1] == y[1]:
                return item
    return None


def distinct(doc: dict[str, Any]) -> dict[str, dict[str, Any]]:
    pairs: dict[str, dict[str, Any]] = {}
    for o in doc["occurrences"]:
        p = pairs.setdefault(key_of(o), {"key": key_of(o), "project": o["project"], "occ": []})
        p["occ"].append(o)
    review = doc["review_labels"]
    for p in pairs.values():
        occ = p["occ"]
        unproven = [o["cosine"] for o in occ if not o["proof"] and o["cosine"] is not None]
        p["min_unproven"] = min(unproven) if unproven else None
        p["hit"] = any(o["verdict"] != "not_similar" for o in occ)
        p["sources"] = sorted({o["source"] for o in occ})
        p["label"] = None
        p["label_from"] = None
        users = {o["user_right"] for o in occ if o["user_right"] is not None}
        reviews = [review[o["finding_id"][:10]] for o in occ if o["finding_id"][:10] in review]
        reviewed = {r["copy"] for r in reviews if r["copy"] is not None}
        item = next((i for i in (named_item(o) for o in occ) if i), None)
        decisions = {o["llm_decision"] for o in occ if o["llm_decision"]}
        if users:
            p["label"], p["label_from"] = (True in users), "user"
        elif len(reviewed) == 1:
            p["label"], p["label_from"] = reviewed.pop(), "p6-replay review"
        elif item:
            p["label"], p["label_from"] = True, f"named item {item}"
        elif decisions & {"reuse", "extract"}:
            p["label"], p["label_from"] = True, "agent decision"
    return pairs


def lost(p: dict[str, Any], cut: float) -> bool:
    return p["min_unproven"] is not None and p["min_unproven"] < cut


def todo(pairs_path: Path, out: Path) -> None:
    pairs = distinct(read_pairs(pairs_path))
    unlabelled = [p for p in pairs.values() if p["label"] is None and lost(p, READ_AT)]
    hits = sorted((p for p in unlabelled if p["hit"]), key=lambda p: p["key"])
    misses = sorted(p["key"] for p in unlabelled if not p["hit"])
    sample = random.Random(SAMPLE_SEED).sample(misses, min(SAMPLE_SIZE, len(misses)))
    by_key = {p["key"]: p for p in unlabelled}

    def brief(p: dict[str, Any]) -> dict[str, Any]:
        return {
            "key": p["key"],
            "min_unproven": p["min_unproven"],
            "verdicts": sorted({o["verdict"] for o in p["occ"]}),
            "where": sorted(
                {
                    (
                        o["source"],
                        o["base"] or "",
                        o["head"] or "",
                        o["snapshot"] or "",
                        str(o["new_lines"]),
                        str(o["match_lines"]),
                    )
                    for o in p["occ"]
                }
            ),
        }

    doc = {
        "rule_4_hits": [brief(p) for p in hits],
        "rule_5_sample": [brief(by_key[k]) for k in sample],
        "rule_5_population": len(misses),
    }
    out.write_text(json.dumps(doc, indent=1) + "\n")
    print(f"{len(hits)} hits to read; sample {len(sample)} of {len(misses)}", file=sys.stderr)


def score(pairs_path: Path, reads_path: Path, out: Path) -> None:
    doc = read_pairs(pairs_path)
    pairs = distinct(doc)
    reads = json.loads(reads_path.read_text())
    for key, r in reads.get("rule_4", {}).items():
        p = pairs[key]
        if p["label"] is not None:
            raise SystemExit(f"read of a labelled pair: {key}")
        p["label"], p["label_from"] = r["copy"], "hand read (rule 4)"
    missing = [
        p["key"] for p in pairs.values() if p["label"] is None and p["hit"] and lost(p, READ_AT)
    ]
    if missing:
        raise SystemExit(f"unread hits lost at {READ_AT}: {missing}")
    for p in pairs.values():
        if p["label"] is None and not p["hit"]:
            p["label_from"] = "judge not_similar (rule 5)"
    planted = set(reads.get("planted", []))

    def copies(
        ps: list[dict[str, Any]], cut: float, with_planted: bool = True
    ) -> list[dict[str, Any]]:
        return [
            p
            for p in ps
            if p["label"] is True and lost(p, cut) and (with_planted or p["key"] not in planted)
        ]

    allp = list(pairs.values())
    per_source: dict[str, Any] = {}
    for src in sorted({o["source"] for o in doc["occurrences"]}):
        occ = [o for o in doc["occurrences"] if o["source"] == src]
        rows = []
        for c in CUTS:
            dropped = [
                o for o in occ if not o["proof"] and o["cosine"] is not None and o["cosine"] < c
            ]
            rows.append(
                {
                    "cut": c,
                    "occurrences": len(occ),
                    "dropped": len(dropped),
                    "hits_lost": sum(1 for o in dropped if o["verdict"] != "not_similar"),
                }
            )
        per_source[src] = rows
    pooled = []
    for c in CUTS:
        pooled.append(
            {
                "cut": c,
                "distinct": len(allp),
                "dropped": sum(1 for p in allp if lost(p, c)),
                "hits_lost": sum(1 for p in allp if p["hit"] and lost(p, c)),
                "real_copies_lost": len(copies(allp, c)),
                "real_copies_lost_without_planted": len(copies(allp, c, with_planted=False)),
                "unlabelled_hits_lost": sum(
                    1 for p in allp if p["hit"] and p["label"] is None and lost(p, c)
                ),
                "lost_copies": [p["key"] for p in copies(allp, c)],
            }
        )
    chosen = max(c for c in RULE_CUTS if len(copies(allp, c)) <= MAX_LOST)
    real = sorted(
        (
            p
            for p in allp
            if p["label"] is True and p["min_unproven"] is not None and p["min_unproven"] < CUTS[-1]
        ),
        key=lambda p: p["min_unproven"],
    )
    sample = reads.get("rule_5_sample", {})
    result = {
        "entry": doc["entry"],
        "rule": f"highest cut in {RULE_CUTS} losing at most {MAX_LOST} distinct real copies",
        "chosen_cut": chosen,
        "pooled": pooled,
        "per_source": per_source,
        "real_copies_under_0.80": [
            {
                "key": p["key"],
                "min_unproven": round(p["min_unproven"], 4),
                "label_from": p["label_from"],
                "planted": p["key"] in planted,
            }
            for p in real
        ],
        "labels": {
            src: sum(1 for p in allp if p["label_from"] == src)
            for src in sorted({str(p["label_from"]) for p in allp})
        },
        "labelled_copies": sum(1 for p in allp if p["label"] is True),
        "rule_5_sample_copies": sum(1 for r in sample.values() if r["copy"]),
        "rule_5_sample_size": len(sample),
        "sources": doc["sources"],
    }
    out.write_text(json.dumps(result, indent=1) + "\n")
    print(f"chosen cut {chosen}", file=sys.stderr)


def main() -> None:
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("collect")
    c.add_argument("out", type=Path)
    t = sub.add_parser("todo")
    t.add_argument("pairs", type=Path)
    t.add_argument("out", type=Path)
    s = sub.add_parser("score")
    s.add_argument("pairs", type=Path)
    s.add_argument("reads", type=Path)
    s.add_argument("out", type=Path)
    a = ap.parse_args()
    if a.cmd == "collect":
        collect(a.out)
    elif a.cmd == "todo":
        todo(a.pairs, a.out)
    else:
        score(a.pairs, a.reads, a.out)


if __name__ == "__main__":
    main()
