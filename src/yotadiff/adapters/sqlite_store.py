"""The `Store` port over SQLite (stdlib `sqlite3`): the check's durable state (F10, F12, N4).

One database file holds the index builds (with their statement runs' hashes), the
suppression list, the verdict cache, the vector cache, the fitted transform per config version
and the event log. Records are stored as JSON text; vectors as raw float32 bytes with their
shape. A `schema_version` table records the layout, so a later version can migrate an older
file; a file newer than this code is refused.
"""

import json
import sqlite3
from collections.abc import Callable, Collection, Iterable, Mapping, Sequence
from dataclasses import asdict
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Self

import numpy as np

from yotadiff.model import (
    AdapterError,
    Change,
    Event,
    FailureEvent,
    FittedTransform,
    IndexInfo,
    Judgement,
    Level,
    LineRange,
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
    Vector,
)

_NAME = "sqlite"
# The `type` column of each kind of event.
_EVENT_KINDS: dict[type[Event], str] = {
    OutcomeEvent: "outcome",
    ModuleMapEvent: "module_map",
    FailureEvent: "failure",
}
_EVENT_CLASSES = {kind: cls for cls, kind in _EVENT_KINDS.items()}
SCHEMA_VERSION = 5

# Version 1's layout, never edited: a new file gets it, then the migrations an old file gets.
_SCHEMA_V1 = """
CREATE TABLE units (id TEXT PRIMARY KEY, data TEXT NOT NULL);
CREATE TABLE suppressions (
    pair_fingerprint TEXT PRIMARY KEY,
    new_fingerprint TEXT NOT NULL,
    match_fingerprint TEXT NOT NULL,
    new_vector BLOB NOT NULL,
    match_vector BLOB NOT NULL,
    dim INTEGER NOT NULL,
    reason TEXT NOT NULL,
    config_version TEXT NOT NULL
);
CREATE TABLE verdicts (
    pair_fingerprint TEXT NOT NULL,
    config_version TEXT NOT NULL,
    judgement TEXT NOT NULL,
    PRIMARY KEY (pair_fingerprint, config_version)
);
CREATE TABLE transforms (
    config_version TEXT PRIMARY KEY,
    kind TEXT NOT NULL,
    mean BLOB NOT NULL,
    dim INTEGER NOT NULL,
    matrix BLOB,
    out_dim INTEGER
);
CREATE TABLE index_info (
    id INTEGER PRIMARY KEY CHECK (id = 1),
    commit_hash TEXT NOT NULL,
    config_version TEXT NOT NULL,
    functions INTEGER NOT NULL,
    blocks INTEGER NOT NULL
);
CREATE TABLE events (
    seq INTEGER PRIMARY KEY AUTOINCREMENT,
    type TEXT NOT NULL,
    logged_at TEXT NOT NULL,
    data TEXT NOT NULL
);
"""


def _add_window_count(conn: sqlite3.Connection) -> None:
    conn.execute("ALTER TABLE index_info ADD COLUMN windows INTEGER")


def _add_vector_cache(conn: sqlite3.Connection) -> None:
    conn.execute(
        "CREATE TABLE vectors (identity TEXT NOT NULL, text_hash TEXT NOT NULL,"
        " dim INTEGER NOT NULL, vector BLOB NOT NULL, PRIMARY KEY (identity, text_hash))"
    )


def _add_builds(conn: sqlite3.Connection) -> None:
    """Units and index records per build. The old ones go: they are derived (ADR-0009)."""
    conn.execute("DROP TABLE units")
    conn.execute("DROP TABLE index_info")
    conn.execute(
        "CREATE TABLE builds (seq INTEGER PRIMARY KEY AUTOINCREMENT, build TEXT NOT NULL UNIQUE,"
        " commit_hash TEXT NOT NULL, config_version TEXT NOT NULL, functions INTEGER NOT NULL,"
        " blocks INTEGER NOT NULL, windows INTEGER)"
    )
    conn.execute(
        "CREATE TABLE units (build TEXT NOT NULL, id TEXT NOT NULL, data TEXT NOT NULL,"
        " PRIMARY KEY (build, id))"
    )


# A statement stored without a node count: before the parser counted them (or a bad row).
_UNCOUNTED = (
    "SELECT DISTINCT u.build FROM units AS u, json_each(u.data, '$.statements') AS s"
    " WHERE json_array_length(s.value) < 5 OR json_type(s.value, '$[4]') IS NOT 'integer'"
)


def _add_hashes(conn: sqlite3.Connection) -> None:
    """Statement-run hashes per build, and suppression entries for proven pairs: location
    ids, no vectors (ADR-0017).

    Node counts become required: a build with a statement stored without one is removed
    with its units, as derived data (ADR-0009). Its index files go at the next prune.
    """
    conn.execute(f"DELETE FROM builds WHERE build IN ({_UNCOUNTED})")
    conn.execute("DELETE FROM units WHERE build NOT IN (SELECT build FROM builds)")
    conn.execute(
        "CREATE TABLE hashes (build TEXT NOT NULL, unit TEXT NOT NULL,"
        " start_line INTEGER NOT NULL, end_line INTEGER NOT NULL, nodes INTEGER NOT NULL,"
        " fingerprint TEXT NOT NULL, raw TEXT NOT NULL,"
        " PRIMARY KEY (build, unit, start_line, end_line, fingerprint)) WITHOUT ROWID"
    )
    conn.execute("CREATE INDEX hashes_by_fingerprint ON hashes (build, fingerprint)")
    # SQLite cannot drop a NOT NULL constraint: the table is copied into a new one.
    # A proven pair's entry has location ids and no vectors.
    conn.execute(
        "CREATE TABLE suppressions_v5 (pair_fingerprint TEXT PRIMARY KEY,"
        " new_fingerprint TEXT NOT NULL, match_fingerprint TEXT NOT NULL, new_vector BLOB,"
        " match_vector BLOB, dim INTEGER, reason TEXT NOT NULL, config_version TEXT NOT NULL,"
        " new_location TEXT, match_location TEXT)"
    )
    conn.execute(
        "INSERT INTO suppressions_v5 (pair_fingerprint, new_fingerprint, match_fingerprint,"
        " new_vector, match_vector, dim, reason, config_version) SELECT * FROM suppressions"
    )
    conn.execute("DROP TABLE suppressions")
    conn.execute("ALTER TABLE suppressions_v5 RENAME TO suppressions")


# Steps from version n to n + 1, run in order on an older file.
_MIGRATIONS: dict[int, Callable[[sqlite3.Connection], None]] = {
    1: _add_window_count,
    2: _add_vector_cache,
    3: _add_builds,
    4: _add_hashes,
}


class SqliteStore:
    """The store in one SQLite file at `path` (`":memory:"` keeps it in memory, for tests).

    A missing parent directory of `path` is created.
    """

    def __init__(self, path: Path | str) -> None:
        self.path = path
        self._build: str | None = None  # the one `use_build` chose
        try:
            if str(path) != ":memory:":
                Path(path).parent.mkdir(parents=True, exist_ok=True)
            self._conn = sqlite3.connect(str(path))
            if str(path) != ":memory:":
                self._conn.execute("PRAGMA journal_mode=WAL")
            self._conn.execute("PRAGMA synchronous=NORMAL")
            self._open()
        except (sqlite3.Error, OSError) as e:
            raise AdapterError(_NAME, f"cannot open {path}: {e}") from e

    def close(self) -> None:
        self._conn.close()

    def __enter__(self) -> Self:
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()

    # --- Store port --------------------------------------------------------------------

    def publish_build(self, info: IndexInfo, units: Iterable[Unit]) -> None:
        kept = list(units)
        uncounted = next((u for u in kept if any(s.nodes is None for s in u.statements)), None)
        if uncounted is not None:
            raise AdapterError(_NAME, f"{uncounted.id}: a statement has no node count")
        rows = [(info.build, u.id, json.dumps(_unit_to_json(u))) for u in kept]
        hashes = [
            (info.build, u.id, r.lines.start, r.lines.end, r.nodes, r.fingerprint, r.raw)
            for u in kept
            for r in u.runs
        ]
        record = (info.build, info.commit, info.config_version)
        counts = (info.functions, info.blocks)
        try:
            with self._conn:  # one transaction: a reader sees the build whole, or not at all
                self._conn.executemany("INSERT INTO units VALUES (?, ?, ?)", rows)
                self._conn.executemany("INSERT INTO hashes VALUES (?, ?, ?, ?, ?, ?, ?)", hashes)
                # The `windows` column stays NULL: kept so no migration is needed (ADR-0016).
                self._conn.execute(
                    "INSERT INTO builds (build, commit_hash, config_version, functions, blocks)"
                    " VALUES (?, ?, ?, ?, ?)",
                    (*record, *counts),
                )
        except sqlite3.Error as e:
            raise AdapterError(_NAME, f"cannot publish build {info.build}: {e}") from e

    def get_builds(self) -> Sequence[IndexInfo]:
        rows = self._read(
            "SELECT commit_hash, config_version, functions, blocks, build FROM builds"
            " ORDER BY seq DESC",
            [],
        )
        return [IndexInfo(*record, build=build) for *record, build in rows]

    def remove_builds(self, builds: Collection[str]) -> None:
        if not builds:
            return
        rows = [(b,) for b in builds]
        try:
            # NORMAL would let a power loss bring a record back after its files are deleted.
            self._conn.execute("PRAGMA synchronous=FULL")
            try:
                with self._conn:
                    self._conn.executemany("DELETE FROM units WHERE build = ?", rows)
                    self._conn.executemany("DELETE FROM hashes WHERE build = ?", rows)
                    self._conn.executemany("DELETE FROM builds WHERE build = ?", rows)
            finally:
                self._conn.execute("PRAGMA synchronous=NORMAL")
        except sqlite3.Error as e:
            raise AdapterError(_NAME, f"cannot remove old builds: {e}") from e

    def use_build(self, build: str) -> None:
        self._build = build

    def get_units(self, ids: Iterable[str]) -> Mapping[str, Unit]:
        wanted = list(dict.fromkeys(ids))
        build = self._chosen_build()
        rows = self._read_in(
            "SELECT id, data FROM units WHERE build = ? AND id IN ({})", [build], wanted
        )
        self._check_build(build)
        found = {uid: _unit_from_json(json.loads(data)) for uid, data in rows}
        return {i: found[i] for i in wanted if i in found}

    def runs_by_fingerprint(
        self, fingerprints: Iterable[str]
    ) -> Mapping[str, Sequence[tuple[str, StatementRun]]]:
        build = self._chosen_build()
        found: dict[str, list[tuple[str, StatementRun]]] = {}
        for uid, run in self._runs(build, list(dict.fromkeys(fingerprints))):
            found.setdefault(run.fingerprint, []).append((uid, run))
        self._check_build(build)
        return found

    def add_suppression(self, entry: Suppression) -> None:
        new, match, dim = None, None, None
        if entry.new_vector is not None and entry.match_vector is not None:
            if len(entry.new_vector) != len(entry.match_vector):
                raise AdapterError(_NAME, "suppression vectors of different lengths")
            new, match = _vector_bytes(entry.new_vector), _vector_bytes(entry.match_vector)
            dim = len(entry.new_vector)
        row = (
            entry.pair_fingerprint,
            entry.new_fingerprint,
            entry.match_fingerprint,
            new,
            match,
            dim,
            entry.reason,
            entry.config_version,
            entry.new_location,
            entry.match_location,
        )
        self._write(
            "INSERT OR REPLACE INTO suppressions VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)", [row]
        )

    def get_suppression(self, pair_fingerprint: str) -> Suppression | None:
        rows = self._read(
            "SELECT new_fingerprint, match_fingerprint, new_vector, match_vector, dim, reason,"
            " config_version, new_location, match_location FROM suppressions"
            " WHERE pair_fingerprint = ?",
            [pair_fingerprint],
        )
        if not rows:
            return None
        new_fp, match_fp, new, match, dim, reason, version, new_loc, match_loc = rows[0]
        return Suppression(
            new_fingerprint=new_fp,
            match_fingerprint=match_fp,
            new_vector=None if new is None else _vector_from(new, (dim,)),
            match_vector=None if match is None else _vector_from(match, (dim,)),
            reason=reason,
            config_version=version,
            new_location=new_loc,
            match_location=match_loc,
        )

    def put_verdict(self, verdict_key: str, cache_version: str, judgement: Judgement) -> None:
        row = (verdict_key, cache_version, json.dumps(judgement.to_dict()))
        self._write("INSERT OR REPLACE INTO verdicts VALUES (?, ?, ?)", [row])

    def get_verdict(self, verdict_key: str, cache_version: str) -> Judgement | None:
        rows = self._read(
            "SELECT judgement FROM verdicts WHERE pair_fingerprint = ? AND config_version = ?",
            [verdict_key, cache_version],
        )
        return Judgement.from_dict(json.loads(rows[0][0])) if rows else None

    def put_transform(self, config_version: str, transform: FittedTransform) -> None:
        mean = transform.mean
        matrix = transform.matrix
        if matrix is not None and matrix.shape[0] != len(mean):
            raise AdapterError(_NAME, f"transform matrix {matrix.shape} for a mean of {len(mean)}")
        row = (
            config_version,
            transform.kind.value,
            _vector_bytes(mean),
            len(mean),
            None if matrix is None else _vector_bytes(matrix),
            None if matrix is None else matrix.shape[1],
        )
        self._write("INSERT OR IGNORE INTO transforms VALUES (?, ?, ?, ?, ?, ?)", [row])

    def get_transform(self, config_version: str) -> FittedTransform | None:
        rows = self._read(
            "SELECT kind, mean, dim, matrix, out_dim FROM transforms WHERE config_version = ?",
            [config_version],
        )
        if not rows:
            return None
        kind, mean, dim, matrix, out_dim = rows[0]
        return FittedTransform(
            kind=TransformKind(kind),
            mean=_vector_from(mean, (dim,)),
            matrix=None if matrix is None else _vector_from(matrix, (dim, out_dim)),
        )

    def put_vectors(self, identity: str, vectors: Mapping[str, Vector]) -> None:
        rows = [(identity, h, len(v), _vector_bytes(v)) for h, v in vectors.items()]
        self._write("INSERT OR REPLACE INTO vectors VALUES (?, ?, ?, ?)", rows)

    def get_vectors(self, identity: str, hashes: Iterable[str]) -> Mapping[str, Vector]:
        rows = self._read_in(
            "SELECT text_hash, dim, vector FROM vectors WHERE identity = ? AND text_hash IN ({})",
            [identity],
            list(dict.fromkeys(hashes)),
        )
        return {h: _vector_from(data, (dim,)) for h, dim, data in rows}

    def log_event(self, event: Event) -> None:
        kind = _EVENT_KINDS[type(event)]
        data = asdict(event)
        logged_at = datetime.now(UTC).isoformat()
        self._write(
            "INSERT INTO events (type, logged_at, data) VALUES (?, ?, ?)",
            [(kind, logged_at, json.dumps(data))],
        )

    # --- Beyond the port ---------------------------------------------------------------

    @property
    def events(self) -> list[Event]:
        """Every logged event, oldest first."""
        out: list[Event] = []
        for kind, data in self._read("SELECT type, data FROM events ORDER BY seq", []):
            d = json.loads(data)
            cls = _EVENT_CLASSES.get(kind, FailureEvent)
            if cls is OutcomeEvent:
                d["outcome"] = Outcome(d["outcome"])
            out.append(cls(**d))
        return out

    def schema_version(self) -> int:
        return int(self._read("SELECT version FROM schema_version", [])[0][0])

    # --- Internals ---------------------------------------------------------------------

    def _open(self) -> None:
        query = "SELECT name FROM sqlite_master WHERE type = 'table'"
        tables = {r[0] for r in self._conn.execute(query)}
        if "schema_version" not in tables:
            if tables:
                raise AdapterError(_NAME, f"{self.path} is not a yotadiff store")
            self._conn.executescript(
                "BEGIN;"
                + _SCHEMA_V1
                + "CREATE TABLE schema_version (version INTEGER NOT NULL);"
                + "INSERT INTO schema_version VALUES (1);"
                + "COMMIT;"
            )
        version = self.schema_version()
        if version > SCHEMA_VERSION:
            raise AdapterError(
                _NAME, f"{self.path} has schema {version}; this code knows {SCHEMA_VERSION}"
            )
        if version == SCHEMA_VERSION:
            return
        with self._conn:
            # sqlite3 opens no transaction for DDL: without this a stop part-way would leave
            # a migrated table under the old version. Read again: another process may have won.
            self._conn.execute("BEGIN IMMEDIATE")
            for step in range(self.schema_version(), SCHEMA_VERSION):
                _MIGRATIONS[step](self._conn)
                self._conn.execute("UPDATE schema_version SET version = ?", (step + 1,))

    def _chosen_build(self) -> str:
        if self._build is None:
            raise AdapterError(_NAME, "no index build chosen: call use_build first")
        return self._build

    def _check_build(self, build: str) -> None:
        """Called after reading: a build is removed whole, so one still there now was whole
        in every read before."""
        if not self._read("SELECT 1 FROM builds WHERE build = ?", [build]):
            raise AdapterError(_NAME, f"index build {build} is not in the store (pruned?)")

    def _runs(self, build: str, fingerprints: list[str]) -> list[tuple[str, StatementRun]]:
        """The build's hash rows whose fingerprint is among `fingerprints`, ordered by unit id
        (SQLite's binary collation orders as Python's `str` does), then lines. One
        fingerprint's rows are all in one batch of `_read_in`, so they come in that order."""
        rows = self._read_in(
            "SELECT unit, start_line, end_line, nodes, fingerprint, raw FROM hashes"
            " WHERE build = ? AND fingerprint IN ({}) ORDER BY unit, start_line, end_line",
            [build],
            fingerprints,
        )
        return [(uid, StatementRun(LineRange(a, b), n, fp, raw)) for uid, a, b, n, fp, raw in rows]

    def _write(self, sql: str, rows: list[tuple[Any, ...]]) -> None:
        try:
            with self._conn:
                self._conn.executemany(sql, rows)
        except sqlite3.Error as e:
            raise AdapterError(_NAME, str(e)) from e

    def _read_in(self, sql: str, params: list[str], keys: list[str]) -> list[tuple[Any, ...]]:
        """`sql` over `keys`, whose placeholders go in its `{}`, after `params`, in batches:
        they stay under SQLite's limit on bound parameters."""
        rows: list[tuple[Any, ...]] = []
        for start in range(0, len(keys), 500):
            batch = keys[start : start + 500]
            rows += self._read(sql.format(",".join("?" * len(batch))), [*params, *batch])
        return rows

    def _read(self, sql: str, params: list[str]) -> list[tuple[Any, ...]]:
        try:
            return self._conn.execute(sql, params).fetchall()
        except sqlite3.Error as e:
            raise AdapterError(_NAME, str(e)) from e


def _vector_bytes(v: Vector) -> bytes:
    return np.ascontiguousarray(v, dtype=np.float32).tobytes()


def _vector_from(data: bytes, shape: tuple[int, ...]) -> Vector:
    return np.frombuffer(data, dtype=np.float32).reshape(shape).copy()


def _range(r: list[int]) -> LineRange:
    return LineRange(r[0], r[1])


def _unit_to_json(u: Unit) -> dict[str, object]:
    return {
        "file": u.file,
        "symbol": u.symbol,
        "level": u.level.value,
        "lines": u.lines.to_list(),
        "code": u.code,
        "tokens": [[t.text, t.kind.value, t.start, t.end, t.literal_type] for t in u.tokens],
        "statements": [[s.kind, s.lines.to_list(), s.start, s.end, s.nodes] for s in u.statements],
        "exported": u.exported,
        "parent": u.parent,
        "change": None if u.change is None else u.change.value,
        "changed_lines": [r.to_list() for r in u.changed_lines],
        "normalised": u.normalised,
        "fingerprint": u.fingerprint,
        "hash_only": u.hash_only,  # its runs go in the hashes table
    }


def _unit_from_json(d: dict[str, Any]) -> Unit:
    """A stored unit, without its runs: those are read by fingerprint (`runs_by_fingerprint`)."""
    return Unit(
        file=d["file"],
        symbol=d["symbol"],
        level=Level(d["level"]),
        lines=_range(d["lines"]),
        code=d["code"],
        tokens=tuple(Token(t[0], TokenKind(t[1]), t[2], t[3], t[4]) for t in d["tokens"]),
        statements=tuple(StatementNode(s[0], _range(s[1]), *s[2:5]) for s in d["statements"]),
        exported=d["exported"],
        parent=d["parent"],
        change=None if d["change"] is None else Change(d["change"]),
        changed_lines=tuple(_range(r) for r in d["changed_lines"]),
        normalised=d["normalised"],
        fingerprint=d["fingerprint"],
        hash_only=d.get("hash_only", False),  # absent from rows written at schema 4
    )
