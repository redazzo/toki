"""Stage 1: map the diff to units (spec stage 1, F1, F3).

From the diff between `base` and `head`, find the new and modified units (functions and
sub-blocks) that hold changed lines, and the index ids never to match: the pre-change versions
of modified units and the units deleted or moved by the diff. The index is assumed to be built
at `base`, so excluded ids are `base` unit ids.
"""

import dataclasses
from collections.abc import Callable, Iterable, Sequence

from toki.model import (
    BasePlace,
    Change,
    DiffUnits,
    FileDiff,
    LineRange,
    Unit,
    merge_ranges,
    overlaps_any,
)
from toki.ports import Parser, Repo


def map_units(
    repo: Repo,
    parser: Parser,
    base: str,
    head: str,
    keep: Callable[[Unit], bool] = lambda _: True,
) -> DiffUnits:
    """The units of `head` the diff touches, and the `base` unit ids to exclude.

    A unit is touched when it holds at least one added or changed line; a unit that only lost
    lines has nothing to check, though its pre-change version is still excluded. Each touched
    unit carries `changed_lines`, and `change` is `ADDED` when every line of it is changed,
    else `MODIFIED`; a `MODIFIED` one carries its place in `base` too. Files the
    parser does not support are skipped, and so is a unit `keep` rejects, on either side (the
    check passes `Config.keeps_kind`).
    """
    units: list[Unit] = []
    excluded: set[str] = set()
    for fd in repo.diff(base, head):
        if fd.old_path is not None and parser.supports(fd.old_path):
            old_units = filter(keep, parser.parse(fd.old_path, repo.read_file(base, fd.old_path)))
            excluded.update(u.id for u in _gone_or_changed(fd, old_units))
        if fd.new_path is not None and parser.supports(fd.new_path):
            new_units = filter(keep, parser.parse(fd.new_path, repo.read_file(head, fd.new_path)))
            units.extend(_touched(fd, new_units))
    return DiffUnits(tuple(units), frozenset(excluded))


def _gone_or_changed(fd: FileDiff, old_units: Iterable[Unit]) -> list[Unit]:
    """The `base` units of a file that the diff deletes, moves or changes, and those nested
    in a changed unit."""
    if fd.is_deleted or fd.is_rename:
        # Every unit of a deleted or moved file is gone from its indexed location.
        return list(old_units)
    removed = [r for h in fd.hunks if (r := h.old_lines) is not None]
    # A pure insertion (old count 0) goes after line `old_start`.
    insert_after = [h.old_start for h in fd.hunks if h.old_count == 0]
    old_units = list(old_units)
    changed = [
        u
        for u in old_units
        if overlaps_any(u.lines, removed)
        or any(u.lines.start <= at < u.lines.end for at in insert_after)
    ]
    # A unit nested in a changed one (an inner function, a block in a touched loop) goes
    # too, though untouched: its code is part of the changed unit's head version, which
    # would otherwise find it as a near-duplicate of itself.
    return [u for u in old_units if any(c.lines.contains(u.lines) for c in changed)]


def _touched(fd: FileDiff, new_units: Iterable[Unit]) -> list[Unit]:
    """The `head` units of a file that hold changed lines, enriched with them."""
    added = [r for h in fd.hunks if (r := h.new_lines) is not None]
    touched = []
    for u in new_units:
        changed = _intersect(u.lines, added)
        if not changed:
            continue
        change = Change.ADDED if changed == (u.lines,) else Change.MODIFIED
        base = _base_place(fd, u) if change is Change.MODIFIED else None
        touched.append(dataclasses.replace(u, change=change, changed_lines=changed, base=base))
    return touched


def _base_place(fd: FileDiff, unit: Unit) -> BasePlace | None:
    """Where a `head` unit of the file is in `base`, under the file's old name."""
    lines = fd.base_lines(unit.lines)
    return None if fd.old_path is None or lines is None else BasePlace(fd.old_path, lines)


def _intersect(lines: LineRange, ranges: Sequence[LineRange]) -> tuple[LineRange, ...]:
    """The parts of `ranges` inside `lines`, merged."""
    return merge_ranges(
        LineRange(max(lines.start, r.start), min(lines.end, r.end))
        for r in ranges
        if lines.overlaps(r)
    )
