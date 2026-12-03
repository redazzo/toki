"""Judges the function pairs that F4's statement floor at 4 adds to v1's at 5 (the
small-functions effort's D4), on fragments-real-v1 and on the diff side.

    uv run --group models python -m experiments.floor_judged --out DIR
        [--judge | --sheet FILE | --summary]

Every run first collects, on the GPU, from `floor_search`'s *floor4* index of each synthetic
base: each `duplication` case's plant and control patch through stages 1-4, and each function
floor 4 newly admits searched as `floor_search.diff_side` searches it. Both must give the
function pairs the floor search's *floor4* run logged (`S2`); the pairs a patch adds are those
its *floor5* run did not hand on. One unit pair stands for each added function pair (`Item`).
`DIR/items.json` holds them, and a later run must collect the same. Then:

- no flag: prints the counts behind the sample sizes, and the calls the constants plan;
- `--judge`: judges the drawn items, `CALLS` calls each, resumable from `DIR/calls.json`
  (an attempt is written before it starts); prints counts only, never a verdict;
- `--sheet FILE`: the blind labelling sheet, the pairs that need a label shuffled among
  pairs not judged actionable, with no verdict (`DIR/sheet.json` keeps its order);
- `--summary`: D4's three parts in `DIR/summary.json`, once `DIR/labels.json` labels the
  sheet. The rule: `logs/2026-12-03-phase1-floor-judged.md`. Public targets only (ADR-0014).
"""

import argparse
import json
import random
import sys
from collections.abc import Iterator, Mapping, Sequence
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path
from threading import Lock

from experiments import floor_search as fs
from experiments import fragment_retrieval as fr
from experiments import runner
from experiments.common import config_arg
from experiments.e2_verdicts import ACTIONABLE
from experiments.fragment_cases import DEFAULT_TARGETS
from experiments.fragment_options import function_id
from experiments.judge_check import Row
from experiments.prompt_check import CALLS, UsageLimitError, _ask
from experiments.target import REPO_ROOT
from yotadiff import model as m
from yotadiff.adapters.claude_cli_judge import ClaudeCliJudge
from yotadiff.adapters.files import write_json
from yotadiff.ports import Judge
from yotadiff.stages.embed import embed
from yotadiff.stages.search import search

S2 = REPO_ROOT / "experiments/logs/runs/2026-12-03-phase1-floor-search"
SEED = 20261204
PATCHES = 70  # held-out patches drawn for (b), of all three repositories together
FUNCTIONS = 7  # newly admitted functions drawn for (c), per repository
CAP = 900  # attempts, failed ones included
TRIES = 3  # attempts per call
WORKERS = 4
DECOYS = 20  # at least this many pairs not judged actionable on the sheet
MIN_FOUND, MAX_HARM = 0.5, 0.05  # D4 (a); D4 (b) and (c)
UNFINISHED = "unfinished"
Doc = fr.Doc


@dataclass(frozen=True, slots=True)
class Item:
    """One added function pair, by the unit pair that stands for it: the case's right pair
    with the best cosine if the function pair holds one, else its best pair.

    `unit` is what harm is counted over: `<case>/<plant|control>` for a patch, the function's
    id for the diff side (`group` "diff"). `worth` is the set's label of a right pair on a plant
    patch, else None (labelled blind)."""

    id: str
    group: str
    target: str
    unit: str
    part: str | None
    worth: bool | None
    pair: m.Pair

    def doc(self) -> Doc:
        p = self.pair
        return {"id": self.id, "group": self.group, "target": self.target, "unit": self.unit,
                "part": self.part, "worth": self.worth, "new": p.new.id, "match": p.match.id,
                "cosine": round(p.scores.embedding_cosine, 4)}  # fmt: skip


def stand_ins(pairs: Sequence[m.Pair], case: runner.Case | None) -> dict[tuple[str, str], m.Pair]:
    """Per function pair, the unit pair that stands for it (`Item`)."""
    out: dict[tuple[str, str], tuple[tuple[bool, float], m.Pair]] = {}
    for p in pairs:
        right = case is not None and runner.is_right(case, p.new.ref, p.match.ref)
        key, rank = (function_id(p.new), function_id(p.match)), (right, p.scores.embedding_cosine)
        if key not in out or rank > out[key][0]:
            out[key] = (rank, p)
    return {k: p for k, (_, p) in out.items()}


def logged(arm: str, target: str) -> Doc:
    doc: Doc = json.loads((S2 / arm / f"{target}.json").read_text(encoding="utf-8"))
    return doc


def collect(h: fr.Harness, target: str, doc: Doc) -> Iterator[Item]:
    """The target's items: its patches' added pairs, then the diff side's."""
    base = {r["id"]: r for r in logged("floor5", target)["cases"]}
    low = logged("floor4", target)
    mine = {r["id"]: r for r in low["cases"]}
    folder = fs.DATASET / target
    for raw in doc["cases"]:
        if raw["kind"] != "duplication":
            continue
        plant = runner.Case(
            raw["id"], "", runner.Region.from_dict(raw["original"]),
            runner.Region.from_dict(raw["planted"]),
        )  # fmt: skip
        for side in ("plant", "control"):
            source = raw["patch"] if side == "plant" else (raw["control"] or {}).get("patch")
            if source is None:
                continue
            patch = (folder / source).read_bytes().decode("utf-8")
            _, ranked, _ = h.candidates(patch, f"{raw['id']} {side}")
            pairs = fr.apply_cuts(ranked, h.config.top_k, h.config.embedding_threshold)
            if fs.pairs_of(pairs) != mine[raw["id"]][side]["pairs"]:
                raise RuntimeError(f"{target} {raw['id']} {side}: other pairs than floor search")
            old = {tuple(k) for k in base[raw["id"]][side]["pairs"]}
            chosen = stand_ins(pairs, plant if side == "plant" else None)
            for i, key in enumerate(sorted(set(chosen) - old), 1):
                p = chosen[key]
                right = side == "plant" and runner.is_right(plant, p.new.ref, p.match.ref)
                yield Item(f"{target}/{raw['id']}/{side}/{i}", "patch", target,
                           f"{raw['id']}/{side}", raw["part"], raw["worth"] if right else None,
                           p)  # fmt: skip
    counts = {d["id"]: d["pairs"] for d in low["diff_side"] if d["group"] == "new"}
    yield from diff_items(h, target, counts)


def diff_items(h: fr.Harness, target: str, counts: Mapping[str, int]) -> Iterator[Item]:
    """Each newly admitted function searched as `floor_search.diff_side` searches it."""
    blocks: dict[str, list[m.Unit]] = {}
    for u in h.indexed:
        if u.level is m.Level.BLOCK:
            blocks.setdefault(function_id(u), []).append(u)
    p, c = h.ports, h.config
    for f in (u for u in h.indexed if u.id in counts and u.level is m.Level.FUNCTION):
        units = [f, *blocks.get(f.id, ())]
        vectors = embed(units, p.embedder, c, h.transform)
        found = search(units, vectors, frozenset(u.id for u in units), p.index, p.store, c)
        chosen = {k: v for k, v in stand_ins(found, None).items() if k[1] != f.id}
        if len(chosen) != counts[f.id]:
            raise RuntimeError(f"{target} {f.id}: other pairs than the floor search")
        for i, key in enumerate(sorted(chosen), 1):
            yield Item(f"{target}/diff/{f.id}/{i}", "diff", target, f.id, None, None, chosen[key])


# --- The sample ----------------------------------------------------------------------------


def recovered() -> set[str]:
    """The cases floor 4 newly finds, as `<target>/<case>`."""
    doc = json.loads((S2 / "summary.json").read_text(encoding="utf-8"))["summary"]["floor4"]
    return {f"{t}/{c}" for t, r in doc["by_target"].items() for c in r["recovered"]}


def held_out_patches(cases: Sequence[Doc]) -> list[str]:
    """Every held-out `duplication` patch, with added pairs or not, as `<target>/<unit>`."""
    return sorted(
        f"{c['target']}/{c['id']}/{side}"
        for c in cases
        if c["kind"] == "duplication" and c["part"] == "held_out"
        for side in ("plant", "control")
        if side == "plant" or c["control"] is not None
    )


def draw(
    items: Sequence[Doc], cases: Sequence[Doc], found: set[str],
    patches: int = PATCHES, functions: int = FUNCTIONS, seed: int = SEED,
) -> Doc:  # fmt: skip
    """The judged sample: (a) the right pairs of the newly found cases labelled worth; (b)
    `patches` held-out patches drawn from all of them; (c) `functions` newly admitted functions
    per repository. Each part is the list of what it counts over."""
    rng = random.Random(seed)
    worth = {case_of(i) for i in items if i["worth"] and case_of(i) in found}
    pool = held_out_patches(cases)
    b = sorted(rng.sample(pool, min(patches, len(pool))))
    c: list[str] = []
    for t in sorted({i["target"] for i in items}):
        mine = sorted({i["unit"] for i in items if i["group"] == "diff" and i["target"] == t})
        c += sorted(f"{t}/{u}" for u in rng.sample(mine, min(functions, len(mine))))
    return {"a": sorted(worth), "b": b, "c": c}


def of(item: Doc) -> str:
    """What an item is counted over: `<target>/<unit>`."""
    return f"{item['target']}/{item['unit']}"


def case_of(item: Doc) -> str:
    """A patch item's case: `<target>/<case>`."""
    return of(item).rsplit("/", 1)[0]


def judged(items: Sequence[Doc], sample: Doc) -> list[Doc]:
    """The items to judge: the right pairs of (a), every added pair of (b)'s and (c)'s units."""
    units = set(sample["b"]) | set(sample["c"])
    cases = set(sample["a"])
    return [i for i in items if of(i) in units or (i["worth"] and case_of(i) in cases)]


# --- Calls ---------------------------------------------------------------------------------


def is_limit(call: Mapping[str, object]) -> bool:
    return "limit" in str(call["error"] or "").lower()


def todo(ids: Sequence[str], calls: Sequence[Doc]) -> list[tuple[str, int]]:
    """The calls still to ask, the first of every pair before any second one."""
    answered = {(c["pair"], c["n"]) for c in calls if c["verdict"] is not None}
    failed = [(c["pair"], c["n"]) for c in calls
              if c["verdict"] is None and c["error"] != UNFINISHED and not is_limit(c)]  # fmt: skip
    slots = [(i, n) for n in range(1, CALLS + 1) for i in ids]
    return [s for s in slots if s not in answered and failed.count(s) < TRIES]


def run_calls(items: Mapping[str, Item], judge: Judge, path: Path) -> list[Doc]:
    """Fills in `path`, at most `CAP` attempts in all; raises `UsageLimitError` when the CLI
    reports a usage limit, so a later run goes on from there."""
    calls: list[Doc] = json.loads(path.read_text()) if path.exists() else []
    lock = Lock()
    start = len(calls)

    def work(job: tuple[str, int]) -> None:
        key, n = job
        with lock:
            if len(calls) >= CAP or any(is_limit(c) for c in calls[start:]):
                return
            at = len(calls)
            calls.append({"pair": key, "n": n, "verdict": None, "error": UNFINISHED})
            write_json(path, calls)
        item = items[key]
        row = Row(item.group, item.unit, item.worth is not None, 0.0, None, None, item.pair)
        answer = _ask(judge, row, key, n, judge.prompt_version)
        with lock:
            calls[at] = answer
            write_json(path, calls)
            print(f"{len(calls)} calls", file=sys.stderr, flush=True)  # no verdict: blind

    while len(calls) < CAP and (jobs := todo(list(items), calls)):
        with ThreadPoolExecutor(WORKERS) as pool:
            list(pool.map(work, jobs))
        if any(is_limit(c) for c in calls[start:]):
            raise UsageLimitError(next(str(c["error"]) for c in calls[start:] if is_limit(c)))
    return calls


def verdict(key: str, calls: Sequence[Doc]) -> Doc:
    """One pair by majority of `CALLS`: `actionable` on answers alone (benefit); `harm`
    counting a call with no answer as actionable; `high` on high-confidence answers."""
    mine = [c for c in calls if c["pair"] == key and c["verdict"] is not None]
    flagged = [c for c in mine if c["verdict"] in ACTIONABLE]
    high = [c for c in flagged if c["confidence"] == m.Confidence.HIGH.value]
    missing = max(CALLS - len(mine), 0)
    return {"actionable": 2 * len(flagged) > CALLS, "harm": 2 * (len(flagged) + missing) > CALLS,
            "high": 2 * len(high) > CALLS, "missing": missing}  # fmt: skip


# --- Labels and summary --------------------------------------------------------------------


def sheet(items: Sequence[Doc], calls: Sequence[Doc], seed: int = SEED) -> list[str]:
    """The ids to label blind: every judged pair with no set label that the harm reading calls
    actionable, among as many of the others (at least `DECOYS`), shuffled."""
    pool = [i["id"] for i in items if i["worth"] is None]
    hit = [k for k in pool if verdict(k, calls)["harm"]]
    rest = [k for k in pool if k not in set(hit)]
    rng = random.Random(seed)
    out = hit + rng.sample(rest, min(max(len(hit), DECOYS), len(rest)))
    rng.shuffle(out)
    return out


def harm_share(units: Sequence[str], items: Sequence[Doc], harmful: set[str]) -> Doc:
    bad = sorted({of(i) for i in items if i["id"] in harmful and of(i) in set(units)})
    n = len(units)
    return {"n": n, "harmed": len(bad), "share": round(len(bad) / n, 3) if n else None,
            "wilson": fr.wilson(len(bad), n), "units": bad}  # fmt: skip


def summarise(
    items: Sequence[Doc], sample: Doc, calls: Sequence[Doc], labels: Mapping[str, Doc]
) -> Doc:
    """D4's three parts. Raises `ValueError` while a pair that may be harm has no label."""
    v = {i["id"]: verdict(i["id"], calls) for i in items}
    worth = {i["id"]: i["worth"] if i["worth"] is not None else labels.get(i["id"], {}).get("worth")
             for i in items}  # fmt: skip
    unlabelled = [k for k in v if v[k]["harm"] and worth[k] is None]
    if unlabelled:
        raise ValueError(f"{len(unlabelled)} pairs judged actionable have no label")
    harmful = {k for k in v if v[k]["harm"] and worth[k] is False}
    a_hits = {case_of(i) for i in items if i["worth"] and v[i["id"]]["actionable"]}
    a_high = {case_of(i) for i in items if i["worth"] and v[i["id"]]["high"]}
    a = sample["a"]
    found = [c for c in a if c in a_hits]
    out: Doc = {
        "a": {"n": len(a), "actionable": len(found), "high": sum(c in a_high for c in a),
              "share": round(len(found) / len(a), 3) if a else None,
              "wilson": fr.wilson(len(found), len(a)), "missed": sorted(set(a) - set(found))},
        "b": harm_share(sample["b"], items, harmful),
        "c": harm_share(sample["c"], items, harmful),
    }  # fmt: skip
    for part in ("b", "c"):
        out[part]["by_target"] = {
            t: harm_share([u for u in sample[part] if u.startswith(f"{t}/")], items, harmful)
            for t in sorted({u.split("/")[0] for u in sample[part]})
        }
    parts = {"a": bool(a) and len(found) >= MIN_FOUND * len(a),
             **{k: (out[k]["share"] or 0) <= MAX_HARM for k in ("b", "c")}}  # fmt: skip
    pairs = {k: x | {"worth": worth[k]} for k, x in v.items()}
    return {"passes": all(parts.values()), "parts": parts, **out, "attempts": len(calls),
            "pairs_actionable": sum(x["actionable"] for x in v.values()),
            "pairs_harmful": sorted(harmful), "pairs": pairs}  # fmt: skip


# --- Main ----------------------------------------------------------------------------------


def write_sheet(path: Path, ids: Sequence[str], by_id: Mapping[str, Item]) -> None:
    """The sheet as Markdown: per pair, its two units' code, nothing else."""
    out = []
    for n, key in enumerate(ids, 1):
        p = by_id[key].pair
        out.append(f"## {n}. `{key}`\n")
        for side, u in (("new", p.new), ("match", p.match)):
            out.append(f"{side}: `{u.file}` {u.symbol} {u.lines.start}-{u.lines.end}\n")
            out.append(f"```ts\n{u.code}\n```\n")
    path.write_text("\n".join(out), encoding="utf-8")


def main(argv: Sequence[str] | None = None) -> int:
    a = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    a.add_argument("--out", type=Path, required=True)
    g = a.add_mutually_exclusive_group()
    g.add_argument("--judge", action="store_true")
    g.add_argument("--sheet", type=Path, metavar="FILE")
    g.add_argument("--summary", action="store_true")
    args = a.parse_args(argv)
    v1 = config_arg(REPO_ROOT / "config/v1.toml")
    out: Path = args.out
    sample_path, calls_path, items_path = (out / f"{n}.json" for n in ("sample", "calls", "items"))
    if args.summary:
        items = json.loads(items_path.read_text())["items"]
        labels = json.loads((out / "labels.json").read_text())["labels"]
        sample = json.loads(sample_path.read_text())
        calls = json.loads(calls_path.read_text())
        result = summarise(judged(items, sample), sample, calls, labels)
        write_json(out / "summary.json", result)
        print(json.dumps({k: result[k] for k in ("passes", "parts")}))
        return 0
    fs.check_manifest()
    config = fs.arm_config(v1, "floor4")
    collected: list[Item] = []
    cases: list[Doc] = []
    for target in DEFAULT_TARGETS:
        with fs.open_target(target, config) as (h, doc, _):
            collected += collect(h, target, doc)
            cases += [{"target": target, **c} for c in doc["cases"]]
    docs = [i.doc() for i in collected]
    record = {"config": m.config_to_mapping(config), "items": docs}
    out.mkdir(parents=True, exist_ok=True)
    if items_path.exists() and json.loads(items_path.read_text()) != json.loads(json.dumps(record)):
        sys.exit(f"{items_path} holds other items")
    write_json(items_path, record)
    sample = draw(docs, cases, recovered())
    chosen = judged(docs, sample)
    if sample_path.exists() and json.loads(sample_path.read_text()) != sample:
        sys.exit(f"{sample_path} holds another sample")
    by_id = {i.id: i for i in collected}
    if args.judge:
        write_json(sample_path, sample)
        judge = ClaudeCliJudge(v1.judge_model, v1.judge_effort, v1.prompt_version, retries=0)
        run_calls({i["id"]: by_id[i["id"]] for i in chosen}, judge, calls_path)
        return 0
    if args.sheet:
        ids = sheet(chosen, json.loads(calls_path.read_text()))
        write_json(out / "sheet.json", ids)
        write_sheet(args.sheet, ids, by_id)
        return 0
    groups = {g: sum(i["group"] == g for i in chosen) for g in ("patch", "diff")}
    print(json.dumps({"items": len(docs), "held_out_patches": len(held_out_patches(cases)),
                      "sample": {k: len(v) for k, v in sample.items()}, "judged": len(chosen),
                      "by_group": groups, "calls_planned": CALLS * len(chosen)},
                     indent=1))  # fmt: skip
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
