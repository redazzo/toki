"""The `Store` port over SQLite (stdlib `sqlite3`): the check's durable state (F10, F12, N4).

One database file holds the index builds (with their statement runs' hashes), the
suppression list, the vector cache, the fitted transform per build key and the event log.
The `verdicts` table, the judge's verdict cache, is kept unused until the next schema change
(ADR-0040): no command reads or writes it. Records are stored as JSON text; vectors as raw
float32 bytes with their shape. A `schema_version` table records the layout; a file of any
other layout, older or newer, is refused with what deleting it loses (ADR-0040).

Several commands may use one store at once (ADR-0040, decision 10): WAL lets readers go on
beside a writer, every write transaction begins with its write, and a writer waits up to
`_BUSY_S` for another's to end.
"""

import json
import shlex
import sqlite3
import time
from collections.abc import Collection, Iterable, Mapping, Sequence
from dataclasses import asdict
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Self

import numpy as np

from toki.model import (
    CHECK_ACCESS,
    CHECK_DISK,
    FREE_SPACE,
    AdapterError,
    BuildKey,
    Change,
    Event,
    FailureEvent,
    FittedTransform,
    IndexInfo,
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
    os_words,
)

_NAME = "sqlite"
# How long a write waits for another connection's write to end: a build publishes all its
# units in one transaction, which a check beside it must outwait.
_BUSY_S = 30.0
# The `type` column of each kind of event.
_EVENT_KINDS: dict[type[Event], str] = {
    OutcomeEvent: "outcome",
    ModuleMapEvent: "module_map",
    FailureEvent: "failure",
}
_EVENT_CLASSES = {kind: cls for cls, kind in _EVENT_KINDS.items()}
SCHEMA_VERSION = 7

# The one layout. A change to it bumps `SCHEMA_VERSION`; a store of any other version is
# refused, never upgraded (ADR-0040, decision 12). `IF NOT EXISTS`, and the version row only
# into an empty table: a second process making the same new file at once changes nothing.
_SCHEMA = f"""
CREATE TABLE IF NOT EXISTS builds (
    seq INTEGER PRIMARY KEY AUTOINCREMENT,
    build TEXT NOT NULL UNIQUE,
    commit_hash TEXT NOT NULL,
    config_version TEXT NOT NULL,
    embedder TEXT NOT NULL,
    index_format INTEGER NOT NULL,
    functions INTEGER NOT NULL,
    blocks INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS units (
    build TEXT NOT NULL,
    id TEXT NOT NULL,
    data TEXT NOT NULL,
    PRIMARY KEY (build, id)
);
CREATE TABLE IF NOT EXISTS hashes (
    build TEXT NOT NULL,
    unit TEXT NOT NULL,
    start_line INTEGER NOT NULL,
    end_line INTEGER NOT NULL,
    nodes INTEGER NOT NULL,
    fingerprint TEXT NOT NULL,
    raw TEXT NOT NULL,
    PRIMARY KEY (build, unit, start_line, end_line, fingerprint)
) WITHOUT ROWID;
CREATE INDEX IF NOT EXISTS hashes_by_fingerprint ON hashes (build, fingerprint);
CREATE TABLE IF NOT EXISTS suppressions (
    pair_fingerprint TEXT PRIMARY KEY,
    new_fingerprint TEXT NOT NULL,
    match_fingerprint TEXT NOT NULL,
    new_vector BLOB,
    match_vector BLOB,
    dim INTEGER,
    reason TEXT NOT NULL,
    config_version TEXT NOT NULL,
    new_location TEXT,
    match_location TEXT
);
-- The judge's verdict cache: unused since ADR-0027, kept so the schema stays the same.
CREATE TABLE IF NOT EXISTS verdicts (
    pair_fingerprint TEXT NOT NULL,
    config_version TEXT NOT NULL,
    judgement TEXT NOT NULL,
    PRIMARY KEY (pair_fingerprint, config_version)
);
CREATE TABLE IF NOT EXISTS transforms (
    config_version TEXT NOT NULL,
    embedder TEXT NOT NULL,
    index_format INTEGER NOT NULL,
    kind TEXT NOT NULL,
    mean BLOB NOT NULL,
    dim INTEGER NOT NULL,
    matrix BLOB,
    out_dim INTEGER,
    PRIMARY KEY (config_version, embedder, index_format)
);
CREATE TABLE IF NOT EXISTS vectors (
    identity TEXT NOT NULL,
    text_hash TEXT NOT NULL,
    dim INTEGER NOT NULL,
    vector BLOB NOT NULL,
    PRIMARY KEY (identity, text_hash)
);
CREATE TABLE IF NOT EXISTS events (
    seq INTEGER PRIMARY KEY AUTOINCREMENT,
    type TEXT NOT NULL,
    logged_at TEXT NOT NULL,
    data TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS schema_version (version INTEGER NOT NULL);
INSERT INTO schema_version SELECT {SCHEMA_VERSION}
    WHERE NOT EXISTS (SELECT 1 FROM schema_version);
"""


class SqliteStore:
    """The store in one SQLite file at `path` (`":memory:"` keeps it in memory, for tests).

    A missing parent directory of `path` is created. With `read_only`, an existing file is
    opened for reading and nothing in it is written, for `toki status`: a missing file then
    fails to open, and an empty one is not a toki store. SQLite may still leave its `-wal`
    and `-shm` files beside a store in WAL mode, as any reader does.
    """

    def __init__(self, path: Path | str, *, read_only: bool = False) -> None:
        self.path = path
        self._build: str | None = None  # the one `use_build` chose
        try:
            if read_only:
                uri = f"{Path(path).resolve().as_uri()}?mode=ro"
                self._conn = sqlite3.connect(uri, uri=True, timeout=_BUSY_S)
                self._open(create=False)
                return
            if str(path) != ":memory:":
                Path(path).parent.mkdir(parents=True, exist_ok=True)
            self._conn = sqlite3.connect(str(path), timeout=_BUSY_S)
            if str(path) != ":memory:":
                self._wal()
            self._conn.execute("PRAGMA synchronous=NORMAL")
            self._open()
        except sqlite3.Error as e:
            raise AdapterError(_NAME, _said(path, e)) from e
        except OSError as e:
            fix = (
                "check that it can be read, or name another home with --home"
                if read_only
                else "check that its folder can be written, or name another home with --home"
            )
            raise AdapterError(_NAME, f"cannot open {path}: {os_words(e)}; {fix}") from e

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
        record = (info.build, info.commit, *_key_row(info.key))
        counts = (info.functions, info.blocks)
        try:
            with self._conn:  # one transaction: a reader sees the build whole, or not at all
                self._conn.executemany("INSERT INTO units VALUES (?, ?, ?)", rows)
                self._conn.executemany("INSERT INTO hashes VALUES (?, ?, ?, ?, ?, ?, ?)", hashes)
                self._conn.execute(
                    "INSERT INTO builds (build, commit_hash, config_version, embedder,"
                    " index_format, functions, blocks) VALUES (?, ?, ?, ?, ?, ?, ?)",
                    (*record, *counts),
                )
        except sqlite3.Error as e:
            raise AdapterError(
                _NAME, f"cannot record the new index (index {info.build}): {_said(self.path, e)}"
            ) from e

    def get_builds(self) -> Sequence[IndexInfo]:
        rows = self._read(
            "SELECT commit_hash, config_version, embedder, index_format, functions, blocks,"
            " build FROM builds ORDER BY seq DESC",
            [],
        )
        return [
            IndexInfo(commit, BuildKey(version, embedder, fmt), functions, blocks, build=build)
            for commit, version, embedder, fmt, functions, blocks, build in rows
        ]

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
        except sqlite3.Error as e:  # shown only as why old indexes were not deleted
            raise AdapterError(_NAME, f"cannot delete their records from {self.path}: {e}") from e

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

    def put_transform(self, key: BuildKey, transform: FittedTransform) -> None:
        mean = transform.mean
        matrix = transform.matrix
        if matrix is not None and matrix.shape[0] != len(mean):
            raise AdapterError(_NAME, f"transform matrix {matrix.shape} for a mean of {len(mean)}")
        row = (
            *_key_row(key),
            transform.kind.value,
            _vector_bytes(mean),
            len(mean),
            None if matrix is None else _vector_bytes(matrix),
            None if matrix is None else matrix.shape[1],
        )
        self._write("INSERT OR IGNORE INTO transforms VALUES (?, ?, ?, ?, ?, ?, ?, ?)", [row])

    def get_transform(self, key: BuildKey) -> FittedTransform | None:
        rows = self._read(
            "SELECT kind, mean, dim, matrix, out_dim FROM transforms"
            " WHERE config_version = ? AND embedder = ? AND index_format = ?",
            _key_row(key),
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
                # Written before ADR-0027 in a store of this schema: fields the event no
                # longer has.
                d.pop("scope_fallback", None)
                d.pop("dependency", None)
            out.append(cls(**d))
        return out

    def schema_version(self) -> int:
        return int(self._read("SELECT version FROM schema_version", [])[0][0])

    # --- Internals ---------------------------------------------------------------------

    def _open(self, create: bool = True) -> None:
        query = "SELECT name FROM sqlite_master WHERE type = 'table'"
        tables = {r[0] for r in self._conn.execute(query)}
        if not tables and create:
            self._conn.executescript("BEGIN IMMEDIATE;" + _SCHEMA + "COMMIT;")
        elif "schema_version" not in tables:
            raise AdapterError(
                _NAME,
                f"{self.path} is not a toki store: move it away, or name another home with --home",
            )
        version = self.schema_version()
        if version != SCHEMA_VERSION:
            raise AdapterError(_NAME, _refusal(self.path, version))

    def _wal(self) -> None:
        """Turn on WAL. The mode is stored in the file, so only a new store needs it set.
        SQLite does not wait on a busy store for setting it, so two first opens of one new
        store would fail; setting it is tried again for as long as a write would wait."""
        (mode,) = self._conn.execute("PRAGMA journal_mode").fetchone()
        if mode.lower() == "wal":
            return
        deadline = time.monotonic() + _BUSY_S
        while True:
            try:
                self._conn.execute("PRAGMA journal_mode=WAL")
                return
            except sqlite3.OperationalError as e:
                if "locked" not in str(e) or time.monotonic() >= deadline:
                    raise
                time.sleep(0.05)

    def _chosen_build(self) -> str:
        if self._build is None:
            raise AdapterError(_NAME, "no index build chosen: call use_build first")
        return self._build

    def _check_build(self, build: str) -> None:
        """Called after reading: a build is removed whole, so one still there now was whole
        in every read before."""
        if not self._read("SELECT 1 FROM builds WHERE build = ?", [build]):
            raise AdapterError(
                _NAME,
                f"the index it was reading (index {build}) was deleted meanwhile by another toki"
                " run, which made a newer one; run it again",
            )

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
            raise AdapterError(_NAME, _said(self.path, e)) from e

    def _read_in(self, sql: str, params: list[str], keys: list[str]) -> list[tuple[Any, ...]]:
        """`sql` over `keys`, whose placeholders go in its `{}`, after `params`, in batches:
        they stay under SQLite's limit on bound parameters."""
        rows: list[tuple[Any, ...]] = []
        for start in range(0, len(keys), 500):
            batch = keys[start : start + 500]
            rows += self._read(sql.format(",".join("?" * len(batch))), [*params, *batch])
        return rows

    def _read(self, sql: str, params: Sequence[object]) -> list[tuple[Any, ...]]:
        try:
            return self._conn.execute(sql, params).fetchall()
        except sqlite3.Error as e:
            raise AdapterError(_NAME, _said(self.path, e)) from e


# The step for a store SQLite cannot use, by the primary result code of its error, and the
# step for any other code.
_SQLITE_STEPS = {
    sqlite3.SQLITE_BUSY: "another program holds it: run again once that ends",
    sqlite3.SQLITE_LOCKED: "another program holds it: run again once that ends",
    sqlite3.SQLITE_FULL: FREE_SPACE,
    sqlite3.SQLITE_IOERR: CHECK_DISK,
    sqlite3.SQLITE_READONLY: "check that you can write it, or name another home with --home",
    sqlite3.SQLITE_PERM: "check that you can write it, or name another home with --home",
    sqlite3.SQLITE_CANTOPEN: (
        "check that you can read and write it, or name another home with --home"
    ),
    sqlite3.SQLITE_CORRUPT: "it is damaged: move it away, or name another home with --home",
    sqlite3.SQLITE_NOTADB: "it is damaged: move it away, or name another home with --home",
}
_SQLITE_STEP = CHECK_ACCESS


def _said(path: Path | str, error: sqlite3.Error) -> str:
    """What SQLite said of the store at `path`, with the file and the step for its kind."""
    code = getattr(error, "sqlite_errorcode", None)
    step = _SQLITE_STEPS.get(-1 if code is None else code & 0xFF, _SQLITE_STEP)
    return f"toki's store {path} cannot be used ({error}): {step}"


def _refusal(path: Path | str, version: int) -> str:
    """Why a store of schema `version` is not opened, what deleting it loses, and how
    (ADR-0040, decision 12)."""
    return (
        f"{path} is a toki store of format version {version}, and this toki reads only format"
        f" version {SCHEMA_VERSION}. Deleting it loses what it saved, the code it embedded and the"
        " records of its indexes and runs; later runs make the index again. To delete it: `rm -f "
        + " ".join(shlex.quote(f"{path}{end}") for end in ("", "-wal", "-shm"))
        + "`"
    )


def _key_row(key: BuildKey) -> tuple[str, str, int]:
    """A build key as the three columns `builds` and `transforms` keep it in."""
    return key.config_version, key.embedder, key.index_format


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
        hash_only=d["hash_only"],
    )
