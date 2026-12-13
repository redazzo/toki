"""Gather the p7 test's outputs into one table of pairs for scoring (the entry's Metrics).

    uv run python experiments/logs/runs/2026-12-13-judge-prompt-p7/driver/score.py OUT.json

Reads every job's exports under `../out/`, unpacked from `../out.tar.gz`
(`run/findings.json`, with the `not_similar` findings; `events.json`, with stage 8's
`dropped_by_guardrail` events; `verdicts.json`) and,
per check, the check's diff in the clone with toki's own stage 1 (`map_units`), to say which
units the diff `modified` and so which lines `p7` marked (`marked_lines`). An uncommitted item
(R1, K1, K2) is read as its fix's commit in `~/Projects/trials/redis-py`, whose diff its
working tree holds byte for byte (F3), so its line numbers are the same.

A pair stage 8 dropped is in no finding, so its judgement is found in the job's verdict rows
by its verdict-cache key (`verdict_key`), rebuilt from both units' code and places: the new
unit from stage 1, the match from stage 1 when the diff touched it, else from the base commit
(the index). Each finding's key is rebuilt the same way, as a check on the method.

It writes one JSON document (give a path outside the repository: it quotes the judge's text):
per job, every pair, shown, `not_similar` or dropped, with both units, which of them is
marked, its verdict, `proposed_change` and `reasoning`; and for O, the first run's pairs of
both arms that have a marked unit, joined on their units. It decides no claim: the false
lacks and false flips are read by hand against the code (`../scoring.md`).
"""

import json
import re
import sys
from pathlib import Path
from typing import Any

from toki.adapters.git_repo import GitRepo
from toki.adapters.multi_parser import MultiParser
from toki.model import AdapterError, Change, DiffUnits, Unit, marked_lines, place_of, verdict_key
from toki.ports import Parser, Repo
from toki.stages.map_units import map_units

HERE = Path(__file__).resolve().parent
RUN = HERE.parent
OUT = RUN / "out"
REDIS = Path.home() / "Projects/trials/redis-py"
MARKING = {"p6": False, "p7": True}  # whether the arm's prompt marks lines (its cache key)

Json = dict[str, Any]
Key = tuple[str, str, str]

# A dropped pair's label, as stage 8 writes it: `file:symbol:level:start-end ~ ...`.
_LABEL = re.compile(r"^(\S+?):(\S+):(function|block):(\d+)-(\d+)$")


def unit_key(unit: Json) -> Key:
    return (unit["file"], unit["symbol"], unit["level"])


class Check:
    """One check's diff (stage 1) and its base commit's units, read on demand."""

    def __init__(self, repo: Repo, parser: Parser, base: str, head: str) -> None:
        self.repo, self.parser, self.base = repo, parser, base
        diff: DiffUnits = map_units(repo, parser, base, head)
        self.diff = {(u.file, u.symbol, u.level.value): u for u in diff.units}
        self._base: dict[str, dict[Key, Unit]] = {}

    def marks(self) -> dict[Key, list[list[int]]]:
        """Each `modified` unit's changed lines: what `p7` marks in it."""
        return {
            k: [r.to_list() for r in u.changed_lines]
            for k, u in self.diff.items()
            if u.change is Change.MODIFIED and u.changed_lines
        }

    def unit(self, ref: Json) -> Unit | None:
        """The unit a finding names: the diff's, else the base commit's (the index's)."""
        key = unit_key(ref)
        if key in self.diff:
            return self.diff[key]
        if ref["file"] not in self._base:
            try:
                units = self.parser.parse(ref["file"], self.repo.read_file(self.base, ref["file"]))
            except AdapterError:
                units = []
            self._base[ref["file"]] = {place_of(u): u for u in units}
        return self._base[ref["file"]].get(key)

    def key(self, new_ref: Json, match_ref: Json, marking: bool, proof: str | None) -> str | None:
        new, match = self.unit(new_ref), self.unit(match_ref)
        if new is None or match is None:
            return None
        marked = (marked_lines(new), marked_lines(match)) if marking else None
        places = (place_of(new), place_of(match))
        return verdict_key(new.code, match.code, places, proof=proof, marked=marked)


def check_of(job: Json) -> tuple[Path, str, str]:
    """The clone and the commits whose diff the job checked."""
    if job["commits"]:
        base, head = job["commits"]
        return Path(job["clone"]), base, head
    fix = job["fix"]
    return REDIS, f"{fix}^", fix


def dropped(events: list[Json]) -> list[Json]:
    """Stage 8's drops: the guardrail and both units."""
    out = []
    for e in events:
        data = e["data"]
        if data.get("outcome") != "dropped_by_guardrail":
            continue
        rule, _, label = data["detail"].partition(": ")
        units = []
        for side in label.split(" ~ "):
            m = _LABEL.match(side.strip())
            if m is None:
                raise ValueError(f"unreadable label: {label}")
            f, sym, level, a, b = m.groups()
            units.append({"file": f, "symbol": sym, "level": level, "lines": [int(a), int(b)]})
        out.append({"finding_id": data["finding_id"], "rule": rule, "units": units})
    return out


def pair_row(marks: dict[Key, list[list[int]]], n: Json, m: Json, judgement: Json | None) -> Json:
    j = judgement or {}
    return {
        "new": n,
        "match": m,
        "new_marked": marks.get(unit_key(n), []),
        "match_marked": marks.get(unit_key(m), []),
        "verdict": j.get("verdict"),
        "confidence": j.get("confidence"),
        "proposed_change": j.get("proposed_change"),
        "reasoning": j.get("reasoning"),
    }


def job_pairs(folder: Path, arm: str, check: Check) -> Json:
    """One job's pairs: its findings (shown or `not_similar`) and its drops."""
    saved = json.loads((folder / "run/findings.json").read_text())
    events = json.loads((folder / "events.json").read_text())
    verdicts = json.loads((folder / "verdicts.json").read_text())
    rows = {v["pair_fingerprint"]: v["judgement"] for v in verdicts}
    marks = check.marks()
    pairs, keys_ok, keys_missed = [], 0, 0
    for f in saved["findings"]:
        n, m = f["new_unit"], f["match_unit"]
        proof = f["proof"]["form"] if f["proof"] else None
        key = check.key(n, m, MARKING[arm], proof)
        hit = rows.get(key) if key else None
        if hit is not None and hit.get("verdict") == f["verdict"]:
            keys_ok += 1
        else:
            keys_missed += 1
        row = pair_row(marks, n, m, f)
        row |= {
            "finding_id": f["finding_id"],
            "stage8": "shown" if f["verdict"] != "not_similar" else "not_similar",
            "matched_ranges": f["matched_ranges"],
            "proof": proof,
        }
        pairs.append(row)
    for x in dropped(events):
        n, m = x["units"]
        key = check.key(n, m, MARKING[arm], None)
        row = pair_row(marks, n, m, rows.get(key) if key else None)
        row |= {"finding_id": x["finding_id"], "stage8": f"dropped: {x['rule']}"}
        pairs.append(row)
    return {
        "status": saved["status"],
        "base": saved["base"],
        "head": saved["head"],
        "verdict_rows": len(rows),
        "finding_keys_found": keys_ok,
        "finding_keys_missed": keys_missed,
        "pairs": pairs,
    }


def main(dest: Path) -> int:
    jobs = json.loads((OUT / "jobs.json").read_text())
    parser = MultiParser()
    checks: dict[tuple[Path, str, str], Check] = {}
    doc: Json = {"jobs": {}, "marked": {}, "o_join": {}}
    for job in jobs:
        where = check_of(job)
        if where not in checks:
            clone, base, head = where
            checks[where] = Check(GitRepo(clone), parser, base, head)
        item = job["key"].split("/")[0]
        doc["marked"][item] = {":".join(k): v for k, v in checks[where].marks().items()}
        doc["jobs"][job["key"]] = job_pairs(OUT / job["key"], job["arm"], checks[where])
    for item in sorted(doc["marked"]):
        firsts = {arm: doc["jobs"].get(f"{item}/{arm}/run1") for arm in MARKING}
        joined: dict[str, Json] = {}
        for arm, job_doc in firsts.items():
            for p in job_doc["pairs"] if job_doc else []:
                if not (p["new_marked"] or p["match_marked"]):
                    continue
                key = " ~ ".join(":".join(unit_key(p[s])) for s in ("new", "match"))
                joined.setdefault(key, {})[arm] = {
                    k: p[k] for k in ("verdict", "stage8", "proposed_change", "reasoning")
                }
        doc["o_join"][item] = joined
    dest.write_text(json.dumps(doc, indent=1) + "\n")
    n = sum(len(j) for j in doc["o_join"].values())
    found = sum(j["finding_keys_found"] for j in doc["jobs"].values())
    missed = sum(j["finding_keys_missed"] for j in doc["jobs"].values())
    print(f"{len(doc['jobs'])} jobs; {n} first-run pairs with a marked unit; -> {dest}")
    print(f"finding keys rebuilt: {found} found in the verdict rows, {missed} not")
    return 0


if __name__ == "__main__":
    sys.exit(main(Path(sys.argv[1]).resolve()))
