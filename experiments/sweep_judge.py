"""The full-repo sweep, step 1: judges `experiments/sweep.py`'s candidates to a budget.

    uv run python -m experiments.sweep_judge CANDIDATES [--judge OUT_DIR] [--config FILE]
    uv run python -m experiments.sweep_judge CANDIDATES --repo PATH [--judge OUT_DIR] ...

Without `--judge` no call is made: it prints, per layer, the queue and the calls planned
within the budget. With it, it judges as the Question of
`experiments/logs/2026-11-29-sweep-step1.md` says, layer by layer, each to its own budget
with no carry-over: copy and near-copy groups member against the most central member
(n - 1 calls, `p1`), the grey-band sample, the file containers (`c1` through `llm.make_ask`),
then the pairs inside delivered containers. Each unit pair's `new` is fixed by `oriented`.

A group is judged whole or not at all: a layer stops at the first queue item whose calls no
longer fit, and the report says how many items from the head were judged in full
(`reached`). Every attempt counts against its layer's budget; a failed call is tried again,
`TRIES` attempts in all. A pair answered in an earlier layer is not asked again.

The verdict cache of the build's store is read first, in the pair's direction: a cached
verdict costs no call (`cached` in `calls.json`). Fresh verdicts are not written back: the
store stays as `sweep.py` built it, and `calls.json` already makes a rerun free. An attempt
is written to `calls.json` before it starts and filled in after, so a rerun goes on from it;
the run stops on a usage limit.

`OUT_DIR` gets `run.json` (what was judged, and with what), `calls.json`, `judged.json` (per
layer: budget, calls, queue, reached, items; delivered groups; block findings folded by
function pair), and for the hand reads (D4) a blind `sheet-<layer>.json` per layer (verdicts
hidden, delivered items shuffled with up to 10 judged ones that were not, seeded) and
`keys.json`. The grey band's sheet is its whole judged sample, so it needs no decoys; a unit
layer's decoys are member-centre pairs that were not confirmed.

Candidates of a local repository are private: the run needs `--repo`, refuses unless
ADR-0014 is accepted, and keeps `OUT_DIR` and the data outside this repository and the
target (ADR-0014, decision 4; `sweep.private_root` and `private_out`).
"""

import argparse
import hashlib
import json
import random
import sys
from collections import Counter
from collections.abc import Callable, Mapping, Sequence
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path
from threading import Lock

import numpy as np

from experiments import sweep_prompt as c1
from experiments.common import (
    SEED,
    config_arg,
    emit,
    existing_store,
    private_home,
    stored_verdict,
)
from experiments.judge_check import Row
from experiments.llm import Ask, LlmError, make_ask
from experiments.prompt_check import UsageLimitError, _ask
from experiments.runner import Dataset, data_dir
from experiments.sweep import Doc, private_out, private_root
from experiments.target import HONO, REPO_ROOT
from toki import pipeline
from toki.adapters.claude_cli import FAILURE_PREFIXES
from toki.adapters.files import dumps_json, write_json
from toki.model import Config, Judgement, Level, Pair, Scores, Unit, Verdict, config_to_mapping
from toki.ports import Judge, Store

BUDGET = {"copies": 150, "near_copies": 150, "grey_band": 50, "containers": 100,
          "inside_containers": 150}  # fmt: skip
CONFIRMED = frozenset({Verdict.REUSE_EXISTING.value, Verdict.EXTRACT_SHARED.value})
GROUP_SAMPLE, CONTAINER_SAMPLE, DECOYS = 20, 30, 10
TRIES, WORKERS = 2, 4
UNFINISHED = "unfinished"


# How the CLI adapter words its own failures: an error result, or a failed exit with no
# output. Its other errors quote the model's reply, which may say "limit" on its own.
CLI_FAILURES = FAILURE_PREFIXES


def is_limit(call: Mapping[str, object]) -> bool:
    """A call that failed on a usage or rate limit: one of the CLI's own failures naming a
    limit (moved here from `fragment_judged.py`; `hash_proof_judge` shares it)."""
    error = str(call["error"] or "")
    return error.startswith(CLI_FAILURES) and "limit" in error.lower()


def oriented(a: Unit, b: Unit, cosine: float, exported: Callable[[Unit], bool]) -> Pair:
    """The pair with the Question's fixed `new`: the unit not exported (a block takes its
    function's `exported`), else, when both or neither are, the one whose id sorts later."""
    if exported(a) != exported(b):
        new, match = (b, a) if exported(a) else (a, b)
    else:
        new, match = (a, b) if a.id > b.id else (b, a)
    return Pair(new, match, Scores(cosine))


def centre(members: Sequence[str], vectors: Mapping[str, np.ndarray]) -> str:
    """The member with the highest summed cosine to the others, ties by id."""
    return min(members, key=lambda m: (-sum(cos(vectors, m, o) for o in members if o != m), m))


def cos(vectors: Mapping[str, np.ndarray], a: str, b: str) -> float:
    x, y = vectors[a], vectors[b]
    return float(x @ y / max(float(np.linalg.norm(x) * np.linalg.norm(y)), 1e-12))


@dataclass(frozen=True)
class Job:
    """One call: its key in `calls.json`, one attempt, and the record a cache hit gives."""

    key: str
    attempt: Callable[[], Doc]
    cached: Doc | None = None


class _Fixed:
    """A Judge that gives one cached judgement, so a cache hit is recorded like a call."""

    def __init__(self, judgement: Judgement, prompt_version: str) -> None:
        self.judgement, self.prompt_version = judgement, prompt_version

    def classify(self, pair: Pair, verdicts: frozenset[Verdict], want_ranges: bool) -> Judgement:
        return self.judgement


def unit_job(pair: Pair, judge: Judge | None, store: Store, config: Config) -> Job:
    """One `p1` call on `pair`, with its cache hit if the store holds one."""
    row = Row("sweep", pair.label, False, pair.scores.cosine, None, None, pair)
    hit = stored_verdict(store, pair.verdict_key, config)
    fixed = None if hit is None else _Fixed(hit, config.prompt_version)
    cached = None if fixed is None else _ask(fixed, row, pair.label, 1, fixed.prompt_version)

    def attempt() -> Doc:
        if judge is None:
            raise RuntimeError("planning only: no judge")
        return _ask(judge, row, pair.label, 1, judge.prompt_version)

    return Job(pair.label, attempt, cached)


def container_job(cand: Doc, ask: Ask | None) -> Job:
    """One `c1` call; A is the path that sorts first (`sweep.py` writes it as `a`)."""
    a, b = (c1.Outline(o["path"], tuple(o["signatures"])) for o in cand["outlines"])
    key = f"{a.path} ~ {b.path}"
    text = c1.request_text(a, b, [c1.Match(**m) for m in cand["matches"]])

    def attempt() -> Doc:
        out: Doc = {"pair": key, "n": 1, "prompt": c1.VERSION, "verdict": None, "reason": None,
                    "shared_steps": [], "model": None, "error": None}  # fmt: skip
        if ask is None:
            raise RuntimeError("planning only: no model")
        try:
            answer = ask(c1.SYSTEM, text, c1.SCHEMA)
            verdict = c1.verdict_of(answer.data)
        except (LlmError, ValueError) as e:
            return out | {"error": str(e)}
        data = answer.data
        steps = data.get("shared_steps", [])
        return out | {"verdict": verdict, "reason": data.get("reason"), "shared_steps": steps,
                      "model": answer.model}  # fmt: skip

    return Job(key, attempt)


class Calls:
    """`calls.json`: every attempt and cache hit, with its layer, resumed from the file."""

    def __init__(self, path: Path | None) -> None:
        self.path = path
        self.rows: list[Doc] = json.loads(path.read_text()) if path and path.exists() else []
        self.lock = Lock()

    def answered(self) -> dict[str, Doc]:
        return {r["pair"]: r for r in self.rows if r["verdict"] is not None}

    def spent(self, layer: str) -> int:
        return sum(r["layer"] == layer and not r["cached"] for r in self.rows)

    def failed(self) -> Counter[str]:
        rows = self.rows
        return Counter(r["pair"] for r in rows if r["verdict"] is None and r["error"] != UNFINISHED)

    def add(self, row: Doc, at: int | None = None) -> int:
        with self.lock:
            if at is None:
                self.rows.append(row)
            else:
                self.rows[at] = row
            if self.path:
                write_json(self.path, self.rows)
            return len(self.rows) - 1 if at is None else at


def plan(items: Sequence[Sequence[Job]], left: int, done: Mapping[str, Doc],
         failed: Mapping[str, int]) -> tuple[list[Job], list[Job]]:  # fmt: skip
    """The jobs to call and the cache hits to record, item by item from the queue's head
    while the item's calls fit in `left`."""
    paid: dict[str, Job] = {}
    hits: dict[str, Job] = {}
    for item in items:
        need = [j for j in item if j.key not in done and j.key not in paid and j.key not in hits
                and failed.get(j.key, 0) < TRIES]  # fmt: skip
        calls = [j for j in need if j.cached is None]
        if len(calls) > left:
            break
        left -= len(calls)
        paid |= {j.key: j for j in calls}
        hits |= {j.key: j for j in need if j.cached is not None}
    return list(paid.values()), list(hits.values())


def run_layer(
    layer: str, items: Sequence[Sequence[Job]], calls: Calls, budget: int | None = None
) -> None:
    """Judges `items` within `budget` attempts (the layer's `BUDGET` if None), round after
    round until nothing is left to try; raises `UsageLimitError` when a call hits a usage
    limit."""
    start = len(calls.rows)
    cap = BUDGET[layer] if budget is None else budget
    while True:
        left = cap - calls.spent(layer)
        todo, hits = plan(items, left, calls.answered(), calls.failed())
        for job in hits:
            calls.add({**(job.cached or {}), "layer": layer, "cached": True})
        if not todo:
            return

        def work(job: Job) -> None:
            if any(is_limit(c) for c in calls.rows[start:]):
                return
            at = calls.add({"pair": job.key, "layer": layer, "cached": False, "verdict": None,
                            "error": UNFINISHED})  # fmt: skip
            calls.add({**job.attempt(), "layer": layer, "cached": False}, at)
            print(layer, job.key, calls.rows[at]["verdict"], file=sys.stderr, flush=True)

        with ThreadPoolExecutor(WORKERS) as pool:
            list(pool.map(work, todo))
        if limit := next((c for c in calls.rows[start:] if is_limit(c)), None):
            raise UsageLimitError(limit["error"])


def pick[T](rng: random.Random, items: Sequence[T], size: int) -> list[T]:
    """All of `items`, or a seeded `size` of them, in their order."""
    if len(items) <= size:
        return list(items)
    keep = set(rng.sample(range(len(items)), size))
    return [x for i, x in enumerate(items) if i in keep]


def sheet(layer: str, sample: Sequence[tuple[Doc, bool]],
          rng: random.Random) -> tuple[list[Doc], dict[str, Doc]]:  # fmt: skip
    """A blind sheet (each item's id and what to read) and its key (the item, verdicts and
    whether it was delivered), shuffled with `rng`."""
    mixed = list(sample)
    rng.shuffle(mixed)
    ids = [f"{layer}-{i:02d}" for i in range(1, len(mixed) + 1)]
    rows = list(zip(ids, mixed, strict=True))
    return [{"id": i, "read": d["read"]} for i, (d, _) in rows], {
        i: {**d, "delivered": flag} for i, (d, flag) in rows
    }


def judge_sweep(doc: Doc, units: Mapping[str, Unit], vectors: Mapping[str, np.ndarray],
                judge: Judge | None, ask: Ask | None, store: Store, config: Config,
                calls: Calls | None, seed: int = SEED) -> Doc:  # fmt: skip
    """With `calls`, judges every layer and returns `layers` (the report), `sheets` and
    `keys`; without, returns the plan per layer and calls nothing."""
    layers = doc["layers"]

    def exported(u: Unit) -> bool:
        return (units.get(u.parent) or u).exported if u.parent else u.exported

    def job(a: str, b: str) -> Job:
        pair = oriented(units[a], units[b], cos(vectors, a, b), exported)
        return unit_job(pair, judge, store, config)

    def star(members: Sequence[str]) -> tuple[str, list[str], list[Job]]:
        c = centre(members, vectors)
        others = [m for m in members if m != c]
        return c, others, [job(m, c) for m in others]

    stars = {
        n: [star(g["members"]) for g in layers[n]["groups"]] for n in ("copies", "near_copies")
    }
    grey = [(p, job(p["a"], p["b"])) for p in layers["grey_band"]["sample"]]
    cands = layers["containers"]["candidates"]
    boxes = [container_job(c, ask) for c in cands]
    inside = [[(x, job(x["a"], x["b"])) for x in box["pairs"]]
              for box in layers["inside_containers"]["containers"]]  # fmt: skip
    items: dict[str, list[list[Job]]] = {n: [s[2] for s in stars[n]] for n in stars}
    items["grey_band"] = [[j] for _, j in grey]
    items["containers"] = [[j] for j in boxes]
    if calls is None:
        out: Doc = {}
        for n, queue in items.items():
            todo, hits = plan(queue, BUDGET[n], {}, {})
            out[n] = {"queue": len(queue), "calls_whole_queue": sum(map(len, queue)),
                      "planned": len(todo), "cached": len(hits)}  # fmt: skip
        boxed = inside[: out["containers"]["planned"]]  # if every judged container is delivered
        todo, hits = plan([[j for _, j in b] for b in boxed], BUDGET["inside_containers"], {}, {})
        out["inside_containers"] = {"queue": len(boxed), "planned_at_most": len(todo),
                                    "cached": len(hits)}  # fmt: skip
        return out
    for n, queue in items.items():
        run_layer(n, queue, calls)
    done = calls.answered()

    def v(j: Job) -> str | None:
        return done.get(j.key, {}).get("verdict")

    kept = [k for k, j in enumerate(boxes) if v(j) in c1.WORTH_ACTING]
    items["inside_containers"] = [[j for _, j in inside[k]] for k in kept]
    run_layer("inside_containers", items["inside_containers"], calls)
    done = calls.answered()
    report: Doc = {}
    sheets: Doc = {}
    keys: Doc = {}

    def finish(n: str, rows: list[Doc], sample: list[tuple[Doc, bool]], **extra: object) -> None:
        q = items[n]
        reached = next((k for k, it in enumerate(q) if any(j.key not in done for j in it)), len(q))
        report[n] = {"budget": BUDGET[n], "calls": calls.spent(n), "queue": len(q),
                     "reached": reached, "items": rows, **extra}  # fmt: skip
        sheets[n], keys[n] = sheet(n, sample, random.Random(f"{seed}:{n}"))

    for n, ss in stars.items():
        groups: list[Doc] = []
        misses: list[Doc] = []
        for c, others, jobs in ss:
            verdicts = {m: v(j) for m, j in zip(others, jobs, strict=True)}
            ok = [m for m in others if verdicts[m] in CONFIRMED]
            groups.append({"centre": c, "verdicts": verdicts, "read": [c, *ok] if ok else []})
            misses += [{"read": [m, c], "verdict": x} for m, x in verdicts.items()
                       if x is not None and x not in CONFIRMED]  # fmt: skip
        rng = random.Random(f"{seed}:{n}:sample")
        sample = [(d, True) for d in pick(rng, [d for d in groups if d["read"]], GROUP_SAMPLE)]
        finish(n, groups, sample + [(d, False) for d in pick(rng, misses, DECOYS)])
    gs = [{**p, "read": [p["a"], p["b"]], "verdict": v(j)} for p, j in grey]
    finish("grey_band", gs, [(d, d["verdict"] in CONFIRMED) for d in gs if d["verdict"]])
    bs = [{"read": [c["a"], c["b"]], "verdict": v(j), "drop": c["drop"]}
          for c, j in zip(cands, boxes, strict=True)]  # fmt: skip
    rng = random.Random(f"{seed}:containers:sample")
    yes = [d for d in bs if d["verdict"] in c1.WORTH_ACTING]
    no = [d for d in bs if d["verdict"] is not None and d["verdict"] not in c1.WORTH_ACTING]
    sample = [(d, True) for d in pick(rng, yes, CONTAINER_SAMPLE)]
    finish("containers", bs, sample + [(d, False) for d in pick(rng, no, DECOYS)])
    in_copy = {m: f"{k}" for k, g in enumerate(layers["copies"]["groups"])
               for x in (g, *g["folded"]) for m in x["members"]}  # fmt: skip
    near = {frozenset(p[:2]) for g in layers["near_copies"]["groups"] for p in g["pairs"]}
    ins = [{**x, "container": bs[k]["read"], "pair": j.key, "verdict": v(j)}
           for k in kept for x, j in inside[k]]  # fmt: skip
    found: dict[tuple[str, ...], Doc] = {}
    for d in ins:
        a, b = d["a"], d["b"]
        copy = a in in_copy and in_copy[a] == in_copy.get(b)
        if d["verdict"] in CONFIRMED and not copy and frozenset((a, b)) not in near:
            fns = tuple(sorted(units[u].parent or u for u in (a, b)))
            found.setdefault(fns, {"read": list(fns), "container": d["container"], "pairs": []})
            found[fns]["pairs"].append(d["pair"])
    used = {p for f in found.values() for p in f["pairs"]}
    misses = [{"read": [d["a"], d["b"]], "verdict": d["verdict"]} for d in ins
              if d["verdict"] is not None and d["pair"] not in used]  # fmt: skip
    rng = random.Random(f"{seed}:inside:sample")
    sample = [(f, True) for f in found.values()] + [(d, False) for d in pick(rng, misses, DECOYS)]
    finish("inside_containers", ins, sample, block_findings=list(found.values()))
    return {"layers": report, "sheets": sheets, "keys": keys}


def main(argv: Sequence[str] | None = None) -> int:
    a = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    a.add_argument("candidates", type=Path, help="sweep.py's candidates JSON")
    a.add_argument("--repo", type=Path, help="the local repository of private candidates")
    a.add_argument("--config", type=Path, default=REPO_ROOT / "src/toki/configs/v1.toml")
    a.add_argument("--data", type=Path, help="the build's index and store (as sweep.py's)")
    a.add_argument("--judge", type=Path, metavar="OUT_DIR", help="call the judge and the model")
    args = a.parse_args(argv)
    raw = args.candidates.read_bytes()
    doc = json.loads(raw)
    config = config_arg(args.config)
    if json.loads(dumps_json(config_to_mapping(config))) != doc["config"]:
        sys.exit("sweep_judge: the candidates were made under another config")
    out = args.judge
    if doc["target"].get("private"):
        root = private_root("sweep_judge", args.repo, sends=True)
        data = private_out("sweep_judge", root, args.data or private_home(root) / "sweep-data")
        out = private_out("sweep_judge", root, out) if out else None
    else:
        data = args.data or data_dir(Dataset("sweep-hono", 1, HONO.commit, ()), config)
    layers = doc["layers"]
    ids = {m for n in ("copies", "near_copies") for g in layers[n]["groups"] for m in g["members"]}
    ids |= {p[k] for p in layers["grey_band"]["sample"] for k in ("a", "b")}
    ids |= {x[k] for c in layers["inside_containers"]["containers"] for x in c["pairs"]
            for k in ("a", "b")}  # fmt: skip
    with existing_store(data) as store:
        key = pipeline.build_key(config)
        info = pipeline.find_build(store.get_builds(), doc["commit"], key)
        if info is None or info.build != doc["build"]:
            sys.exit(f"sweep_judge: {data} does not hold build {doc['build']}")
        index = pipeline.make_index(data)
        pipeline.load_build(index, store, info)
        units = dict(store.get_units(ids))
        units |= store.get_units({u.parent for u in units.values() if u.parent})
        vectors: dict[str, np.ndarray] = {}
        for lv in (Level.FUNCTION, Level.BLOCK):
            vectors |= index.vectors(lv, [i for i in ids if units[i].level is lv])
        if out is None:
            emit(judge_sweep(doc, units, vectors, None, None, store, config, None), None)
            return 0
        from toki.adapters.claude_cli_judge import ClaudeCliJudge

        judge = ClaudeCliJudge(config.judge_model, config.judge_effort, config.prompt_version,
                               retries=0)  # fmt: skip
        ask, model = make_ask("cli")
        run = {"candidates_sha256": hashlib.sha256(raw).hexdigest(), "question": doc["question"],
               "judge": [config.judge_model, config.judge_effort, config.prompt_version],
               "containers": [c1.VERSION, c1.prompt_sha256(), model]}  # fmt: skip
        out.mkdir(parents=True, exist_ok=True)
        if (path := out / "run.json").exists() and json.loads(path.read_text()) != run:
            sys.exit(f"sweep_judge: {path} records another run")
        write_json(path, run)
        result = judge_sweep(doc, units, vectors, judge, ask, store, config,
                             Calls(out / "calls.json"))  # fmt: skip
    write_json(out / "judged.json", result["layers"])
    for n, rows in result["sheets"].items():
        write_json(out / f"sheet-{n}.json", rows)
    write_json(out / "keys.json", result["keys"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
