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
cut that leaves no more pairs than the reference at `REFERENCE_CUT`), counts the cosine-route
hits there against the reference's, and applies the rule.
"""

import argparse
import os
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


def cosine_hits_at(cases: Cases, cut: float) -> int:
    """The cases hit by the cosine route alone at `cut`."""
    return sum(h >= cut for _, h in cosine_route_hits(cases))


def matched_cut(by_dataset: Mapping[str, Cases], most: int) -> float | None:
    """The lowest cut of `GRID` at which the datasets together leave at most `most` pairs;
    `None` when the proven pairs alone are more."""
    left = (t for t in GRID if sum(left_at(c, t) for c in by_dataset.values()) <= most)
    return next(left, None)


def reaching_cut(by_dataset: Mapping[str, Cases], need: float) -> float | None:
    """The highest cut of `GRID` at which the datasets together have at least `need`
    cosine-route hits; `None` when they have fewer at every cut."""
    reaching = [
        t for t in GRID if sum(cosine_hits_at(c, t) for c in by_dataset.values()) >= need - 1e-9
    ]
    return max(reaching, default=None)


def at_cut(by_dataset: Mapping[str, Cases], cut: float) -> Doc:
    """Pairs left and cosine-route hits at `cut`, per dataset and pooled."""
    per = {
        n: {"pairs": left_at(cases, cut), "cosine_hits": cosine_hits_at(cases, cut)}
        for n, cases in by_dataset.items()
    }
    return {
        "cut": cut,
        "pairs": sum(d["pairs"] for d in per.values()),
        "cosine_hits": sum(d["cosine_hits"] for d in per.values()),
        "datasets": per,
    }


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


def arm_reading(by_dataset: Mapping[str, Cases], reference: Doc) -> Doc:
    """One arm against `reference` (the reference's `at_cut` at its own cut): its matched cut
    and what it has there, whether it qualifies, the cut that reaches `POOLED_SHARE` of the
    reference's hits, its keep-every-hit cut, and its figures over `REPORT_CUTS`."""
    cut = matched_cut(by_dataset, reference["pairs"])
    matched = None if cut is None else at_cut(by_dataset, cut)
    pooled_need = POOLED_SHARE * reference["cosine_hits"]
    short: list[str] = []
    if matched is None:
        short.append("no cut leaves as few pairs as the reference")
    else:
        if matched["cosine_hits"] < pooled_need - 1e-9:
            short.append("pooled")
        short += [
            n
            for n, d in matched["datasets"].items()
            if d["cosine_hits"] < DATASET_SHARE * reference["datasets"][n]["cosine_hits"] - 1e-9
        ]
    reach = reaching_cut(by_dataset, pooled_need)
    lowest = min((h for c in by_dataset.values() for _, h in cosine_route_hits(c)), default=None)
    keeps = None if lowest is None else rule_cut(lowest)
    return {
        "matched": matched,
        "qualifies": not short,
        "short_on": short,
        "reaching": None if reach is None else at_cut(by_dataset, reach),
        "keeps_all": None if keeps is None else {**keeps, **at_cut(by_dataset, keeps["cut"])},
        "datasets": {n: dataset_summary(c) for n, c in by_dataset.items()},
        "grid": [at_cut(by_dataset, t) for t in REPORT_CUTS],
    }


def recommend(readings: Mapping[str, Doc], index_s: Mapping[str, float]) -> Doc:
    """The rule's steps 3 and 4 over the arms' readings: the qualifying arm with the most
    pooled hits at its matched cut, the faster first index of `TIMED_DATASET` deciding
    between arms within `TIE` hits; no arm when none qualifies."""
    hits = {a: r["matched"]["cosine_hits"] for a, r in readings.items() if r["qualifies"]}
    if not hits:
        return {"arm": None, "why": "no arm qualifies"}
    best = max(hits.values())
    close = [a for a, h in hits.items() if best - h <= TIE]
    if len(close) == 1:
        return {"arm": close[0], "why": "the most cosine-route hits of the qualifying arms"}
    arm = min(close, key=lambda a: index_s[a])
    return {"arm": arm, "why": f"within {TIE} hits of {', '.join(close)}; the faster first index"}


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
    ref_at = at_cut({n: reference[n]["cases"] for n in RULE_DATASETS}, REFERENCE_CUT)
    readings = {
        arm: arm_reading({n: docs[arm][n]["cases"] for n in RULE_DATASETS}, ref_at) for arm in ARMS
    }
    seconds = {arm: {n: docs[arm][n]["seconds"] for n in RULE_DATASETS} for arm in ARMS}
    index_s = {arm: float(seconds[arm][TIMED_DATASET]["index"]) for arm in ARMS}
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
        "embedders": {a: sorted({str(d["embedder"]) for d in docs[a].values()}) for a in ARMS},
        "arms": readings,
        "seconds": seconds,
        "recommended": recommend(readings, index_s),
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
    except (ValueError, KeyError, OSError, TokiError, FailedOpenError) as e:
        print(f"cpu_cut: {e}", file=sys.stderr)
        return 1
    emit(doc, args.out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
