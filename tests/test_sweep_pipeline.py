"""`pipeline.sweep`, the `emit_groups` stage and `toki sweep` on fakes (ADR-0015; spec
A1, A5, A6, A7, A8).

The world: a copy group (`a`, `b`, and `f`, `g` when asked: equal fingerprints, 25 nodes each)
and a near-copy group (`c`, `d`, cosine 0.95) at commit `c1`, with `e` alone.
"""

import json
from collections.abc import Callable, Sequence
from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest
from fakes import FakeJudge, FakeRepo, FakeStore, FakeVectorIndex
from fixtures import GitFixture

from toki import cli, pipeline
from toki.adapters.sweep_file import SWEEP_FILE_PATH, SweepFileError
from toki.model import (
    AdapterError,
    BuildKey,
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
    StatementRun,
    Suppression,
    SweepResult,
    Unit,
    Vector,
    Verdict,
)

CONFIG = Config(version="t", prompt_version="fake-p1")
COMMIT = "c1"
EMBEDDER = "fake-embedder"  # the identity the build is keyed by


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
    "g": (unit("g", "copy", 5), v(1, 0, 0, 0)),
    "c": (unit("c", "fc", 2), v(0, 1, 0, 0)),
    "d": (unit("d", "fd", 2), v(0, 0.95, float(np.sqrt(1 - 0.95**2)), 0)),
    "e": (unit("e", "fe", 2), v(0, 0, 0, 1)),
}


class World:
    """A build of `symbols` at `COMMIT` in a fake store and index, and a fake repo."""

    def __init__(
        self,
        files: dict[str, str] | None = None,
        symbols: str = "abcde",
        hash_only: Sequence[Unit] = (),
    ) -> None:
        units = [UNITS[s][0] for s in symbols]
        rows = np.stack([UNITS[s][1] for s in symbols])
        self.index = FakeVectorIndex()
        self.index.add(Level.FUNCTION, [u.id for u in units], rows)
        self.index.save("b1")
        self.store = FakeStore()
        info = IndexInfo(COMMIT, BuildKey(CONFIG.version, EMBEDDER), len(units), 0, build="b1")
        self.store.publish_build(info, [*units, *hash_only])  # hash-only: no vector
        self.repo = FakeRepo({COMMIT: {"src/a.ts": "", **(files or {})}})

    def sweep(self, judge: FakeJudge, config: Config = CONFIG, rev: str = COMMIT) -> SweepResult:
        return pipeline.sweep(
            self.repo,
            self.index,
            self.store,
            judge,
            config,
            rev,
            key=pipeline.build_key(config, EMBEDDER),
        )


def test_hash_only_units_in_the_store_leave_the_sweep_unchanged() -> None:
    """Spec A12 (ADR-0017): the sweep reads the units the index holds, so a hash-only unit,
    even one whose fingerprint equals a copy group's, is not in its output."""
    run = StatementRun(LineRange(2, 5), 30, "run", "raw")
    copies = [replace(unit(s, "copy", 5), runs=(run,), hash_only=True) for s in ("h", "i")]
    judge = answers({"ab": Verdict.REUSE_EXISTING})
    plain = World().sweep(FakeJudge(judge)).to_dict()
    assert World(hash_only=copies).sweep(FakeJudge(judge)).to_dict() == plain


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
    assert doc["built"] == {"function": 5, "block": 0}
    assert (doc["skipped_groups"], doc["failed_calls"], doc["judge_stopped"]) == (0, 0, False)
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
    [(0, 0, 0), (1, 1, 1), (2, 1, 2), (3, 2, 3)],  # the copy group needs 2 calls, c~d 1
)
def test_a_group_that_does_not_fit_the_budget_is_skipped_and_judging_goes_on(
    budget: int, judged: int, calls: int
) -> None:
    config = Config(version="t", prompt_version="fake-p1", sweep_judge_budget=budget)
    judge = FakeJudge(answers({"ab": Verdict.REUSE_EXISTING, "af": Verdict.REUSE_EXISTING}))
    result = World(symbols="abcdef").sweep(judge, config)
    assert (result.judged_groups, result.calls, len(judge.calls)) == (judged, calls, calls)
    assert result.skipped_groups == 2 - judged
    unjudged = result.section(GroupStatus.UNJUDGED)
    assert len(unjudged) == 2 - judged  # the groups skipped, listed as unjudged
    assert all(p.judgement is None for g in unjudged for p in g.pairs)


def test_a_head_group_bigger_than_the_budget_does_not_block_the_groups_after_it() -> None:
    config = Config(version="t", prompt_version="fake-p1", sweep_judge_budget=2)
    judge = FakeJudge(answers({"cd": Verdict.EXTRACT_SHARED}))
    result = World(symbols="abfgcd").sweep(judge, config)  # 4 copies: 3 pairs, then c~d
    assert [g.status for g in result.groups] == [GroupStatus.UNJUDGED, GroupStatus.DELIVERED]
    assert (result.judged_groups, result.skipped_groups, result.calls) == (1, 1, 1)
    doc = result.to_dict()
    assert (doc["judged_groups"], doc["skipped_groups"]) == (1, 1)


def flaky(pair: Pair) -> Judgement:
    """Fails on a pair whose `new` is d; else answers `ab` with reuse_existing."""
    if pair.new.symbol == "d":
        raise RuntimeError("usage limit")
    return answers({"ab": Verdict.REUSE_EXISTING})(pair)


def test_a_failed_judge_call_leaves_its_pair_unjudged_and_the_sweep_goes_on() -> None:
    w = World()
    result = w.sweep(FakeJudge(flaky))
    assert [g.status for g in result.groups] == [GroupStatus.DELIVERED, GroupStatus.UNJUDGED]
    assert result.calls == 2 and result.judged_groups == 2 and result.failed_calls == 1
    assert not result.judge_stopped and result.to_dict()["failed_calls"] == 1
    (failure,) = [e for e in w.store.events if isinstance(e, FailureEvent)]
    assert failure.stage == "judge" and failure.error_type == "RuntimeError"
    assert failure.message.startswith("src/d.ts:d:") and "usage limit" in failure.message


def fail(pair: Pair) -> Judgement:
    raise RuntimeError("usage limit")


def test_judging_stops_after_three_failed_calls_in_a_row() -> None:
    w = World(symbols="abfgcd")  # 3 copy pairs, then c~d
    judge = FakeJudge(fail)
    result = w.sweep(judge)
    assert len(judge.calls) == 3 and result.calls == 3 and result.failed_calls == 3
    assert result.judge_stopped and result.to_dict()["judge_stopped"] is True
    assert result.judged_groups == 1 and result.skipped_groups == 0
    assert [g.status for g in result.groups] == [GroupStatus.UNJUDGED] * 2


def test_a_call_that_succeeds_resets_the_failures_in_a_row() -> None:
    decide = answers({})

    def every_third_succeeds(pair: Pair) -> Judgement:
        n = len(judge.calls)  # the fake records the call before it answers
        if n % 3:
            raise RuntimeError("flaky")
        return decide(pair)

    judge = FakeJudge(every_third_succeeds)
    result = World(symbols="abfgcd").sweep(judge)
    assert result.calls == 4 and result.failed_calls == 3 and not result.judge_stopped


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


def test_groups_skipped_for_the_budget_still_leave_suppressed_pairs_out() -> None:
    w = World(symbols="abcdef")
    suppress_cd(w)
    config = Config(version="t", prompt_version="fake-p1", sweep_judge_budget=1)
    result = w.sweep(FakeJudge(answers({})), config)
    assert result.judged_groups == 0 and result.calls == 0  # the copy group needs 2 calls
    assert result.skipped_groups == 1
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
    with pytest.raises(StageError, match=r"there is no index of c2 .*`toki index --rev c2`"):
        w.sweep(FakeJudge(), rev="c2")


# --- toki sweep ----------------------------------------------------------------------


def run_sweep_with(
    monkeypatch: pytest.MonkeyPatch,
    judge: Callable[[Pair], Judgement],
    symbols: str = "abfgcd",
) -> list[str]:
    """`run_sweep` replaced by the sweep of a world of `symbols` with `judge`, under the CLI's
    config; returns the list of the commit each call was given."""
    revs: list[str] = []

    def run_sweep(
        repo_root: Path, data_dir: Path, config: Config, rev: str, **_: object
    ) -> SweepResult:
        revs.append(rev)
        return World(symbols=symbols).sweep(FakeJudge(judge), config)

    monkeypatch.setattr(pipeline, "run_sweep", run_sweep)
    return revs


@pytest.fixture
def swept(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """`run_sweep` replaced by the default world's sweep; the commit each call was given."""
    return run_sweep_with(monkeypatch, answers({"ab": Verdict.REUSE_EXISTING}), "abcde")


def cli_config(tmp_path: Path, extra: str = "") -> str:
    """A config file matching `CONFIG`, plus the TOML lines `extra`."""
    path = tmp_path / "config.toml"
    path.write_text(f'version = "t"\nprompt_version = "fake-p1"\n{extra}')
    return str(path)


def sweep_args(tmp_path: Path, extra: str = "") -> list[str]:
    """`toki sweep` of `COMMIT` in an empty repository, its home beside it: `run_sweep` is
    replaced, so the repository is only found, never read."""
    repo, config = GitFixture(tmp_path / "repo").root, cli_config(tmp_path, extra)
    where = ["-C", str(repo), "--home", str(tmp_path / "home")]
    return ["sweep", *where, "--rev", COMMIT, "--config", config]


def test_sweep_writes_its_report_to_stdout_or_out(
    swept: list[str], tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    args = [*sweep_args(tmp_path, "sweep_judge_budget = 1\n"), "--json"]
    assert cli.main(args) == 0
    captured = capsys.readouterr()
    assert symbols(json.loads(captured.out)["delivered"]) == [["a", "b"]]
    assert captured.err == (
        "toki sweep: 1 group left unjudged: a sweep makes at most 1 judge calls; to judge more,"
        " raise sweep_judge_budget in the repository's .toki/config.toml\n"
    )
    out = tmp_path / "out" / "sweep.json"
    assert cli.main([*args, "--out", str(out)]) == 0
    assert json.loads(out.read_text())["unjudged"] and swept == [COMMIT, COMMIT]


def test_a_sweep_that_cannot_start_exits_1(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    def no_build(
        repo_root: Path, data_dir: Path, config: Config, rev: str, **_: object
    ) -> SweepResult:
        raise StageError("load_index", "the store holds no index")

    monkeypatch.setattr(pipeline, "run_sweep", no_build)
    assert cli.main(sweep_args(tmp_path)) == 1
    captured = capsys.readouterr()
    assert (captured.out, captured.err) == ("", "toki sweep: the store holds no index\n")


def test_a_sweep_whose_every_judge_call_failed_exits_1_with_its_report(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    run_sweep_with(monkeypatch, fail)
    assert cli.main([*sweep_args(tmp_path), "--json"]) == 1
    captured = capsys.readouterr()
    report = json.loads(captured.out)
    assert report["failed_calls"] == 3 and "usage limit" in report["judge_error"]
    assert captured.err == ""  # the report's first line says it, not stderr
    assert cli.main(sweep_args(tmp_path)) == 1
    first = capsys.readouterr().out.splitlines()[0]
    assert first.startswith("toki sweep: every judge call failed (3), so nothing was judged: ")
    assert "usage limit" in first


def test_a_sweep_with_some_failed_judge_calls_says_so_and_exits_0(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    run_sweep_with(monkeypatch, flaky)
    assert cli.main(sweep_args(tmp_path)) == 0
    err = capsys.readouterr().err
    assert "1 of 4 judge calls failed; the last: " in err and "in a row" not in err
    assert "usage limit" in err


def test_a_level_with_no_unit_in_scope_but_some_built_is_warned_about(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    run_sweep_with(monkeypatch, answers({}))
    assert cli.main(sweep_args(tmp_path, 'source_roots = ["lib"]\n')) == 0
    err = capsys.readouterr().err
    assert (
        "none of the 6 functions indexed is under the source folders the config names (lib)" in err
    )
    assert "name this repository's source folders in source_roots" in err
    assert "no block" not in err  # the build holds no block: nothing to warn about
