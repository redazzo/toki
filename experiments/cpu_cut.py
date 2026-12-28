"""The CPU model cut: can a smaller local model, at a cut of its own, stand in for v6's
embedding on a machine without a GPU?

    uv run python -m experiments.cpu_cut capture DATASET --arm ARM [--out FILE]
    uv run python -m experiments.cpu_cut score CAPTURE... [--out FILE]

The Question, the rule and the commands are in
`experiments/logs/2026-12-27-phase1-cpu-model-cut.md`.

`capture` runs one arm (`ARMS`: a smaller model, with no instruction) on every case of
`experiments/datasets/<DATASET>/dataset.json`, retrieval only, at `embedding_threshold` 0.0,
and writes each case's pairs as `instruction_check` writes them, `[cosine, proven, right]`.
It makes the dataset's index first, on its own, and records the seconds that took and the
seconds the cases took, with the machine's core count; it refuses a data folder that an
earlier run left, whose build it would reuse.

`score` reads both arms' captures of the four rule datasets and the reference's: the v4 cut
entry's captures (`REFERENCE`), v6's embedding. It refuses an arm's capture whose dataset
snapshot or cases are not the reference's. For each arm it finds the matched cut (the lowest
cut that leaves no more pairs than the reference at `REFERENCE_CUT`), counts, case by case,
the reference's cosine-route hits it keeps there (and the hits only the arm has), and applies
the rule.
"""

import argparse
import os
import sqlite3
import subprocess
import sys
import time
from collections.abc import Mapping, Sequence
from dataclasses import replace
from pathlib import Path
from typing import Any

from experiments.align_grid import FailedOpenError
from experiments.common import config_arg, emit, read_json
from experiments.instruction_check import (
    GRID,
    RULE_DATASETS,
    capture_cases,
    cosine_route_hits,
    dataset_key,
    dataset_metrics,
    left_at,
)
from experiments.runner import (
    check_target,
    data_dir,
    ensure_index,
    load_dataset,
    open_ports,
    retrieval_config,
    scratch_clone,
)
from experiments.target import REPO_ROOT, TARGETS
from experiments.v4_cut import rule_cut
from toki import pipeline
from toki.model import Config, TokiError, config_to_mapping

ENTRY = "experiments/logs/2026-12-27-phase1-cpu-model-cut.md"
ARMS = ("gte", "unixcoder")
REFERENCE = REPO_ROOT / "experiments/logs/runs/2026-12-08-phase1-v4-cut"
REFERENCE_CUT = 0.70  # v6's `embedding_threshold`
POOLED_SHARE = 0.95  # of the reference's cosine-route hits, over the four datasets
DATASET_SHARE = 0.90  # the same, on each dataset
TIE = 4  # arms within this many pooled hits are split by the first index's seconds
TIMED_DATASET = "reimpl-v1"  # hono's first capture: the index the tie is split on
REPORT_CUTS = tuple(round(i / 100, 2) for i in range(30, 96, 5))
CAPTURE_KEYS = {"dataset", "cases", "embedder", "seconds"}
Doc = dict[str, Any]
Cases = Sequence[Mapping[str, Any]]
RefHits = Mapping[str, set[str]]  # the reference's cosine-route hits, case ids by dataset


def arm_config_path(arm: str, target: str) -> Path:
    """The config file of `arm` for `target`: `cpu-<arm>.toml` for hono, `cpu-<arm>-toki.toml`
    for toki; `ValueError` for another arm or target."""
    if arm not in ARMS:
        raise ValueError(f"no arm {arm!r}; one of {', '.join(ARMS)}")
    suffix = {"hono": "", "toki": "-toki"}.get(target)
    if suffix is None:
        raise ValueError(f"no arm config for target {target!r}; one of hono, toki")
    return REPO_ROOT / "experiments" / "configs" / f"cpu-{arm}{suffix}.toml"


def capture_config(arm_config: Config) -> Config:
    """`arm_config` for a capture: its own `version`, and no cosine cut."""
    return replace(arm_config, version=f"{arm_config.version}-capture", embedding_threshold=0.0)


def capture(name: str, arm: str) -> Doc:
    """`arm`'s run of every case of dataset `name`, as `case_record`s, with the seconds its
    first index and its cases took."""
    ds = load_dataset(REPO_ROOT / "experiments" / "datasets" / name / "dataset.json")
    target = ds.target or "hono"
    config = capture_config(config_arg(arm_config_path(arm, target)))
    ran = retrieval_config(config)  # `capture_cases` runs the runner's retrieval mode
    pinned = check_target(ds, TARGETS.values())  # refuse an unpinned target before the model loads
    data = data_dir(ds, ran)
    if data.exists():  # a build there would be reused, and the seconds would not be an index's
        raise ValueError(f"{data} holds an earlier run; delete it, so the first index is timed")
    embedder = pipeline.make_embedder(config)
    with scratch_clone(pinned) as root, open_ports(root, data, ran, embedder) as ports:
        started = time.perf_counter()
        ensure_index(ds, ports, ran)
        index_s = time.perf_counter() - started
    started = time.perf_counter()
    cases = capture_cases(ds, target, config, embedder)
    return {
        "entry": ENTRY,
        "arm": arm,
        "embedder": embedder.identity,
        "config": config_to_mapping(ran),
        "seconds": {
            "index": round(index_s, 1),
            "cases": round(time.perf_counter() - started, 1),
            "cpus": os.cpu_count(),
        },
        **cases,
    }


# --- score ---------------------------------------------------------------------------------


def hit_ids(cases: Cases, cut: float) -> set[str]:
    """The ids of the cases hit by the cosine route alone at `cut`."""
    return {cid for cid, h in cosine_route_hits(cases) if h >= cut}


def matched_cut(by_dataset: Mapping[str, Cases], most: int) -> float | None:
    """The lowest cut of `GRID` at which the datasets together leave at most `most` pairs;
    `None` when the proven pairs alone are more."""
    left = (t for t in GRID if sum(left_at(c, t) for c in by_dataset.values()) <= most)
    return next(left, None)


def at_cut(by_dataset: Mapping[str, Cases], cut: float, ref_hits: RefHits | None = None) -> Doc:
    """Pairs left and cosine-route hits at `cut`, per dataset and pooled. Given the
    reference's hits (`ref_hits`, case ids by dataset), also `kept`, the hits that are the
    reference's too, case by case, and `arm_only`, the hits the reference lacks."""
    per: dict[str, Doc] = {}
    for n, cases in by_dataset.items():
        hits = hit_ids(cases, cut)
        per[n] = {"pairs": left_at(cases, cut), "cosine_hits": len(hits)}
        if ref_hits is not None:
            per[n] |= {"kept": len(hits & ref_hits[n]), "arm_only": len(hits - ref_hits[n])}
    keys = ("pairs", "cosine_hits") + (("kept", "arm_only") if ref_hits is not None else ())
    return {"cut": cut, **{k: sum(d[k] for d in per.values()) for k in keys}, "datasets": per}


def reaching_cut(by_dataset: Mapping[str, Cases], ref_hits: RefHits, need: float) -> float | None:
    """The highest cut of `GRID` at which the datasets together keep at least `need` of the
    reference's hits; `None` when they keep fewer at every cut."""
    reaching = [
        t
        for t in GRID
        if sum(len(hit_ids(c, t) & ref_hits[n]) for n, c in by_dataset.items()) >= need - 1e-9
    ]
    return max(reaching, default=None)


def dataset_summary(cases: Cases) -> Doc:
    """A dataset under one arm, whatever the cut: its cases, proof hits, pairs at cut 0 and
    the AUC of right unproven pairs against the other unproven ones, as `dataset_metrics`
    counts them."""
    m = dataset_metrics(cases, {})
    return {
        "cases": m["cases"],
        "proof_hits": m["proof_hits"],
        "pairs_at_0": m["at"]["0"]["pairs"],
        "auc": m["auc"],
    }


def arm_reading(by_dataset: Mapping[str, Cases], reference: Doc, ref_hits: RefHits) -> Doc:
    """One arm against `reference` (the reference's `at_cut` at its own cut) and its hits by
    case (`ref_hits`): its matched cut and what it has there, whether it qualifies (by the
    reference's hits it keeps), the cut that still keeps `POOLED_SHARE` of them, its
    keep-every-hit cut (none for a lowest hit under 0, which `rule_cut` has no cut for), and
    its figures over `REPORT_CUTS`."""

    def at(cut: float) -> Doc:
        return at_cut(by_dataset, cut, ref_hits)

    cut = matched_cut(by_dataset, reference["pairs"])
    matched = None if cut is None else at(cut)
    pooled_need = POOLED_SHARE * reference["cosine_hits"]
    short: list[str] = []
    if matched is None:
        short.append("no cut leaves as few pairs as the reference")
    else:
        if matched["kept"] < pooled_need - 1e-9:
            short.append("pooled")
        short += [
            n
            for n, d in matched["datasets"].items()
            if d["kept"] < DATASET_SHARE * len(ref_hits[n]) - 1e-9
        ]
    reach = reaching_cut(by_dataset, ref_hits, pooled_need)
    lowest = min((h for c in by_dataset.values() for _, h in cosine_route_hits(c)), default=None)
    keeps = None if lowest is None or lowest < 0 else rule_cut(lowest)
    return {
        "matched": matched,
        "qualifies": not short,
        "short_on": short,
        "reaching": None if reach is None else at(reach),
        "keeps_all": None if keeps is None else {**keeps, **at(keeps["cut"])},
        "datasets": {n: dataset_summary(c) for n, c in by_dataset.items()},
        "grid": [at(t) for t in REPORT_CUTS],
    }


def recommend(
    readings: Mapping[str, Doc], index_s: Mapping[str, float], cpus: Mapping[str, object]
) -> Doc:
    """The rule's steps 3 and 4 over the arms' readings: the qualifying arm with the most
    pooled hits kept at its matched cut, the faster first index of `TIMED_DATASET` deciding
    between arms within `TIE` hits; no arm when none qualifies, or when the tied arms were
    timed on machines of different core counts (`cpus`), whose seconds do not compare."""
    hits = {a: r["matched"]["kept"] for a, r in readings.items() if r["qualifies"]}
    if not hits:
        return {"arm": None, "why": "no arm qualifies"}
    best = max(hits.values())
    close = [a for a, h in hits.items() if best - h <= TIE]
    if len(close) == 1:
        return {"arm": close[0], "why": "the most cosine-route hits of the qualifying arms"}
    tied = f"within {TIE} hits of {', '.join(close)}"
    if len({cpus[a] for a in close}) > 1:
        return {"arm": None, "why": f"{tied}, timed on machines of different core counts"}
    return {"arm": min(close, key=lambda a: index_s[a]), "why": f"{tied}; the faster first index"}


def check_capture(doc: Mapping[str, Any], where: str) -> str:
    """`doc`'s arm, once it is a capture of this entry."""
    if not isinstance(doc, Mapping) or not doc.keys() >= CAPTURE_KEYS:
        raise ValueError(f"{where}: not a capture (no dataset, cases, embedder or seconds)")
    if doc.get("entry") != ENTRY or doc.get("arm") not in ARMS:
        raise ValueError(f"{where}: not a capture of an arm of {ENTRY}")
    return str(doc["arm"])


def score(
    captures: Sequence[Mapping[str, Any]],
    reference: Mapping[str, Mapping[str, Any]],
    names: Sequence[str] = (),
) -> Doc:
    """Each arm's reading against `reference` (the reference's captures by dataset), and the
    rule. `names` (the captures' files) label a refused capture."""
    lacking = [n for n in RULE_DATASETS if n not in reference]
    if lacking:
        raise ValueError(f"no reference capture of {', '.join(lacking)} in {REFERENCE}")
    docs: dict[str, dict[str, Mapping[str, Any]]] = {a: {} for a in ARMS}
    for k, doc in enumerate(captures):
        where = names[k] if k < len(names) else f"capture {k + 1}"
        arm, name = check_capture(doc, where), dataset_key(doc)
        if name in docs[arm]:
            raise ValueError(f"two captures of {arm}/{name}")
        if name not in RULE_DATASETS:
            raise ValueError(f"{where}: {name} is not a rule dataset")
        ref = reference[name]
        if doc["dataset"] != ref["dataset"] or (
            [c["id"] for c in doc["cases"]] != [c["id"] for c in ref["cases"]]
        ):
            raise ValueError(f"{where}: not the reference's snapshot and cases of {name}")
        docs[arm][name] = doc
    missing = [f"{a}/{n}" for a in ARMS for n in RULE_DATASETS if n not in docs[a]]
    if missing:
        raise ValueError(f"no capture of {', '.join(missing)}")
    embedders = {a: sorted({str(d["embedder"]) for d in docs[a].values()}) for a in ARMS}
    mixed = [a for a in ARMS if len(embedders[a]) > 1]
    if mixed:  # cosines of two embedders, a GPU's and a CPU's say, do not pool
        raise ValueError(f"the captures of {', '.join(mixed)} are of more than one embedder")
    ref_cases = {n: reference[n]["cases"] for n in RULE_DATASETS}
    ref_at = at_cut(ref_cases, REFERENCE_CUT)
    ref_hits = {n: hit_ids(c, REFERENCE_CUT) for n, c in ref_cases.items()}
    readings = {
        arm: arm_reading({n: docs[arm][n]["cases"] for n in RULE_DATASETS}, ref_at, ref_hits)
        for arm in ARMS
    }
    seconds = {arm: {n: docs[arm][n]["seconds"] for n in RULE_DATASETS} for arm in ARMS}
    index_s = {arm: float(seconds[arm][TIMED_DATASET]["index"]) for arm in ARMS}
    cpus = {arm: seconds[arm][TIMED_DATASET].get("cpus") for arm in ARMS}
    return {
        "entry": ENTRY,
        "reference": {
            "embedder": sorted({str(reference[n].get("embedder")) for n in RULE_DATASETS}),
            **ref_at,
            "datasets": {
                n: {**ref_at["datasets"][n], **dataset_summary(reference[n]["cases"])}
                for n in RULE_DATASETS
            },
        },
        "embedders": embedders,
        "arms": readings,
        "seconds": seconds,
        "recommended": recommend(readings, index_s, cpus),
    }


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=(__doc__ or "").split("\n\n")[0])
    sub = parser.add_subparsers(dest="command", required=True)
    cap = sub.add_parser("capture", help="one arm's pairs on every case of a dataset")
    cap.add_argument("dataset", help="a folder of experiments/datasets, such as reimpl-v2")
    cap.add_argument("--arm", required=True, choices=ARMS)
    cap.add_argument("--out", type=Path)
    sc = sub.add_parser("score", help="the arms' readings against the reference, and the rule")
    sc.add_argument("captures", nargs="+", type=Path)
    sc.add_argument("--out", type=Path)
    args = parser.parse_args(argv)
    try:
        if args.command == "capture":
            doc = capture(args.dataset, args.arm)
        else:
            reference = {
                dataset_key(d): d for d in map(read_json, sorted(REFERENCE.glob("capture-*.json")))
            }
            names = [str(p) for p in args.captures]
            doc = score([read_json(p) for p in args.captures], reference, names)
        emit(doc, args.out)
    except (
        ValueError,
        KeyError,
        TypeError,
        OSError,
        sqlite3.Error,
        FailedOpenError,
        TokiError,
        subprocess.CalledProcessError,
    ) as e:  # the errors `v4_cut.main` ends in one line on, and a capture of the wrong shape
        print(f"cpu_cut: {e}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
