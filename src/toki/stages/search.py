"""Stage 4: find candidate matches for the diff's units (spec stage 4, F3; ADR-0036).

Each new or modified unit is searched against the index at its own level (a function
against functions, a sub-block against sub-blocks) and against the diff's other units at that
level, so two new near-duplicates in one diff are caught too. Excluded ids (pre-change
versions of modified units, deleted and moved units) are handed to the index, which drops
them before ranking, so they never take a top-k slot (F3).

Vectors come from stage 3 transformed and L2-normalised, so every score here is a cosine.

With hash proof on (`Config.hash_min_nodes` above 0), each diff run is also looked up by its
fingerprint through the `Store`: equal runs prove their two functions a copy, whatever their
cosine (a proven pair, ADR-0036).
"""

from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, field, replace

import numpy as np

from toki.model import (
    EXISTING_KEPT,
    REBUILD,
    UNIT_LEVELS,
    Change,
    Company,
    CompanyBasis,
    Config,
    Existing,
    Level,
    LineRange,
    MatchedRange,
    Member,
    Pair,
    Proof,
    ProofForm,
    RangeSource,
    Scores,
    StageError,
    StatementRun,
    Token,
    Unit,
    Vector,
    callees,
    function_of,
    module_of,
    raw_fingerprint,
    short_name,
    statement_runs,
    with_vectors,
)
from toki.ports import Store, VectorIndex

_STAGE = "search"
# How far a row's length may stray from 1 before the vectors are taken as unnormalised.
_NORM_TOLERANCE = 1e-3


def search(
    units: Sequence[Unit],
    vectors: Vector,
    excluded: frozenset[str],
    index: VectorIndex,
    store: Store,
    config: Config,
) -> tuple[Pair, ...]:
    """Candidate pairs: for each unit, its best `config.top_k` matches by cosine, and with hash
    proof on, its proven pairs.

    `vectors` holds one row per unit with a vector (`with_vectors(units)`: stage 3's output;
    hash-only units have none), `excluded` the index ids never to match (`DiffUnits.excluded`).
    A unit's candidates are the index units of its level not in `excluded`, and the other
    units in `units` of its level, less any in the same file whose lines overlap it (a block
    and a block nested in it). Candidates scoring below `config.embedding_threshold` are
    dropped. A pair of two diff units is kept once, with the earlier unit as `new`, unless
    only the later one is `added`: then it is `new`. Pairs are grouped by the unit whose
    search found them, in unit order, best first within a group. Proven pairs follow
    (`_hash_pairs`); one of the same two units as a cosine pair is merged into it instead.
    Each pair carries its `Company`: for a cosine pair the new unit's other candidates, for
    a proven pair the functions that share its run. Each function pair whose sides both have
    a vector carries its `Existing` candidates (`_with_existing`).

    Raises `StageError` when `vectors` does not match the units with a vector or is not unit
    length, or when the index or the store's runs name a unit the store does not hold. A
    failing store raises its `AdapterError` (the pipeline fails open, N6).
    """
    embedded = with_vectors(units)
    _check_rows(vectors, embedded)
    pairs, hits = _cosine_pairs(embedded, vectors, excluded, index, store, config)
    rows = {u.id: vectors[i] for i, u in enumerate(embedded)}
    if config.hash_min_nodes:
        pairs = _merged(pairs, _hash_pairs(units, rows, excluded, index, store, config))
    return _with_existing(pairs, hits, rows, excluded, index, store, config)


# A diff function's index hits at or above the cut: unit id to score.
type _Hits = Mapping[str, Mapping[str, float]]


def _cosine_pairs(
    units: Sequence[Unit],
    vectors: Vector,
    excluded: frozenset[str],
    index: VectorIndex,
    store: Store,
    config: Config,
) -> tuple[tuple[Pair, ...], _Hits]:
    """The cosine pairs, and each diff function's index hits at or above the cut (by id),
    which `_with_existing` needs for proven pairs too."""
    if not units:
        return (), {}
    candidates: dict[int, list[tuple[float, str | int]]] = {}
    function_hits: dict[str, dict[str, float]] = {}
    for level in UNIT_LEVELS:
        at_level = [i for i, u in enumerate(units) if u.level is level]
        if not at_level:
            continue
        queries = vectors[at_level]
        hits = index.search(level, queries, config.top_k, excluded)
        among = queries @ queries.T
        for row, i in enumerate(at_level):
            if level is Level.FUNCTION:
                function_hits[units[i].id] = {
                    h.unit_id: h.score for h in hits[row] if h.score >= config.embedding_threshold
                }
            ranked: list[tuple[float, str | int]] = [(h.score, h.unit_id) for h in hits[row]]
            ranked += [
                (float(among[row, col]), j)
                for col, j in enumerate(at_level)
                if j != i and not _overlap(units[i], units[j])
            ]
            ranked.sort(key=lambda c: c[0], reverse=True)
            top = ranked[: config.top_k]
            candidates[i] = [c for c in top if c[0] >= config.embedding_threshold]
    stored = _stored((c for cs in candidates.values() for _, c in cs if isinstance(c, str)), store)
    order = {u.id: i for i, u in enumerate(units)}

    def company(new: Unit, match: Unit) -> Company:
        mine = candidates[order[new.id]]
        others = (units[c] if isinstance(c, int) else stored[c] for _, c in mine)
        members = tuple(_member(o, config) for o in others if o.id != match.id)
        at_least = len(mine) >= config.top_k
        return Company(CompanyBasis.HITS, members, at_least, new=_member(new, config))

    pairs: list[Pair] = []
    seen: set[tuple[int, int]] = set()
    for i in sorted(candidates):
        for score, c in candidates[i]:
            if isinstance(c, int):
                key = (min(i, c), max(i, c))
                if key in seen:
                    continue
                seen.add(key)
                new, match = _in_diff_order(units[key[0]], units[key[1]])
            else:
                new, match = units[i], stored[c]
            scores = Scores(embedding_cosine=score)
            pairs.append(Pair(new, match, scores, company=company(new, match)))
    return tuple(pairs), function_hits


def _with_existing(
    pairs: Sequence[Pair],
    hits: _Hits,
    rows: Mapping[str, Vector],
    excluded: frozenset[str],
    index: VectorIndex,
    store: Store,
    config: Config,
) -> tuple[Pair, ...]:
    """`pairs`, each function pair whose sides both have a vector given its `Existing`
    candidates (the abstractions design, 2.2 and stage 2): the new unit's index hits that
    one search on the match's vector also finds at or above the cut, less the two sides,
    the members of a proven pair's bucket (more copies of the run, not a helper), and any
    function both sides call by name (`callees`). Nearest the new unit first, ties by id,
    at most `EXISTING_KEPT`. A block pair keeps `None` (its neighbour is a block, which
    nothing calls or imports), as does a pair with a hash-only side.

    One batched search for every such pair, not-similar ones included. The port takes one
    `exclude` for every row, so it excludes only `excluded` and asks for two more hits than
    `config.top_k`; each row drops its own two sides, so one pair's match stays a candidate
    for another.
    """
    wanted = [i for i, p in enumerate(pairs) if p.new.level is Level.FUNCTION and p.new.id in rows]
    held = _vectors_of([pairs[i].match for i in wanted], rows, index)
    asked = [(i, held[pairs[i].match.id]) for i in wanted if pairs[i].match.id in held]
    if not asked:
        return tuple(pairs)
    queries = np.stack([v for _, v in asked])
    found = index.search(Level.FUNCTION, queries, config.top_k + 2, excluded)
    near: dict[int, list[tuple[str, float, float]]] = {}  # pair -> (id, to new, to match)
    for (i, _), row in zip(asked, found, strict=True):
        p, mine = pairs[i], hits.get(pairs[i].new.id, {})
        near[i] = [
            (h.unit_id, mine[h.unit_id], h.score)
            for h in row
            if h.unit_id in mine
            and h.unit_id not in (p.new.id, p.match.id)
            and h.score >= config.embedding_threshold
        ]
    stored = _stored((uid for cs in near.values() for uid, _, _ in cs), store)
    calls: dict[str, frozenset[str]] = {}
    for i in near:
        for side in (pairs[i].new, pairs[i].match):
            if side.id not in calls:
                calls[side.id] = callees(side)
    out = list(pairs)
    for i, cs in near.items():
        p = pairs[i]
        company = () if p.company is None else tuple(m.unit for m in p.company.members)
        bucket = company if p.company and p.company.basis is CompanyBasis.RUN else ()
        called = calls[p.new.id] & calls[p.match.id]
        kept = [
            Existing(stored[uid].ref, to_new, to_match, stored[uid].ref in company)
            for uid, to_new, to_match in sorted(cs, key=lambda c: (-c[1], c[0]))
            if stored[uid].ref not in bucket and short_name(stored[uid]) not in called
        ]
        out[i] = replace(p, existing=tuple(kept[:EXISTING_KEPT]))
    return tuple(out)


def _member(unit: Unit, config: Config) -> Member:
    """`unit` as a member of a pair's company."""
    return Member(unit.ref, module_of(unit.file, config.source_roots), unit.change is not None)


def _in_diff_order(first: Unit, second: Unit) -> tuple[Unit, Unit]:
    """Two diff units, `first` earlier in the diff, as (new, match): `first` is `new` unless
    it is `modified` and `second` is `added`. The added unit is the new copy: the finding
    names it as the new side, not the existing unit it duplicates."""
    if first.change is Change.MODIFIED and second.change is Change.ADDED:
        return second, first
    return first, second


# A statement run and the unit whose statements it is (the function, or a sub-block of it).
type _Held = tuple[Unit, StatementRun]
# Two equal runs: the diff function's and the other function's.
type _Equal = tuple[StatementRun, StatementRun]


@dataclass(slots=True)
class _Match:
    """One candidate function of a diff function: its equal runs, (diff run, its run) to the
    units that hold them (the first seen), and the largest bucket it was in: its functions
    (`unit` among them) and the run they share, on the diff function and on `unit`."""

    unit: Unit
    equal: dict[_Equal, tuple[Unit, Unit]] = field(default_factory=dict)
    bucket: tuple[Unit, ...] = ()
    run: MatchedRange | None = None


def _hash_pairs(
    units: Sequence[Unit],
    rows: Mapping[str, Vector],
    excluded: frozenset[str],
    index: VectorIndex,
    store: Store,
    config: Config,
) -> list[Pair]:
    """The proven pairs of the diff's units (ADR-0036, decisions 6 to 8), in diff unit order.

    A run at or above `config.hash_min_nodes` named nodes belongs to its unit's function (a
    sub-block's run to the function it sits in), or to the unit itself when that function is
    not at hand (it did not pass `prepare`, or is not stored). Each diff function's runs are
    looked up by fingerprint among the index's runs and the other diff functions' runs. A run
    of a unit or function in `excluded` never pairs, nor do two diff functions in the same
    file whose lines overlap. A `modified` function skips a fingerprint its base version
    (the excluded unit of the same file, symbol and level) already had (D13). From each
    fingerprint's bucket of other functions it takes the nearest (`_nearness`: an indexed
    function first); then at most
    `config.hash_max_pairs` of those, largest run first. A pair holds the equal runs between
    its two functions as ranges (`_regions`), and is kept once for two diff functions.
    """
    floor = config.hash_min_nodes
    in_diff = {u.id: u for u in units}
    diff: dict[str, list[tuple[Unit, _Held]]] = {}  # fingerprint -> (function, held run)
    own: dict[str, dict[str, list[_Held]]] = {}  # function id -> fingerprint -> its runs
    for u in units:
        owner = in_diff.get(function_of(u), u)
        for run in u.runs:
            if run.nodes >= floor:
                diff.setdefault(run.fingerprint, []).append((owner, (u, run)))
                own.setdefault(owner.id, {}).setdefault(run.fingerprint, []).append((u, run))
    if not diff:
        return []
    found = store.runs_by_fingerprint(diff)
    holders = _stored((uid for entries in found.values() for uid, _ in entries), store)
    parents = {function_of(u) for u in holders.values()} - holders.keys()
    stored = {**holders, **store.get_units(parents)}
    indexed: dict[str, list[tuple[Unit, _Held]]] = {}
    based: dict[str, set[str]] = {}  # fingerprint -> excluded ids that hold it
    for fp, entries in found.items():
        for uid, run in entries:
            fn = function_of(holders[uid])
            if uid in excluded or fn in excluded:
                based.setdefault(fp, set()).update((uid, fn))
            elif run.nodes >= floor:
                held = (holders[uid], run)
                indexed.setdefault(fp, []).append((stored.get(fn, holders[uid]), held))
    order = {uid: i for i, uid in enumerate(in_diff)}
    pairs: list[Pair] = []
    seen: set[frozenset[str]] = set()
    position = {fp: i for i, fp in enumerate(diff)}
    for fn_id in dict.fromkeys(o.id for at_fp in diff.values() for o, _ in at_fp):
        new = in_diff[fn_id]
        mine = {fp: own[fn_id][fp] for fp in sorted(own[fn_id], key=position.__getitem__)}
        matches = _matches(new, mine, diff, indexed, based, config)
        kept = [m for m in matches if frozenset((new.id, m.unit.id)) not in seen]
        kept.sort(key=lambda m: (-max(d.nodes for d, _ in m.equal), m.unit.id))
        for m in kept[: config.hash_max_pairs]:
            seen.add(frozenset((new.id, m.unit.id)))
            pairs.append(_proven(new, m, order, rows, index, config))
    return pairs


def _matches(
    new: Unit,
    mine: Mapping[str, Sequence[_Held]],
    diff: Mapping[str, Sequence[tuple[Unit, _Held]]],
    indexed: Mapping[str, Sequence[tuple[Unit, _Held]]],
    based: Mapping[str, set[str]],
    config: Config,
) -> list[_Match]:
    """The functions `new` may pair with by hash: the nearest of each fingerprint's bucket,
    each with every equal run it has with `new`, before the cap. `mine` holds `new`'s own
    runs by fingerprint, in `diff`'s order."""
    matches: dict[str, _Match] = {}
    picked: set[str] = set()
    nearness = _nearness(new, config)
    for fp, own in mine.items():
        if _base_had(new, based.get(fp, ())):
            continue
        others = [
            (o, held)
            for o, held in [*indexed.get(fp, ()), *diff[fp]]
            if o.id != new.id and not _nested(o, new)
        ]
        bucket = {o.id: o for o, _ in others}
        members = tuple(bucket.values())
        for o, (hc, c) in others:
            m = matches.setdefault(o.id, _Match(o))
            for hd, d in own:
                m.equal.setdefault((d, c), (hd, hc))
            if len(members) > len(m.bucket):
                m.bucket, m.run = members, MatchedRange(own[0][1].lines, c.lines)
        if bucket:
            picked.add(min(bucket.values(), key=nearness).id)
    return [m for uid, m in matches.items() if uid in picked]


def _proven(
    new: Unit,
    m: _Match,
    order: Mapping[str, int],
    rows: Mapping[str, Vector],
    index: VectorIndex,
    config: Config,
) -> Pair:
    """The proven pair of `new` and `m`'s function: the diff unit earlier in the diff is `new`
    for two diff functions, unless only the later one is `added` (as for cosine pairs). Its
    company is `m`'s bucket seen from the pair's new unit, nearest to it first (`_nearness`).
    When that is `m`'s function, `new` takes its place in the bucket, and a diff function
    nested in it leaves (the overlap rule, as `_matches` applied it to `new`); the proof's
    bucket counts the same set. A diff function the rule kept out for `new` stays out."""
    stretches = _stretches(m.equal)
    proof = _proof(m, stretches)
    ranges = _regions(stretches, proof.region)
    first, second = new, m.unit
    if second.change is not None:
        first, second = _in_diff_order(*sorted((new, second), key=lambda u: order[u.id]))
    run, bucket = m.run, m.bucket
    if first is not new:
        ranges, proof = _flipped(ranges, proof)
        run = None if run is None else run.reversed()
        bucket = (new, *(u for u in bucket if u.id != first.id and not _nested(u, first)))
        proof = replace(proof, bucket=len(bucket))
    members = tuple(_member(u, config) for u in sorted(bucket, key=_nearness(first, config)))
    company = Company(CompanyBasis.RUN, members, run=run, new=_member(first, config))
    return Pair(
        new=first,
        match=second,
        scores=Scores(embedding_cosine=_cosine(first, second, rows, index)),
        matched_ranges=ranges,
        ranges_source=RangeSource.PROOF,
        proof=proof,
        company=company,
    )


def _stretches(equal: Iterable[_Equal]) -> list[list[_Equal]]:
    """The equal runs in stretches: runs at one line offset, each overlapping the stretch so
    far on both sides, so no line between two runs of a stretch is outside every run of it.
    Two equal runs with other code between them are two stretches. Each in line order."""
    out: list[list[_Equal]] = []
    offset, end = 0, (0, 0)
    for d, c in sorted(
        equal, key=lambda e: (e[0].lines.start - e[1].lines.start, e[0].lines, e[1].lines)
    ):
        here = d.lines.start - c.lines.start
        if out and here == offset and d.lines.start <= end[0] and c.lines.start <= end[1]:
            out[-1].append((d, c))
            end = (max(end[0], d.lines.end), max(end[1], c.lines.end))
            continue
        out.append([(d, c)])
        offset, end = here, (d.lines.end, c.lines.end)
    return out


def _span(stretch: Sequence[_Equal]) -> MatchedRange:
    """A stretch's lines on each side, from its first run's start to its last run's end."""
    return MatchedRange(
        LineRange(min(d.lines.start for d, _ in stretch), max(d.lines.end for d, _ in stretch)),
        LineRange(min(c.lines.start for _, c in stretch), max(c.lines.end for _, c in stretch)),
    )


def _regions(stretches: Iterable[Sequence[_Equal]], told: MatchedRange) -> tuple[MatchedRange, ...]:
    """A proven pair's ranges: one a stretch, less one whose new-side lines lie inside another
    kept range's (code of same-shaped statements pairs each run with each, one stretch a line
    offset), keeping `told` (the proof's region) and then the widest first. In order of the
    new unit's lines."""
    spans = sorted(
        {_span(s) for s in stretches} - {told},
        key=lambda r: (-len(r.new), r.new.start, r.match.start),
    )
    kept = [told]
    for r in spans:
        if not any(k.new.contains(r.new) for k in kept):
            kept.append(r)
    return tuple(sorted(kept, key=lambda r: (r.new.start, r.match.start)))


def _proof(m: _Match, stretches: Iterable[Sequence[_Equal]]) -> Proof:
    """The proof of `m` for its diff function: the region a proven finding points at (`Proof`), the
    stretch holding the largest equal run (most named nodes, then the first). Its form and
    the differing tokens are those of that stretch's runs alone."""
    largest = min(m.equal, key=lambda e: (-e[0].nodes, e[0].lines.start, e[1].lines.start))
    told = next(s for s in stretches if largest in s)
    differs: list[tuple[str, str]] = []
    for d, c in told:
        hd, hc = m.equal[(d, c)]
        mine, theirs = _run_tokens(hd, d), _run_tokens(hc, c)
        if mine is None or theirs is None:
            continue
        for a, b in zip(mine, theirs, strict=True):
            if a.text != b.text and (a.text, b.text) not in differs:
                differs.append((a.text, b.text))
    verbatim = all(d.raw == c.raw for d, c in told)
    form = ProofForm.VERBATIM if verbatim else ProofForm.RENAMED
    return Proof(form, len(m.bucket), _span(told), tuple(differs))


def _run_tokens(unit: Unit, run: StatementRun) -> tuple[Token, ...] | None:
    """The tokens of `run`: `RUN_LENGTH` of `unit`'s statements from the run's first line whose
    token texts hash as the run's do, or `None` when `unit` has no such statements. The
    differing tokens are reported beside the proof, not part of it, so a run without them
    adds none rather than fail the check."""
    for window, tokens in statement_runs(unit):
        if window[0].lines.start == run.lines.start and raw_fingerprint(tokens) == run.raw:
            return tokens
    return None


def _base_had(unit: Unit, based: Iterable[str]) -> bool:
    """Whether `unit` is `modified` and its base version, an excluded id of its file, symbol
    and level, is among `based` (D13: the copy was already there)."""
    if unit.change is not Change.MODIFIED:
        return False
    return any(i.startswith(unit.id_prefix) for i in based)


def _nearness(new: Unit, config: Config) -> Callable[[Unit], tuple[bool, bool, int, str, str]]:
    """The sort key of a bucket member of `new`'s, nearest first: an indexed function before
    another diff function, so the existing original is named rather than a second new copy;
    then the same module (F14 fallback), then the most directories shared with `new`, then
    by path and id (ADR-0036, decision 8)."""
    roots = config.source_roots
    module, a = module_of(new.file, roots), new.file.split("/")[:-1]

    def key(other: Unit) -> tuple[bool, bool, int, str, str]:
        same = module_of(other.file, roots) == module
        b = other.file.split("/")[:-1]
        shared = next(
            (i for i, (x, y) in enumerate(zip(a, b, strict=False)) if x != y), min(len(a), len(b))
        )
        return (other.change is not None, not same, -shared, other.file, other.id)

    return key


def _cosine(a: Unit, b: Unit, rows: Mapping[str, Vector], index: VectorIndex) -> float | None:
    """The cosine of two units' stage 3 vectors, or `None` when either has none (a hash-only
    unit; ADR-0036, decision 7)."""
    va, vb = _vector_of(a, rows, index), _vector_of(b, rows, index)
    if va is None or vb is None:
        return None
    return float(va @ vb)


def _vector_of(unit: Unit, rows: Mapping[str, Vector], index: VectorIndex) -> Vector | None:
    return _vectors_of([unit], rows, index).get(unit.id)


def _vectors_of(
    units: Iterable[Unit], rows: Mapping[str, Vector], index: VectorIndex
) -> Mapping[str, Vector]:
    """The stage 3 vectors of `units` by id: a diff unit's from `rows`, an indexed unit's from
    the index, one call per level; a hash-only unit, or one with none, is left out."""
    out: dict[str, Vector] = {}
    held: dict[Level, set[str]] = {}
    for u in units:
        if u.hash_only:
            continue
        if u.change is not None:
            if u.id in rows:
                out[u.id] = rows[u.id]
        else:
            held.setdefault(u.level, set()).add(u.id)
    for level, ids in held.items():
        out |= index.vectors(level, sorted(ids))
    return out


def _merged(cosine: Sequence[Pair], proven: Iterable[Pair]) -> tuple[Pair, ...]:
    """The cosine pairs, each proven one of the same two units (either way round) given its
    proof, ranges and company, then the other proven pairs."""
    at = {(p.new.id, p.match.id): i for i, p in enumerate(cosine)}
    out = list(cosine)
    for p in proven:
        company = p.company
        if (i := at.get((p.new.id, p.match.id))) is not None:
            ranges, proof = p.matched_ranges, p.proof
        elif (i := at.get((p.match.id, p.new.id))) is not None:
            # Defensive: both paths name two diff units by `_in_diff_order`. Every pair
            # `_hash_pairs` makes is proven and has a company.
            assert p.proof is not None and company is not None
            ranges, proof = _flipped(p.matched_ranges, p.proof)
            company = company.reversed(p.match.ref)
        else:
            out.append(p)
            continue
        out[i] = replace(
            out[i],
            proof=proof,
            matched_ranges=ranges,
            ranges_source=RangeSource.PROOF,
            company=company,
        )
    return tuple(out)


def _flipped(
    ranges: Iterable[MatchedRange], proof: Proof
) -> tuple[tuple[MatchedRange, ...], Proof]:
    """A proven pair's ranges and proof with the new and match sides swapped."""
    return tuple(r.reversed() for r in ranges), proof.reversed()


def _stored(ids: Iterable[str], store: Store) -> Mapping[str, Unit]:
    """The units of `ids`, which came from the index, so the store must hold them all."""
    wanted = set(ids)
    stored = store.get_units(wanted)
    if missing := wanted - stored.keys():
        raise StageError(
            _STAGE,
            "the index is damaged: toki's store does not hold some of the functions and blocks"
            f" it names, such as {sorted(missing)[0]}",
            REBUILD,
        )
    return stored


def _nested(other: Unit, unit: Unit) -> bool:
    """The overlap rule of hash pairs: `other` is a diff unit whose lines overlap `unit`'s in
    its file (a function and a block nested in it), so the two never pair."""
    return other.change is not None and _overlap(other, unit)


def _overlap(a: Unit, b: Unit) -> bool:
    return a.file == b.file and a.lines.overlaps(b.lines)


def _check_rows(vectors: Vector, units: Sequence[Unit]) -> None:
    """One row per unit, each of length 1 (or 0, a vector the transform zeroed), so that an
    inner product is a cosine."""
    if len(vectors) != len(units):
        raise StageError(_STAGE, f"{len(vectors)} vectors for {len(units)} units")
    norms = np.linalg.norm(vectors, axis=1)
    if not np.all((np.abs(norms - 1) <= _NORM_TOLERANCE) | (norms == 0)):
        raise StageError(_STAGE, "vectors are not L2-normalised; pass stage 3's output")
