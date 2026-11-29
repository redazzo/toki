"""Judged findings on a cached index: the same at v1's cut as on a fresh one?

    uv run --group models python -m experiments.cached_judged_check OUT_FILE [--sample 30]
        [--seed 20261121] [--back 100] [--max-calls 100]

Two arms build the pinned base in new data directories under `e1-original-none`'s retrieval
config: `fresh` with an empty vector cache, and `cached` after building the commit `--back`
commits before the base into the same directory (fetched from the target's URL into the
scratch clone), so the base build reads the texts the two share from the cache. For the
sampled cases of reimpl-v1, reimpl-v2 and partial-v1, each arm's retrieval run lists the pairs
search hands the judge (`align_grid.captured_run`). Pairs under `CUT` (v1's
`embedding_threshold`) are dropped; the rest get their logged verdict from the set's
`e1-original-none` judged store (read from a copy, so the store is not migrated), or one fresh
verdict from the CLI judge, shared by both arms; stages 7 and 8 then run per case, as in
`threshold_sweep.replay`. It stops before any judge call when more than `--max-calls` pairs
need a fresh verdict.

The rule (`logs/2026-11-29-phase1-cached-judged-check.md`, "Question"): per case, the arms give
the same hit and actionable findings, or every pair over the cut in one arm only is explained by
`DRIFT` (`differing`); and no pair's cosine differs between the arms by more than `DRIFT`. Only
public target code goes to the judge (ADR-0003). It needs the embedding model, the network
(to deepen the clone) and the judged data directories under `.cache/experiments/`.
"""

import argparse
import json
import shutil
import subprocess
import sys
import tempfile
from collections.abc import Iterable, Iterator, Mapping, Sequence
from contextlib import closing, contextmanager
from dataclasses import replace
from pathlib import Path
from typing import Any

from experiments.align_grid import captured_run
from experiments.common import SEED, config_arg, stored_verdict
from experiments.e2_verdicts import A_CONFIG, A_RUNS, DATASETS, LOGS, run_hits
from experiments.runner import (
    Case,
    is_right,
    load_dataset,
    retrieval_config,
    sample,
    scratch_clone,
)
from experiments.target import HONO, REPO_ROOT
from experiments.threshold_sweep import CacheOnlyJudge
from yotadiff import pipeline
from yotadiff.adapters.files import write_json
from yotadiff.adapters.sqlite_store import SqliteStore
from yotadiff.model import Config, Finding, Judgement, ModuleMap, Pair, Verdict, config_to_mapping
from yotadiff.ports import Embedder, Judge, Store
from yotadiff.stages.judge import judge
from yotadiff.stages.merge_emit import merge_emit

CUT = 0.65  # config/v1.toml's embedding_threshold
DRIFT = 0.01  # how far two builds of one commit may move a cosine (the log's Question)
NEAR = 5e-5  # the logs' 4-place rounding, for the drift counts
ARMS = ("fresh", "cached")
SWEEP = LOGS / "runs/2026-11-23-phase1-thresholds-and-judge/threshold-sweep.json"
# The judged `e1-original-none` directories, named by the config hash of their day: fields
# added to `Config` since have moved `runner.data_dir`'s hash.
LOGGED = REPO_ROOT / ".cache/experiments/{}/e1-original-none-d02bc1d8a153"

# A pair by its units: (new unit id, match unit id).
Key = tuple[str, str]


def key(pair: Pair) -> Key:
    return (pair.new.id, pair.match.id)


def differing(
    a: Sequence[Pair], b: Sequence[Pair], cut: float = CUT, drift: float = DRIFT
) -> list[dict[str, Any]]:
    """Each pair at or over `cut` in one arm's list and not in the other's, with its cosine in
    each arm (None where that arm's search did not hand it to the judge) and whether rebuild
    drift explains it: within `drift` of `cut` in both arms, or, missing from one, at most
    `drift` above the lowest cosine that arm handed the judge for the same new unit."""
    cos = [{key(p): p.scores.embedding_cosine for p in arm} for arm in (a, b)]
    lowest: list[dict[str, float]] = [{}, {}]
    for i, arm in enumerate((a, b)):
        for p in arm:
            c = p.scores.embedding_cosine
            lowest[i][p.new.id] = min(lowest[i].get(p.new.id, c), c)
    out = []
    for k in sorted(cos[0].keys() | cos[1].keys()):
        ca, cb = cos[0].get(k), cos[1].get(k)
        if (ca is not None and ca >= cut) == (cb is not None and cb >= cut):
            continue
        if ca is not None and cb is not None:
            explained = abs(ca - cut) <= drift and abs(cb - cut) <= drift
        else:
            present, missing_in = (ca, 1) if cb is None else (cb, 0)
            edge = lowest[missing_in].get(k[0])
            explained = edge is not None and present is not None and present <= edge + drift
        out.append({"new": k[0], "match": k[1], "cosine": [ca, cb], "explained": explained})
    return out


def drift_counts(a: Sequence[Pair], b: Sequence[Pair]) -> dict[str, Any]:
    """How far the cosines of the pairs both arms handed the judge moved between them."""
    cb = {key(p): p.scores.embedding_cosine for p in b}
    deltas = [abs(p.scores.embedding_cosine - cb[key(p)]) for p in a if key(p) in cb]
    return {
        "shared_pairs": len(deltas),
        "only_a": len({key(p) for p in a} - cb.keys()),
        "only_b": len(cb.keys() - {key(p) for p in a}),
        "over_near": sum(d > NEAR for d in deltas),
        "over_drift": sum(d > DRIFT for d in deltas),
        "max": max(deltas, default=0.0),
    }


def flag_of(case: Case, f: Finding) -> dict[str, Any]:
    """An actionable finding as the comparison reads it."""
    return {
        "new": f.new_unit.to_dict(),
        "match": f.match_unit.to_dict(),
        "verdict": f.verdict.value,
        "right": is_right(case, f.new_unit, f.match_unit),
    }


def compare_case(
    flags_a: Sequence[Mapping[str, Any]],
    flags_b: Sequence[Mapping[str, Any]],
    pairs_a: Sequence[Pair],
    pairs_b: Sequence[Pair],
) -> dict[str, Any]:
    """Whether one case's hit and findings are the same in both arms, the pairs over the cut in
    one arm only (`differing`), and whether a difference is explained (every such pair is)."""

    def norm(fs: Sequence[Mapping[str, Any]]) -> list[str]:
        return sorted(json.dumps(f, sort_keys=True) for f in fs)

    same = norm(flags_a) == norm(flags_b)
    diff = differing(pairs_a, pairs_b)
    return {
        "same": same,
        "explained": same or (bool(diff) and all(d["explained"] for d in diff)),
        "pairs": diff,
    }


def summary(cases: Sequence[Sequence[Mapping[str, Any]]], kept: int) -> dict[str, Any]:
    """Hits, actionable flags, precision and pairs at or over the cut, over one arm's cases
    (each a list of `flag_of`)."""
    flags = [f for fs in cases for f in fs]
    right = sum(f["right"] for f in flags)
    return {
        "hits": sum(any(f["right"] for f in fs) for fs in cases),
        "flags": len(flags),
        "precision": right / len(flags) if flags else None,
        "judge_calls": kept,
    }


class RecordingJudge:
    """A `Judge` that keeps each fresh call's answer for the output."""

    def __init__(self, inner: Judge) -> None:
        self._inner = inner
        self.calls: list[dict[str, Any]] = []

    @property
    def prompt_version(self) -> str:
        return self._inner.prompt_version

    def classify(self, pair: Pair, verdicts: frozenset[Verdict], want_ranges: bool) -> Judgement:
        j = self._inner.classify(pair, verdicts, want_ranges)
        self.calls.append(
            {
                "new": pair.new.id,
                "match": pair.match.id,
                "cosine": pair.scores.embedding_cosine,
                "verdict": j.verdict.value,
                "confidence": j.confidence.value,
                "reasoning": j.reasoning,
            }
        )
        return j


def logged_dir(name: str, config: Config) -> Path:
    """Set `name`'s judged directory; `ValueError` unless every setting it recorded is
    `config`'s (fields added since are not in its record)."""
    data = Path(str(LOGGED).format(name))
    theirs = json.loads((data / "config.json").read_text(encoding="utf-8"))
    mine = config_to_mapping(config)
    moved = sorted(k for k, v in theirs.items() if mine.get(k) != v)
    if moved:
        raise ValueError(f"{data} was judged under other settings: {moved}")
    return data


@contextmanager
def logged_verdicts(data: Path) -> Iterator[SqliteStore]:
    """The judged store in `data`, opened from a copy, so the original is never migrated."""
    src = data / "store.sqlite"
    if not src.is_file():
        raise FileNotFoundError(f"no store in {data}; run the arm first")
    with tempfile.TemporaryDirectory() as tmp:
        dst = Path(tmp) / "store.sqlite"
        shutil.copyfile(src, dst)
        with closing(SqliteStore(dst)) as store:
            yield store


def seed_commit(root: Path, back: int) -> str:
    """The commit `back` commits before the pinned base, fetched into the clone at `root`."""
    subprocess.run(
        ["git", "-C", str(root), "fetch", "--quiet", "--depth", str(back + 1), HONO.url,
         HONO.commit],
        check=True,
    )  # fmt: skip
    return pipeline.make_repo(root).resolve(f"{HONO.commit}~{back}")


def build_arm(
    root: Path, data: Path, config: Config, embedder: Embedder, seed: str | None
) -> dict[str, Any]:  # fmt: skip
    """Builds the base in `data` (after `seed`, when given, into the same directory); what
    each build did."""
    out: dict[str, Any] = {}
    repo, parser = pipeline.make_repo(root), pipeline.make_parser()
    with closing(pipeline.make_store(data)) as store:
        for name, rev in (("seed", seed), ("base", HONO.commit)):
            if rev is not None:  # each build into a new, empty index object
                index = pipeline.make_index(data)
                r = pipeline.build_index(repo, parser, embedder, index, store, config, rev)
                out[name] = r.to_dict()
    return out


def seed_verdicts(pairs: Iterable[Pair], logged: Store, mem: Store, config: Config) -> None:
    """Copy each pair's verdict from `logged` into `mem`, under the key stage 7 uses
    (`Config.verdict_cache_version`), so `attach` and `replay_case` find it there. `logged`
    is read through `stored_verdict`; `logged_dir` has already checked it was judged under
    `config`."""
    for p in pairs:
        j = stored_verdict(logged, p.verdict_key, config)
        if j is not None:
            mem.put_verdict(p.verdict_key, config.verdict_cache_version, j)


def attach(pairs: Sequence[Pair], verdicts: Store, config: Config) -> list[Pair]:
    """Each pair with its verdict from `verdicts` attached as cached, where it has one, as
    stage 5 attaches it: under `Config.verdict_cache_version`."""
    out = []
    for p in pairs:
        j = verdicts.get_verdict(p.verdict_key, config.verdict_cache_version)
        out.append(p if j is None else replace(p, judgement=j, cached=True))
    return out


def replay_case(
    pairs: Sequence[Pair], judge_: Judge, store: Store, config: Config
) -> list[Finding]:  # fmt: skip
    """Stages 7 and 8 on one case's pairs; its actionable findings."""
    judged = judge(pairs, judge_, store, config)
    mm = ModuleMap.fallback(config.source_roots)
    return [f for f in merge_emit(judged, store, config, mm) if f.verdict.actionable]


def main(argv: Sequence[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    p.add_argument("out_file", type=Path)
    p.add_argument("--sample", type=int, default=30)
    p.add_argument("--seed", type=int, default=SEED)
    p.add_argument("--back", type=int, default=100)
    p.add_argument("--max-calls", type=int, default=100)
    args = p.parse_args(argv)
    config = config_arg(A_CONFIG)
    rconfig = retrieval_config(config)
    embedder = pipeline.make_embedder(config)
    sets = {n: load_dataset(Path(f"experiments/datasets/{n}/dataset.json")) for n in DATASETS}
    samples = {n: sample(ds, args.sample, args.seed) for n, ds in sets.items()}
    captured: dict[str, dict[str, list[tuple[Pair, ...]]]] = {n: {} for n in DATASETS}
    builds: dict[str, Any] = {}
    with scratch_clone() as root, tempfile.TemporaryDirectory() as tmp:
        seed = seed_commit(root, args.back)
        for arm in ARMS:
            data = Path(tmp) / arm
            first = seed if arm == "cached" else None
            builds[arm] = build_arm(root, data, rconfig, embedder, first)
            for n, ds in samples.items():
                _, captured[n][arm] = captured_run(ds, rconfig, root, embedder, data)

    stores: dict[str, SqliteStore] = {}
    need = 0
    for n in DATASETS:
        stores[n] = mem = SqliteStore(":memory:")
        with logged_verdicts(logged_dir(n, config)) as logged:
            above = [p_ for arm in ARMS for ps in captured[n][arm] for p_ in ps
                     if p_.scores.embedding_cosine >= CUT]  # fmt: skip
            seed_verdicts(above, logged, mem, config)
        key = config.verdict_cache_version
        missing = {p_.verdict_key for p_ in above if mem.get_verdict(p_.verdict_key, key) is None}
        need += len(missing)
    if need > args.max_calls:
        sys.exit(f"cached_judged_check: {need} pairs need a fresh verdict, over {args.max_calls}")

    recorder = RecordingJudge(pipeline.make_judge(config)) if need else None
    sweep = json.loads(SWEEP.read_text(encoding="utf-8"))
    out_sets: dict[str, Any] = {}
    unexplained: dict[str, list[str]] = {}
    worst = 0.0
    for n in DATASETS:
        cases = samples[n].cases
        flags: dict[str, list[list[dict[str, Any]]]] = {}
        kept: dict[str, list[list[Pair]]] = {}
        for arm in ARMS:
            kept[arm] = [[p_ for p_ in ps if p_.scores.embedding_cosine >= CUT]
                         for ps in captured[n][arm]]  # fmt: skip
            flags[arm] = []
            for case, ps in zip(cases, kept[arm], strict=True):
                pairs = attach(ps, stores[n], config)
                judge_ = recorder or CacheOnlyJudge(config.prompt_version)
                fs = replay_case(pairs, judge_, stores[n], config)
                flags[arm].append([flag_of(case, f) for f in fs])
        per_case = []
        for i, case in enumerate(cases):
            c = compare_case(
                flags["fresh"][i], flags["cached"][i],
                captured[n]["fresh"][i], captured[n]["cached"][i],
            )  # fmt: skip
            per_case.append({"id": case.id, **{a: flags[a][i] for a in ARMS}, **c})
        unexplained[n] = [c["id"] for c in per_case if not c["explained"]]
        drift = drift_counts(
            [p_ for ps in captured[n]["fresh"] for p_ in ps],
            [p_ for ps in captured[n]["cached"] for p_ in ps],
        )
        worst = max(worst, drift["max"])
        row = next(g for g in sweep[n]["grid"] if g["cut"] == CUT)
        log_hits = run_hits(LOGS / A_RUNS[n])
        arms_doc = {}
        for arm in ARMS:
            hit = {case.id for case, fs in zip(cases, flags[arm], strict=True)
                   if any(f["right"] for f in fs)}  # fmt: skip
            arms_doc[arm] = {
                **summary(flags[arm], sum(len(ps) for ps in kept[arm])),
                "lost_from_log": sorted(log_hits - hit),
                "gained_on_log": sorted(hit - log_hits),
            }
        out_sets[n] = {
            "log": {k: row[k] for k in ("hits", "flags", "precision", "judge_calls")},
            **arms_doc,
            "drift": drift,
            "cases_differ": sum(not c["same"] for c in per_case),
            "unexplained": unexplained[n],
            "cases": per_case,
        }
    for s in stores.values():
        s.close()
    passed = not any(unexplained.values()) and worst <= DRIFT
    doc = {
        "target": HONO.to_dict(),
        "config": config_to_mapping(config),
        "cut": CUT,
        "drift": DRIFT,
        "sample": {"n": args.sample, "seed": args.seed},
        "seed_commit": seed,
        "back": args.back,
        "builds": builds,
        "fresh_judge_calls": [] if recorder is None else recorder.calls,
        "sets": out_sets,
        "rule": {"unexplained": unexplained, "max_drift": worst, "pass": passed},
    }
    write_json(args.out_file, doc)
    print(f"pass {passed}; max drift {worst:.5f}; unexplained {unexplained}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
