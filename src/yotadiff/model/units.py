"""Units of comparison (functions and sub-blocks) and the diff they come from (stage 1)."""

from dataclasses import dataclass, field, replace
from enum import StrEnum

from yotadiff.model.errors import StageError
from yotadiff.model.ranges import LineRange


class Level(StrEnum):
    """Whether a unit is a whole function, a sub-block inside one, or a statement window.

    A window is an index level only (ADR-0008): it is never judged or reported.
    """

    FUNCTION = "function"
    BLOCK = "block"
    WINDOW = "window"


# The levels whose units are compared, judged and reported: every level but the windows.
UNIT_LEVELS = (Level.FUNCTION, Level.BLOCK)


class TokenKind(StrEnum):
    IDENTIFIER = "identifier"
    LITERAL = "literal"
    KEYWORD = "keyword"
    OTHER = "other"


class Change(StrEnum):
    """How the diff touched a unit. Index units carry `None`."""

    ADDED = "added"
    MODIFIED = "modified"


@dataclass(frozen=True, slots=True)
class Token:
    """One token of a unit's code. `start`/`end` are character offsets into `Unit.code`."""

    text: str
    kind: TokenKind
    start: int
    end: int
    literal_type: str | None = None  # e.g. "string", "number"; only for LITERAL


@dataclass(frozen=True, slots=True)
class StatementNode:
    """One statement of a unit, the element alignment works on (stage 6).

    `start`/`end` are character offsets into `Unit.code`; `lines` are file lines. `nodes` is
    the number of named syntax nodes (comments left out) wholly inside the statement's span;
    None when unknown, as in a build made before the parser counted them.
    """

    kind: str
    lines: LineRange
    start: int
    end: int
    nodes: int | None = None


@dataclass(frozen=True, slots=True)
class UnitRef:
    """Where a unit is, without its code: the form findings carry."""

    file: str
    symbol: str
    lines: LineRange
    level: Level

    def to_dict(self) -> dict[str, object]:
        return {
            "file": self.file,
            "symbol": self.symbol,
            "lines": self.lines.to_list(),
            "level": self.level.value,
        }


@dataclass(frozen=True, slots=True)
class Unit:
    """A function or sub-block, as the parser finds it and later stages enrich it.

    The parser fills the location, code, tokens and statements. `map_units` sets `change`
    and `changed_lines`; `prepare` sets `normalised` and `fingerprint`. Stages enrich a unit
    with `dataclasses.replace`, never by mutation.
    """

    file: str
    symbol: str
    level: Level
    lines: LineRange
    code: str
    tokens: tuple[Token, ...] = ()
    statements: tuple[StatementNode, ...] = ()
    exported: bool = False
    parent: str | None = None  # id of the enclosing function, for a BLOCK or a WINDOW
    change: Change | None = None
    changed_lines: tuple[LineRange, ...] = ()
    normalised: str | None = None
    fingerprint: str | None = None

    @property
    def id(self) -> str:
        """Stable within one revision: file, symbol, level and line range."""
        return f"{self.file}:{self.symbol}:{self.level.value}:{self.lines.start}-{self.lines.end}"

    @property
    def ref(self) -> UnitRef:
        return UnitRef(self.file, self.symbol, self.lines, self.level)


@dataclass(frozen=True, slots=True)
class Structure:
    """Cheap structural features of a unit, beside its vector (stage 3).

    `nesting_depth` counts nested statement blocks inside the unit's own body; `loops` the
    `for`, `while` and `do` loops; `calls` the call sites by name (`f(x)`, `a.b(x)`, `new C()`).
    """

    nesting_depth: int
    loops: int
    calls: int


@dataclass(frozen=True, slots=True)
class Hunk:
    """One hunk of a unified diff, in git's terms. A count of 0 means no lines on that side."""

    old_start: int
    old_count: int
    new_start: int
    new_count: int

    @property
    def old_lines(self) -> LineRange | None:
        if self.old_count == 0:
            return None
        return LineRange(self.old_start, self.old_start + self.old_count - 1)

    @property
    def new_lines(self) -> LineRange | None:
        if self.new_count == 0:
            return None
        return LineRange(self.new_start, self.new_start + self.new_count - 1)


@dataclass(frozen=True, slots=True)
class FileDiff:
    """The changes to one file between two revisions. A path is `None` when absent."""

    old_path: str | None
    new_path: str | None
    hunks: tuple[Hunk, ...] = ()

    @property
    def is_deleted(self) -> bool:
        return self.new_path is None

    @property
    def is_rename(self) -> bool:
        return None not in (self.old_path, self.new_path) and self.old_path != self.new_path


@dataclass(frozen=True, slots=True)
class DiffUnits:
    """Stage 1's output: the units to check, and the index ids never to match (F3)."""

    units: tuple[Unit, ...]
    excluded: frozenset[str] = field(default_factory=frozenset)


def tokens_in(unit: Unit, start: int, end: int) -> tuple[Token, ...]:
    """The tokens of `unit` inside its code from `start` to `end`, with offsets from `start`."""
    return tuple(
        replace(t, start=t.start - start, end=t.end - start)
        for t in unit.tokens
        if start <= t.start and t.end <= end
    )


def function_of(unit: Unit) -> str:
    """The id of the function a unit belongs to: a block's or window's parent, a function's
    own id."""
    return unit.parent or unit.id


def units_overlap(a: Unit, b: Unit) -> bool:
    """True when the two units share lines of one file."""
    return a.file == b.file and a.lines.overlaps(b.lines)


def fingerprint_of(unit: Unit, stage: str) -> str:
    """The unit's normalised-code fingerprint.

    Raises `StageError` for `stage` when it has none (`prepare` has not run).
    """
    if unit.fingerprint is None:
        raise StageError(stage, f"unit {unit.id} has no fingerprint; run prepare first")
    return unit.fingerprint


def location_of(unit: Unit, stage: str) -> tuple[str, str, str, str]:
    """The unit's file, symbol, level and fingerprint: what finding ids and sweep group ids
    hash (`location_id`). Raises like `fingerprint_of`."""
    return (unit.file, unit.symbol, unit.level.value, fingerprint_of(unit, stage))


def named_nodes(unit: Unit) -> int:
    """A unit's size in named syntax nodes: the sum over its statements.

    Raises `ValueError` when a statement has no node count (a build made before the parser
    counted them).
    """
    if any(s.nodes is None for s in unit.statements):
        raise ValueError(f"{unit.id}: statements without a node count (an old build?)")
    return sum(s.nodes or 0 for s in unit.statements)


def module_of(path: str, source_roots: tuple[str, ...] = ("src",)) -> str:
    """The module of a file under the F14 fallback: its top-level source directory.

    A leading source root is skipped, so `src/router/trie.ts` is in `router`. A file directly
    in a source root, or at the repo root, is in module `""`.
    """
    parts = path.split("/")
    if len(parts) > 1 and parts[0] in source_roots:
        parts = parts[1:]
    return parts[0] if len(parts) > 1 else ""
