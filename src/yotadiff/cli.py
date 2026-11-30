"""The entry point: builds the versioned Config (N4) and runs the pipeline.

    yotadiff index <repo> --rev REV --data DIR [--config FILE] [--if-missing]
    yotadiff check <repo> --base REV --head REV --data DIR [--config FILE] [--out FILE]
    yotadiff sweep <repo> --rev REV --data DIR [--config FILE] [--out FILE]

Without `--config` the built-in defaults are used, which are `config/v0.toml`. Exit codes:
0 on success, and from `check` also when it failed open (N6); 1 when `index` or `sweep`
fails, `sweep` cannot write its report, or every judge call `sweep` made failed (the report
is still written); 2 for a bad command line or config file; 3 when
`index` finds no unit at the commit past the F4 filter, so there is nothing to index and no
build for a check of that commit (`EXIT_NOTHING_TO_INDEX`).
"""

import argparse
import sys
from collections.abc import Sequence
from importlib.metadata import version
from pathlib import Path

from yotadiff.adapters.files import dumps_json, load_config, write_json
from yotadiff.model import SWEEP_FAILURES_IN_A_ROW, Config, ConfigError, SweepResult, YotadiffError

# The version of the built-in defaults; `config/v0.toml` spells the same values out.
DEFAULT_CONFIG_VERSION = "v0"
# `index` found no unit to index: not a failure, but no check of that base can compare anything.
EXIT_NOTHING_TO_INDEX = 3


def main(argv: Sequence[str] | None = None) -> int:
    """Parse the command line and return an exit code."""
    parser = _parser()
    args = parser.parse_args(argv)
    if args.command is None:
        parser.print_help(sys.stderr)
        return 0
    try:
        config = load_config(args.config) if args.config else Config(DEFAULT_CONFIG_VERSION)
    except ConfigError as e:
        print(f"yotadiff: bad config: {e}", file=sys.stderr)
        return 2
    handlers = {"index": _index, "check": _check, "sweep": _sweep}
    return handlers[args.command](args, config)


def _index(args: argparse.Namespace, config: Config) -> int:
    from yotadiff import pipeline  # imported here: it loads the adapters' heavy modules

    try:
        result = pipeline.run_index(
            args.repo, args.data, config, args.rev, if_missing=args.if_missing
        )
    except pipeline.NothingToIndexError as e:
        print(f"yotadiff index: nothing to index: {e}", file=sys.stderr)
        return EXIT_NOTHING_TO_INDEX
    except YotadiffError as e:
        print(f"yotadiff index: {e}", file=sys.stderr)
        return 1
    if result.prune_error is not None:
        print(
            f"yotadiff index: indexed, but old builds were not pruned: {result.prune_error}",
            file=sys.stderr,
        )
    sys.stdout.write(dumps_json(result.to_dict()))
    return 0


def _check(args: argparse.Namespace, config: Config) -> int:
    from yotadiff import pipeline  # imported here: it loads the adapters' heavy modules

    result = pipeline.run_check(args.repo, args.data, config, args.base, args.head)
    if result.failure is not None:
        f = result.failure
        print(
            f"yotadiff check: failed open at {f.stage}: {f.error_type}: {f.message}",
            file=sys.stderr,
        )
    _emit("check", result.to_dict(), args.out)  # a write failure still fails open
    return 0


def _sweep(args: argparse.Namespace, config: Config) -> int:
    from yotadiff import pipeline  # imported here: it loads the adapters' heavy modules

    try:
        result = pipeline.run_sweep(args.repo, args.data, config, args.rev)
    except YotadiffError as e:  # a setup error: no report (ADR-0015, decision 3)
        print(f"yotadiff sweep: {e}", file=sys.stderr)
        return 1
    _sweep_notes(result, config)
    written = _emit("sweep", result.to_dict(), args.out)
    all_failed = result.calls > 0 and result.failed_calls == result.calls
    return 0 if written and not all_failed else 1


def _sweep_notes(result: SweepResult, config: Config) -> None:
    """Say on stderr what the report alone would leave easy to miss: a level with no unit in
    scope, groups the budget left unjudged, and failed judge calls."""
    built = dict(result.built)
    for level, n in result.in_scope:
        if n == 0 and built.get(level, 0) > 0:
            print(
                f"yotadiff sweep: no {level.value} in scope of {built[level]} built; "
                f"check source_roots {config.source_roots!r}",
                file=sys.stderr,
            )
    if result.skipped_groups:
        noun = "group" if result.skipped_groups == 1 else "groups"
        print(
            f"yotadiff sweep: judged {result.judged_groups} of {len(result.groups)} groups; "
            f"{result.skipped_groups} {noun} left unjudged by sweep_judge_budget "
            f"({config.sweep_judge_budget} calls)",
            file=sys.stderr,
        )
    if result.failed_calls:
        stopped = (
            f"; judging stopped after {SWEEP_FAILURES_IN_A_ROW} failed calls in a row"
            if result.judge_stopped
            else ""
        )
        print(
            f"yotadiff sweep: {result.failed_calls} of {result.calls} judge calls failed"
            f"{stopped}; the store's failure events (step judge) say why",
            file=sys.stderr,
        )


def _emit(command: str, document: dict[str, object], out: Path | None) -> bool:
    """Write `document` as JSON to `out`, or to stdout without one. False, after saying why
    on stderr, when `out` cannot be written."""
    if out is None:
        sys.stdout.write(dumps_json(document))
        return True
    try:
        write_json(out, document)
    except OSError as e:
        print(f"yotadiff {command}: cannot write {out}: {e}", file=sys.stderr)
        return False
    return True


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="yotadiff", description="Diff-driven similar-function detection."
    )
    parser.add_argument("--version", action="version", version=f"yotadiff {version('yotadiff')}")
    commands = parser.add_subparsers(dest="command", metavar="COMMAND")

    def common(p: argparse.ArgumentParser) -> None:
        p.add_argument("repo", type=Path, help="the git repository")
        p.add_argument(
            "--data",
            type=Path,
            required=True,
            help="directory holding the index and the store (index/, store.sqlite)",
        )
        p.add_argument("--config", type=Path, help="a versioned TOML config (default: v0)")

    index = commands.add_parser("index", help="index every unit at one commit")
    common(index)
    index.add_argument("--rev", required=True, help="the commit to index (the check's base)")
    index.add_argument(
        "--if-missing",
        action="store_true",
        help="reuse the commit's published build under this config version, if any (ADR-0013)",
    )

    check = commands.add_parser("check", help="check a diff against the index")
    common(check)
    check.add_argument("--base", required=True, help="the diff's base, already indexed")
    check.add_argument("--head", required=True, help="the commit with the changes")
    check.add_argument("--out", type=Path, help="write the findings JSON here (default: stdout)")

    sweep = commands.add_parser(
        "sweep", help="report copies and near-copies across one commit's index (ADR-0015)"
    )
    common(sweep)
    sweep.add_argument("--rev", required=True, help="the commit to sweep, already indexed")
    sweep.add_argument("--out", type=Path, help="write the sweep report here (default: stdout)")
    return parser


if __name__ == "__main__":
    raise SystemExit(main())
