"""The sweep's groups and judge calls on hono under a config, with no model judging.

    uv run python -m experiments.floor_sweep --config FILE --data DIR
        [--repo PATH] [--rev REV] [--out FILE]

Indexes `--rev` of `--repo` into `--data` under the config unless a build there can serve it
(as `toki index` reuses one), then runs `pipeline.sweep` on a copy of `--data` twice, with
`runner.FlagAllJudge` (no model, every pair flagged): within the config's
`sweep_judge_budget`, and with no budget, which counts every call an empty verdict cache
would need. Verdicts `--data` already caches are not calls, so give it a directory that only
`toki index` or this script has written to. The defaults are sweep step 2's hono clone
and commit (the core adapters declared deliberate copies;
`experiments/logs/2026-11-30-sweep-step2-hono.md`). Any other `--repo` may be private, so
`--data` and `--out` must then lie outside this repository and the target (ADR-0014,
decision 4). The output and its use: `experiments/README.md`, "Floor sweep".
"""

import argparse
import shutil
import sys
import tempfile
from collections import Counter
from collections.abc import Sequence
from contextlib import closing
from dataclasses import replace
from pathlib import Path

from experiments.common import config_arg, emit
from experiments.runner import FlagAllJudge
from experiments.sweep import private_out
from experiments.target import REPO_ROOT
from toki import pipeline
from toki.model import Config, SweepResult, config_to_mapping

REPO = REPO_ROOT / ".cache/targets/hono-sweep-step2"
REV = "92f4a6f5734a646bb97398759486a290e12b0422"  # hono 676c8f80 plus the sweep file
UNBOUNDED = 10**9


def counts(result: SweepResult) -> dict[str, object]:
    """What a sweep's budget reading needs: scope, groups per layer and level, judging."""
    report = result.to_dict()
    layers = Counter(f"{g.group.layer.value} {g.group.level.value}" for g in result.groups)
    keep = ("in_scope", "built", "queue", "judged_groups", "skipped_groups", "calls",
            "left_out", "deliberate")  # fmt: skip
    pairs = sum(len(g.pairs) for g in result.groups)
    return {k: report[k] for k in keep} | {"queued_by_layer": dict(layers), "queued_pairs": pairs}


def sweep_counts(repo_root: Path, data: Path, config: Config, rev: str) -> dict[str, object]:
    """The sweep of `rev` within the config's budget and without one, each on a fresh copy of
    `data`, so neither reads verdicts the other cached."""
    out: dict[str, object] = {}
    for name, budget in (("budget", config.sweep_judge_budget), ("unbounded", UNBOUNDED)):
        c = replace(config, sweep_judge_budget=budget)
        with tempfile.TemporaryDirectory() as tmp:
            copy = Path(tmp) / "data"
            shutil.copytree(data, copy)
            with closing(pipeline.make_store(copy)) as store:
                result = pipeline.sweep(
                    pipeline.make_repo(repo_root), pipeline.make_index(copy), store,
                    FlagAllJudge(c.prompt_version), c, rev,
                    key=pipeline.build_key(c),
                )  # fmt: skip
        out[name] = counts(result)
    return out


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
        **sweep_counts(args.repo, args.data, config, args.rev),
    }
    emit(doc, args.out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
