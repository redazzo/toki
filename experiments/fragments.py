"""Generates the fragment set: each case plants copied code that lines up with no unit.

    uv run python -m experiments.fragments [--count N] [--seed S]

It writes `datasets/fragments-v<VERSION>/` (`dataset.json`, and two patches per case: the plant
and its control) in the runner's format (`experiments/README.md`, which describes the keys). A
donor comes from a function that passes the F4 filter of the built-in `v0` config. The shapes:

- `run`: consecutive statements at the top level of the function, not all of them;
- `partial_block`: consecutive statements of a sub-block that passes F4, not all of its body;
- `inline`: the whole body of a function of at most `INLINE_MAX` statements;
- `split`: the whole body of a function, cut in two at the top-level statement nearest the
  middle, each part the body of a new function at the end of another module's file.

The first two are simple statements that hold no unit. The first three go in after the first
statement of a host (`partial_clones.hosts`). A cell is a shape and a length: the exact
statements of a `run` or `partial_block`, else the lower bound of the statements (of the smaller
part, for `split`). Per cell, up to `--count` donors, one per function, round robin over
modules, take the least used host of another module, with the bands of `HOST_BANDS` in turn. A
donor's normalised fingerprint is unique in its cell. The control plants, in the same place,
another donor of the cell, from a third module, with the nearest statement count. A case whose
patched file does not parse as planned (`verified`) is not made.
A changed rule or default is a new `VERSION`.
"""

import argparse
import dataclasses
import functools
import random
from collections import Counter, defaultdict
from collections.abc import Callable, Iterator, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from experiments.common import (
    SEED,
    load_target_units,
    provenance,
    round_robin,
    under_roots,
    unified_patch,
    unique_by_fingerprint,
    write_dataset,
)
from experiments.partial_clones import Host, hosts, plant
from experiments.target import HONO
from yotadiff import pipeline
from yotadiff.model import Config, Level, LineRange, Unit, module_of
from yotadiff.ports import Parser
from yotadiff.stages.prepare import prepare

VERSION = 1
COUNT = 20
CONFIG_VERSION = "v0"
OUT = Path(__file__).parent / "datasets" / f"fragments-v{VERSION}"
SHAPES = ("run", "partial_block", "inline", "split")
LENGTHS = (3, 5, 8, 12)
INLINE_MAX = 19
# A host's statements before the plant: (band, upper bound). A split's hosts are its own new
# functions, so its band is `new`.
HOST_BANDS = (("5-9", 9), ("10-19", 19), ("20+", float("inf")))
NEW = "new"
SPLIT_NAMES = ("partOne", "partTwo")


@dataclass(frozen=True, slots=True)
class Donor:
    """A fragment: its lines as one unit (the whole body, for a `split`), and the two parts
    of a `split`."""

    length: int  # the cell's
    function: Unit  # the function it comes from
    piece: Unit
    parts: tuple[Unit, ...] = ()


@dataclass(frozen=True, slots=True)
class Planted:
    """A donor planted in one file: the new text, and where the donor's lines are in it."""

    text: str
    lines: LineRange
    parts: tuple[LineRange, ...] = ()


def host_band(statements: int) -> str:
    return next(name for name, upper in HOST_BANDS if statements <= upper)


def _length(statements: int) -> int | None:
    """The largest of `LENGTHS` up to `statements`."""
    return max((n for n in LENGTHS if n <= statements), default=None)


# --- donors -----------------------------------------------------------------------------


def _kinds(unit: Unit) -> list[str]:
    return [s.kind for s in unit.statements]


def _piece(unit: Unit, first: int, last: int, end: int, parser: Parser) -> Unit | None:
    """Statements `first` to `last` of `unit` as a unit: the whole lines from `first`'s to the
    line `end`. None unless those lines parse, as a function's body, to just those statements."""
    at, rows = unit.lines.start, unit.code.split("\n")
    start = unit.statements[first].lines.start
    if start > end or start == at:
        return None
    # In a CRLF file the last row ends in half a line break, which `plant` would keep.
    code = "\n".join(rows[start - at : end - at + 1]).removesuffix("\r")
    offset = len("\n".join(rows[: start - at])) + 1
    lines = LineRange(start, end)
    piece = dataclasses.replace(
        unit,
        level=Level.BLOCK,
        lines=lines,
        code=code,
        tokens=tuple(
            dataclasses.replace(t, start=t.start - offset, end=t.end - offset)
            for t in unit.tokens
            if offset <= t.start and t.end <= offset + len(code)
        ),
        statements=unit.statements[first : last + 1],
    )
    wrapped = parser.parse(unit.file, f"function f() {{\n{code}\n}}\n")
    outer = [u for u in wrapped if u.lines == LineRange(1, len(lines) + 2)]
    ok = len(outer) == 1 and _kinds(outer[0]) == _kinds(piece)
    return piece if ok else None


def _inside(unit: Unit, units: Sequence[Unit]) -> list[Unit]:
    """The units of the same file inside `unit`."""
    return [u for u in units if u.id != unit.id and unit.lines.contains(u.lines)]


def _runs(
    function: Unit, unit: Unit, body: int, length: int, inner: Sequence[Unit], parser: Parser
) -> Iterator[Donor]:
    """Each `length` consecutive statements of `unit` on lines no unit of `inner` shares,
    when `unit` has more than that many in its `body`."""
    if length >= body:
        return
    st = unit.statements
    for i in range(len(st) - length + 1):
        j = i + length - 1
        lines = LineRange(st[i].lines.start, st[j].lines.end)
        if not any(u.lines.overlaps(lines) for u in inner):
            piece = _piece(unit, i, j, lines.end, parser)
            # A block's own header is no simple statement: its lines do not parse alone.
            if piece is not None:
                yield Donor(length, function, piece)


def _body(function: Unit, parser: Parser) -> Unit | None:
    """The whole body of `function`, when its braces are on lines of their own. It may hold
    sub-blocks but no nested function."""
    if not function.statements:
        return None
    last = len(function.statements) - 1
    return _piece(function, 0, last, function.lines.end - 1, parser)


def _split(function: Unit, body: Unit, inner: Sequence[Unit], parser: Parser) -> Donor | None:
    """`body` cut where a top-level statement starts, nearest the middle."""
    st = body.statements
    for k in sorted(range(1, len(st)), key=lambda k: (abs(2 * k - len(st)), k)):
        at = st[k].lines.start
        length = _length(min(k, len(st) - k))
        if length is None:
            return None
        if any(u.lines.start < at <= u.lines.end for u in inner):
            continue
        one = _piece(function, 0, k - 1, at - 1, parser)
        two = _piece(function, k, len(st) - 1, body.lines.end, parser)
        if one is not None and two is not None:
            return Donor(length, function, body, (one, two))
    return None


def donors(
    units: Sequence[Unit], parser: Parser, config: Config
) -> dict[tuple[str, int], list[Donor]]:
    """The donors of each cell, with a unique fingerprint in it. `units` are the parser's."""
    by_file: dict[str, list[Unit]] = defaultdict(list)
    for u in units:
        by_file[u.file].append(u)
    kept = [u for u in prepare(units, config) if under_roots(u.file, config.source_roots)]
    functions = {u.id: u for u in kept if u.level is Level.FUNCTION}
    cells: dict[tuple[str, int], list[Donor]] = {(s, n): [] for s in SHAPES for n in LENGTHS}
    for u in kept:
        inner = _inside(u, by_file[u.file])
        if u.level is Level.BLOCK:
            owner = functions.get(u.parent or "")
            if owner is not None:
                size = sum(s.lines.start > u.lines.start for s in u.statements)
                for n in LENGTHS:
                    cells["partial_block", n] += _runs(owner, u, size, n, inner, parser)
            continue
        for n in LENGTHS:
            cells["run", n] += _runs(u, u, len(u.statements), n, inner, parser)
        if any(i.level is Level.FUNCTION for i in inner):
            continue
        body = _body(u, parser)
        if body is None:
            continue
        length = _length(len(body.statements))
        if length is not None and len(body.statements) <= INLINE_MAX:
            cells["inline", length].append(Donor(length, u, body))
        split = _split(u, body, inner, parser)
        if split is not None:
            cells["split", split.length].append(split)
    return {cell: _unique(pool, config) for cell, pool in cells.items()}


def _unique(pool: Sequence[Donor], config: Config) -> list[Donor]:
    """The donors whose piece has a normalised fingerprint no other donor of `pool` shares."""
    keep = {p.id for p in unique_by_fingerprint(prepare([d.piece for d in pool], config))}
    return [d for d in pool if d.piece.id in keep]


# --- planting ---------------------------------------------------------------------------


def append_split(donor: Donor, donor_source: str, host_source: str) -> Planted:
    """The host file with the donor's parts appended as the bodies of two new functions."""
    eol = "\r\n" if "\r\n" in host_source else "\n"
    text = host_source if host_source.endswith("\n") else host_source + eol
    parts = []
    for name, part in zip(SPLIT_NAMES, donor.parts, strict=True):
        head = len(text.splitlines()) + 2
        text += f"{eol}function {name}() {{{eol}  ;{eol}"
        text, lines = plant(part, donor_source, head + 1, text)
        rows = text.splitlines(keepends=True)
        del rows[head]  # the `;` that gave the indent
        text = "".join(rows) + "}" + eol
        parts.append(LineRange(lines.start - 1, lines.end - 1))
    return Planted(text, LineRange(parts[0].start, parts[1].end), tuple(parts))


def verified(
    shape: str, donor: Donor, host: Unit | None, planted: Planted, before: Sequence[Unit],
    after: Sequence[Unit],
) -> bool:  # fmt: skip
    """Whether the patched file's units (`after`) are the old ones (`before`) plus the plant.

    In a host: the host gains exactly the donor's statements, and no unit coincides with the
    planted lines or crosses their edge. Inside them there is no unit, or for an `inline` no
    function. A `split` adds two functions, of the parts' statements. No other function
    changes."""
    functions = [u for u in after if u.level is Level.FUNCTION]
    sizes = Counter((u.symbol, len(u.statements)) for u in functions)
    expected = Counter((u.symbol, len(u.statements)) for u in before if u.level is Level.FUNCTION)
    if host is None:
        for name, part, lines in zip(SPLIT_NAMES, donor.parts, planted.parts, strict=True):
            wrapped = LineRange(lines.start - 1, lines.end + 1)
            if not any(u.lines == wrapped and _kinds(u) == _kinds(part) for u in functions):
                return False
            expected[name, len(part.statements)] += 1
        return sizes == expected
    n = len(donor.piece.statements)
    grown = [u for u in functions if u.lines.contains(planted.lines)]
    if not any(
        u.symbol == host.symbol
        and u.lines.start == host.lines.start
        and len(u.statements) == len(host.statements) + n
        for u in grown
    ):
        return False  # fmt: skip
    for u in after:
        if u.lines.overlaps(planted.lines):
            around = u.lines.contains(planted.lines)
            block = shape == "inline" and u.level is Level.BLOCK
            if u.lines == planted.lines or not (
                around or (block and planted.lines.contains(u.lines))
            ):
                return False
    # A function around the host may hold it as a statement or in one, so only its symbol
    # is compared.
    return Counter(u.symbol for u in functions) == Counter(
        u.symbol for u in before if u.level is Level.FUNCTION
    )


# --- the dataset ------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class Place:
    """Where a donor can go: in a host after a line, or (`host` None) at a file's end."""

    file: str
    band: str
    host: Host | None = None

    @property
    def id(self) -> str:
        return self.file if self.host is None else self.host[0].id


class Generator:
    """The state of one generation: the pools, the files, and how often a place was used."""

    def __init__(
        self, units: Sequence[Unit], read: Callable[[str], str], parser: Parser, config: Config
    ) -> None:
        self.config, self.parser = config, parser
        self.read = functools.cache(read)
        self.parsed = functools.cache(lambda f: parser.parse(f, self.read(f)))
        self.cells = donors(units, parser, config)
        self.hosts = [
            Place(u.file, host_band(len(u.statements)), (u, line))
            for u, line in hosts(prepare(units, config), config)
        ]
        self.files = [Place(f, NEW) for f in sorted({p.file for p in self.hosts})]
        self.used: Counter[str] = Counter()

    def module(self, file: str) -> str:
        return module_of(file, self.config.source_roots)

    def plant(self, shape: str, donor: Donor, place: Place) -> tuple[Planted, int] | None:
        """`donor` planted at `place`, and how many sub-blocks that pass F4 it holds there, or
        None when the result is not `verified`."""
        source, donor_source = self.read(place.file), self.read(donor.function.file)
        if place.host is None:
            host, planted = None, append_split(donor, donor_source, source)
        else:
            host, line = place.host
            planted = Planted(*plant(donor.piece, donor_source, line, source))
        after = self.parser.parse(place.file, planted.text)
        if not verified(shape, donor, host, planted, self.parsed(place.file), after):
            return None
        kept = [u for u in prepare(after, self.config) if u.level is Level.BLOCK]
        return planted, sum(planted.lines.contains(u.lines) for u in kept)

    def control(self, shape: str, donor: Donor, place: Place, pool: Sequence[Donor]
                ) -> tuple[Donor, Planted] | None:  # fmt: skip
        """The first donor of `pool` from a third module that can be planted at `place`,
        nearest in statements first."""
        taken = {self.module(donor.function.file), self.module(place.file)}
        n = len(donor.piece.statements)
        for d in sorted(pool, key=lambda d: abs(len(d.piece.statements) - n)):
            if self.module(d.function.file) not in taken:
                made = self.plant(shape, d, place)
                if made is not None:
                    return d, made[0]
        return None

    def cell(self, shape: str, length: int, count: int, seed: int
             ) -> Iterator[tuple[Donor, Place, Planted, int, Donor, Planted]]:  # fmt: skip
        """Up to `count` cases: donor, place, plant, its sub-blocks, control donor and plant."""
        rng = random.Random(f"{seed}/{shape}/{length}")
        by_module: dict[str, list[Donor]] = defaultdict(list)
        for d in self.cells[shape, length]:
            by_module[self.module(d.function.file)].append(d)
        queue = list(round_robin([by_module[m] for m in sorted(by_module)], rng))
        free = list(self.files if shape == "split" else self.hosts)
        rng.shuffle(free)
        controls = list(queue)
        rng.shuffle(controls)
        bands = [NEW] if shape == "split" else [name for name, _ in HOST_BANDS]
        functions: set[str] = set()
        made = 0
        for donor in queue:
            if made == count:
                return
            if donor.function.id in functions:
                continue
            order = [bands[(made + k) % len(bands)] for k in range(len(bands))]
            for place in sorted(free, key=lambda p: (order.index(p.band), self.used[p.id])):
                if self.module(place.file) == self.module(donor.function.file):
                    continue
                planted = self.plant(shape, donor, place)
                control = planted and self.control(shape, donor, place, controls)
                if planted and control:
                    functions.add(donor.function.id)
                    if shape != "split":
                        free.remove(place)
                    self.used[place.id] += 1
                    made += 1
                    yield donor, place, *planted, *control
                    break


def _regions(donor: Donor, planted: Planted, file: str) -> dict[str, Any]:
    """`original`, `planted` and, for a `split`, the same per part."""

    def region(file: str, lines: LineRange) -> dict[str, object]:
        return {"file": file, "lines": lines.to_list()}

    source = donor.function.file
    out: dict[str, Any] = {
        "original": region(source, donor.piece.lines),
        "planted": region(file, planted.lines),
    }
    if donor.parts:
        out["parts"] = [
            {"original": region(source, p.lines), "planted": region(file, lines),
             "statements": len(p.statements)}
            for p, lines in zip(donor.parts, planted.parts, strict=True)
        ]  # fmt: skip
    return out


def generate(
    units: Sequence[Unit], read: Callable[[str], str], parser: Parser, count: int, seed: int,
    config: Config,
) -> tuple[dict[str, Any], dict[str, str]]:  # fmt: skip
    """The dataset document and its patches by relative path, from the parser's units of the
    target commit and a reader of its files. `count` is per cell."""
    g = Generator(units, read, parser, config)
    cases: list[dict[str, Any]] = []
    patches: dict[str, str] = {}
    for shape, length in g.cells:
        for donor, place, planted, blocks, other, control in g.cell(shape, length, count, seed):
            case_id = f"f{len(cases) + 1:03d}"
            names = {k: f"patches/{case_id}{k}.patch" for k in ("", "-control")}
            for name, p in zip(names.values(), (planted, control), strict=True):
                patches[name] = unified_patch(place.file, g.read(place.file), p.text)
            host = None if place.host is None else place.host[0]
            small = min((len(p.statements) for p in donor.parts), default=0)
            cases.append(
                {
                    "id": case_id,
                    "patch": names[""],
                    **_regions(donor, planted, place.file),
                    "shape": shape,
                    "length": length,
                    "statements": len(donor.piece.statements),
                    "sub_blocks": blocks,
                    "donor": donor.function.ref.to_dict(),
                    "donor_statements": len(donor.function.statements),
                    "host": {"file": place.file} if host is None else host.ref.to_dict(),
                    "host_statements": small if host is None else len(host.statements),
                    "host_band": place.band,
                    "control": {
                        "patch": names["-control"],
                        **_regions(other, control, place.file),
                        "statements": len(other.piece.statements),
                        "donor": other.function.ref.to_dict(),
                    },
                }
            )
    doc = {
        **provenance("fragments", VERSION, "experiments/fragments.py", seed, count, config),
        "host_bands": [name for name, _ in HOST_BANDS] + [NEW],
        "hosts": len(g.hosts),
        "cells": [
            {"shape": s, "length": n, "donors": len(pool),
             "cases": sum((c["shape"], c["length"]) == (s, n) for c in cases)}
            for (s, n), pool in g.cells.items()
        ],
        "count": len(cases),
        "cases": cases,
    }  # fmt: skip
    return doc, patches


def main() -> None:
    args = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    args.add_argument("--count", type=int, default=COUNT)
    args.add_argument("--seed", type=int, default=SEED)
    a = args.parse_args()
    config = Config(CONFIG_VERSION)
    repo, units = load_target_units(config)
    doc, patches = generate(
        units, lambda p: repo.read_file(HONO.commit, p), pipeline.make_parser(), a.count, a.seed,
        config,
    )  # fmt: skip
    write_dataset(OUT, doc, patches)
    for c in doc["cells"]:
        print(f"{c['shape']:13} {c['length']:2}: {c['cases']} cases of {c['donors']} donors")
    print(f"{doc['count']} cases ({doc['hosts']} hosts) -> {OUT}")


if __name__ == "__main__":
    main()
