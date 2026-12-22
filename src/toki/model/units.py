"""Units of comparison (functions and sub-blocks) and the diff they come from (stage 1)."""

from bisect import bisect_left, bisect_right
from collections.abc import Iterable, Iterator, Mapping
from dataclasses import dataclass, field, replace
from enum import StrEnum
from itertools import pairwise

from toki.model.errors import StageError
from toki.model.ranges import LineRange


class Level(StrEnum):
    """Whether a unit is a whole function or a sub-block inside one."""

    FUNCTION = "function"
    BLOCK = "block"


# The levels whose units are compared and reported: every level.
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


# Statements in a statement run, the span hash proof hashes (ADR-0036, decision 3).
RUN_LENGTH = 4


@dataclass(frozen=True, slots=True)
class StatementRun:
    """The hashes of one statement run: `RUN_LENGTH` consecutive statements of a unit (ADR-0036).

    `lines` are file lines; `nodes` is the sum of the statements' `nodes`. `fingerprint` is
    `tokens_fingerprint` of the run's tokens (identifiers numbered within the run), and `raw`
    is their `raw_fingerprint`: two runs of equal `fingerprint` are a proven copy, `verbatim`
    when `raw` is equal too, else `renamed`.
    """

    lines: LineRange
    nodes: int
    fingerprint: str
    raw: str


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
class BasePlace:
    """Where a unit's code is in the base commit: what `git log -L` on the base takes, and
    the symbol of the base unit there, `None` when no unit of its level holds those lines."""

    file: str
    lines: LineRange
    symbol: str | None

    def to_dict(self) -> dict[str, object]:
        return {"file": self.file, "lines": self.lines.to_list(), "symbol": self.symbol}


@dataclass(frozen=True, slots=True)
class Unit:
    """A function or sub-block, as the parser finds it and later stages enrich it.

    The parser fills the location, code, tokens and statements. `map_units` sets `change`,
    `changed_lines` and, on a `modified` unit, `base`; `prepare` sets `normalised` and
    `fingerprint`, and with hash proof on `runs` (the statement runs that reach
    `Config.hash_min_nodes`) and `hash_only` (a unit under F4's statement floor kept for its
    runs alone, or for its sub-blocks' runs: it gets no vector). Stages enrich a
    unit with `dataclasses.replace`, never by mutation.
    """

    file: str
    symbol: str
    level: Level
    lines: LineRange
    code: str
    tokens: tuple[Token, ...] = ()
    statements: tuple[StatementNode, ...] = ()
    exported: bool = False
    parent: str | None = None  # id of the enclosing function, for a BLOCK
    change: Change | None = None
    changed_lines: tuple[LineRange, ...] = ()
    base: BasePlace | None = None  # a diff unit's only, so never stored; read `base_place`
    normalised: str | None = None
    fingerprint: str | None = None
    runs: tuple[StatementRun, ...] = ()
    hash_only: bool = False

    @property
    def id_prefix(self) -> str:
        """The part of `id` before the line range: shared by every version of this unit."""
        return f"{self.file}:{self.symbol}:{self.level.value}:"

    @property
    def id(self) -> str:
        """Stable within one revision: file, symbol, level and line range."""
        return f"{self.id_prefix}{self.lines.start}-{self.lines.end}"

    @property
    def ref(self) -> UnitRef:
        return UnitRef(self.file, self.symbol, self.lines, self.level)

    @property
    def base_place(self) -> BasePlace | None:
        """Where the unit is in the base commit: its own place for an index unit, `base` for
        one of the diff's, `None` when every line of it is new."""
        return BasePlace(self.file, self.lines, self.symbol) if self.change is None else self.base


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

    def base_lines(self, lines: LineRange) -> LineRange | None:
        """The old side's lines for `lines` of the new side: from the line its first line was
        to the line its last line was. An end inside a rewritten hunk takes the hunk's whole
        old side, so the range can be as wide as that hunk. `None` when every line
        was inserted. Expects zero-context hunks in order, as `Repo.diff` gives them."""
        start, end = self._old_line(lines.start, last=False), self._old_line(lines.end, last=True)
        return LineRange(start, end) if start <= end else None

    def head_lines(self, lines: LineRange) -> LineRange | None:
        """The new side's lines for `lines` of the old side: `base_lines` the other way, so
        exact for a range no hunk falls inside. `None` when every line was deleted."""
        flipped = (Hunk(h.new_start, h.new_count, h.old_start, h.old_count) for h in self.hunks)
        return FileDiff(self.new_path, self.old_path, tuple(flipped)).base_lines(lines)

    def _old_line(self, line: int, *, last: bool) -> int:
        """The old line of one new line. In a hunk: the first line of its old side, or the
        `last`; when that side is empty, the line after the insertion, or the one before."""
        shift = 0
        for h in self.hunks:
            if (new := h.new_lines) is not None and new.start <= line <= new.end:
                if (old := h.old_lines) is not None:
                    return old.end if last else old.start
                return h.old_start if last else h.old_start + 1
            if h.new_start >= line:
                break
            shift += h.old_count - h.new_count
        return line + shift


@dataclass(frozen=True, slots=True)
class DiffUnits:
    """Stage 1's output: the units to check, the index ids never to match (F3), and the
    diff's files, for `ToHead`."""

    units: tuple[Unit, ...]
    excluded: frozenset[str] = field(default_factory=frozenset)
    diffs: tuple[FileDiff, ...] = ()


@dataclass(frozen=True, slots=True)
class ToHead:
    """Moves a place in the base commit to the tree that was checked, through the diff's
    files: for an indexed unit, whose lines are the base's. Exact for every unit a search can
    return, since stage 1 excludes each one a hunk falls inside and every unit of a deleted
    or renamed file; a place it cannot move (its file deleted, its lines gone) is kept."""

    diffs: Mapping[str, FileDiff]

    @classmethod
    def of(cls, diffs: Iterable[FileDiff]) -> "ToHead":
        """The diff's files by their path in the base commit."""
        return cls({fd.old_path: fd for fd in diffs if fd.old_path is not None})

    def lines(self, file: str, lines: LineRange) -> LineRange:
        """`lines` of `file` in the base, in the tree."""
        return self._move(file, lines)[1]

    def ref(self, ref: UnitRef) -> UnitRef:
        """A base unit's place, in the tree: its file's new path, if renamed, and lines."""
        file, lines = self._move(ref.file, ref.lines)
        return replace(ref, file=file, lines=lines)

    def _move(self, file: str, lines: LineRange) -> tuple[str, LineRange]:
        fd = self.diffs.get(file)
        if fd is None or fd.new_path is None or (moved := fd.head_lines(lines)) is None:
            return file, lines
        return fd.new_path, moved


def with_vectors(units: Iterable[Unit]) -> tuple[Unit, ...]:
    """The units the cosine path embeds, in order: all but the hash-only ones (ADR-0036)."""
    return tuple(u for u in units if not u.hash_only)


def has_width(token: Token) -> bool:
    """Whether `token` has text in the code: all but a structure token (Python's parser gives
    them), which is hashed but is not in the normalised text or the structure counts."""
    return token.start < token.end


def in_span(t_start: int, t_end: int, start: int, end: int) -> bool:
    """Whether a token at `t_start`..`t_end` is inside the span `start`..`end`. A token of no
    width must be strictly inside: one on the span's edge belongs as much to the code around
    it, and taking it would make the same code hash differently by where it stands."""
    if t_start == t_end:
        return start < t_start < end
    return start <= t_start and t_end <= end


def within(token: Token, start: int, end: int) -> bool:
    """Whether `token` is inside the span `start`..`end` (`in_span`)."""
    return in_span(token.start, token.end, start, end)


def tokens_in(unit: Unit, start: int, end: int) -> tuple[Token, ...]:
    """The tokens of `unit` inside its code from `start` to `end` (`within`), with offsets
    from `start`."""
    return tuple(
        replace(t, start=t.start - start, end=t.end - start)
        for t in unit.tokens
        if within(t, start, end)
    )


def statement_runs(
    unit: Unit,
) -> Iterator[tuple[tuple[StatementNode, ...], tuple[Token, ...]]]:
    """Each window of `RUN_LENGTH` consecutive statements of `unit` (stride 1), in order, with
    the tokens wholly inside its span, first statement's start to last statement's end.

    The tokens are those `tokens_in` picks, but with their offsets into `Unit.code` as they
    are. When the tokens are in offset order (as the parser gives them), each window's are a
    slice found by bisection, not a scan of every token.
    """
    st, tokens = unit.statements, unit.tokens
    if len(st) < RUN_LENGTH:
        return
    starts, ends = [t.start for t in tokens], [t.end for t in tokens]
    in_order = all(a <= b for a, b in pairwise(starts)) and all(a <= b for a, b in pairwise(ends))
    for i in range(len(st) - RUN_LENGTH + 1):
        window = st[i : i + RUN_LENGTH]
        start, end = window[0].start, window[-1].end
        if in_order:
            lo, hi = bisect_left(starts, start), bisect_right(ends, end)
            # Only a token of no width on an edge is out (`within`): trim those.
            while lo < hi and tokens[lo].start == tokens[lo].end == start:
                lo += 1
            while hi > lo and tokens[hi - 1].start == tokens[hi - 1].end == end:
                hi -= 1
            inside = tokens[lo:hi]
        else:
            inside = tuple(t for t in tokens if within(t, start, end))
        yield window, inside


def function_of(unit: Unit) -> str:
    """The id of the function a unit belongs to: a block's parent, a function's own id."""
    return unit.parent or unit.id


def short_name(unit: Unit) -> str:
    """The last segment of the unit's symbol (`bar` in `Foo.bar`), the name `callees` reads
    a call by."""
    return unit.symbol.rpartition(".")[2]


def callees(unit: Unit) -> frozenset[str]:
    """The names `unit` calls, read off its tokens: each identifier followed by a `(` token,
    as the last segment of a dotted name (`bar` in `self.foo.bar(x)`), less the unit's own
    name (the last segment of its symbol), which its definition puts before `(` too.

    By name only, so a common name (`get`) may stand for a function it does not mean, and a
    function passed rather than called (`map(f, xs)`) or called with type arguments
    (`f<T>(x)`) is not seen (the abstractions design, 2.2)."""
    own = short_name(unit)
    names = {
        a.text.rpartition(".")[2]
        for a, b in pairwise(unit.tokens)
        if a.kind is TokenKind.IDENTIFIER and b.kind is TokenKind.OTHER and b.text == "("
    }
    return frozenset(names - {own})


def fingerprint_of(unit: Unit, stage: str) -> str:
    """The unit's normalised-code fingerprint.

    Raises `StageError` for `stage` when it has none (`prepare` has not run).
    """
    if unit.fingerprint is None:
        raise StageError(stage, f"unit {unit.id} has no fingerprint; run prepare first")
    return unit.fingerprint


def place_of(unit: Unit) -> tuple[str, str, str]:
    """The unit's file, symbol and level: where it is, and the start of `location_of`."""
    return (unit.file, unit.symbol, unit.level.value)


def location_of(unit: Unit, stage: str) -> tuple[str, str, str, str]:
    """The unit's place (`place_of`) and fingerprint: what finding ids and sweep group ids
    hash (`location_id`). Raises like `fingerprint_of`."""
    return (*place_of(unit), fingerprint_of(unit, stage))


# The sub-block kind of an anonymous callback's body (`<function>.callback@<n>`), numbered
# apart from the other kinds so that their numbers do not depend on it.
CALLBACK_KIND = "callback"


def block_symbol(function: str, kind: str, n: int) -> str:
    """The symbol of the `n`th sub-block of its numbering in `function`: `<function>.<kind>@<n>`.
    `block_kind` reads it back."""
    return f"{function}.{kind}@{n}"


def block_kind(unit: Unit) -> str | None:
    """The kind in a sub-block's symbol (`for` in `Router.add.for@2`), or None for a function
    or a block-level unit whose symbol is not `block_symbol`'s (an experiment's piece of a
    function keeps the function's symbol)."""
    if unit.level is not Level.BLOCK:
        return None
    kind, at, n = unit.symbol.rpartition(".")[2].partition("@")
    return kind if at and n.isdigit() else None


def is_callback(unit: Unit) -> bool:
    """True for the sub-block of an anonymous callback's body, which a parser emits always
    and `Config.callback_blocks` keeps."""
    return block_kind(unit) == CALLBACK_KIND


def named_nodes(unit: Unit) -> int:
    """A unit's size in named syntax nodes: the sum over its statements.

    Raises `ValueError` when a statement has no node count (a build made before the parser
    counted them).
    """
    if any(s.nodes is None for s in unit.statements):
        raise ValueError(f"{unit.id}: statements without a node count, from an older toki's index")
    return sum(s.nodes or 0 for s in unit.statements)


def module_of(path: str, source_roots: tuple[str, ...] = ("src",)) -> str:
    """The module of a file under the F14 fallback: its first directory below a source root.

    A source root matches from the top of the path and is skipped, so `src/router/trie.ts` is
    in `router`. A root may have several segments (`src/toki`), and of the roots that match,
    the longest is skipped: with roots `src` and `src/toki`, `src/toki/model/units.py` is in
    `model`. A root never matches the file name itself. A file directly in a source root, or
    at the repo root, is in module `""`.
    """
    parts = path.split("/")
    dirs = parts[:-1]
    roots = [root.strip("/").split("/") for root in source_roots]
    skip = max((len(r) for r in roots if dirs[: len(r)] == r), default=0)
    parts = parts[skip:]
    return parts[0] if len(parts) > 1 else ""
