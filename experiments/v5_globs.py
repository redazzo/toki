"""v5's glob check (`experiments/logs/2026-12-10-phase1-v5-globs.md`): which files of four Python
repositories the build and migrations globs of v4 and of v5 drop, and how many files under
each repository's source roots each config leaves to parse. No model, no embedder.

    uv run python -m experiments.v5_globs OUT_FILE

For each target at its pinned commit, with `source_roots` set to its package directory: each
glob v4 has and v5 does not, and each v5 has and v4 does not, with the files it matches and
those of them under the roots (`python_grammar.glob_check`); and, per config, the files under
the roots that toki parses and the config keeps (`pipeline.source_files`).
"""

import argparse
import dataclasses
from collections.abc import Sequence
from pathlib import Path

from experiments.common import under_roots
from experiments.python_grammar import glob_check
from experiments.target import DJANGO, PYPA_BUILD, REDIS_PY, TOKI, Target, fetch
from toki import pipeline
from toki.adapters.files import load_config, write_json

CONFIGS = Path(__file__).resolve().parent.parent / "src" / "toki" / "configs"
# Each target with its package directory, the root its own code sits under.
TARGETS: tuple[tuple[Target, tuple[str, ...]], ...] = (
    (TOKI, ("src/toki",)),
    (PYPA_BUILD, ("src",)),
    (REDIS_PY, ("redis",)),
    (DJANGO, ("django",)),
)


def main(argv: Sequence[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    p.add_argument("out_file", type=Path)
    args = p.parse_args(argv)
    v4, v5 = (load_config(CONFIGS / f"{v}.toml") for v in ("v4", "v5"))
    removed = [g for g in v4.exclude_globs if g not in v5.exclude_globs]
    added = [g for g in v5.exclude_globs if g not in v4.exclude_globs]
    targets: dict[str, object] = {}
    for target, roots in TARGETS:
        files = pipeline.make_repo(fetch(target)).files_at(target.commit)
        under = [f for f in files if under_roots(f, roots)]
        parseable = {
            c.version: len(pipeline.source_files(dataclasses.replace(c, source_roots=roots), under))
            for c in (v4, v5)
        }
        targets[target.name] = {
            **target.to_dict(),
            "source_roots": list(roots),
            "files": len(files),
            "under_roots": len(under),
            "parseable_under_roots": parseable,
            "removed": glob_check(files, removed, roots),
            "added": glob_check(files, added, roots),
        }
    write_json(args.out_file, {"removed": removed, "added": added, "targets": targets})
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
