"""The full-repo sweep, step 1: the unit layers of a pinned build, with no model.

    uv run python -m experiments.sweep [--out FILE] [--config FILE] [--data DIR]
    uv run python -m experiments.sweep --repo PATH --commit REV [--out FILE] ...

Opens the build of hono at its pinned commit, or of a local repository at `--commit`
(indexing it into `--data` first when that holds no build of it under the config), lists
every function and block with its vector, and writes the candidates of the Question of
`experiments/logs/2026-11-29-sweep-step1.md`: copy groups, near-copy groups, the grey-band
sample, file containers and the pairs inside them, and the design's section 1 counts again.
Each layer is one entry of `layers`, queued in the order the Question judges it. Top 10 is
among the in-scope units of the level in other functions, by exact cosine.

The scope roots are the config's `source_roots`, or each `--root` given; a root matches a
directory at any depth (`src` matches `src/...` and `a/b/src/...`), and the roots used are
written as `roots`. (The Question's scope read a root as the top directory only; widened in
S7 for a repository whose sources sit in nested `src` directories: D11.)

`containers` holds the chance baseline (the match cosine it settled on, and whether the cut
holds), the candidate file pairs at that cosine with their `c1` outlines and matches
(`sweep_prompt.Outline`, `Match`) and, under `drop`, whether each crude fact arm would drop
them, and the files in 3 or more candidates as groups. The links arm scans each candidate
file's text at the commit (`Repo.read_file`) for relative import specifiers; a file directly
in its scope root has no role; a dense function is one whose count of neighbours at 0.75 is
in the top 10% (ties included) and not zero. `inside_containers` lists, per candidate in
queue order, its matched function pairs and then its block pairs at 0.65, at most 6.

A local repository counts as private: its output and data must lie outside this repository
and the target (ADR-0014, decision 4), and default to `experiments/` under its directory in
the home `default_home()` gives (`TOKI_HOME`, else `$XDG_DATA_HOME/toki`, else
`~/.local/share/toki`; `common.private_home`).
"""

import argparse
import math
import posixpath
import random
import re
import sys
from collections import Counter, defaultdict
from collections.abc import Callable, Iterator, Mapping, Sequence
from contextlib import closing
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

import numpy as np

from experiments.common import (
    SEED,
    all_units,
    build_ids,
    config_arg,
    emit,
    private_home,
)
from experiments.hash_match import function_of, size
from experiments.runner import Dataset, claim_data_dir, data_dir
from experiments.sweep_prompt import Match, Outline
from experiments.target import HONO, REPO_ROOT, fetch
from toki import pipeline
from toki.model import Config, Level, Unit, Vector, config_to_mapping, path_excluded

QUESTION = "experiments/logs/2026-11-29-sweep-step1.md"
EXTRA_EXCLUDES = ("**/docs/**", "**/tmp/**", "**/examples/**", "**/scripts/**", "**/benchmarks/**")
LEVELS = (Level.FUNCTION, Level.BLOCK)
COPY_NODES = 20
TOP_K = 10
NEAR = 0.85
GREY = 0.65
GREY_SAMPLE = 50
LINKED = (0.75, 0.85)  # section 1: the largest group when units are linked at these cosines
MIN_FUNCTIONS = 3  # containers: in-scope functions per file
MIN_MATCHES = 4  # the cut: m >= 4 and coverage m / min(n_a, n_b) >= 0.6
MATCH_CUTS = (0.60, 0.65, 0.70, 0.75)  # the match cosine, stepped up until the cut holds
SHUFFLES = 100
GROUP_PAIRS = 3  # a file in this many candidate pairs is one group
DENSE_COSINE, DENSE_SHARE = 0.75, 0.10
INSIDE_CUT, INSIDE_MAX = GREY, 6
Doc = dict[str, Any]
Pair = tuple[int, int, float]


def below_root(path: str, roots: Sequence[str]) -> str | None:
    """The part of `path` below the leftmost directory matching one of `roots` at any depth
    (`src` matches `src/x.ts` and `a/b/src/x.ts`; `packages/api` matches that path at any
    depth), the shortest root on a tie; None when no root matches."""
    p = "/" + path
    hits = [(i, i + len(r) + 2) for r in roots if (i := p.find(f"/{r.strip('/')}/")) >= 0]
    return p[min(hits)[1] :] if hits else None


def in_scope(unit: Unit, config: Config, roots: Sequence[str] | None = None) -> bool:
    """A function or block at the build's statement floors, under a scope root (default: the
    config's `source_roots`) at any depth, and matching no exclude glob of the config or the
    Question."""
    floor = config.min_statements if unit.level is Level.FUNCTION else config.min_block_statements
    return (
        unit.level in LEVELS
        and len(unit.statements) >= floor
        and below_root(unit.file, config.source_roots if roots is None else roots) is not None
        and not config.excluded(unit)
        and not path_excluded(unit.file, EXTRA_EXCLUDES)
    )


@dataclass(frozen=True)
class Units:
    """One level's in-scope units by id, their L2-normalised vectors as rows, and an integer
    per unit naming its function."""

    units: list[Unit]
    vectors: np.ndarray
    functions: np.ndarray

    @classmethod
    def of(cls, units: Sequence[Unit], vectors: Mapping[str, Vector]) -> "Units":
        us = sorted(units, key=lambda u: u.id)
        if us:
            rows = np.array([vectors[u.id] for u in us], dtype=np.float32)
        else:
            rows = np.zeros((0, 1), np.float32)
        rows /= np.maximum(np.linalg.norm(rows, axis=1, keepdims=True), 1e-12)
        names: dict[str, int] = {}
        fns = np.array([names.setdefault(function_of(u), len(names)) for u in us], dtype=np.int64)
        return cls(us, rows, fns)

    def sims(self, chunk: int = 1024) -> Iterator[tuple[int, np.ndarray]]:
        """Cosine rows, `chunk` at a time, with pairs in one function at minus infinity."""
        for start in range(0, len(self.units), chunk):
            s = self.vectors[start : start + chunk] @ self.vectors.T
            s[self.functions[start : start + chunk, None] == self.functions[None, :]] = -np.inf
            yield start, s

    def top(self, k: int = TOP_K) -> list[dict[int, float]]:
        """Each unit's `k` nearest units in other functions, with their cosines."""
        out: list[dict[int, float]] = []
        for _, s in self.sims():
            kk = min(k, s.shape[1])
            best = np.argpartition(-s, kk - 1, axis=1)[:, :kk]
            out += [
                {int(j): float(r[j]) for j in b if np.isfinite(r[j])}
                for r, b in zip(s, best, strict=True)
            ]
        return out

    def pairs_at(self, cut: float) -> Iterator[Pair]:
        """Every pair in different functions at cosine `cut` or more, once."""
        for start, s in self.sims():
            for r, j in zip(*np.nonzero(s >= cut), strict=True):
                if j > start + r:
                    yield start + int(r), int(j), float(s[r, j])


def components(pairs: Sequence[Pair]) -> list[list[int]]:
    """The connected components of `pairs` (two or more units each), each sorted."""
    parent: dict[int, int] = {}

    def find(x: int) -> int:
        while parent.setdefault(x, x) != x:
            parent[x] = x = parent[parent[x]]
        return x

    for i, j, _ in pairs:
        parent[find(i)] = find(j)
    groups: dict[int, list[int]] = defaultdict(list)
    for x in list(parent):
        groups[find(x)].append(x)
    return sorted(sorted(g) for g in groups.values())


def copy_groups(levels: Mapping[Level, Units], floor: int = COPY_NODES) -> list[Doc]:
    """Equal-fingerprint groups at `floor` nodes or more, in two or more functions. A block
    group inside the members of one function group is folded into it (`folded`)."""
    out: dict[Level, list[Doc]] = {}
    for level, us in levels.items():
        by_fp: dict[str, list[Unit]] = defaultdict(list)
        for u in us.units:
            if size(u) >= floor:
                by_fp[str(u.fingerprint)].append(u)
        out[level] = [
            {"level": level.value, "fingerprint": fp, "nodes": max(size(u) for u in g),
             "functions": len({function_of(u) for u in g}), "members": [u.id for u in g],
             "folded": []}
            for fp, g in sorted(by_fp.items())
            if len({function_of(u) for u in g}) > 1
        ]  # fmt: skip
    kept = list(out.get(Level.FUNCTION, []))
    blocks = {u.id: u for u in levels[Level.BLOCK].units} if Level.BLOCK in levels else {}
    for block in out.get(Level.BLOCK, []):
        parents = {function_of(blocks[m]) for m in block["members"]}
        host = next((f for f in kept if parents <= set(f["members"])), None)
        if host is None:
            kept.append(block)
        else:
            host["folded"].append(block)
    return sorted(kept, key=lambda g: (-len(g["members"]) * g["nodes"], g["fingerprint"]))


def near_copies(
    level: Level, us: Units, top: Sequence[Mapping[int, float]], copies: Sequence[Doc]
) -> list[Doc]:
    """Components of mutual top-10 pairs at `NEAR` or more not inside one copy group."""
    group_of = {m: n for n, g in enumerate(_all_copies(copies)) for m in g["members"]}
    ids = [u.id for u in us.units]
    pairs = [
        (i, j, c)
        for i, near in enumerate(top)
        for j, c in near.items()
        if i < j and c >= NEAR and i in top[j]
        and not (ids[i] in group_of and group_of[ids[i]] == group_of.get(ids[j]))
    ]  # fmt: skip
    out = []
    for comp in components(pairs):
        inside = [(i, j, c) for i, j, c in pairs if i in comp]
        out.append({
            "level": level.value, "members": [ids[i] for i in comp],
            "pairs": [[ids[i], ids[j], round(c, 4)] for i, j, c in inside],
            "top": round(max(c for *_, c in inside), 4),
        })  # fmt: skip
    return out


def _all_copies(copies: Sequence[Doc]) -> Iterator[Doc]:
    for g in copies:
        yield g
        yield from g["folded"]


def judged_pairs(us: Units, top: Sequence[Mapping[int, float]], low: float) -> list[Pair]:
    """Pairs the check's rule would judge, one in the other's top 10 at cosine `low` or more."""
    seen = {(min(i, j), max(i, j)): c for i, near in enumerate(top) for j, c in near.items()}
    return sorted((i, j, c) for (i, j), c in seen.items() if c >= low)


def grey_band(levels: Mapping[Level, Units], tops: Mapping[Level, Sequence[Mapping[int, float]]],
              rng: random.Random) -> Doc:  # fmt: skip
    """The pairs the check would judge at `GREY` to under `NEAR`, counted, and a sample."""
    band = [
        (level.value, us.units[i].id, us.units[j].id, round(c, 4))
        for level, us in levels.items()
        for i, j, c in judged_pairs(us, tops[level], GREY)
        if c < NEAR
    ]
    picked = rng.sample(band, min(GREY_SAMPLE, len(band)))
    return {
        "population": {lv.value: sum(1 for p in band if p[0] == lv.value) for lv in levels},
        "sample": [{"level": lv, "a": a, "b": b, "cosine": c} for lv, a, b, c in picked],
    }


def section1(level: Level, us: Units, top: Sequence[Mapping[int, float]]) -> Doc:
    """The design's section 1 table for one level (context, not for the rule)."""
    fps = copy_groups({level: us}, floor=0)
    return {
        "units": len(us.units),
        "judged_at_0.65": len(judged_pairs(us, top, GREY)),
        "pairs_at_0.85": sum(1 for _ in us.pairs_at(NEAR)),
        "fingerprint_groups": len(fps),
        "fingerprint_units": sum(len(g["members"]) for g in fps),
        **{f"largest_at_{c}": max(map(len, components(list(us.pairs_at(c)))), default=0)
           for c in LINKED},
    }  # fmt: skip


def one_to_one(sims: np.ndarray, cut: float) -> list[Pair]:
    """Rows paired with columns one to one, best cosine first (ties by row, then column),
    keeping pairs at `cut` or more."""
    r, c = np.nonzero(sims >= cut)
    used_r: set[int] = set()
    used_c: set[int] = set()
    out = []
    for _, i, j in sorted(zip((-sims[r, c]).tolist(), r.tolist(), c.tolist(), strict=True)):
        if i not in used_r and j not in used_c:
            used_r.add(i)
            used_c.add(j)
            out.append((i, j, float(sims[i, j])))
    return out


def passes(m: int, n_a: int, n_b: int) -> bool:
    """The container cut: `m` matches or more and coverage `m / min(n_a, n_b)` of 0.6 or more."""
    return m >= MIN_MATCHES and 10 * m >= 6 * min(n_a, n_b)


def file_pairs(
    sims: np.ndarray, labels: Sequence[int], cut: float
) -> list[tuple[int, int, list[Pair]]]:
    """The file pairs over the cut, as (label a, label b, matches by function index), a < b:
    files of `MIN_FUNCTIONS` or more functions (`labels` gives each function's file), their
    functions paired one to one at match cosine `cut`. Pairs whose functions with any match
    at `cut` are too few to pass are skipped unmatched."""
    lab = np.asarray(labels)
    names = [f for f in np.unique(lab) if (lab == f).sum() >= MIN_FUNCTIONS]
    files = [np.flatnonzero(lab == f) for f in names]
    if len(files) < 2:
        return []
    sizes = np.array([len(ix) for ix in files])
    starts = np.concatenate([[0], np.cumsum(sizes)[:-1]])
    order = np.concatenate(files)
    hit = np.logical_or.reduceat(sims[np.ix_(order, order)] >= cut, starts, axis=1)
    reach = np.add.reduceat(hit.astype(np.int64), starts, axis=0)  # a's functions hitting b
    small = np.minimum.outer(sizes, sizes)
    need = np.maximum(MIN_MATCHES, -(-6 * small // 10))
    out = []
    for a, b in zip(*np.nonzero(np.triu(np.minimum(reach, reach.T) >= need, 1)), strict=True):
        ia, ib = files[a], files[b]
        pairs = one_to_one(sims[np.ix_(ia, ib)], cut)
        if passes(len(pairs), len(ia), len(ib)):
            matches = [(int(ia[i]), int(ib[j]), c) for i, j, c in pairs]
            out.append((int(names[a]), int(names[b]), matches))
    return out


def baseline(sims: np.ndarray, labels: Sequence[int], seed: int) -> Doc:
    """The Question's chance baseline: the real count of file pairs over the cut against
    `SHUFFLES` seeded permutations of the file labels, at each match cosine of `MATCH_CUTS`
    until one holds (real above the 99th percentile and 3 times the mean or more)."""
    rows = []
    for cut in MATCH_CUTS:
        real = len(file_pairs(sims, labels, cut))
        counts = []
        for k in range(SHUFFLES):
            shuffled = list(labels)
            random.Random(seed + k).shuffle(shuffled)
            counts.append(len(file_pairs(sims, shuffled, cut)))
        mean, p99 = float(np.mean(counts)), float(np.percentile(counts, 99))
        holds = real > p99 and real >= 3 * mean
        share = round(mean / real, 4) if real else None
        row = {"cut": cut, "real": real, "mean": mean, "p99": p99, "chance_share": share}
        rows.append({**row, "holds": holds})
        if holds:
            break
    return {"shuffles": SHUFFLES, "cuts": rows, "cut": rows[-1]["cut"], "holds": rows[-1]["holds"]}


IMPORT = re.compile(r"""(?:\bfrom|\bimport|\brequire)\s*\(?\s*["'](\.\.?(?:/[^"']*)?)["']""")
SOURCE_EXT = (".ts", ".tsx", ".mts", ".cts", ".js", ".jsx", ".mjs", ".cjs")


def imports(path: str, text: str) -> set[str]:
    """The paths a file's relative import specifiers may name, each with and without the
    source extensions and as a directory's `index` (a crude scan, no resolver)."""
    out = set()
    for spec in IMPORT.findall(text):
        base = posixpath.normpath(posixpath.join(posixpath.dirname(path), spec))
        stem = next((base[: -len(x)] for x in SOURCE_EXT if base.endswith(x)), base)
        out |= {base} | {stem + x for x in SOURCE_EXT} | {f"{base}/index{x}" for x in SOURCE_EXT}
    return out


def role(path: str, roots: Sequence[str]) -> str | None:
    """The first directory below the file's scope root, or None for a file in the root."""
    parts = (below_root(path, roots) or "").split("/")
    return parts[0] if len(parts) > 1 else None


def dense(sims: np.ndarray) -> np.ndarray:
    """Whether each function is dense: its count of other functions at `DENSE_COSINE` or more
    is in the top `DENSE_SHARE` of the scope (ties included) and not zero."""
    counts = (sims >= DENSE_COSINE).sum(axis=1) - (np.diag(sims) >= DENSE_COSINE)
    if not len(counts):
        return np.zeros(0, bool)
    rank = max(1, math.ceil(DENSE_SHARE * len(counts)))
    return counts >= max(1, int(np.sort(counts)[::-1][rank - 1]))


def signature(code: str) -> str:
    """A function's signature line: its first lines up to the one opening its body (at most
    3), joined, without the body's brace."""
    lines: list[str] = []
    for line in code.splitlines()[:3]:
        lines.append(line.strip())
        if line.rstrip().endswith(("{", "=>")):
            break
    return " ".join(x for x in lines if x).removesuffix("{").rstrip()


def containers(levels: Mapping[Level, Units], functions: Sequence[Unit],
               read: Callable[[str], str], seed: int,
               roots: Sequence[str]) -> tuple[Doc, Doc]:  # fmt: skip
    """The container layer (the baseline, file-pair candidates in queue order with their
    `c1` outlines, matches and fact arms, and groups) and the layer inside containers (each
    candidate's matched function pairs, then its block pairs, at most `INSIDE_MAX`)."""
    fs, bs = levels[Level.FUNCTION], levels[Level.BLOCK]
    paths = sorted({u.file for u in fs.units})
    labels = [paths.index(u.file) for u in fs.units]
    sims = fs.vectors @ fs.vectors.T
    base = baseline(sims, labels, seed)
    hot = dense(sims)
    texts: dict[str, set[str]] = {}

    def links(a: str, b: str) -> bool:
        for p in (a, b):
            if p not in texts:
                texts[p] = imports(p, read(p))
        return b in texts[a] or a in texts[b]

    outline = defaultdict(list)
    for u in sorted(functions, key=lambda u: (u.file, u.lines.start)):
        outline[u.file].append(signature(u.code))
    block_rows = defaultdict(list)
    for k, u in enumerate(bs.units):
        block_rows[u.file].append(k)
    cands: list[Doc] = []
    for la, lb, matches in file_pairs(sims, labels, base["cut"]):
        a, b = paths[la], paths[lb]
        n_a, n_b = labels.count(la), labels.count(lb)
        cool = [x for x in matches if not (hot[x[0]] and hot[x[1]])]
        ia, ib = block_rows[a], block_rows[b]
        blocks = one_to_one(bs.vectors[ia] @ bs.vectors[ib].T, INSIDE_CUT) if ia and ib else []
        inside = [(Level.FUNCTION, fs.units[i], fs.units[j], c) for i, j, c in matches]
        inside += [(Level.BLOCK, bs.units[ia[i]], bs.units[ib[j]], c) for i, j, c in blocks]
        cands.append({
            "a": a, "b": b, "n_a": n_a, "n_b": n_b, "m": len(matches),
            "coverage": round(len(matches) / min(n_a, n_b), 4),
            "mean_cosine": round(float(np.mean([c for *_, c in matches])), 4),
            "outlines": [asdict(Outline(p, tuple(outline[p]))) for p in (a, b)],
            "matches": [asdict(Match(fs.units[i].symbol, fs.units[j].symbol, round(c, 4)))
                        for i, j, c in matches],
            "drop": {"links": links(a, b), "roles": role(a, roots) is not None
                     and role(a, roots) == role(b, roots),
                     "dense": not passes(len(cool), n_a, n_b)},
            "inside": [{"level": lv.value, "a": x.id, "b": y.id, "cosine": round(c, 4)}
                       for lv, x, y, c in inside[:INSIDE_MAX]],
        })  # fmt: skip
    cands.sort(key=lambda d: (-d["m"], -d["coverage"], -d["mean_cosine"], d["a"], d["b"]))
    inside_layer = {"containers": [{"a": d["a"], "b": d["b"], "pairs": d.pop("inside")}
                                   for d in cands]}  # fmt: skip
    seen = Counter(p for d in cands for p in (d["a"], d["b"]))
    groups = [
        {"file": f, "partners": [d["a"] if d["b"] == f else d["b"] for d in cands
                                 if f in (d["a"], d["b"])]}
        for f in sorted(f for f, n in seen.items() if n >= GROUP_PAIRS)
    ]  # fmt: skip
    layer = {"baseline": base, "dense_functions": int(hot.sum()), "candidates": cands,
             "groups": groups}  # fmt: skip
    return layer, inside_layer


def measure(units: Mapping[Level, tuple[Sequence[Unit], Mapping[str, Vector]]], config: Config,
            read: Callable[[str], str], seed: int = SEED,
            roots: Sequence[str] | None = None) -> Doc:  # fmt: skip
    """The candidates of every layer, from every unit and vector of a build (`all_units`);
    `read` gives a file's text at the build's commit, for the links arm's import scan;
    `roots` are the scope roots (default: the config's `source_roots`)."""
    roots = list(config.source_roots if roots is None else roots)
    levels = {
        lv: Units.of([u for u in units[lv][0] if in_scope(u, config, roots)], units[lv][1])
        for lv in LEVELS
    }
    tops = {lv: us.top() for lv, us in levels.items()}
    copies = copy_groups(levels)
    near = [g for lv, us in levels.items() for g in near_copies(lv, us, tops[lv], copies)]
    files, inside = containers(levels, units[Level.FUNCTION][0], read, seed, roots)
    return {
        "question": QUESTION,
        "roots": roots,
        "scope": {lv.value: len(us.units) for lv, us in levels.items()},
        "layers": {
            "copies": {
                "groups": copies,
                "fragments": sum(1 for g in copies if g["level"] == Level.BLOCK.value),
            },
            "near_copies": {"groups": sorted(near, key=lambda g: (-g["top"], g["members"][0]))},
            "grey_band": grey_band(levels, tops, random.Random(seed)),
            "containers": files,
            "inside_containers": inside,
        },
        "section1": {lv.value: section1(lv, us, tops[lv]) for lv, us in levels.items()},
    }


ADR = REPO_ROOT / "docs/decisions/0014-experiments-send-cleared-target-code-to-an-llm.md"


def adr_accepted(path: Path = ADR) -> bool:
    """Whether ADR-0014 says it is accepted: a private run's gate."""
    return "- **Status:** Accepted" in path.read_text(encoding="utf-8")


def private_path(path: Path, roots: Sequence[Path]) -> Path:
    """`path`, after checking it lies under none of `roots` (ADR-0014, decision 4)."""
    resolved = path.expanduser().resolve()
    for root in roots:
        if resolved.is_relative_to(root.resolve()):
            raise ValueError(f"{path} is inside {root}: a private run's files stay outside it")
    return resolved


def private_root(prog: str, repo: Path | None, *, sends: bool) -> Path:
    """A private run's gate: `--repo` given, and ADR-0014 accepted when the run sends the
    target's code to a model (`sends`). Returns the target's resolved root; exits with a
    `prog:` message otherwise."""
    if repo is None:
        sys.exit(f"{prog}: private candidates need --repo")
    if sends and not adr_accepted():
        sys.exit(f"{prog}: ADR-0014 is not accepted; no private code is sent")
    return repo.resolve()


def private_out(prog: str, root: Path, path: Path) -> Path:
    """`path`, resolved, after checking it lies outside this repository and the private target
    at `root` (ADR-0014, decision 4); exits with a `prog:` message otherwise."""
    try:
        return private_path(path, (REPO_ROOT, root))
    except ValueError as e:
        sys.exit(f"{prog}: {e}")


def main(argv: Sequence[str] | None = None) -> int:
    a = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    a.add_argument("--repo", type=Path, help="a local repository (private): needs --commit")
    a.add_argument("--commit", help="the local repository's commit to sweep")
    a.add_argument("--config", type=Path, default=REPO_ROOT / "src/toki/configs/v1.toml")
    a.add_argument("--data", type=Path, help="index and store (default: see the docstring)")
    a.add_argument("--out", type=Path, help="the candidates JSON (default: stdout for hono)")
    a.add_argument("--root", action="append", dest="roots", metavar="DIR",
                   help="a scope root, matched at any depth; repeatable (default: the config's "
                        "source_roots)")  # fmt: skip
    args = a.parse_args(argv)
    if (args.repo is None) != (args.commit is None):
        a.error("--repo and --commit go together")
    config = config_arg(args.config)
    try:
        if args.repo is None:
            root, rev = fetch(), HONO.commit
            target: dict[str, object] = dict(HONO.to_dict())
            data = args.data or data_dir(Dataset("sweep-hono", 1, HONO.commit, ()), config)
            out = args.out
        else:
            root, rev = private_root("sweep", args.repo, sends=False), args.commit
            home = private_home(root)
            data = private_out("sweep", root, args.data or home / "sweep-data")
            out = private_out("sweep", root, args.out or home / f"sweep-{rev[:12]}-candidates.json")
            target = {"name": root.name, "private": True}
        claim_data_dir(data, config)
    except ValueError as e:
        sys.exit(f"sweep: {e}")
    repo = pipeline.make_repo(root)
    commit = repo.resolve(rev)
    with closing(pipeline.make_store(data)) as store:
        index = pipeline.make_index(data)
        key = pipeline.build_key(config)
        info = pipeline.find_build(store.get_builds(), commit, key)
        if info is None:
            embedder = pipeline.make_embedder(config)
            parser = pipeline.make_parser()
            info = pipeline.build_index(repo, parser, embedder, index, store, config, commit).info
        pipeline.load_build(index, store, info)
        units = all_units(index, store, build_ids(data, info.build))
        doc = measure(units, config, lambda path: repo.read_file(commit, path),
                      roots=args.roots)  # fmt: skip
    doc = {"target": target, "commit": commit, "build": info.build, **doc}
    doc["config"] = config_to_mapping(config)
    emit(doc, out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
