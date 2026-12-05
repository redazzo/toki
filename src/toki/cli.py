"""The entry point: parses the command line, builds the versioned Config (N4), runs the
command and prints what it says (ADR-0021, decision 3).

    toki [GLOBAL OPTIONS] COMMAND [OPTIONS]
    toki check [--commits A..B]
    toki history
    toki index [--rev REV] [--rebuild]
    toki sweep [--rev REV] [--out FILE]
    toki instructions

The global options, `-C PATH`, `--home DIR`, `--config CONFIG`, `--main BRANCH`, `--wait
SECONDS` and `--json`, are defined once (`_global_options`) and go before the command or
after it, where the command uses them (ADR-0021, decision 4). A command runs on the
repository the current directory is in, or `-C`'s, and keeps its data under the one home
(`home.repo_home_for`). CONFIG is the name of a config the package ships (`v2`) or the path of
a TOML file; without `--config`, the repository's own `.toki/config.toml` is used when it has
one, else the shipped `DEFAULT_CONFIG` (ADR-0021, decision 8). `--json` is accepted;
`index` and `sweep` print JSON already, and the text renderers that make it a choice come
later. `toki` with no command prints a start guide (`START_GUIDE`) and exits 0. A hidden
`review` says what replaced it and exits 2.

Exit codes (ADR-0021, decision 7), listed in `--help`: 0 when the command did its job,
nothing to index included; 1 when it failed (`sweep` also when it made judge calls and every
one failed, its report still written); 2 for a bad command line, config or home. `check`
exits 0 after a valid command line, a check that failed open and a bad config included; a
refused home is a bad command line, so exit 2 there too.
"""

import argparse
import sys
import textwrap
from collections.abc import Callable, Collection, Sequence
from importlib.metadata import version
from pathlib import Path
from typing import Any

from toki import commands
from toki.adapters import home
from toki.adapters.files import (
    LoadedConfig,
    dumps_json,
    instructions_text,
    is_config_name,
    read_config,
    repository_config,
    write_json,
)
from toki.adapters.home import HomeError, StepError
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
# What `toki` with no command prints (ADR-0021, decisions 1 and 10).
START_GUIDE = """\
toki finds new code that copies or re-writes code already in a git repository.

Run it inside the repository (or name one with -C PATH):
  toki check         check your uncommitted work against the main branch
  toki sweep         report copies and near-copies across the whole repository
  toki history       count past checks and the answers to their findings

Low-level:
  toki index         build the index of one commit (check and sweep build it when needed)
  toki instructions  print the section that makes a repository's coding sessions run
                     toki check

The first run builds an index of the main branch, which takes a few minutes. check and
sweep send the code they compare to Anthropic, whose Claude model judges each pair: run them
only on code you may send there.

Run `toki COMMAND --help` for a command's options and examples.
"""
# The exit codes every command's `--help` lists, and `check`'s exception (ADR-0021, d7).
EXIT_CODES = "Exit codes: 0 done; 1 failed; 2 bad command line, config or home."
CHECK_EXIT_CODES = (
    "Exit codes: 0 after any valid command line, even when the check failed or the config is"
    " bad (the first line printed says what happened); 2 for a bad command line or home."
)


def main(argv: Sequence[str] | None = None) -> int:
    """Parse the command line and return an exit code."""
    args = _parser().parse_args(argv)
    if args.command is None:
        sys.stdout.write(START_GUIDE)
        return 0
    if args.command == "review":
        print(REVIEW_REPLACED, file=sys.stderr)
        return 2
    if args.command == "instructions":
        sys.stdout.write(instructions_text())
        return 0
    handlers = {"index": _index, "check": _check, "history": _history, "sweep": _sweep}
    try:
        config = _config_of(args.config, _repo_root(args.repo))
    except ConfigError as e:
        if args.command != "check":  # report-only: a bad config fails it open (ADR-0021, d7)
            print(f"toki: bad config: {e}", file=sys.stderr)
            return 2
        return _run(_check, args, e)
    return _run(handlers[args.command], args, config)


def _repo_root(repo: Path) -> Path | None:
    """The top of the working tree `repo` is in, or None outside one: the command then fails
    at finding the repository (`home.repo_home_for`), not here."""
    try:
        return home.repo_root(repo)
    except StepError:
        return None


def _config_of(name: str | None, root: Path | None) -> LoadedConfig:
    """The one config (N4): `--config`'s (`name`), else the `.toki/config.toml` of the
    repository at `root`, else the shipped `DEFAULT_CONFIG`."""
    if name is not None:
        return read_config(name)
    found = None if root is None else repository_config(root)
    return found or read_config(DEFAULT_CONFIG)


def _run(
    handler: Callable[[argparse.Namespace, Any], int],
    args: argparse.Namespace,
    config: LoadedConfig | ConfigError,
) -> int:
    """`handler`'s exit code, or the one a refused home or a failed step maps to."""
    try:
        return handler(args, config)
    except HomeError as e:  # a bad command line, for `check` too (ADR-0021, decision 2)
        print(f"toki {args.command}: bad home: {e}", file=sys.stderr)
        return 2
    except StepError as e:  # no repository, say: `check` never raises one
        print(f"toki {args.command}: failed at {e.stage}: {e}", file=sys.stderr)
        return 1


def _index(args: argparse.Namespace, loaded: LoadedConfig) -> int:
    from toki import pipeline  # imported here: it loads the adapters' heavy modules

    config = loaded.config
    root, own = home.repo_home_for(args.repo, args.home)
    try:
        result = pipeline.run_index(
            root,
            own / "data",
            config,
            args.rev,
            rebuild=args.rebuild,
            wait_s=args.wait,
            waiting=_waiting("index"),
        )
    except pipeline.NothingToIndexError as e:  # an outcome, not a failure (ADR-0022, d5)
        print(f"toki index: nothing to index: {e}", file=sys.stderr)
        sys.stdout.write(dumps_json({"status": "nothing_to_index", "rev": args.rev}))
        return 0
    except TokiError as e:
        print(f"toki index: {e}", file=sys.stderr)
        return 1
    if result.prune_error is not None:
        _not_pruned("index", result.prune_error)
    sys.stdout.write(dumps_json(result.to_dict()))
    return 0


def _check(args: argparse.Namespace, config: LoadedConfig | ConfigError) -> int:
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


def _history(args: argparse.Namespace, config: LoadedConfig) -> int:
    try:
        report = commands.history(args.repo, config, args.home)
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


def _sweep(args: argparse.Namespace, loaded: LoadedConfig) -> int:
    from toki import pipeline  # imported here: it loads the adapters' heavy modules

    config = loaded.config
    root, own = home.repo_home_for(args.repo, args.home)
    try:
        result = pipeline.run_sweep(
            root, own / "data", config, args.rev, wait_s=args.wait, waiting=_waiting("sweep")
        )
    except TokiError as e:  # a setup error: no report (ADR-0015, decision 3)
        print(f"toki sweep: {e}", file=sys.stderr)
        return 1
    _sweep_notes(result, config)
    written = _emit("sweep", result.to_dict(loaded.overrides), args.out)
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


def _global_options() -> dict[str, tuple[str, dict[str, Any]]]:
    """The global options, each defined once: its flag and `add_argument`'s keywords."""
    return {
        "repo": (
            "-C",
            {
                "dest": "repo",
                "type": Path,
                "default": Path("."),
                "metavar": "PATH",
                "help": "run in the repository at PATH (default: the one the current"
                " directory is in)",
            },
        ),
        "home": (
            "--home",
            {
                "type": Path,
                "default": None,
                "metavar": "DIR",
                "help": "where indexes and saved runs go (default: $TOKI_HOME, else"
                " $XDG_DATA_HOME/toki, else ~/.local/share/toki)",
            },
        ),
        "config": (
            "--config",
            {
                "type": _config,
                "default": None,
                "help": "a shipped config's name, or a TOML file's path (default: the"
                f" repository's .toki/config.toml, else {DEFAULT_CONFIG})",
            },
        ),
        "main": (
            "--main",
            {
                "default": None,
                "metavar": "BRANCH",
                "help": "the main branch (default: the one origin/HEAD points at, else main,"
                " else master)",
            },
        ),
        "wait": (
            "--wait",
            {
                "type": home.seconds,
                "default": home.DEFAULT_WAIT_S,
                "metavar": "SECONDS",
                "help": "how long to wait while another toki builds or prunes this"
                f" repository's index (default: {home.DEFAULT_WAIT_S:g})",
            },
        ),
        "json": (
            "--json",
            {
                "action": "store_true",
                "help": "print JSON: index and sweep print it already; check and history get"
                " it later",
            },
        ),
    }


def _parser() -> argparse.ArgumentParser:
    options = _global_options()
    parser = argparse.ArgumentParser(
        prog="toki",
        description="Find new code that copies or re-writes code already in a git repository.",
        epilog="Run `toki` alone for a start guide, `toki COMMAND --help` for a command.\n\n"
        + _wrapped(EXIT_CODES),
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("--version", action="version", version=f"toki {version('toki')}")
    top = parser.add_argument_group("global options (also accepted after the command)")
    for flag, kwargs in options.values():
        top.add_argument(flag, **kwargs)
    subcommands = parser.add_subparsers(dest="command", metavar="COMMAND")

    def command(
        name: str,
        help: str | None,
        description: str,
        examples: str,
        *,
        exclude: Collection[str] = (),
        exits: str = EXIT_CODES,
    ) -> argparse.ArgumentParser:
        """A subcommand taking every global option but those in `exclude`, with examples and
        the exit codes `exits` last. Their defaults are left to the top-level parser, so one
        given before the command stands."""
        listed: dict[str, Any] = {} if help is None else {"help": help}  # none: hidden
        p = subcommands.add_parser(
            name,
            **listed,
            description=_wrapped(description),
            epilog=f"Examples:\n{examples}\n\n{_wrapped(exits)}" if examples else None,
            formatter_class=argparse.RawDescriptionHelpFormatter,
        )
        for option, (flag, kwargs) in options.items():
            if option in exclude:
                continue
            p.add_argument(flag, **{**kwargs, "default": argparse.SUPPRESS})
        return p

    check = command(
        "check",
        "check uncommitted work, or one commit against another, for duplicated code",
        "Check uncommitted work (untracked files included) against the main branch, or commit"
        " B against commit A, for code that copies or re-writes code already in the"
        " repository. Builds the base's index first when it has none, prints the findings and"
        " saves the run. Report-only: it changes nothing in the repository.",
        "  toki check                       your uncommitted work against the main branch\n"
        "  toki check --main develop        your uncommitted work against develop\n"
        "  toki check --commits main..HEAD  the commits since main\n"
        "  toki check -C ~/code/shop        a repository elsewhere",
        exits=CHECK_EXIT_CODES,
    )
    check.add_argument(
        "--commits",
        type=_commits,
        metavar="A..B",
        help="check commit B against commit A instead of the uncommitted work",
    )

    command(
        "history",
        "count the saved runs of `toki check` and the answers to their findings",
        "Count the runs `toki check` saved for this repository under the config: runs,"
        " sessions (branches), findings shown, and how many a person read, found right, and"
        " acted on. Checks nothing. Runs saved under other configs are named, not counted.",
        "  toki history                     the runs under this repository's config\n"
        "  toki history --config v1         the runs under v1",
        exclude={"main", "wait"},
    )

    index = command(
        "index",
        "build the index of one commit (check and sweep build it when needed)",
        "Build the index of one commit: every function and block, parsed and embedded. A"
        " build already made for the commit, config and embedder is reused unless --rebuild"
        " is given. A commit with no code to index is reported, not a failure.",
        "  toki index                       index HEAD, or reuse its index\n"
        "  toki index --rev main            index the main branch ahead of a check\n"
        "  toki index --rev main --rebuild  replace a damaged index",
        exclude={"main"},
    )
    index.add_argument("--rev", default="HEAD", help="the commit to index (default: HEAD)")
    index.add_argument(
        "--rebuild",
        action="store_true",
        help="build anew even when the commit has an index, to replace a damaged one",
    )

    sweep = command(
        "sweep",
        "report copies and near-copies across one commit's code",
        "Report the copies and near-copies across one commit's code, judged in groups."
        " Builds the commit's index first when it has none. Report-only. Exits 1 when it made"
        " judge calls and every one failed; the report is still written.",
        "  toki sweep                       sweep HEAD, the report to stdout\n"
        "  toki sweep --rev main --out ~/sweep.json\n"
        "                                   sweep main, the report to a file",
        exclude={"main"},
    )
    sweep.add_argument("--rev", default="HEAD", help="the commit to sweep (default: HEAD)")
    sweep.add_argument(
        "--out", type=Path, metavar="FILE", help="write the sweep report here (default: stdout)"
    )

    # Hidden (no help): says what replaced it. It takes the old options, so an old command line
    # gets that message rather than an argument error.
    review = command(
        "review", None, "Replaced by `toki check`.", "", exclude={"repo", "wait", "json"}
    )
    review.add_argument("repo", type=Path, nargs="?", default=Path("."), help="default: here")
    review.add_argument("--wait", help="replaced by the global --wait")
    review.add_argument("--tally", action="store_true", help="replaced by `toki history`")
    command(
        "instructions",
        "print the section that makes a repository's coding sessions run `toki check`",
        "Print the instruction for a repository's CLAUDE.md or AGENTS.md: when to run"
        " `toki check`, how to decide each finding, and how to record the answers.",
        "  toki instructions >> CLAUDE.md",
        exclude=set(options),
    )
    return parser


def _wrapped(text: str) -> str:
    """`text` wrapped as argparse wraps help: the parsers keep their epilogs' examples as
    written, so they wrap the rest themselves."""
    return textwrap.fill(text, width=79)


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
