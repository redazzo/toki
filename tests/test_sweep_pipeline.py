"""`pipeline.sweep`, the `emit_groups` stage and `toki sweep` on fakes (ADR-0027, decisions
8 to 13; spec A7).

The world: a copy group (`a`, `b`, and `f`, `g` when asked: equal fingerprints, 25 nodes each)
and a near-copy group (`c`, `d`, cosine 0.95) at commit `c1`, with `e` alone.
"""

import json
from collections.abc import Sequence
from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest
from fakes import FakeRepo, FakeStore, FakeVectorIndex
from fixtures import GitFixture

from toki import cli, pipeline
from toki.adapters.sweep_file import SWEEP_FILE_PATH, SweepFileError
from toki.model import (
    AdapterError,
    BuildKey,
    Config,
    IndexInfo,
    Level,
    LineRange,
    Outcome,
    OutcomeEvent,
    StageError,
    StatementNode,
    StatementRun,
    Suppression,
    SweepResult,
    Unit,
    Vector,
)

CONFIG = Config(version="t")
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

    def sweep(self, config: Config = CONFIG, rev: str = COMMIT) -> SweepResult:
        return pipeline.sweep(
            self.repo,
            self.index,
            self.store,
            config,
            rev,
            key=pipeline.build_key(config, EMBEDDER),
        )


def test_hash_only_units_in_the_store_leave_the_sweep_unchanged() -> None:
    """Spec A12 (ADR-0017): the sweep reads the units the index holds, so a hash-only unit,
    even one whose fingerprint equals a copy group's, is not in its output."""
    run = StatementRun(LineRange(2, 5), 30, "run", "raw")
    copies = [replace(unit(s, "copy", 5), runs=(run,), hash_only=True) for s in ("h", "i")]
    assert World(hash_only=copies).sweep().to_dict() == World().sweep().to_dict()


def symbols(groups: Sequence[dict[str, object]]) -> list[list[str]]:
    return [[m["symbol"] for m in g["members"]] for g in groups]  # type: ignore[attr-defined]


def test_a_sweep_reports_every_group_ranked_with_each_pairs_cosine_and_no_verdict() -> None:
    """A7: every group is reported, with no judge and no judge budget."""
    w = World()
    doc = w.sweep().to_dict()
    assert doc["status"] == "ok"
    assert doc["commit"] == COMMIT and doc["config_version"] == "t"
    assert doc["embedding_model"] == CONFIG.embedding_model
    assert doc["in_scope"] == {"function": 5, "block": 0}
    assert doc["built"] == {"function": 5, "block": 0}
    copies, near = doc["groups"]
    assert copies["layer"] == "copies" and copies["level"] == "function"
    assert copies["nodes"] == 25 and symbols([copies]) == [["a", "b"]]
    assert near["layer"] == "near_copies" and symbols([near]) == [["c", "d"]]
    (pair,) = copies["pairs"]
    assert set(pair) == {"new_unit", "match_unit", "embedding_cosine"}
    assert pair["new_unit"]["symbol"] == "b"  # neither exported: the later id is new
    assert near["pairs"][0]["embedding_cosine"] == pytest.approx(0.95, abs=1e-6)
    judged = {"delivered", "intentional", "unjudged", "left_out", "calls", "judged_groups"}
    assert not judged & set(doc) and "status" not in copies
    assert w.store.suppressions == {}  # the sweep writes nothing to the suppression list
    outcomes = [e.outcome for e in w.store.events if isinstance(e, OutcomeEvent)]
    assert outcomes == [Outcome.DELIVERED, Outcome.DELIVERED]  # one per group, in queue order


def test_declared_deliberate_copies_are_not_reported_but_counted() -> None:
    """A7: `.toki/sweep.toml` still sets groups aside."""
    toml = '[[deliberate]]\npaths = ["src/c.ts", "src/d.ts"]\nreason = "kept apart"\n'
    doc = World(files={SWEEP_FILE_PATH: toml}).sweep().to_dict()
    assert symbols(doc["groups"]) == [["a", "b"]]  # type: ignore[arg-type]
    assert doc["deliberate"] == [
        {"paths": ["src/c.ts", "src/d.ts"], "reason": "kept apart", "pairs": 1, "groups": 1}
    ]


def suppress_cd(w: World) -> None:
    c, d = UNITS["c"], UNITS["d"]
    w.store.add_suppression(Suppression("fc", "fd", c[1], d[1], "intentional", CONFIG.version))


def test_a_pair_on_the_suppression_list_leaves_its_group() -> None:
    w = World()
    suppress_cd(w)
    result = w.sweep()
    assert [g.layer.value for g in result.groups] == ["copies"]
    outcomes = [e.outcome for e in w.store.events if isinstance(e, OutcomeEvent)]
    assert Outcome.SUPPRESSED in outcomes


@pytest.mark.parametrize(
    ("world", "rev", "error", "message"),
    [
        (World(), "c2", AdapterError, "unknown revision"),
        (World({SWEEP_FILE_PATH: "deliberate = "}), COMMIT, SweepFileError, "TOML"),
    ],
)
def test_a_setup_error_stops_the_sweep(
    world: World, rev: str, error: type[Exception], message: str
) -> None:
    with pytest.raises(error, match=message):
        world.sweep(rev=rev)


def test_a_commit_with_no_build_under_the_config_stops_the_sweep() -> None:
    w = World()
    w.repo = FakeRepo({COMMIT: {}, "c2": {}})
    with pytest.raises(StageError, match=r"there is no index of c2 .*`toki index --rev c2`"):
        w.sweep(rev="c2")


# --- toki sweep ----------------------------------------------------------------------


def run_sweep_with(monkeypatch: pytest.MonkeyPatch, symbols: str = "abfgcd") -> list[str]:
    """`run_sweep` replaced by the sweep of a world of `symbols`, under the CLI's config;
    returns the list of the commit each call was given."""
    revs: list[str] = []

    def run_sweep(
        repo_root: Path, data_dir: Path, config: Config, rev: str, **_: object
    ) -> SweepResult:
        revs.append(rev)
        return World(symbols=symbols).sweep(config)

    monkeypatch.setattr(pipeline, "run_sweep", run_sweep)
    return revs


@pytest.fixture
def swept(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """`run_sweep` replaced by the default world's sweep; the commit each call was given."""
    return run_sweep_with(monkeypatch, "abcde")


def cli_config(tmp_path: Path, extra: str = "") -> str:
    """A config file matching `CONFIG`, plus the TOML lines `extra`."""
    path = tmp_path / "config.toml"
    path.write_text(f'version = "t"\n{extra}')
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
    args = [*sweep_args(tmp_path), "--json"]
    assert cli.main(args) == 0
    captured = capsys.readouterr()
    assert symbols(json.loads(captured.out)["groups"]) == [["a", "b"], ["c", "d"]]
    assert captured.err == ""
    out = tmp_path / "out" / "sweep.json"
    assert cli.main([*args, "--out", str(out)]) == 0
    assert len(json.loads(out.read_text())["groups"]) == 2 and swept == [COMMIT, COMMIT]


def test_the_sweep_text_lists_every_group_with_its_members(
    swept: list[str], tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert cli.main(sweep_args(tmp_path)) == 0
    out = capsys.readouterr().out
    lines = out.splitlines()
    assert lines[0] == f"toki sweep: 2 groups of copies to look at in {COMMIT}"
    assert lines[1] == f"  under config t, cosines from {CONFIG.embedding_model}"
    assert "2 functions (copies), best cosine 1.000" in out
    assert "2 functions (near_copies), best cosine 0.950" in out
    assert "src/a.ts:1-10 a" in out and "src/d.ts:1-10 d" in out
    assert "judge" not in out and "verdict" not in out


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


def test_a_level_with_no_unit_in_scope_but_some_built_is_warned_about(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    run_sweep_with(monkeypatch)
    assert cli.main(sweep_args(tmp_path, 'source_roots = ["lib"]\n')) == 0
    err = capsys.readouterr().err
    assert (
        "none of the 6 functions indexed is under the source folders the config names (lib)" in err
    )
    assert "name this repository's source folders in source_roots" in err
    assert "no block" not in err  # the build holds no block: nothing to warn about
