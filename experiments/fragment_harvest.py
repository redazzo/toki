"""Harvests real copied fragments from a public target, with no model and no judge.

    uv run python -m experiments.fragment_harvest --target NAME [--config FILE] [--out FILE]
        [--counts]

A duplication is an equal normalised run of statements in two functions that is not a whole
unit on both sides; an edited candidate is two equal runs with a few unequal statements
between them. The rules, the output and the targets: `experiments/README.md`, "Fragment
harvest".
"""

import argparse
import random
from collections import Counter, defaultdict
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any

from experiments.common import SEED, config_arg, emit, load_target_units
from experiments.hash_match import size
from experiments.statement_runs import prepare_runs, statement_runs
from experiments.target import REPO_ROOT, TARGETS, Target
from toki.model import (
    Config,
    Level,
    LineRange,
    TokenKind,
    Unit,
    components,
    path_excluded,
    tokens_in,
    under_root,
)

RUN = 4  # statements in a seed run of a duplication
NODES = 20  # named nodes a duplication, or an edited candidate's two parts, must reach
EDIT_RUN = 2  # statements in each equal part of an edited candidate, at least
EDIT_GAP = 2  # unequal statements between the parts of an edited candidate, on either side
PER_FILE_PAIR = 2  # duplications (and edited candidates) kept per file pair, by seed
# Mirrored or generated trees left out of a target's harvest (D1).
EXCLUDE: dict[str, tuple[str, ...]] = {
    # The per-database driver mirror and the codemods' per-transform template.
    "typeorm": ("packages/typeorm/src/driver/**", "packages/codemod/src/transforms/**"),
}
# The kinds of the headers the parser gives a compound statement (`ts_parser._statements`).
HEADERS = frozenset(
    ("if_statement", "for_statement", "for_in_statement", "while_statement", "switch_statement",
     "catch_clause", "switch_case", "switch_default")
)  # fmt: skip
OPEN, CLOSE = frozenset({"{", "(", "[", "${"}), frozenset("})]")
Doc = dict[str, Any]


@dataclass(frozen=True, slots=True)
class Side:
    """Statements `start` to `end` (exclusive) of a function."""

    function: Unit
    start: int
    end: int

    @property
    def lines(self) -> LineRange:
        st = self.function.statements[self.start : self.end]
        return LineRange(st[0].lines.start, max(s.lines.end for s in st))

    @property
    def code(self) -> str:
        st = self.function.statements
        return self.function.code[st[self.start].start : st[self.end - 1].end]

    @property
    def nodes(self) -> int:
        return sum(s.nodes or 0 for s in self.function.statements[self.start : self.end])

    @property
    def balanced(self) -> bool:
        """True when every bracket the side opens it also closes and it does not end on a
        compound statement's header (nor hold a `do` loop's trailing one), so its lines are
        whole statements; a run can start or end inside a block, since the parser flattens
        a compound statement into its header and its body's statements."""
        st = self.function.statements
        kinds = [s.kind for s in st[self.start : self.end]]
        if kinds[-1] in HEADERS or "do_statement" in kinds:
            return False
        depth = 0
        for t in tokens_in(self.function, st[self.start].start, st[self.end - 1].end):
            if t.kind is TokenKind.OTHER and t.text in OPEN | CLOSE:
                depth += 1 if t.text in OPEN else -1
                if depth < 0:
                    return False
        return depth == 0

    def whole(self, config: Config) -> bool:
        """True when the side is its function's whole body and the function passes F4, so v1
        already compares it as a unit."""
        f = self.function
        return self.start == 0 and self.end == len(f.statements) and not config.is_noise(f)

    def overlaps(self, other: "Side") -> bool:
        return self.start < other.end and other.start < self.end

    def to_dict(self, config: Config) -> Doc:
        f = self.function
        return {"file": f.file, "function": f.symbol, "function_lines": f.lines.to_list(),
                "lines": self.lines.to_list(), "statements": [self.start, self.end],
                "whole": self.whole(config), "code": self.code}  # fmt: skip


@dataclass(frozen=True, slots=True)
class Match:
    """Equal code on two sides (for an edited candidate, equal but for its gap), `a`'s
    function first by id."""

    a: Side
    b: Side

    @property
    def file_pair(self) -> tuple[str, str]:
        x, y = sorted((self.a.function.file, self.b.function.file))
        return x, y

    def shape(self, config: Config) -> str | None:
        """`run` when whole on neither side, `inline` on one, None on both (dropped)."""
        whole = self.a.whole(config) + self.b.whole(config)
        return {0: "run", 1: "inline"}.get(whole)

    def form(self) -> str:
        """`verbatim` when the non-blank lines match ignoring indentation, else `renamed`."""

        def lines(s: Side) -> list[str]:
            return [t for t in (line.strip() for line in s.code.splitlines()) if t]

        return "verbatim" if lines(self.a) == lines(self.b) else "renamed"


def in_scope(units: Iterable[Unit], config: Config, exclude: Sequence[str]) -> list[Unit]:
    """The functions under a source root at any depth, outside `exclude`, with a run's
    statements, sorted by id."""
    return sorted(
        (u for u in units
         if u.level is Level.FUNCTION and len(u.statements) >= EDIT_RUN * 2
         and under_root(u.file, config.source_roots) is not None
         and not path_excluded(u.file, tuple(exclude))),
        key=lambda u: u.id,
    )  # fmt: skip


def run_fingerprints(f: Unit, n: int, config: Config) -> list[str]:
    """The fingerprint of each run of `n` statements of `f`, by its first statement."""
    runs = prepare_runs(statement_runs(f, n), config)
    return [str(r.fingerprint) for r in runs]


def fingerprint(side: Side, config: Config) -> str:
    """The normalised fingerprint of one side's statements."""
    f = side.function
    # The function cut to the side's statements has one run of their length: the side.
    cut = replace(f, statements=f.statements[side.start : side.end])
    (run,) = statement_runs(cut, side.end - side.start)
    return str(prepare_runs([run], config)[0].fingerprint)


def chains(functions: Sequence[Unit], n: int, config: Config) -> dict[tuple[int, int], list[Match]]:
    """Per pair of functions (indices into `functions`), the maximal equal runs of `n` or more
    statements: equal `n`-runs at consecutive starts on both sides merged, then cut back from
    the end until the whole run is equal (renaming must be consistent over all of it)."""
    table: dict[str, list[tuple[int, int]]] = defaultdict(list)
    for fi, f in enumerate(functions):
        for i, fp in enumerate(run_fingerprints(f, n, config)):
            table[fp].append((fi, i))
    starts: dict[tuple[int, int], set[tuple[int, int]]] = defaultdict(set)
    for hits in table.values():
        for x, (fa, i) in enumerate(hits):
            for fb, j in hits[x + 1 :]:
                if fa != fb:
                    starts[(fa, fb)].add((i, j))
    out: dict[tuple[int, int], list[Match]] = {}
    for (fa, fb), found in starts.items():
        ms = []
        for i, j in sorted(found):
            if (i - 1, j - 1) in found:
                continue
            k = 1
            while (i + k, j + k) in found:
                k += 1
            a, b = functions[fa], functions[fb]
            for end in range(k - 1 + n, n - 1, -1):
                m = Match(Side(a, i, i + end), Side(b, j, j + end))
                if end == n or fingerprint(m.a, config) == fingerprint(m.b, config):
                    ms.append(m)
                    break
        out[(fa, fb)] = ms
    return out


def trimmed(m: Match, least: int = RUN) -> Match | None:
    """The longest part of an equal run that is whole statements on both sides (`balanced`),
    the earliest on a tie; None when no such part has `least` statements."""
    n = m.a.end - m.a.start
    for length in range(n, least - 1, -1):
        for off in range(n - length + 1):
            a = Side(m.a.function, m.a.start + off, m.a.start + off + length)
            b = Side(m.b.function, m.b.start + off, m.b.start + off + length)
            if a.balanced and b.balanced:
                return Match(a, b)
    return None


def whole_runs(ms: Iterable[Match], least: int) -> list[Match]:
    """Each of `ms` trimmed to whole statements (`trimmed`), those with `least` left."""
    return [t for t in (trimmed(m, least) for m in ms) if t is not None]


def longest_first(ms: Iterable[Match]) -> list[Match]:
    """The matches of one function pair that overlap no longer one on either side."""
    kept: list[Match] = []
    for m in sorted(ms, key=lambda m: (-(m.a.end - m.a.start), m.a.start, m.b.start)):
        if not any(m.a.overlaps(k.a) or m.b.overlaps(k.b) for k in kept):
            kept.append(m)
    return kept


def edited(runs: Sequence[Match]) -> list[Match]:
    """D3's edited candidates of one function pair from its equal `EDIT_RUN`-runs: two in
    order on both sides, at most `EDIT_GAP` unequal statements between them on either side
    and at least one in all, `NODES` together."""
    out = []
    for p in runs:
        for q in runs:
            gap_a, gap_b = q.a.start - p.a.end, q.b.start - p.b.end
            if (0 <= gap_a <= EDIT_GAP and 0 <= gap_b <= EDIT_GAP and gap_a + gap_b > 0
                    and p.a.nodes + q.a.nodes >= NODES):  # fmt: skip
                a, b = p.a.function, p.b.function
                out.append(Match(Side(a, p.a.start, q.a.end), Side(b, p.b.start, q.b.end)))
    return out


def cap(ms: Sequence[Match], rng: random.Random) -> list[Match]:
    """At most `PER_FILE_PAIR` matches per file pair, drawn by `rng`, in their order."""
    by_pair: dict[tuple[str, str], list[int]] = defaultdict(list)
    for x, m in enumerate(ms):
        by_pair[m.file_pair].append(x)
    kept = {x for key in sorted(by_pair) for x in _draw(by_pair[key], rng)}
    return [m for x, m in enumerate(ms) if x in kept]


def _draw(xs: list[int], rng: random.Random) -> list[int]:
    return xs if len(xs) <= PER_FILE_PAIR else rng.sample(xs, PER_FILE_PAIR)


def sharing_function(sides: Sequence[tuple[Side, Side]]) -> list[list[int]]:
    """The groups of `sides`, as sorted indexes in order of their first: two entries that
    share a function, directly or through others, are in one group (D2)."""
    by_function: dict[str, list[int]] = defaultdict(list)
    for x, (a, b) in enumerate(sides):
        by_function[a.function.id].append(x)
        by_function[b.function.id].append(x)
    return components([(xs[0], y) for xs in by_function.values() for y in xs])


def groups(ms: Sequence[Match]) -> list[int]:
    """Each match's group: matches that share a function are one group (D2)."""
    comps = sharing_function([(m.a, m.b) for m in ms])
    group = {x: g for g, comp in enumerate(comps) for x in comp}
    return [group[x] for x in range(len(ms))]


def dir_pairs(ms: Sequence[Match], top: int = 10) -> list[Doc]:
    """The directory pairs that give the most matches (a mirrored tree shows here)."""
    count = Counter(
        tuple(sorted(s.function.file.rsplit("/", 1)[0] for s in (m.a, m.b))) for m in ms
    )
    return [{"dirs": list(k), "matches": n} for k, n in count.most_common(top)]


def harvest(target: Target, config: Config, units: Iterable[Unit]) -> Doc:
    """The harvest of one target's units: counts, directory pairs, duplications, edited."""
    exclude = EXCLUDE.get(target.name, ())
    functions = in_scope(units, config, exclude)
    for f in functions:
        size(f)  # refuses statements without a node count
    rng = random.Random(SEED)
    runs = list(chains(functions, RUN, config).values())
    whole = [whole_runs(ms, RUN) for ms in runs]
    found = [m for ms in whole for m in longest_first(ms) if m.a.nodes >= NODES]
    dups = [m for m in found if m.shape(config)]
    capped = cap(dups, rng)
    by_pair: dict[tuple[str, str], list[Match]] = defaultdict(list)
    for m in found:
        by_pair[(m.a.function.id, m.b.function.id)].append(m)
    eds = [
        m
        for parts in chains(functions, EDIT_RUN, config).values()
        for m in longest_first(edited(whole_runs(parts, EDIT_RUN)))
        if m.shape(config)
        and m.a.balanced
        and m.b.balanced
        and not any(
            d.a.overlaps(m.a) or d.b.overlaps(m.b)
            for d in by_pair[(m.a.function.id, m.b.function.id)]
        )
    ]
    eds_capped = cap(eds, rng)
    dup_groups, ed_groups = groups(capped), groups(eds_capped)
    counts = {
        "functions": len(functions),
        "runs": sum(map(len, runs)),
        "not_whole_statements": sum(map(len, runs)) - sum(map(len, whole)),
        "found": len(found),
        "whole_both": len(found) - len(dups),
        "before_cap": len(dups),
        "duplications": len(capped),
        "groups": len(set(dup_groups)),
        "shape": dict(Counter(str(m.shape(config)) for m in capped)),
        "form": dict(Counter(m.form() for m in capped)),
        "same_file": sum(m.file_pair[0] == m.file_pair[1] for m in capped),
        "edited_before_cap": len(eds),
        "edited": len(eds_capped),
        "edited_groups": len(set(ed_groups)),
    }
    return {
        "target": target.to_dict(),
        "script": "experiments/fragment_harvest.py",
        "seed": SEED,
        "rules": {"run": RUN, "nodes": NODES, "edit_run": EDIT_RUN, "edit_gap": EDIT_GAP,
                  "per_file_pair": PER_FILE_PAIR, "roots": list(config.source_roots)},
        "exclude": list(exclude),
        "counts": counts,
        "dir_pairs": dir_pairs(dups),
        "duplications": [_doc(f"d{x:03}", m, g, config) for x, (m, g) in
                         enumerate(zip(capped, dup_groups, strict=True))],
        "edited": [_doc(f"e{x:03}", m, g, config) for x, (m, g) in
                   enumerate(zip(eds_capped, ed_groups, strict=True))],
    }  # fmt: skip


def _doc(id_: str, m: Match, group: int, config: Config) -> Doc:
    return {"id": id_, "group": group, "shape": m.shape(config), "form": m.form(),
            "same_file": m.file_pair[0] == m.file_pair[1],
            "statements": m.a.end - m.a.start, "nodes": m.a.nodes,
            "a": m.a.to_dict(config), "b": m.b.to_dict(config)}  # fmt: skip


def main(argv: Sequence[str] | None = None) -> int:
    a = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    a.add_argument("--target", required=True, choices=sorted(TARGETS))
    a.add_argument("--config", type=Path, default=REPO_ROOT / "src/toki/configs/v1.toml")
    a.add_argument("--out", type=Path, help="write the candidates JSON here (default: stdout)")
    a.add_argument("--counts", action="store_true", help="leave out the candidates themselves")
    args = a.parse_args(argv)
    config = config_arg(args.config)
    target = TARGETS[args.target]
    doc = harvest(target, config, load_target_units(config, target)[1])
    doc["config"] = config.version
    if args.counts:
        del doc["duplications"], doc["edited"]
    emit(doc, args.out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
