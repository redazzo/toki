"""`pipeline.sweep`, the `emit_groups` stage and `yotadiff sweep` on fakes (ADR-0015; spec
A1, A5, A6, A7, A8).

The world: a copy group (`a`, `b`, and `f` when asked: equal fingerprints, 25 nodes each)
and a near-copy group (`c`, `d`, cosine 0.95) at commit `c1`, with `e` alone.
"""

import json
from collections.abc import Callable, Sequence
from pathlib import Path

import numpy as np
import pytest
from fakes import FakeJudge, FakeRepo, FakeStore, FakeVectorIndex

from yotadiff import cli, pipeline
from yotadiff.adapters.sweep_file import SWEEP_FILE_PATH, SweepFileError
from yotadiff.model import (
    AdapterError,
    Confidence,
    Config,
    FailureEvent,
    GroupLayer,
    GroupStatus,
    IndexInfo,
    Judgement,
    Level,
    LineRange,
    MatchedRange,
    Outcome,
    OutcomeEvent,
    Pair,
    StageError,
    StatementNode,
    Suppression,
    SweepResult,
    Unit,
    Vector,
    Verdict,
)

CONFIG = Config(version="t", prompt_version="fake-p1")
COMMIT = "c1"


def unit(symbol: str, fingerprint: str, nodes: int) -> Unit:
    stmts = (StatementNode("s", LineRange(2, 2), 0, 1, nodes=nodes),) * 5
    return Unit(
        f"src/{symbol}.ts",
        symbol,
        Level.FUNCTION,
        LineRange(1, 10),
        f"code of {symbol}",
        statements=stmts,
        fingerprint=fingerprint,
    )


def v(*xs: float) -> Vector:
    return np.array(xs, dtype=np.float32)


UNITS = {
    "a": (unit("a", "copy", 5), v(1, 0, 0, 0)),
    "b": (unit("b", "copy", 5), v(1, 0, 0, 0)),
    "f": (unit("f", "copy", 5), v(1, 0, 0, 0)),
    "c": (unit("c", "fc", 2), v(0, 1, 0, 0)),
    "d": (unit("d", "fd", 2), v(0, 0.95, float(np.sqrt(1 - 0.95**2)), 0)),
    "e": (unit("e", "fe", 2), v(0, 0, 0, 1)),
}


class World:
    """A build of `symbols` at `COMMIT` in a fake store and index, and a fake repo."""

    def __init__(self, files: dict[str, str] | None = None, symbols: str = "abcde") -> None:
        units = [UNITS[s][0] for s in symbols]
        rows = np.stack([UNITS[s][1] for s in symbols])
        self.index = FakeVectorIndex()
        self.index.add(Level.FUNCTION, [u.id for u in units], rows)
        self.index.save("b1")
        self.store = FakeStore()
        info = IndexInfo(COMMIT, CONFIG.version, len(units), 0, build="b1")
        self.store.publish_build(info, units)
        self.repo = FakeRepo({COMMIT: {"src/a.ts": "", **(files or {})}})

    def sweep(self, judge: FakeJudge, config: Config = CONFIG, rev: str = COMMIT) -> SweepResult:
        return pipeline.sweep(self.repo, self.index, self.store, judge, config, rev)


def answers(by_pair: dict[str, Verdict]) -> Callable[[Pair], Judgement]:
    """A judge's answers by the pair's symbols in id order (`"ab"`), ranges the whole units;
    `not_similar` for any other pair."""

    def decide(pair: Pair) -> Judgement:
        key = "".join(sorted((pair.new.symbol, pair.match.symbol)))
        verdict = by_pair.get(key, Verdict.NOT_SIMILAR)
        ranges = (MatchedRange(pair.new.lines, pair.match.lines),)
        return Judgement(verdict, Confidence.HIGH, "Call the other.", f"{key} judged", ranges)

    return decide


def symbols(groups: Sequence[dict[str, object]]) -> list[list[str]]:
    return [[m["symbol"] for m in g["members"]] for g in groups]  # type: ignore[attr-defined]


def test_a_sweep_reports_its_groups_ranked_with_each_judged_pair() -> None:
    w = World()
    judge = FakeJudge(answers({"ab": Verdict.REUSE_EXISTING}))
    doc = w.sweep(judge).to_dict()
    assert doc["commit"] == COMMIT and doc["config_version"] == "t"
    assert doc["in_scope"] == {"function": 5, "block": 0}
    assert (doc["queue"], doc["judged_groups"], doc["calls"]) == (2, 2, 2)
    (group,) = doc["delivered"]
    assert group["layer"] == "copies" and group["level"] == "function" and group["nodes"] == 25
    assert symbols([group]) == [["a", "b"]]
    (pair,) = group["pairs"]
    assert pair["verdict"] == "reuse_existing" and pair["confidence"] == "high"
    assert pair["reasoning"] == "ab judged" and pair["proposed_change"] == "Call the other."
    assert pair["matched_ranges"] == [{"new": [1, 10], "match": [1, 10]}]
    assert pair["new_unit"]["symbol"] == "b"  # neither exported: the later id is new
    assert doc["left_out"] == 1 and doc["intentional"] == [] and doc["unjudged"] == []
    assert w.store.suppressions == {}  # the sweep writes nothing to the suppression list
    outcomes = [e.outcome for e in w.store.events if isinstance(e, OutcomeEvent)]
    assert outcomes == [Outcome.DELIVERED, Outcome.LOGGED]  # one per group, in queue order


def test_groups_judged_intentional_have_their_own_section() -> None:
    judge = FakeJudge(answers({"ab": Verdict.INTENTIONAL, "cd": Verdict.INTENTIONAL}))
    result = World().sweep(judge)
    sections = result.section(GroupStatus.INTENTIONAL)
    assert [g.group.layer for g in sections] == [GroupLayer.COPIES, GroupLayer.NEAR_COPIES]
    assert result.section(GroupStatus.DELIVERED) == ()
    assert result.to_dict()["left_out"] == 0  # only groups judged all not_similar are left out


def test_a_second_sweep_of_the_same_build_makes_no_judge_call() -> None:
    w = World()
    judge = FakeJudge(answers({"ab": Verdict.REUSE_EXISTING, "cd": Verdict.EXTRACT_SHARED}))
    first = w.sweep(judge)
    asked = len(judge.calls)
    second = w.sweep(judge)
    assert asked == 2 and len(judge.calls) == asked and second.calls == 0
    assert [g.status for g in second.groups] == [g.status for g in first.groups]
    assert all(p.cached for g in second.groups for p in g.pairs)


@pytest.mark.parametrize(
    ("budget", "judged", "calls"),
    [(1, 0, 0), (2, 1, 2), (3, 2, 3)],  # the copy group needs 2 calls, the near-copy one 1
)
def test_judging_stops_before_the_first_group_that_does_not_fit_the_budget(
    budget: int, judged: int, calls: int
) -> None:
    config = Config(version="t", prompt_version="fake-p1", sweep_judge_budget=budget)
    judge = FakeJudge(answers({"ab": Verdict.REUSE_EXISTING, "af": Verdict.REUSE_EXISTING}))
    result = World(symbols="abcdef").sweep(judge, config)
    assert (result.judged_groups, result.calls, len(judge.calls)) == (judged, calls, calls)
    unjudged = result.section(GroupStatus.UNJUDGED)
    assert len(unjudged) == 2 - judged  # the rest of the queue, listed as unjudged
    assert all(p.judgement is None for g in unjudged for p in g.pairs)


def test_a_failed_judge_call_leaves_its_pair_unjudged_and_the_sweep_goes_on() -> None:
    decide = answers({"ab": Verdict.REUSE_EXISTING})

    def flaky(pair: Pair) -> Judgement:
        if pair.new.symbol == "d":
            raise RuntimeError("usage limit")
        return decide(pair)

    w = World()
    result = w.sweep(FakeJudge(flaky))
    assert [g.status for g in result.groups] == [GroupStatus.DELIVERED, GroupStatus.UNJUDGED]
    assert result.calls == 2 and result.judged_groups == 2
    (failure,) = [e for e in w.store.events if isinstance(e, FailureEvent)]
    assert failure.stage == "judge" and failure.error_type == "RuntimeError"
    assert failure.message.startswith("src/d.ts:d:") and "usage limit" in failure.message


def test_declared_deliberate_copies_are_not_judged_or_reported_but_counted() -> None:
    toml = '[[deliberate]]\npaths = ["src/c.ts", "src/d.ts"]\nreason = "kept apart"\n'
    judge = FakeJudge(answers({"ab": Verdict.REUSE_EXISTING}))
    doc = World(files={SWEEP_FILE_PATH: toml}).sweep(judge).to_dict()
    assert doc["queue"] == 1 and len(judge.calls) == 1
    assert doc["deliberate"] == [
        {"paths": ["src/c.ts", "src/d.ts"], "reason": "kept apart", "pairs": 1, "groups": 1}
    ]


def suppress_cd(w: World) -> None:
    c, d = UNITS["c"], UNITS["d"]
    w.store.add_suppression(Suppression("fc", "fd", c[1], d[1], "intentional", CONFIG.version))


def test_a_pair_on_the_suppression_list_leaves_its_group() -> None:
    w = World()
    suppress_cd(w)
    judge = FakeJudge(answers({"ab": Verdict.REUSE_EXISTING}))
    result = w.sweep(judge)
    assert [g.group.layer.value for g in result.groups] == ["copies"]
    assert len(judge.calls) == 1
    outcomes = [e.outcome for e in w.store.events if isinstance(e, OutcomeEvent)]
    assert Outcome.SUPPRESSED in outcomes


def test_groups_after_the_budget_stop_still_leave_suppressed_pairs_out() -> None:
    w = World(symbols="abcdef")
    suppress_cd(w)
    config = Config(version="t", prompt_version="fake-p1", sweep_judge_budget=1)
    result = w.sweep(FakeJudge(answers({})), config)
    assert result.judged_groups == 0 and result.calls == 0  # the copy group needs 2 calls
    assert [g.group.layer.value for g in result.groups] == ["copies"]  # c~d's group is gone


@pytest.mark.parametrize(
    ("world", "judge", "rev", "error", "message"),
    [
        (World(), FakeJudge(), "c2", AdapterError, "unknown revision"),
        (World({SWEEP_FILE_PATH: "deliberate = "}), FakeJudge(), COMMIT, SweepFileError, "TOML"),
        (World(), FakeJudge(prompt_version="p9"), COMMIT, StageError, "prompt"),
    ],
)
def test_a_setup_error_stops_the_sweep_before_any_judge_call(
    world: World, judge: FakeJudge, rev: str, error: type[Exception], message: str
) -> None:
    with pytest.raises(error, match=message):
        world.sweep(judge, rev=rev)
    assert judge.calls == []


def test_a_commit_with_no_build_under_the_config_stops_the_sweep() -> None:
    w = World()
    w.repo = FakeRepo({COMMIT: {}, "c2": {}})
    with pytest.raises(StageError, match="no index of --rev c2"):
        w.sweep(FakeJudge(), rev="c2")


# --- yotadiff sweep ----------------------------------------------------------------------


@pytest.fixture
def swept(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """`run_sweep` replaced by the world's sweep, judged with a small budget; the commit
    each call was given."""
    revs: list[str] = []

    def run_sweep(repo_root: Path, data_dir: Path, config: Config, rev: str) -> SweepResult:
        revs.append(rev)
        small = Config(version="t", prompt_version="fake-p1", sweep_judge_budget=1)
        return World().sweep(FakeJudge(answers({"ab": Verdict.REUSE_EXISTING})), small)

    monkeypatch.setattr(pipeline, "run_sweep", run_sweep)
    return revs


def test_sweep_writes_its_report_to_stdout_or_out(
    swept: list[str], tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    args = ["sweep", str(tmp_path), "--rev", COMMIT, "--data", str(tmp_path / "data")]
    assert cli.main(args) == 0
    captured = capsys.readouterr()
    assert symbols(json.loads(captured.out)["delivered"]) == [["a", "b"]]
    assert "judged 1 of 2 groups" in captured.err
    out = tmp_path / "out" / "sweep.json"
    assert cli.main([*args, "--out", str(out)]) == 0
    assert json.loads(out.read_text())["unjudged"] and swept == [COMMIT, COMMIT]


def test_a_sweep_that_cannot_start_exits_1(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    def no_build(repo_root: Path, data_dir: Path, config: Config, rev: str) -> SweepResult:
        raise StageError("load_index", "the store holds no index")

    monkeypatch.setattr(pipeline, "run_sweep", no_build)
    args = ["sweep", str(tmp_path), "--rev", COMMIT, "--data", str(tmp_path)]
    assert cli.main(args) == 1
    captured = capsys.readouterr()
    assert captured.out == "" and "yotadiff sweep: load_index" in captured.err
