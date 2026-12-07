"""The free readings of the Python threshold check on toki
(`experiments/logs/2026-12-07-phase1-python-thresholds.md`): the grammar comparison and the
glob check. No model, no embedder.

    uv run python -m experiments.python_grammar OUT_FILE

**Grammar comparison.** For toki (`configs/v3-toki.toml`) and hono (`src/toki/configs/v3.toml`),
each at its pinned commit: the units under the source roots of the files the config keeps,
before F4. Per target, the statements of each function and of each sub-block, and the named
nodes of each run of `RUN_LENGTH` statements (`statement_runs`, over functions and sub-blocks,
as stage 2 hashes them), each as quantiles, with the share each floor of the config cuts:
functions under `min_statements`, sub-blocks under `min_block_statements`, runs under
`hash_min_nodes`.

**Glob check**. For each exclude glob v3 adds to v2 (the Python
ones), the files of toki at its pinned commit it matches, and those of them under the source
roots, which look like real source.
"""

import argparse
from collections.abc import Sequence
from pathlib import Path

from experiments.common import load_target_units, under_roots
from experiments.target import HONO, TOKI, TOKI_CONFIG, Target
from toki.adapters.files import load_config, write_json
from toki.model import Config, Level, Unit, glob_matches, statement_runs

CONFIGS = Path(__file__).resolve().parent.parent / "src" / "toki" / "configs"
QUANTILES = (0.1, 0.25, 0.5, 0.75, 0.9)


def spread(values: Sequence[int], floor: int) -> dict[str, object]:
    """The count, mean and quantiles (nearest rank) of `values`, and the share under `floor`."""
    s = sorted(values)
    n = len(s)
    return {
        "n": n,
        "mean": sum(s) / n if n else None,
        "quantiles": {str(q): s[min(n - 1, int(q * n))] for q in QUANTILES} if n else {},
        "floor": floor,
        "under_floor": sum(v < floor for v in s) / n if n else None,
    }


def grammar(units: Sequence[Unit], config: Config) -> dict[str, object]:
    """Statements per function and per sub-block, and named nodes per statement run, of the
    units under `config.source_roots`, each with the share its floor cuts."""
    mine = [u for u in units if under_roots(u.file, config.source_roots)]
    funcs = [len(u.statements) for u in mine if u.level is Level.FUNCTION]
    blocks = [len(u.statements) for u in mine if u.level is Level.BLOCK]
    runs = [sum(s.nodes or 0 for s in w) for u in mine for w, _ in statement_runs(u)]
    return {
        "files": len({u.file for u in mine}),
        "function_statements": spread(funcs, config.min_statements),
        "block_statements": spread(blocks, config.min_block_statements),
        "run_nodes": spread(runs, config.hash_min_nodes),
    }


def glob_check(files: Sequence[str], added: Sequence[str], roots: Sequence[str]) -> list[object]:
    """Each glob in `added` with the files of `files` it matches, and those under `roots`."""
    out: list[object] = []
    for glob in added:
        hit = [f for f in files if glob_matches(f, glob)]
        mine = [f for f in hit if under_roots(f, roots)]
        out.append({"glob": glob, "files": hit, "under_roots": mine})
    return out


def main(argv: Sequence[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    p.add_argument("out_file", type=Path)
    args = p.parse_args(argv)
    v2, v3 = (load_config(CONFIGS / f"{v}.toml") for v in ("v2", "v3"))
    targets: tuple[tuple[Target, Config], ...] = ((TOKI, load_config(TOKI_CONFIG)), (HONO, v3))
    readings: dict[str, object] = {}
    repos = {}
    for target, config in targets:
        repos[target.name], units = load_target_units(config, target)
        readings[target.name] = {"config": config.version, **grammar(units, config)}
    toki_config = targets[0][1]
    added = [g for g in v3.exclude_globs if g not in v2.exclude_globs]
    files = repos[TOKI.name].files_at(TOKI.commit)
    globs = glob_check(files, added, toki_config.source_roots)
    write_json(args.out_file, {"grammar": readings, "globs": globs})
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
