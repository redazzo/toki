"""The sweep's groups on hono under a config.

    uv run python -m experiments.floor_sweep --config FILE --data DIR
        [--repo PATH] [--rev REV] [--out FILE]

Indexes `--rev` of `--repo` into `--data` under the config unless a build there can serve it
(as `toki index` reuses one), then runs `pipeline.sweep` (no judge since ADR-0027) and counts
its groups and pairs. Until 2026-12-14 it also counted the judge calls the sweep's budget
allowed; that reading is at tag `judge-final`. The defaults are sweep step 2's hono clone
and commit (the core adapters declared deliberate copies;
`experiments/logs/2026-11-30-sweep-step2-hono.md`). Any other `--repo` may be private, so
`--data` and `--out` must then lie outside this repository and the target (ADR-0034,
decision 8). The output and its use: `experiments/README.md`, "Floor sweep".
"""

import argparse
import sys
from collections import Counter
from collections.abc import Sequence
from contextlib import closing
from pathlib import Path

from experiments.common import config_arg, emit
from experiments.sweep import private_out
from experiments.target import REPO_ROOT
from toki import pipeline
from toki.model import Config, SweepResult, config_to_mapping

REPO = REPO_ROOT / ".cache/targets/hono-sweep-step2"
REV = "92f4a6f5734a646bb97398759486a290e12b0422"  # hono 676c8f80 plus the sweep file


def counts(result: SweepResult) -> dict[str, object]:
    """What a sweep reading needs: scope, deliberate copies, groups per layer and level."""
    report = result.to_dict()
    layers = Counter(f"{g.layer.value} {g.level.value}" for g in result.groups)
    pairs = sum(len(g.pairs) for g in result.groups)
    return {k: report[k] for k in ("in_scope", "built", "deliberate")} | {
        "groups": len(result.groups),
        "groups_by_layer": dict(layers),
        "pairs": pairs,
    }


def sweep_counts(repo_root: Path, data: Path, config: Config, rev: str) -> dict[str, object]:
    """The counts of the sweep of `rev` under `config`, from the build in `data`."""
    with closing(pipeline.make_store(data)) as store:
        result = pipeline.sweep(
            pipeline.make_repo(repo_root), pipeline.make_index(data), store, config, rev,
            key=pipeline.build_key(config),
        )  # fmt: skip
    return counts(result)


def main(argv: Sequence[str] | None = None) -> int:
    a = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    a.add_argument("--config", type=Path, required=True)
    a.add_argument("--data", type=Path, required=True)
    a.add_argument("--repo", type=Path, default=REPO)
    a.add_argument("--rev", default=REV)
    a.add_argument("--out", type=Path)
    args = a.parse_args(argv)
    if args.repo.resolve() != REPO.resolve():  # maybe private: its files stay out of the tree
        root = args.repo.resolve()
        args.data = private_out("floor_sweep", root, args.data)
        if args.out is not None:
            args.out = private_out("floor_sweep", root, args.out)
    config = config_arg(args.config)
    index = pipeline.run_index(args.repo, args.data, config, args.rev)  # reuses a published build
    print(f"index: {index.info.functions} functions, {index.info.blocks} blocks, "
          f"reused {index.reused}", file=sys.stderr)  # fmt: skip
    doc = {
        "rev": args.rev,
        "config": config_to_mapping(config),
        "index": {
            "build": index.info.build,
            "functions": index.info.functions,
            "blocks": index.info.blocks,
            "reused": index.reused,
        },
        "sweep": sweep_counts(args.repo, args.data, config, args.rev),
    }
    emit(doc, args.out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
