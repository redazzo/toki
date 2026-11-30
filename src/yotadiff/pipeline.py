"""The composition root: wires adapters to ports, chains the stages, enforces the time
budget (N2) and fails open (N6). See ADR-0001.

- `build_index` reads every file at one commit, keeps the units that pass the F4 filter,
  embeds them, fits the vector transform once per config version (N4) and fills the vector
  index and the store.
  It then prunes old builds (ADR-0009). `reusable_build` finds the published build that
  `yotadiff index --if-missing` returns instead (ADR-0013).
- `check` runs stages 1-8 on the diff from `base` to `head` against the index of `base`. Any
  exception, or a time budget that runs out, gives no findings and a logged
  `FailureEvent`, so the review stage proceeds (N6). It builds stage 8's module map first
  (ADR-0012), with each module's public surface; a derived file or surface it cannot read
  logs a `ModuleMapEvent`, and a map that cannot be built gives the F14 fallback and one.
- `sweep` scans one commit's build for copy and near-copy groups, leaves out the deliberate
  copies `.yotadiff/sweep.toml` declares, judges whole groups in queue order within
  `sweep_judge_budget` calls (skipping a group that does not fit), and reports them
  (ADR-0015). It does not fail open: a setup error raises, a failed judge call leaves its
  pair unjudged and is counted, and three failed calls in a row stop the judging.
- `run_index`, `run_check` and `run_sweep` build the real adapters with the `make_*`
  factories, then call those three. Tests swap a factory for a fake with `monkeypatch`.
"""

import time
import uuid
from collections.abc import Iterator, Mapping, Sequence
from contextlib import closing, contextmanager
from contextlib import suppress as suppress_errors
from dataclasses import dataclass, field, replace
from pathlib import Path

import numpy as np

from yotadiff.adapters.module_map import OVERRIDE_PATH, OverrideError, read_module_map
from yotadiff.adapters.sweep_file import read_deliberate_copies
from yotadiff.model import (
    DIFF_WINDOW_STRIDE,
    INDEX_WINDOW_STRIDE,
    SWEEP_FAILURES_IN_A_ROW,
    UNIT_LEVELS,
    VOYAGE_MODEL,
    CandidateGroup,
    Config,
    FailureEvent,
    FileExports,
    Finding,
    FittedTransform,
    IndexInfo,
    JudgeBackend,
    Judgement,
    JudgeRefusedError,
    Level,
    Module,
    ModuleMap,
    ModuleMapEvent,
    ModuleMapMode,
    Pair,
    StageError,
    SweepResult,
    Unit,
    Vector,
    Verdict,
    YotadiffError,
    apply_transform,
    extend_digest,
    overlaps_any,
    path_excluded,
    resolve_public,
    statement_windows,
    text_hash,
)
from yotadiff.ports import Embedder, Judge, Parser, Repo, Store, VectorIndex
from yotadiff.stages.align import align
from yotadiff.stages.deliberate import deliberate
from yotadiff.stages.embed import VectorCache, embed, embed_raw, fit_transform
from yotadiff.stages.emit_groups import emit_groups
from yotadiff.stages.group import group
from yotadiff.stages.judge import check_prompt_version, judge
from yotadiff.stages.map_units import map_units
from yotadiff.stages.merge_emit import merge_emit
from yotadiff.stages.prepare import prepare
from yotadiff.stages.search import search, search_windows
from yotadiff.stages.suppress import suppress

_PIPELINE = "pipeline"
_LOAD_INDEX = "load_index"
# How many commits' builds a data directory keeps per config version (ADR-0009).
KEEP_COMMITS = 5


class BudgetExceededError(YotadiffError):
    """The check's time budget (`Config.time_budget_s`) ran out before `stage` could start."""

    def __init__(self, stage: str, budget_s: float) -> None:
        super().__init__(f"time budget of {budget_s:g} s ran out before {stage}")
        self.stage = stage


class NothingToIndexError(StageError):
    """No unit at the commit passes the F4 filter, so there is nothing to index, and no check
    against it has anything to compare with. `cli.py` gives it its own exit code."""


@dataclass(frozen=True, slots=True)
class IndexResult:
    """What `build_index` did: the recorded `IndexInfo`, counts and seconds per step. A
    `reused` result (`reused_build`) built nothing: its work counts are 0."""

    info: IndexInfo
    files: int
    units_parsed: int
    transform_fitted: bool  # False when the config version's stored transform was reused
    vectors_cached: int  # distinct pieces read from the vector cache
    vectors_embedded: int  # distinct pieces the embedder ran on
    latency_s: Mapping[str, float]
    builds_pruned: int = 0  # records removed; leftover files are not counted
    prune_error: str | None = None  # why pruning failed; the build itself stands
    reused: bool = False  # True when `--if-missing` found the build published (ADR-0013)

    @classmethod
    def reused_build(cls, info: IndexInfo, latency_s: Mapping[str, float]) -> "IndexResult":
        """The result of reusing the published build `info`: nothing parsed, embedded or pruned."""
        return cls(info, 0, 0, False, 0, 0, latency_s, reused=True)

    def to_dict(self) -> dict[str, object]:
        return {
            "commit": self.info.commit,
            "config_version": self.info.config_version,
            "build": self.info.build,
            "reused": self.reused,
            "files": self.files,
            "units_parsed": self.units_parsed,
            "functions": self.info.functions,
            "blocks": self.info.blocks,
            "windows": self.info.windows,
            "transform_fitted": self.transform_fitted,
            "vectors_cached": self.vectors_cached,
            "vectors_embedded": self.vectors_embedded,
            "builds_pruned": self.builds_pruned,
            "prune_error": self.prune_error,
            "latency_s": _rounded(self.latency_s),
        }


@dataclass(frozen=True, slots=True)
class CheckResult:
    """What `check` produced: findings, or none and the failure when it failed open."""

    config_version: str
    findings: tuple[Finding, ...]
    latency_s: Mapping[str, float]
    counts: Mapping[str, int]
    base: str | None = None
    head: str | None = None
    failure: FailureEvent | None = None
    # The map stage 8 used, or had when the check failed open (the fallback until read);
    # None only from a caller that runs no check (experiments/runner.py's setup failures).
    module_map: ModuleMap | None = None

    @property
    def failed_open(self) -> bool:
        return self.failure is not None

    def to_dict(self) -> dict[str, object]:
        """The findings document `yotadiff check` writes (pipeline reference doc)."""
        failure = None
        if self.failure is not None:
            failure = {
                "stage": self.failure.stage,
                "error_type": self.failure.error_type,
                "message": self.failure.message,
            }
        return {
            "status": "failed_open" if self.failed_open else "ok",
            "config_version": self.config_version,
            "base": self.base,
            "head": self.head,
            "module_map": None if self.module_map is None else self.module_map.to_dict(),
            "findings": [f.to_dict() for f in self.findings],
            "failure": failure,
            "latency_s": _rounded(self.latency_s),
            "counts": dict(self.counts),
        }


# --- Index build ---------------------------------------------------------------------------


def build_index(
    repo: Repo,
    parser: Parser,
    embedder: Embedder,
    index: VectorIndex,
    store: Store,
    config: Config,
    rev: str,
) -> IndexResult:
    """Index every unit at `rev` that passes the F4 filter, at both unit levels, and persist it.

    `index` should be empty: the units go in, then `index.save` writes it under a new build id.
    The transform is fitted on both levels' raw vectors together, the first time a config
    version is indexed, and kept in the store; a later build under the same version reuses it,
    since refitting would move every vector and threshold (N4). The store gets the kept units
    and an `IndexInfo` naming the commit and config version, which `check` picks it by. With
    `config.windows_enabled` the kept functions' statement windows go into the index and the
    store too, embedded like units but left out of the fit (ADR-0008). Texts an earlier build
    embedded, under the same `Embedder.identity`, reuse its vectors from the store. The units
    and the `IndexInfo` are published last, in one step, so a build that stops part-way leaves
    the earlier builds as they were (ADR-0009). Old builds are pruned after that (`old_builds`);
    a failure there does not fail the build, and is the result's `prune_error`.

    Files matching `config.exclude_globs` are skipped before they are read (`parse_at`);
    `prepare` still filters the units of the rest. Errors propagate: an index build is run
    by hand, so it does not fail open. No unit kept at all raises `NothingToIndexError`.
    """
    latency: dict[str, float] = {}
    _check_embedder(embedder, config)
    cache = VectorCache(store, embedder)
    commit = repo.resolve(rev)
    with _timed(latency, "parse"):
        paths, units = parse_at(repo, parser, config, commit)
    with _timed(latency, "prepare"):
        kept = prepare(units, config)
    if not kept:
        raise NothingToIndexError(_PIPELINE, f"no unit at {commit[:12]} passes the F4 filter")
    with _timed(latency, "embed"):
        raw = embed_raw(kept, cache, config)
    with _timed(latency, "fit_transform"):
        transform = store.get_transform(config.version)
        fitted = transform is None
        if transform is None:
            store.put_transform(config.version, fit_transform(raw, config))
            # Read back: a build running beside this one may have stored its own first.
            transform = store.get_transform(config.version)
            if transform is None:
                raise StageError(_PIPELINE, f"no transform stored for config {config.version!r}")
        vectors = apply_transform(raw, transform, parts=config.representation.parts)
    windows: tuple[Unit, ...] = ()
    if config.windows_enabled:
        with _timed(latency, "windows"):
            made = (w for u in kept for w in statement_windows(u, INDEX_WINDOW_STRIDE))
            windows = prepare(made, config)
            window_vectors = embed(windows, cache, config, transform)
    build = uuid.uuid4().hex
    with index.writing():
        with _timed(latency, "index"):
            for level in UNIT_LEVELS:
                rows = [i for i, u in enumerate(kept) if u.level is level]
                index.add(level, [kept[i].id for i in rows], vectors[rows])
            if windows:
                index.add(Level.WINDOW, [w.id for w in windows], window_vectors)
            index.save(build)
        with _timed(latency, "store"):
            info = IndexInfo(
                commit=commit,
                config_version=config.version,
                functions=sum(u.level is Level.FUNCTION for u in kept),
                blocks=sum(u.level is Level.BLOCK for u in kept),
                windows=len(windows) if config.windows_enabled else None,
                build=build,
            )
            store.publish_build(info, (*kept, *windows))
    pruned = 0
    prune_error = None
    with _timed(latency, "prune"):
        try:
            old = old_builds(store.get_builds())
            store.remove_builds(old)  # durably, before their files go
            pruned = len(old)
            index.prune(lambda: {i.build for i in store.get_builds()})
        except Exception as e:  # the build is published, so it must not be reported as failed
            prune_error = f"{type(e).__name__}: {e}"
    latency["total"] = sum(latency.values())
    return IndexResult(
        info=info,
        files=len(paths),
        units_parsed=len(units),
        transform_fitted=fitted,
        vectors_cached=cache.hits,
        vectors_embedded=cache.misses,
        latency_s=latency,
        builds_pruned=pruned,
        prune_error=prune_error,
    )


def old_builds(builds: Sequence[IndexInfo]) -> list[str]:
    """The ids to prune among `builds` (newest first): all but the latest build of each of the
    `KEEP_COMMITS` most recently built commits, per config version (ADR-0009)."""
    commits: dict[str, set[str]] = {}
    old = []
    for info in builds:
        kept = commits.setdefault(info.config_version, set())
        if info.commit in kept or len(kept) >= KEEP_COMMITS:
            old.append(info.build)
        else:
            kept.add(info.commit)
    return old


def find_build(builds: Sequence[IndexInfo], commit: str, config_version: str) -> IndexInfo | None:
    """The latest build of `commit` under `config_version` among `builds` (newest first)."""
    wanted = (commit, config_version)
    return next((i for i in builds if (i.commit, i.config_version) == wanted), None)


def reusable_build(repo: Repo, store: Store, config: Config, rev: str) -> IndexInfo | None:
    """The published build `yotadiff index --if-missing` returns instead of building
    (ADR-0013): the latest build of `rev`'s commit under `config.version`, as a check picks it,
    unless it lacks the windows `config` wants, which a check would refuse."""
    info = find_build(store.get_builds(), repo.resolve(rev), config.version)
    if info is None or _lacks_windows(info, config):
        return None
    return info


def _lacks_windows(info: IndexInfo, config: Config) -> bool:
    """Built without statement windows where `config` wants them. The version check misses
    this when a config gains windows but keeps its version."""
    return config.windows_enabled and info.windows is None


def parse_at(
    repo: Repo, parser: Parser, config: Config, commit: str
) -> tuple[list[str], list[Unit]]:
    """The files at `commit` the parser supports and `config.exclude_globs` keeps, and every
    unit parsed from them, before the F4 filter (`prepare`)."""
    paths = [
        p
        for p in repo.files_at(commit)
        if parser.supports(p) and not path_excluded(p, config.exclude_globs)
    ]
    return paths, [u for p in paths for u in parser.parse(p, repo.read_file(commit, p))]


# --- Diff check ----------------------------------------------------------------------------


def check(
    repo: Repo,
    parser: Parser,
    embedder: Embedder,
    index: VectorIndex,
    store: Store,
    judge_port: Judge,
    config: Config,
    base: str,
    head: str,
    *,
    started_at: float | None = None,
) -> CheckResult:
    """Stages 1-8 on the diff from `base` to `head`, against the index built at `base`.

    `started_at` (a `time.monotonic()` reading) starts the budget clock earlier, e.g. before
    the adapters were built; it defaults to now. A stage starts only while budget remains,
    and the judge checks it again before each call, since its calls are the slow part.
    Stage 6 runs only when `Config.alignment_enabled`, and the search of the diff's statement
    windows (the `windows` step) only when `Config.windows_enabled`. Seconds per stage
    and pair counts go in the result. With `Config.module_map` `repository`, the module map
    is read at `head` (the `module_map` step); any error there logs a `module_map_fallback`
    event and the check goes on with the F14 fallback (ADR-0012, N6).

    Never raises: any exception (a `YotadiffError` or a bug) or a budget overrun is logged
    as a `FailureEvent` through `store`, and the result has no findings (N6).
    """
    now = time.monotonic()
    run = _Run(config, now if started_at is None else started_at, begun=now)
    try:
        with run.stage(_LOAD_INDEX):
            run.base, run.head = repo.resolve(base), repo.resolve(head)
            transform = _load_index(index, store, embedder, config, run.base)
        if config.module_map is ModuleMapMode.REPOSITORY:
            with run.stage("module_map"):
                run.module_map = _read_module_map(repo, parser, store, config, run.head)
        with run.stage("map_units"):
            diff = map_units(repo, parser, run.base, run.head)
            run.counts["units_touched"] = len(diff.units)
            run.counts["excluded"] = len(diff.excluded)
        with run.stage("prepare"):
            units = prepare(diff.units, config)
            run.counts["units_checked"] = len(units)
        with run.stage("embed"):
            vectors = embed(units, embedder, config, transform)
        with run.stage("search"):
            pairs = search(units, vectors, diff.excluded, index, store, config)
            run.counts["pairs_searched"] = len(pairs)
        if config.windows_enabled:
            with run.stage("windows"):
                made = (w for u in units for w in statement_windows(u, DIFF_WINDOW_STRIDE))
                changed = (w for w in made if overlaps_any(w.lines, w.changed_lines))
                windows = prepare(changed, config)
                pairs = search_windows(
                    pairs,
                    units,
                    vectors,
                    windows,
                    embed(windows, embedder, config, transform),
                    diff.excluded,
                    index,
                    store,
                    config,
                )
                run.counts["pairs_from_windows"] = len(pairs) - run.counts["pairs_searched"]
        with run.stage("suppress"):
            by_id = {u.id: vectors[i] for i, u in enumerate(units)}
            pairs = suppress(pairs, by_id, index, store, config)
            run.counts["pairs_kept"] = len(pairs)
        if config.alignment_enabled:
            with run.stage("align"):
                pairs = align(pairs, embedder, transform, config)
        with run.stage("judge"):
            run.counts["judge_calls"] = sum(not p.cached for p in pairs)
            pairs = judge(pairs, _BudgetedJudge(judge_port, run), store, config)
            run.counts["pairs_judged"] = len(pairs)
        with run.stage("merge_emit"):
            findings = merge_emit(pairs, store, config, run.module_map)
            run.counts["findings"] = len(findings)
    except Exception as e:  # fail open on anything (N6); KeyboardInterrupt still stops it
        return run.failed(e, store)
    return run.result(findings)


def _read_module_map(
    repo: Repo, parser: Parser, store: Store, config: Config, head: str
) -> ModuleMap:
    """The module map at `head` with each module's public surface, and a `module_map_partial`
    event for each derived file or surface it could not read; or the fallback and a logged
    `module_map_fallback` event when the map cannot be built: a broken map never blocks a
    check (ADR-0012, N6)."""

    def fallback(source: str, e: Exception) -> ModuleMap:
        detail = f"{type(e).__name__}: {e}"
        store.log_event(ModuleMapEvent("module_map_fallback", source, detail, config.version))
        return ModuleMap.fallback(config.source_roots)

    try:
        files = frozenset(repo.files_at(head))
    except Exception as e:
        return fallback(f"files at {head}", e)
    try:
        module_map = with_public_surfaces(
            read_module_map(repo, head, config.source_roots, files), repo, parser, head, files
        )
    except OverrideError as e:  # only the override is all-or-nothing (decision 6)
        return fallback(OVERRIDE_PATH, e)
    except Exception as e:
        return fallback("the module map", e)
    for file, lost in module_map.unread:
        store.log_event(ModuleMapEvent("module_map_partial", file, lost, config.version))
    return module_map


def with_public_surfaces(
    module_map: ModuleMap, repo: Repo, parser: Parser, head: str, files: frozenset[str]
) -> ModuleMap:
    """`module_map` with the `public` set of every module that has entry files: what those
    files export, re-exports followed (`resolve_public`; design 2.4 in
    `docs/records/2026/2026-11-27-module-map/design.md`). `files` are the files at `head`.
    Each file is read and parsed once. A surface the walk could not follow in full is
    `partial`. A module whose surface cannot be read keeps `public` None (today's rule) and
    the file that failed is added to `unread`. The digest then also covers every file read
    here, so it changes when a surface does."""
    parsed: dict[str, FileExports | None] = {}
    hashes: dict[str, str] = {}  # path -> `text_hash`, for the digest

    failed: dict[str, _SurfaceFileError] = {}  # raised again for every module that reaches it

    def exports_of(path: str) -> FileExports | None:
        if path in failed:
            raise failed[path]
        if path not in parsed:
            exports = None
            if path in files and parser.supports(path):
                try:
                    text = repo.read_file(head, path)
                    hashes[path] = text_hash(text)
                    exports = parser.exports(path, text)
                except Exception as e:
                    failed[path] = _SurfaceFileError(path, e)
                    raise failed[path] from e
            parsed[path] = exports
        return parsed[path]

    modules: list[Module] = []
    unread = list(module_map.unread)
    for module in module_map.modules:
        entries = module.entries
        if entries:
            try:
                public, complete = resolve_public(entries, exports_of, files)
                module = replace(module, public=public, partial=module.partial or not complete)
            except _SurfaceFileError as e:  # one surface lost, not the map (decision 6)
                unread.append((e.path, f"public surface of {module.name}: {e.error}"))
            except Exception as e:
                unread.append((entries[0], f"public surface of {module.name}: {e}"))
        modules.append(module)
    digest = extend_digest(module_map.digest, hashes) if hashes else module_map.digest
    return replace(module_map, modules=tuple(modules), unread=tuple(unread), digest=digest)


class _SurfaceFileError(Exception):
    """A surface file that could not be read or parsed, named for `unread`."""

    def __init__(self, path: str, error: Exception) -> None:
        super().__init__(f"{path}: {error}")
        self.path, self.error = path, error


def load_build(index: VectorIndex, store: Store, info: IndexInfo) -> None:
    """Load the vectors of `info`'s build, and have `store` read its units."""
    index.load(info.build)
    store.use_build(info.build)


def _load_index(
    index: VectorIndex, store: Store, embedder: Embedder, config: Config, base: str
) -> FittedTransform:
    """Load the index built at `base` under `config.version` (exclusion ids are `base` ids;
    vectors live in that version's space), and its transform, after checking it was built
    with windows when `config.windows_enabled`."""
    info = _require_build(store, config, base, "--base")
    if _lacks_windows(info, config):
        raise StageError(
            _LOAD_INDEX, "index built without statement windows; index again under this config"
        )
    transform = store.get_transform(config.version)
    if transform is None:
        raise StageError(_LOAD_INDEX, f"no transform stored for config {config.version!r}")
    _check_embedder(embedder, config)
    load_build(index, store, info)
    if config.windows_enabled and info.windows:
        # A missing window file loads as empty, which would look like a diff with no copy.
        probe = np.zeros((1, transform.width), np.float32)
        if not index.search(Level.WINDOW, probe, 1, frozenset())[0]:
            raise StageError(_LOAD_INDEX, f"the index has lost its {info.windows} windows")
    return transform


def _require_build(store: Store, config: Config, commit: str, flag: str) -> IndexInfo:
    """The latest build of `commit` under `config.version`; a `StageError` naming the builds
    there are when there is none (`flag` names the option that gave the commit)."""
    builds = store.get_builds()
    if not builds:
        raise StageError(_LOAD_INDEX, "the store holds no index; run `yotadiff index` first")
    info = find_build(builds, commit, config.version)
    if info is None:
        held = dict.fromkeys(f"{i.commit[:12]} ({i.config_version})" for i in builds)
        raise StageError(
            _LOAD_INDEX,
            f"no index of {flag} {commit[:12]} under config {config.version!r}; run `yotadiff "
            f"index --rev {commit[:12]}` with this config first; indexed, newest first: "
            + ", ".join(held),
        )
    return info


def _check_embedder(embedder: Embedder, config: Config) -> None:
    if embedder.name != config.embedding_model:
        raise StageError(
            _PIPELINE,
            f"embedder {embedder.name!r} differs from Config.embedding_model "
            f"{config.embedding_model!r}",
        )


@dataclass(slots=True)
class _Run:
    """One check's clock, latency, counts, resolved commits and module map.

    `started_at` starts the budget clock; the time from it to `begun` (now, by default) is
    recorded as `setup` latency, when there is any.
    """

    config: Config
    started_at: float
    latency: dict[str, float] = field(default_factory=dict)
    counts: dict[str, int] = field(default_factory=dict)
    base: str | None = None
    head: str | None = None
    current: str = "setup"
    begun: float = field(default_factory=time.monotonic)
    module_map: ModuleMap = field(init=False)  # the fallback until stage 8's map is read

    def __post_init__(self) -> None:
        self.module_map = ModuleMap.fallback(self.config.source_roots)
        if self.begun > self.started_at:
            self.latency["setup"] = self.begun - self.started_at

    def check_budget(self, stage: str) -> None:
        if time.monotonic() - self.started_at > self.config.time_budget_s:
            raise BudgetExceededError(stage, self.config.time_budget_s)

    @contextmanager
    def stage(self, name: str) -> Iterator[None]:
        self.current = name
        self.check_budget(name)
        with _timed(self.latency, name):
            yield

    def _total(self) -> None:
        self.latency["total"] = time.monotonic() - self.started_at

    def result(self, findings: tuple[Finding, ...]) -> CheckResult:
        self._total()
        return CheckResult(
            self.config.version,
            findings,
            self.latency,
            self.counts,
            self.base,
            self.head,
            module_map=self.module_map,
        )

    def failed(self, error: Exception, store: Store | None) -> CheckResult:
        self._total()
        failure = FailureEvent(
            stage=self.current,
            error_type=type(error).__name__,
            message=str(error),
            config_version=self.config.version,
        )
        if store is not None:
            # A broken store must not stop the review stage either.
            with suppress_errors(Exception):
                store.log_event(failure)
        return CheckResult(
            self.config.version,
            (),
            self.latency,
            self.counts,
            self.base,
            self.head,
            failure,
            self.module_map,
        )


class _BudgetedJudge:
    """A `Judge` that checks the time budget before each call (N2, N6)."""

    def __init__(self, inner: Judge, run: _Run) -> None:
        self._inner = inner
        self._run = run

    @property
    def prompt_version(self) -> str:
        return self._inner.prompt_version

    def classify(self, pair: Pair, verdicts: frozenset[Verdict], want_ranges: bool) -> Judgement:
        self._run.check_budget("judge")
        return self._inner.classify(pair, verdicts, want_ranges)


@contextmanager
def _timed(latency: dict[str, float], name: str) -> Iterator[None]:
    start = time.monotonic()
    try:
        yield
    finally:
        latency[name] = time.monotonic() - start


def _rounded(latency: Mapping[str, float]) -> dict[str, float]:
    return {k: round(v, 4) for k, v in latency.items()}


# --- Sweep -------------------------------------------------------------------------------


def sweep(
    repo: Repo, index: VectorIndex, store: Store, judge_port: Judge, config: Config, rev: str
) -> SweepResult:
    """The copy and near-copy groups of the build of `rev` under `config.version`, judged
    and ranked (ADR-0015).

    Loads that build and reads `.yotadiff/sweep.toml` at the commit, then chains `group`,
    `deliberate`, and per group in queue order `suppress` (drops pairs on the suppression
    list, with their far members, and attaches cached verdicts) and `judge`, then
    `emit_groups`. A group is judged whole, and only while its uncached pairs fit in what is
    left of `sweep_judge_budget`; one that does not fit is skipped (it stays unjudged) and
    the groups after it are tried. Each pair is judged on its own: a call that raises logs a
    `FailureEvent` (step `judge`, the pair's label first in its message), is counted in
    `failed_calls`, and leaves that pair unjudged; after `SWEEP_FAILURES_IN_A_ROW` failed
    calls in a row judging stops, and the groups not yet judged stay unjudged. The review
    stage's time budget does not apply (decision 3).

    Raises on a setup error, before any judge call: no build of the commit under this config
    version (`StageError`), a malformed sweep file (`SweepFileError`), a judge whose prompt
    version differs from the config's, or a unit the `group` stage cannot use.
    """
    commit = repo.resolve(rev)
    load_build(index, store, _require_build(store, config, commit, "--rev"))
    entries = read_deliberate_copies(repo, commit)
    check_prompt_version(judge_port, config)  # before any group is built or judged
    units: list[Unit] = []
    vectors: dict[str, Vector] = {}
    built: list[tuple[Level, int]] = []
    for level in UNIT_LEVELS:
        ids = index.ids(level)
        units += store.get_units(ids).values()
        vectors.update(index.vectors(level, ids))
        built.append((level, len(ids)))
    candidates, scope = group(units, vectors, config)
    groups, counts = deliberate(candidates, entries)
    counter = _CountingJudge(judge_port)
    judged: dict[str, Pair] = {}
    # Judging order, which the report keeps: suppression may lower a group's `rank`, but the
    # queue is not sorted again, so the report lists groups as they were judged.
    queue: list[CandidateGroup] = []
    reached = skipped = 0
    # Neither the budget nor a stop after failures stops the suppression of later groups.
    # Suppression stays in this one loop, after the groups before it are judged, so it
    # attaches their verdicts from the cache: a pair met again in a later group is not judged
    # twice.
    for g in groups:
        kept = suppress(g.pairs, vectors, index, store, config)
        labels = {p.label for p in kept}
        rest = g.without([p for p in g.pairs if p.label not in labels])
        if rest is None:  # every pair is on the suppression list
            continue
        queue.append(rest)
        if counter.stopped:
            continue
        if counter.calls + sum(not p.cached for p in kept) > config.sweep_judge_budget:
            skipped += 1  # a later, smaller group may still fit
            continue
        for pair in kept:
            if counter.stopped:
                break
            try:
                judged.update((p.label, p) for p in judge((pair,), counter, store, config))
            except Exception as e:  # keep what was judged (ADR-0015, decision 3)
                message = f"{pair.label}: {e}"
                store.log_event(FailureEvent("judge", type(e).__name__, message, config.version))
        else:
            reached += 1
    return SweepResult(
        commit=commit,
        config_version=config.version,
        in_scope=scope,
        groups=emit_groups(queue, judged, store, config),
        judged_groups=reached,
        calls=counter.calls,
        deliberate=counts,
        built=tuple(built),
        skipped_groups=skipped,
        failed_calls=counter.failed,
        judge_stopped=counter.stopped,
    )


class _CountingJudge:
    """A `Judge` that counts the calls it passes on, the failed ones, and the failures in a
    row. A verdict from the cache makes no call, so it leaves the run as it is."""

    def __init__(self, inner: Judge) -> None:
        self._inner = inner
        self.calls = 0
        self.failed = 0
        self._in_a_row = 0

    @property
    def stopped(self) -> bool:
        """True after `SWEEP_FAILURES_IN_A_ROW` failed calls in a row."""
        return self._in_a_row >= SWEEP_FAILURES_IN_A_ROW

    @property
    def prompt_version(self) -> str:
        return self._inner.prompt_version

    def classify(self, pair: Pair, verdicts: frozenset[Verdict], want_ranges: bool) -> Judgement:
        self.calls += 1
        try:
            judgement = self._inner.classify(pair, verdicts, want_ranges)
        except JudgeRefusedError:  # the judge answered; the `judge` stage drops the pair
            self._in_a_row = 0
            raise
        except Exception:
            self.failed += 1
            self._in_a_row += 1
            raise
        self._in_a_row = 0
        return judgement


# --- Real adapters -------------------------------------------------------------------------
# The factories `run_index`, `run_check` and `run_sweep` build adapters with. Tests replace
# them.


# Each imports its adapter when called, so the CLI's other paths never load anthropic, faiss
# or tree-sitter.


def make_repo(root: Path) -> Repo:
    from yotadiff.adapters.git_repo import GitRepo

    return GitRepo(root)


def make_parser() -> Parser:
    from yotadiff.adapters.ts_parser import TypeScriptParser

    return TypeScriptParser()


def make_embedder(config: Config) -> Embedder:
    """The Voyage API for `voyage-code-3` (public targets only, ADR-0005), else a local
    Hugging Face model."""
    if config.embedding_model == VOYAGE_MODEL:
        from yotadiff.adapters.voyage_embedder import VoyageEmbedder

        return VoyageEmbedder(config.embedding_model)
    from yotadiff.adapters.hf_embedder import HuggingFaceEmbedder

    return HuggingFaceEmbedder(config.embedding_model)


def make_index(data_dir: Path) -> VectorIndex:
    from yotadiff.adapters.faiss_index import FaissVectorIndex

    return FaissVectorIndex(data_dir / "index")


def make_store(data_dir: Path) -> Store:
    from yotadiff.adapters.sqlite_store import SqliteStore

    return SqliteStore(data_dir / "store.sqlite")


def make_judge(config: Config) -> Judge:
    if config.judge_backend is JudgeBackend.CLI:
        from yotadiff.adapters.claude_cli_judge import ClaudeCliJudge

        return ClaudeCliJudge(config.judge_model, config.judge_effort, config.prompt_version)
    from yotadiff.adapters.claude_judge import ClaudeJudge

    return ClaudeJudge(config.judge_model, config.judge_effort, config.prompt_version)


def run_index(
    repo_root: Path, data_dir: Path, config: Config, rev: str, *, if_missing: bool = False
) -> IndexResult:
    """`build_index` over the real adapters, kept in `data_dir` (`index/`, `store.sqlite`).

    With `if_missing`, a build `reusable_build` finds is returned as reused, and nothing is
    built, published or pruned (ADR-0013). That lookup comes before the embedder is made, so
    a reuse loads no model.
    """
    with closing(make_store(data_dir)) as store:
        repo = make_repo(repo_root)
        if if_missing:
            latency: dict[str, float] = {}
            with _timed(latency, "lookup"):
                info = reusable_build(repo, store, config, rev)
            if info is not None:
                latency["total"] = latency["lookup"]
                return IndexResult.reused_build(info, latency)
        return build_index(
            repo,
            make_parser(),
            make_embedder(config),
            make_index(data_dir),
            store,
            config,
            rev,
        )


def run_check(repo_root: Path, data_dir: Path, config: Config, base: str, head: str) -> CheckResult:
    """`check` over the real adapters and the index in `data_dir`. Never raises.

    Building the adapters counts against the time budget, and a failure there (no API key,
    no model, no store) fails open like a stage's, logged when the store opened.
    """
    started_at = time.monotonic()
    store: Store | None = None
    try:
        store = make_store(data_dir)
        # The judge first: a missing key fails before the embedding model loads.
        judge_port = make_judge(config)
        repo, parser = make_repo(repo_root), make_parser()
        embedder, index = make_embedder(config), make_index(data_dir)
    except Exception as e:  # fail open (N6)
        result = _Run(config, started_at).failed(e, store)
        if store is not None:
            store.close()
        return result
    with closing(store):
        return check(
            repo,
            parser,
            embedder,
            index,
            store,
            judge_port,
            config,
            base,
            head,
            started_at=started_at,
        )


def run_sweep(repo_root: Path, data_dir: Path, config: Config, rev: str) -> SweepResult:
    """`sweep` over the real adapters and the index in `data_dir`. Raises on a setup error,
    an adapter that cannot be built included (ADR-0015, decision 3)."""
    with closing(make_store(data_dir)) as store:
        judge_port = make_judge(config)
        return sweep(make_repo(repo_root), make_index(data_dir), store, judge_port, config, rev)
