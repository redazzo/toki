"""The composition root: wires adapters to ports, chains the stages, enforces the time
budget (N2) and fails open (N6). See ADR-0033.

- `build_index` reads every file at one commit, keeps the units that pass the F4 filter,
  embeds them, fits the vector transform once per build key (N4) and fills the vector
  index and the store; with hash proof on, hash-only units go in the store alone, with their
  statement runs (ADR-0036).
  It then prunes old builds, unless told not to. A build is keyed by commit and `BuildKey`
  (config version, embedder identity, index format; ADR-0040). `reusable_build` finds the
  published build a command uses instead of building, and `embedder_identity` gives the
  key's embedder without loading a model.
- `check` runs stages 1-8 on the diff from `base` to `head` against the index of `base`,
  with no judge (stage 7 is removed; ADR-0035) and no model call but the embedder's. Any
  exception, or a time budget that runs out, gives no findings and a logged
  `FailureEvent`, so the review stage proceeds (N6). It builds stage 8's module map first
  (ADR-0038), with each module's public surface; a derived file or surface it cannot read
  logs a `ModuleMapEvent`, and a map that cannot be built gives the F14 fallback and one.
- `sweep` scans one commit's build for copy and near-copy groups, leaves out the deliberate
  copies `.toki/sweep.toml` declares and the pairs on the suppression list, and reports every
  group left, with no judge and no model call (ADR-0037, decisions 1 to 7). It does not
  fail open: a setup error raises.
- `run_index`, `run_check` and `run_sweep` build the real adapters with the `make_*`
  factories, then call those three. Each finds the build it needs in its data directory, or
  makes it, under the directory's lock (`using_build`): shared while the build is used,
  exclusive per build key while one is made, and pruning only when nobody else holds it
  (ADR-0040, decisions 8 to 11). A check's time budget starts once its base build is found
  or made. Tests swap a factory for a fake with `monkeypatch`.

Each of these functions takes an optional `progress` callback (`Progress`), which `cli.py`
passes through `commands.py` (ADR-0033, decision 6). The pipeline calls it as a long step
moves: `build` when a new build starts, `model` before the embedding model loads, `parse` per
file, `embed` per batch of pieces embedded. Stages never see it: the
pipeline reports from its own loops and from wrappers around the ports it hands them. The
`run_` functions also take `show_bars`, which `cli.py` decides the same way and which goes to
the embedder they make (`make_embedder`): whether a local model shows its download bars.
"""

import time
import uuid
from collections.abc import Callable, Iterable, Iterator, Mapping, Sequence
from contextlib import closing, contextmanager
from contextlib import suppress as suppress_errors
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import NamedTuple

from toki.adapters import home
from toki.adapters.module_map import OVERRIDE_PATH, OverrideError, read_module_map
from toki.adapters.sweep_file import read_deliberate_copies
from toki.model import (
    INDEX_FORMAT,
    MORE_TIME,
    REBUILD,
    UNIT_LEVELS,
    BuildKey,
    CandidateGroup,
    Config,
    FailureEvent,
    FileExports,
    Finding,
    FittedTransform,
    IndexInfo,
    Level,
    Module,
    ModuleMap,
    ModuleMapEvent,
    ModuleMapMode,
    StageError,
    SweepResult,
    TokiError,
    Unit,
    Vector,
    apply_transform,
    extend_digest,
    path_excluded,
    reason_of,
    resolve_public,
    text_hash,
    with_vectors,
)
from toki.ports import Embedder, Parser, Repo, Store, VectorIndex
from toki.stages.align import align
from toki.stages.deliberate import deliberate
from toki.stages.embed import VectorCache, embed, embed_raw, fit_transform
from toki.stages.emit_groups import emit_groups
from toki.stages.group import group
from toki.stages.map_units import map_units
from toki.stages.merge_emit import merge_emit
from toki.stages.prepare import prepare
from toki.stages.search import search
from toki.stages.suppress import suppress

_PIPELINE = "pipeline"
_LOAD_INDEX = "load_index"
# How many commits' builds a data directory keeps per build key (ADR-0040, decision 11).
KEEP_COMMITS = 5

# How a long step reports that it moved (ADR-0033, decision 6): the step's name (`build`,
# `model`, `parse`, `embed`), how much of it is done, and its total when known.
Progress = Callable[[str, int, int | None], None]


class BudgetExceededError(TokiError):
    """The check's time budget (`Config.time_budget_s`) ran out before `stage` could start.
    Its step, where to raise the budget, is the caller's to word (`MORE_TIME`): only it knows
    where the config came from."""

    def __init__(self, stage: str, budget_s: float) -> None:
        super().__init__(f"the check used up its {budget_s:g} s of time", fix=MORE_TIME)
        self.stage = stage


# What a commit with nothing to index lacks, as `NothingToIndexError` and `cli.py` say it: a
# file the parser reads, and a function in it that the config's filter keeps (it drops small
# functions and tests, generated and vendored files).
NO_CODE_TO_INDEX = (
    "no function large enough to index in a file toki reads (tests and generated or vendored"
    " files are left out)"
)


class NothingToIndexError(StageError):
    """No unit at the commit passes the F4 filter, so there is nothing to index, and no check
    against it has anything to compare with. `run_check` and `run_sweep` report it as an
    outcome; from `run_index` it propagates, and `toki index` reports it and exits 0
    (ADR-0040, decision 8)."""

    def __init__(self, commit: str) -> None:
        super().__init__(_PIPELINE, f"{commit[:12]} has {NO_CODE_TO_INDEX}")


class LockError(StageError):
    """Another run kept the data directory's lock from this one for longer than its wait."""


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
    reused: bool = False  # True when the build was found published (ADR-0040, decision 8)
    hash_only: int = 0  # units stored for their statement runs alone, with no vector

    @classmethod
    def reused_build(cls, info: IndexInfo, latency_s: Mapping[str, float]) -> "IndexResult":
        """The result of reusing the published build `info`: nothing parsed, embedded or pruned."""
        return cls(info, 0, 0, False, 0, 0, latency_s, reused=True)

    def to_dict(self) -> dict[str, object]:
        """The document `toki index --json` prints. Always `ok`: a commit with nothing to
        index raises `NothingToIndexError` instead."""
        return {
            "status": "ok",
            "commit": self.info.commit,
            "config_version": self.info.key.config_version,
            "embedder": self.info.key.embedder,
            "index_format": self.info.key.index_format,
            "build": self.info.build,
            "reused": self.reused,
            "files": self.files,
            "units_parsed": self.units_parsed,
            "functions": self.info.functions,
            "blocks": self.info.blocks,
            "hash_only": self.hash_only,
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
    # The base build `run_check` made for this check; None when it found one published.
    built: IndexResult | None = None
    # True when the base has no unit to index, so nothing was checked (not a failure).
    nothing_to_index: bool = False

    @property
    def failed_open(self) -> bool:
        return self.failure is not None

    @property
    def status(self) -> str:
        """The findings document's `status`: `failed_open`, `not_checked` or `ok`."""
        if self.failed_open:
            return "failed_open"
        if self.nothing_to_index:
            return "not_checked"
        return "ok"

    def to_dict(self, overrides: Mapping[str, object] | None = None) -> dict[str, object]:
        """The findings document `toki check` writes (pipeline reference doc), with the config's
        `overrides` as `config_overrides` after `config_version` when given (ADR-0039, d6)."""
        failure = None
        if self.failure is not None:
            failure = {
                "stage": self.failure.stage,
                "error_type": self.failure.error_type,
                "message": self.failure.message,
            }
        return {
            "status": self.status,
            "config_version": self.config_version,
            **({} if overrides is None else {"config_overrides": dict(overrides)}),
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
    *,
    prune: bool = True,
    progress: Progress | None = None,
) -> IndexResult:
    """Index every unit at `rev` that passes the F4 filter, at both unit levels, and persist it.

    `index` should be empty: the units go in, then `index.save` writes it under a new build id.
    The transform is fitted on both levels' raw vectors together, the first time a build key
    (config version, `embedder.identity`, `INDEX_FORMAT`) is indexed, and kept in the store;
    a later build under the same key reuses it, since refitting would move every vector and
    threshold (N4). The store gets the kept units and an `IndexInfo` naming the commit and
    key, which `check` picks it by. With
    hash proof on, the kept units include hash-only ones (ADR-0036): they and their statement
    runs go in the store, but they are not embedded, not in `index` and not counted in the
    `IndexInfo`. Texts
    an earlier build embedded, under the same `Embedder.identity`, reuse its vectors from the
    store. The units and the `IndexInfo` are published last, in one step, so a build that
    stops part-way leaves the earlier builds as they were (ADR-0040). With `prune`, old builds
    are pruned after that (`prune_builds`); a failure there does not fail the build, and is
    the result's `prune_error`. The `run_*` functions pass `prune=False` and prune only when
    no other run holds the lock (`using_build`).

    Files matching `config.exclude_globs` are skipped before they are read (`parse_at`);
    `prepare` still filters the units of the rest. Errors propagate: an index build is run
    by hand, so it does not fail open. No unit kept with a vector raises `NothingToIndexError`.
    `progress` hears of each file parsed and each batch embedded.
    """
    latency: dict[str, float] = {}
    _check_embedder(embedder, config)
    cache = VectorCache(store, _reporting(embedder, progress))
    commit = repo.resolve(rev)
    key = build_key(config, embedder.identity)
    with _timed(latency, "parse"):
        paths, units = parse_at(repo, parser, config, commit, progress)
    with _timed(latency, "prepare"):
        kept = prepare(units, config)
        embedded = with_vectors(kept)
    if not embedded:
        raise NothingToIndexError(commit)
    with _timed(latency, "embed"):
        raw = embed_raw(embedded, cache, config)
    with _timed(latency, "fit_transform"):
        transform = store.get_transform(key)
        fitted = transform is None
        if transform is None:
            store.put_transform(key, fit_transform(raw, config))
            # Read back: a build running beside this one may have stored its own first.
            transform = store.get_transform(key)
            if transform is None:
                raise StageError(
                    _PIPELINE,
                    f"the new index lacks data it needs to compare code, for {_described(key)}",
                )
        vectors = apply_transform(raw, transform, parts=config.representation.parts)
    build = uuid.uuid4().hex
    with index.writing():
        with _timed(latency, "index"):
            for level in UNIT_LEVELS:
                rows = [i for i, u in enumerate(embedded) if u.level is level]
                index.add(level, [embedded[i].id for i in rows], vectors[rows])
            index.save(build)
        with _timed(latency, "store"):
            info = IndexInfo(
                commit=commit,
                key=key,
                functions=sum(u.level is Level.FUNCTION for u in embedded),
                blocks=sum(u.level is Level.BLOCK for u in embedded),
                build=build,
            )
            store.publish_build(info, kept)
    pruned = 0
    prune_error = None
    if prune:
        with _timed(latency, "prune"):
            pruned, prune_error = prune_builds(store, index)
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
        hash_only=len(kept) - len(embedded),
    )


def prune_builds(store: Store, index: VectorIndex) -> tuple[int, str | None]:
    """Remove the builds `old_builds` names, records first, then the index files no record
    names. How many records went, and why pruning failed, if it did: the build before it is
    published, so a failure here must not be reported as the build's."""
    pruned = 0
    try:
        old = old_builds(store.get_builds())
        store.remove_builds(old)  # durably, before their files go
        pruned = len(old)
        index.prune(lambda: {i.build for i in store.get_builds()})
    except Exception as e:
        return pruned, reason_of(e)
    return pruned, None


def old_builds(builds: Sequence[IndexInfo]) -> list[str]:
    """The ids to prune among `builds` (newest first): every build of an index format other
    than `INDEX_FORMAT`, and all but the latest build of each of the `KEEP_COMMITS` most
    recently built commits, per build key (ADR-0040, decision 11)."""
    commits: dict[BuildKey, set[str]] = {}
    old = []
    for info in builds:
        kept = commits.setdefault(info.key, set())
        if (
            info.key.index_format != INDEX_FORMAT
            or info.commit in kept
            or len(kept) >= KEEP_COMMITS
        ):
            old.append(info.build)
        else:
            kept.add(info.commit)
    return old


def find_build(builds: Sequence[IndexInfo], commit: str, key: BuildKey) -> IndexInfo | None:
    """The latest build of `commit` under `key` among `builds` (newest first)."""
    return next((i for i in builds if (i.commit, i.key) == (commit, key)), None)


def reusable_build(repo: Repo, store: Store, key: BuildKey, rev: str) -> IndexInfo | None:
    """The published build a command uses instead of building: the latest build of `rev`'s
    commit under `key`, as a check picks it (ADR-0040, decision 8)."""
    return find_build(store.get_builds(), repo.resolve(rev), key)


def parse_at(
    repo: Repo, parser: Parser, config: Config, commit: str, progress: Progress | None = None
) -> tuple[list[str], list[Unit]]:
    """The files at `commit` the parser supports and `config.exclude_globs` keeps, and every
    unit parsed from them of a kind `config` keeps (`Config.keeps_kind`), before the F4 filter
    (`prepare`); `progress` hears of each file."""
    paths = source_files(config, repo.files_at(commit), parser)
    units: list[Unit] = []
    for done, p in enumerate(paths, 1):
        units += filter(config.keeps_kind, parser.parse(p, repo.read_file(commit, p)))
        if progress is not None:
            progress("parse", done, len(paths))
    return paths, units


# --- Diff check ----------------------------------------------------------------------------


def check(
    repo: Repo,
    parser: Parser,
    embedder: Embedder,
    index: VectorIndex,
    store: Store,
    config: Config,
    base: str,
    head: str,
    *,
    started_at: float | None = None,
    progress: Progress | None = None,
) -> CheckResult:
    """Stages 1-8 on the diff from `base` to `head`, against the index built at `base`; stage 7,
    the judge, is removed (ADR-0035), so no model is called but the embedder.

    `started_at` (a `time.monotonic()` reading) starts the budget clock earlier, e.g. before
    the adapters were built; it defaults to now. A stage starts only while budget remains.
    Stage 6 runs only when `Config.alignment_enabled`. Seconds per stage and pair counts go
    in the result. With `Config.module_map` `repository`, the module map is read at `head`
    (the `module_map` step); any error there logs a `module_map_fallback` event and the check
    goes on with the F14 fallback (ADR-0038, N6).

    Never raises: any exception (a `TokiError` or a bug) or a budget overrun is logged
    as a `FailureEvent` through `store`, and the result has no findings (N6). `progress` hears
    of each batch embedded.
    """
    now = time.monotonic()
    run = _Run(config, now if started_at is None else started_at, begun=now)
    embedder = _reporting(embedder, progress)
    try:
        with run.stage(_LOAD_INDEX):
            run.base, run.head = repo.resolve(base), repo.resolve(head)
            transform = _load_index(index, store, embedder, config, run.base)
        if config.module_map is ModuleMapMode.REPOSITORY:
            with run.stage("module_map"):
                run.module_map = _read_module_map(repo, parser, store, config, run.head)
        with run.stage("map_units"):
            diff = map_units(repo, parser, run.base, run.head, config.keeps_kind)
            run.counts["units_touched"] = len(diff.units)
            run.counts["excluded"] = len(diff.excluded)
        with run.stage("prepare"):
            units = prepare(diff.units, config)  # hash-only ones too, for search (ADR-0036)
            run.counts["units_checked"] = len(units)
        with run.stage("embed"):
            embedded = with_vectors(units)  # hash-only units get no vector (ADR-0036)
            vectors = embed(embedded, embedder, config, transform)
        with run.stage("search"):
            pairs = search(units, vectors, diff.excluded, index, store, config)
            run.counts["pairs_searched"] = len(pairs)
        with run.stage("suppress"):
            by_id = {u.id: vectors[i] for i, u in enumerate(embedded)}
            pairs = suppress(pairs, by_id, index, store, config)
            run.counts["pairs_kept"] = len(pairs)
        if config.alignment_enabled:
            with run.stage("align"):
                pairs = align(pairs, embedder, transform, config)
        with run.stage("merge_emit"):
            findings = merge_emit(pairs, store, config, run.module_map, diff.diffs)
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
    check (ADR-0038, N6)."""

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
    """Load the index built at `base` under the build key of `config.version` and
    `embedder.identity` (exclusion ids are `base` ids; vectors live in that key's space), and
    its transform."""
    _check_embedder(embedder, config)
    key = build_key(config, embedder.identity)
    info = _require_build(store, key, base)
    transform = store.get_transform(key)
    if transform is None:
        raise StageError(
            _LOAD_INDEX,
            f"the index of {base[:12]} is incomplete: it lacks data it needs to compare code,"
            f" for {_described(key)}",
            REBUILD,
        )
    load_build(index, store, info)
    return transform


def _require_build(store: Store, key: BuildKey, commit: str) -> IndexInfo:
    """The latest build of `commit` under `key`; a `StageError` saying how to build it, and
    naming the builds there are, when there is none."""
    builds = store.get_builds()
    info = find_build(builds, commit, key)
    if info is None:
        held = dict.fromkeys(f"{i.commit[:12]} ({_described(i.key)})" for i in builds)
        raise StageError(
            _LOAD_INDEX,
            f"there is no index of {commit[:12]} for {_described(key)} ("
            + ("no commit is indexed yet" if not held else "indexed: " + ", ".join(held))
            + f"); make one with `toki index --rev {commit[:12]}`, with the same -C, --home"
            " and --config as this run",
        )
    return info


def _described(key: BuildKey) -> str:
    return f"config {key.config_version!r} and embedding model {key.embedder}"


def _check_embedder(embedder: Embedder, config: Config) -> None:
    if embedder.name != config.embedding_model:
        raise StageError(
            _PIPELINE,
            f"embedder {embedder.name!r} differs from Config.embedding_model "
            f"{config.embedding_model!r}",
        )
    if config.embedding_instruction:  # skips choosing the adapter when there is none
        suffix = _embedder_adapter(config)[3](config.embedding_model)
        if not embedder.identity.endswith(suffix):
            raise StageError(
                _PIPELINE,
                f"embedder {embedder.identity!r} does not carry Config.embedding_instruction"
                f" (its identity should end {suffix!r}); build it with the instruction",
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
        self.check_budget(name)  # first: a failure then names the step that used the time
        self.current = name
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
            message=reason_of(error),
            config_version=self.config.version,
            fix=error.fix if isinstance(error, TokiError) else None,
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


class _ReportingEmbedder:
    """An `Embedder` that reports to `progress` how many texts it has embedded so far, after
    each `embed` call (a build's vector cache calls it once per chunk of pieces)."""

    def __init__(self, inner: Embedder, progress: Progress) -> None:
        self._inner = inner
        self._progress = progress
        self._done = 0

    @property
    def name(self) -> str:
        return self._inner.name

    @property
    def identity(self) -> str:
        return self._inner.identity

    @property
    def max_tokens(self) -> int:
        return self._inner.max_tokens

    def count_tokens(self, text: str) -> int:
        return self._inner.count_tokens(text)

    def embed(self, texts: Sequence[str]) -> Vector:
        vectors = self._inner.embed(texts)
        if texts:
            self._done += len(texts)
            self._progress("embed", self._done, None)
        return vectors

    def embed_nodes(self, text: str, spans: Sequence[tuple[int, int]]) -> Vector:
        return self._inner.embed_nodes(text, spans)


def _reporting(embedder: Embedder, progress: Progress | None) -> Embedder:
    return embedder if progress is None else _ReportingEmbedder(embedder, progress)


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
    repo: Repo,
    index: VectorIndex,
    store: Store,
    config: Config,
    rev: str,
    *,
    key: BuildKey,
) -> SweepResult:
    """The copy and near-copy groups of the build of `rev` under `key` (`build_key`), ranked
    (ADR-0037, decisions 1 to 7).

    Loads that build and reads `.toki/sweep.toml` at the commit, then chains `group`,
    `deliberate`, and per group in queue order `suppress` (drops pairs on the suppression
    list, with their far members), then `emit_groups`. No group is judged and no model is
    called: every group left is reported. The review stage's time budget does not apply
    (decision 10).

    Raises on a setup error: no build of the commit under this key (`StageError`), a
    malformed sweep file (`SweepFileError`), or a unit the `group` stage cannot use.
    """
    commit = repo.resolve(rev)
    load_build(index, store, _require_build(store, key, commit))
    entries = read_deliberate_copies(repo, commit)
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
    # Queue order, which the report keeps: suppression may lower a group's `rank`, but the
    # queue is not sorted again.
    queue: list[CandidateGroup] = []
    for g in groups:
        labels = {p.label for p in suppress(g.pairs, vectors, index, store, config)}
        rest = g.without([p for p in g.pairs if p.label not in labels])
        if rest is not None:  # None: every pair is on the suppression list
            queue.append(rest)
    return SweepResult(
        commit=commit,
        config_version=config.version,
        embedding_model=config.embedding_model,
        in_scope=scope,
        groups=emit_groups(queue, store, config),
        deliberate=counts,
        built=tuple(built),
    )


# --- Real adapters -------------------------------------------------------------------------
# The factories `run_index`, `run_check` and `run_sweep` build adapters with. Tests replace
# them.


# Each imports its adapter when called, so the CLI's other paths never load torch, faiss or
# tree-sitter.


def make_repo(root: Path) -> Repo:
    from toki.adapters.git_repo import GitRepo

    return GitRepo(root)


def make_parser() -> Parser:
    """One parser for every language toki reads (TypeScript and Python), each built when a file
    of its language is first parsed."""
    from toki.adapters.multi_parser import MultiParser

    return MultiParser()


def source_files(config: Config, paths: Iterable[str], parser: Parser | None = None) -> list[str]:
    """The `paths` the parser supports and `config.exclude_globs` keeps: the files an index
    build reads. `toki status` and the check's warning count them with the parser
    `make_parser` gives, which tells a file's language without loading a grammar."""
    parser = make_parser() if parser is None else parser
    return [p for p in paths if parser.supports(p) and not path_excluded(p, config.exclude_globs)]


def _embedder_adapter(
    config: Config,
) -> tuple[
    Callable[[str, bool | None], Embedder],
    Callable[[str], str],
    Callable[[str], bool | None],
    Callable[[str], str],
]:
    """A factory for `config.embedding_model`'s embedder, taking the model name and
    `show_bars`, its `identity_of`, its readiness check, and the suffix the instruction gives
    an identity, each but the factory taking the model name: a hosted embedding API for a
    `config.hosted_embedder` (ADR-0034, decision 3; no suffix), else a local Hugging Face
    model, whose four all take `config.embedding_instruction` (ADR-0040, decision 1).
    The one place an embedder is chosen; imports its adapter. A hosted API downloads nothing,
    so it ignores `show_bars`, and its check gives None after checking for its key; a local
    model's check says whether its weights are downloaded (`weights_cached`). Each check
    raises `AdapterError` for what would stop the embedder before it embeds, a local model
    with no instruction format under an instruction among them."""
    if config.hosted_embedder:
        from toki.adapters import openai_embedder

        service = openai_embedder.service_for(config)

        def has_key(model: str) -> None:
            openai_embedder.api_key(service)

        return (
            lambda model, show_bars: openai_embedder.OpenAICompatibleEmbedder(model, service),
            lambda model: openai_embedder.identity_of(model, service),
            has_key,
            lambda model: "",
        )
    from toki.adapters import hf_embedder

    instruction = config.embedding_instruction

    def ready(model: str) -> bool:
        hf_embedder.instruction_prefix(model, instruction)  # a model with no format refuses
        return hf_embedder.weights_cached(model)

    return (
        lambda model, show_bars: hf_embedder.HuggingFaceEmbedder(
            model, show_bars=show_bars, instruction=instruction
        ),
        lambda model: hf_embedder.identity_of(model, instruction=instruction),
        ready,
        lambda model: hf_embedder.instruction_suffix(model, instruction),
    )


def make_embedder(config: Config, show_bars: bool | None = None) -> Embedder:
    """The embedder for `config.embedding_model` (`_embedder_adapter`). `show_bars` says
    whether a local model shows its download and loading bars; None leaves it to the adapter
    (on when stderr is a terminal)."""
    factory, *_ = _embedder_adapter(config)
    return factory(config.embedding_model, show_bars)


def embedder_identity(config: Config) -> str:
    """The `Embedder.identity` `make_embedder(config)` would have, without loading a model or
    calling an API, so `sweep` and a reused `index` find their build by its key (ADR-0040,
    decision 7). For a local model it imports torch, to see the device."""
    _, identity_of, *_ = _embedder_adapter(config)
    return identity_of(config.embedding_model)


def build_key(config: Config, identity: str | None = None) -> BuildKey:
    """The `BuildKey` of `config` and the embedder `identity`; without one, the identity
    `embedder_identity(config)` gives."""
    return BuildKey(config.version, embedder_identity(config) if identity is None else identity)


def make_index(data_dir: Path) -> VectorIndex:
    from toki.adapters.faiss_index import FaissVectorIndex

    return FaissVectorIndex(data_dir / "index")


def make_store(data_dir: Path) -> Store:
    from toki.adapters.sqlite_store import SqliteStore

    return SqliteStore(data_dir / "store.sqlite")


# --- What `toki status` asks: readiness seen without a model or network call ------------------


def stored_builds(data_dir: Path) -> Sequence[IndexInfo]:
    """The builds published in `data_dir`'s store, newest first, read without writing; none
    when it has no store yet. Raises `AdapterError` for a store that cannot be opened or is
    of another schema, with what to do (ADR-0040, decision 12)."""
    from toki.adapters.sqlite_store import SqliteStore

    path = data_dir / "store.sqlite"
    if not path.exists():
        return ()
    with closing(SqliteStore(path, read_only=True)) as store:
        return store.get_builds()


def embedder_readiness(config: Config) -> tuple[bool | None, str | None]:
    """Whether the local embedding model's weights are already downloaded (None for a hosted
    API, which downloads nothing), and why `make_embedder(config)` would fail before it
    embeds (an unknown model, no key or no token limit for a hosted one, an instruction for
    a model with no instruction format), or None. A look at the Hugging Face cache and the
    environment: no model is loaded and no API called."""
    try:
        _, _, readiness, _ = _embedder_adapter(config)
        return readiness(config.embedding_model), None
    except TokiError as e:
        return None, e.reason


def embedder_limit(config: Config) -> tuple[int, str] | None:
    """A hosted model's token limit, and where it came from: the config, toki's table of known
    models' contexts, or Voyage's tokenizer (ADR-0040, decision 2); None for a local model.
    Raises `AdapterError` as `make_embedder(config)` would for its service."""
    if not config.hosted_embedder:
        return None
    from toki.adapters import openai_embedder

    service = openai_embedder.service_for(config)
    return service.max_tokens, service.limit_from


class HostedService(NamedTuple):
    """Where a hosted model's service is called: its address, its host and its key variable
    (empty: none), as `toki status` and a run name them (ADR-0034, decision 4)."""

    url: str
    host: str
    key_env: str


def hosted_service(config: Config) -> HostedService | None:
    """`config`'s hosted embedding service; None for a local model. Raises `AdapterError` as
    `make_embedder(config)` would for the address."""
    if not config.hosted_embedder:
        return None
    from toki.adapters import openai_embedder

    return HostedService(*openai_embedder.address_of(config))


# --- Builds on demand, under the data directory's lock ---------------------------------------


@dataclass(slots=True)
class BaseBuild:
    """The build a command uses: `info` is its record, found or made; `made` is the result of
    making it (pruning included, once `using_build` has ended), or None when it was found
    published. `latency` holds the seconds spent waiting for locks (`lock`) and looking the
    build up (`lookup`)."""

    info: IndexInfo
    made: IndexResult | None = None
    latency: dict[str, float] = field(default_factory=dict)


@contextmanager
def using_build(
    data_dir: Path,
    store: Store,
    commit: str,
    key: BuildKey,
    make: Callable[[], IndexResult],
    *,
    wait_s: float,
    waiting: Callable[[], None] | None = None,
    rebuild: bool = False,
) -> Iterator[BaseBuild]:
    """Hold `data_dir`'s lock shared while the caller uses the build of `commit` under `key`,
    making it first with `make` (a `build_index` with `prune=False`) when none is published,
    or always with `rebuild` (ADR-0040, decisions 8 to 11).

    Making takes the key's own lock exclusive and looks again, so two first builds of one key
    build once: the second uses the first's. After the shared hold ends, a command that made a
    build prunes, but only when no other run holds the lock, so a build in use is never pruned
    under its reader; it then also deletes the key locks. A lock held from this run for over
    `wait_s` raises `LockError`; `waiting` is called when the run first waits.
    """
    latency: dict[str, float] = {}
    with _locked(data_dir / "lock", wait_s, waiting, latency, shared=True):
        with _timed(latency, "lookup"):
            info = None if rebuild else find_build(store.get_builds(), commit, key)
        made = None
        if info is None:
            with _locked(home.key_lock(data_dir, commit, key), wait_s, waiting, latency):
                info = None if rebuild else find_build(store.get_builds(), commit, key)
                if info is None:
                    made = make()
                    info = made.info
        base = BaseBuild(info, made, latency)
        yield base
    if base.made is not None:
        base.made = _pruned_alone(data_dir, store, base.made)


@contextmanager
def _locked(
    path: Path,
    wait_s: float,
    waiting: Callable[[], None] | None,
    latency: dict[str, float],
    *,
    shared: bool = False,
) -> Iterator[None]:
    """`home.locked`, its wait added to `latency`'s `lock`, and a wait that ran out a
    `LockError`."""
    start = time.monotonic()
    try:
        with home.locked(path, wait_s, waiting, shared=shared):
            latency["lock"] = latency.get("lock", 0.0) + time.monotonic() - start
            yield
    except home.StepError as e:  # only the lock raises it here
        raise LockError(e.stage, e.reason, e.fix) from e


def _pruned_alone(data_dir: Path, store: Store, made: IndexResult) -> IndexResult:
    """`made`, with old builds pruned when no other run holds `data_dir`'s lock; as it was when
    one does (ADR-0040, decision 11)."""
    latency = dict(made.latency_s)
    pruned, error = 0, None
    with _timed(latency, "prune"):
        try:
            with home.try_locked(data_dir / "lock") as alone:
                if not alone:
                    return made
                pruned, error = prune_builds(store, make_index(data_dir))
                home.remove_key_locks(data_dir)
        except Exception as e:  # the build is published: it stands
            error = error or reason_of(e)
    latency["total"] = made.latency_s.get("total", 0.0) + latency["prune"]
    return replace(made, builds_pruned=pruned, prune_error=error, latency_s=latency)


def _build_of(
    repo: Repo,
    data_dir: Path,
    store: Store,
    config: Config,
    commit: str,
    *,
    parser: Parser | None = None,
    embedder: Embedder | None = None,
    progress: Progress | None = None,
    show_bars: bool | None = None,
) -> IndexResult:
    """A new build of `commit` over the real index, and `parser` and `embedder` or real ones
    made for it (`show_bars` as in `make_embedder`), left unpruned. `progress` hears that it
    started (`build`), then of the steps."""
    if progress is not None:
        progress("build", 0, None)
    return build_index(
        repo,
        make_parser() if parser is None else parser,
        _made_embedder(config, progress, show_bars) if embedder is None else embedder,
        make_index(data_dir),
        store,
        config,
        commit,
        prune=False,
        progress=progress,
    )


def _made_embedder(config: Config, progress: Progress | None, show_bars: bool | None) -> Embedder:
    """`make_embedder(config, show_bars)`, with `progress` told first: loading a model takes
    seconds, and the first time it downloads it."""
    if progress is not None:
        progress("model", 0, None)
    return make_embedder(config, show_bars=show_bars)


def run_index(
    repo_root: Path,
    data_dir: Path,
    config: Config,
    rev: str,
    *,
    rebuild: bool = False,
    wait_s: float = home.DEFAULT_WAIT_S,
    waiting: Callable[[], None] | None = None,
    progress: Progress | None = None,
    show_bars: bool | None = None,
) -> IndexResult:
    """The build of `rev` under `config`'s key in `data_dir` (`index/`, `store.sqlite`): the
    published one, as reused, or a new one with `build_index` when there is none, or always
    with `rebuild` (`using_build`; ADR-0040, decision 8).

    The lookup takes its key's embedder from `embedder_identity`, before the embedder is made,
    so a reuse loads no model. Errors propagate, `NothingToIndexError` and `LockError` among
    them: an index is run by hand, so it does not fail open.
    """
    with closing(make_store(data_dir)) as store:
        repo = make_repo(repo_root)
        latency: dict[str, float] = {}
        with _timed(latency, "lookup"):
            commit, key = repo.resolve(rev), build_key(config)
        with using_build(
            data_dir,
            store,
            commit,
            key,
            lambda: _build_of(
                repo, data_dir, store, config, commit, progress=progress, show_bars=show_bars
            ),
            wait_s=wait_s,
            waiting=waiting,
            rebuild=rebuild,
        ) as base:
            pass  # nothing to do under the hold; a build made is pruned once it ends
        if base.made is not None:
            return base.made
        latency["lookup"] += base.latency["lookup"]
        latency["lock"] = base.latency["lock"]
        latency["total"] = latency["lookup"] + latency["lock"]
        return IndexResult.reused_build(base.info, latency)


def run_check(
    repo_root: Path,
    data_dir: Path,
    config: Config,
    base: str,
    head: str,
    *,
    wait_s: float = home.DEFAULT_WAIT_S,
    waiting: Callable[[], None] | None = None,
    progress: Progress | None = None,
    show_bars: bool | None = None,
) -> CheckResult:
    """`check` over the real adapters and the index in `data_dir`, making the base's build
    first when none is published (`using_build`). Never raises.

    A failure to build the adapters (no model, no store) fails open at `setup`,
    logged when the store opened; one while finding or making the base build fails open at
    `index`, or at `lock` when the lock wait ran out (N6). The time budget (N2) starts once
    the base build is found or made: the build and any wait for the lock are outside it,
    bounded by `wait_s` (ADR-0040, decision 9). A base with no unit to index gives a result
    with `nothing_to_index` and no failure. The result's `built` is the build made, if any.
    """
    run = _Run(config, time.monotonic())
    store: Store | None = None
    try:
        store = make_store(data_dir)
        repo, parser = make_repo(repo_root), make_parser()
        embedder, index = _made_embedder(config, progress, show_bars), make_index(data_dir)
    except Exception as e:  # fail open (N6)
        result = run.failed(e, store)
        if store is not None:
            store.close()
        return result
    with closing(store):
        run.current = "index"
        try:
            run.base = commit = repo.resolve(base)
            with using_build(
                data_dir,
                store,
                commit,
                build_key(config, embedder.identity),
                lambda: _build_of(
                    repo,
                    data_dir,
                    store,
                    config,
                    commit,
                    parser=parser,
                    embedder=embedder,
                    progress=progress,
                ),
                wait_s=wait_s,
                waiting=waiting,
            ) as built:
                result = check(
                    repo,
                    parser,
                    embedder,
                    index,
                    store,
                    config,
                    base,
                    head,
                    progress=progress,
                )
        except NothingToIndexError:
            return replace(run.result(()), nothing_to_index=True)
        except Exception as e:  # fail open (N6)
            if isinstance(e, LockError):
                run.current = "lock"
            return run.failed(e, store)
        return replace(result, built=built.made)


def run_sweep(
    repo_root: Path,
    data_dir: Path,
    config: Config,
    rev: str,
    *,
    wait_s: float = home.DEFAULT_WAIT_S,
    waiting: Callable[[], None] | None = None,
    progress: Progress | None = None,
    show_bars: bool | None = None,
) -> SweepResult:
    """`sweep` over the real adapters and the index in `data_dir`, making the commit's build
    first when none is published (`using_build`). Raises on a setup error, an adapter that
    cannot be built, a failed build and a lock wait that ran out included (ADR-0037, decision
    6; ADR-0040, decision 9). A commit with no unit to index gives an empty result: no group,
    and no unit built at either level."""
    with closing(make_store(data_dir)) as store:
        repo = make_repo(repo_root)
        commit, key = repo.resolve(rev), build_key(config)
        try:
            with using_build(
                data_dir,
                store,
                commit,
                key,
                lambda: _build_of(
                    repo, data_dir, store, config, commit, progress=progress, show_bars=show_bars
                ),
                wait_s=wait_s,
                waiting=waiting,
            ) as built:
                index = make_index(data_dir)
                result = sweep(repo, index, store, config, commit, key=key)
        except NothingToIndexError:
            none = tuple((level, 0) for level in UNIT_LEVELS)
            return SweepResult(commit, config.version, config.embedding_model, none, (), built=none)
        # Pruned once the shared hold ended, so read after the `with` (ADR-0040, decision 11).
        made = built.made
        return result if made is None else replace(result, prune_error=made.prune_error)
