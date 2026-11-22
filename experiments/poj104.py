"""POJ-104 as an embedding-only sanity check (D7): each C/C++ program is one unit, embedded
whole with no parser, alignment or judge, and scored by MAP@R over its problem class.

    uv run --group models python -m experiments.poj104 [ARCHIVE] [--per-class N]
        [--config FILE] [--out FILE]

The archive is CodeXGLUE's `programs.tar.gz` (104 problems, 500 programs each), fetched into
`.cache/poj104/` and checked against a pinned SHA-256. Programs are read from it in memory,
never extracted, and are untrusted data. The default classes are CodeXGLUE's test split.
"""

import argparse
import hashlib
import random
import sys
import tarfile
import time
import urllib.request
from collections import defaultdict
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, replace
from pathlib import Path

import numpy as np

from experiments.common import SEED, config_arg, emit
from experiments.target import REPO_ROOT
from yotadiff import pipeline
from yotadiff.model import Config, Level, LineRange, Representation, Unit, config_to_mapping
from yotadiff.model.records import apply_transform, normalise_rows
from yotadiff.ports import Embedder
from yotadiff.stages.embed import embed_raw, fit_transform

URL = "https://drive.usercontent.google.com/download?id=0B2i-vWnOu7MxVlJwQXN6eVNONUU&export=download&confirm=t"
SHA256 = "c0b8ef3ee9c9159c882dc9337cb46da0e612a28e24852a83f8a1cd68c838f390"
CACHE = REPO_ROOT / ".cache" / "poj104"
TEST_CLASSES = tuple(range(81, 105))  # CodeXGLUE: train 1-64, valid 65-80, test 81-104


@dataclass(frozen=True, slots=True)
class Program:
    label: int  # the problem it solves
    name: str  # its path in the archive
    code: str


def fetch(cache: Path = CACHE) -> Path:
    """The archive under `cache`, downloaded if absent. Raises `RuntimeError` when its
    SHA-256 is not the pinned one (the download is then removed)."""
    dest = cache / "programs.tar.gz"
    if not dest.exists():
        cache.mkdir(parents=True, exist_ok=True)
        part = dest.with_suffix(".part")
        urllib.request.urlretrieve(URL, part)
        part.rename(dest)
    with dest.open("rb") as f:
        digest = hashlib.file_digest(f, "sha256").hexdigest()
    if digest != SHA256:
        dest.unlink()
        raise RuntimeError(f"{dest} has SHA-256 {digest}, not {SHA256}")
    return dest


def load(
    archive: Path,
    classes: Iterable[int] = TEST_CLASSES,
    per_class: int | None = None,
    seed: int = SEED,
) -> list[Program]:
    """The programs of `classes` (`ProgramData/<label>/<n>.txt`), by label then name;
    `per_class` of each, drawn with `seed`, when given. Bytes that are not UTF-8 are replaced."""
    wanted = set(classes)
    found: dict[int, list[Program]] = defaultdict(list)
    with tarfile.open(archive, "r:gz") as tar:
        for member in tar:
            parts = member.name.split("/")
            if not member.isfile() or len(parts) != 3 or not parts[1].isdigit():
                continue
            label = int(parts[1])
            if label in wanted:
                data = tar.extractfile(member)
                assert data is not None
                code = data.read().decode("utf-8", "replace")
                found[label].append(Program(label, member.name, code))
    rng = random.Random(seed)
    out: list[Program] = []
    for label in sorted(found):
        group = sorted(found[label], key=lambda p: p.name)
        if per_class is not None and per_class < len(group):
            group = sorted(rng.sample(group, per_class), key=lambda p: p.name)
        out.extend(group)
    return out


def map_at_r(vectors: np.ndarray, labels: Sequence[int], chunk: int = 1024) -> float:
    """Mean average precision at R by cosine, R being the number of other programs in the
    query's class: AP@R = (1/R) Σ_{i≤R} P@i · rel(i), the query itself left out."""
    x = normalise_rows(vectors)
    y = np.asarray(labels)
    others = np.bincount(y)[y] - 1  # R per query: the rest of its class
    aps: list[float] = []
    for lo in range(0, len(x), chunk):
        sims = x[lo : lo + chunk] @ x.T
        for row, i in enumerate(range(lo, min(lo + chunk, len(x)))):
            sims[row, i] = -np.inf
            r = int(others[i])
            if r == 0:
                continue
            top = np.argpartition(-sims[row], r - 1)[:r]
            top = top[np.argsort(-sims[row, top], kind="stable")]
            rel = y[top] == y[i]
            aps.append(float(np.sum(np.cumsum(rel)[rel] / (np.flatnonzero(rel) + 1)) / r))
    return float(np.mean(aps)) if aps else 0.0


def run(programs: Sequence[Program], embedder: Embedder, config: Config) -> dict[str, object]:
    """Embed each program whole (long ones split and averaged, as stage 3 does) and score
    MAP@R on the raw vectors and after `config.transform`, fitted on these vectors.

    Raises `ValueError` unless `config.representation` is `original` (there is no parser for
    C to normalise with).
    """
    if config.representation is not Representation.ORIGINAL:
        raise ValueError(f"POJ-104 embeds original code, not {config.representation}")
    units = [
        Unit(p.name, p.name, Level.FUNCTION, LineRange(1, p.code.count("\n") + 1), p.code)
        for p in programs
    ]
    started = time.perf_counter()
    raw = embed_raw(units, embedder, config)
    seconds = time.perf_counter() - started
    labels = [p.label for p in programs]
    transformed = apply_transform(raw, fit_transform(raw, config), parts=1)
    return {
        "programs": len(programs),
        "classes": len(set(labels)),
        "map_at_r_raw": map_at_r(raw, labels),
        "map_at_r_transformed": map_at_r(transformed, labels),
        "embed_s": round(seconds, 1),
    }


def main(argv: Sequence[str] | None = None) -> int:
    a = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    a.add_argument("archive", type=Path, nargs="?", help="programs.tar.gz (default: fetch it)")
    a.add_argument("--per-class", type=int, help="programs drawn per class (default: all)")
    a.add_argument("--seed", type=int, default=SEED)
    a.add_argument("--config", type=Path, help="a versioned TOML config (default: v0)")
    a.add_argument("--out", type=Path, help="write the run's JSON here (default: stdout)")
    args = a.parse_args(argv)
    # No parser for C: embed original code whatever the config says, and record that.
    config = replace(config_arg(args.config), representation=Representation.ORIGINAL)
    archive = args.archive or fetch()
    programs = load(archive, per_class=args.per_class, seed=args.seed)
    embedder = pipeline.make_embedder(config)
    doc = {
        "dataset": {"name": "poj104", "url": URL, "sha256": SHA256, "classes": list(TEST_CLASSES),
                    "per_class": args.per_class, "seed": args.seed},
        "embedder": embedder.name,
        "config": config_to_mapping(config),
        "metrics": run(programs, embedder, config),
    }  # fmt: skip
    emit(doc, args.out)
    print(f"MAP@R {doc['metrics']}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
