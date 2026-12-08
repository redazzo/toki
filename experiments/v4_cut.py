"""v4's cut: the highest round cosine cut, under the adopted instruction, that keeps every
cosine-route hit, captured through the built adapter.

    uv run python -m experiments.v4_cut capture DATASET [--out FILE]
    uv run python -m experiments.v4_cut score CAPTURE... [--out FILE]
    uv run python -m experiments.v4_cut confirm SCORE SWEEP [--out FILE]

The Question, the rule and the commands are in `experiments/logs/2026-12-08-phase1-v4-cut.md`.

`capture` runs every case of `experiments/datasets/<DATASET>/dataset.json` under the target's
candidate config (`configs/v3-instructed.toml` for hono, `configs/v3-toki-instructed.toml`
for toki: v3 with `embedding_instruction`), retrieval only, at `embedding_threshold = 0.0`,
with `version` `<candidate>-capture`. Its embedder is `pipeline.make_embedder(config)`: the
instruction goes in through the product's own adapter, not the experiment's wrapper. Each
case's pairs are written as `instruction_check` writes them, `[cosine, proven, right]`.

`score` reads the captures of reimpl-v1, reimpl-v2, partial-v1 and partial-toki-v1 and
first checks that each reproduces the instruction experiment's instructed capture of the
same dataset (`experiments/logs/runs/2026-12-07-e4-embedding-instruction/`): the same
embedder identity, the same cases hit by each route, and each case's pairs of the same
count, proof and rightness, with cosines within `DRIFT`. Only then does it set the cut
(`rule_cut`) and count the pairs left against v3 at 0.65 (the experiment's `plain`
captures, v3's embedding).

`confirm` reads `score`'s output and `threshold_sweep`'s replay of the judged reimpl-v2 run
under `configs/v3-instructed.toml` (cut 0.65), and steps the cut down while the replay at it
loses a judged cosine-route hit the replay at 0.65 has. No judge is called by this script.
"""

import argparse
import json
import sqlite3
import subprocess
import sys
from collections.abc import Callable, Mapping, Sequence
from dataclasses import replace
from pathlib import Path
from typing import Any

from experiments.align_grid import FailedOpenError
from experiments.common import config_arg, emit
from experiments.e2_verdicts import captured_on
from experiments.instruction_check import (
    INSTRUCTION,
    RULE_DATASETS,
    case_record,
    cosine_route_hits,
    dataset_key,
    hit_cosine,
    left_at,
    proof_hit,
)
from experiments.runner import check_target, load_dataset, retrieval_config
from experiments.target import REPO_ROOT, TARGETS
from toki import pipeline
from toki.model import Config, Pair, TokiError, config_to_mapping

ENTRY = "experiments/logs/2026-12-08-phase1-v4-cut.md"
CANDIDATES = {
    "hono": REPO_ROOT / "experiments/configs/v3-instructed.toml",
    "toki": REPO_ROOT / "experiments/configs/v3-toki-instructed.toml",
}
E4_RUNS = REPO_ROOT / "experiments/logs/runs/2026-12-07-e4-embedding-instruction"
# The largest build-to-build cosine drift measured before (0.0067, fragment-built-check-rerun),
# rounded up: a reproduced pair's cosine may move this much and no more.
DRIFT = 0.007
# The least a cut must clear the lowest cosine-route hit by, above DRIFT.
MARGIN = 0.01
STEP = 0.05
ROUND_CUTS = tuple(round(i * STEP, 2) for i in range(21))
FLOOR = 0.65  # v3's cut, at which the judged run runs
CONFIRM_DATASET = "reimpl-v2"
Doc = dict[str, Any]


def capture_config(candidate: Config) -> Config:
    """`candidate` for a capture: its own `version`, and no cosine cut. Refuses a candidate
    whose instruction is not the instruction experiment's."""
    if candidate.embedding_instruction != INSTRUCTION:
        raise ValueError(f"{candidate.version}: embedding_instruction is not {INSTRUCTION!r}")
    return replace(candidate, version=f"{candidate.version}-capture", embedding_threshold=0.0)


def candidate_of(target: str) -> Path:
    if target not in CANDIDATES:
        known = ", ".join(CANDIDATES)
        raise ValueError(f"no candidate config for target {target!r}; one of {known}")
    return CANDIDATES[target]


def capture(name: str) -> Doc:
    """The candidate's run of every case of dataset `name`, as `case_record`s."""
    ds = load_dataset(REPO_ROOT / "experiments" / "datasets" / name / "dataset.json")
    target = ds.target or "hono"
    config = capture_config(config_arg(candidate_of(target)))
    check_target(ds, TARGETS.values())  # refuse an unpinned target before the model loads
    embedder = pipeline.make_embedder(config)
    by_case: dict[str, list[Pair]] = {c.id: [] for c in ds.cases}
    for case, pair in captured_on(ds, config, embedder):
        by_case[case.id].append(pair)
    return {
        "entry": ENTRY,
        "instruction": config.embedding_instruction,
        "embedder": embedder.identity,
        # `captured_on` runs the runner's retrieval mode: its config is the one that ran
        "config": config_to_mapping(retrieval_config(config)),
        "dataset": {"name": ds.name, "version": ds.version, "target": target, "commit": ds.commit},
        "cases": [case_record(c, by_case[c.id]) for c in ds.cases],
    }


# --- reproduction --------------------------------------------------------------------------


def route(case: Mapping[str, Any]) -> str | None:
    """How the case is hit at cut 0: `proof`, `cosine`, or None."""
    if proof_hit(case):
        return "proof"
    return "cosine" if hit_cosine(case) is not None else None


def _drift(a: Sequence[float], b: Sequence[float]) -> float:
    return max((abs(x - y) for x, y in zip(sorted(a), sorted(b), strict=True)), default=0.0)


def case_difference(new: Mapping[str, Any], old: Mapping[str, Any]) -> tuple[str | None, float]:
    """Why case `new` does not reproduce `old` (None when it does), and the largest cosine
    drift between their pairs, matched in sorted order (pairs carry no unit ids)."""
    if route(new) != route(old):
        return f"route {route(old)} became {route(new)}", 0.0
    now, then = new["pairs"], old["pairs"]
    counts: tuple[tuple[str, Callable[[Any], Any]], ...] = (
        ("pairs", lambda r: True),
        ("proven pairs", lambda r: r[1]),
        ("right pairs", lambda r: r[2]),
        ("pairs with no cosine", lambda r: r[0] is None),
        ("right unproven pairs", lambda r: r[2] and not r[1]),
    )
    for what, pick in counts:
        n, o = sum(1 for r in now if pick(r)), sum(1 for r in then if pick(r))
        if n != o:
            return f"{what} {o} became {n}", 0.0

    drift = max(
        _drift([r[0] for r in now if r[0] is not None], [r[0] for r in then if r[0] is not None]),
        _drift([r[0] for r in now if r[2] and not r[1]], [r[0] for r in then if r[2] and not r[1]]),
    )
    return (f"cosine drift {drift:.4f} over {DRIFT}" if drift > DRIFT else None), drift


def reproduction(new: Mapping[str, Any], old: Mapping[str, Any]) -> Doc:
    """Whether capture `new` reproduces the instruction experiment's capture `old`."""
    problems: list[str] = []
    if new["embedder"] != old["embedder"]:
        problems.append(f"embedder {new['embedder']!r} is not {old['embedder']!r}")
    if new["dataset"] != old["dataset"]:
        problems.append("another dataset snapshot")
    if [c["id"] for c in new["cases"]] != [c["id"] for c in old["cases"]]:
        problems.append("other cases")
    drift = 0.0
    if not problems:
        for n, o in zip(new["cases"], old["cases"], strict=True):
            why, d = case_difference(n, o)
            drift = max(drift, d)
            if why:
                problems.append(f"{n['id']}: {why}")
    routes = [route(c) for c in new["cases"]]
    return {
        "reproduced": not problems,
        "problems": problems,
        "max_drift": drift,
        "proof_hits": routes.count("proof"),
        "cosine_route_hits": routes.count("cosine"),
    }


# --- the rule ------------------------------------------------------------------------------


def rule_cut(lowest: float) -> Doc:
    """The rule's cut for the lowest cosine-route hit: the highest round cut (to `STEP`) at or
    under it, if it clears it by `MARGIN`, else one step lower."""
    keeps = max(t for t in ROUND_CUTS if t <= lowest + 1e-9)
    margin = lowest - keeps
    cut = keeps if margin >= MARGIN - 1e-9 else round(keeps - STEP, 2)
    return {"keeps_all": keeps, "margin": margin, "cut": cut, "margin_at_cut": lowest - cut}


def check_capture(doc: Mapping[str, Any], where: str) -> None:
    if not isinstance(doc, Mapping) or not {"dataset", "cases", "embedder"} <= doc.keys():
        raise ValueError(f"{where}: not a capture (no dataset, cases or embedder)")
    if doc.get("entry") != ENTRY:
        raise ValueError(f"{where}: not a capture of {ENTRY}")
    if doc.get("instruction") != INSTRUCTION:
        raise ValueError(f"{where}: its instruction is not {INSTRUCTION!r}")


def score(
    captures: Sequence[Mapping[str, Any]],
    e4_instructed: Mapping[str, Mapping[str, Any]],
    e4_plain: Mapping[str, Mapping[str, Any]],
    names: Sequence[str] = (),
) -> Doc:
    """The reproduction check of each rule dataset's capture against `e4_instructed` (by
    dataset), then, only if every one passes, the rule's cut over the four together and the
    pairs left per dataset at it, at `FLOOR`, and v3's (`e4_plain`) at `FLOOR`."""
    docs: dict[str, Mapping[str, Any]] = {}
    for k, doc in enumerate(captures):
        check_capture(doc, names[k] if k < len(names) else f"capture {k + 1}")
        key = dataset_key(doc)
        if key in docs:
            raise ValueError(f"two captures of {key}")
        docs[key] = doc
    missing = [n for n in RULE_DATASETS if n not in docs]
    if missing:
        raise ValueError(f"no capture of {', '.join(missing)}")
    repro = {n: reproduction(docs[n], e4_instructed[n]) for n in RULE_DATASETS}
    out: Doc = {"entry": ENTRY, "instruction": INSTRUCTION, "reproduction": repro}
    if not all(r["reproduced"] for r in repro.values()):
        return {**out, "reproduced": False, "rule": None}
    named = sorted(
        (h, f"{n}/{cid}") for n in RULE_DATASETS for cid, h in cosine_route_hits(docs[n]["cases"])
    )
    if not named:
        raise ValueError("no cosine-route hit on the rule datasets")
    rule = rule_cut(named[0][0])
    cut = rule["cut"]
    pairs: Doc = {}
    for n in RULE_DATASETS:
        v3, at = left_at(e4_plain[n]["cases"], FLOOR), left_at(docs[n]["cases"], cut)
        pairs[n] = {
            "v3_at_floor": v3,
            "candidate_at_floor": left_at(docs[n]["cases"], FLOOR),
            "candidate_at_cut": at,
            "change": at / v3 - 1 if v3 else None,
        }
    v3_total = sum(p["v3_at_floor"] for p in pairs.values())
    at_total = sum(p["candidate_at_cut"] for p in pairs.values())
    return {
        **out,
        "reproduced": True,
        "rule": {
            **rule,
            "cosine_route_hits": len(named),
            "lowest": [{"case": c, "cosine": h} for h, c in named[:5]],
            "pairs": pairs,
            "total": {
                "v3_at_floor": v3_total,
                "candidate_at_cut": at_total,
                "change": at_total / v3_total - 1 if v3_total else None,
            },
        },
    }


def confirm(score_doc: Mapping[str, Any], sweep: Mapping[str, Any]) -> Doc:
    """The rule's cut, stepped down by `STEP` while `threshold_sweep`'s replay of the judged
    `CONFIRM_DATASET` run has fewer cosine-route hits at it than at `FLOOR` (a cut cannot
    lose a hash-route hit). A cut at or under `FLOOR` stands: the run read nothing below."""
    if not score_doc.get("reproduced") or not score_doc.get("rule"):
        raise ValueError("the score did not reproduce the instructed captures: no cut to confirm")
    if CONFIRM_DATASET not in sweep:
        raise ValueError(f"the sweep has no {CONFIRM_DATASET}")
    hits = {round(g["cut"], 2): g["cosine_hits"] for g in sweep[CONFIRM_DATASET]["grid"]}
    if FLOOR not in hits:
        raise ValueError(f"the sweep has no cut {FLOOR}")
    first = cut = float(score_doc["rule"]["cut"])
    steps: list[Doc] = []
    while cut > FLOOR + 1e-9:
        if cut not in hits:
            raise ValueError(f"the sweep has no cut {cut}")
        steps.append({"cut": cut, "cosine_hits": hits[cut]})
        if hits[cut] >= hits[FLOOR]:
            break
        cut = round(cut - STEP, 2)
    return {
        "entry": ENTRY,
        "rule_cut": first,
        "cosine_hits_at_floor": hits[FLOOR],
        "read": steps,
        "cut": cut,
    }


# --- command line --------------------------------------------------------------------------


def _read(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def main(argv: Sequence[str] | None = None) -> int:
    a = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = a.add_subparsers(dest="command", required=True)
    c = sub.add_parser("capture", help="the candidate's pairs on one dataset")
    c.add_argument("dataset", help="a folder name under experiments/datasets/")
    c.add_argument("--out", type=Path, help="the capture JSON (default: stdout)")
    s = sub.add_parser("score", help="check the reproduction, then apply the rule")
    s.add_argument("captures", type=Path, nargs="+")
    s.add_argument("--out", type=Path, help="the score JSON (default: stdout)")
    f = sub.add_parser("confirm", help="read the judged run's replay at the rule's cut")
    f.add_argument("score", type=Path)
    f.add_argument("sweep", type=Path, help="threshold_sweep's output for reimpl-v2")
    f.add_argument("--out", type=Path, help="the confirmation JSON (default: stdout)")
    args = a.parse_args(argv)
    prog = "v4_cut"
    try:
        if args.command == "capture":
            emit(capture(args.dataset), args.out)
        elif args.command == "score":
            e4 = {
                arm: {n: _read(E4_RUNS / f"{arm}-{n}.json") for n in RULE_DATASETS}
                for arm in ("instructed", "plain")
            }
            read = [_read(p) for p in args.captures]
            doc = score(read, e4["instructed"], e4["plain"], [str(p) for p in args.captures])
            emit(doc, args.out)
            if not doc["reproduced"]:
                sys.exit(f"{prog}: the captures do not reproduce the instructed ones: stop")
            print(f"rule cut: {doc['rule']['cut']}", file=sys.stderr)
        else:
            doc = confirm(_read(args.score), _read(args.sweep))
            emit(doc, args.out)
            print(f"cut: {doc['cut']}", file=sys.stderr)
    except (
        ValueError,
        KeyError,
        OSError,
        sqlite3.Error,
        FailedOpenError,
        TokiError,
        subprocess.CalledProcessError,
    ) as e:
        sys.exit(f"{prog}: {e}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
