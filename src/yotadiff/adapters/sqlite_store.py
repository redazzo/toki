"""The `Store` port over SQLite (stdlib `sqlite3`): the check's durable state (F10, F12, N4).

One database file holds the indexed units, the suppression list, the verdict cache, the
fitted transform per config version and the event log. Records are stored as JSON text;
vectors as raw float32 bytes with their shape. A `schema_version` table records the layout,
so a later version can migrate an older file; a file newer than this code is refused.
"""

import json
import sqlite3
from collections.abc import Callable, Iterable, Mapping
from dataclasses import asdict
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Self

import numpy as np

from yotadiff.model import (
    AdapterError,
    Change,
    FailureEvent,
    FittedTransform,
    IndexInfo,
    Judgement,
    Level,
    LineRange,
    Outcome,
    OutcomeEvent,
    StatementNode,
    Suppression,
    Token,
    TokenKind,
    TransformKind,
    Unit,
    Vector,
)

_NAME = "sqlite"
SCHEMA_VERSION = 2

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


# Steps from version n to n + 1, run in order on an older file.
_MIGRATIONS: dict[int, Callable[[sqlite3.Connection], None]] = {1: _add_window_count}


class SqliteStore:
    """The store in one SQLite file at `path` (`":memory:"` keeps it in memory, for tests).

    A missing parent directory of `path` is created.
    """

    def __init__(self, path: Path | str) -> None:
        self.path = path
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

    def put_units(self, units: Iterable[Unit]) -> None:
        rows = [(u.id, json.dumps(_unit_to_json(u))) for u in units]
        self._write("INSERT OR REPLACE INTO units VALUES (?, ?)", rows)

    def get_units(self, ids: Iterable[str]) -> Mapping[str, Unit]:
        wanted = list(dict.fromkeys(ids))
        found: dict[str, Unit] = {}
        # Bounded batches stay under SQLite's limit on bound parameters.
        for start in range(0, len(wanted), 500):
            batch = wanted[start : start + 500]
            marks = ",".join("?" * len(batch))
            for uid, data in self._read(f"SELECT id, data FROM units WHERE id IN ({marks})", batch):
                found[uid] = _unit_from_json(json.loads(data))
        return {i: found[i] for i in wanted if i in found}

    def add_suppression(self, entry: Suppression) -> None:
        new, match = _vector_bytes(entry.new_vector), _vector_bytes(entry.match_vector)
        if len(entry.new_vector) != len(entry.match_vector):
            raise AdapterError(_NAME, "suppression vectors of different lengths")
        row = (
            entry.pair_fingerprint,
            entry.new_fingerprint,
            entry.match_fingerprint,
            new,
            match,
            len(entry.new_vector),
            entry.reason,
            entry.config_version,
        )
        self._write("INSERT OR REPLACE INTO suppressions VALUES (?, ?, ?, ?, ?, ?, ?, ?)", [row])

    def get_suppression(self, pair_fingerprint: str) -> Suppression | None:
        rows = self._read(
            "SELECT new_fingerprint, match_fingerprint, new_vector, match_vector, dim, reason,"
            " config_version FROM suppressions WHERE pair_fingerprint = ?",
            [pair_fingerprint],
        )
        if not rows:
            return None
        new_fp, match_fp, new, match, dim, reason, version = rows[0]
        return Suppression(
            new_fingerprint=new_fp,
            match_fingerprint=match_fp,
            new_vector=_vector_from(new, (dim,)),
            match_vector=_vector_from(match, (dim,)),
            reason=reason,
            config_version=version,
        )

    def put_verdict(self, pair_fingerprint: str, config_version: str, judgement: Judgement) -> None:
        row = (pair_fingerprint, config_version, json.dumps(judgement.to_dict()))
        self._write("INSERT OR REPLACE INTO verdicts VALUES (?, ?, ?)", [row])

    def get_verdict(self, pair_fingerprint: str, config_version: str) -> Judgement | None:
        rows = self._read(
            "SELECT judgement FROM verdicts WHERE pair_fingerprint = ? AND config_version = ?",
            [pair_fingerprint, config_version],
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
        self._write("INSERT OR REPLACE INTO transforms VALUES (?, ?, ?, ?, ?, ?)", [row])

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

    def put_index_info(self, info: IndexInfo) -> None:
        row = (info.commit, info.config_version, info.functions, info.blocks, info.windows)
        self._write("INSERT OR REPLACE INTO index_info VALUES (1, ?, ?, ?, ?, ?)", [row])

    def clear_index_info(self) -> None:
        self._write("DELETE FROM index_info", [()])

    def get_index_info(self) -> IndexInfo | None:
        rows = self._read(
            "SELECT commit_hash, config_version, functions, blocks, windows FROM index_info", []
        )
        return IndexInfo(*rows[0]) if rows else None

    def log_event(self, event: OutcomeEvent | FailureEvent) -> None:
        kind = "outcome" if isinstance(event, OutcomeEvent) else "failure"
        data = asdict(event)
        logged_at = datetime.now(UTC).isoformat()
        self._write(
            "INSERT INTO events (type, logged_at, data) VALUES (?, ?, ?)",
            [(kind, logged_at, json.dumps(data))],
        )

    # --- Beyond the port ---------------------------------------------------------------

    @property
    def events(self) -> list[OutcomeEvent | FailureEvent]:
        """Every logged event, oldest first."""
        out: list[OutcomeEvent | FailureEvent] = []
        for kind, data in self._read("SELECT type, data FROM events ORDER BY seq", []):
            d = json.loads(data)
            if kind == "outcome":
                out.append(OutcomeEvent(**{**d, "outcome": Outcome(d["outcome"])}))
            else:
                out.append(FailureEvent(**d))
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

    def _write(self, sql: str, rows: list[tuple[Any, ...]]) -> None:
        try:
            with self._conn:
                self._conn.executemany(sql, rows)
        except sqlite3.Error as e:
            raise AdapterError(_NAME, str(e)) from e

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
        "statements": [[s.kind, s.lines.to_list(), s.start, s.end] for s in u.statements],
        "exported": u.exported,
        "parent": u.parent,
        "change": None if u.change is None else u.change.value,
        "changed_lines": [r.to_list() for r in u.changed_lines],
        "normalised": u.normalised,
        "fingerprint": u.fingerprint,
    }


def _unit_from_json(d: dict[str, Any]) -> Unit:
    return Unit(
        file=d["file"],
        symbol=d["symbol"],
        level=Level(d["level"]),
        lines=_range(d["lines"]),
        code=d["code"],
        tokens=tuple(Token(t[0], TokenKind(t[1]), t[2], t[3], t[4]) for t in d["tokens"]),
        statements=tuple(StatementNode(s[0], _range(s[1]), s[2], s[3]) for s in d["statements"]),
        exported=d["exported"],
        parent=d["parent"],
        change=None if d["change"] is None else Change(d["change"]),
        changed_lines=tuple(_range(r) for r in d["changed_lines"]),
        normalised=d["normalised"],
        fingerprint=d["fingerprint"],
    )
