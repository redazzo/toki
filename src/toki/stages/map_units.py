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
    """The units of `head` the diff touches, the `base` unit ids to exclude, and the diff's
    files (for stage 8, which moves indexed units' lines to `head`).

    A unit is touched when it holds at least one added or changed line; a unit that only lost
    lines has nothing to check, though its pre-change version is still excluded. Each touched
    unit carries `changed_lines`, and `change` is `ADDED` when every line of it is changed,
    else `MODIFIED`; a `MODIFIED` one carries its place in `base` too (`_base_place`). Files the
    parser does not support are skipped, and so is a unit `keep` rejects, on either side (the
    check passes `Config.keeps_kind`).
    """
    units: list[Unit] = []
    excluded: set[str] = set()
    diffs = tuple(repo.diff(base, head))
    for fd in diffs:
        old_units: list[Unit] = []
        if fd.old_path is not None and parser.supports(fd.old_path):
            parsed = parser.parse(fd.old_path, repo.read_file(base, fd.old_path))
            old_units = list(filter(keep, parsed))
            excluded.update(u.id for u in _gone_or_changed(fd, old_units))
        if fd.new_path is not None and parser.supports(fd.new_path):
            new_units = filter(keep, parser.parse(fd.new_path, repo.read_file(head, fd.new_path)))
            units.extend(_touched(fd, new_units, old_units))
    return DiffUnits(tuple(units), frozenset(excluded), diffs)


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


def _touched(fd: FileDiff, new_units: Iterable[Unit], old_units: Sequence[Unit]) -> list[Unit]:
    """The `head` units of a file that hold changed lines, enriched with them; `old_units`
    are the file's `base` units, for a modified unit's place there."""
    added = [r for h in fd.hunks if (r := h.new_lines) is not None]
    touched = []
    for u in new_units:
        changed = _intersect(u.lines, added)
        if not changed:
            continue
        change = Change.ADDED if changed == (u.lines,) else Change.MODIFIED
        base = _base_place(fd, u, changed, old_units) if change is Change.MODIFIED else None
        touched.append(dataclasses.replace(u, change=change, changed_lines=changed, base=base))
    return touched


def _base_place(
    fd: FileDiff, unit: Unit, changed: Sequence[LineRange], old_units: Sequence[Unit]
) -> BasePlace | None:
    """Where a `head` unit of the file is in `base`, under the file's old name: the `base`
    unit of its level that holds the most of its unchanged lines, which map there exactly
    (the smallest on a tie: an inner function, not the one around it). The unit's mapped
    lines, which an end in a rewritten hunk widens to the hunk, only when no such unit holds
    one. `changed` is the unit's `changed_lines`."""
    if fd.old_path is None:
        return None
    kept = [b for r in _unchanged(unit.lines, changed) if (b := fd.base_lines(r)) is not None]
    scored = [
        (sum(len(c) for k in kept if (c := u.lines.intersection(k)) is not None), -len(u.lines), u)
        for u in old_units
        if u.level is unit.level
    ]
    best = max(scored, key=lambda s: s[:2], default=None)
    if best is None or best[0] == 0:
        lines = fd.base_lines(unit.lines)
        return None if lines is None else BasePlace(fd.old_path, lines, None)
    return BasePlace(fd.old_path, best[2].lines, best[2].symbol)


def _unchanged(lines: LineRange, changed: Sequence[LineRange]) -> list[LineRange]:
    """The parts of `lines` outside `changed`, merged ranges inside it in order."""
    out, at = [], lines.start
    for c in changed:
        if c.start > at:
            out.append(LineRange(at, c.start - 1))
        at = c.end + 1
    if at <= lines.end:
        out.append(LineRange(at, lines.end))
    return out


def _intersect(lines: LineRange, ranges: Sequence[LineRange]) -> tuple[LineRange, ...]:
    """The parts of `ranges` inside `lines`, merged."""
    return merge_ranges(c for r in ranges if (c := lines.intersection(r)) is not None)
