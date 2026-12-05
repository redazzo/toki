"""The entry point: parses the command line, builds the versioned Config (N4), runs the
command and prints what it says (ADR-0021, decision 3).

    toki check [-C PATH] [--commits A..B] [--main BRANCH] [--config CONFIG] [--home DIR]
               [--wait SECONDS]
    toki history [-C PATH] [--config CONFIG] [--home DIR]
    toki index <repo> --rev REV --data DIR [--config CONFIG] [--wait SECONDS] [--if-missing]
    toki sweep <repo> --rev REV --data DIR [--config CONFIG] [--wait SECONDS] [--out FILE]
    toki instructions

CONFIG is the name of a config the package ships (`v2`) or the path of a TOML file. Without
`--config` the shipped `DEFAULT_CONFIG` is used. `check` checks uncommitted work against the
main branch, or one commit against another, in one command (`commands.py`), and always exits 0
unless the command line is bad: a bad config fails it open. `check` and `sweep` build the index
of their base first when it has none (ADR-0022); `--wait` bounds the wait for another run's
lock. `instructions` prints the text a repository puts in its `CLAUDE.md` or `AGENTS.md` so
that its coding sessions run `check`. `history` counts the saved runs of `check` under the
config and their answers. A hidden `review` says what replaced it and exits 2. The others'
exit codes: 0 on success; 1 when `history`, `index` or `sweep` fails, `sweep` cannot write
its report, or every judge call `sweep` made failed (the report is still written); 2 for a
bad command line or config file; 3 when `index` finds no unit at the commit past the F4
filter, so there is nothing to index (`EXIT_NOTHING_TO_INDEX`); `check` and `sweep` report
that case and exit 0.
"""

import argparse
import sys
from collections.abc import Callable, Sequence
from importlib.metadata import version
from pathlib import Path

from toki import commands
from toki.adapters import home
from toki.adapters.files import (
    dumps_json,
    instructions_text,
    is_config_name,
    load_config_named,
    write_json,
)
from toki.adapters.home import StepError
from toki.model import SWEEP_FAILURES_IN_A_ROW, Config, ConfigError, SweepResult, TokiError

# The shipped config a command runs under without `--config`: the current one, not `Config`'s
# own defaults (v0, the prototype).
DEFAULT_CONFIG = "v2"
# What the hidden `review` prints: what replaced it (ADR-0021, decision 1).
REVIEW_REPLACED = (
    "toki: `toki review` is now `toki check`, and `toki review --tally` is `toki history`;"
    " run `toki instructions` and replace the toki section in CLAUDE.md or AGENTS.md with what"
    " it prints"
)
# `index` found no unit to index: not a failure, but no check of that base can compare anything.
EXIT_NOTHING_TO_INDEX = 3


def main(argv: Sequence[str] | None = None) -> int:
    """Parse the command line and return an exit code."""
    parser = _parser()
    args = parser.parse_args(argv)
    if args.command is None:
        parser.print_help(sys.stderr)
        return 0
    if args.command == "review":
        print(REVIEW_REPLACED, file=sys.stderr)
        return 2
    if args.command == "instructions":
        sys.stdout.write(instructions_text())
        return 0
    try:
        config = load_config_named(args.config)
    except ConfigError as e:
        if args.command == "check":  # report-only: a bad config fails it open (ADR-0021, d7)
            return _check(args, e)
        print(f"toki: bad config: {e}", file=sys.stderr)
        return 2
    handlers = {"index": _index, "check": _check, "history": _history, "sweep": _sweep}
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


def _check(args: argparse.Namespace, config: Config | ConfigError) -> int:
    request = commands.CheckRequest(
        repo=args.repo,
        main=args.main,
        commits=args.commits,
        config_name=args.config,
        home=args.home,
        wait_s=args.wait,
    )
    _say(commands.check(request, config, waiting=_waiting("check")))
    return 0


def _history(args: argparse.Namespace, config: Config) -> int:
    try:
        report = commands.history(args.repo, config, args.home)
    except StepError as e:
        print(f"toki history: failed at {e.stage}: {e}", file=sys.stderr)
        return 1
    except OSError as e:
        print(f"toki history: failed reading the saved runs: {e}", file=sys.stderr)
        return 1
    _say(report)
    return 0


def _say(report: str) -> None:
    """Print the report; a reader that has gone away (`| head`, a closed pipe) is no failure."""
    try:
        print(report, flush=True)
    except OSError:
        home.discard_stdout()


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
    subcommands = parser.add_subparsers(dest="command", metavar="COMMAND")

    def config_option(p: argparse.ArgumentParser) -> None:
        p.add_argument(
            "--config",
            type=_config,
            default=DEFAULT_CONFIG,
            help=f"a shipped config's name, or a TOML file's path (default: {DEFAULT_CONFIG})",
        )

    def config_and_wait(p: argparse.ArgumentParser) -> None:
        config_option(p)
        p.add_argument(
            "--wait",
            type=home.seconds,
            default=home.DEFAULT_WAIT_S,
            help="seconds to wait for another run's index build of the same commit"
            f" (default: {home.DEFAULT_WAIT_S:g})",
        )

    def common(p: argparse.ArgumentParser) -> None:
        p.add_argument("repo", type=Path, help="the git repository")
        p.add_argument(
            "--data",
            type=Path,
            required=True,
            help="directory holding the index and the store (index/, store.sqlite)",
        )
        config_and_wait(p)

    def repository(p: argparse.ArgumentParser, what: str) -> None:
        p.add_argument(
            "-C",
            dest="repo",
            type=Path,
            default=Path("."),
            metavar="PATH",
            help=f"the repository {what} (default: the one the current directory is in)",
        )

    def home_option(p: argparse.ArgumentParser) -> None:
        p.add_argument(
            "--home",
            type=Path,
            default=None,
            help="where data and runs go (default: $TOKI_HOME, else $XDG_DATA_HOME/toki,"
            " else ~/.local/share/toki)",
        )

    def where(p: argparse.ArgumentParser) -> None:
        home_option(p)
        p.add_argument("--main", default="main", help="the main branch (default: main)")

    check = subcommands.add_parser(
        "check",
        help="check uncommitted work, or one commit against another, for duplicated code",
        description="Check uncommitted work (untracked files included) against the main"
        " branch, or commit B against commit A, for code that copies or re-writes code"
        " already in the repository. Builds the base's index first when it has none, prints"
        " the findings and saves the run. Report-only: exits 0 unless the command line is bad.",
    )
    repository(check, "to check")
    check.add_argument(
        "--commits",
        type=_commits,
        metavar="A..B",
        help="check commit B against commit A instead of the uncommitted work",
    )
    where(check)
    config_and_wait(check)

    history = subcommands.add_parser(
        "history",
        help="count the saved runs of `toki check` and the answers to their findings",
        description="Count the runs `toki check` saved for this repository under the config:"
        " runs, sessions (branches), findings shown, and how many a person read, found right,"
        " and acted on. Checks nothing. Runs saved under other configs are named, not counted.",
    )
    repository(history, "whose runs to count")
    home_option(history)
    config_option(history)

    index = subcommands.add_parser("index", help="index every unit at one commit")
    common(index)
    index.add_argument("--rev", required=True, help="the commit to index (the check's base)")
    index.add_argument(
        "--if-missing",
        action="store_true",
        help="reuse the commit's published build for this config and embedder, if any",
    )

    sweep = subcommands.add_parser(
        "sweep", help="report copies and near-copies across one commit's index"
    )
    common(sweep)
    sweep.add_argument("--rev", required=True, help="the commit to sweep, indexed if it is not")
    sweep.add_argument("--out", type=Path, help="write the sweep report here (default: stdout)")

    # Hidden (no help): says what replaced it. It takes the old options, so an old command line
    # gets that message rather than an argument error.
    review = subcommands.add_parser("review", description="Replaced by `toki check`.")
    review.add_argument("repo", type=Path, nargs="?", default=Path("."), help="default: here")
    where(review)
    config_and_wait(review)
    review.add_argument("--tally", action="store_true", help="replaced by `toki history`")
    subcommands.add_parser(
        "instructions",
        help="print the instruction that makes a repository's coding sessions run `toki check`",
        description="Print the instruction for a repository's CLAUDE.md or AGENTS.md:"
        " when to run `toki check`, how to decide each finding, and how to record the answers."
        " Add it with `toki instructions >> CLAUDE.md`.",
    )
    return parser


def _config(text: str) -> str:
    """A `--config` value as it is passed on and saved: a path in its shortest spelling, unless
    that would turn a file (`./v2`) into a shipped config's name."""
    short = str(Path(text))
    return text if short != text and is_config_name(short) else short


def _commits(text: str) -> tuple[str, str]:
    """A `--commits` value, `A..B`: the base and the head, both named."""
    base, dots, head = text.partition("..")
    if not (dots and base and head) or head.startswith("."):
        raise argparse.ArgumentTypeError(f"not two commits as A..B: {text!r}")
    return base, head


if __name__ == "__main__":
    raise SystemExit(main())
