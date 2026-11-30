"""The sweep's deliberate-copies filter: leaves out pairs the target repository declares
deliberate (ADR-0015, decision 5; spec A6).

A pair is left out when its two units' files match two different globs of one
`DeliberateCopy` entry (`covers`). The member on the far side of that pair leaves the group
with it, and a group with no pair left is dropped. Each entry counts the pairs it left out
and the groups it dropped; a pair two entries cover counts for the first.
"""

from collections.abc import Sequence

from yotadiff.model import CandidateGroup, DeliberateCopy, DeliberateCount, Pair


def deliberate(
    groups: Sequence[CandidateGroup], entries: Sequence[DeliberateCopy]
) -> tuple[tuple[CandidateGroup, ...], tuple[DeliberateCount, ...]]:
    """The groups with the declared deliberate pairs left out, in queue order, and one count
    per entry, in the entries' order.

    A group that loses a pair loses its far member too (`CandidateGroup.without`).
    """
    pairs_of = [0] * len(entries)
    groups_of = [0] * len(entries)
    kept: list[CandidateGroup] = []
    for g in groups:
        dropped: list[Pair] = []
        hit: set[int] = set()
        for p in g.pairs:
            n = next((i for i, e in enumerate(entries) if e.covers(p.new.file, p.match.file)), None)
            if n is not None:
                dropped.append(p)
                pairs_of[n] += 1
                hit.add(n)
        rest = g.without(dropped)
        if rest is None:
            for n in hit:
                groups_of[n] += 1
        else:
            kept.append(rest)
    counts = tuple(DeliberateCount(e, pairs_of[n], groups_of[n]) for n, e in enumerate(entries))
    return tuple(sorted(kept, key=lambda g: g.rank)), counts
