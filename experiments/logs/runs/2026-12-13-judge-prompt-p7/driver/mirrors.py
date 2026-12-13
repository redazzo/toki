"""Draw M, the replay's deliberate mirrors, into `mirrors.json` (the p7 entry, "Precision set").

    uv run python experiments/logs/runs/2026-12-13-judge-prompt-p7/driver/mirrors.py \
        experiments/logs/runs/2026-12-12-judge-prompt-p6-trial-replay/replay.tar.gz

The replay archive is unpacked into a temporary folder, never into the repository. For every
check of its `p6` arm, every finding (shown, from `out/<project>/p6/<check>.json`, and saved,
from `saved-runs/<project>/p6/<check>/findings.json`, which also holds the `not_similar` ones:
D4) is a candidate when its two units have the same file name and symbol under different paths.
A candidate is kept when one of its units is `modified` by the check's diff: the diff, read in
the clone with toki's own stage 1 (`map_units`), changes some of the unit's lines, and the
base commit holds the unit (same file, symbol and level). Each candidate is written with each
unit's test, kept or dropped, and why.
"""

import json
import sys
import tarfile
import tempfile
from pathlib import Path
from typing import Any

from toki.adapters.git_repo import GitRepo
from toki.adapters.multi_parser import MultiParser
from toki.model import AdapterError, DiffUnits, Unit
from toki.ports import Parser, Repo
from toki.stages.map_units import map_units

HERE = Path(__file__).resolve().parent
RUN = HERE.parent
TRIALS = Path.home() / "Projects/trials"
# The replay's project names: the clone (a copy of the replay's, F2) and the config prefix.
PROJECTS = {
    "hono": ("hono", "hono"),
    "redis-py": ("redis-py", "redis-py-v4"),
    "tanstack-query": ("query", "query"),
    "toki": ("toki", "toki"),
}

Json = dict[str, Any]


def findings(replay: Path, project: str, check: str) -> tuple[list[Json], Json]:
    """The check's findings, shown and saved, each once, and its saved `run.json`."""
    saved = replay / "saved-runs" / project / "p6" / check
    by_id: dict[str, Json] = {}
    shown = json.loads((replay / "out" / project / "p6" / f"{check}.json").read_text())
    for f in shown.get("findings", []):
        by_id[f["finding_id"]] = {**f, "source": "shown"}
    for f in json.loads((saved / "findings.json").read_text())["findings"]:
        by_id.setdefault(f["finding_id"], {**f, "source": "saved"})
    return list(by_id.values()), json.loads((saved / "run.json").read_text())


def is_candidate(f: Json) -> bool:
    n, m = f["new_unit"], f["match_unit"]
    return bool(
        n["file"] != m["file"]
        and Path(n["file"]).name == Path(m["file"]).name
        and n["symbol"] == m["symbol"]
    )


def unit_test(unit: Json, diff: DiffUnits, repo: Repo, parser: Parser, base: str) -> Json:
    """Whether the check's diff modified `unit`: what it changed of it, and whether the base
    holds it."""
    same = [
        u
        for u in diff.units
        if u.file == unit["file"] and u.symbol == unit["symbol"] and u.level == unit["level"]
    ]
    touched: Unit | None = next(
        (u for u in same if u.lines.to_list() == unit["lines"]), same[0] if same else None
    )
    try:
        old = parser.parse(unit["file"], repo.read_file(base, unit["file"]))
        held = any(u.symbol == unit["symbol"] and u.level == unit["level"] for u in old)
    except AdapterError:  # the file is not in the base commit
        held = False
    changed = [r.to_list() for r in touched.changed_lines] if touched else []
    return {
        "in_diff": touched is not None,
        "changed_lines": changed,
        "stage1_change": touched.change.value if touched and touched.change else None,
        "base_holds": held,
        "modified": bool(changed) and held,
    }


def main(archive: Path) -> int:
    parser = MultiParser()
    checks: list[Json] = []
    with tempfile.TemporaryDirectory() as tmp:
        with tarfile.open(archive) as tar:
            tar.extractall(tmp, filter="data")
        replay = Path(tmp) / "replay"
        for project, (clone_name, config) in PROJECTS.items():
            clone = TRIALS / clone_name
            repo = GitRepo(clone)
            for out in sorted((replay / "out" / project / "p6").glob("check-*.json")):
                fs, run = findings(replay, project, out.stem)
                candidates = [f for f in fs if is_candidate(f)]
                if not candidates:
                    continue
                base, head = run["base"], run["head"]
                diff = map_units(repo, parser, base, head)
                pairs = []
                for f in candidates:
                    new = unit_test(f["new_unit"], diff, repo, parser, base)
                    match = unit_test(f["match_unit"], diff, repo, parser, base)
                    kept = new["modified"] or match["modified"]
                    pairs.append(
                        {
                            "finding_id": f["finding_id"],
                            "source": f["source"],
                            "p6_verdict": f["verdict"],
                            "new_unit": f["new_unit"],
                            "match_unit": f["match_unit"],
                            "new_test": new,
                            "match_test": match,
                            "kept": kept,
                            "reason": reason(new, match),
                        }
                    )
                checks.append(
                    {
                        "project": project,
                        "check": out.stem,
                        "clone": str(clone),
                        "config": config,
                        "base": base,
                        "head": head,
                        "pairs": pairs,
                        "in_m": any(p["kept"] for p in pairs),
                    }
                )
    doc = {
        "entry": "experiments/logs/2026-12-13-judge-prompt-p7.md",
        "archive": str(archive.relative_to(RUN.parents[3])),
        "rule": (
            "same file name and symbol, different paths; kept when the check's diff modified "
            "one of the two units (changes some of its lines, and the base commit holds it)"
        ),
        "checks": checks,
    }
    (RUN / "mirrors.json").write_text(json.dumps(doc, indent=1) + "\n")
    kept = sum(p["kept"] for c in checks for p in c["pairs"])
    total = sum(len(c["pairs"]) for c in checks)
    m_checks = sum(c["in_m"] for c in checks)
    print(f"{total} candidates in {len(checks)} checks; {kept} kept in {m_checks} checks")
    return 0


def reason(new: Json, match: Json) -> str:
    def why(side: str, t: Json) -> str:
        if t["modified"]:
            return f"{side} modified"
        if not t["in_diff"]:
            return f"{side} not in the diff"
        return f"{side} in the diff but not in the base commit (added)"

    return "; ".join((why("new", new), why("match", match)))


if __name__ == "__main__":
    sys.exit(main(Path(sys.argv[1]).resolve()))
