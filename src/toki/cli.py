"""The entry point: parses the command line, builds the versioned Config (N4), runs the
command and prints what it says (ADR-0033, decision 5).

    toki [GLOBAL OPTIONS] COMMAND [OPTIONS]
    toki check [--commits A..B]
    toki status
    toki setup [--yes] [--instructions CLAUDE.md|AGENTS.md] [--no-skill]
    toki history
    toki answer FINDING (copy|not-copy [--changed|--no-change] [--note TEXT] [--planted] |
                         --agent --decision DECISION --evidence TEXT) [--run RUN]
    toki index [--rev REV] [--rebuild]
    toki sweep [--rev REV] [--out FILE]
    toki instructions [--decide]

The global options, `-C PATH`, `--home DIR`, `--config CONFIG`, `--main BRANCH`, `--wait
SECONDS` and `--json`, are defined once (`_global_options`) and go before the command or
after it, where the command uses them (ADR-0039, decision 3); one the command does not use is
refused on either side (`_parse`). A command runs on the
repository the current directory is in, or `-C`'s, and keeps its data under the one home
(`home.repo_home_for`). CONFIG is the name of a config the package ships (`v2`) or the path of
a TOML file; without `--config`, the repository's own `.toki/config.toml` is used when it has
one, else the shipped default (`default_config`; ADR-0039, decision 6; ADR-0048). `toki`
with no command
prints a start guide (`START_GUIDE`) and exits 0; of the global options it takes only
`--json`.

Output (ADR-0039, decision 4; ADR-0033, decision 6): each command prints text on stdout, its
outcome first, built here from the result objects `commands` and `pipeline` give (`_check_text`,
`_status_text`, `_setup_text`, `_history_text`, `_answer_text`, `_index_text`,
`_sweep_text`); with `--json` it prints one JSON document instead, with the outcome in
`status`, failures included. The outcome line is coloured when stdout is a terminal, unless
`NO_COLOR` is set. Diagnostics go to stderr. While `index`, `check` and `sweep` run,
`_Progress` gets the pipeline's progress callback: on a terminal, without `--json`, it
redraws one progress line on stderr; otherwise it prints only one plain line when a new
index build starts, since that takes minutes.

Exit codes (ADR-0039, decision 5, amended 2026-12-20), listed in `--help`: 0 when the command
did its job, nothing to index included; 1 when it failed; 2 for a bad command line, config or
home, or no repository (a `-C` that names no directory, or a place in no git working tree).
`check` exits 0 after a valid command line, a check that failed open, a bad config and no
repository included; a refused home is a bad command line, so exit 2 there too. `status`
reports a bad config or a refused home with the rest, then exits 2; any other problem it finds
is its job done, exit 0. `setup` exits as `status` does, whose checks it runs last. Ctrl-C
stops any command, `check` included, with one line and exit 130. Every command's failures
become text in one place, `_run` (Ctrl-C in `main`), and with `--json` a document; no command
prints a traceback.

`setup` is the one command that asks (ADR-0045, decision 4): which instruction file gets the
section when the repository does not settle it, then before each file it would write in the
repository, in a question that says what writing does, when stdin and stderr are terminals
and neither `--yes` nor `--json` is given; the questions and the text it would write go to
stderr, and an answer it does not take is asked again. Otherwise it writes every file
with `--yes`, and none without, printing what it would write.

`check`, `index` and `sweep` name a hosted embedding service's host, address and key variable
on stderr before they start (ADR-0034, decision 4).
"""

import argparse
import functools
import os
import shutil
import sys
import textwrap
import time
from collections.abc import Callable, Collection, Iterator, Mapping, Sequence
from contextlib import contextmanager
from importlib.metadata import version
from pathlib import Path
from typing import TYPE_CHECKING, Any, NoReturn, TextIO

from toki import commands
from toki.adapters import files, home
from toki.adapters.files import (
    CHECK_SKILL_FILE,
    INSTRUCTION_FILES,
    REPOSITORY_CONFIG,
    TOKI_SKILL_FILE,
    LoadedConfig,
    decision_rules_text,
    dumps_json,
    instructions_text,
    is_config_name,
    read_config,
    repository_config,
    repository_main,
    torch_is_cpu_only,
    write_report,
)
from toki.adapters.home import HomeError, NoRepositoryError, StepError
from toki.model import (
    REBUILD,
    WAIT,
    Config,
    ConfigError,
    SweepResult,
    TokiError,
    UnitRef,
    count,
    os_reason,
    os_words,
)

if TYPE_CHECKING:
    from toki.pipeline import IndexResult

# The shipped config a command runs under without `--config`: the current one, not `Config`'s
# own defaults (v0, the prototype).
DEFAULT_CONFIG = "v6"
# The one an install with torch's CPU-only build runs under instead (ADR-0048): `v6` with a
# smaller embedding model and its own cut.
CPU_CONFIG = "v6-cpu"
_DEFAULTS = f"{DEFAULT_CONFIG}, or {CPU_CONFIG} where toki is installed with the CPU-only torch"
# The commands that report a bad config, or ignored judge keys, themselves: `check` among its
# warnings, `status` in its config item; every other one is stopped by a bad config and warns
# of ignored keys on stderr.
_REPORTS_CONFIG = ("check", "status")
# What `toki` with no command prints (ADR-0039, decision 1; ADR-0034, decision 2).
START_GUIDE = """\
toki finds new code that copies or re-writes code already in a git repository.

Run it inside the repository (or name one with -C PATH):
  toki check         check the work on your branch, committed or not, against the main
                     branch
  toki sweep         report copies and near copies across the whole repository
  toki status        show what check and sweep would use, and what to fix first
  toki setup         write the repository's toki config and the section that makes its
                     coding sessions run toki check, asking before each
  toki history       count past checks and the answers to their findings
  toki answer        record an answer to a finding, for toki history to count

Low-level:
  toki index         make the index of one commit (check and sweep make it when needed)
  toki instructions  print the section that makes a repository's coding sessions run
                     toki check

The first check makes an index of the commit your work is compared with (every function and
block in it), which takes a few minutes; later checks reuse it. check and sweep send code
only to the embedding model, and the shipped configs' embedding model runs on this machine,
so nothing leaves it.

Run `toki COMMAND --help` for a command's options and examples.
"""
# The home, as the exit codes name it: the one place a person meets the word before a
# failure says it.
_HOME = "home (the folder for indexes and saved runs, --home)"
# The exit codes every command's `--help` lists, and `check`'s exception (ADR-0039, d5).
EXIT_CODES = (
    f"Exit codes: 0 done; 1 failed; 2 bad command line, config or {_HOME}, or no repository;"
    " 130 stopped by Ctrl-C."
)
CHECK_EXIT_CODES = (
    "Exit codes: 0 after any valid command line, even when the check failed, the config is"
    " bad or there is no repository (the first line printed says what happened); 2 for a bad"
    f" command line or {_HOME}; 130 stopped by Ctrl-C."
)


def main(argv: Sequence[str] | None = None) -> int:
    """Parse the command line and return an exit code."""
    argv = sys.argv[1:] if argv is None else list(argv)
    try:
        args = _parse(argv)
    except _UsageError as e:  # argparse's own words, as JSON too with --json
        e.parser.print_usage(sys.stderr)
        parsed = argparse.Namespace(json="--json" in argv)
        return _failed(parsed, 2, "bad_command_line", f"{e.parser.prog}: error: {e}")
    try:
        return _command(args)
    except KeyboardInterrupt:  # one line, not a traceback (ADR-0039, decision 5, amended)
        if _is_terminal(sys.stderr):
            print(file=sys.stderr)  # past the ^C the terminal echoed
        name = "toki" if args.command is None else f"toki {args.command}"
        return _failed(args, 130, "stopped", f"{name}: stopped")


def _parse(argv: Sequence[str]) -> argparse.Namespace:
    """The command line `argv`, each global option not given set to its default. One given
    before a command that does not use it is refused as one given after it is (`_UsageError`):
    nothing given is ignored. With no command, `toki` prints the start guide, which uses only
    `--json`."""
    parser = _parser()
    args, extra = parser.parse_known_args(argv)
    if extra:  # given after the command: its own parser says so, with its own usage
        named = parser.commands.get(args.command or "", parser)
        named.error(f"unrecognized arguments: {' '.join(extra)}")
    sub = None if args.command is None else parser.commands[args.command]
    for dest, (flag, kwargs) in _global_options().items():
        if not hasattr(args, dest):
            setattr(args, dest, kwargs["default"])
        elif sub is None and flag != "--json":
            parser.error(f"unrecognized arguments: {flag}")
        elif sub is not None and flag not in _flags_of(sub):
            sub.error(f"unrecognized arguments: {flag}")
    return args


def _command(args: argparse.Namespace) -> int:
    """Run the command `args` names and return its exit code."""
    if args.command is None:
        _print(args, {"status": "ok", "guide": START_GUIDE}, START_GUIDE.rstrip("\n"), None)
        return 0
    if args.command == "instructions":
        sys.stdout.write(decision_rules_text() if args.decide else instructions_text())
        return 0
    if args.command == "answer":  # reads no config, so a bad one cannot stop an answer
        return _run(_answer, args, None)
    if args.command == "setup":  # reads the config only once it has written it
        return _run(_setup, args, None)
    root = _repo_root(args.repo)  # found once: `status` is given it too
    handlers: dict[str, Callable[[argparse.Namespace, Any], int]] = {
        "index": _index,
        "check": _check,
        "status": functools.partial(_status, root=root),
        "history": _history,
        "sweep": _sweep,
    }
    try:
        config = _config_of(args.config, root)
    except ConfigError as e:
        # `check` is report-only, so a bad config fails it open (ADR-0039, d5); `status`
        # reports it with the rest.
        if args.command not in _REPORTS_CONFIG:
            message = f"toki {args.command}: bad config: {e}; {commands.FIX_CONFIG}"
            return _failed(args, 2, "bad_config", message)
        return _run(handlers[args.command], args, e)
    warning = commands.ignored_keys_warning(config)
    if warning and args.command not in _REPORTS_CONFIG:
        print(f"toki {args.command}: warning: {warning}", file=sys.stderr)
    return _run(handlers[args.command], args, config)


def _repo_root(repo: Path) -> Path | None:
    """The top of the working tree `repo` is in, or None outside one: the command then fails
    at finding the repository (`home.repo_home_for`), not here."""
    try:
        return home.repo_root(repo)
    except StepError:
        return None


def _main_of(main: str | None, root: Path | None) -> str | None:
    """The main branch a command uses: `--main`'s, else the one the repository's own config
    saves (ADR-0039, decision 7), else None, to be detected."""
    if main is not None or root is None:
        return main
    return repository_main(root)


def default_config() -> str:
    """The shipped config a command runs under, and `toki setup` extends, when nothing names
    one: `CPU_CONFIG` where the installed torch is the CPU-only build, else `DEFAULT_CONFIG`
    (ADR-0048, decision 2)."""
    return CPU_CONFIG if torch_is_cpu_only() else DEFAULT_CONFIG


def _config_of(name: str | None, root: Path | None) -> LoadedConfig:
    """The one config (N4): `--config`'s (`name`), else the `.toki/config.toml` of the
    repository at `root`, else the shipped default (`default_config`)."""
    if name is not None:
        return read_config(name)
    found = None if root is None else repository_config(root)
    return found or read_config(default_config())


def _run(
    handler: Callable[[argparse.Namespace, Any], int],
    args: argparse.Namespace,
    config: LoadedConfig | ConfigError | None,
) -> int:
    """`handler`'s exit code, or the one its failure maps to: a refused home or no repository
    2; any other error toki raises, or a file or folder it cannot use, 1 (`check` raises only
    the first). Every command's failures become text here, and with `--json` a document
    (ADR-0039, d4, d5)."""
    try:
        return handler(args, config)
    except HomeError as e:  # a bad command line, for `check` too (ADR-0043, decision 1)
        return _failed(args, 2, "bad_home", f"toki {args.command}: bad home: {e}")
    except NoRepositoryError as e:  # a bad command line too (ADR-0039, d5, amended)
        return _failed(args, 2, "bad_command_line", f"toki {args.command}: {e}")
    except (TokiError, OSError) as e:  # git failing, say, or a home it cannot write
        said = commands.said(e, _steps(args.command, _rebuild_of(args)))
        return _failed(args, 1, "failed", f"toki {args.command}: {said}")


def _steps(command: str, rebuild: str | None) -> dict[str, str]:
    """The steps `command` can offer after a failure (`commands.said`): waiting longer when
    it takes `--wait`, and `rebuild`, the command that rebuilds a damaged index, when given."""
    steps = {WAIT: commands.WAIT_LONGER} if "--wait" in _options_of(command) else {}
    if rebuild is not None:
        steps[REBUILD] = commands.rebuild_step(rebuild)
    return steps


def _rebuild_of(args: argparse.Namespace) -> str | None:
    """The command that rebuilds the index of the commit `index` or `sweep` was given, for a
    failure that says the index is damaged; None for a command that names no commit."""
    if not hasattr(args, "rev"):
        return None
    return commands.rebuild_command(args.repo.resolve(), args.rev, args.config, args.home)


@functools.cache
def _options_of(command: str) -> frozenset[str]:
    """Every option `command` takes, as its parser reads them."""
    return _flags_of(_parser().commands[command])


def _flags_of(parser: argparse.ArgumentParser) -> frozenset[str]:
    """Every option `parser` takes, from its groups too. argparse offers no public way to
    list them, so this is the one place toki reads a private name of it."""
    return frozenset(parser._option_string_actions)


def _failed(args: argparse.Namespace, code: int, status: str, message: str) -> int:
    """Say on stderr why the command failed, and with `--json` print it as the document too;
    return `code`."""
    print(message, file=sys.stderr)
    if args.json:
        _say(dumps_json({"status": status, "error": message}).rstrip("\n"))
    return code


def _index(args: argparse.Namespace, loaded: LoadedConfig) -> int:
    from toki import pipeline  # imported here: it loads the adapters' heavy modules

    config = loaded.config
    root, own = home.repo_home_for(args.repo, args.home)
    _say_sending(args, config)
    try:
        with _progress(args) as progress:
            result = pipeline.run_index(
                root,
                own / "data",
                config,
                args.rev,
                rebuild=args.rebuild,
                wait_s=args.wait,
                waiting=progress.waiting,
                progress=progress,
                show_bars=progress.live,
            )
    except pipeline.NothingToIndexError as e:  # an outcome, not a failure (ADR-0040, d8)
        document = {"status": "nothing_to_index", "rev": args.rev, "reason": e.reason}
        _print(args, document, f"toki index: nothing to index: {e.reason}", "warn")
        return 0
    if result.prune_error is not None:
        print(f"toki index: {commands.not_pruned(result.prune_error)}", file=sys.stderr)
    _print(args, result.to_dict(), _index_text(result), "good")
    return 0


def _say_sending(args: argparse.Namespace, config: Config) -> None:
    """Name a hosted embedding service on stderr before a run starts (ADR-0034, decision 4)."""
    if (said := commands.sending_to(config)) is not None:
        print(f"toki {args.command}: {said}", file=sys.stderr)


def _check(args: argparse.Namespace, config: LoadedConfig | ConfigError) -> int:
    if args.commits is not None and args.main is not None:  # A is the base: --main is unused
        message = (
            "toki check: --commits A..B compares B with A, not with the main branch; leave out"
            " --main, or --commits"
        )
        return _failed(args, 2, "bad_command_line", message)
    request = commands.CheckRequest(
        repo=args.repo,
        main=_main_of(args.main, _repo_root(args.repo)),
        commits=args.commits,
        config_name=args.config,
        home=args.home,
        wait_s=args.wait,
    )
    if isinstance(config, LoadedConfig):
        _say_sending(args, config.config)
    with _progress(args) as progress:
        outcome = commands.check(
            request,
            config,
            waiting=progress.waiting,
            progress=progress,
            show_bars=progress.live,
        )
    tone = {"failed_open": "bad", "not_checked": "warn"}.get(outcome.status)
    tone = tone or ("warn" if outcome.findings else "good")
    _print(args, outcome.to_dict(), _check_text(outcome), tone)
    return 0


def _status(
    args: argparse.Namespace, config: LoadedConfig | ConfigError, root: Path | None = None
) -> int:
    main = _main_of(args.main, root or _repo_root(args.repo))
    request = commands.StatusRequest(args.repo, main, args.home, root)
    report = commands.status(request, config)
    _print(
        args, report.to_dict(), _status_text(report), "good" if report.status == "ok" else "warn"
    )
    return 2 if report.bad_setup else 0


def _setup(args: argparse.Namespace, _: None) -> int:
    extends = args.config or default_config()
    if not is_config_name(extends):
        message = (
            f"toki setup: --config names the file {extends}, but setup writes a"
            f" {REPOSITORY_CONFIG} that extends a shipped config; name one, such as"
            f" --config {DEFAULT_CONFIG}, or leave --config out"
        )
        return _failed(args, 2, "bad_command_line", message)
    root = home.repo_root(args.repo)
    home.home_for(args.home)  # a refused home writes nothing (ADR-0043, d1; ADR-0039, d5)
    asking = not (args.yes or args.json) and _is_terminal(sys.stdin) and _is_terminal(sys.stderr)
    try:
        # Picking the file is not the yes to write it (ADR-0045, decision 4).
        # A --main git knows no branch of is refused before any question.
        kept = commands.check_main(root, args.main)
        name = args.instructions or commands.instruction_file(root)
        if name is None:
            name = _which_instruction_file() if asking else INSTRUCTION_FILES[0]
        plan = commands.setup_plan(
            root,
            kept,
            args.main,
            repository_main(root),
            extends,
            name,
            not args.no_skill,
            config_given=args.config is not None,
        )
    except ConfigError as e:
        message = f"toki setup: bad config: {e}; name one of them with --config, or leave it out"
        return _failed(args, 2, "bad_config", message)
    except commands.NoBranchError as e:
        return _failed(args, 2, "bad_command_line", f"toki setup: {e}")
    except OSError as e:
        return _failed(args, 1, "failed", _cannot(e, "wrote nothing"))
    written: list[str] = []
    for planned in plan.files:
        if not planned.writes:
            continue
        if args.yes or (asking and _yes_to(planned)):
            try:
                files.write_repository_file(root, planned.name, planned.text)
            except OSError as e:
                done = "nothing" if not written else f"{commands.listed(written)}, then stopped"
                return _failed(args, 1, "failed", _cannot(e, f"wrote {done}"))
            written.append(planned.name)
    try:
        loaded: LoadedConfig | ConfigError = _config_of(None, root)
    except ConfigError as e:
        loaded = e
    # Without --main: the checks show what later commands meet, the saved main branch or none.
    request = commands.StatusRequest(args.repo, _main_of(None, root), args.home, root)
    checks = commands.status(request, loaded)
    unasked = None if asking or args.yes else "json" if args.json else "no_terminal"
    outcome = commands.SetupOutcome(plan, tuple(written), unasked, checks)
    good = outcome.status == "ok" and checks.status == "ok"
    _print(args, outcome.to_dict(), _setup_text(outcome), "good" if good else "warn")
    return 2 if checks.bad_setup else 0


def _cannot(e: OSError, done: str) -> str:
    """What `toki setup` says when a file in the repository cannot be read or written: the
    file, what the system said, what it did (`done`), and the step for that kind."""
    return f"toki setup: {os_reason(e, f'so it {done}')}"


def _ask(question: str) -> str:
    """The answer typed to `question`, asked on stderr; empty at the end of input."""
    print(question, end=" ", file=sys.stderr, flush=True)
    return sys.stdin.readline().strip()


def _answer_to[T](question: str, takes: Mapping[str, T], said: str) -> T:
    """What the answer typed to `question` means, by `takes` (keys in lower case; a blank
    answer and the end of input are ""). An answer it does not take is said to be so, with
    `said`, the answers it takes, and the question is asked again."""
    while True:
        answer = _ask(question).lower()
        if answer in takes:
            return takes[answer]
        print(f"toki setup: answer {said}", file=sys.stderr)


def _which_instruction_file() -> str | None:
    """Ask which file gets the toki section, on stderr, when the repository has both or
    neither and that does not settle it. It only picks the file: writing it gets its own yes.
    A blank answer, or the end of input, names neither."""
    first, second = INSTRUCTION_FILES
    print(
        f"toki setup can put a short section in {first} or {second} that makes coding sessions"
        " run toki check; it shows the section and asks before it writes.",
        file=sys.stderr,
    )
    takes: dict[str, str | None] = {"1": first, first.lower(): first, "2": second}
    takes |= {second.lower(): second, "": None, "n": None, "no": None}
    return _answer_to(
        f"Which file gets it? [1 {first}, 2 {second}, N neither]",
        takes,
        f"1 for {first}, 2 for {second}, or n for neither (a blank answer is n)",
    )


def _yes_to(planned: commands.SetupFile) -> bool:
    """Show the text `planned` would write, on stderr, and ask whether to write it, in a
    question that says what writing does."""
    action = commands.SETUP_ACTIONS[planned.action]
    print(f"toki setup would {(action.asks or '').format(name=planned.name)}:\n", file=sys.stderr)
    print(textwrap.indent(planned.shown, "    "), file=sys.stderr)
    question = (action.question or "").format(name=planned.name)
    takes = {"y": True, "yes": True, "n": False, "no": False, "": False}
    return _answer_to(f"{question} [y/N]", takes, "y or n (a blank answer is n)")


def _history(args: argparse.Namespace, config: LoadedConfig) -> int:
    report = commands.history(args.repo, config, args.home)
    _print(args, report.to_dict(), _history_text(report), None)
    return 0


def _answer(args: argparse.Namespace, _: None) -> int:
    fields = _answer_fields(args)
    if isinstance(fields, str):
        message = f"toki answer: {fields}; `toki answer --help` shows both forms"
        return _failed(args, 2, "bad_command_line", message)
    who, values = fields
    request = commands.AnswerRequest(args.repo, args.home, args.finding, args.run, who, values)
    outcome = commands.answer(request)
    _print(args, outcome.to_dict(), _answer_text(outcome), "good")
    return 0


def _answer_fields(args: argparse.Namespace) -> tuple[str, dict[str, object]] | str:
    """Whose answer the command line gives (`llm` with `--agent`, else `user`) and the fields
    it sets, or what is wrong with it."""
    given = {  # the user's fields the command line sets, in `commands.USER_FIELDS`
        name: value
        for name, value in {
            "right": None if args.answer is None else _ANSWERS[args.answer],
            "led_to_change": args.led_to_change,
            "planted": args.planted or None,
            "decision": args.decision,
            "note": args.note,
        }.items()
        if value is not None
    }
    if args.agent:
        flags = [_FLAGS.get(name, f"--{name}") for name in given if name != "decision"]
        if flags:
            return f"--agent records the agent's answer, which takes no {' or '.join(flags)}"
        if args.decision is None or args.evidence is None:
            return "the agent's answer needs both --decision and --evidence"
        return "llm", {"decision": args.decision, "evidence": args.evidence}
    if args.evidence is not None:
        return "--evidence records the agent's answer: add --agent"
    if args.answer is None:
        return (
            f"say whether the finding is a real copy ({_FLAGS['right']}), as the user answered it"
        )
    return "user", given


# How the command line sets a user's field that is not `--<field>`.
_FLAGS = {"right": "copy or not-copy", "led_to_change": "--changed or --no-change"}
# The user's answer: a real copy or re-write, or not. `right` and `wrong`, the words before
# 0.10.0, are still taken: read after a list of the agent's decisions, "right" was taken to
# mean "the agent is right". Stored as `right`, true or false, as before.
_ANSWERS = {"copy": True, "not-copy": False, "right": True, "wrong": False}
_TAUGHT = "copy|not-copy"  # the words help and the rules teach


def _print(args: argparse.Namespace, document: dict[str, Any], text: str, tone: str | None) -> None:
    """Print `document` as JSON with `--json`, else `text`, its first line, the outcome, in
    `tone`'s colour (`_TONES`) on a terminal."""
    _say(dumps_json(document).rstrip("\n") if args.json else _painted(text, tone))


def _say(report: str) -> None:
    """Print the report; a reader that has gone away (`| head`, a closed pipe) is no failure."""
    try:
        print(report, flush=True)
    except OSError:
        home.discard_stdout()


# The colour of an outcome line: done with nothing to look at, something to look at, failed.
_TONES = {"good": "32", "warn": "33", "bad": "31"}


def _painted(text: str, tone: str | None) -> str:
    """`text` with its first line in `tone`'s colour when stdout is a terminal and `NO_COLOR`
    is not set (no-color.org)."""
    if tone is None or os.environ.get("NO_COLOR") or not _is_terminal(sys.stdout):
        return text
    first, newline, rest = text.partition("\n")
    return f"\033[{_TONES[tone]}m{first}\033[0m{newline}{rest}"


def _is_terminal(stream: TextIO | None) -> bool:
    try:
        return stream is not None and stream.isatty()
    except (AttributeError, ValueError, OSError):  # replaced or closed
        return False


# What `_Progress` calls each step the pipeline reports, `{n}` its count: done, or done of
# the total.
_STEPS = {
    "model": "loading the embedding model (the first run downloads it)",
    "parse": "reading files {n}",
    "embed": "embedding code: {n} functions and blocks done",
}


class _Progress:
    """The pipeline's progress callback, printed on stderr (ADR-0039, decision 4; ADR-0033,
    decision 6). `live`, it redraws one line in place, at most every `_REDRAW_S` seconds
    within a step; otherwise it prints only the one plain line that says a new index build
    starts. Whether it is `live` also says whether the embedder shows its download bars
    (`show_bars`)."""

    _REDRAW_S = 0.1

    def __init__(self, command: str, live: bool, building: str) -> None:
        self._command = command
        self.live = live
        self._building = building
        # A longer line would wrap, and stay.
        self._width = shutil.get_terminal_size().columns - 1 if live else 0
        self._drawn = False
        self._last: tuple[str, float] = ("", 0.0)

    def __call__(self, step: str, done: int, total: int | None) -> None:
        if step == "build":
            self.note(
                f"toki {self._command}: making an index of {self._building}, which can take a"
                " few minutes"
            )
            return
        if not self.live:
            return
        now = time.monotonic()
        last_step, at = self._last
        if step == last_step and now - at < self._REDRAW_S and done != total:
            return
        self._last = (step, now)
        n = f"{done}" if total is None else f"{done} of {total}"
        line = f"toki {self._command}: {_STEPS.get(step, step + ' {n}').format(n=n)}"
        self._write("\r\033[K" + line[: self._width])
        self._drawn = True

    def waiting(self) -> None:
        self.note(f"toki {self._command}: waiting for another run on this index")

    def note(self, line: str) -> None:
        """Print `line` on stderr, above the progress line."""
        self.clear()
        self._write(line + "\n")

    def clear(self) -> None:
        if self._drawn:
            self._write("\r\033[K")
            self._drawn = False

    @staticmethod
    def _write(text: str) -> None:
        try:
            sys.stderr.write(text)
            sys.stderr.flush()
        except (OSError, ValueError):  # stderr gone: progress is not worth failing for
            pass


@contextmanager
def _progress(args: argparse.Namespace) -> Iterator[_Progress]:
    """A `_Progress` for the command, live on a terminal without `--json`, its line cleared
    when the command ends."""
    if args.command == "check":
        building = "the main branch" if args.commits is None else args.commits[0]
    else:
        building = args.rev
    if len(building) == 40 and all(c in "0123456789abcdef" for c in building):
        building = building[:12]  # a full commit hash, shortened as git shortens one
    printer = _Progress(args.command, _is_terminal(sys.stderr) and not args.json, building)
    try:
        yield printer
    finally:
        printer.clear()


def _sweep(args: argparse.Namespace, loaded: LoadedConfig) -> int:
    from toki import pipeline  # imported here: it loads the adapters' heavy modules

    config = loaded.config
    root, own = home.repo_home_for(args.repo, args.home)
    _say_sending(args, config)
    # A setup error raises, and `_run` says it: no report (ADR-0037, decision 6).
    with _progress(args) as progress:
        result = pipeline.run_sweep(
            root,
            own / "data",
            config,
            args.rev,
            wait_s=args.wait,
            waiting=progress.waiting,
            progress=progress,
            show_bars=progress.live,
        )
    _sweep_notes(result, config)
    document = result.to_dict(loaded.overrides)
    error = None if args.out is None else _write_error("sweep", document, args.out)
    text = _sweep_text(result, args.out if error is None else None)
    if error is not None:  # the report is still printed, under the failure
        document = {**document, "status": "failed", "error": error}
        _print(args, document, f"{error}\n{text}", "bad")
        return 1
    _print(args, document, text, "good" if result.status == "ok" and not result.groups else "warn")
    return 0


def _sweep_notes(result: SweepResult, config: Config) -> None:
    """Say on stderr what the report alone would leave easy to miss: a level with no unit in
    scope, and old indexes not deleted. A commit with nothing to index the report's first line
    says."""
    built = dict(result.built)
    for level, n in result.in_scope:
        if n == 0 and built.get(level, 0) > 0:
            print(
                f"toki sweep: none of the {count(built[level], level.value)} indexed is under"
                f" the source folders the config names ({', '.join(config.source_roots)}), so"
                " none was swept; name this repository's source folders in source_roots, in"
                f" its {REPOSITORY_CONFIG}",
                file=sys.stderr,
            )
    if result.prune_error is not None:
        print(f"toki sweep: {commands.not_pruned(result.prune_error)}", file=sys.stderr)


def _write_error(command: str, document: dict[str, object], out: Path) -> str | None:
    """Write `document` as JSON to `out`. When it cannot be, say why on stderr and return
    it."""
    try:
        write_report(out, document)
    except OSError as e:
        error = (
            f"toki {command}: cannot write {out} ({os_words(e)}); give --out a path you can write"
        )
        print(error, file=sys.stderr)
        return error
    return None


# --- Text renderers: what each command prints without --json --------------------------------


# What a check was doing when it failed, by the step its failure names.
_DOING = {
    "config": "reading the config",
    "git": "reading the repository",
    "setup": "starting up",
    "index": "finding or making the index of the commit your work is compared with",
    "lock": "waiting for another toki run",
    "load_index": "loading the index of the commit your work is compared with",
    "module_map": "reading the repository's modules",
    "map_units": "finding the functions and blocks your work changed",
    "prepare": "leaving out changed code too small to compare",
    "embed": "embedding the changed code",
    "search": "searching for similar code",
    "suppress": "leaving out pairs set aside as answered",
    "align": "comparing the similar code statement by statement",
    "merge_emit": "writing the findings",
}


def _check_text(outcome: commands.CheckOutcome) -> str:
    if outcome.failure is not None:
        step, message = outcome.failure
        doing = f" while {_DOING[step]}" if step in _DOING else ""
        lines = [f"toki check: failed{doing}, so your work was not checked", f"  {message}"]
        if outcome.rebuild is not None:
            lines.append(
                "  The index it uses may be missing or damaged; rebuild it with " + outcome.rebuild
            )
        lines.append("  The check only reports, so carry on with your work.")
    elif outcome.status == "not_checked":
        from toki.pipeline import NO_CODE_TO_INDEX  # loaded already: the check ran it

        base = (outcome.base or "")[:12]
        lines = [
            f"toki check: not checked: the commit your work is compared with, {base}, has"
            f" {NO_CODE_TO_INDEX}, so there is nothing to compare your work with"
        ]
    else:
        lines = [_findings(outcome.findings, _compared(outcome))]
    lines += [f"toki check: warning: {w}" for w in outcome.warnings]
    if outcome.run_dir is not None:
        lines.append(f"\nRun saved in {outcome.run_dir} ({', '.join(outcome.saved)})")
    if outcome.findings:  # the rules come with the findings they govern (ADR-0042, d3)
        lines.append("\n" + decision_rules_text().rstrip("\n"))
    return "\n".join(lines)


_PROOF = {  # what a proof form shows: its form covers the largest equal run only
    "verbatim": "the largest matched run is a verbatim copy",
    "renamed": "the largest matched run is a copy with identifiers or literals changed",
}


def _findings(findings: Sequence[dict[str, Any]], compared: str) -> str:
    """The check's findings: the outcome line, then `compared`, then each finding."""
    out = [f"toki check: {count(len(findings), 'finding')}" if findings else "toki check: none"]
    out.append(compared)
    for f in findings:
        out.append(f"\n{f['finding_id']}  {_found_by(f)}")
        out.append(f"  new:   {_where(f, 'new')}")
        out.append(f"  match: {_where(f, 'match')}")
        whole = [f["new_unit"]["lines"], f["match_unit"]["lines"]]
        for r in f["matched_ranges"]:
            if [r["new"], r["match"]] != whole:  # whole units: the two lines above say it
                out.append(f"  lines: new {_lines(r['new'])} = match {_lines(r['match'])}")
        if f.get("proof"):  # ADR-0036: equal statement-run hashes, verbatim or renamed
            form = f["proof"]["form"]
            out.append(f"  proof: {_PROOF.get(form, f'{form} copy')}")
        if company := _company(f.get("company")):
            out.append(f"  company: {company}")
    return "\n".join(out)


def _found_by(f: dict[str, Any]) -> str:
    """How a finding's pair was found (ADR-0035, decision 2): `proof`, with its cosine when
    it has one, or `cosine <score> (<model>)`."""
    cosine, model = f["scores"]["embedding_cosine"], f["embedding_model"]
    score = "" if cosine is None else f"cosine {cosine:.3f} ({model})"
    if f["kind"] == "proof":
        return "proof" + (f", {score}" if score else "")
    return score


def _compared(outcome: commands.CheckOutcome) -> str:
    """The line that names what the check compared with: the base commit, where the branch
    left the main branch when it checked the work on one, and the config version, once per
    run (ADR-0035, decision 2)."""
    left = "" if outcome.main is None else f", where your branch left {outcome.main},"
    return (
        f"  compared with {(outcome.base or '')[:12]}{left} under config {outcome.config_version}"
    )


def _company(c: dict[str, Any] | None) -> str | None:
    """A finding's company in one line (the abstractions design, 2.1), or `None` when it has
    nothing beyond the pair: for a proven pair the functions that share its run, which
    include the match, so it prints only when there are more; for a cosine pair the new
    unit's other search hits, which leave the match out."""
    if not c:
        return None
    run = c["basis"] == "run"
    beyond = c["count"] - 1 if run else c["count"]  # past the pair: a run company holds the match
    if beyond < 1:
        return None
    spread = f"in {count(c['files'], 'file')} and {count(c['modules'], 'module')}"
    if run:
        others = count(beyond, "other function")
        lines = _lines(c["run"]["new"])
        n = c["count"]
        return f"the match and {others} share the run at new lines {lines}, {n} functions {spread}"
    floor = "at least " if c["at_least"] else ""
    return f"{floor}{count(beyond, 'other unit')} near the new one, {spread}"


def _where(f: dict[str, Any], side: str) -> str:
    """Where a finding's side (`new` or `match`) is, and after it where it is in the base
    commit: nothing when that is the same place, or in a finding that does not say; the base
    unit's symbol when it is another (a rename, or code the side replaced)."""
    unit = f[f"{side}_unit"]
    place = _loc(unit["file"], unit["lines"][0], unit["lines"][1], unit["symbol"])
    base = f.get(f"{side}_base", unit)
    if base is None:
        return f"{place} (all lines new)"
    symbol = base.get("symbol", unit["symbol"])  # runs saved before 2026-12-19 have none
    renamed = symbol not in (None, unit["symbol"])
    if (base["file"], base["lines"]) == (unit["file"], unit["lines"]) and not renamed:
        return place
    path = "" if base["file"] == unit["file"] else f"{base['file']}:"
    return f"{place} (base {path}{_lines(base['lines'])}{f' {symbol}' if renamed else ''})"


def _lines(lines: Sequence[int]) -> str:
    return f"{lines[0]}-{lines[1]}"


def _loc(file: str, start: int, end: int, symbol: str) -> str:
    """Where a unit is, `file:start-end symbol`, as check and sweep both write it."""
    return f"{file}:{start}-{end} {symbol}"


# How `toki status` names a thing it looked at (`commands.StatusItem.name`) where the name
# with spaces for underscores will not do (`_status_label`).
_STATUS_LABELS = {"source_roots": "source folders"}


def _status_label(name: str) -> str:
    return _STATUS_LABELS.get(name, name.replace("_", " "))


def _status_text(s: commands.Status) -> str:
    problems = len(s.problems)
    if problems:
        head = f"toki status: {count(problems, 'problem')} to fix first, each with its fix below"
    else:
        head = "toki status: ready; toki check and toki sweep can run here"
    width = max((len(_status_label(item.name)) for item in s.items), default=0) + 1
    indent = " " * (width + 3)
    lines = [head]
    for item in s.items:
        label = f"  {(_status_label(item.name) + ':').ljust(width)} "
        lines.append(_fill(item.found, label, indent))
        if item.problem is not None:
            lines.append(_fill(item.problem, f"{indent}problem: ", indent))
    return "\n".join(lines)


def _fill(text: str, first: str, rest: str) -> str:
    """`text` wrapped at 99 columns, never inside a word: a path, with the hyphens every
    repository's directory under the home has, stays whole, so a command can be copied."""
    return textwrap.fill(
        text,
        99,
        initial_indent=first,
        subsequent_indent=rest,
        break_long_words=False,
        break_on_hyphens=False,
    )


def _setup_text(o: commands.SetupOutcome) -> str:
    p = o.plan
    if o.written:
        head = f"toki setup: wrote {commands.listed(o.written)}"
    elif o.status == "not_written":
        head = f"toki setup: wrote nothing, as no one could be asked; {o.next}"
    elif any(f.writes for f in p.files):
        head = "toki setup: wrote nothing, as you said no"
    elif o.checks.bad_setup:
        head = "toki setup: nothing to write, but the checks below found a problem"
    else:
        head = "toki setup: nothing to write; this repository is set up"
    lines = [head, f"  main branch:    {p.main or 'not found; ' + str(p.main_problem)}"]
    roots = ", ".join(p.source_roots) or "none of " + ", ".join(commands.SOURCE_FOLDERS)
    lines.append(f"  source folders: {roots}")
    lines += [f"  {given}: {why}" for given, why in p.not_applied]
    for f in p.files:
        said_of = commands.SETUP_ACTIONS[f.action]
        if f.name in o.written:
            said = said_of.done
        else:
            said = said_of.before if o.unasked else said_of.declined
        lines.append(f"  {f.name}: {said}")
        if o.unasked and f.writes:
            lines += ["", textwrap.indent(f.shown, "      ").rstrip("\n"), ""]
    lines += [f"  {name}: {why}" for name, why in p.left_out]
    if o.next is not None and o.status != "not_written":  # that head says its own step
        lines.append(f"  next: {o.next}")
    return "\n".join(lines) + "\n\n" + _status_text(o.checks)


def _history_text(h: commands.History) -> str:
    runs = h.runs
    lines = [
        f"toki history: config {h.group}, saved runs in {h.runs_dir}",
        f"  runs: {sum(runs.values())} ({runs['failed_open']} failed,"
        f" {runs['unfinished']} unfinished, {runs['not_checked']} with no function to check)",
        f"  branches: {h.branches} (with a run that checked a function;"
        f" {h.planted_branches} more showed only findings planted as tests, left out)",
        f"  findings shown: {h.findings} ({h.planted} more planted as tests, left out)",
        f"  answered by a person: {h.answered}, real copies: {h.copies}",
        f"  led to an approved change: {h.led_to_change}",
    ]
    if h.others:
        named = "; ".join(f"{group} ({count(k, 'run')})" for group, k in h.others)
        lines.append(
            f"  other configs, not counted: {named}; to count one, name it with --config, or a"
            " file that extends it and sets the same"
        )
    if h.no_config:
        lines.append(
            f"  not counted: {count(h.no_config, 'run')} whose config could not be read, which no"
            " config counts"
        )
    if h.skipped:
        lines.append(
            f"  skipped: {count(len(h.skipped), 'run')} that cannot be read (left by an older"
            f" toki, or damaged), first {h.skipped[0]}; nothing counts them, so fix each by"
            " hand or delete its folder"
        )
    lines += [f"  warning: {w}" for w in h.warnings]
    return "\n".join(lines)


# How `toki answer` names a field of an answer that is not its own name.
_LABELS = {
    "right": "a real copy",
    "led_to_change": "led to an approved change",
    "planted": "planted as a test",
}


def _answer_text(a: commands.AnswerOutcome) -> str:
    whose = "the agent's" if a.who == "llm" else "the user's"
    changed = ", changing what an earlier answer said" if a.replaced else ""
    lines = [f"toki answer: recorded {whose} answer to {a.finding_id}{changed}"]
    for key in commands.USER_FIELDS if a.who == "user" else commands.LLM_FIELDS:
        if key in a.answer:
            was = f" (was {_answered(a.replaced[key])})" if key in a.replaced else ""
            lines.append(f"  {_LABELS.get(key, key)}: {_answered(a.answer[key])}{was}")
    lines.append(f"Saved in {a.answers_file}{_counted(a)}")
    return "\n".join(lines)


def _counted(a: commands.AnswerOutcome) -> str:
    """What `toki history` does with the answer: it counts only the user's, under the config
    of the run that holds it, and leaves out a copy planted as a test."""
    if a.who != "user":
        return ""
    if a.answer.get("planted"):
        return "; `toki history` leaves it out of its counts, as a copy planted as a test"
    if a.counted_under is None:
        return "; `toki history` cannot count it, as that run's config is not known"
    return f"; `toki history` counts it under config {a.counted_under}"


def _answered(value: object) -> str:
    if isinstance(value, bool):
        return "yes" if value else "no"
    return "not answered" if value is None else str(value)


def _index_text(r: "IndexResult") -> str:
    commit = r.info.commit[:12]
    units = f"{count(r.info.functions, 'function')} and {count(r.info.blocks, 'block')}"
    if r.reused:
        return f"toki index: {commit} is already indexed ({units}); --rebuild makes it again"
    seconds = r.latency_s.get("total", 0.0)
    files = count(r.files, "file")
    return f"toki index: indexed {commit}: {units} from {files} in {seconds:.0f} s"


def _sweep_text(r: SweepResult, out: Path | None) -> str:
    commit = r.commit[:12]
    if r.status == "nothing_to_index":
        from toki.pipeline import NO_CODE_TO_INDEX  # loaded already: the sweep ran it

        head = f"toki sweep: nothing to sweep: {commit} has {NO_CODE_TO_INDEX}"
    elif not r.groups:
        head = f"toki sweep: no group of copies to look at in {commit}"
    else:
        head = f"toki sweep: {count(len(r.groups), 'group')} of copies to look at in {commit}"
    lines = [head, f"  under config {r.config_version}, cosines from {r.embedding_model}"]
    for g in r.groups:
        layer = g.layer.value.replace("_", " ")  # `near copies`, not the report's key
        lines.append(
            f"\n{g.group_id}  {len(g.members)} {g.level.value}s ({layer}),"
            f" best cosine {g.best_cosine:.3f}"
        )
        lines += [f"  {_at(u.ref)}" for u in g.members]
    if out is not None:
        lines.append(f"\nReport written to {out}")
    return "\n".join(lines)


def _at(ref: UnitRef) -> str:
    return _loc(ref.file, ref.lines.start, ref.lines.end, ref.symbol)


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
                " directory is in); a relative path given to another option is still read"
                " from the current directory",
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
                f" repository's .toki/config.toml, else {_DEFAULTS})",
            },
        ),
        "main": (
            "--main",
            {
                "default": None,
                "metavar": "BRANCH",
                "help": "the main branch (default: the one the repository's"
                f" {REPOSITORY_CONFIG} saves, else the one origin/HEAD points at, else main,"
                " else master)",
            },
        ),
        "wait": (
            "--wait",
            {
                "type": home.seconds,
                "default": home.DEFAULT_WAIT_S,
                "metavar": "SECONDS",
                "help": "how many seconds to wait while another toki makes or prunes this"
                f" repository's index (default: {home.DEFAULT_WAIT_S:g}, which is"
                f" {home.DEFAULT_WAIT_S / 60:g} minutes)",
            },
        ),
        "json": (
            "--json",
            {
                "action": "store_true",
                "default": False,
                "help": "print one JSON document on stdout instead of text, its outcome in status",
            },
        ),
    }


class _UsageError(Exception):
    """A command line `parser` cannot parse; `main` reports it."""

    def __init__(self, parser: argparse.ArgumentParser, message: str) -> None:
        super().__init__(message)
        self.parser = parser


class _Parser(argparse.ArgumentParser):
    """An `ArgumentParser` that raises its errors to `main`, so `--json` covers them too.
    Its subcommands' parsers are of this class as well; `commands` holds them by name."""

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self.commands: dict[str, _Parser] = {}

    def error(self, message: str) -> NoReturn:
        raise _UsageError(self, message)


def _parser() -> _Parser:
    options = _global_options()
    parser = _Parser(
        prog="toki",
        description="Find new code that copies or re-writes code already in a git repository.",
        epilog="Run `toki` alone for a start guide, `toki COMMAND --help` for a command.\n\n"
        + _wrapped(EXIT_CODES),
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("--version", action="version", version=f"toki {version(home.DISTRIBUTION)}")
    top = parser.add_argument_group(
        "global options (before the command or after it, where the command uses them)"
    )
    for flag, kwargs in options.values():
        top.add_argument(flag, **{**kwargs, "default": argparse.SUPPRESS})
    subcommands = parser.add_subparsers(dest="command", metavar="COMMAND")

    def command(
        name: str,
        help: str,
        description: str,
        examples: str,
        *,
        exclude: Collection[str] = (),
        exits: str = EXIT_CODES,
    ) -> _Parser:
        """A subcommand taking every global option but those in `exclude`, with examples and
        the exit codes `exits` last. No parser sets their defaults, so one given before the
        command stands, and `_parse` can tell one given before a command that does not use
        it."""
        p = parser.commands[name] = subcommands.add_parser(
            name,
            help=help,
            description=_wrapped(description),
            epilog=f"Examples:\n{examples}\n\n{_wrapped(exits)}",
            formatter_class=argparse.RawDescriptionHelpFormatter,
        )
        for option, (flag, kwargs) in options.items():
            if option in exclude:
                continue
            p.add_argument(flag, **{**kwargs, "default": argparse.SUPPRESS})
        return p

    check = command(
        "check",
        "check the work on your branch, or one commit against another, for duplicated code",
        "Check the work on your branch, committed or not (untracked files included), against"
        " the commit where it left the main branch; or check commit B against commit A. It"
        " looks for code that copies or re-writes code already in the repository. It makes"
        " the index of the commit it compares with first when there is none, prints the"
        " findings and saves the run. Report-only: it changes nothing in the repository.",
        "  toki check                       the work on your branch, committed or not\n"
        "  toki check --main develop        the same, for a branch cut from develop\n"
        "  toki check --commits HEAD~1..HEAD\n"
        "                                   the last commit, against the one before it\n"
        "  toki check -C ~/code/shop        a repository elsewhere",
        exits=CHECK_EXIT_CODES,
    )
    check.add_argument(
        "--commits",
        type=_commits,
        metavar="A..B",
        help="check commit B against commit A instead of the work on your branch",
    )

    command(
        "status",
        "show what check and sweep would use here, and what to fix first",
        "Show what `toki check` and `toki sweep` would use in this repository: the main"
        " branch, the config and where it comes from, the home and its indexes, the embedding"
        " model and whether"
        " it is downloaded, and whether the source folders the config names hold the code."
        " Each problem comes with its fix. Changes nothing, and makes no network or model"
        " call.",
        "  toki status                      this repository\n"
        "  toki status --json               the same, as one JSON document\n"
        "  toki status -C ~/code/shop       a repository elsewhere",
        exclude={"wait"},
        exits="Exit codes: 0 when it reported, problems found included; 1 when it could not"
        " finish; 2 for a bad command line or no repository, or a bad config or"
        f" {_HOME}, which it reports with the rest; 130 stopped by Ctrl-C.",
    )

    setup = command(
        "setup",
        "write the repository's toki config and the toki section, asking before each",
        f"Set up this repository for toki: find its main branch and source folders, write"
        f" {REPOSITORY_CONFIG} (extending the shipped config --config names, default"
        f" {_DEFAULTS}) unless it has one, and put the section that makes its coding"
        f" sessions run `toki check` in {INSTRUCTION_FILES[0]} or {INSTRUCTION_FILES[1]},"
        " replacing a toki section already there. With CLAUDE.md it also writes two skills,"
        f" one that runs the check, {CHECK_SKILL_FILE}, and one for the other commands,"
        f" {TOKI_SKILL_FILE}, replacing any other text there, unless --no-skill"
        " is given. It asks before each file on a terminal;"
        " with --yes it writes them all; with neither it writes nothing and prints what it"
        " would write. It never commits, and writes no data in the repository. It ends with"
        " the checks of `toki status`. check and sweep send code only to the embedding model,"
        " and the shipped configs' embedding model runs on this machine, so nothing leaves"
        " it.",
        "  toki setup                       asks before each file\n"
        "  toki setup --yes                 writes every file without asking\n"
        "  toki setup --instructions AGENTS.md\n"
        "                                   the section goes in AGENTS.md, and no skills\n"
        "  toki setup --no-skill            the config and the section only",
        exclude={"wait"},
        exits="Exit codes: 0 when it wrote what it was allowed to, or nothing was needed; 1"
        " when a file could not be read or written; 2 for a bad command line, config or"
        f" {_HOME}, or no repository, before it writes anything, or for a config its last"
        " checks find bad; 130 stopped by Ctrl-C.",
    )
    setup.add_argument("--yes", action="store_true", help="write every file without asking")
    setup.add_argument(
        "--instructions",
        choices=INSTRUCTION_FILES,
        help="the file for the toki section (default: the one the repository has, or of both"
        " the one that holds a toki section; else asked on a terminal, and"
        f" {INSTRUCTION_FILES[0]} when no one is asked)",
    )
    setup.add_argument(
        "--no-skill",
        action="store_true",
        help=f"leave out both skills, offered when the section goes in {INSTRUCTION_FILES[0]}",
    )

    command(
        "history",
        "count the saved runs of `toki check` and the answers to their findings",
        "Count the runs `toki check` saved for this repository under the config: runs (and"
        " how many failed), branches, findings shown, and how many a person answered, found"
        " a real copy, and acted on. A finding the user marked as planted as a test (`toki answer"
        " FINDING copy --planted`), and a branch that showed only such findings, are left"
        " out. Checks nothing. Runs saved under other configs are named, not counted.",
        "  toki history                     the runs under this repository's config\n"
        "  toki history --config v1         the runs under v1",
        exclude={"main", "wait"},
    )

    answer = command(
        "answer",
        "record an answer to a finding of `toki check`",
        "Record an answer to a finding `toki check` showed, in the saved run that last showed"
        " it (or the run --run names), for `toki history` to count. The user's answer says"
        " whether the finding names code that really is a copy or a re-write (copy or not-copy)"
        " and whether it led to a change they approved. With --agent, the answer is the coding"
        " agent's decision and its evidence. FINDING is the finding's id, or its start when no"
        " other finding's id starts so. The user's answer needs copy or not-copy (right or wrong,"
        " the words before 0.10.0, are still taken); any other field"
        " not given keeps what an earlier answer gave it, and one given again replaces it, as"
        " the output says. `toki history` counts only the user's answers, under the config of"
        " the run that holds them.",
        "  toki answer f-3c2a copy --changed      the user: a real copy, and it led to a change\n"
        "                                         they approved\n"
        "  toki answer f-3c2a not-copy --note 'a guard'\n"
        "                                         the user: not a copy, in their words\n"
        "  toki answer f-3c2a --agent --decision keep --evidence 'src/a.ts:12 differs'\n"
        "                                         the agent's decision and evidence",
        exclude={"config", "main", "wait"},
    )
    answer.add_argument("finding", type=_finding, metavar="FINDING", help="the finding's id")
    answer.add_argument(
        "answer",
        nargs="?",
        choices=_ANSWERS,
        metavar=_TAUGHT,
        help="copy or not-copy, which the user's answer needs: the finding names a real copy or"
        " re-write, or not (right or wrong are still taken)",
    )
    answer.add_argument(
        "--run",
        metavar="RUN",
        help="the saved run to answer in (default: the latest that showed it)",
    )
    change = answer.add_mutually_exclusive_group()
    change.add_argument(
        "--changed",
        dest="led_to_change",
        action="store_const",
        const=True,
        help="the finding led to a change the user approved",
    )
    change.add_argument(
        "--no-change",
        dest="led_to_change",
        action="store_const",
        const=False,
        help="the finding led to no change",
    )
    answer.add_argument("--note", help="the user's note, in their words")
    answer.add_argument(
        "--planted", action="store_true", help="the user says the copy was planted as a test"
    )
    answer.add_argument("--agent", action="store_true", help="record the agent's answer instead")
    answer.add_argument(
        "--decision",
        choices=commands.DECISIONS,
        help="reuse the existing code, extract a shared one, or keep both",
    )
    answer.add_argument("--evidence", help="the agent's evidence: files and lines, and why")

    index = command(
        "index",
        "make the index of one commit (check and sweep make it when needed)",
        "Make the index of one commit: every function and block in it, for check and sweep"
        " to compare code with. An index of the commit made under the same config and"
        " embedding model is reused unless --rebuild is given. A commit with no code to index"
        " is reported, not a failure.",
        "  toki index                       index HEAD, or reuse its index\n"
        "  toki index --rev main            index the tip of main, which a check uses\n"
        "                                   on a branch cut from it\n"
        "  toki index --rev main --rebuild  replace a damaged index",
        exclude={"main"},
    )
    index.add_argument("--rev", default="HEAD", help="the commit to index (default: HEAD)")
    index.add_argument(
        "--rebuild",
        action="store_true",
        help="make it anew even when the commit has an index, to replace a damaged one",
    )

    sweep = command(
        "sweep",
        "report copies and near copies across one commit's code",
        "Report the copies and near copies across one commit's code, in groups, each pair with"
        " its cosine (how alike the embedding model finds them, at most 1). It reads the"
        " commit only: work not committed is left out. Makes the commit's index first when it"
        " has none. Report-only, and sends code"
        " only to the embedding model.",
        "  toki sweep                       sweep HEAD, a text summary to stdout\n"
        "  toki sweep --json                sweep HEAD, the report to stdout\n"
        "  toki sweep --rev main --out ~/sweep.json\n"
        "                                   sweep main, the report to a file",
        exclude={"main"},
    )
    sweep.add_argument("--rev", default="HEAD", help="the commit to sweep (default: HEAD)")
    sweep.add_argument(
        "--out",
        type=Path,
        metavar="FILE",
        help="write the sweep report to this file; stdout gets the report only with --json, a"
        " text summary otherwise",
    )

    instructions = command(
        "instructions",
        "print the section that makes a repository's coding sessions run `toki check`",
        "Print the section for a repository's CLAUDE.md or AGENTS.md: when to run"
        " `toki check`, and to follow the rules it prints after its findings. With --decide,"
        " print those rules instead: how to decide and record each finding.",
        "  toki instructions                print the section\n"
        "  toki instructions --decide       print the rules toki check prints after its\n"
        "                                   findings\n"
        "  toki setup                       add the section to CLAUDE.md or AGENTS.md,\n"
        "                                   replacing a toki section already there",
        exclude=set(options),
        exits="Exit codes: 0 done; 2 bad command line; 130 stopped by Ctrl-C.",
    )
    instructions.add_argument(
        "--decide",
        action="store_true",
        help="print the rules for deciding and recording each finding, which toki check prints"
        " after its findings, in place of the section",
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


def _finding(text: str) -> str:
    """A finding's id, or its start: not empty."""
    if not text.strip():
        raise argparse.ArgumentTypeError("give a finding's id, as `toki check` printed it")
    return text.strip()


def _commits(text: str) -> tuple[str, str]:
    """A `--commits` value, `A..B`: the base and the head, both named."""
    base, dots, head = text.partition("..")
    if not (dots and base and head) or head.startswith("."):
        raise argparse.ArgumentTypeError(f"not two commits as A..B: {text!r}")
    return base, head


if __name__ == "__main__":
    raise SystemExit(main())
