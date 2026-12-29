"""The order of steps of toki's everyday commands (ADR-0033, decision 5).

    toki check [--commits A..B]      (and the global -C, --home, --config, --main, --wait)
    toki history                     (and -C, --home, --config)
    toki answer FINDING ...          (and -C, --home)
    toki status                      (and -C, --home, --config, --main)
    toki setup [--yes] [--instructions FILE] [--no-skill]   (and -C, --home, --config, --main)

`check` snapshots the work, uncommitted and untracked files included, as a dangling commit and
checks it against the merge base with the main branch (`--main`, else the branch
`origin/HEAD` points at, else `main`, else `master`; the local branch, unless `origin`'s is
nearer HEAD); with `--commits A..B` it checks commit B against commit A instead, and records no
branch. `pipeline.run_check` builds
the base's index when it has none (ADR-0040). It prints every finding
(ADR-0035), or "not checked" when the base has no unit to index, and saves the run.
Report-only: it changes no ref, index or working file of the repository, and raises nothing
but `HomeError` (a refused home is a bad command line), so `cli.py` exits 0 after a valid
command line (N6; ADR-0043, decision 1; ADR-0039, decision 5).

This module holds the order of steps and the history's arithmetic, and returns what each
command found as an object (`CheckOutcome`, `History`, `AnswerOutcome`, `Status`) that
`cli.py` prints as text or JSON (ADR-0033, decision 5; ADR-0039, decision 4). It calls
`pipeline` functions and reads their result objects, passing on the progress callback
`cli.py` gives it; its I/O (git, the run folders) is `adapters/home.py`. It builds no
adapter and opens no network connection itself (ADR-0033, decision 5; ADR-0034, decision 2).

Runs quote private code, so they stay under the home, in `<home>/<repo>-<hash>/`, a folder
that tells git to ignore it, where the home is `--home`, else `TOKI_HOME`, else
`$XDG_DATA_HOME/toki`, else `~/.local/share/toki` (ADR-0043, decisions 1 and 2).

`history` checks nothing: it counts the repository's saved runs under the config `cli.py`
built (branches, findings shown, and the user's answers to them), names the other configs
runs were saved under, and prints the counts. A config is its version and the overrides a
repository's `.toki/config.toml` sets on top of it (ADR-0039, decision 6): each run records
them in `run.json` and the findings document, and `history` groups runs by both.

`answer` checks nothing either: it writes one answer to a finding, the invoking agent's
(`llm`) or the person's (`user`), into the `answers.json` of the latest run that showed the
finding, or of the run named, so that `history` counts it (D8).

`status` checks nothing and writes nothing: it looks at what a check or sweep would meet (the
repository, its main branch, the config and its source, the home and its builds, the
embedding model's weights, a hosted service's host, the source folders) and
returns each with any problem and its fix (`Status`). It makes no network or model call: the
pipeline functions it asks look at files, the PATH and the environment only (ADR-0034,
decision 2).

`setup` plans the files a repository needs (`SetupPlan`): its `.toki/config.toml`, with
the source folders it finds, the toki section of its `CLAUDE.md` or `AGENTS.md`, put in
place of one already there, and, with `CLAUDE.md`, the skills, toki's whole files. `cli.py`
asks before each write and writes each file it is told yes to
(`files.write_repository_file`); then `status` runs. It writes config and instructions
only, never data, and never commits (ADR-0045, decision 4). A hosted service is
named before any code is sent to it (`sending_to`; ADR-0034, decision 4).
"""

import json
import shlex
import time
from collections import Counter
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import UTC, datetime
from pathlib import Path
from typing import TYPE_CHECKING, Any, NamedTuple

from toki.adapters import files, home
from toki.adapters.files import REPOSITORY_CONFIG, LoadedConfig, repository_config_unused
from toki.adapters.home import HomeError, StepError
from toki.adapters.module_map import OVERRIDE_PATH
from toki.model import (
    MORE_TIME,
    REBUILD,
    WAIT,
    Config,
    ConfigError,
    TokiError,
    count,
    glob_matches,
    is_shown,
    overrides_id,
    reason_of,
    under_root,
)

if TYPE_CHECKING:
    from toki.pipeline import CheckResult, HostedService, Progress


@dataclass(frozen=True, slots=True)
class CheckRequest:
    """What `toki check` was asked to do. `commits` is (A, B) for `--commits A..B`, None for
    the uncommitted work against the main branch; `main` is `--main` or the branch the
    repository's config saves, None to detect it;
    `config_name` is the `--config` value, None when none was given."""

    repo: Path
    main: str | None
    commits: tuple[str, str] | None
    config_name: str | None
    home: Path | None
    wait_s: float


@dataclass(frozen=True, slots=True)
class CheckOutcome:
    """What `toki check` found: the base and head commits and the config version it ran
    under (None when it failed before the config was read), the findings it shows (every one
    in the findings document; ADR-0035), the step it failed at and why, the command that
    rebuilds a damaged base index, its warnings, where the run was saved (None when it failed
    before a run folder was made) with the files saved there, whether the base had nothing
    to index, and the main branch the work's base is on, as a person names it (None for two
    commits, or a check that failed before it found the branch). Its `status` follows from
    those."""

    base: str | None = None
    head: str | None = None
    config_version: str | None = None
    findings: tuple[dict[str, Any], ...] = ()
    failure: tuple[str, str] | None = None  # (step, message)
    rebuild: str | None = None  # the command line, quoted for a shell
    warnings: tuple[str, ...] = ()
    run_dir: Path | None = None
    saved: tuple[str, ...] = ()
    nothing_to_index: bool = False
    main: str | None = None

    @property
    def status(self) -> str:
        """`failed_open` after a failure, `not_checked` when the base had nothing to index,
        else `ok`."""
        if self.failure is not None:
            return "failed_open"
        return "not_checked" if self.nothing_to_index else "ok"

    def to_dict(self) -> dict[str, object]:
        """The document `toki check --json` prints."""
        return {
            "status": self.status,
            "base": self.base,
            "main": self.main,
            "head": self.head,
            "config_version": self.config_version,
            "findings": list(self.findings),
            "failure": None
            if self.failure is None
            else {"stage": self.failure[0], "message": self.failure[1]},
            # Every command's failure document has `error` (ADR-0039, decision 5, amended).
            "error": None if self.failure is None else self.failure[1],
            "rebuild": self.rebuild,
            "warnings": list(self.warnings),
            "run_dir": None if self.run_dir is None else str(self.run_dir),
            "saved": list(self.saved),
        }


def check(
    request: CheckRequest,
    config: LoadedConfig | ConfigError,
    waiting: Callable[[], None] | None = None,
    progress: "Progress | None" = None,
    show_bars: bool | None = None,
) -> CheckOutcome:
    """Run the check, save the run, and return what it found. `config` is the one `cli.py`
    built, or why it could not, which fails the check open; `waiting` is called when the check
    first waits for another run's lock; `progress` and `show_bars` go to `pipeline.run_check`.
    Raises only `HomeError`, a bad command line: anything else must never block a session."""
    try:
        return _check(request, config, waiting, progress, show_bars)
    except HomeError:
        raise
    except Exception as e:  # fail open (N6)
        stage = e.stage if isinstance(e, StepError) else "check"
        return CheckOutcome(failure=(stage, said(e, {WAIT: WAIT_LONGER})))


# The step a failure whose `fix` is `WAIT` ends with, in a command that takes --wait.
WAIT_LONGER = ", or wait longer with --wait SECONDS"


def rebuild_step(rebuild: str) -> str:
    """The step a failure whose `fix` is `REBUILD` ends with: `rebuild`, the command that
    rebuilds the index (`rebuild_command`)."""
    return f"; rebuild it with `{rebuild}`"


def said(error: BaseException, steps: Mapping[str, str]) -> str:
    """What a command says of `error`: its words (`reason_of`), then the step its `fix` names
    in `steps`, the steps that command can offer, each as it follows the words (its separator
    first). The stage or adapter that raised it leaves such a step out (`TokiError.fix`), so
    it is added here (ADR-0039, decision 1)."""
    fix = error.fix if isinstance(error, TokiError) else None
    return reason_of(error) + (steps.get(fix, "") if fix is not None else "")


def rebuild_command(root: Path, rev: str, config_name: str | None, home_flag: Path | None) -> str:
    """The `toki index --rebuild` command line, quoted for a shell, that rebuilds the index of
    `rev` in the repository at `root`, under the `--config` and `--home` a run was given."""
    return shlex.join(
        [
            "toki",
            "index",
            "-C",
            str(root),
            "--rev",
            rev,
            "--rebuild",
            *(["--config", config_name] if config_name is not None else []),
            *(["--home", str(home_flag)] if home_flag is not None else []),
        ]
    )


def more_time(loaded: LoadedConfig | ConfigError, config_name: str | None) -> str:
    """Where to give a check that ran out of time a longer `time_budget_s`: the file its
    config came from; for a shipped config `--config` named, a file of the person's own; else
    the repository's own, which `toki setup` writes."""
    if isinstance(loaded, LoadedConfig) and loaded.kind != "shipped":
        return f"to give it longer, raise time_budget_s in {loaded.source}"
    if config_name is not None:
        return (
            f"to give it longer, write a config file with extends = {json.dumps(config_name)}"
            " and a larger time_budget_s, and name it with --config"
        )
    return (
        f"to give it longer, run `toki setup` to write the repository's {REPOSITORY_CONFIG},"
        " then raise time_budget_s in it"
    )


def history(repo: Path, config: LoadedConfig, home_flag: Path | None) -> "History":
    """The counts of the repository's saved runs under `config`, the one `cli.py` built.
    Raises `StepError` when the repository or the home cannot be found, `HomeError` when the
    home is refused."""
    _, own = home.repo_home_for(repo, home_flag, create=False)
    return tally(own / "runs", _group_of_config(config))


def _check(
    request: CheckRequest,
    loaded: LoadedConfig | ConfigError,
    waiting: Callable[[], None] | None,
    progress: "Progress | None",
    show_bars: bool | None,
) -> CheckOutcome:
    """Run the check, save it, and return what it found."""
    root, own = home.repo_home_for(request.repo, request.home)
    main_ref: str | None = None
    snapshot: str | None = None
    if request.commits is None:
        main_ref = home.main_ref(root, request.main)
        if main_ref is None:
            raise StepError("git", _no_main(request.main))
        base = home.merge_base(root, main_ref)
        # First, so the work checked is the work as it was asked.
        head = snapshot = home.snapshot(root)
    else:
        base, head = (home.commit_of(root, rev) for rev in request.commits)

    now = datetime.now(UTC)
    run: dict[str, object] = {
        "repo": str(root),
        # Two commits are checked whatever is checked out, so no branch is theirs.
        "branch": home.branch(root) if request.commits is None else None,
        "main_ref": main_ref,
        "base": base,
        "head": head,
        "head_commit": home.commit_of(root, "HEAD"),
        "snapshot": snapshot,
        **_config_record(request.config_name, loaded),
        "toki": home.toki_build(),
        "started_at": now.isoformat(),
    }
    run_dir = home.new_run_dir(own, now, head)
    try:
        home.save_patch(run_dir, root, base, head)
        home.write_json(run_dir / "run.json", run)
    except BaseException:  # no run is saved without its run.json
        home.remove_run_dir(run_dir)
        raise

    began = time.monotonic()
    warnings: list[str] = []
    result: CheckResult | None = None
    document: dict[str, Any] = {}
    failure: StepError | None = None
    try:
        if isinstance(loaded, ConfigError):
            raise StepError("config", f"{loaded}; {FIX_CONFIG}")
        config = loaded.config
        from toki import pipeline  # imported here: it loads the adapters' heavy modules

        warnings += [w for w in [ignored_keys_warning(loaded)] if w]
        warnings += _source_warnings(config, home.files_at(root, head))

        result = pipeline.run_check(
            root,
            own / "data",
            config,
            base,
            head,
            wait_s=request.wait_s,
            waiting=waiting,
            progress=progress,
            show_bars=show_bars,
        )
        document = result.to_dict(loaded.overrides)
        home.write_json(run_dir / "findings.json", document)
        if result.built is not None and result.built.prune_error is not None:
            warnings.append(not_pruned(result.built.prune_error))
        if result.failure is not None:
            f = result.failure
            failure = StepError(f.stage, f.message, f.fix)
    except StepError as e:
        failure = e
    except Exception as e:
        failure = StepError("check", reason_of(e))
    findings = _shown(document["findings"]) if result is not None and failure is None else []
    steps = {WAIT: WAIT_LONGER, MORE_TIME: f"; {more_time(loaded, request.config_name)}"}
    message = "" if failure is None else said(failure, steps)
    rebuild = None
    if failure is not None and failure.fix == REBUILD:  # at any step (the index is damaged)
        rebuild = rebuild_command(root, base, request.config_name, request.home)
    outcome = CheckOutcome(
        base,
        head,
        None if isinstance(loaded, ConfigError) else loaded.config.version,
        tuple(findings),
        None if failure is None else (failure.stage, message),
        rebuild,
        tuple(warnings),
        run_dir,
        nothing_to_index=failure is None and result is not None and result.nothing_to_index,
        main=None if main_ref is None else _branch_name(main_ref),
    )

    run["seconds"] = round(time.monotonic() - began, 1)
    run["status"] = outcome.status
    run["failure"] = None if failure is None else {"stage": failure.stage, "message": message}
    run["warnings"] = warnings
    home.write_json(run_dir / "run.json", run)
    home.write_json(run_dir / ANSWERS, _answers(findings))

    return replace(outcome, saved=tuple(home.saved_names(run_dir)))


def hosted_service(config: Config) -> "HostedService | None":
    """`config`'s hosted embedding service, or None for a local model or an address the
    embedder refuses, whose own error `toki status` reports."""
    from toki import pipeline  # imported here: it loads the adapters' modules

    try:
        return pipeline.hosted_service(config)
    except TokiError:
        return None


def sending_to(config: Config) -> str | None:
    """What a run says before it sends code to `config`'s hosted embedding service: its host,
    address and key variable (ADR-0034, decision 4); None for a local model, or an address the
    embedder refuses, whose own error says why."""
    if (service := hosted_service(config)) is None:
        return None
    return f"sending code to {_service_text(service)}, to embed it"


def _service_text(service: "HostedService") -> str:
    """A hosted service as `toki status` and a run name it: host, address and key variable."""
    key = f"the key in {service.key_env}" if service.key_env else "no key"
    return f"{service.host} ({service.url}, {key})"


def _no_main(main: str | None) -> str:
    """What to say when the main branch (a request's `main`, or the one detected) is not
    found."""
    looked = (
        f"no main branch {main!r}, locally or on origin"
        if main is not None
        else "no main branch found: origin/HEAD names none, and there is no main or master"
        " branch, locally or on origin"
    )
    named = "a branch that exists" if main is not None else "this repository's main branch"
    return (
        f"{looked}; name {named} with --main, or save it as `main` under [repository] in"
        f" {REPOSITORY_CONFIG}"
    )


# The end of every message about a config that cannot be built.
FIX_CONFIG = "fix it, or name another with --config"


def ignored_keys_warning(loaded: LoadedConfig) -> str | None:
    """The one warning for the judge keys `loaded` set and toki ignored (ADR-0035,
    decision 11), or None when it set none. A file's are its own to delete; a shipped
    config's stay, read by an older toki."""
    if not loaded.ignored:
        return None
    keys = ", ".join(loaded.ignored)
    if loaded.kind == "shipped":
        return (
            f"shipped config {loaded.source} sets {keys}, which toki no longer uses: it ignores"
            " them, and nothing needs doing"
        )
    lines = "lines" if len(loaded.ignored) > 1 else "line"
    return f"{loaded.source} sets {keys}, which toki no longer uses; delete the {lines}"


def not_pruned(error: str) -> str:
    """What to say when a new index was made but the old ones could not be deleted."""
    return (
        f"indexed, but old indexes were not deleted ({error}); they only take disk space, and"
        " the next new index tries again"
    )


def _config_record(name: str | None, loaded: LoadedConfig | ConfigError) -> dict[str, object]:
    """What `run.json` says of the config: where it came from, its version and its overrides
    (ADR-0039, decision 6); for one that could not be read, only the `--config` value."""
    if isinstance(loaded, ConfigError):
        return {"config": name, "config_version": None, "config_overrides": None}
    return {
        "config": loaded.source,
        "config_version": loaded.config.version,
        "config_overrides": dict(loaded.overrides),
    }


def _source_warnings(config: Config, files: Sequence[str]) -> list[str]:
    """The warning `_source_problem` gives for the `files` of the work checked, if any."""
    under = _under(files, config.source_roots)
    problem = _source_problem(
        config, files, under, _parseable(config, under), "in the work checked"
    )
    return [] if problem is None else [problem]


def _source_problem(
    config: Config, files: Sequence[str], under: Sequence[str], parseable: int, where: str
) -> str | None:
    """What is wrong when none of the snapshot's `files` (`where`, such as "at HEAD") that
    are `under` the `source_roots` directories (every file, for a config that names no root)
    is one toki parses and `exclude_globs` keeps (`parseable` of them are; A4). When no file
    at all is, a check has nothing to compare with; when some file outside the roots is, the
    index holds it, as it holds every such file, and only the modules are wrong
    (`_none_under`). When toki parses some of the files under the roots but `exclude_globs`
    drops them all, it says that first, naming the globs (`_all_excluded`): those that drop
    the files under the roots when a file outside them is parseable, else those that drop
    any file. None when a file under the roots is parseable."""
    if parseable:
        return None
    roots = config.source_roots
    # With no roots, `under` is `files`, so nothing elsewhere is parseable either.
    elsewhere = bool(roots) and _parseable(config, files) > 0
    if globs := _excluding_globs(config, under if elsewhere else files):
        return _all_excluded(globs, roots if elsewhere else (), where)
    if not elsewhere:
        return _none_parseable(where)
    return _none_under(roots, bool(under))


def _under(files: Sequence[str], roots: tuple[str, ...]) -> list[str]:
    """The `files` under a `source_roots` directory `roots` names, at any depth; every file
    when `roots` names none."""
    if not roots:
        return list(files)
    return [file for file in files if under_root(file, roots) is not None]


def _parseable(config: Config, files: Sequence[str]) -> int:
    """How many of `files` toki parses and `config.exclude_globs` keeps."""
    from toki import pipeline  # imported here: it loads the adapters' modules

    return len(pipeline.source_files(config, files))


def _excluding_globs(config: Config, files: Sequence[str]) -> Counter[str]:
    """For each of `config.exclude_globs` that matches one, how many of the `files` toki
    parses it matches."""
    from toki import pipeline  # imported here: it loads the adapters' modules

    readable = pipeline.source_files(replace(config, exclude_globs=()), files)
    return Counter(g for f in readable for g in config.exclude_globs if glob_matches(f, g))


def _all_excluded(globs: Counter[str], roots: Sequence[str], where: str) -> str:
    """What to say when `exclude_globs` drops every file toki parses under the
    `source_roots` directories `roots`, given only when toki parses a file outside them
    (which may be where the code is), or else every file `where` that it parses: the `globs`
    that drop them, and what a check then meets."""
    place = f"under a source_roots folder ({', '.join(roots)})" if roots else where
    named = ", ".join(f"{g} ({count(k, 'file')})" for g, k in globs.most_common())
    then = (
        "so a check compares your work only with code outside them"
        if roots
        else "so a check has nothing to compare your work with"
    )
    said = (
        f"exclude_globs drops every file {place} that toki reads, by {named}, {then}. If"
        f" they are your code, set exclude_globs in the repository's {REPOSITORY_CONFIG} so"
        " that it keeps them; a file that sets exclude_globs needs a version of its own too"
    )
    if roots:
        said += f"; if your code is outside them, {_MODULE_FALLBACK}, so {_NAME_ROOTS}"
    return said


def _none_under(roots: Sequence[str], any_under: bool) -> str:
    """What to say when no file toki parses is under the `source_roots` directories `roots`,
    though one is elsewhere: no file at all is under them, or none it parses (`any_under`;
    a file it parses that `exclude_globs` drops is `_all_excluded`'s case, said first)."""
    joined = ", ".join(roots)
    what = (
        f"no file under a source_roots folder ({joined}) is one toki reads"
        if any_under
        else f"no file is under a source_roots folder ({joined})"
    )
    return f"{what}, so {_MODULE_FALLBACK}; {_NAME_ROOTS}"


# What a file's module is when no source root holds it, and the fix: `_none_under` and
# `_all_excluded` say both.
_MODULE_IS = (
    "a file's module (the files toki treats as one part of the code) is its whole top-level folder"
)
_MODULE_FALLBACK = f"{_MODULE_IS}, unless {OVERRIDE_PATH} names its module"
_NAME_ROOTS = (
    f"name this repository's source folders in source_roots, in its {REPOSITORY_CONFIG}"
    " (with extends naming the shipped config it builds on, which `toki status` names)"
)


def _none_parseable(where: str) -> str:
    """What to say when no file of the snapshot (`where`) is one toki parses and
    `exclude_globs` keeps: none is TypeScript or Python, as `_all_excluded` is said first."""
    return (
        f"no file {where} is one toki reads and exclude_globs keeps, so a check has nothing"
        " to compare your work with; toki reads only TypeScript and Python files, so run it"
        " in a repository that holds some"
    )


def listed(names: Sequence[str]) -> str:
    """`names` as a person lists them: `a`, `a and b`, `a, b and c`."""
    return names[0] if len(names) == 1 else f"{', '.join(names[:-1])} and {names[-1]}"


# The user's answers `history` counts, each true, false or null (not answered).
_USER_FLAGS = {
    "right": "the finding names code that really is a copy or a re-write",
    "led_to_change": "it led to a change they approved: existing code reused, or a shared"
    " helper made",
    "planted": "the copy was planted as a test",
}
# The fields of the user's answer and of the agent's (`llm`), in the order `toki answer`
# prints them.
USER_FIELDS = (*_USER_FLAGS, "decision", "note")
LLM_FIELDS = ("decision", "evidence")
# The file of a run folder that holds the answers to its findings.
ANSWERS = "answers.json"
# The decisions an answer names: call the existing code, move one implementation somewhere
# both can use, or keep both.
DECISIONS = ("reuse", "extract", "keep")


def _answers(findings: Sequence[dict[str, Any]]) -> dict[str, object]:
    """Room for the invoking LLM's and the user's answer to each finding."""
    return {
        "findings": [
            {
                "finding_id": f["finding_id"],
                "llm": dict.fromkeys(LLM_FIELDS),
                "user": dict.fromkeys(USER_FIELDS),
            }
            for f in findings
        ]
    }


# A group of saved runs that `history` counts together: the config's version and the id of
# its overrides, which names them (None for none; ADR-0039, decision 6), or None for a run
# whose config could not be read. A run saved before runs recorded overrides has none.
Group = tuple[str, str | None] | None


def _group_of_config(loaded: LoadedConfig) -> tuple[str, str | None]:
    return loaded.config.version, overrides_id(loaded.overrides)


def _group_of_run(run: dict[str, Any]) -> Group:
    version, overrides = run.get("config_version"), run.get("config_overrides") or {}
    if not isinstance(overrides, dict):
        raise ValueError("run.json's config_overrides is not a table")
    return (version, overrides_id(overrides)) if isinstance(version, str) else None


# The name `--json` gives the runs whose config could not be read: no config counts them.
_NO_READABLE_CONFIG = "no readable config"


def _group_name(group: tuple[str, str | None]) -> str:
    version, overrides = group
    return version if overrides is None else f"{version} with {overrides}"


@dataclass(frozen=True, slots=True)
class History:
    """What `toki history` counted (`tally`): the group and runs directory, the runs by
    status, the branches, the findings and their answers, the findings not yet answered with the
    run that last showed each, the other configs' runs, the runs whose config could not be
    read, the runs skipped (each `name: why`), and its warnings. `--json` keeps the older
    names `sessions` and `planted_sessions` for the branches."""

    group: str
    runs_dir: Path
    runs: dict[str, int]  # by status: ok, failed_open, unfinished, not_checked
    branches: int
    planted_branches: int  # branches that showed only planted findings, left out
    findings: int
    planted: int
    answered: int  # findings a person answered
    copies: int  # of them, the ones they called a real copy
    led_to_change: int
    unanswered: tuple[tuple[str, str], ...]  # (finding id, run last shown in)
    others: tuple[tuple[str, int], ...]  # (config name, runs)
    no_config: int  # runs whose config could not be read
    skipped: tuple[str, ...]
    warnings: tuple[str, ...]

    def _other_configs(self) -> list[tuple[str, int]]:
        """`others`, with the runs whose config could not be read under their own name."""
        unread = [(_NO_READABLE_CONFIG, self.no_config)] if self.no_config else []
        return sorted([*self.others, *unread])

    def to_dict(self) -> dict[str, object]:
        """The document `toki history --json` prints."""
        return {
            "status": "ok",
            "config": self.group,
            "runs_dir": str(self.runs_dir),
            "runs": {"total": sum(self.runs.values()), **self.runs},
            "sessions": self.branches,
            "planted_sessions": self.planted_branches,
            "findings_shown": self.findings,
            "planted": self.planted,
            # The keys from before 0.10.0, kept for callers: `read` is answered, `right` copies.
            "read": self.answered,
            "right": self.copies,
            "led_to_change": self.led_to_change,
            "not_yet_read": [{"finding_id": i, "last_shown_in": r} for i, r in self.unanswered],
            "other_configs": [{"config": g, "runs": k} for g, k in self._other_configs()],
            "skipped": list(self.skipped),
            "warnings": list(self.warnings),
        }


def tally(runs: Path, group: tuple[str, str | None]) -> History:
    """What the runs saved in `runs` under `group` show, as counts.

    A branch counts when it has a run that finished `ok` and checked at least one function,
    unless every finding its runs showed was planted. A finding counts once, however many runs
    showed it, with the user's latest answer to each question; one marked `planted` is left
    out, and one counts as leading to a change only when it is marked a real copy too. Runs of other
    groups are named with their number; runs that cannot be read (left by an older toki, or
    damaged) are skipped and counted (D6). The counts hold no code and no finding's text, and
    may be quoted where the runs may not (ADR-0034, decision 9).
    """
    n: Counter[str] = Counter()
    others: Counter[Group] = Counter()
    branches: dict[str, set[str]] = {}  # each branch's findings
    answers: dict[str, dict[str, bool]] = {}
    shown_in: dict[str, str] = {}
    unreadable: list[str] = []
    warnings: list[str] = []
    for run_dir in home.run_dirs(runs):  # oldest first
        try:
            run = home.saved(run_dir / "run.json")
            if not run:  # its group is unknown, so every group's history counts it
                raise ValueError("run.json is missing, cannot be read or is not a JSON object")
            if (run_group := _group_of_run(run)) != group:
                others[run_group] += 1
                continue
            status, branch, shown = _run_facts(run_dir, run)
        except ValueError as e:
            unreadable.append(f"{run_dir.name}: {e}")
            continue
        n[status] += 1
        if status != "ok":
            continue
        try:
            flags = _user_flags(home.saved(run_dir / ANSWERS))
        except ValueError as e:
            warnings.append(
                f"cannot read {run_dir.name}/{ANSWERS} ({e}), so its answers are not counted;"
                " fix it by hand, in the shape `toki check` wrote it"
            )
            flags = {}
        branches.setdefault(branch, set()).update(shown)
        for finding_id in shown:
            answers.setdefault(finding_id, {}).update(flags.get(finding_id, {}))
            shown_in[finding_id] = run_dir.name

    planted = {i for i, a in answers.items() if a.get("planted")}
    real = {i: a for i, a in answers.items() if i not in planted}
    tests = [b for b, ids in branches.items() if ids and ids <= planted]
    right = {i for i, a in real.items() if a.get("right")}
    led = {i for i, a in real.items() if a.get("led_to_change")}
    warnings = [
        f"{i} is marked as leading to an approved change but not as a real copy, so it is not"
        " counted as leading to a change; if it is a real copy, record it with"
        f" `toki answer {i} copy --changed`"
        for i in sorted(led - right)
    ] + warnings
    return History(
        group=_group_name(group),
        runs_dir=runs,
        runs={s: n[s] for s in ("ok", "failed_open", "unfinished", "not_checked")},
        branches=len(branches) - len(tests),
        planted_branches=len(tests),
        findings=len(real),
        planted=len(planted),
        answered=sum("right" in a for a in real.values()),
        copies=len(right),
        led_to_change=len(led & right),
        unanswered=tuple((i, shown_in[i]) for i, a in sorted(real.items()) if "right" not in a),
        others=tuple(sorted((_group_name(g), k) for g, k in others.items() if g is not None)),
        no_config=others[None],
        skipped=tuple(unreadable),
        warnings=tuple(warnings),
    )


def _run_facts(run_dir: Path, run: dict[str, Any]) -> tuple[str, str, list[str]]:
    """A saved run's status, its branch (or its head commit when detached) and the ids of the
    findings it showed.

    An `ok` run that had no function to check is `not_checked` here, and only an `ok` run has
    a branch and findings. The findings come from `findings.json`, which nothing edits, not
    from `answers.json`. `ValueError` when `run.json` or an `ok` run's `findings.json` does
    not hold them.
    """
    status = run.get("status", "unfinished")  # still running, or killed
    if status not in ("ok", "not_checked", "failed_open", "unfinished"):
        raise ValueError("run.json holds a status this toki does not know")
    if status != "ok":
        return status, "", []
    branch = run.get("branch") or run.get("head_commit")
    if not isinstance(branch, str):
        raise ValueError("run.json names no branch or commit")
    document = home.saved(run_dir / "findings.json")
    counts, findings = document.get("counts"), document.get("findings")
    if not (
        isinstance(counts, dict)
        and isinstance(findings, list)
        and all(isinstance(f, dict) and isinstance(f.get("finding_id"), str) for f in findings)
    ):
        raise ValueError("findings.json is missing or is not a findings document")
    if not counts.get("units_checked"):
        return "not_checked", "", []
    return status, branch, [f["finding_id"] for f in _shown(findings)]


def _shown(findings: Sequence[dict[str, Any]]) -> list[dict[str, Any]]:
    """The findings a run prints and saves room to answer: every one (ADR-0044), but in a run
    saved before ADR-0027, every one but the judge's `not_similar` (`is_shown`)."""
    return [f for f in findings if is_shown(f.get("verdict"))]


def _user_flags(answers: dict[str, Any]) -> dict[str, dict[str, bool]]:
    """Each finding's answered flags in a run's `answers.json`: null, or a missing key, is no
    answer. `ValueError` for a file not shaped as `_answers` writes it, or a flag not a boolean."""
    out: dict[str, dict[str, bool]] = {}
    for answer in _answer_entries(answers):
        user = answer["user"]
        flags = {name: user[name] for name in _USER_FLAGS if user.get(name) is not None}
        for name, value in flags.items():
            if not isinstance(value, bool):
                raise ValueError(
                    f"{answer['finding_id']}'s {name} is {json.dumps(value)}, not true, false"
                    " or null"
                )
        out[answer["finding_id"]] = flags
    return out


def _answer_entries(answers: dict[str, Any]) -> list[dict[str, Any]]:
    """The findings' entries of a run's `answers.json`, each naming its finding and holding the
    user's answer: the one reader of the file, for `history` and `answer`. `ValueError` for a
    file not shaped as `_answers` writes it."""
    findings = answers.get("findings")
    if not isinstance(findings, list):
        raise ValueError("no list of findings")
    for n, answer in enumerate(findings, 1):
        user = answer.get("user") if isinstance(answer, dict) else None
        if not isinstance(user, dict) or not isinstance(answer.get("finding_id"), str):
            raise ValueError(f"entry {n} of its findings has no finding_id or no user answer")
    return findings


@dataclass(frozen=True, slots=True)
class AnswerRequest:
    """What `toki answer` was asked to record: the finding (its id, or the start of one that
    no other finding's id starts with), the run (a run folder's name, None for the latest run
    that showed the finding), whose answer (`llm`, the agent's, or `user`, the person's) and
    the fields of it to set; the fields not given keep what they hold."""

    repo: Path
    home: Path | None
    finding: str
    run: str | None
    who: str  # "llm" | "user"
    fields: dict[str, object]


@dataclass(frozen=True, slots=True)
class AnswerOutcome:
    """What `toki answer` recorded: the finding, the run folder whose `answers.json` holds the
    answer, whose answer it is, all of that answer as it now stands, the fields it changed
    with what they held before (an earlier answer to them), and the config `toki history`
    counts that run under (`_group_name`; None when it cannot read the run's config)."""

    finding_id: str
    run_dir: Path
    who: str
    answer: dict[str, object]
    replaced: dict[str, object]
    counted_under: str | None

    @property
    def answers_file(self) -> Path:
        """The file that holds the answer."""
        return self.run_dir / ANSWERS

    def to_dict(self) -> dict[str, object]:
        """The document `toki answer --json` prints."""
        return {
            "status": "ok",
            "finding_id": self.finding_id,
            "run_dir": str(self.run_dir),
            "answers_file": str(self.answers_file),
            "who": self.who,
            "answer": self.answer,
            "replaced": self.replaced,
            "counted_under": self.counted_under,
        }


# The lock `toki answer` holds while it reads and writes a run's answers, under the
# repository's own directory (not in `locks/`, whose files pruning deletes), and how long it
# waits for another answer to finish: each takes well under a second.
ANSWERS_LOCK = "answers.lock"
ANSWER_WAIT_S = 30.0


def answer(request: AnswerRequest) -> AnswerOutcome:
    """Write the answer into the `answers.json` of the latest run that showed the finding (or
    of the run named) and return it. Raises `StepError` when the repository, the run or the
    finding cannot be found, the finding's start names more than one, or another answer has
    held the lock for over `ANSWER_WAIT_S`; `HomeError` when the home is refused."""
    _, own = home.repo_home_for(request.repo, request.home, create=False)
    if not home.is_made(own):  # no run yet: `_answer` says so, and there is nothing to lock
        return _answer(request, own)
    # One answer at a time per repository, so that two calls side by side cannot both read
    # `answers.json` and the later write erase the earlier answer.
    with home.locked(own / ANSWERS_LOCK, ANSWER_WAIT_S):
        return _answer(request, own)


def _answer(request: AnswerRequest, own: Path) -> AnswerOutcome:
    runs = own / "runs"
    dirs = home.run_dirs(runs)
    if request.run is not None:
        name = Path(request.run).name  # the folder's name, or the path `toki check` printed
        dirs = [d for d in dirs if d.name == name]
        if not dirs:
            raise StepError(
                "answer",
                f"this repository has no saved run {name!r} in {runs}; leave out --run to"
                " answer in the latest run that showed the finding",
            )
    # Each finding whose id starts so, and the latest run showing it with that run's answers:
    # only answers `history` can read, so that it counts what is written.
    found: dict[str, tuple[Path, dict[str, Any]]] = {}
    unreadable: list[tuple[Path, ValueError]] = []
    for run_dir in dirs:  # oldest first, so a later run replaces an earlier one
        if ANSWERS not in home.saved_names(run_dir):  # a run that did not finish writes none
            continue
        document = home.saved(run_dir / ANSWERS)
        try:
            ids = _user_flags(document)
        except ValueError as e:
            unreadable.append((run_dir, e))
            continue
        for finding_id in ids:
            if finding_id.startswith(request.finding):
                found[finding_id] = (run_dir, document)
    if request.finding in found:
        found = {request.finding: found[request.finding]}
    if not found and unreadable:
        run_dir, error = unreadable[-1]
        raise StepError(
            "answer",
            f"cannot read {run_dir / ANSWERS} ({error}), so `toki history` does not count its"
            " answers either and a finding that run showed cannot be answered; fix the file by"
            " hand, in the shape `toki check` wrote it, or answer in another run with --run",
        )
    if not found:
        finding = repr(request.finding)
        said = (
            f"no saved run of this repository showed a finding {finding}"
            if request.run is None
            else f"that run showed no finding {finding}"
        )
        raise StepError(
            "answer",
            f"{said}; give the id `toki check` printed"
            " (`toki history --json` lists the findings no person answered, in `not_yet_read`)",
        )
    if len(found) > 1:
        raise StepError(
            "answer",
            f"{request.finding!r} starts the ids of {len(found)} findings"
            f" ({', '.join(sorted(found))}); give more of the id",
        )
    ((finding_id, (run_dir, document)),) = found.items()
    entry = next(e for e in _answer_entries(document) if e["finding_id"] == finding_id)
    before = entry.get(request.who)
    before = before if isinstance(before, dict) else {}
    entry[request.who] = side = {**before, **request.fields}
    home.write_json(run_dir / ANSWERS, document)
    replaced = {k: before[k] for k, v in request.fields.items() if before.get(k) not in (None, v)}
    run = home.saved(run_dir / "run.json")
    try:
        group = _group_of_run(run) if run else None
    except ValueError:
        group = None
    counted_under = None if group is None else _group_name(group)
    return AnswerOutcome(finding_id, run_dir, request.who, side, replaced, counted_under)


@dataclass(frozen=True, slots=True)
class StatusItem:
    """One thing `toki status` looked at (`name`): what it found, and the problem it saw, if
    any, ending with its fix."""

    name: str
    found: str
    problem: str | None = None


@dataclass(frozen=True, slots=True)
class Status:
    """What `toki status` found, in the order it prints it. `bad_setup` says that the config
    or the home is refused, which `cli.py` exits 2 for, as every command does (ADR-0039,
    decision 5)."""

    root: Path
    items: tuple[StatusItem, ...]
    bad_setup: bool

    @property
    def problems(self) -> tuple[StatusItem, ...]:
        return tuple(i for i in self.items if i.problem is not None)

    @property
    def status(self) -> str:
        """`ok` when nothing is wrong, else `problems`."""
        return "problems" if self.problems else "ok"

    def to_dict(self) -> dict[str, object]:
        """The document `toki status --json` prints."""
        return {
            "status": self.status,
            "repository": str(self.root),
            "items": {i.name: {"found": i.found, "problem": i.problem} for i in self.items},
        }


@dataclass(frozen=True, slots=True)
class StatusRequest:
    """What `toki status` was asked to look at: the repository, the main branch (`--main` or
    the one the repository's config saves; None to detect it)
    and `--home` (None for the default). `root` is the top of `repo`'s working tree when the
    caller has found it already, else None to find it here."""

    repo: Path
    main: str | None
    home: Path | None
    root: Path | None = None


def status(request: StatusRequest, loaded: LoadedConfig | ConfigError) -> Status:
    """What a check or sweep in the repository would meet: the repository, its main branch,
    the config and where it came from, the home and its index builds (a store of another
    schema included), the embedding model's weights, a hosted service's host,
    and whether `source_roots` matches the
    code. Writes nothing, and makes no network or model call (ADR-0034, decision 2). Raises
    `StepError` only when there is no repository to look at."""
    root = request.root if request.root is not None else home.repo_root(request.repo)
    config = None if isinstance(loaded, ConfigError) else loaded.config
    head = _looked(lambda: home.commit_of(root, "HEAD"))
    branch = _looked(lambda: home.branch(root))
    items = [_repository_item(root, branch, head)]
    main_item, base = _main_item(root, request.main, head)
    items += [main_item, _config_item(root, loaded)]
    own: Path | None = None
    try:
        own = home.home_for(request.home) / home.repo_key(root)
    except HomeError as e:
        items.append(StatusItem("home", "refused", str(e)))
    else:
        saved = count(len(home.run_dirs(own / "runs")), "saved run")
        made = (
            f"{saved} of toki check"
            if home.is_made(own)
            else "not made yet; the first check makes it"
        )
        if (folder := home.unwritable(own)) is None:
            items.append(StatusItem("home", f"{own}, {made}"))
        else:
            cannot = (
                f"{folder} cannot be written, so a check cannot save its index or runs there;"
                " make it writable, or name another home with --home or TOKI_HOME"
            )
            made = made if home.is_made(own) else "not made yet"
            items.append(StatusItem("home", f"{own}, {made}", cannot))
    if own is not None:
        items.append(_index_item(own / "data", config, base))
    if config is not None:
        items.append(_model_item(config))
        if (service := hosted_service(config)) is not None:
            items.append(StatusItem("embedding_service", _service_text(service)))
        if isinstance(head, str):
            items.append(_source_roots_item(root, config, head))
    bad = isinstance(loaded, ConfigError) or own is None
    return Status(root, tuple(items), bad)


def _looked(look: Callable[[], str]) -> str | StepError:
    """What `look` gives, or the `StepError` it raises."""
    try:
        return look()
    except StepError as e:
        return e


def _repository_item(root: Path, branch: str | StepError, head: str | StepError) -> StatusItem:
    if isinstance(head, StepError):
        return StatusItem(
            "repository",
            f"{root}, no commit yet",
            "a check compares your work with a commit of the main branch; commit some code first",
        )
    on = f"branch {branch}" if isinstance(branch, str) and branch else "a detached HEAD"
    return StatusItem("repository", f"{root}, {on} at {head[:12]}")


def _main_item(
    root: Path, main: str | None, head: str | StepError
) -> tuple[StatusItem, str | None]:
    """The main branch, and the commit `toki check` compares the work with (None when there is
    none)."""
    try:
        ref = home.main_ref(root, main)
        if ref is None:
            return StatusItem("main_branch", "not found", _no_main(main)), None
        name = _branch_name(ref)
        if isinstance(head, StepError):
            return StatusItem("main_branch", name), None
        base = home.merge_base(root, ref)
    except StepError as e:
        return StatusItem("main_branch", "unknown", str(e)), None
    return StatusItem("main_branch", f"{name}; your work is compared with {base[:12]}"), base


def _config_item(root: Path, loaded: LoadedConfig | ConfigError) -> StatusItem:
    if isinstance(loaded, ConfigError):
        problem = f"{loaded.reason}; {FIX_CONFIG}"
        return StatusItem("config", "cannot be read", problem)
    unused = repository_config_unused(root, loaded)
    if loaded.kind == "repository" or loaded.source == str(root / REPOSITORY_CONFIG):
        source = f"from the repository's {REPOSITORY_CONFIG}"
    elif loaded.kind == "shipped":
        source = "shipped with toki"
        if not unused:
            source += (
                f"; this repository has no {REPOSITORY_CONFIG} of its own, which toki setup writes"
            )
    else:
        source = f"from {loaded.source}"
    if unused:
        source += f"; the repository's {REPOSITORY_CONFIG} is not used, as --config names another"
    found = f"{loaded.config.version}, {source}"
    if loaded.overrides:
        found += "; it sets " + ", ".join(
            f"{k} = {json.dumps(v)}" for k, v in loaded.overrides.items()
        )
    # Ignored judge keys (ADR-0035, decision 11): a file's are a problem with a fix, deleting
    # the lines; a shipped config's are only said.
    warning = ignored_keys_warning(loaded)
    if loaded.kind == "shipped":
        return StatusItem("config", f"{found}; {warning}" if warning else found)
    return StatusItem("config", found, warning)


def _index_item(data_dir: Path, config: Config | None, base: str | None) -> StatusItem:
    from toki import pipeline  # imported here: it loads the adapters' modules

    try:
        builds = pipeline.stored_builds(data_dir)
    except TokiError as e:
        return StatusItem("index", f"the store in {data_dir} cannot be used", e.reason)
    if not builds:
        return StatusItem(
            "index", "none made yet; the first check makes one, which takes a few minutes"
        )
    found = "1 index" if len(builds) == 1 else f"{len(builds)} indexes"
    found += f" in {data_dir}"
    if config is None or base is None:
        return StatusItem("index", found)
    try:
        key = pipeline.build_key(config)
    except TokiError as e:
        return StatusItem("index", found, e.reason)
    if pipeline.find_build(builds, base, key) is not None:
        return StatusItem("index", f"{found}; the commit your work is compared with has one")
    return StatusItem(
        "index",
        f"{found}; none yet of {base[:12]} under this config, so the next check makes it,"
        " which takes a few minutes",
    )


def _model_item(config: Config) -> StatusItem:
    from toki import pipeline  # imported here: it loads the adapters' modules

    downloaded, problem = pipeline.embedder_readiness(config)
    found = config.embedding_model
    if downloaded is True:
        found += ", downloaded"
    elif downloaded is False:
        found += ", not downloaded yet; making the first index downloads it"
    elif problem is None:
        found += ", an API: nothing to download"
        if (limit := pipeline.embedder_limit(config)) is not None:
            found += f"; at most {limit[0]:,} tokens a text, from {limit[1]}"
    return StatusItem("embedding_model", found, problem)


def _source_roots_item(root: Path, config: Config, head: str) -> StatusItem:
    roots = config.source_roots
    try:
        files = home.files_at(root, head)
    except StepError as e:
        return StatusItem("source_roots", "unknown", str(e))
    under = _under(files, roots)
    parseable = _parseable(config, under)
    if roots:
        found = f"{', '.join(roots)}: {len(under)} of the {count(len(files), 'file')} at HEAD"
        found += " is under them" if len(under) == 1 else " are under them"
        found += f", {parseable} of them in a language toki reads" if under else ""
    else:
        found = f"none named, so {_MODULE_IS}"
        found += f"; {parseable} of the {count(len(files), 'file')} at HEAD"
        found += " is" if parseable == 1 else " are"
        found += " in a language toki reads"
    problem = _source_problem(config, files, under, parseable, "at HEAD")
    return StatusItem("source_roots", found, problem)


def _branch_name(ref: str) -> str:
    """A branch's name as a person writes it: `main`, or `origin/main`."""
    return ref.removeprefix("refs/heads/").removeprefix("refs/remotes/")


# The directory names `toki setup` looks for, at the repository's top, as its source
# folders (`Config.source_roots`): the ones a file's module is named below.
SOURCE_FOLDERS = ("src", "lib", "app", "apps", "packages", "source")


class SetupAction(NamedTuple):
    """What `toki setup` says of a file for one action: before it writes, the lead of what it
    shows (None: the action writes nothing; `{name}` is the file) and the question that asks
    for the yes, which says what writing does; then the file's line before it writes, once
    written, and when not written."""

    asks: str | None
    question: str | None
    before: str
    done: str
    declined: str


# Each action on a file: `create` it, `add` the toki section, `replace` the one there,
# `rewrite` a file toki owns whole (a skill) with the current one; `unchanged`, `current`
# (a whole file already the current one) and `kept` write nothing. A replacement says that
# the edits made to what it replaces go (ADR-0045, decision 4).
SETUP_ACTIONS = {
    "create": SetupAction(
        "create {name} with",
        "Create {name}?",
        "would be created",
        "created",
        "not created, as you said no",
    ),
    "add": SetupAction(
        "add this section at the end of {name}",
        "Add the toki section to {name}?",
        "would get the toki section",
        "toki section added",
        "left as it was, as you said no",
    ),
    "replace": SetupAction(
        "replace the toki section of {name}, and any edits made to it, with",
        "Replace the toki section of {name}?",
        "would have its toki section replaced with the current one",
        "toki section replaced with the current one",
        "left as it was, as you said no",
    ),
    "rewrite": SetupAction(
        "replace {name}, and any edits made to it, with",
        "Replace {name}?",
        "would be replaced with the current one",
        "replaced with the current one",
        "left as it was, as you said no",
    ),
    "unchanged": SetupAction(None, None, *("already holds the current toki section",) * 3),
    "current": SetupAction(None, None, *("already the current one",) * 3),
    "kept": SetupAction(None, None, *("kept as it is; the checks below read it",) * 3),
}

# Why `toki setup` offers no toki section, or no skills (`SetupPlan.left_out`).
_NO_SECTION = (
    "no toki section written, as you named neither file; `toki setup --instructions"
    " CLAUDE.md` or `toki setup --instructions AGENTS.md` adds one"
)
_SKILL_NOT_FOR_AGENTS = (
    "not offered, as the toki section goes in AGENTS.md, and the skill is for the coding"
    " sessions that read CLAUDE.md"
)
# Why an option given to `toki setup` changes nothing: the repository's config is kept.
_NOT_APPLIED = {
    "--main": f"not saved, as {REPOSITORY_CONFIG} is kept as it is; to change the main"
    " branch, set main under [repository] in it",
    "--config": f"not used, as {REPOSITORY_CONFIG} is kept as it is; to extend another"
    " shipped config, change extends in it",
}


@dataclass(frozen=True, slots=True)
class SetupFile:
    """One file `toki setup` looks after, named from the repository's top: what writing it
    does (a key of `SETUP_ACTIONS`), the whole text it would write, and the part a person
    reads before saying yes (the config, the toki section, or a skill)."""

    name: str
    action: str
    text: str
    shown: str

    @property
    def writes(self) -> bool:
        return SETUP_ACTIONS[self.action].asks is not None


@dataclass(frozen=True, slots=True)
class SetupPlan:
    """What `toki setup` found and would write: the main branch (None when none is found,
    with the problem and its fix), the source folders, the files, and each file it does not
    offer with why (the toki section when no file was named for it, the skills)."""

    root: Path
    main: str | None
    main_problem: str | None
    source_roots: tuple[str, ...]
    files: tuple[SetupFile, ...]
    left_out: tuple[tuple[str, str], ...] = ()
    not_applied: tuple[tuple[str, str], ...] = ()


def instruction_file(root: Path) -> str | None:
    """The one of `CLAUDE.md` and `AGENTS.md` that gets the toki section in the repository at
    its top `root`: the one it has, or of both the one that holds a toki section; None when
    it has neither, or both and both or neither hold one: `cli.py` asks which then, else uses
    `CLAUDE.md` (ADR-0045, decision 4). Two names for one file (a
    symbolic link) count as one, the first of them. Raises `OSError` when one cannot be
    read."""
    present = [n for n in files.INSTRUCTION_FILES if files.repository_file_exists(root, n)]
    if len(present) == 2 and files.same_repository_file(root, *present):
        return present[0]
    if len(present) < 2:
        return present[0] if present else None
    holding = [n for n in present if files.has_instructions(files.repository_text(root, n) or "")]
    return holding[0] if len(holding) == 1 else None


class NoBranchError(TokiError):
    """`toki setup --main` names a branch git knows neither locally nor on origin: a bad
    command line, so it writes nothing."""

    def __init__(self, main: str) -> None:
        super().__init__(
            f"no branch {main!r}, locally or on origin, so it wrote nothing; give --main a"
            " branch that exists, or leave --main out to find the main branch"
        )


def check_main(root: Path, main: str | None) -> bool:
    """Whether the repository at its top `root` keeps its `.toki/config.toml`; raises
    `NoBranchError` when a new config would save `--main`'s `main` and git knows no branch
    of it, so that `toki setup` refuses it before it asks anything. `StepError` when git
    cannot be run."""
    kept = files.repository_file_exists(root, REPOSITORY_CONFIG)
    # A typo a later `setup --main` would not change, as it keeps the config; a repository
    # with no commit yet has no branch at all.
    if (
        main is not None
        and not kept
        and home.main_ref(root, main) is None
        and home.has_commit(root)
    ):
        raise NoBranchError(main)
    return kept


def setup_plan(
    root: Path,
    kept: bool,
    main: str | None,
    saved: str | None,
    extends: str,
    instructions: str | None,
    skills: bool,
    config_given: bool = False,
) -> SetupPlan:
    """What `toki setup` would write in the repository at its top `root`: unless `kept` (as
    `check_main` says, which refuses a `--main` typo first), a `.toki/config.toml` extending
    the shipped config `extends` (named by `--config` when `config_given`), with the source
    folders found at HEAD and `--main`'s branch `main`; the toki section
    of `instructions` (None: none), and with `skills` the skills, when `instructions` is
    `CLAUDE.md` (ADR-0045, decision 4). The main branch is `main`, else the one the
    repository's config `saved`, else the one detected; a kept config takes neither `main` nor
    `extends`, and the plan says so of each given (`not_applied`). Writes
    nothing. Raises `OSError` when an instruction file or a skill cannot be read, `StepError`
    when git cannot be run."""
    branch = main if main is not None and not kept else saved
    ref = home.main_ref(root, branch)
    shipped = files.load_shipped_config(extends)
    roots = _source_folders(root, shipped)
    config_name = str(REPOSITORY_CONFIG)
    if kept:
        planned = [SetupFile(config_name, "kept", "", "")]
    else:
        # Saved only when given: a branch found without --main is found again each time.
        text = files.repository_config_text(extends, roots, main)
        planned = [SetupFile(config_name, "create", text, text)]
    left_out: list[tuple[str, str]] = []
    no_skills: str | None = None
    if instructions is None:
        left_out.append((" or ".join(files.INSTRUCTION_FILES), _NO_SECTION))
        no_skills = "not offered, as no file holds the toki section"
    else:
        planned.append(_instructions_file(root, instructions))
        if instructions != files.INSTRUCTION_FILES[0]:
            no_skills = _SKILL_NOT_FOR_AGENTS
        elif not skills:
            no_skills = "left out, as --no-skill asked"
    if no_skills is None:
        planned += [_skill_file(root, name) for name in files.SKILL_FILES]
    else:
        left_out += [(str(name), no_skills) for name in files.SKILL_FILES]
    return SetupPlan(
        root,
        None if ref is None else _branch_name(ref),
        _no_main(branch) if ref is None else None,
        roots,
        tuple(planned),
        tuple(left_out),
        _not_applied(main, extends if config_given else None) if kept else (),
    )


def _not_applied(main: str | None, extends: str | None) -> tuple[tuple[str, str], ...]:
    """Each of `--main` and `--config` given to `toki setup`, with its value, and why it
    changes nothing when the repository's config is kept."""
    given = (("--main", main), ("--config", extends))
    return tuple((f"{o} {v}", _NOT_APPLIED[o]) for o, v in given if v is not None)


def _source_folders(root: Path, config: Config) -> tuple[str, ...]:
    """The `SOURCE_FOLDERS` at the repository's top that some file at HEAD toki parses and
    `config` keeps is under (the files `toki status` counts); none when there is no commit
    yet."""
    from toki import pipeline  # imported here: it loads the adapters' modules

    try:
        kept = pipeline.source_files(config, home.files_at(root, "HEAD"))
    except StepError:
        return ()
    return tuple(n for n in SOURCE_FOLDERS if any(f.startswith(f"{n}/") for f in kept))


def _instructions_file(root: Path, name: str) -> SetupFile:
    old = files.repository_text(root, name)
    new, replaced = files.with_instructions(old)
    if old is None:
        action = "create"
    elif new == old:
        action = "unchanged"
    else:
        action = "replace" if replaced else "add"
    return SetupFile(name, action, new, instruction_section())


def _skill_file(root: Path, name: Path) -> SetupFile:
    """The skill at `name`, a file toki owns whole: any text there but the shipped one is
    replaced, even one that is not UTF-8."""
    new = files.skill_text(name)
    same = files.repository_file_is(root, name, new)
    action = "create" if same is None else "current" if same else "rewrite"
    return SetupFile(str(name), action, new, new)


def instruction_section() -> str:
    """The toki section, as a person reads it before saying yes to it."""
    return files.instructions_text().strip("\n") + "\n"


@dataclass(frozen=True, slots=True)
class SetupOutcome:
    """What `toki setup` did: its plan, the files it wrote, why it asked no one though not
    told `--yes`, so it wrote nothing (`--json`'s `json`, or `no_terminal`; None when it
    could ask or had `--yes`), and the status checks it ran last."""

    plan: SetupPlan
    written: tuple[str, ...]
    unasked: str | None
    checks: Status

    @property
    def next(self) -> str | None:
        """The step after `toki setup`: write what it did not, as it asked no one; fix the
        config or home the checks refuse, before anything else is worth doing; or commit what
        it wrote, then check work. None when it wrote nothing for another reason."""
        if self.status == "not_written":
            if self.unasked == "json":
                return (
                    "--json asks no one, so nothing was written: add --yes to write the files"
                    " listed, or run `toki setup` on a terminal to be asked"
                )
            return (
                "run `toki setup --yes` to write what is shown below, or run `toki setup` on a"
                " terminal to be asked"
            )
        if self.checks.bad_setup:
            return "fix the problem the checks below name, then run `toki status` to see it is gone"
        if not self.written:
            return None
        them = "it" if len(self.written) == 1 else "them"
        return (
            f"commit {listed(self.written)}, so every clone of the repository has {them}; then"
            " `toki check` checks the work on your branch"
        )

    @property
    def status(self) -> str:
        """`not_written` when files were left unwritten because no one could be asked, else
        `ok`."""
        pending = any(f.writes and f.name not in self.written for f in self.plan.files)
        return "not_written" if self.unasked and pending else "ok"

    def to_dict(self) -> dict[str, object]:
        """The document `toki setup --json` prints."""
        p = self.plan
        return {
            "status": self.status,
            "repository": str(p.root),
            "main_branch": p.main,
            "main_branch_problem": p.main_problem,
            "source_roots": list(p.source_roots),
            "files": [
                {
                    "path": f.name,
                    "action": f.action,
                    "written": f.name in self.written,
                    "text": f.shown if f.writes else None,
                }
                for f in p.files
            ],
            "left_out": [{"path": name, "why": why} for name, why in p.left_out],
            "not_applied": [{"option": given, "why": why} for given, why in p.not_applied],
            "next": self.next,
            "checks": self.checks.to_dict(),
        }
