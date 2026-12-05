"""The entry point: builds the versioned Config (N4) and runs the pipeline.

    toki index <repo> --rev REV --data DIR [--config CONFIG] [--wait SECONDS] [--if-missing]
    toki check <repo> --base REV --head REV --data DIR [--config CONFIG] [--wait SECONDS]
               [--out FILE]
    toki sweep <repo> --rev REV --data DIR [--config CONFIG] [--wait SECONDS] [--out FILE]
    toki review [REPO] [--main BRANCH] [--config CONFIG] [--home DIR] [--wait SECONDS] [--tally]
    toki instructions

CONFIG is the name of a config the package ships (`v2`) or the path of a TOML file. Without
`--config` the shipped `DEFAULT_CONFIG` is used. `check` and `sweep` build the index of their
commit first when it has none (ADR-0022); `--wait` bounds the wait for another run's lock.
`review` checks uncommitted work in one command
(`review.py`, ADR-0019) and always exits 0 unless the command line is bad. `instructions` prints
the text a repository puts in its `CLAUDE.md` or `AGENTS.md` so that its coding sessions run
`review`. The others' exit codes:
0 on success, and from `check` also when it failed open (N6); 1 when `index` or `sweep`
fails, `sweep` cannot write its report, or every judge call `sweep` made failed (the report
is still written); 2 for a bad command line or config file; 3 when
`index` finds no unit at the commit past the F4 filter, so there is nothing to index and no
build for a check of that commit (`EXIT_NOTHING_TO_INDEX`); `check` and `sweep` report that
case and exit 0.
"""

import argparse
import sys
from collections.abc import Callable, Sequence
from importlib.metadata import version
from pathlib import Path

from toki import review
from toki.adapters.files import dumps_json, instructions_text, load_config_named, write_json
from toki.model import SWEEP_FAILURES_IN_A_ROW, Config, ConfigError, SweepResult, TokiError

# The shipped config a command runs under without `--config`: the current one, not `Config`'s
# own defaults (v0, the prototype).
DEFAULT_CONFIG = review.DEFAULT_CONFIG
# `index` found no unit to index: not a failure, but no check of that base can compare anything.
EXIT_NOTHING_TO_INDEX = 3


def main(argv: Sequence[str] | None = None) -> int:
    """Parse the command line and return an exit code."""
    parser = _parser()
    args = parser.parse_args(argv)
    if args.command is None:
        parser.print_help(sys.stderr)
        return 0
    if args.command == "review":  # it reads its own config, and fails open on a bad one
        return review.run(args, toki=main, nothing_to_index=EXIT_NOTHING_TO_INDEX)
    if args.command == "instructions":
        sys.stdout.write(instructions_text())
        return 0
    try:
        config = load_config_named(args.config)
    except ConfigError as e:
        print(f"toki: bad config: {e}", file=sys.stderr)
        return 2
    handlers = {"index": _index, "check": _check, "sweep": _sweep}
    return handlers[args.command](args, config)


def _index(args: argparse.Namespace, config: Config) -> int:
    from toki import pipeline  # imported here: it loads the adapters' heavy modules

    try:
        result = pipeline.run_index(
            args.repo,
            args.data,
            config,
            args.rev,
            rebuild=not args.if_missing,
            wait_s=args.wait,
            waiting=_waiting("index"),
        )
    except pipeline.NothingToIndexError as e:
        print(f"toki index: nothing to index: {e}", file=sys.stderr)
        return EXIT_NOTHING_TO_INDEX
    except TokiError as e:
        print(f"toki index: {e}", file=sys.stderr)
        return 1
    if result.prune_error is not None:
        _not_pruned("index", result.prune_error)
    sys.stdout.write(dumps_json(result.to_dict()))
    return 0


def _check(args: argparse.Namespace, config: Config) -> int:
    from toki import pipeline  # imported here: it loads the adapters' heavy modules

    result = pipeline.run_check(
        args.repo,
        args.data,
        config,
        args.base,
        args.head,
        wait_s=args.wait,
        waiting=_waiting("check"),
    )
    if result.built is not None and result.built.prune_error is not None:
        _not_pruned("check", result.built.prune_error)
    if result.failure is not None:
        f = result.failure
        print(
            f"toki check: failed open at {f.stage}: {f.error_type}: {f.message}",
            file=sys.stderr,
        )
    _emit("check", result.to_dict(), args.out)  # a write failure still fails open
    return 0


def _sweep(args: argparse.Namespace, config: Config) -> int:
    from toki import pipeline  # imported here: it loads the adapters' heavy modules

    try:
        result = pipeline.run_sweep(
            args.repo, args.data, config, args.rev, wait_s=args.wait, waiting=_waiting("sweep")
        )
    except TokiError as e:  # a setup error: no report (ADR-0015, decision 3)
        print(f"toki sweep: {e}", file=sys.stderr)
        return 1
    _sweep_notes(result, config)
    written = _emit("sweep", result.to_dict(), args.out)
    all_failed = result.calls > 0 and result.failed_calls == result.calls
    return 0 if written and not all_failed else 1


def _waiting(command: str) -> Callable[[], None]:
    def say() -> None:
        print(f"toki {command}: waiting for another run on this index", file=sys.stderr)

    return say


def _not_pruned(command: str, error: str) -> None:
    print(f"toki {command}: indexed, but old builds were not pruned: {error}", file=sys.stderr)


def _sweep_notes(result: SweepResult, config: Config) -> None:
    """Say on stderr what the report alone would leave easy to miss: a commit with nothing to
    index, a level with no unit in scope, groups the budget left unjudged, and failed judge
    calls."""
    built = dict(result.built)
    if not any(built.values()):
        print(
            f"toki sweep: nothing to sweep: no unit at {result.commit[:12]} passes the noise"
            " filter",
            file=sys.stderr,
        )
    for level, n in result.in_scope:
        if n == 0 and built.get(level, 0) > 0:
            print(
                f"toki sweep: no {level.value} in scope of {built[level]} built; "
                f"check source_roots {config.source_roots!r}",
                file=sys.stderr,
            )
    if result.skipped_groups:
        noun = "group" if result.skipped_groups == 1 else "groups"
        print(
            f"toki sweep: judged {result.judged_groups} of {len(result.groups)} groups; "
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
            f"toki sweep: {result.failed_calls} of {result.calls} judge calls failed"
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
        print(f"toki {command}: cannot write {out}: {e}", file=sys.stderr)
        return False
    return True


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="toki", description="Diff-driven similar-function detection."
    )
    parser.add_argument("--version", action="version", version=f"toki {version('toki')}")
    commands = parser.add_subparsers(dest="command", metavar="COMMAND")

    def common(p: argparse.ArgumentParser) -> None:
        p.add_argument("repo", type=Path, help="the git repository")
        p.add_argument(
            "--data",
            type=Path,
            required=True,
            help="directory holding the index and the store (index/, store.sqlite)",
        )
        p.add_argument(
            "--config",
            default=DEFAULT_CONFIG,
            help=f"a shipped config's name, or a TOML file's path (default: {DEFAULT_CONFIG})",
        )
        review.add_wait_argument(p)

    index = commands.add_parser("index", help="index every unit at one commit")
    common(index)
    index.add_argument("--rev", required=True, help="the commit to index (the check's base)")
    index.add_argument(
        "--if-missing",
        action="store_true",
        help="reuse the commit's published build for this config and embedder, if any (ADR-0022)",
    )

    check = commands.add_parser("check", help="check a diff against the index")
    common(check)
    check.add_argument("--base", required=True, help="the diff's base, indexed if it is not")
    check.add_argument("--head", required=True, help="the commit with the changes")
    check.add_argument("--out", type=Path, help="write the findings JSON here (default: stdout)")

    sweep = commands.add_parser(
        "sweep", help="report copies and near-copies across one commit's index (ADR-0015)"
    )
    common(sweep)
    sweep.add_argument("--rev", required=True, help="the commit to sweep, indexed if it is not")
    sweep.add_argument("--out", type=Path, help="write the sweep report here (default: stdout)")

    review.add_arguments(
        commands.add_parser(
            "review",
            help="check uncommitted work for duplicated code and save the run (ADR-0019)",
            description="Check a session's work for duplicated code.",
        )
    )
    commands.add_parser(
        "instructions",
        help="print the instruction that makes a repository's coding sessions run `toki review`",
        description="Print the instruction for a repository's CLAUDE.md or AGENTS.md:"
        " when to run `toki review`, how to decide each finding, and how to record the answers."
        " Add it with `toki instructions >> CLAUDE.md`.",
    )
    return parser


if __name__ == "__main__":
    raise SystemExit(main())
