"""End-to-end tests of `pipeline.build_index` and `pipeline.check` (A1, A2, A6).

A real git repository (`GitFixture`, read through `GitRepo`) with fakes for the parser,
embedder, index, store and judge.
"""

import dataclasses
import json
import time
from collections.abc import Sequence
from pathlib import Path

import numpy as np
import pytest
from fakes import FakeEmbedder, FakeJudge, FakeParser, FakeStore, FakeVectorIndex
from fixtures import GitFixture

from yotadiff import pipeline
from yotadiff.adapters import faiss_index
from yotadiff.adapters.faiss_index import FaissVectorIndex
from yotadiff.adapters.git_repo import GitRepo
from yotadiff.adapters.module_map import OVERRIDE_PATH, read_module_map
from yotadiff.adapters.sqlite_store import SqliteStore
from yotadiff.model import (
    AdapterError,
    Confidence,
    Config,
    Delivery,
    Dependency,
    FailureEvent,
    FittedTransform,
    IndexInfo,
    Judgement,
    Level,
    MatchedRange,
    ModuleMap,
    ModuleMapEvent,
    ModuleMapMode,
    OutcomeEvent,
    Pair,
    RangeSource,
    Scope,
    StageError,
    TransformKind,
    Vector,
    Verdict,
)
from yotadiff.stages.embed import embed

# Laid out for `toy_ts_units`: 7 statements in the function, 3 in its `for` block.
SUM_PRICES = """export function sumPrices(items) {
  let total = 0
  for (const item of items) {
    total += item.price
    count += 1
    seen.add(item.id)
  }
  const tax = total * 0.2
  return total + tax
}
"""

FORMAT_NAME = """export function formatName(person) {
  const first = person.first.trim()
  const last = person.last.trim()
  const middle = person.middle ?? ""
  const parts = [first, middle, last]
  return parts.filter(Boolean).join(" ")
}
"""

TINY = """function tiny(a) {
  return a
}
"""

CONFIG = Config(version="t1", embedding_model="fake-bag-of-tokens", prompt_version="fake-p1")
WINDOWS = dataclasses.replace(CONFIG, windows_enabled=True)

# sumPrices's last five statements in a function that is no copy of it.
FRAGMENT = """export function report(rows, when) {
  const title = heading(when, locale)
  const page = open(title, rows)
  page.print(title)
    total += item.price
    count += 1
    seen.add(item.id)
  }
  const tax = total * 0.2
  return total + tax
}
"""


def reuse_sum_prices(pair: Pair) -> Judgement:
    """`reuse_existing` for anything in `orderTotal` against anything in `sumPrices`."""
    roots = (pair.new.symbol.split(".")[0], pair.match.symbol.split(".")[0])
    if roots != ("orderTotal", "sumPrices"):
        return Judgement(Verdict.NOT_SIMILAR, Confidence.LOW, "", "unrelated")
    ranges = (MatchedRange(pair.new.lines, pair.match.lines),)
    return Judgement(Verdict.REUSE_EXISTING, Confidence.HIGH, "Call sumPrices.", "Same.", ranges)


class World:
    """A fixture repo with a base and a head commit, and one set of fakes."""

    def __init__(self, root: Path, head_files: dict[str, str] | None = None) -> None:
        self.fx = GitFixture(root)
        self.fx.write("src/cart/total.ts", SUM_PRICES + "\n" + TINY)
        self.fx.write("src/cart/total.test.ts", SUM_PRICES.replace("sumPrices", "sumTest"))
        self.fx.write("src/util/format.ts", FORMAT_NAME)
        self.base = self.fx.commit("base")
        copy = SUM_PRICES.replace("sumPrices", "orderTotal")
        for path, text in (head_files or {"src/orders/sum.ts": copy}).items():
            self.fx.write(path, text)
        self.head = self.fx.commit("head")
        self.repo = GitRepo(root)
        self.parser = FakeParser()
        self.embedder = FakeEmbedder()
        self.index = FakeVectorIndex()
        self.store = FakeStore()
        self.judge = FakeJudge(reuse_sum_prices)

    def build(self, config: Config = CONFIG, rev: str | None = None) -> pipeline.IndexResult:
        return pipeline.build_index(
            self.repo,
            self.parser,
            self.embedder,
            self.index,
            self.store,
            config,
            rev or self.base,
        )

    def check(self, config: Config = CONFIG, **kwargs: float) -> pipeline.CheckResult:
        return pipeline.check(
            self.repo,
            self.parser,
            self.embedder,
            self.index,
            self.store,
            self.judge,
            config,
            self.base,
            self.head,
            **kwargs,
        )

    def failures(self) -> list[FailureEvent]:
        return [e for e in self.store.events if isinstance(e, FailureEvent)]


@pytest.fixture
def world(tmp_path: Path) -> World:
    return World(tmp_path / "repo")


# --- A1: the index ---------------------------------------------------------------------------


def test_build_index_indexes_the_filtered_units_at_both_levels_and_persists(world: World) -> None:
    result = world.build()
    ids = set(world.store.units)
    assert ids == {
        "src/cart/total.ts:sumPrices:function:1-10",
        "src/cart/total.ts:sumPrices.for@1:block:3-7",
        "src/util/format.ts:formatName:function:1-7",
    }  # the test file and the tiny function are filtered out (F4)
    assert result.files == 2  # the excluded test file is skipped before it is read
    assert result.info.commit == world.base
    assert (result.info.functions, result.info.blocks) == (2, 1)
    assert world.store.get_builds()[0] == result.info
    assert world.store.get_transform("t1") is not None and result.transform_fitted
    world.index.load()  # it was saved
    q = world.index.vectors(Level.FUNCTION, ids)
    assert set(q) == {i for i in ids if ":function:" in i}
    assert {"parse", "prepare", "embed", "fit_transform", "index", "store"} <= set(result.latency_s)


def test_a_second_build_under_the_same_config_version_reuses_the_transform(
    world: World,
) -> None:
    world.build()
    first = world.store.get_transform("t1")
    world.index = FakeVectorIndex()
    again = world.build(rev=world.head)
    assert not again.transform_fitted
    assert world.store.get_transform("t1") is first
    assert again.info.commit == world.head


@pytest.mark.parametrize("config", [CONFIG, WINDOWS], ids=["plain", "windowed"])
def test_re_indexing_embeds_only_what_changed(world: World, config: Config) -> None:
    first = world.build(config)
    assert first.vectors_cached == 0 and first.vectors_embedded > 0
    before = _contents(world)
    calls: list[list[str]] = []
    fake_embed = world.embedder.embed

    def recorded(texts: Sequence[str]) -> Vector:
        calls.append(list(texts))
        return fake_embed(texts)

    world.embedder.embed = recorded  # type: ignore[method-assign]
    world.index = FakeVectorIndex()
    again = world.build(config)
    assert calls == []  # the same commit needs no embedding
    assert (again.vectors_cached, again.vectors_embedded) == (first.vectors_embedded, 0)
    assert again.to_dict()["vectors_cached"] == first.vectors_embedded
    assert _contents(world) == before
    # The head adds one function: only its text, and none of its neighbours', is embedded.
    world.index = FakeVectorIndex()
    grown = world.build(config, rev=world.head)
    texts = [t for c in calls for t in c]
    assert len(texts) == grown.vectors_embedded == 1
    assert "orderTotal" in texts[0]
    if not config.windows_enabled:  # its loop and windows are the original's own text
        assert grown.vectors_cached == first.vectors_embedded


@pytest.mark.parametrize("at", ["save", "publish"])
def test_a_build_that_stops_part_way_leaves_the_earlier_one_usable(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, at: str
) -> None:
    w = World(tmp_path / "repo")
    with SqliteStore(tmp_path / "store.db") as store:
        w.store = store  # type: ignore[assignment]
        w.index = FaissVectorIndex(tmp_path / "index")  # type: ignore[assignment]
        first = w.build().info
        files = {p: p.read_bytes() for p in (tmp_path / "index").rglob("*.*")}
        before = w.check()
        assert before.failure is None and before.findings
        with monkeypatch.context() as m:
            if at == "save":  # after some of its files

                def killed(*args: object) -> None:
                    raise KeyboardInterrupt

                m.setattr(faiss_index.json, "dumps", killed)
            else:
                m.setattr(store, "publish_build", lambda *a: (_ for _ in ()).throw(OSError()))
            w.index = FaissVectorIndex(tmp_path / "index")  # type: ignore[assignment]
            with pytest.raises((KeyboardInterrupt, OSError)):
                w.build(rev=w.head)
        assert store.get_builds()[0] == first
        assert all(p.read_bytes() == data for p, data in files.items())
        w.index = FaissVectorIndex(tmp_path / "index")  # type: ignore[assignment]
        after = w.check()
        assert [f.finding_id for f in after.findings] == [f.finding_id for f in before.findings]
        # The next build succeeds, and holds its own units only.
        w.index = FaissVectorIndex(tmp_path / "index")  # type: ignore[assignment]
        again = w.build(rev=w.head).info
        assert store.get_builds()[0] == again and again.build != first.build


def test_a_check_reads_the_build_it_loaded_when_another_is_published(world: World) -> None:
    world.build()
    before = world.check()
    (world.fx.root / "src/cart/total.ts").unlink()
    moved = world.fx.commit("gone")
    load = world.index.load

    def load_then_publish(build: str | None = None) -> None:
        load(build)
        other = FakeVectorIndex()  # another process's build, of other units
        pipeline.build_index(
            world.repo, world.parser, world.embedder, other, world.store, CONFIG, moved
        )

    world.index.load = load_then_publish  # type: ignore[method-assign]
    during = world.check()
    assert during.failure is None
    assert [f.finding_id for f in during.findings] == [f.finding_id for f in before.findings]


def test_a_re_index_leaves_no_unit_of_the_earlier_build(world: World) -> None:
    world.build()
    stale = set(world.store.units)
    (world.fx.root / "src/cart/total.ts").unlink()
    world.index = FakeVectorIndex()
    info = world.build(rev=world.fx.commit("gone")).info
    pipeline.load_build(world.index, world.store, info)
    got = set(world.store.get_units(stale))
    assert got == {"src/util/format.ts:formatName:function:1-7"}


# --- several bases, and pruning (A5, A6) -------------------------------------------------------


def test_check_uses_the_latest_build_of_its_base_and_config_version(world: World) -> None:
    other = dataclasses.replace(CONFIG, version="t2")
    ids: dict[str, list[str]] = {}
    for config in (CONFIG, other):
        world.index = FakeVectorIndex()
        world.build(config)
        ids[config.version] = [f.finding_id for f in world.check(config).findings]
    saved = {}
    for config, rev in ((CONFIG, world.head), (other, world.head), (CONFIG, world.base)):
        index, world.index = world.index, FakeVectorIndex()
        world.index._saved = index._saved  # one data directory
        saved[config.version, rev] = world.build(config, rev=rev).info.build
    for config in (CONFIG, other):
        loaded: list[str | None] = []
        load = world.index.load

        def spy(build: str | None = None, _load=load, _to=loaded) -> None:  # type: ignore[no-untyped-def]
            _to.append(build)
            _load(build)

        world.index.load = spy  # type: ignore[method-assign]
        result = world.check(config)
        world.index.load = load  # type: ignore[method-assign]
        assert result.failure is None and ids[config.version]
        assert [f.finding_id for f in result.findings] == ids[config.version]
        builds = world.store.get_builds()
        wanted = pipeline.find_build(builds, world.base, config.version)
        assert wanted is not None and loaded == [wanted.build]
        if config is CONFIG:
            assert wanted.build == saved["t1", world.base]  # the rebuild, not the first


def test_reusable_build_is_the_latest_build_of_the_commit_a_check_would_take(
    world: World,
) -> None:
    """ADR-0013: what `index --if-missing` returns instead of building."""
    assert pipeline.reusable_build(world.repo, world.store, CONFIG, "HEAD~1") is None
    world.build()
    latest = world.build().info
    assert pipeline.reusable_build(world.repo, world.store, CONFIG, "HEAD~1") == latest
    assert pipeline.reusable_build(world.repo, world.store, CONFIG, world.head) is None
    other = dataclasses.replace(CONFIG, version="t2")
    assert pipeline.reusable_build(world.repo, world.store, other, world.base) is None
    # A check would refuse a build without the windows the config wants (`load_index`).
    assert pipeline.reusable_build(world.repo, world.store, WINDOWS, world.base) is None
    windowed = world.build(WINDOWS).info
    assert pipeline.reusable_build(world.repo, world.store, WINDOWS, world.base) == windowed


def test_a_reused_result_reports_its_build_and_no_work(world: World) -> None:
    info = world.build().info
    summary = pipeline.IndexResult.reused_build(info, {"lookup": 0.0, "total": 0.0}).to_dict()
    assert summary["reused"] is True and summary["build"] == info.build
    assert summary["functions"] == info.functions and summary["builds_pruned"] == 0
    assert (summary["files"], summary["vectors_embedded"]) == (0, 0)
    assert world.build().to_dict()["reused"] is False


def test_a_build_uses_the_transform_another_stored_while_it_fitted(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    w, plain = World(tmp_path / "raced"), World(tmp_path / "plain")
    fit = pipeline.fit_transform

    def fit_late(raw: np.ndarray, config: Config) -> FittedTransform:
        ours = fit(raw, config)
        theirs = dataclasses.replace(ours, mean=ours.mean + 1)
        w.store.put_transform(config.version, theirs)
        return ours

    plain.build()
    monkeypatch.setattr(pipeline, "fit_transform", fit_late)
    w.build()
    raced, alone = _contents(w)[Level.FUNCTION], _contents(plain)[Level.FUNCTION]
    assert [v for _, v in raced] != [v for _, v in alone]


def _record(build: str, commit: str, version: str = "v1") -> IndexInfo:
    return IndexInfo(commit, version, 1, 0, build=build)


def test_old_builds_keeps_the_latest_build_of_five_commits_per_config_version() -> None:
    newest_first = [
        _record("b9", "c5"), _record("w2", "c9", "v2"), _record("b8", "c5"), _record("b7", "c4"),
        _record("b6", "c3"), _record("b5", "c5"), _record("b4", "c2"), _record("b3", "c1"),
        _record("b2", "c0"), _record("b1", "c4"), _record("w1", "c0", "v2"),
    ]  # fmt: skip
    assert pipeline.old_builds(newest_first) == ["b8", "b5", "b2", "b1"]
    assert pipeline.old_builds([]) == []


def test_a_build_prunes_old_ones_and_repeats_do_not_push_out_other_bases(tmp_path: Path) -> None:
    w = World(tmp_path / "repo")
    commits = [w.base]
    for n in range(5):
        w.fx.write("docs.md", str(n))
        commits.append(w.fx.commit(f"c{n}"))
    root = tmp_path / "index"
    with SqliteStore(tmp_path / "store.db") as store:
        w.store = store  # type: ignore[assignment]

        def build(rev: str, config: Config = CONFIG) -> pipeline.IndexResult:
            w.index = FaissVectorIndex(root)  # type: ignore[assignment]
            return w.build(config, rev=rev)

        other = build(w.base, dataclasses.replace(CONFIG, version="t2")).info.build
        first = [build(c) for c in commits[:5]]
        assert [r.builds_pruned for r in first] == [0] * 5
        again = [build(commits[4]) for _ in range(6)]
        assert [r.builds_pruned for r in again] == [1] * 6
        w.index = FaissVectorIndex(root)  # type: ignore[assignment]
        assert w.check().failure is None  # the oldest base is still there
        sixth = build(commits[5])
        assert sixth.builds_pruned == 1 and sixth.to_dict()["prune_error"] is None
        held = {i.commit for i in store.get_builds() if i.config_version == "t1"}
        assert held == set(commits[1:])
        result = w.check()
        assert result.failure is not None and "run `yotadiff index" in result.failure.message
        on_disk = {p.name for p in root.iterdir() if p.is_dir()}
        assert on_disk == {i.build for i in store.get_builds()} and other in on_disk
        assert store.get_transform("t1") is not None


def test_pruning_spares_a_build_being_published(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    w = World(tmp_path / "repo")
    root = tmp_path / "index"
    with SqliteStore(tmp_path / "store.db") as store:
        w.store = store  # type: ignore[assignment]
        w.index = FaissVectorIndex(root)  # type: ignore[assignment]
        publish = store.publish_build
        inner: list[pipeline.IndexResult] = []

        def another_first(*args: object) -> None:
            monkeypatch.setattr(store, "publish_build", publish)
            inner.append(
                pipeline.build_index(
                    w.repo, w.parser, w.embedder, FaissVectorIndex(root), store, CONFIG, w.head
                )
            )
            publish(*args)  # type: ignore[arg-type]

        monkeypatch.setattr(store, "publish_build", another_first)
        w.build()
        assert inner[0].prune_error is None
        w.index = FaissVectorIndex(root)  # type: ignore[assignment]
        assert w.check().failure is None
        FaissVectorIndex(root).load(inner[0].info.build)


@pytest.mark.parametrize("at", ["store", "index"])
def test_a_pruning_failure_is_reported_and_the_build_stands(
    world: World, monkeypatch: pytest.MonkeyPatch, at: str
) -> None:
    def broken(*args: object) -> None:
        raise AdapterError("disk", "gone")

    if at == "store":
        monkeypatch.setattr(world.store, "remove_builds", broken)
    else:
        monkeypatch.setattr(world.index, "prune", broken)
    result = world.build()
    assert result.prune_error == "AdapterError: disk: gone" == result.to_dict()["prune_error"]
    assert world.check().failure is None


@pytest.mark.parametrize("at", ["load", "map_units", "embed"])
@pytest.mark.parametrize("config", [CONFIG, WINDOWS], ids=["plain", "windowed"])
def test_a_check_whose_build_is_pruned_fails_open(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, config: Config, at: str
) -> None:
    w = World(tmp_path / "repo")
    root = tmp_path / "index"
    with SqliteStore(tmp_path / "store.db") as store, SqliteStore(tmp_path / "store.db") as pruner:
        w.store = store  # type: ignore[assignment]
        w.index = FaissVectorIndex(root)  # type: ignore[assignment]
        build = w.build(config).info.build

        def prune() -> None:
            pruner.remove_builds([build])
            FaissVectorIndex(root).prune(set)

        target, name = {
            "load": (w.index, "load"), "map_units": (pipeline, "map_units"),
            "embed": (w.embedder, "embed"),
        }[at]  # fmt: skip
        real = getattr(target, name)

        def prune_first(*args: object) -> object:
            prune()
            return real(*args)

        monkeypatch.setattr(target, name, prune_first)
        result = w.check(config)
        assert result.failure is not None and result.findings == ()
        assert result.failure.stage == ("load_index" if at == "load" else "search")
        assert "cannot load" in result.failure.message or "pruned" in result.failure.message


def test_a_build_pruned_between_search_and_windows_fails_open(
    fragment: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    """`search_windows` skips excluded ids the store does not hold: with no check of the build,
    a pruned one would let a changed function's own old windows through."""
    build = fragment.build(FRAGMENT_ON).info.build
    search = pipeline.search

    def prune_after(*args: object) -> object:
        pairs = search(*args)  # type: ignore[arg-type]
        fragment.store.remove_builds([build])
        return pairs

    monkeypatch.setattr(pipeline, "search", prune_after)
    result = fragment.check(FRAGMENT_ON)
    assert result.failure is not None and result.failure.stage == "windows"
    assert "not in the store" in result.failure.message and result.findings == ()


def _contents(w: World) -> dict[Level, list[tuple[str, list[float]]]]:
    """What the world's index holds, by level, in order."""
    return {
        level: [(i, v.tolist()) for i, v in zip(ids, w.index._vecs[level], strict=True)]
        for level, ids in w.index._ids.items()
    }


def test_build_index_adds_the_windows_of_the_kept_functions(tmp_path: Path) -> None:
    off, on = World(tmp_path / "off"), World(tmp_path / "on")
    off.build()
    result = on.build(WINDOWS)
    windows = [u for u in on.store.units.values() if u.level is Level.WINDOW]
    # sumPrices has 7 statements: starts 0 and 2. formatName's 5 and tiny's 1 give none.
    assert [(w.parent, w.lines.start) for w in windows] == [
        ("src/cart/total.ts:sumPrices:function:1-10", 2),
        ("src/cart/total.ts:sumPrices:function:1-10", 4),
    ]
    assert result.info.windows == 2 and result.to_dict()["windows"] == 2
    assert on.store.get_builds()[0] == result.info
    assert "windows" in result.latency_s
    # Same units and vectors as without: the fit does not see the windows.
    indexed = _contents(on)
    assert [i for i, _ in indexed.pop(Level.WINDOW)] == [w.id for w in windows]
    without = _contents(off)
    assert without.pop(Level.WINDOW) == []
    assert indexed == without
    transform = on.store.get_transform("t1")
    assert transform is not None
    want = embed(windows, on.embedder, WINDOWS, transform)
    got = on.index.vectors(Level.WINDOW, [w.id for w in windows])
    assert all((got[w.id] == v).all() for w, v in zip(windows, want, strict=True))


def test_without_windows_a_build_stores_none_and_records_none(world: World) -> None:
    result = world.build()
    assert all(u.level is not Level.WINDOW for u in world.store.units.values())
    assert result.info.windows is None and result.to_dict()["windows"] is None
    assert "windows" not in result.latency_s


@pytest.mark.parametrize("index_config", [CONFIG, WINDOWS], ids=["plain", "windowed"])
def test_without_windows_findings_and_events_are_as_before_them(
    world: World, index_config: Config
) -> None:
    """A1, against literals a check gave at the commit before windows were built (5a9e799)."""
    world.build(index_config)
    config = dataclasses.replace(CONFIG, enabled_verdicts=frozenset({Verdict.REUSE_EXISTING}))
    result = world.check(config)
    doc = json.loads(json.dumps(result.to_dict()))
    assert doc["findings"] == [
        {
            "finding_id": "f-484ae4d36b46f4fb",
            "new_unit": {
                "file": "src/orders/sum.ts",
                "symbol": "orderTotal",
                "lines": [1, 10],
                "level": "function",
            },
            "match_unit": {
                "file": "src/cart/total.ts",
                "symbol": "sumPrices",
                "lines": [1, 10],
                "level": "function",
            },
            "matched_ranges": [{"new": [1, 10], "match": [1, 10]}],
            "matched_ranges_source": "judge",
            "scores": {"embedding_cosine": pytest.approx(0.99949, abs=1e-5), "alignment": None},
            "verdict": "reuse_existing",
            "confidence": "high",
            "proposed_change": "Call sumPrices.",
            "reasoning": "Same.",
            "scope": "cross_module",
            "public_api": True,
            # Added by the module map (ADR-0012); the fallback never forbids.
            "dependency": "unknown",
            "shared_home": [],
            "delivery": "escalate",
            "config_version": "t1",
        }
    ]
    assert doc["counts"] == {
        "units_touched": 2,
        "excluded": 0,
        "units_checked": 2,
        "pairs_searched": 2,
        "pairs_kept": 2,
        "judge_calls": 2,
        "pairs_judged": 2,
        "findings": 1,
    }
    (event,) = world.store.events
    assert dataclasses.asdict(event) == {
        "finding_id": "f-484ae4d36b46f4fb",
        "outcome": "escalated",
        "config_version": "t1",
        "detail": "failed: scope",
        # Added by the module map (ADR-0012), the only difference A1 allows.
        "new_module": "dir:orders",
        "match_module": "dir:cart",
        "scope_fallback": "cross_module",
        "dependency": "unknown",
    }


# --- the module map (ADR-0012: A2, A3, A7) ------------------------------------------------------

REPOSITORY = dataclasses.replace(CONFIG, module_map=ModuleMapMode.REPOSITORY)
SHOP = 'version = 1\n[[module]]\nname = "shop"\npaths = ["src/cart/**", "src/orders/**"]\n'


def _with_override(tmp_path: Path, text: str) -> World:
    copy = SUM_PRICES.replace("sumPrices", "orderTotal")
    w = World(tmp_path / "repo", {"src/orders/sum.ts": copy, OVERRIDE_PATH: text})
    w.build(REPOSITORY)
    return w


def test_an_override_module_puts_both_files_in_one_scope(tmp_path: Path) -> None:
    w = _with_override(tmp_path, SHOP)
    result = w.check(REPOSITORY)
    assert result.failure is None and "module_map" in result.latency_s
    (finding,) = [f for f in result.findings if f.verdict is Verdict.REUSE_EXISTING]
    assert finding.scope is Scope.SAME_MODULE
    (event,) = [
        e
        for e in w.store.events
        if isinstance(e, OutcomeEvent) and e.finding_id == finding.finding_id
    ]
    assert (event.new_module, event.match_module) == ("shop", "shop")
    assert event.scope_fallback == "cross_module"
    block = result.to_dict()["module_map"]
    assert isinstance(block, dict)
    assert block["source"] == "override" and block["modules"] == ["shop"]
    assert len(block["digest"]) == 64


def test_a_strict_override_module_logs_a_reuse_it_forbids(tmp_path: Path) -> None:
    strict = (
        'version = 1\n[[module]]\nname = "orders"\npaths = ["src/orders/**"]\n'
        'depends_on = []\n[[module]]\nname = "cart"\npaths = ["src/cart/**"]\n'
    )
    w = _with_override(tmp_path, strict)
    result = w.check(REPOSITORY)
    (finding,) = [f for f in result.findings if f.verdict is Verdict.REUSE_EXISTING]
    assert finding.dependency is Dependency.FORBIDDEN
    assert finding.to_dict()["dependency"] == "forbidden"
    (event,) = [
        e
        for e in w.store.events
        if isinstance(e, OutcomeEvent) and e.finding_id == finding.finding_id
    ]
    assert event.dependency == "forbidden" and event.detail is not None
    assert event.detail.endswith("scope, dependency")
    assert finding.delivery is Delivery.LOG


def test_an_invalid_override_falls_back_and_says_so(tmp_path: Path) -> None:
    w = _with_override(tmp_path, SHOP.replace("version = 1", "version = 2"))
    result = w.check(REPOSITORY)
    assert result.failure is None and result.findings
    (finding,) = [f for f in result.findings if f.verdict is Verdict.REUSE_EXISTING]
    assert finding.scope is Scope.CROSS_MODULE
    (event,) = [e for e in w.store.events if isinstance(e, ModuleMapEvent)]
    assert (event.kind, event.file) == ("module_map_fallback", OVERRIDE_PATH)
    assert "version must be 1" in event.detail
    block = result.to_dict()["module_map"]
    assert isinstance(block, dict) and block["source"] == "fallback"


def test_workspace_packages_are_modules_and_a_broken_tsconfig_is_logged(tmp_path: Path) -> None:
    copy = SUM_PRICES.replace("sumPrices", "orderTotal")
    head = {
        "src/orders/sum.ts": copy,
        "package.json": '{"workspaces": ["src/*"]}',
        "src/cart/package.json": '{"name": "cart"}',
        "src/orders/package.json": '{"name": "orders", "dependencies": {"cart": "*"}}',
        "src/orders/tsconfig.json": "{ not json",
    }
    w = World(tmp_path / "repo", head)
    w.build(REPOSITORY)
    result = w.check(REPOSITORY)
    assert result.failure is None
    (finding,) = [f for f in result.findings if f.verdict is Verdict.REUSE_EXISTING]
    assert finding.scope is Scope.CROSS_MODULE
    (event,) = [e for e in w.store.events if isinstance(e, ModuleMapEvent)]
    assert (event.kind, event.file) == ("module_map_partial", "src/orders/tsconfig.json")
    block = result.to_dict()["module_map"]
    assert isinstance(block, dict) and block["source"] == "derived"
    assert block["modules"] == ["cart", "orders"]
    assert block["unread"] == ["src/orders/tsconfig.json"]


def test_a_module_surface_makes_a_reuse_inside_the_module_no_api_change(
    tmp_path: Path,
) -> None:
    with_entries = SHOP + 'entries = ["src/cart/index.ts"]\n'
    copy = SUM_PRICES.replace("sumPrices", "orderTotal")
    head = {
        "src/orders/sum.ts": copy,
        "src/cart/index.ts": 'export { sumPrices } from "./total"\n',
        OVERRIDE_PATH: with_entries,
    }
    w = World(tmp_path / "repo", head)
    w.build(REPOSITORY)
    result = w.check(REPOSITORY)
    (finding,) = [f for f in result.findings if f.verdict is Verdict.REUSE_EXISTING]
    # orderTotal is file-exported but not in shop's surface: removing it changes no API
    assert finding.scope is Scope.SAME_MODULE and finding.public_api is False


def test_an_import_then_export_barrel_keeps_the_new_unit_public(tmp_path: Path) -> None:
    # orderTotal reaches the surface through an imported name exported again: the walk
    # follows it, so removing orderTotal counts as an API change (PR #24 review, finding 1)
    copy = SUM_PRICES.replace("sumPrices", "orderTotal")
    head = {
        "src/orders/sum.ts": copy,
        "src/orders/index.ts": 'import { orderTotal } from "./sum"\nexport { orderTotal }\n',
        OVERRIDE_PATH: SHOP + 'entries = ["src/orders/index.ts"]\n',
    }
    w = World(tmp_path / "repo", head)
    w.build(REPOSITORY)
    result = w.check(REPOSITORY)
    (finding,) = [f for f in result.findings if f.verdict is Verdict.REUSE_EXISTING]
    assert finding.scope is Scope.SAME_MODULE and finding.public_api is True


def test_the_digest_covers_the_surface_files(tmp_path: Path) -> None:
    w = _with_override(tmp_path, SHOP + 'entries = ["src/cart/total.ts"]\n')
    files = frozenset(w.repo.files_at(w.head))
    read = read_module_map(w.repo, w.head, ("src",), files)
    before = pipeline.with_public_surfaces(read, w.repo, w.parser, w.head, files)
    assert before.digest != read.digest

    class Edited:
        def __getattr__(self, name: str) -> object:
            return getattr(w.repo, name)

        def read_file(self, rev: str, path: str) -> str:
            text = w.repo.read_file(rev, path)
            return text + "export function other() {}\n" if path == "src/cart/total.ts" else text

    after = pipeline.with_public_surfaces(read, Edited(), w.parser, w.head, files)  # type: ignore[arg-type]
    assert after.digest != before.digest


def test_an_odd_tsconfig_is_logged_against_its_package_not_the_override(tmp_path: Path) -> None:
    copy = SUM_PRICES.replace("sumPrices", "orderTotal")
    head = {
        "src/orders/sum.ts": copy,
        "package.json": '{"workspaces": ["src/*"]}',
        "src/cart/package.json": '{"name": "cart"}',
        "src/orders/package.json": '{"name": "orders", "exports": {".": "./*"}}',
        "src/orders/tsconfig.json": '{"references": 5, "compilerOptions": {"outDir": 5}}',
    }
    w = World(tmp_path / "repo", head)
    w.build(REPOSITORY)
    result = w.check(REPOSITORY)
    assert result.failure is None
    block = result.to_dict()["module_map"]
    assert isinstance(block, dict) and block["source"] == "derived"
    events = [e for e in w.store.events if isinstance(e, ModuleMapEvent)]
    assert all(e.kind == "module_map_partial" and e.file != OVERRIDE_PATH for e in events)


def test_a_surface_that_cannot_be_parsed_is_logged_and_left_unknown(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    w = _with_override(tmp_path, SHOP + 'entries = ["src/cart/total.ts"]\n')

    def broken(path: str, source: str) -> object:
        raise ValueError("boom")  # not a YotadiffError: still one surface, not the map

    monkeypatch.setattr(w.parser, "exports", broken)
    result = w.check(REPOSITORY)
    (finding,) = [f for f in result.findings if f.verdict is Verdict.REUSE_EXISTING]
    assert finding.public_api is True  # today's rule: the new unit is file-exported
    (event,) = [e for e in w.store.events if isinstance(e, ModuleMapEvent)]
    assert (event.kind, event.file) == ("module_map_partial", "src/cart/total.ts")
    assert "public surface of shop" in event.detail


def test_a_broken_surface_file_is_logged_for_every_module_that_reaches_it(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    text = (
        'version = 1\n[[module]]\nname = "cart"\npaths = ["src/cart/**"]\n'
        'entries = ["src/cart/total.ts"]\n[[module]]\nname = "orders"\n'
        'paths = ["src/orders/**"]\nentries = ["src/cart/total.ts"]\n'
    )
    w = _with_override(tmp_path, text)

    def broken(path: str, source: str) -> object:
        raise ValueError("boom")

    monkeypatch.setattr(w.parser, "exports", broken)
    w.check(REPOSITORY)
    events = [e for e in w.store.events if isinstance(e, ModuleMapEvent)]
    assert sorted(e.detail.split(":")[0] for e in events) == [
        "public surface of cart",
        "public surface of orders",
    ]


def test_under_the_fallback_the_override_is_not_read(tmp_path: Path) -> None:
    w = _with_override(tmp_path, SHOP)
    result = w.check()
    assert "module_map" not in result.latency_s
    (finding,) = [f for f in result.findings if f.verdict is Verdict.REUSE_EXISTING]
    assert finding.scope is Scope.CROSS_MODULE
    assert result.to_dict()["module_map"] == ModuleMap.fallback(("src",)).to_dict()


# --- windows in a check (ADR-0008: A1, A3, A4) -------------------------------------------------

# No whitening: three indexed units would span too few directions to tell fragments apart.
FRAGMENT_OFF = dataclasses.replace(CONFIG, transform=TransformKind.NONE, embedding_threshold=0.9)
FRAGMENT_ON = dataclasses.replace(FRAGMENT_OFF, windows_enabled=True, alignment_enabled=True)
SUM_ID = "src/cart/total.ts:sumPrices:function:1-10"


@pytest.fixture(params=["fake", "faiss"])
def fragment(request: pytest.FixtureRequest, tmp_path: Path) -> World:
    w = World(tmp_path / "repo", head_files={"src/report/print.ts": FRAGMENT})
    if request.param == "faiss":
        w.index = FaissVectorIndex(tmp_path / "index")  # type: ignore[assignment]
    return w


def test_a_copied_fragment_puts_forward_its_two_functions_and_no_window(
    fragment: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    seen: list[tuple[str, Pair]] = []
    for name in ("suppress", "align", "judge", "merge_emit"):
        stage = getattr(pipeline, name)

        def spy(pairs, *args, _name=name, _stage=stage):  # type: ignore[no-untyped-def]
            if _name == "suppress":  # its vectors, by diff unit id
                assert all(":window:" not in uid for uid in args[0])
            seen.extend((_name, p) for p in pairs)
            return _stage(pairs, *args)

        monkeypatch.setattr(pipeline, name, spy)
    fragment.build(FRAGMENT_ON)
    result = fragment.check(FRAGMENT_ON)
    assert result.failure is None
    assert {n for n, _ in seen} == {"suppress", "align", "judge", "merge_emit"}
    assert all(u.level is not Level.WINDOW for _, p in seen for u in (p.new, p.match))
    (pair,) = [p for n, p in seen if n == "suppress"]
    assert (pair.new.symbol, pair.match.id) == ("report", SUM_ID)
    assert pair.scores.window == pytest.approx(1.0)
    texts = [pair.new.code, pair.match.code]
    new, match = fragment.embedder.embed(texts)
    assert pair.scores.embedding_cosine == pytest.approx(float(new @ match), abs=1e-5)
    assert pair.scores.embedding_cosine < 0.9  # search alone drops it
    assert "windows" in result.latency_s and result.counts["pairs_from_windows"] == 1
    assert result.counts["pairs_searched"] == 0 and result.counts["judge_calls"] == 1
    assert len(fragment.judge.calls) == 1


def test_without_windows_the_fragment_is_not_searched_for(fragment: World) -> None:
    fragment.build(FRAGMENT_ON)  # the index holds windows; the check does not read them
    result = fragment.check(FRAGMENT_OFF)
    assert result.failure is None and result.findings == () and fragment.judge.calls == []
    assert "windows" not in result.latency_s and "pairs_from_windows" not in result.counts


def test_a_changed_function_does_not_match_its_own_old_windows(tmp_path: Path) -> None:
    changed = SUM_PRICES.replace("total + tax", "total + tax + 1") + "\n" + TINY
    w = World(tmp_path / "repo", head_files={"src/cart/total.ts": changed})
    w.build(FRAGMENT_ON)
    result = w.check(FRAGMENT_ON)
    assert result.failure is None and result.counts["excluded"] > 0
    assert result.counts["pairs_from_windows"] == 0 and w.judge.calls == []


def test_only_windows_that_hold_a_changed_line_are_searched(tmp_path: Path) -> None:
    twin = SUM_PRICES.replace("sumPrices", "twin")
    w = World(tmp_path / "repo")
    w.fx.write(
        "src/cart/twin.ts", twin.replace("let total = 0", "let total = 0\n  log(a)\n  go(b)")
    )
    w.base = w.fx.commit("a twin at the base")
    # Only its first statement changes: the windows from the fourth on are untouched.
    w.fx.write("src/cart/twin.ts", twin.replace("let total = 0", "let sum = 0\n  log(a)\n  go(b)"))
    w.head = w.fx.commit("head")
    w.build(FRAGMENT_ON)
    searched: list[int] = []
    search = w.index.search

    def spy(level, queries, k, exclude):  # type: ignore[no-untyped-def]
        if level is Level.WINDOW and queries.any():
            searched.append(len(queries))
        return search(level, queries, k, exclude)

    w.index.search = spy  # type: ignore[method-assign]
    assert w.check(FRAGMENT_ON).failure is None
    assert searched == [1]  # 5 windows, of which only the first holds line 2


def test_a_failing_window_search_fails_open(
    fragment: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    fragment.build(FRAGMENT_ON)

    def broken(*args: object) -> tuple[Pair, ...]:
        raise StageError("search", "broken")

    monkeypatch.setattr(pipeline, "search_windows", broken)
    result = fragment.check(FRAGMENT_ON)
    assert result.findings == () and fragment.failures() == [result.failure]
    assert result.failure is not None and result.failure.stage == "windows"


def test_lost_window_files_fail_open(tmp_path: Path) -> None:
    w = World(tmp_path / "repo", head_files={"src/report/print.ts": FRAGMENT})
    w.index = FaissVectorIndex(tmp_path / "index")  # type: ignore[assignment]
    w.build(FRAGMENT_ON)
    for file in (tmp_path / "index").rglob("window.*"):
        file.unlink()
    result = w.check(FRAGMENT_ON)
    assert result.failure is not None and result.failure.stage == "load_index"
    assert "lost its 2 windows" in result.failure.message
    assert w.check(FRAGMENT_OFF).failure is None


def test_build_index_refuses_an_embedder_other_than_the_configs(world: World) -> None:
    with pytest.raises(StageError, match=r"differs from Config\.embedding_model"):
        world.build(dataclasses.replace(CONFIG, embedding_model="other"))


# --- A2: the check -----------------------------------------------------------------------------


def test_check_runs_every_stage_and_finds_the_copy(world: World) -> None:
    world.build()
    result = world.check()
    assert result.failure is None
    actionable = [f for f in result.findings if f.verdict is Verdict.REUSE_EXISTING]
    assert len(actionable) == 1  # function and block merged into one finding (F9)
    f = actionable[0]
    assert (f.new_unit.file, f.new_unit.symbol) == ("src/orders/sum.ts", "orderTotal")
    assert (f.match_unit.file, f.match_unit.symbol) == ("src/cart/total.ts", "sumPrices")
    assert f.matched_ranges_source is RangeSource.JUDGE
    assert (result.base, result.head) == (world.base, world.head)
    stages = ["load_index", "map_units", "prepare", "embed", "search", "suppress", "judge"]
    assert set(result.latency_s) == {*stages, "merge_emit", "total"}  # no align: disabled
    assert result.counts["findings"] == len(result.findings)
    logged = [e for e in world.store.events if isinstance(e, OutcomeEvent)]
    assert {e.finding_id for e in logged} >= {f.finding_id for f in result.findings}


def test_check_writes_the_findings_document_of_the_schema(world: World) -> None:
    world.build()
    doc = world.check().to_dict()
    assert doc["status"] == "ok" and doc["failure"] is None
    # The pipeline reference doc owns the document's format; its example must match.
    ref = Path(__file__).parents[1] / "docs/reference/diff-check-pipeline.md"
    section = ref.read_text().split("### The findings document", 1)[1]
    example = json.loads(section.split("```json", 1)[1].split("```", 1)[0])
    assert list(example) == list(doc)
    assert set(example["counts"]) == set(doc["counts"])  # type: ignore[call-overload]
    findings = doc["findings"]
    assert isinstance(findings, list) and findings
    keys = list(findings[0])
    assert keys == [
        "finding_id",
        "new_unit",
        "match_unit",
        "matched_ranges",
        "matched_ranges_source",
        "scores",
        "verdict",
        "confidence",
        "proposed_change",
        "reasoning",
        "scope",
        "public_api",
        "dependency",
        "shared_home",
        "delivery",
        "config_version",
    ]


def test_check_aligns_when_alignment_is_enabled(world: World) -> None:
    config = dataclasses.replace(CONFIG, alignment_enabled=True, alignment_tau=0.2)
    world.build(config)
    result = world.check(config)
    assert result.failure is None
    assert "align" in result.latency_s
    actionable = [f for f in result.findings if f.verdict is Verdict.REUSE_EXISTING]
    assert actionable and actionable[0].matched_ranges_source is RangeSource.ALIGNMENT
    assert all(not want for _, want in world.judge.asks)


def test_a_diff_with_no_units_gives_no_findings_and_no_failure(tmp_path: Path) -> None:
    w = World(tmp_path / "repo", head_files={"README.md": "docs only\n"})
    w.build()
    result = w.check()
    assert result.failure is None and result.findings == ()
    assert result.counts["units_touched"] == 0


def test_check_with_whitening_off_still_runs(world: World) -> None:
    config = dataclasses.replace(CONFIG, transform=TransformKind.NONE)
    world.build(config)
    assert world.check(config).failure is None


# --- A6: fail open ---------------------------------------------------------------------------


def test_a_failing_adapter_fails_open_with_a_failure_event(world: World) -> None:
    world.build()

    def broken(pair: Pair) -> Judgement:
        raise AdapterError("fake_judge", "service down")

    world.judge = FakeJudge(broken)
    result = world.check()
    assert result.findings == () and result.failed_open
    assert world.failures() == [result.failure]
    assert result.failure is not None
    assert (result.failure.stage, result.failure.error_type) == ("judge", "AdapterError")
    assert result.to_dict()["status"] == "failed_open"


def test_any_exception_fails_open_too(world: World) -> None:
    world.build()

    class Exploding(FakeEmbedder):
        def embed(self, texts: object) -> object:  # type: ignore[override]
            raise RuntimeError("bug")

    world.embedder = Exploding()
    result = world.check()
    assert result.failure is not None
    assert (result.failure.stage, result.failure.error_type) == ("embed", "RuntimeError")
    assert result.findings == ()


def test_a_spent_budget_fails_open_before_the_next_stage(world: World) -> None:
    world.build()
    config = dataclasses.replace(CONFIG, time_budget_s=5.0)
    result = world.check(config, started_at=time.monotonic() - 10)
    assert result.failure is not None
    assert (result.failure.stage, result.failure.error_type) == (
        "load_index",
        "BudgetExceededError",
    )
    assert result.findings == () and world.failures() == [result.failure]
    assert world.judge.calls == []


def test_the_budget_is_checked_before_each_judge_call() -> None:
    inner = FakeJudge(prompt_version="p")
    run = pipeline._Run(dataclasses.replace(CONFIG, time_budget_s=5.0), time.monotonic() - 10)
    budgeted = pipeline._BudgetedJudge(inner, run)
    assert budgeted.prompt_version == "p"
    with pytest.raises(pipeline.BudgetExceededError, match="before judge"):
        budgeted.classify(None, frozenset(), True)  # type: ignore[arg-type]
    assert inner.calls == []


def test_an_index_built_at_another_commit_fails_open(world: World) -> None:
    world.build(rev=world.head)
    result = world.check()
    assert result.failure is not None and result.failure.stage == "load_index"
    message = result.failure.message
    assert f"no index of --base {world.base[:12]} under config 't1'" in message
    assert f"--rev {world.base[:12]}" in message and f"{world.head[:12]} (t1)" in message
    assert result.findings == ()


def test_an_index_of_another_config_version_fails_open(world: World) -> None:
    world.build()
    result = world.check(dataclasses.replace(CONFIG, version="t2"))
    assert result.failure is not None
    assert "under config 't2'" in result.failure.message
    assert f"{world.base[:12]} (t1)" in result.failure.message


def test_an_index_without_windows_is_refused_when_they_are_enabled(world: World) -> None:
    world.build()  # the same config version, so only the window count tells
    result = world.check(WINDOWS)
    assert result.failure is not None and result.findings == ()
    assert (result.failure.stage, result.failure.error_type) == ("load_index", "StageError")
    assert "without statement windows" in result.failure.message


def test_an_index_built_with_windows_where_none_exist_is_accepted(world: World) -> None:
    for path in ("src/cart/total.ts", "src/orders/sum.ts"):
        world.fx.write(path, FORMAT_NAME)
    world.base = world.fx.commit("only short functions")
    world.head = world.base
    assert world.build(WINDOWS).info.windows == 0
    assert world.check(WINDOWS).failure is None


def test_a_missing_index_fails_open(world: World) -> None:
    result = world.check()
    assert result.failure is not None
    assert "run `yotadiff index` first" in result.failure.message


def test_a_broken_store_still_fails_open(world: World) -> None:
    world.build()

    def no_log(event: object) -> None:
        raise AdapterError("sqlite", "disk full")

    def down(pair: Pair) -> Judgement:
        raise AdapterError("fake_judge", "down")

    world.judge = FakeJudge(down)
    world.store.log_event = no_log  # type: ignore[method-assign]
    result = world.check()
    assert result.failure is not None and result.findings == ()
