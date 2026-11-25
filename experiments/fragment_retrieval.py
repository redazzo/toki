"""What stage 4 finds of the copied fragments in fragments-v1, against a control (Gate 1).

    uv run python -m experiments.fragment_retrieval [--dataset DATASET_JSON] [--config FILE]
        [--out FILE]

Each case's patch and its control's go through stages 1-4 once, with threshold 0 and a
`top_k` of `WIDE_K`. The config's own cuts are then applied offline, and checked against a
real search at that config on the same vectors. No judge is called. The measure, the rule
and the output are described in `experiments/README.md`, "Fragment retrieval".
"""

import argparse
import json
import sys
from collections import Counter
from collections.abc import Callable, Iterable, Iterator, Sequence
from contextlib import contextmanager
from dataclasses import dataclass, field, replace
from functools import partial
from pathlib import Path
from statistics import median
from typing import Any

from experiments.common import config_arg, emit
from experiments.runner import (
    Case,
    Dataset,
    FlagAllJudge,
    Ports,
    Region,
    check_target,
    claim_data_dir,
    commit_patch,
    data_dir,
    ensure_index,
    is_right,
    load_dataset,
    open_ports,
    retrieval_config,
    scratch_clone,
)
from experiments.target import REPO_ROOT
from yotadiff.adapters.hf_embedder import HuggingFaceEmbedder
from yotadiff.model import (
    Config,
    FittedTransform,
    IndexInfo,
    Level,
    Pair,
    Unit,
    config_to_mapping,
)
from yotadiff.pipeline import load_build, parse_at
from yotadiff.ports import Embedder
from yotadiff.stages.embed import embed
from yotadiff.stages.map_units import map_units
from yotadiff.stages.prepare import prepare
from yotadiff.stages.search import search

DATASET = REPO_ROOT / "experiments/datasets/fragments-v1/dataset.json"
WIDE_K = 50
CUTS = (0.5, 0.55, 0.6, 0.65, 0.7)
PASS_SHARE = 0.9
MIN_BAND = 10
Doc = dict[str, Any]


# --- Offline cuts --------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class Ranked:
    """One diff unit's candidate list, best first, rebuilt from a wide search's pairs.

    A pair of two diff units is in both units' lists, as stage 4 ranks it, though search
    reports it once.
    """

    unit: Unit
    pairs: tuple[Pair, ...]


def rank(units: Sequence[Unit], pairs: Iterable[Pair]) -> list[Ranked]:
    """Each unit's candidate list. Search hands back the diff's own `Unit` objects, so identity
    tells a diff unit from an index unit that carries the same id."""
    at = {id(u): i for i, u in enumerate(units)}
    lists: list[list[tuple[float, int, int, Pair]]] = [[] for _ in units]
    for seq, p in enumerate(pairs):
        cosine, new, match = p.scores.embedding_cosine, at[id(p.new)], at.get(id(p.match))
        if match is None:
            lists[new].append((-cosine, 0, seq, p))
        else:  # a tie goes to the index hit, then to the earlier unit, as stage 4's stable sort
            lists[new].append((-cosine, 1, match, p))
            lists[match].append((-cosine, 1, new, p))
    return [
        Ranked(u, tuple(p for *_, p in sorted(cs, key=lambda c: c[:3])))
        for u, cs in zip(units, lists, strict=True)
    ]


def apply_cuts(ranked: Iterable[Ranked], top_k: int, cut: float) -> list[Pair]:
    """The pairs a search with `top_k` and `cut` keeps: the best `top_k` of each list, then
    the cut, each pair once."""
    kept = {
        id(p): p for r in ranked for p in r.pairs[:top_k] if p.scores.embedding_cosine >= cut
    }  # fmt: skip
    return list(kept.values())


def check_offline(
    offline: Iterable[Pair], real: Iterable[Pair], label: str, ranked: Iterable[Ranked], top_k: int
) -> bool:
    """Raises `RuntimeError` unless both hold the same pairs, at the same cosines. Pairs of one
    unit swapped for as many of the same cosine, the last kept in its full list, are a tie the
    index may break either way: that is allowed, and returns True."""
    a, b = (
        Counter(
            (p.new.level, p.new.id, p.match.id, round(p.scores.embedding_cosine, 5)) for p in pairs
        )
        for pairs in (offline, real)
    )
    if a == b:
        return False
    boundary = {
        (r.unit.level, r.unit.id, round(r.pairs[top_k - 1].scores.embedding_cosine, 5))
        for r in ranked
        if len(r.pairs) > top_k
    }
    swapped = [Counter((lv, new, s) for lv, new, _, s in d.elements()) for d in (a - b, b - a)]
    if swapped[0] != swapped[1] or not swapped[0].keys() <= boundary:
        raise RuntimeError(f"{label}: offline cuts differ from search: {(a - b) + (b - a)}")
    return True


# --- Measuring -----------------------------------------------------------------------------


def right_pairs(ranked: Iterable[Ranked], case: Case, parts: Sequence[Case] = ()) -> list[Doc]:
    """The case's right pairs, with their rank in the new unit's list, whether the new unit
    lies wholly inside the plant, and which of `parts` each is right for."""
    out = []
    for r in ranked:
        for k, p in enumerate(r.pairs, 1):
            if p.new is r.unit and is_right(case, p.new.ref, p.match.ref):
                assert case.planted is not None
                row: Doc = {
                    "new": p.new.id,
                    "match": p.match.id,
                    "level": p.new.level.value,
                    "cosine": round(p.scores.embedding_cosine, 4),
                    "rank": k,
                    "inside": case.planted.lines.contains(p.new.lines),
                }
                if parts:
                    row["parts"] = [
                        i for i, c in enumerate(parts) if is_right(c, p.new.ref, p.match.ref)
                    ]
                out.append(row)
    return out


CASE_KEYS = ("id", "shape", "length", "statements", "sub_blocks", "host_band")


def plant_and_control(raw: Doc) -> tuple[Case, Case]:
    """A fragments case as two `Case`s with the same original: its plant and its control."""
    original, planted = (Region.from_dict(raw[k]) for k in ("original", "planted"))
    plant = Case(raw["id"], "", original, planted)
    return plant, replace(plant, planted=Region.from_dict(raw["control"]["planted"]))


def parts_checked(units: Iterable[Unit], parts: Iterable[Doc]) -> list[bool]:
    """Per part of a split, whether a function over it passes F4."""
    functions = [u for u in units if u.level is Level.FUNCTION]
    return [touches(functions, Region.from_dict(p["planted"])) for p in parts]


def touches(units: Iterable[Unit], region: Region) -> bool:
    return any(u.file == region.file and u.lines.overlaps(region.lines) for u in units)


@dataclass(frozen=True, slots=True)
class Harness:
    """What every patch is measured with."""

    ports: Ports
    config: Config
    transform: FittedTransform
    root: Path
    info: IndexInfo
    indexed: tuple[Unit, ...]
    ties: list[str] = field(default_factory=list)  # the patches `check_offline` found one in

    @property
    def base(self) -> str:
        return self.info.commit

    def candidates(
        self, patch: str, label: str
    ) -> tuple[tuple[Unit, ...], list[Ranked], frozenset[str]]:
        """The patch's checked units, their wide candidate lists, checked against a real search
        at the config's own cuts, and the index ids the diff excludes."""
        p, c = self.ports, self.config
        head = commit_patch(self.root, self.base, patch, label)
        diff = map_units(p.repo, p.parser, self.base, head)
        units = prepare(diff.units, c)
        vectors = embed(units, p.embedder, c, self.transform)
        wide = replace(c, embedding_threshold=0.0, top_k=WIDE_K)
        ranked = rank(units, search(units, vectors, diff.excluded, p.index, p.store, wide))
        real = search(units, vectors, diff.excluded, p.index, p.store, c)
        offline = apply_cuts(ranked, c.top_k, c.embedding_threshold)
        if check_offline(offline, real, label, ranked, c.top_k):
            self.ties.append(label)
        return units, ranked, diff.excluded

    def measure(self, raw: Doc, plant_patch: str, control_patch: str) -> Doc:
        c = self.config
        plant, control = plant_and_control(raw)
        parts = [
            replace(
                plant,
                original=Region.from_dict(p["original"]),
                planted=Region.from_dict(p["planted"]),
            )
            for p in raw.get("parts", ())
        ]
        units, ranked, _ = self.candidates(plant_patch, f"case {plant.id}")
        _, control_ranked, _ = self.candidates(control_patch, f"case {plant.id} control")
        out: Doc = {k: raw[k] for k in CASE_KEYS}
        assert plant.planted is not None
        out["checked"] = touches(units, plant.planted)  # a unit over the plant passes F4
        out["indexed"] = touches(self.indexed, plant.original)
        if parts:
            out["parts_checked"] = parts_checked(units, raw["parts"])
        for name, rs, case in (("plant", ranked, plant), ("control", control_ranked, control)):
            out[f"{name}_pairs"] = len(apply_cuts(rs, c.top_k, c.embedding_threshold))
            out[name] = right_pairs(rs, case, parts if name == "plant" else ())
        return out


# --- Scoring -------------------------------------------------------------------------------


def survives(rows: Iterable[Doc], top_k: int, cut: float) -> list[Doc]:
    return [r for r in rows if r["cosine"] >= cut and r["rank"] <= top_k]


def wilson(found: int, n: int, z: float = 1.959964) -> list[float] | None:
    """The Wilson score interval of `found` / `n` (95% by default); None when `n` is 0."""
    if n == 0:
        return None
    p, d = found / n, 1 + z * z / n
    mid = (p + z * z / (2 * n)) / d
    half = z * (p * (1 - p) / n + z * z / (4 * n * n)) ** 0.5 / d
    return [round(mid - half, 3), round(mid + half, 3)]


def kind(alive: Iterable[Doc]) -> str:
    """The widest surviving pair: a function pair, a block pair, or only one whose new unit
    lies inside the plant (a whole function in there counts apart from a block)."""
    rows = list(alive)
    for level in ("function", "block"):
        if any(r["level"] == level and not r["inside"] for r in rows):
            return level
    return "function inside" if any(r["level"] == "function" for r in rows) else "block inside"


def miss(rows: Sequence[Doc], checked: bool, indexed: bool, top_k: int, cut: float) -> str:
    """Why no right pair survives: no unit to compare after F4, no right pair in the top
    `WIDE_K`, the best one below the cut, or one over the cut but outside `top_k`."""
    if not (checked and indexed):
        return "dropped by F4"
    if not rows:
        return f"outside top {WIDE_K}"
    return f"outside top {top_k}" if max(r["cosine"] for r in rows) >= cut else "below cut"


def score(cases: Iterable[Doc], top_k: int, cut: float, part: int | None = None) -> Doc:
    """Survival of `cases` at the cuts, excluding those whose control is found; of one `part`
    of each split, with the same exclusions, when given."""
    kinds: Counter[str] = Counter()
    misses: Counter[str] = Counter()
    n = excluded = 0
    for c in cases:
        if survives(c["control"], top_k, cut):
            excluded += 1
            continue
        n += 1
        rows, checked = c["plant"], c["checked"]
        if part is not None:
            rows = [r for r in rows if part in r["parts"]]
            checked = c["parts_checked"][part]
        if alive := survives(rows, top_k, cut):
            kinds[kind(alive)] += 1
        else:
            misses[miss(rows, checked, c["indexed"], top_k, cut)] += 1
    found = sum(kinds.values())
    return {
        "n": n,
        "found": found,
        "survival": round(found / n, 3) if n else None,
        "wilson": wilson(found, n),
        "excluded": excluded,
        "kinds": dict(kinds),
        "misses": dict(misses),
    }


def grouped(cases: Iterable[Doc], key: Callable[[Doc], str], of: Callable[[list[Doc]], Doc]) -> Doc:
    groups: dict[str, list[Doc]] = {}
    for c in cases:
        groups.setdefault(key(c), []).append(c)
    return {k: of(g) for k, g in groups.items()}


def isolated(c: Doc) -> bool:
    """D8 (ii): no sub-block to find alone, and a split's new functions both checked."""
    return c["sub_blocks"] == 0 and all(c.get("parts_checked", ()))


def gate(cases: Iterable[Doc], top_k: int, cut: float) -> Doc:
    """Gate 1 over `cases`: stop when every band with `MIN_BAND` cases not excluded has
    `PASS_SHARE` of them found. No such band decides nothing."""
    bands = grouped(cases, lambda c: str(c["host_band"]), lambda g: score(g, top_k, cut))
    deciding = {b: s for b, s in bands.items() if s["n"] >= MIN_BAND}
    failing = [b for b, s in deciding.items() if s["found"] < PASS_SHARE * s["n"]]
    outcome = ("go on" if failing else "stop") if deciding else "undecided"
    return {"outcome": outcome, "deciding": list(deciding), "failing": failing, "bands": bands}


def summarise(cases: Sequence[Doc], top_k: int, cut: float) -> Doc:
    def at(g: Sequence[Doc]) -> Doc:
        return score(g, top_k, cut)

    five = [c for c in cases if c["statements"] >= 5]
    alone = [c for c in five if isolated(c)]
    splits = [c for c in cases if c["shape"] == "split"]

    def by_length(c: Doc) -> str:
        return f"length {c['length']}"

    readings = {
        "i": gate(five, top_k, cut),
        "ii": gate(alone, top_k, cut),
        "i_by_length": gate([c for c in cases if c["length"] >= 5], top_k, cut),
    }
    return {
        "all": at(cases),
        "by_shape": grouped(cases, lambda c: c["shape"], at),
        "by_shape_length": grouped(cases, lambda c: f"{c['shape']} {c['length']}", at),
        "by_band_5plus": grouped(five, lambda c: c["host_band"], at),
        "by_shape_5plus": grouped(five, lambda c: c["shape"], at),
        "by_shape_5plus_isolated": grouped(alone, lambda c: c["shape"], at),
        "three_statements": grouped(
            [c for c in cases if c["length"] == 3], lambda c: c["shape"], at
        ),
        "split_parts": {
            "part 0": grouped(splits, by_length, partial(score, top_k=top_k, cut=cut, part=0)),
            "part 1": grouped(splits, by_length, partial(score, top_k=top_k, cut=cut, part=1)),
            "either": grouped(splits, by_length, at),
        },
        "by_cut": {str(t): score(cases, top_k, t) for t in CUTS},
        "by_cut_5plus": {str(t): score(five, top_k, t) for t in CUTS},
        "by_cut_5plus_isolated": {str(t): score(alone, top_k, t) for t in CUTS},
        "gate": readings,
        "readings_agree": readings["i"]["outcome"] == readings["ii"]["outcome"],
        "median_pairs": {k: median(c[f"{k}_pairs"] for c in cases) for k in ("plant", "control")},
    }


@contextmanager
def open_harness(
    dataset: Dataset, config: Config, wrap: Callable[[Embedder], Embedder] = lambda e: e
) -> Iterator[Harness]:
    """A `Harness` over `dataset`'s index, on the GPU only: the CPU's dtype gives other
    vectors. `wrap` goes round the embedder."""
    data = data_dir(dataset, config)
    claim_data_dir(data, config)
    embedder = wrap(HuggingFaceEmbedder(config.embedding_model, device="cuda"))
    judge = FlagAllJudge(config.prompt_version)  # never called: `open_ports` needs one
    with scratch_clone() as root, open_ports(root, data, config, judge, embedder) as ports:
        info = ensure_index(dataset, ports, config)
        load_build(ports.index, ports.store, info)
        transform = ports.store.get_transform(config.version)
        assert transform is not None  # `ensure_index` stored it
        indexed = prepare(parse_at(ports.repo, ports.parser, config, info.commit)[1], config)
        yield Harness(ports, config, transform, root, info, indexed)


def case_rows(path: Path, dataset: Dataset) -> Iterator[tuple[Doc, str, str]]:
    """Each case's document, its patch and its control's patch (line endings kept)."""
    raw = json.loads(path.read_text(encoding="utf-8"))["cases"]
    for case, r in zip(dataset.cases, raw, strict=True):
        control = (path.parent / r["control"]["patch"]).read_bytes().decode("utf-8")
        yield r, case.patch, control


def main(argv: Sequence[str] | None = None) -> int:
    a = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    a.add_argument("--dataset", type=Path, default=DATASET)
    a.add_argument("--config", type=Path, default=REPO_ROOT / "config/v1.toml")
    a.add_argument("--out", type=Path, help="write the run's JSON here (default: stdout)")
    args = a.parse_args(argv)
    config = retrieval_config(config_arg(args.config))
    dataset = load_dataset(args.dataset)
    check_target(dataset)
    with open_harness(dataset, config) as harness:
        base = harness.base
        cases = []
        for raw, plant, control in case_rows(args.dataset, dataset):
            cases.append(harness.measure(raw, plant, control))
            print(f"{raw['id']} done", file=sys.stderr)
    emit(
        {
            "dataset": {"name": dataset.name, "version": dataset.version, "commit": base},
            "config": config_to_mapping(config),
            "wide_k": WIDE_K,
            "summary": summarise(cases, config.top_k, config.embedding_threshold),
            "cases": cases,
        },
        args.out,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
