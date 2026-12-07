"""Runs a dataset of test diffs through `pipeline.check` and scores the findings (A9).

    uv run python -m experiments.runner DATASET_JSON [--config FILE] [--data DIR] [--out FILE]
        [--sample N [--seed S]] [--retrieval]

Each case is a patch applied at the dataset's pinned commit, committed (with git plumbing,
in a scratch clone that shares the cached target's objects), and checked against the index
of that commit, which is built once per config and kept in `--data`. It calls the judge
through `pipeline.make_judge`: the API (a key, and money) or, with `judge_backend = "cli"`,
the `claude` CLI on the subscription. With `--retrieval` it calls no judge: `FlagAllJudge`
flags every candidate, so the run measures what search hands the judge (D21).

Datasets, scoring and the output are described in `experiments/README.md`.
"""

import argparse
import hashlib
import json
import math
import os
import random
import subprocess
import sys
import tempfile
import time
from collections.abc import Callable, Collection, Iterable, Iterator, Mapping, Sequence
from contextlib import AbstractContextManager, closing, contextmanager
from dataclasses import dataclass, replace
from pathlib import Path
from statistics import mean
from typing import Any, cast

from experiments.common import SEED, config_arg, emit
from experiments.target import HONO, REPO_ROOT, TARGETS, Target, fetch
from toki import pipeline
from toki.adapters.files import write_json
from toki.model import (
    Confidence,
    Config,
    FailureEvent,
    Finding,
    Hit,
    IndexInfo,
    Judgement,
    Level,
    LineRange,
    MatchedRange,
    Pair,
    UnitRef,
    Vector,
    Verdict,
    config_to_mapping,
    merge_ranges,
)
from toki.pipeline import CheckResult
from toki.ports import Embedder, Judge, Parser, Repo, Store, VectorIndex
from toki.stages.merge_emit import target_of

# The old name stays: the author is part of the commit hashes the committed datasets pin
# (`fragments-real-v1` records each synthetic base commit in `dataset.json`).
_IDENTITY = ("-c", "user.name=yotadiff-runner", "-c", "user.email=runner@example.invalid")


@dataclass(frozen=True, slots=True)
class Region:
    file: str
    lines: LineRange

    @classmethod
    def from_dict(cls, d: Mapping[str, object]) -> "Region":
        lines = cast(list[int], d["lines"])
        return cls(str(d["file"]), LineRange(lines[0], lines[1]))


@dataclass(frozen=True, slots=True)
class Case:
    id: str
    patch: str  # unified diff text, applied at the dataset's commit
    original: Region  # the existing code the duplicate copies: the ground truth
    planted: Region | None = None  # where the duplicate sits after the patch, if known
    similarity: float | None = None  # token-sequence ratio of original and copy, if given

    @property
    def band(self) -> str | None:
        """The case's similarity band (`SIMILARITY_BANDS`), or None without a similarity."""
        return band_of(self.similarity)


# Similarity bands for reading a result (experiments/README.md), as (name, upper bound).
SIMILARITY_BANDS = (("<0.6", 0.6), ("0.6-0.9", 0.9), (">=0.9", float("inf")))


def band_of(similarity: float | None) -> str | None:
    """The band (`SIMILARITY_BANDS`) of a finite `similarity`, or None without one."""
    if similarity is None:
        return None
    return next(name for name, upper in SIMILARITY_BANDS if similarity < upper)


@dataclass(frozen=True, slots=True)
class Dataset:
    name: str
    version: int
    commit: str
    cases: tuple[Case, ...]
    target: str | None = None  # the target's name, when the document gives it


@dataclass(frozen=True, slots=True)
class Ports:
    """The adapters a run uses; `repo` must read the repository the cases commit into."""

    repo: Repo
    parser: Parser
    embedder: Embedder
    index: VectorIndex
    store: Store
    judge: Judge


def load_dataset(path: Path) -> Dataset:
    """A `dataset.json`: name, version, target (commit, and name if given), and cases whose
    `patch` is a path relative to the file. Patches are read with their line endings kept, so
    a patch to a CRLF file still applies."""
    d = json.loads(path.read_text(encoding="utf-8"))
    cases = []
    for c in d["cases"]:
        with (path.parent / c["patch"]).open(encoding="utf-8", newline="") as f:
            patch = f.read()
        planted = c.get("planted")
        planted = None if planted is None else Region.from_dict(planted)
        original = Region.from_dict(c["original"])
        similarity = _similarity(c["id"], c.get("similarity"))
        cases.append(Case(c["id"], patch, original, planted, similarity))
    target = d["target"]
    return Dataset(d["name"], int(d["version"]), target["commit"], tuple(cases), target.get("name"))


def _similarity(case_id: str, value: object) -> float | None:
    """A case's `similarity`: a finite number or absent, else `ValueError` naming the case."""
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, int | float) or not math.isfinite(value):
        raise ValueError(f"case {case_id}: similarity {value!r} is not a finite number")
    return float(value)


def commit_patch(root: Path, base: str, patch: str, message: str) -> str:
    """A new commit on `base` with `patch` applied, made without touching a working tree."""
    with tempfile.TemporaryDirectory() as tmp:
        env = {**os.environ, "GIT_INDEX_FILE": str(Path(tmp) / "index")}

        def git(*args: str, stdin: str | None = None) -> str:
            # Bytes, not text mode, so the patch's line endings reach git unchanged.
            done = subprocess.run(
                ["git", *_IDENTITY, "-C", str(root), *args],
                input=None if stdin is None else stdin.encode("utf-8"),
                capture_output=True,
                env=env,
                check=True,
            )
            return done.stdout.decode("utf-8").strip()

        git("read-tree", base)
        git("apply", "--cached", "-", stdin=patch)
        return git("commit-tree", git("write-tree"), "-p", base, "-m", message)


def coverage(target: LineRange, ranges: Sequence[LineRange]) -> float:
    """The share of `target`'s lines that `ranges` cover."""
    covered = sum(
        min(r.end, target.end) - max(r.start, target.start) + 1
        for r in merge_ranges(ranges)
        if r.overlaps(target)
    )
    return covered / len(target)


def is_right(case: Case, new: UnitRef, match: UnitRef) -> bool:
    """Whether a (new unit, match unit) pair finds the case's duplicate: `match` overlaps
    `original` and, when the case has `planted`, `new` overlaps that."""
    o, p = case.original, case.planted
    return (match.file == o.file and match.lines.overlaps(o.lines)) and (
        p is None or (new.file == p.file and new.lines.overlaps(p.lines))
    )


@dataclass(frozen=True, slots=True)
class Flag:
    """An actionable finding of one case, scored against the case's ground truth."""

    finding: Finding
    right: bool
    match_coverage: float | None = None  # only for a right flag
    new_coverage: float | None = None  # only for a right flag in a case with `planted`
    # The cosine `rank` sorts by: in a retrieval run, the best of the flag's merge group
    # (`FlagAllJudge.take`); otherwise the finding's own.
    rank_cosine: float = 0.0

    @classmethod
    def score(cls, case: Case, f: Finding, rank_cosine: float | None = None) -> "Flag":
        # A proven finding whose units are hash-only has no cosine: it ranks last.
        cosine = (f.scores.embedding_cosine or 0.0) if rank_cosine is None else rank_cosine
        o, p = case.original, case.planted
        if not is_right(case, f.new_unit, f.match_unit):
            return cls(f, False, rank_cosine=cosine)
        match = coverage(o.lines, [r.match for r in f.matched_ranges])
        new = None if p is None else coverage(p.lines, [r.new for r in f.matched_ranges])
        return cls(f, True, match, new, cosine)

    def to_dict(self) -> dict[str, object]:
        """The finding as `toki check` writes it, plus its score."""
        return {
            **self.finding.to_dict(),
            "right": self.right,
            "match_coverage": self.match_coverage,
            "new_coverage": self.new_coverage,
            "rank_cosine": self.rank_cosine,
        }


@dataclass(frozen=True, slots=True)
class CaseResult:
    case_id: str
    check: CheckResult
    flags: tuple[Flag, ...]
    similarity: float | None = None  # the case's similarity

    @classmethod
    def score(
        cls,
        case: Case,
        check: CheckResult,
        group_cosine: Mapping[tuple[UnitRef, UnitRef], float] | None = None,
    ) -> "CaseResult":
        """`group_cosine` maps a finding's (new unit, match unit) to the cosine to rank it by
        (`FlagAllJudge.take`); a finding not in it ranks by its own."""
        cos = group_cosine or {}
        flags = tuple(
            Flag.score(case, f, cos.get((f.new_unit, f.match_unit)))
            for f in check.findings
            if f.verdict.actionable
        )
        return cls(case.id, check, flags, case.similarity)

    @property
    def band(self) -> str | None:
        return band_of(self.similarity)

    @property
    def hit(self) -> bool:
        return self.rank is not None

    @property
    def rank(self) -> int | None:
        """The 1-based place of the first right flag among the case's flags by `rank_cosine`,
        highest first; None without a right flag."""
        ranked = sorted(self.flags, key=lambda f: -f.rank_cosine)
        return next((i for i, f in enumerate(ranked, 1) if f.right), None)

    def to_dict(self) -> dict[str, object]:
        check = self.check.to_dict()
        return {
            "id": self.case_id,
            "similarity": self.similarity,
            "band": self.band,
            "head": self.check.head,
            "status": check["status"],
            "failure": check["failure"],
            "hit": self.hit,
            "rank": self.rank,
            "flags": [f.to_dict() for f in self.flags],
            "counts": check["counts"],
            "latency_s": check["latency_s"],
        }


def metrics(results: Sequence[CaseResult]) -> dict[str, object]:
    """Recall, precision and localisation over scored cases (`experiments/README.md`)."""
    flags = [f for r in results for f in r.flags]
    right = [f for f in flags if f.right]
    match_cov = [f.match_coverage for f in right if f.match_coverage is not None]
    new_cov = [f.new_coverage for f in right if f.new_coverage is not None]
    hits = sum(r.hit for r in results)
    ranks = [r.rank for r in results]
    n = len(results)
    return {
        "cases": len(results),
        "failed_open": sum(r.check.failed_open for r in results),
        "hits": hits,
        "flags": len(flags),
        "right_flags": len(right),
        "recall": hits / n if n else None,
        "recall_at_1": sum(k == 1 for k in ranks) / n if n else None,
        "recall_at_5": sum(k is not None and k <= 5 for k in ranks) / n if n else None,
        "mrr": sum(1 / k for k in ranks if k is not None) / n if n else None,
        "precision": len(right) / len(flags) if flags else None,
        "match_coverage": mean(match_cov) if match_cov else None,
        "new_coverage": mean(new_cov) if new_cov else None,
    }


def sample(dataset: Dataset, n: int, seed: int) -> Dataset:
    """`n` of the dataset's cases, drawn with `seed` and spread over the similarity bands in
    proportion to their sizes (largest remainder; cases without a similarity form one more
    band), kept in dataset order. All the cases when `n` is not below their number."""
    if n < 1:
        raise ValueError("a sample needs at least one case")
    if n >= len(dataset.cases):
        return dataset
    by_band: dict[str | None, list[Case]] = {}
    for case in dataset.cases:
        by_band.setdefault(case.band, []).append(case)
    quotas = {b: n * len(cs) / len(dataset.cases) for b, cs in by_band.items()}
    counts = {b: int(q) for b, q in quotas.items()}
    by_remainder = sorted(quotas, key=lambda b: (counts[b] - quotas[b], str(b)))
    for b in by_remainder[: n - sum(counts.values())]:
        counts[b] += 1
    rng = random.Random(seed)
    chosen = {c.id for b, cs in by_band.items() for c in rng.sample(cs, counts[b])}
    return replace(dataset, cases=tuple(c for c in dataset.cases if c.id in chosen))


def metrics_by_band(results: Sequence[CaseResult]) -> dict[str, object]:
    """`metrics` per similarity band, for the bands the cases have; empty without any."""
    by_band: dict[str, list[CaseResult]] = {}
    for r in results:
        if r.band is not None:
            by_band.setdefault(r.band, []).append(r)
    return {name: metrics(by_band[name]) for name, _ in SIMILARITY_BANDS if name in by_band}


def _patch_failed(config: Config, base: str, e: subprocess.CalledProcessError) -> CheckResult:
    """The result of a case whose patch did not apply: failed open, so it counts as a miss."""
    message = (e.stderr or b"").decode("utf-8", "replace").strip() or str(e)
    failure = FailureEvent("apply_patch", type(e).__name__, message, config.version)
    return CheckResult(config.version, (), {}, {}, base, None, failure)


def ensure_index(dataset: Dataset, ports: Ports, config: Config) -> IndexInfo:
    """Index the dataset's commit, unless `pipeline.reusable_build` finds a build of it that a
    check under `config` would take; that build's record."""
    key = pipeline.build_key(config, ports.embedder.identity)
    info = pipeline.reusable_build(ports.repo, ports.store, key, dataset.commit)
    if info is not None:
        return info
    base = ports.repo.resolve(dataset.commit)
    return pipeline.build_index(
        ports.repo, ports.parser, ports.embedder, ports.index, ports.store, config, base
    ).info


def run(dataset: Dataset, ports: Ports, config: Config, root: Path) -> dict[str, object]:
    """Index the dataset's commit (`ensure_index`), check every case, and return the run's
    document. A case whose patch does not apply is recorded as failed open, and the run goes
    on."""
    info = ensure_index(dataset, ports, config)
    base = info.commit
    started = time.perf_counter()
    pipeline.load_build(ports.index, ports.store, info)
    index_load_s = time.perf_counter() - started
    index = _LoadedOnce(ports.index)
    judge = ports.judge
    flag_all = judge if isinstance(judge, FlagAllJudge) else None
    # A retrieval run hands every pair to `FlagAllJudge`, cached or not, so it can record
    # each pair's cosine, and a rerun on one `--data` ranks as the first run did.
    store = ports.store if flag_all is None else _NoVerdictCache(ports.store)
    results = []
    for case in dataset.cases:
        try:
            head = commit_patch(root, base, case.patch, f"case {case.id}")
        except subprocess.CalledProcessError as e:
            check = _patch_failed(config, base, e)
        else:
            check = pipeline.check(
                ports.repo, ports.parser, ports.embedder, index, store, judge, config, base, head
            )  # fmt: skip
        group_cosine = None if flag_all is None else flag_all.take()
        results.append(CaseResult.score(case, check, group_cosine))
    return {
        "dataset": {"name": dataset.name, "version": dataset.version, "commit": base},
        "config": config_to_mapping(config),
        "index_load_s": round(index_load_s, 3),
        "metrics": metrics(results),
        "metrics_by_band": metrics_by_band(results),
        "cases": [r.to_dict() for r in results],
    }


class FlagAllJudge:
    """A `Judge` that calls no model and flags every pair `reuse_existing`, the whole of both
    units as the matched range: a retrieval-only run (D21). Its recall is search's recall,
    its precision and coverage mean nothing.

    It also records the best cosine of each merge group (`merge_emit.target_of`). Stage 8
    gives a group the scores of its widest pair, here always the function-level one, so a
    finding's own cosine can be lower than a block pair's in its group; `take` gives the
    runner the group's best, which `CaseResult.rank` sorts by.
    """

    def __init__(self, prompt_version: str) -> None:
        self._prompt_version = prompt_version
        self._best: dict[tuple[str, str], float] = {}  # merge key -> best cosine
        self._keys: dict[tuple[UnitRef, UnitRef], tuple[str, str]] = {}

    @property
    def prompt_version(self) -> str:
        return self._prompt_version

    def classify(self, pair: Pair, verdicts: frozenset[Verdict], want_ranges: bool) -> Judgement:
        ranges = (MatchedRange(pair.new.lines, pair.match.lines),) if want_ranges else ()
        judgement = Judgement(Verdict.REUSE_EXISTING, Confidence.HIGH, "", "retrieval only", ranges)
        key = target_of(replace(pair, judgement=judgement))
        assert key is not None  # reuse_existing pairs always merge
        cosine = pair.scores.embedding_cosine  # None for a proven pair of a hash-only unit
        if cosine is not None:
            self._best[key] = max(self._best.get(key, cosine), cosine)
        self._keys[(pair.new.ref, pair.match.ref)] = key
        return judgement

    def take(self) -> dict[tuple[UnitRef, UnitRef], float]:
        """The best cosine of each classified pair's merge group, by the pair's (new unit,
        match unit), since the last `take`; then forgets them. A group with no cosine (every
        pair proven, of a hash-only unit) is left out."""
        out = {refs: self._best[key] for refs, key in self._keys.items() if key in self._best}
        self._best, self._keys = {}, {}
        return out


class _NoVerdictCache:
    """A `Store` that never returns a cached verdict; everything else goes to `inner`."""

    def __init__(self, inner: Store) -> None:
        self._inner = inner

    def __getattr__(self, name: str) -> Any:
        return getattr(self._inner, name)

    def get_verdict(self, verdict_key: str, cache_version: str) -> Judgement | None:
        return None


class _LoadedOnce:
    """A `VectorIndex` already loaded once: `load` is a no-op, so each case's check does not
    reread the index, and its latency is the check's own (`index_load_s` holds the load)."""

    def __init__(self, inner: VectorIndex) -> None:
        self._inner = inner

    def add(self, level: Level, ids: Sequence[str], vectors: Vector) -> None:
        self._inner.add(level, ids, vectors)

    def search(
        self, level: Level, queries: Vector, k: int, exclude: frozenset[str]
    ) -> Sequence[Sequence[Hit]]:
        return self._inner.search(level, queries, k, exclude)

    def vectors(self, level: Level, ids: Iterable[str]) -> Mapping[str, Vector]:
        return self._inner.vectors(level, ids)

    def ids(self, level: Level) -> Sequence[str]:
        return self._inner.ids(level)

    def writing(self) -> AbstractContextManager[None]:
        return self._inner.writing()

    def save(self, build: str) -> None:
        self._inner.save(build)

    def prune(self, published: Callable[[], Collection[str]]) -> None:
        self._inner.prune(published)

    def load(self, build: str) -> None:
        pass


def retrieval_config(config: Config) -> Config:
    """`config` for a retrieval-only run: its own `version` and `prompt_version`
    (`FlagAllJudge`'s), so its data dir, its store claim and its cached verdicts are never a
    judged run's. Under hash proof the prompt version stays the config's, since hash proof
    needs one that tells the proof (`Config`); the version alone keeps the run apart."""
    prompt = config.prompt_version if config.hash_min_nodes else "flag-all"
    return replace(config, version=f"{config.version}-retrieval", prompt_version=prompt)


def data_dir(dataset: Dataset, config: Config) -> Path:
    """The default `--data`: one directory per dataset version and per full config, so two
    arms that differ in any setting never share an index, transform or verdict cache, even
    under one `version`."""
    canonical = json.dumps(config_to_mapping(config), sort_keys=True)
    digest = hashlib.sha256(canonical.encode("utf-8")).hexdigest()[:12]
    name = f"{dataset.name}-v{dataset.version}"
    return REPO_ROOT / ".cache" / "experiments" / name / f"{config.version}-{digest}"


def claim_data_dir(data: Path, config: Config) -> None:
    """Records `config` in `data/config.json`, or raises `ValueError` when `data` already
    holds a store made under a different config."""
    path = data / "config.json"
    mine = config_to_mapping(config)
    if path.exists():
        theirs = json.loads(path.read_text(encoding="utf-8"))
        if theirs != mine:
            raise ValueError(f"{data} holds a store made under another config; use a new --data")
        return
    write_json(path, mine)


def check_target(dataset: Dataset, allowed: Iterable[Target] = (HONO,)) -> Target:
    """The pinned target `dataset` is for (hono when it names none); `ValueError` unless its
    name and commit are one of `allowed`, pinned in `experiments/target.py`. The default is
    hono alone, for a caller that clones only hono; one that clones the target it is given
    passes `TARGETS.values()`."""
    allow = {t.name: t for t in allowed}
    target = allow.get(dataset.target or HONO.name)
    if target is None or dataset.commit != target.commit:
        pinned = [target] if target else allow.values()
        fetched = ", ".join(f"{t.name} @ {t.commit}" for t in pinned)
        raise ValueError(
            f"dataset {dataset.name} targets {dataset.target or '?'} @ {dataset.commit}; "
            f"the runner fetches only {fetched}"
        )
    return target


@contextmanager
def scratch_clone(target: Target = HONO) -> Iterator[Path]:
    """A scratch clone of the cached `target` that shares its objects, removed on exit."""
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp) / "repo"
        subprocess.run(
            ["git", "clone", "--quiet", "--shared", "--no-checkout", str(fetch(target)), str(root)],
            check=True,
        )
        yield root


@contextmanager
def open_ports(
    root: Path, data: Path, config: Config, judge: Judge, embedder: Embedder | None = None
) -> Iterator[Ports]:
    """The real adapters for a run on the clone at `root`, with index and store in `data`
    (the store closed on exit), and `config`'s embedder unless one is given."""
    with closing(pipeline.make_store(data)) as store:
        yield Ports(
            pipeline.make_repo(root),
            pipeline.make_parser(),
            embedder if embedder is not None else pipeline.make_embedder(config),
            pipeline.make_index(data),
            store,
            judge,
        )


def main(argv: Sequence[str] | None = None) -> int:
    a = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    a.add_argument("dataset", type=Path)
    a.add_argument("--config", type=Path, help="a versioned TOML config (default: v0)")
    a.add_argument("--data", type=Path, help="index and store (default: .cache/experiments/…)")
    a.add_argument("--out", type=Path, help="write the run's JSON here (default: stdout)")
    a.add_argument("--sample", type=int, help="run N cases, stratified by similarity band")
    a.add_argument("--seed", type=int, default=SEED, help="the sample's seed")
    a.add_argument("--retrieval", action="store_true", help="no judge: flag every candidate")
    args = a.parse_args(argv)
    if args.sample is not None and args.sample < 1:
        a.error("--sample must be at least 1")
    config = config_arg(args.config)
    if args.retrieval:
        config = retrieval_config(config)
    try:
        full = load_dataset(args.dataset)
        dataset = full if args.sample is None else sample(full, args.sample, args.seed)
        data = args.data or data_dir(dataset, config)
        target = check_target(dataset, TARGETS.values())
        claim_data_dir(data, config)
    except ValueError as e:
        sys.exit(f"runner: {e}")
    judge = FlagAllJudge(config.prompt_version) if args.retrieval else pipeline.make_judge(config)
    with scratch_clone(target) as root, open_ports(root, data, config, judge) as ports:
        doc = run(dataset, ports, config, root)
    if args.retrieval:
        doc["judge"] = "flag-all"
    if args.sample is not None:
        doc["sample"] = {"n": len(dataset.cases), "of": len(full.cases), "seed": args.seed}
    emit(doc, args.out)
    m = cast(dict[str, object], doc["metrics"])
    print(f"recall {m['recall']} precision {m['precision']} mrr {m['mrr']}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
