"""The `Store` port: every case runs against the fake and the SQLite adapter, so they agree.
SQLite-only cases (persistence, the schema version) follow."""

import json
import sqlite3
from collections.abc import Iterator
from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest
from fakes import FakeStore

from yotadiff.adapters import sqlite_store
from yotadiff.adapters.sqlite_store import SCHEMA_VERSION, SqliteStore
from yotadiff.model import (
    AdapterError,
    Change,
    Confidence,
    Event,
    FailureEvent,
    FittedTransform,
    IndexInfo,
    Judgement,
    Level,
    LineRange,
    MatchedRange,
    ModuleMapEvent,
    Outcome,
    OutcomeEvent,
    StatementNode,
    StatementRun,
    Suppression,
    Token,
    TokenKind,
    TransformKind,
    Unit,
    Verdict,
    pair_fingerprint,
)
from yotadiff.ports import Store

UNIT = Unit(
    "src/a.ts",
    "f",
    Level.FUNCTION,
    LineRange(1, 3),
    "function f() { return 'x' }",
    tokens=(
        Token("function", TokenKind.KEYWORD, 0, 8),
        Token("f", TokenKind.IDENTIFIER, 9, 10),
        Token("'x'", TokenKind.LITERAL, 22, 25, literal_type="string"),
    ),
    statements=(StatementNode("return_statement", LineRange(2, 2), 15, 25, nodes=3),),
    exported=True,
    change=Change.MODIFIED,
    changed_lines=(LineRange(2, 2),),
    normalised="function ID0() { return string }",
    fingerprint="abc",
)
BLOCK = Unit("src/a.ts", "f.if@1", Level.BLOCK, LineRange(2, 2), "if (x) {}", parent=UNIT.id)
RUN_A = StatementRun(LineRange(2, 5), 31, "fp-a", "raw-a")
RUN_B = StatementRun(LineRange(3, 6), 30, "fp-b", "raw-b")
# A hash-only unit (ADR-0017): two runs, one shared with HASHED.
SHORT = replace(UNIT, symbol="g", runs=(RUN_A, RUN_B), hash_only=True)
HASHED = replace(UNIT, file="src/b.ts", runs=(replace(RUN_A, lines=LineRange(7, 10)),))


def _suppression(version: str = "v0") -> Suppression:
    return Suppression(
        "fa", "fb", np.arange(3, dtype=np.float32), np.ones(3, np.float32), "intentional", version
    )


@pytest.fixture(params=["fake", "sqlite-memory", "sqlite-file"])
def store(request: pytest.FixtureRequest, tmp_path: Path) -> Iterator[Store]:
    if request.param == "fake":
        yield FakeStore()
        return
    path = ":memory:" if request.param == "sqlite-memory" else tmp_path / "store.db"
    with SqliteStore(path) as s:
        yield s


def test_it_implements_the_port(store: Store) -> None:
    assert isinstance(store, Store)


JUDGEMENT = Judgement(Verdict.NOT_SIMILAR, Confidence.LOW, "", "unrelated")


def _info(build: str, functions: int = 3) -> IndexInfo:
    return IndexInfo("c1", "v0", functions, 4, build=build)


def test_the_published_builds_are_read_newest_first(store: Store) -> None:
    assert not store.get_builds()
    for info in (_info("b1"), _info("b2", 7), _info("b3", 0)):
        store.publish_build(info, [])
        assert store.get_builds()[0] == info
    assert [i.build for i in store.get_builds()] == ["b3", "b2", "b1"]


def test_removed_builds_take_their_records_and_units_and_nothing_else(store: Store) -> None:
    for build in ("b1", "b2", "b3"):
        store.publish_build(_info(build), [UNIT])
    entry = _suppression()
    store.add_suppression(entry)
    store.put_verdict("pair", "v0", JUDGEMENT)
    store.put_vectors("e", {"h": np.ones(2, np.float32)})
    store.put_transform("v0", FittedTransform(TransformKind.NONE, np.zeros(2, np.float32)))
    event = FailureEvent("embed", "X", "m", "v0")
    store.log_event(event)
    store.remove_builds([])
    store.remove_builds(["b1", "b3", "unknown"])
    assert [i.build for i in store.get_builds()] == ["b2"]
    store.use_build("b2")
    assert store.get_units([UNIT.id]) == {UNIT.id: UNIT}  # the last one left
    store.use_build("b1")
    with pytest.raises(AdapterError, match="b1 is not in the store"):
        store.get_units([])
    assert store.get_suppression(entry.pair_fingerprint) is not None
    assert store.get_verdict("pair", "v0") == JUDGEMENT
    assert set(store.get_vectors("e", ["h"])) == {"h"} and store.get_transform("v0") is not None
    assert store.events == [event]  # type: ignore[attr-defined]


def test_a_removal_is_one_transaction_and_is_synced(tmp_path: Path) -> None:
    with SqliteStore(tmp_path / "s.db") as store:
        for build in ("b1", "b2"):
            store.publish_build(_info(build), [UNIT])
        ran: list[str] = []
        store._conn.set_trace_callback(ran.append)
        store.remove_builds(["b1", "b2"])
        store._conn.set_trace_callback(None)
        assert [s.split()[0] for s in ran] == [
            "PRAGMA",
            "BEGIN",
            *["DELETE"] * 6,
            "COMMIT",
            "PRAGMA",
        ]
        assert ran[0].endswith("FULL") and ran[-1].endswith("NORMAL")
        store.publish_build(_info("b3"), [UNIT])
        store._conn.execute(
            "CREATE TRIGGER no BEFORE DELETE ON builds BEGIN SELECT RAISE(ABORT, 'no'); END"
        )
        with pytest.raises(AdapterError, match="cannot remove"):
            store.remove_builds(["b3"])
        store.use_build("b3")
        assert store.get_units([UNIT.id]) == {UNIT.id: UNIT}
        assert store._conn.execute("PRAGMA synchronous").fetchone() == (1,)  # NORMAL again


def test_sqlite_creates_a_missing_parent_directory(tmp_path: Path) -> None:
    with SqliteStore(tmp_path / "new" / "dir" / "store.db") as s:
        assert not s.get_builds()


def test_units_round_trip(store: Store) -> None:
    store.publish_build(_info("b1"), [UNIT, BLOCK])
    with pytest.raises(AdapterError, match="chosen"):
        store.get_units([UNIT.id])
    store.use_build("b1")
    got = store.get_units([BLOCK.id, "missing", UNIT.id])
    assert got == {BLOCK.id: BLOCK, UNIT.id: UNIT}
    assert list(got) == [BLOCK.id, UNIT.id]
    assert store.get_units([]) == {}


def test_a_unit_row_from_schema_4_reads_as_not_hash_only() -> None:
    row = sqlite_store._unit_to_json(SHORT)
    del row["hash_only"]
    assert sqlite_store._unit_from_json(row) == replace(SHORT, runs=(), hash_only=False)


def test_runs_and_hash_only_units_round_trip(store: Store) -> None:
    store.publish_build(_info("b1"), [SHORT, HASHED, UNIT])
    store.publish_build(_info("b2"), [UNIT])
    with pytest.raises(AdapterError, match="chosen"):
        store.runs_by_fingerprint(["fp-a"])
    store.use_build("b1")
    # A unit comes back without its runs: they are read by fingerprint.
    assert store.get_units([SHORT.id, HASHED.id, UNIT.id]) == {
        SHORT.id: replace(SHORT, runs=()),
        HASHED.id: replace(HASHED, runs=()),
        UNIT.id: UNIT,
    }
    got = store.runs_by_fingerprint(["fp-a", "fp-b", "missing"])
    assert {k: list(v) for k, v in got.items()} == {
        "fp-a": [(SHORT.id, RUN_A), (HASHED.id, HASHED.runs[0])],
        "fp-b": [(SHORT.id, RUN_B)],
    }
    assert store.runs_by_fingerprint([]) == {}
    store.use_build("b2")
    assert store.runs_by_fingerprint(["fp-a"]) == {}
    store.remove_builds(["b1"])
    store.use_build("b1")
    with pytest.raises(AdapterError, match="not in the store"):
        store.runs_by_fingerprint(["fp-a"])


def test_a_statement_without_a_node_count_is_refused(store: Store) -> None:
    uncounted = replace(UNIT, statements=(replace(UNIT.statements[0], nodes=None),))
    with pytest.raises(AdapterError, match="node count"):
        store.publish_build(_info("b1"), [BLOCK, uncounted])
    assert not store.get_builds()


def test_units_are_read_from_one_build(store: Store) -> None:
    changed = replace(UNIT, exported=False)
    store.publish_build(_info("b1"), [UNIT, BLOCK])
    store.use_build("b1")
    store.publish_build(_info("b2"), [changed])
    ids = [UNIT.id, BLOCK.id]
    assert store.get_units(ids) == {UNIT.id: UNIT, BLOCK.id: BLOCK}  # still b1's
    store.use_build("b2")
    assert store.get_units(ids) == {UNIT.id: changed}  # no stale BLOCK


def test_a_taken_build_id_is_refused_and_changes_nothing(store: Store) -> None:
    store.publish_build(_info("b1"), [UNIT])
    with pytest.raises(AdapterError, match="b1"):
        store.publish_build(_info("b1"), [BLOCK])
    store.use_build("b1")
    assert store.get_units([UNIT.id, BLOCK.id]) == {UNIT.id: UNIT}


def test_a_publication_is_invisible_until_it_is_whole(tmp_path: Path) -> None:
    path = tmp_path / "store.db"

    def stops() -> Iterator[Unit]:
        yield BLOCK
        raise KeyboardInterrupt

    with SqliteStore(path) as writer, SqliteStore(path) as reader:
        writer.publish_build(_info("b1"), [UNIT])
        with pytest.raises(KeyboardInterrupt):
            writer.publish_build(_info("b2"), stops())
        # The units are in, the record is refused: the whole transaction goes.
        writer._conn.execute(
            "CREATE TRIGGER full BEFORE INSERT ON builds BEGIN SELECT RAISE(ABORT, 'full'); END"
        )
        with pytest.raises(AdapterError, match="full"):
            writer.publish_build(_info("b2"), [BLOCK])
        for s in (reader, writer):
            assert s.get_builds()[0] == _info("b1")
            s.use_build("b2")
            with pytest.raises(AdapterError, match="not in the store"):
                s.get_units([BLOCK.id])
        writer._conn.execute("DROP TRIGGER full")
        writer.publish_build(_info("b2"), [BLOCK])
        assert reader.get_builds()[0] == _info("b2")
        assert reader.get_units([BLOCK.id]) == {BLOCK.id: BLOCK}


def test_suppression_round_trips_under_the_order_free_key(store: Store) -> None:
    entry = _suppression()
    store.add_suppression(entry)
    assert store.get_suppression("missing") is None
    got = store.get_suppression(entry.pair_fingerprint)
    assert got is not None
    assert (got.new_fingerprint, got.match_fingerprint) == ("fa", "fb")
    assert np.array_equal(got.new_vector, entry.new_vector)
    assert np.array_equal(got.match_vector, entry.match_vector)
    assert got.new_vector.dtype == np.float32
    assert (got.reason, got.config_version) == ("intentional", "v0")
    swapped = Suppression("fb", "fa", entry.match_vector, entry.new_vector, "reverted twice", "v1")
    store.add_suppression(swapped)  # the same pair: it replaces the first entry
    again = store.get_suppression(entry.pair_fingerprint)
    assert again is not None and again.config_version == "v1"


def test_a_suppression_without_vectors_round_trips(store: Store) -> None:
    entry = Suppression("fp", "fp", None, None, "intentional", "v0")
    store.add_suppression(entry)
    got = store.get_suppression(entry.pair_fingerprint)
    assert got is not None and got.new_vector is None and got.match_vector is None
    assert (got.new_fingerprint, got.reason) == ("fp", "intentional")


def test_a_proven_pairs_suppression_is_keyed_by_its_locations(store: Store) -> None:
    """ADR-0017, decision 10: location ids, no vectors; the key is theirs, so another pair of
    the same fingerprints does not find the entry."""
    entry = Suppression("fp", "fp", None, None, "intentional", "v0", "l-a", "l-b")
    store.add_suppression(entry)
    assert entry.pair_fingerprint == pair_fingerprint("l-b", "l-a") != pair_fingerprint("fp", "fp")
    got = store.get_suppression(entry.pair_fingerprint)
    assert got is not None and (got.new_location, got.match_location) == ("l-a", "l-b")
    assert got.pair_fingerprint == entry.pair_fingerprint
    assert store.get_suppression(pair_fingerprint("fp", "fp")) is None


def test_verdict_cache_is_keyed_by_pair_and_config_version(store: Store) -> None:
    jd = Judgement(
        Verdict.EXTRACT_SHARED,
        Confidence.MEDIUM,
        "extract the loop",
        "same loop",
        (MatchedRange(LineRange(2, 4), LineRange(10, 12)),),
    )
    store.put_verdict("fp", "v0", jd)
    assert store.get_verdict("fp", "v0") == jd
    assert store.get_verdict("fp", "v1") is None
    assert store.get_verdict("other", "v0") is None
    later = Judgement(Verdict.INTENTIONAL, Confidence.HIGH, "", "diverges")
    store.put_verdict("fp", "v1", later)
    assert store.get_verdict("fp", "v0") == jd
    assert store.get_verdict("fp", "v1") == later


@pytest.mark.parametrize("kind", list(TransformKind))
def test_transform_round_trips_per_config_version(store: Store, kind: TransformKind) -> None:
    mean = np.linspace(0, 1, 4, dtype=np.float32)
    matrix = np.arange(8, dtype=np.float32).reshape(4, 2) if kind is TransformKind.WHITEN else None
    store.put_transform("v0", FittedTransform(kind, mean, matrix))
    got = store.get_transform("v0")
    assert got is not None and got.kind is kind
    assert np.array_equal(got.mean, mean)
    if matrix is None:
        assert got.matrix is None
    else:
        assert got.matrix is not None and np.array_equal(got.matrix, matrix)
    assert store.get_transform("v1") is None


def test_the_first_transform_of_a_config_version_is_kept(store: Store) -> None:
    for value in (1, 2):
        mean = np.full(2, value, np.float32)
        store.put_transform("v0", FittedTransform(TransformKind.MEAN_CENTRE, mean))
    got = store.get_transform("v0")
    assert got is not None and got.mean.tolist() == [1, 1]


def test_vectors_round_trip_by_identity_and_hash(store: Store) -> None:
    v = np.array([0.5, -1.25, 1e-7], np.float32)
    store.put_vectors("m1", {"h1": v, "h2": v + 1})
    store.put_vectors("m2", {"h1": v + 2})
    got = store.get_vectors("m1", ["h2", "h1", "h1", "unknown"])
    assert set(got) == {"h1", "h2"}
    np.testing.assert_array_equal(got["h1"], v)
    assert got["h1"].dtype == np.float32
    np.testing.assert_array_equal(store.get_vectors("m2", ["h1", "h2"])["h1"], v + 2)
    assert store.get_vectors("m3", ["h1"]) == {}
    store.put_vectors("m1", {"h1": v * 2})
    np.testing.assert_array_equal(store.get_vectors("m1", ["h1"])["h1"], v * 2)


def test_events_are_kept_in_order(store: Store) -> None:
    events: list[Event] = [
        FailureEvent("embed", "StageError", "boom", "v0"),
        ModuleMapEvent("module_map_fallback", ".yotadiff/modules.toml", "bad", "v0"),
        OutcomeEvent("f-1", Outcome.DROPPED_BY_GUARDRAIL, "v0", detail="range check"),
        OutcomeEvent("f-2", Outcome.DELIVERED, "v0"),
    ]
    for e in events:
        store.log_event(e)
    assert store.events == events  # type: ignore[attr-defined]


# --- SQLite only -------------------------------------------------------------------------


def test_everything_survives_reopening(tmp_path: Path) -> None:
    path = tmp_path / "store.db"
    with SqliteStore(path) as s:
        s.publish_build(_info("b1"), [UNIT])
        s.add_suppression(_suppression())
        s.put_verdict("fp", "v0", Judgement(Verdict.NOT_SIMILAR, Confidence.LOW, "", "no"))
        s.put_transform("v0", FittedTransform(TransformKind.MEAN_CENTRE, np.ones(2, np.float32)))
        s.log_event(FailureEvent("judge", "AdapterError", "timeout", "v0"))
    with SqliteStore(path) as s:
        s.use_build("b1")
        assert s.get_units([UNIT.id]) == {UNIT.id: UNIT}
        assert s.get_suppression(_suppression().pair_fingerprint) is not None
        assert s.get_verdict("fp", "v0") is not None
        assert s.get_transform("v0") is not None
        assert len(s.events) == 1
        assert s.schema_version() == SCHEMA_VERSION


def test_events_are_stored_as_json_with_a_timestamp(tmp_path: Path) -> None:
    path = tmp_path / "store.db"
    with SqliteStore(path) as s:
        s.log_event(OutcomeEvent("f-1", Outcome.SUPPRESSED, "v0"))
    with sqlite3.connect(path) as conn:
        kind, logged_at, data = conn.execute("SELECT type, logged_at, data FROM events").fetchone()
    assert kind == "outcome" and logged_at.endswith("+00:00")
    assert data == (
        '{"finding_id": "f-1", "outcome": "suppressed", "config_version": "v0", "detail": null, '
        '"new_module": null, "match_module": null, "scope_fallback": null, '
        '"dependency": null}'
    )


def _version_1_store(path: Path) -> None:
    """A store as version 1 wrote it, with one index record and one verdict."""
    with sqlite3.connect(path) as conn:
        conn.executescript(sqlite_store._SCHEMA_V1)
        conn.execute("CREATE TABLE schema_version (version INTEGER NOT NULL)")
        conn.execute("INSERT INTO schema_version VALUES (1)")
        conn.execute("INSERT INTO index_info VALUES (1, 'c1', 'v0', 3, 4)")
        judgement = Judgement(Verdict.NOT_SIMILAR, Confidence.LOW, "", "no")
        row = ("fp", "v0", json.dumps(judgement.to_dict()))
        conn.execute("INSERT INTO verdicts VALUES (?, ?, ?)", row)
    conn.close()


@pytest.mark.parametrize("version", [1, 2, 3, 4])
def test_an_older_store_loses_only_its_index(tmp_path: Path, version: int) -> None:
    path = tmp_path / "store.db"
    _version_1_store(path)
    vector = np.ones(2, np.float32)
    with sqlite3.connect(path) as conn:
        steps = [sqlite_store._MIGRATIONS[n] for n in range(1, version)]
        for step in steps:
            step(conn)
        conn.execute("UPDATE schema_version SET version = ?", (version,))
        if version < 4:
            conn.execute("INSERT INTO units VALUES ('u', '{}')")
        conn.execute(
            "INSERT INTO transforms VALUES ('v0', 'mean_centre', ?, 2, NULL, NULL)",
            (vector.tobytes(),),
        )
        conn.execute(
            "INSERT INTO suppressions VALUES (?, 'fa', 'fb', ?, ?, 2, 'intentional', 'v0')",
            (_suppression().pair_fingerprint, vector.tobytes(), vector.tobytes()),
        )
        event = '{"stage": "judge", "error_type": "E", "message": "m", "config_version": "v0"}'
        conn.execute(
            "INSERT INTO events (type, logged_at, data) VALUES ('failure', 't', ?)", (event,)
        )
        if version >= 3:
            conn.execute("INSERT INTO vectors VALUES ('m', 'h', 2, ?)", (vector.tobytes(),))
    conn.close()
    for _ in range(2):  # the second time it is already migrated
        with SqliteStore(path) as s:
            assert s.schema_version() == SCHEMA_VERSION == 5
            assert not s.get_builds()
            assert s._conn.execute("SELECT count(*) FROM units").fetchone() == (0,)
            assert s.get_verdict("fp", "v0") is not None
            assert s.get_transform("v0") is not None
            assert s.get_suppression(_suppression().pair_fingerprint) is not None
            assert s.events == [FailureEvent("judge", "E", "m", "v0")]
            assert set(s.get_vectors("m", ["h"])) == ({"h"} if version >= 3 else set())
    with SqliteStore(path) as s:
        s.publish_build(_info("b1", 7), [UNIT])
    with SqliteStore(path) as s:
        assert s.get_builds()[0] == _info("b1", 7)
        s.use_build("b1")
        assert s.get_units([UNIT.id]) == {UNIT.id: UNIT}


def test_schema_5_keeps_the_builds_with_node_counts(tmp_path: Path) -> None:
    """4 to 5: a build with a statement stored without a node count goes, with its units
    (derived, ADR-0009); the others stay, and read as before."""
    path = tmp_path / "store.db"
    _version_1_store(path)
    old = sqlite_store._unit_to_json(UNIT)
    del old["hash_only"]
    uncounted = dict(old, statements=[s[:4] for s in old["statements"]])  # type: ignore[attr-defined]
    nulled = dict(old, statements=[[*s[:4], None] for s in old["statements"]])  # type: ignore[attr-defined]
    with sqlite3.connect(path) as conn:
        for n in range(1, 4):
            sqlite_store._MIGRATIONS[n](conn)
        conn.execute("UPDATE schema_version SET version = 4")
        rows = [("kept", old), ("short", uncounted), ("null", nulled)]
        for seq, (build, unit) in enumerate(rows):
            conn.execute(
                "INSERT INTO builds VALUES (?, ?, 'c', 'v0', 1, 0, NULL)", (seq + 1, build)
            )
            conn.execute("INSERT INTO units VALUES (?, ?, ?)", (build, UNIT.id, json.dumps(unit)))
            conn.execute("INSERT INTO units VALUES (?, ?, ?)", (build, BLOCK.id, "{}"))
    conn.close()
    with SqliteStore(path) as s:
        assert [i.build for i in s.get_builds()] == ["kept"]
        assert s._conn.execute("SELECT DISTINCT build FROM units").fetchall() == [("kept",)]
        s.use_build("kept")
        assert s.get_units([UNIT.id]) == {UNIT.id: UNIT}
        s.add_suppression(Suppression("fp", "fp", None, None, "intentional", "v0"))


def test_a_migration_that_stops_part_way_changes_nothing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = tmp_path / "store.db"
    _version_1_store(path)

    def stops(conn: sqlite3.Connection) -> None:
        sqlite_store._add_builds(conn)
        raise sqlite3.OperationalError("disk full")

    with monkeypatch.context() as m:
        m.setitem(sqlite_store._MIGRATIONS, 3, stops)
        with pytest.raises(AdapterError, match="disk full"):
            SqliteStore(path)
        with sqlite3.connect(path) as conn:
            assert conn.execute("SELECT version FROM schema_version").fetchone() == (1,)
            assert conn.execute("SELECT commit_hash FROM index_info").fetchone() == ("c1",)
        conn.close()
    with SqliteStore(path) as s:
        assert s.schema_version() == SCHEMA_VERSION


def test_a_newer_schema_is_refused(tmp_path: Path) -> None:
    path = tmp_path / "store.db"
    SqliteStore(path).close()
    with sqlite3.connect(path) as conn:
        conn.execute("UPDATE schema_version SET version = ?", (SCHEMA_VERSION + 1,))
    with pytest.raises(AdapterError, match="schema"):
        SqliteStore(path)


def test_a_foreign_database_is_refused(tmp_path: Path) -> None:
    path = tmp_path / "other.db"
    with sqlite3.connect(path) as conn:
        conn.execute("CREATE TABLE t (x)")
    with pytest.raises(AdapterError, match="not a yotadiff store"):
        SqliteStore(path)


def test_bad_records_are_refused() -> None:
    with SqliteStore(":memory:") as s:
        short = Suppression("a", "b", np.ones(3, np.float32), np.ones(2, np.float32), "x", "v0")
        with pytest.raises(AdapterError, match="different lengths"):
            s.add_suppression(short)
        bad = FittedTransform(TransformKind.WHITEN, np.ones(3, np.float32), np.ones((2, 2)))
        with pytest.raises(AdapterError, match="matrix"):
            s.put_transform("v0", bad)


def test_an_unopenable_path_raises_an_adapter_error(tmp_path: Path) -> None:
    (tmp_path / "a-file").write_text("")
    with pytest.raises(AdapterError, match="cannot open"):
        SqliteStore(tmp_path / "a-file" / "store.db")


def test_many_units_are_read_in_batches() -> None:
    units = [
        Unit("a.ts", f"f{i}", Level.FUNCTION, LineRange(i + 1, i + 1), "x") for i in range(1200)
    ]
    with SqliteStore(":memory:") as s:
        s.publish_build(_info("b1"), units)
        s.use_build("b1")
        assert len(s.get_units(u.id for u in units)) == 1200
