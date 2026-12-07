"""The embedding instruction experiment: does a task instruction in front of every text
Qwen3-Embedding embeds cut the pairs the judge must read, without losing a hit?

    uv run python -m experiments.instruction_check capture DATASET --arm ARM [--out FILE]
    uv run python -m experiments.instruction_check private --repo PATH --commit REV --arm ARM
    uv run python -m experiments.instruction_check score CAPTURE... [--out FILE]
        [--private FILE... --repo PATH [--private-out FILE]]

The Question, the rule and the arms are in `experiments/logs/2026-12-07-e4-embedding-
instruction.md`. Two arms: `plain` (v3's embedding) and `instructed` (the same model behind
`InstructedEmbedder`, `INSTRUCTION` in front of every text). No judge is called.

`capture` runs one arm on every case of `experiments/datasets/<DATASET>/dataset.json`,
retrieval only, at `embedding_threshold = 0.0` (the cut is applied afterwards: stage 4 cuts
after `top_k`), and writes each case's pairs as `[cosine, proven, right]`. Its base config is
the target's: `src/toki/configs/v3.toml` for hono, `experiments/configs/v3-toki.toml` for
toki, with `version` `<base>-e4-<arm>` so each arm has its own data folder.

`private` rebuilds a private repository's index at `--commit` under one arm (v3's base), and
writes, under the repository's private home (ADR-0014, decision 4; it refuses a path inside
this repository or the target), counts only: the pairs the sweep's rule would judge (one in
the other's top 10, in scope, in other functions) at every cut of the grid, and the AUC of
the 30 Nov sweep's hand labels ("worth acting on") over the labelled unit pairs, per layer.
A labelled unit whose id the rebuild lacks is embedded from the old store's code, read
read-only, whole (cut at line starts if it is too long), L2-normalised as v3 does (no
transform).

`score` reads the captures (both arms of reimpl-v1, reimpl-v2, partial-v1 and
partial-toki-v1) and applies the rule. Given `private` outputs and `--repo`, it reads them at
each arm's cut into a file under the private home (refused inside this repository); the
score holds nothing from a private repository.
"""

import argparse
import json
import sqlite3
import sys
from collections.abc import Collection, Mapping, Sequence
from contextlib import closing
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any

import numpy as np

from experiments.align_grid import auc
from experiments.common import all_units, build_ids, config_arg, emit, private_home
from experiments.e2_verdicts import captured_on
from experiments.instructed_embedder import InstructedEmbedder
from experiments.runner import (
    SIMILARITY_BANDS,
    Case,
    band_of,
    claim_data_dir,
    is_right,
    load_dataset,
)
from experiments.sweep import LEVELS, Units, in_scope, judged_pairs, private_out, private_root
from experiments.target import REPO_ROOT, TOKI_CONFIG
from toki import pipeline
from toki.model import Config, Level, Pair, config_to_mapping, normalise_rows
from toki.ports import Embedder
from toki.stages.embed import split

ENTRY = "experiments/logs/2026-12-07-e4-embedding-instruction.md"
INSTRUCTION = "Given a piece of code, retrieve code that implements the same behaviour"
ARMS = ("plain", "instructed")
BASES = {"hono": REPO_ROOT / "src/toki/configs/v3.toml", "toki": TOKI_CONFIG}
RULE_DATASETS = ("reimpl-v1", "reimpl-v2", "partial-v1", "partial-toki-v1")
# The most pairs the instructed arm may leave, as a share of plain's: 20% fewer on each
# reimpl set, no more on partial-toki-v1.
MOST_LEFT = {"reimpl-v1": 0.80, "reimpl-v2": 0.80, "partial-toki-v1": 1.0}
NEAR_ALL = 0.95  # the cut that keeps this share of cosine-route hits, reported beside the rule
GRID = tuple(round(i / 100, 2) for i in range(101))
LOW_BAND = SIMILARITY_BANDS[0][0]  # "<0.6"
UNIT_LAYERS = ("copies", "near_copies", "grey_band", "inside_containers")  # not file pairs
Doc = dict[str, Any]


def arm_config(base: Config, arm: str) -> Config:
    """`base` for `arm`: its own `version`, and no cosine cut."""
    return replace(base, version=f"{base.version}-e4-{arm}", embedding_threshold=0.0)


def arm_embedder(arm: str, config: Config) -> Embedder:
    """`config`'s embedder, behind `InstructedEmbedder` for the `instructed` arm."""
    inner = pipeline.make_embedder(config)
    return inner if arm == "plain" else InstructedEmbedder(inner, INSTRUCTION)


def arm_header(arm: str, config: Config, embedder: Embedder) -> Doc:
    """What every output says of its arm: the instruction, the embedder and the full config."""
    return {
        "entry": ENTRY,
        "arm": arm,
        "instruction": getattr(embedder, "instruction", None),
        "embedder": embedder.identity,
        "config": config_to_mapping(config),
    }


# --- capture -------------------------------------------------------------------------------


def case_record(case: Case, pairs: Sequence[Pair]) -> Doc:
    """One case's id, band and pairs, each as `[cosine, proven, right]`."""
    return {
        "id": case.id,
        "band": band_of(case.similarity),
        "pairs": [
            [round(p.scores.cosine, 6), p.proof is not None, is_right(case, p.new.ref, p.match.ref)]
            for p in pairs
        ],
    }


def capture(name: str, arm: str) -> Doc:
    """`arm`'s run of every case of dataset `name`, as `case_record`s."""
    ds = load_dataset(REPO_ROOT / "experiments" / "datasets" / name / "dataset.json")
    target = ds.target or "hono"
    config = arm_config(config_arg(BASES[target]), arm)
    embedder = arm_embedder(arm, config)
    by_case: dict[str, list[Pair]] = {c.id: [] for c in ds.cases}
    for case, pair in captured_on(ds, config, embedder):
        by_case[case.id].append(pair)
    return {
        **arm_header(arm, config, embedder),
        "dataset": {"name": ds.name, "version": ds.version, "target": target, "commit": ds.commit},
        "cases": [case_record(c, by_case[c.id]) for c in ds.cases],
    }


# --- score ---------------------------------------------------------------------------------


def proof_hit(case: Mapping[str, Any]) -> bool:
    """Whether a right pair of the case is proven: a hit at any cut."""
    return any(right and proven for _, proven, right in case["pairs"])


def hit_cosine(case: Mapping[str, Any]) -> float | None:
    """The highest cosine of a right unproven pair of the case: the cosine route's hit."""
    return max((c for c, proven, right in case["pairs"] if right and not proven), default=None)


def top_right(case: Mapping[str, Any]) -> bool:
    """Whether the case's first pair, proven first and then by cosine, is right."""
    first = max(case["pairs"], key=lambda r: (r[1], r[0]), default=None)
    return bool(first and first[2])


def hit_at(case: Mapping[str, Any], cut: float) -> bool:
    h = hit_cosine(case)
    return proof_hit(case) or (h is not None and h >= cut)


def left_at(cases: Sequence[Mapping[str, Any]], cut: float) -> int:
    """The pairs a cut leaves for the judge: proven ones at every cut."""
    return sum(proven or c >= cut for case in cases for c, proven, _ in case["pairs"])


def cosine_route(cases: Sequence[Mapping[str, Any]]) -> list[float]:
    """The hit cosines of the cases hit by the cosine route alone."""
    return [h for c in cases if not proof_hit(c) and (h := hit_cosine(c)) is not None]


def highest_cut(hits: Sequence[float], share: float) -> float:
    """The highest cut of `GRID` that keeps at least `share` of `hits` (all of them at 1.0)."""
    need = share * len(hits)
    return max(t for t in GRID if sum(h >= t for h in hits) >= need - 1e-9)


def dataset_metrics(cases: Sequence[Mapping[str, Any]], cuts: Mapping[str, float]) -> Doc:
    """One dataset under one arm: proof hits (the same at every cut), pairs and hits at cut 0
    and at each of `cuts`, recall@1 in the low band, and the AUC of right unproven pairs
    against the rest."""
    low = [c for c in cases if c["band"] == LOW_BAND]
    pos = [p[0] for c in cases for p in c["pairs"] if p[2] and not p[1]]
    neg = [p[0] for c in cases for p in c["pairs"] if not p[2] and not p[1]]
    return {
        "cases": len(cases),
        "proof_hits": sum(map(proof_hit, cases)),
        "at": {
            label: {"cut": t, "pairs": left_at(cases, t), "hits": sum(hit_at(c, t) for c in cases)}
            for label, t in {"0": 0.0, **cuts}.items()
        },
        "recall_at_1_low_band": {"n": len(low), "right": sum(map(top_right, low))},
        "auc": auc(pos, neg) if pos and neg else None,
    }


def rule(
    arms: Mapping[str, Mapping[str, Sequence[Mapping[str, Any]]]], cuts: Mapping[str, float]
) -> Doc:
    """The Question's rule over the rule datasets' cases of both arms at each arm's cut."""
    plain, inst = arms["plain"], arms["instructed"]
    checks: Doc = {}
    for name, most in MOST_LEFT.items():
        p, i = left_at(plain[name], cuts["plain"]), left_at(inst[name], cuts["instructed"])
        checks[f"pairs_{name}"] = {"plain": p, "instructed": i, "passes": i <= most * p}
    lost = [
        f"{name}/{c['id']}"
        for name in RULE_DATASETS
        for c, ci in zip(plain[name], inst[name], strict=True)
        if hit_at(c, 0.0) and not hit_at(ci, cuts["instructed"])
    ]
    checks["no_hit_lost"] = {"lost": lost, "passes": not lost}
    return {"checks": checks, "instructed_wins": all(c["passes"] for c in checks.values())}


def score(captures: Sequence[Mapping[str, Any]]) -> Doc:
    """Each arm's keeps-all cut and its `NEAR_ALL` cut over the rule datasets together, the
    metrics per dataset and arm, and the rule. Nothing from a private repository."""
    arms: dict[str, dict[str, list[Doc]]] = {a: {} for a in ARMS}
    for doc in captures:
        arms[doc["arm"]][doc["dataset"]["name"]] = doc["cases"]
    missing = [f"{a}/{n}" for a in ARMS for n in RULE_DATASETS if n not in arms[a]]
    if missing:
        raise ValueError(f"no capture of {', '.join(missing)}")
    for name in RULE_DATASETS:
        if [c["id"] for c in arms["plain"][name]] != [c["id"] for c in arms["instructed"][name]]:
            raise ValueError(f"{name}: the arms' cases differ")
    cuts: dict[str, dict[str, float]] = {}
    for arm in ARMS:
        hits = [h for n in RULE_DATASETS for h in cosine_route(arms[arm][n])]
        cuts[arm] = {"keeps_all": highest_cut(hits, 1.0), "near_all": highest_cut(hits, NEAR_ALL)}
    at_cut = {a: cuts[a]["keeps_all"] for a in ARMS}
    return {
        "entry": ENTRY,
        "instruction": INSTRUCTION,
        "cuts": cuts,
        "datasets": {
            arm: {n: dataset_metrics(cases, cuts[arm]) for n, cases in by_name.items()}
            for arm, by_name in arms.items()
        },
        "rule": rule(arms, at_cut),
    }


def private_side(score_doc: Mapping[str, Any], privates: Sequence[Mapping[str, Any]]) -> Doc:
    """The private side reading at each arm's keeps-all cut of `score_doc`: the pairs the
    sweep's rule would judge there, and the labelled counts and AUCs. It is written under the
    private home only (ADR-0014, decision 4), never into the score."""
    side: Doc = {"entry": ENTRY}
    for p in privates:
        cut = score_doc["cuts"][p["arm"]]["keeps_all"]
        side[p["arm"]] = {
            "cut": cut,
            "pairs": next(g for g in p["grid"] if g["cut"] == cut),
            "labelled": p["labelled"],
        }
    return side


# --- private -------------------------------------------------------------------------------


def embed_codes(codes: Mapping[str, str], embedder: Embedder) -> dict[str, np.ndarray]:
    """Each code's vector as v3 embeds a unit's (whole, or the mean of its pieces; pieces cut
    at line starts, where `embed_raw` would use statement starts), in one `embed` call."""
    pieces: list[str] = []
    owners: list[str] = []
    for uid, code in codes.items():
        for piece in split(code, embedder):
            pieces.append(piece)
            owners.append(uid)
    if not pieces:
        return {}
    rows = embedder.embed(pieces)
    return {uid: rows[[o == uid for o in owners]].mean(axis=0) for uid in codes}


def old_code(store: Path, ids: Collection[str]) -> dict[str, str]:
    """Each id's embedded code in the old store at `store`, opened read-only, in one scan; ids
    it lacks are left out. Raises when one id has two different codes."""
    found: dict[str, set[str]] = {}
    with closing(sqlite3.connect(f"file:{store}?mode=ro", uri=True)) as db:
        for uid, data in db.execute("SELECT id, data FROM units"):
            if uid in ids:
                found.setdefault(uid, set()).add(json.loads(data)["code"])
    if any(len(codes) > 1 for codes in found.values()):
        raise ValueError("an old store id has two different codes")
    return {uid: codes.pop() for uid, codes in found.items()}


@dataclass(frozen=True)
class Labelled:
    layer: str
    a: str
    b: str
    worth: bool


def labelled_pairs(judged: Path) -> list[Labelled]:
    """The hand-labelled unit pairs of the sweep's reads under `judged` (`labels.json` joined
    with `keys.json`), file pairs left out. (`prompt_set.run_pairs` reads the same files but
    leaves out `inside_containers`.)"""
    labels = json.loads((judged / "labels.json").read_text(encoding="utf-8"))
    keys = json.loads((judged / "keys.json").read_text(encoding="utf-8"))
    out = []
    for layer in UNIT_LAYERS:
        for item, label in labels.get(layer, {}).items():
            a, b = keys[layer][item]["read"]
            out.append(Labelled(layer, a, b, bool(label["worth"])))
    return out


def labelled_auc(pairs: Sequence[Labelled], cosine: Mapping[Labelled, float]) -> Doc:
    """Per layer and in all: counts, and the AUC of worth against not, where both exist."""

    def one(ps: Sequence[Labelled]) -> Doc:
        pos = [cosine[p] for p in ps if p.worth and p in cosine]
        neg = [cosine[p] for p in ps if not p.worth and p in cosine]
        return {
            "pairs": len(ps),
            "scored": len(pos) + len(neg),
            "worth": len(pos),
            "auc": auc(pos, neg) if pos and neg else None,
        }

    return {
        "all": one(pairs),
        **{lay: one([p for p in pairs if p.layer == lay]) for lay in UNIT_LAYERS},
    }


def judged_on_grid(levels: Mapping[Level, Units]) -> list[Doc]:
    """At every cut of `GRID`, the pairs the sweep's rule would judge per level and in all."""
    counts = {}
    for lv, us in levels.items():
        cosines = np.sort([c for *_, c in judged_pairs(us, us.top(), -np.inf)])
        counts[lv.value] = len(cosines) - np.searchsorted(cosines, GRID, "left")
    return [
        {
            "cut": t,
            **{lv: int(n[k]) for lv, n in counts.items()},
            "total": int(sum(n[k] for n in counts.values())),
        }
        for k, t in enumerate(GRID)
    ]


def private_reading(root: Path, rev: str, arm: str, data: Path) -> Doc:
    """`arm`'s rebuild of the repository at `root` and `rev` in `data`, and its counts."""
    config = arm_config(config_arg(BASES["hono"]), arm)
    claim_data_dir(data, config)
    embedder = arm_embedder(arm, config)
    repo = pipeline.make_repo(root)
    commit = repo.resolve(rev)
    home = private_home(root)
    with closing(pipeline.make_store(data)) as store:
        index = pipeline.make_index(data)
        key = pipeline.build_key(config, embedder.identity)
        info = pipeline.find_build(store.get_builds(), commit, key)
        if info is None:
            parser = pipeline.make_parser()
            info = pipeline.build_index(repo, parser, embedder, index, store, config, commit).info
        pipeline.load_build(index, store, info)
        units = all_units(index, store, build_ids(data, info.build))
    levels = {
        lv: Units.of([u for u in units[lv][0] if in_scope(u, config)], units[lv][1])
        for lv in LEVELS
    }
    raw = {uid: v for lv in LEVELS for uid, v in units[lv][1].items()}
    pairs = labelled_pairs(home / "judged")
    ids = {x for p in pairs for x in (p.a, p.b)}
    rebuilt = ids & raw.keys()
    fallback = old_code(home / "sweep-data" / "store.sqlite", ids - rebuilt)
    raw |= embed_codes(fallback, embedder)
    known = sorted(ids & raw.keys())
    unit = (
        dict(zip(known, normalise_rows(np.stack([raw[i] for i in known])), strict=True))
        if known
        else {}
    )
    cosine = {p: float(unit[p.a] @ unit[p.b]) for p in pairs if p.a in unit and p.b in unit}
    return {
        **arm_header(arm, config, embedder),
        "target": {"name": root.name, "private": True},
        "commit": commit,
        "build": info.build,
        "scope": {lv.value: len(us.units) for lv, us in levels.items()},
        "grid": judged_on_grid(levels),
        "labelled": {
            **labelled_auc(pairs, cosine),
            "units": len(ids),
            "from_rebuild": len(rebuilt),
            "from_old_store": len(fallback),
            "unscored_pairs": len(pairs) - len(cosine),
        },
    }


# --- command line --------------------------------------------------------------------------


def main(argv: Sequence[str] | None = None) -> int:
    a = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = a.add_subparsers(dest="command", required=True)
    c = sub.add_parser("capture", help="one arm's pairs on one dataset")
    c.add_argument("dataset", help="a folder name under experiments/datasets/")
    c.add_argument("--arm", choices=ARMS, required=True)
    c.add_argument("--out", type=Path, help="the capture JSON (default: stdout)")
    p = sub.add_parser("private", help="one arm's counts on a private repository")
    p.add_argument("--repo", type=Path, required=True)
    p.add_argument("--commit", required=True)
    p.add_argument("--arm", choices=ARMS, required=True)
    p.add_argument("--data", type=Path, help="index and store (default: the private home)")
    p.add_argument("--out", type=Path, help="the counts JSON (default: the private home)")
    s = sub.add_parser("score", help="apply the rule to the captures")
    s.add_argument("captures", type=Path, nargs="+")
    s.add_argument("--out", type=Path, help="the score JSON (default: stdout)")
    s.add_argument(
        "--private",
        type=Path,
        action="append",
        default=[],
        help="a `private` output, read at each arm's cut; needs --repo",
    )
    s.add_argument("--repo", type=Path, help="the private repository the --private files are of")
    s.add_argument(
        "--private-out", type=Path, help="the private side reading (default: the private home)"
    )
    args = a.parse_args(argv)
    prog = "instruction_check"
    try:
        if args.command == "capture":
            emit(capture(args.dataset, args.arm), args.out)
        elif args.command == "private":
            root = private_root(prog, args.repo, sends=False)
            home = private_home(root)
            data = private_out(prog, root, args.data or home / f"instruction-{args.arm}-data")
            out = private_out(prog, root, args.out or home / f"instruction-{args.arm}.json")
            doc = private_reading(root, args.commit, args.arm, data)
            emit(doc, out)
            lab = doc["labelled"]
            print(
                f"{args.arm}: AUC {lab['all']['auc']} over {lab['all']['scored']} labelled "
                f"pairs; {lab['unscored_pairs']} unscored",
                file=sys.stderr,
            )
        else:
            read = [json.loads(f.read_text(encoding="utf-8")) for f in args.captures]
            doc = score(read)
            emit(doc, args.out)
            print(f"instructed wins: {doc['rule']['instructed_wins']}", file=sys.stderr)
            if args.private:
                root = private_root(prog, args.repo, sends=False)
                default = private_home(root) / "instruction-side.json"
                out = private_out(prog, root, args.private_out or default)
                privates = [json.loads(f.read_text(encoding="utf-8")) for f in args.private]
                emit(private_side(doc, privates), out)
    except ValueError as e:
        sys.exit(f"{prog}: {e}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
