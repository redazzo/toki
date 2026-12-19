"""Line ranges and the pure helpers several stages share: overlap and merging."""

from collections.abc import Iterable
from dataclasses import dataclass


@dataclass(frozen=True, order=True, slots=True)
class LineRange:
    """An inclusive, 1-based range of lines in one file."""

    start: int
    end: int

    def __post_init__(self) -> None:
        if self.start < 1 or self.end < self.start:
            raise ValueError(f"bad line range [{self.start}, {self.end}]")

    def __len__(self) -> int:
        return self.end - self.start + 1

    def overlaps(self, other: "LineRange") -> bool:
        """True when the two ranges share at least one line."""
        return self.start <= other.end and other.start <= self.end

    def intersection(self, other: "LineRange") -> "LineRange | None":
        """The lines the two ranges share, `None` when they share none."""
        if not self.overlaps(other):
            return None
        return LineRange(max(self.start, other.start), min(self.end, other.end))

    def contains(self, other: "LineRange") -> bool:
        """True when `other` lies wholly inside this range."""
        return self.start <= other.start and other.end <= self.end

    def to_list(self) -> list[int]:
        """The `[start, end]` form the findings JSON uses."""
        return [self.start, self.end]


def overlaps_any(target: LineRange, ranges: Iterable[LineRange]) -> bool:
    """True when `target` shares a line with any of `ranges`."""
    return any(target.overlaps(r) for r in ranges)


def merge_ranges(ranges: Iterable[LineRange]) -> tuple[LineRange, ...]:
    """Sort and merge ranges that overlap or touch, e.g. [1-3, 4-6, 9-9] -> [1-6, 9-9]."""
    merged: list[LineRange] = []
    for r in sorted(ranges):
        if merged and r.start <= merged[-1].end + 1:
            last = merged[-1]
            merged[-1] = LineRange(last.start, max(last.end, r.end))
        else:
            merged.append(r)
    return tuple(merged)
