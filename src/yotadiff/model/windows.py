"""Statement windows: the runs of consecutive statements ADR-0008 indexes beside the units."""

from collections.abc import Iterator
from dataclasses import replace

from yotadiff.model.ranges import LineRange
from yotadiff.model.units import Level, Unit, tokens_in

WINDOW_STATEMENTS = 5
# Every second start on the index side, every start on the diff side (ADR-0008, decision 1).
INDEX_WINDOW_STRIDE = 2
DIFF_WINDOW_STRIDE = 1


def statement_windows(
    unit: Unit, stride: int, size: int = WINDOW_STATEMENTS, whole: bool = False
) -> Iterator[Unit]:
    """The runs of `size` statements of a function, one from every `stride`-th start; none
    for a function with no more statements than that (with `whole`, one over all of a
    function of exactly `size`), or for a unit that is not a function. The pipeline uses
    the defaults; other sizes are for experiments.

    A window is a `Unit` at `Level.WINDOW` whose `parent` is the function. It keeps the
    function's file, change and changed lines, and has its own lines, code (with its first
    line's indent), tokens and statements; `prepare` gives it its own normalised code. With a
    stride over 1 the last statement may be in no window: no shorter one is made for the tail.

    The symbol names the function, its lines and the first statement's number, so window ids
    differ wherever the function ids do, and the level keeps them apart from unit ids.
    """
    n = len(unit.statements)
    if unit.level is not Level.FUNCTION or n < size or (n == size and not whole):
        return
    for i in range(0, n - size + 1, stride):
        run = unit.statements[i : i + size]
        start, end = run[0].start, run[-1].end
        line = unit.code.rfind("\n", 0, start) + 1
        if not unit.code[line:start].strip():
            start = line  # the indent, as the parser keeps a unit's
        yield replace(
            unit,
            symbol=f"{unit.symbol}@{unit.lines.start}-{unit.lines.end}#{i}",
            level=Level.WINDOW,
            lines=LineRange(run[0].lines.start, max(s.lines.end for s in run)),
            code=unit.code[start:end],
            tokens=tokens_in(unit, start, end),
            statements=tuple(replace(s, start=s.start - start, end=s.end - start) for s in run),
            parent=unit.id,
            normalised=None,  # the function's, until `prepare` makes the window's
            fingerprint=None,
        )
