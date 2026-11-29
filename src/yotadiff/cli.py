"""The entry point: builds the versioned Config (N4) and runs the pipeline.

    yotadiff index <repo> --rev REV --data DIR [--config FILE] [--if-missing]
    yotadiff check <repo> --base REV --head REV --data DIR [--config FILE] [--out FILE]

Without `--config` the built-in defaults are used, which are `config/v0.toml`. Exit codes:
0 on success, and from `check` also when it failed open (N6); 1 when `index` fails; 2 for a
bad command line or config file; 3 when `index` finds no unit at the commit past the F4 filter,
so there is nothing to index and no build for a check of that commit (`EXIT_NOTHING_TO_INDEX`).
"""

import argparse
import sys
from collections.abc import Sequence
from importlib.metadata import version
from pathlib import Path

from yotadiff.adapters.files import dumps_json, load_config, write_json
from yotadiff.model import Config, ConfigError, YotadiffError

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
    if args.command == "index":
        return _index(args, config)
    return _check(args, config)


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
    document = result.to_dict()
    if args.out is None:
        sys.stdout.write(dumps_json(document))
        return 0
    try:
        write_json(args.out, document)
    except OSError as e:  # still fail open: the review stage proceeds without findings
        print(f"yotadiff check: cannot write {args.out}: {e}", file=sys.stderr)
    return 0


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
    return parser


if __name__ == "__main__":
    raise SystemExit(main())
