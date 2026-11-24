"""Judges the function pairs that windows add to v1's (A8, D26).

    uv run --group models python -m experiments.fragment_judged [--judge OUT_DIR]

Without `--judge` no call is made: it prints the pairs per set, the mean a patch and the planned
calls. The rule, its readings and the sample: `logs/2026-11-25-fragment-judged.md`, "Question".
An attempt is written to `calls.json` before it starts and filled in after, so a rerun goes on
from it, if it finds the same pairs. Public target code only (ADR-0003, ADR-0007).
"""

import argparse
import json
import random
import sys
from collections.abc import Iterator, Mapping, Sequence
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, replace
from pathlib import Path
from threading import Lock

from experiments import fragment_built_check as fb
from experiments import fragment_options as fo
from experiments import fragment_retrieval as fr
from experiments.common import SEED, config_arg, emit
from experiments.e2_verdicts import ACTIONABLE
from experiments.judge_check import Row
from experiments.prompt_check import CALLS, UsageLimitError, _ask
from experiments.runner import Case, check_target, is_right, load_dataset
from experiments.target import REPO_ROOT
from yotadiff.adapters.claude_cli_judge import ClaudeCliJudge
from yotadiff.adapters.files import write_json
from yotadiff.model import Confidence, Level, LineRange, Pair, config_to_mapping
from yotadiff.ports import Judge

PLANTS = "fragments-v1 plants"  # of the 60 D8 (ii) cases: fragments-v2's bases
DECISIVE = (PLANTS, *fo.COST_SETS)
SETS = (*DECISIVE, fo.CONTROLS)
CAP = 600  # attempts, failed ones included
SAMPLE = 190  # pairs, when there are more: 570 calls, and 30 left for retries
TRIES = 3  # attempts per call
WORKERS = 4
UNFINISHED = "unfinished"
MIN_FOUND, MAX_WRONG, MAX_ADDED = 0.5, 0.05, 1.0


@dataclass(frozen=True, slots=True)
class Added:
    """A pair windows add on one patch; `set_name` is one of `SETS`."""

    id: str
    set_name: str
    case: Case
    pair: Pair

    @property
    def right(self) -> bool:
        return is_right(self.case, self.pair.new.ref, self.pair.match.ref)

    def located(self, call: fr.Doc) -> bool:
        """Whether the pair is right and one of the call's ranges lies on both copies."""
        new, match = self.pair.new.ref, self.pair.match.ref
        sides = [(LineRange(a, b), LineRange(c, d)) for a, b, c, d in call["ranges"]]
        return self.right and any(
            is_right(self.case, replace(new, lines=x), replace(match, lines=y)) for x, y in sides
        )


def added_pairs(built: fb.Built) -> list[Pair]:
    """The pairs of functions v1 has no function pair of (D22)."""
    v1 = {fb.functions(p) for p in built.v1 if p.new.level is Level.FUNCTION}
    new = [p for p in built.pairs if p.scores.window is not None and fb.functions(p) not in v1]
    return sorted(new, key=fb.functions)


def patches() -> Iterator[tuple[str, Case]]:
    edits = json.loads(fb.SETS["fragments-v2"].read_text(encoding="utf-8"))["cases"]
    bases = {c["base"] for c in edits}
    for raw, *texts in fr.case_rows(fr.DATASET, load_dataset(fr.DATASET)):
        plant, control = fr.plant_and_control(raw)
        if plant.id in bases:
            yield PLANTS, replace(plant, patch=texts[0])
        yield fo.CONTROLS, replace(control, patch=texts[1])
    for name in fo.COST_SETS:
        dataset = load_dataset(fr.DATASET.parent.parent / name / "dataset.json")
        check_target(dataset)
        for case in dataset.cases:
            yield name, case


def collect(h: fr.Harness) -> tuple[list[fr.Doc], list[Added]]:
    """Each patch run, with whether v1 alone has a right pair; and the pairs windows add."""
    ran: list[fr.Doc] = []
    found: list[Added] = []
    for name, case in patches():
        built = fb.run_patch(h, case.patch, f"{name} {case.id}")
        v1 = any(is_right(case, p.new.ref, p.match.ref) for p in built.v1)
        ran.append({"set": name, "id": case.id, "v1": v1})
        for i, p in enumerate(added_pairs(built), 1):
            found.append(Added(f"{name}/{case.id}/{i}", name, case, p))
    return ran, found


def count(ran: Sequence[fr.Doc], found: Sequence[Added]) -> fr.Doc:
    sets: fr.Doc = {}
    for name in SETS:
        mine = [a for a in found if a.set_name == name]
        n = sum(r["set"] == name for r in ran)
        sets[name] = {"patches": n, "pairs": len(mine), "mean": len(mine) / n if n else 0.0,
            "right_pairs": sum(a.right for a in mine),
            "patches_with_right": len({a.case.id for a in mine if a.right}),
            "v1_right": sum(r["v1"] for r in ran if r["set"] == name)}  # fmt: skip
    three = [sets[s] for s in fo.COST_SETS]
    total, n = sum(s["pairs"] for s in three), sum(s["patches"] for s in three)
    chosen = draw(found)
    return {"sets": sets, "mean_added": total / n, "calls_unsampled": CALLS * len(found),
        "judged": {s: sum(a.set_name == s for a in chosen) for s in SETS},
        "calls_planned": CALLS * len(chosen)}  # fmt: skip


def draw(found: Sequence[Added], size: int = SAMPLE, seed: int = SEED) -> list[Added]:
    """The pairs to judge: all, or `size` of them: the right pairs of the plants, which alone can
    hit, then the cost sets, which share the rest equally, a set with fewer pairs giving its rest
    to the others, then the controls with what is left (D30)."""
    if len(found) <= size:
        return list(found)
    rng = random.Random(seed)
    pools = {s: [a for a in found if a.set_name == s] for s in SETS}
    pools[PLANTS] = [a for a in pools[PLANTS] if a.right]
    order = sorted(fo.COST_SETS, key=lambda s: len(pools[s]))
    left, out = size, []
    for name, sharing in [(PLANTS, 1), *zip(order, (3, 2, 1), strict=True), (fo.CONTROLS, 1)]:
        out += rng.sample(pools[name], min(left // sharing, len(pools[name])))
        left = size - len(out)
    keep = {a.id for a in out}
    return [a for a in found if a.id in keep]


def is_limit(call: Mapping[str, object]) -> bool:
    return "limit" in str(call["error"] or "").lower()


def run_calls(items: Sequence[Added], judge: Judge, path: Path) -> list[fr.Doc]:
    """Fills in `path`: `CALLS` answers per pair, each tried `TRIES` times, at most `CAP`
    attempts in all. An attempt a stopped run left unfinished stays, and counts for the cap."""
    calls: list[fr.Doc] = json.loads(path.read_text()) if path.exists() else []
    lock = Lock()

    def work(job: tuple[Added, int]) -> None:
        item, n = job
        with lock:
            if len(calls) >= CAP or any(is_limit(c) for c in calls[start:]):
                return
            at = len(calls)
            calls.append({"pair": item.id, "n": n, "verdict": None, "error": UNFINISHED})
            write_json(path, calls)
        row = Row(item.set_name, item.case.id, item.right, 0.0, None, None, item.pair)
        answer = _ask(judge, row, item.id, n, judge.prompt_version)
        with lock:
            calls[at] = answer
            write_json(path, calls)
            print(len(calls), item.id, n, answer["verdict"], file=sys.stderr, flush=True)

    start = len(calls)
    while len(calls) < CAP and (todo := _todo(items, calls)):
        with ThreadPoolExecutor(WORKERS) as pool:
            list(pool.map(work, todo))
        if any(is_limit(c) for c in calls[start:]):
            raise UsageLimitError(next(c["error"] for c in calls[start:] if is_limit(c)))
    return calls


def _todo(items: Sequence[Added], calls: Sequence[fr.Doc]) -> list[tuple[Added, int]]:
    """The calls to ask, the first of every pair before any second one."""
    answered = {(c["pair"], c["n"]) for c in calls if c["verdict"] is not None}
    failed = [(c["pair"], c["n"]) for c in calls
              if c["verdict"] is None and c["error"] != UNFINISHED and not is_limit(c)]  # fmt: skip
    slots = [(a, n) for n in range(1, CALLS + 1) for a in items]
    return [s for s in slots if (k := (s[0].id, s[1])) not in answered and failed.count(k) < TRIES]


def verdicts(item: Added, calls: Sequence[fr.Doc]) -> fr.Doc:
    """One judged pair: `hit` and `wrong` by majority of 3 (readings 1 to 4)."""
    mine = [c for c in calls if c["pair"] == item.id and c["verdict"] is not None]
    flagged = [c for c in mine if c["verdict"] in ACTIONABLE]
    good = [c for c in flagged if c["usable"] and c["confidence"] == Confidence.HIGH.value]
    missing = CALLS - len(mine)
    return {
        "hit": 2 * sum(item.located(c) for c in good) > CALLS,
        "wrong": 2 * (sum(not item.located(c) for c in flagged) + missing) > CALLS,
        "missing": missing,
    }


def summarise(
    ran: Sequence[fr.Doc], found: Sequence[Added], judged: Sequence[Added], calls: Sequence[fr.Doc]
) -> fr.Doc:
    """D26's three parts, and the counts behind them by set."""
    counts = count(ran, found)
    rows = [(a, verdicts(a, calls)) for a in judged]
    sets: fr.Doc = counts["sets"]
    for name, c in sets.items():
        wrong = [v["wrong"] for a, v in rows if a.set_name == name]
        # A set with pairs but none judged counts them all as wrong.
        scaled = sum(wrong) * c["pairs"] / len(wrong) if wrong else c["pairs"]
        c |= {"wrong": sum(wrong), "wrong_scaled": scaled}
    hits = len({a.case.id for a, v in rows if a.set_name == PLANTS and v["hit"]})
    three = [sets[s] for s in fo.COST_SETS]
    wrong_share = sum(s["wrong_scaled"] for s in three) / sum(s["patches"] for s in three)
    parts = {
        "a": hits >= MIN_FOUND * sets[PLANTS]["patches"],
        "b": wrong_share <= MAX_WRONG + 1e-9,
        "c": counts["mean_added"] <= MAX_ADDED + 1e-9,
    }
    return {"passes": all(parts.values()), "parts": parts, "hits": hits,
        "wrong_share": wrong_share, "mean_added": counts["mean_added"],
        "attempts": len(calls), "missing": sum(v["missing"] for _, v in rows),
        "sets": sets, "pairs": {a.id: v for a, v in rows}}  # fmt: skip


def main(argv: Sequence[str] | None = None) -> int:
    a = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    a.add_argument("--judge", type=Path, metavar="OUT_DIR", help="call the judge")
    out: Path | None = a.parse_args(argv).judge
    v1 = config_arg(REPO_ROOT / "config/v1.toml")
    config = replace(
        v1, version="v1-fragment-judged", windows_enabled=True, window_threshold=fb.CUT
    )
    dataset = load_dataset(fr.DATASET)
    check_target(dataset)
    with fr.open_harness(dataset, config) as harness:
        ran, found = collect(harness)
    if out is None:
        emit(count(ran, found), None)
        return 0
    judged = draw(found)
    out.mkdir(parents=True, exist_ok=True)
    keep = {x.id for x in judged}
    pairs = [(x.id, x.right, x.pair.new.id, x.pair.match.id, x.id in keep) for x in found]
    doc = {"config": config_to_mapping(config), "patches": ran, "pairs": pairs}
    doc = json.loads(json.dumps(doc))  # as a rerun reads it back
    if (path := out / "pairs.json").exists() and json.loads(path.read_text()) != doc:
        sys.exit(f"{path} holds other pairs")
    write_json(path, doc)
    judge = ClaudeCliJudge(v1.judge_model, v1.judge_effort, v1.prompt_version, retries=0)
    calls = run_calls(judged, judge, out / "calls.json")
    write_json(out / "summary.json", summarise(ran, found, judged, calls))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
