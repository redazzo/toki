"""One-off driver of the CPU model cut entry: the seconds the first index of a dataset's
target takes under any config, timed as `cpu_cut.capture` times its arms' (the model loaded
first, then `ensure_index` alone, into a new data folder).

    PYTHONPATH=. uv run python \
        experiments/logs/runs/2026-12-27-phase1-cpu-model-cut/driver/time_index.py \
        DATASET CONFIG

Kept as it ran. It timed the reference's config (`experiments/configs/v3-instructed.toml`,
Qwen3-Embedding-0.6B with the instruction) on reimpl-v1, for `reference-index-reimpl-v1.json`.
"""

import json
import os
import sys
import tempfile
import time
from dataclasses import replace
from pathlib import Path

import torch

from experiments.common import config_arg
from experiments.runner import check_target, ensure_index, load_dataset, open_ports, scratch_clone
from experiments.target import REPO_ROOT, TARGETS
from toki import pipeline
from toki.model import config_to_mapping


def main(name: str, config_file: str) -> int:
    ds = load_dataset(REPO_ROOT / "experiments" / "datasets" / name / "dataset.json")
    config = replace(config_arg(Path(config_file)), embedding_threshold=0.0)
    pinned = check_target(ds, TARGETS.values())
    embedder = pipeline.make_embedder(config)
    with (
        tempfile.TemporaryDirectory() as data,
        scratch_clone(pinned) as root,
        open_ports(root, Path(data), config, embedder) as ports,
    ):
        started = time.perf_counter()
        info = ensure_index(ds, ports, config)
        index_s = time.perf_counter() - started
    doc = {
        "dataset": {"name": ds.name, "version": ds.version, "commit": info.commit},
        "embedder": embedder.identity,
        "config": config_to_mapping(config),
        "seconds": {"index": round(index_s, 1), "cpus": os.cpu_count()},
        "torch": torch.__version__,
    }
    sys.stdout.write(json.dumps(doc, indent=2) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1], sys.argv[2]))
