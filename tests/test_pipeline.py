"""End-to-end tests of `pipeline.build_index` and `pipeline.check` (A1, A2, A6).

A real git repository (`GitFixture`, read through `GitRepo`) with fakes for the parser,
embedder, index, store and judge.
"""

import dataclasses
import json
import time
from pathlib import Path

import pytest
from fakes import FakeEmbedder, FakeJudge, FakeParser, FakeStore, FakeVectorIndex
from fixtures import GitFixture

from yotadiff import pipeline
from yotadiff.adapters.git_repo import GitRepo
from yotadiff.model import (
    AdapterError,
    Confidence,
    Config,
    FailureEvent,
    Judgement,
    Level,
    MatchedRange,
    OutcomeEvent,
    Pair,
    RangeSource,
    StageError,
    TransformKind,
    Verdict,
)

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
    assert world.store.get_index_info() == result.info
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


def test_a_build_that_stops_part_way_leaves_no_index(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    world.build()

    def killed() -> None:
        raise KeyboardInterrupt

    monkeypatch.setattr(world.index, "save", killed)
    with pytest.raises(KeyboardInterrupt):
        world.build(rev=world.head)
    # The old record would describe vectors this build was replacing.
    assert world.store.get_index_info() is None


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
    assert f"index built at {world.head[:12]}" in result.failure.message
    assert result.findings == ()


def test_an_index_of_another_config_version_fails_open(world: World) -> None:
    world.build()
    result = world.check(dataclasses.replace(CONFIG, version="t2"))
    assert result.failure is not None
    assert "index built under config 't1'" in result.failure.message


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
