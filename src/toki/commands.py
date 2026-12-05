"""The order of steps of toki's everyday commands (ADR-0021, decision 3).

    toki check [--commits A..B]      (and the global -C, --home, --config, --main, --wait)
    toki history                     (and -C, --home, --config)
    toki answer FINDING ...          (and -C, --home)

`check` snapshots the work, uncommitted and untracked files included, as a dangling commit and
checks it against the merge base with the main branch (`--main`, else the branch
`origin/HEAD` points at, else `main`, else `master`; the local branch before `origin`'s);
with `--commits A..B` it checks commit B against commit A instead. `pipeline.run_check` builds
the base's index when it has none (ADR-0022). It prints every finding but `not_similar`
(ADR-0010), or "not checked" when the base has no unit to index, and saves the run.
Report-only: it changes no ref, index or working file of the repository, and raises nothing
but `HomeError` (a refused home is a bad command line), so `cli.py` exits 0 after a valid
command line (N6; ADR-0021, decisions 2 and 7).

This module holds the order of steps and the history's arithmetic, and returns what each
command found as an object (`CheckOutcome`, `History`) that `cli.py` prints as text or JSON
(ADR-0021, decisions 3 and 5). It calls `pipeline` functions and reads their result objects,
passing on the progress callback `cli.py` gives it; its I/O (git, the run folders) is
`adapters/home.py`. It builds no adapter and opens no network connection itself (ADR-0021,
decisions 3 and 10).

Runs quote private code, so they stay outside every repository, in
`<home>/<repo>-<hash>/`, where the home is `--home`, else `TOKI_HOME`, else
`$XDG_DATA_HOME/toki`, else `~/.local/share/toki` (ADR-0021, decision 2).

`history` checks nothing: it counts the repository's saved runs under the config `cli.py`
built (sessions, findings shown, and the user's answers to them), names the other configs
runs were saved under, and prints the counts. A config is its version and the overrides a
repository's `.toki/config.toml` sets on top of it (ADR-0021, decision 8): each run records
them in `run.json` and the findings document, and `history` groups runs by both.

`answer` checks nothing either: it writes one answer to a finding, the invoking agent's
(`llm`) or the person's (`user`), into the `answers.json` of the latest run that showed the
finding, or of the run named, so that `history` counts it (D8).
"""

import shlex
import time
from collections import Counter
from collections.abc import Callable, Sequence
from dataclasses import dataclass, replace
from datetime import UTC, datetime
from pathlib import Path
from typing import TYPE_CHECKING, Any

from toki.adapters import home
from toki.adapters.files import REPOSITORY_CONFIG, LoadedConfig
from toki.adapters.home import HomeError, StepError
from toki.model import Config, ConfigError, overrides_id, reason_of, under_root

if TYPE_CHECKING:
    from toki.pipeline import CheckResult, Progress


@dataclass(frozen=True, slots=True)
class CheckRequest:
    """What `toki check` was asked to do. `commits` is (A, B) for `--commits A..B`, None for
    the uncommitted work against the main branch; `main` is `--main`, None to detect it;
    `config_name` is the `--config` value, None when none was given."""

    repo: Path
    main: str | None
    commits: tuple[str, str] | None
    config_name: str | None
    home: Path | None
    wait_s: float


@dataclass(frozen=True, slots=True)
class CheckOutcome:
    """What `toki check` found: the findings it shows (the findings document's, but
    `not_similar`), the step it failed at and why, the command that rebuilds a damaged base
    index, its warnings, where the run was saved (None when it failed before a run folder was
    made) with the files saved there, and whether the base had nothing to index. Its `status`
    follows from those."""

    base: str | None = None
    head: str | None = None
    findings: tuple[dict[str, Any], ...] = ()
    failure: tuple[str, str] | None = None  # (step, message)
    rebuild: str | None = None  # the command line, quoted for a shell
    warnings: tuple[str, ...] = ()
    run_dir: Path | None = None
    saved: tuple[str, ...] = ()
    nothing_to_index: bool = False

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
            "head": self.head,
            "findings": list(self.findings),
            "failure": None
            if self.failure is None
            else {"stage": self.failure[0], "message": self.failure[1]},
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
    built, or why it could not, which fails the check open; `waiting` is called when the
    check first waits for another run's lock; `progress` and `show_bars` go to
    `pipeline.run_check`. Raises only `HomeError`, a bad command line: anything else must
    never block a session."""
    try:
        return _check(request, config, waiting, progress, show_bars)
    except HomeError:
        raise
    except StepError as e:
        return CheckOutcome(failure=(e.stage, str(e)))
    except Exception as e:  # fail open (N6)
        return CheckOutcome(failure=("check", reason_of(e)))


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
            looked = (
                f"no main branch {request.main!r}, locally or on origin"
                if request.main is not None
                else "no main branch found: origin/HEAD names none, and there is no main or"
                " master branch, locally or on origin"
            )
            raise StepError("git", f"{looked}; name this repository's main branch with --main")
        base = home.merge_base(root, main_ref)
        # First, so the work checked is the work as it was asked.
        head = snapshot = home.snapshot(root)
    else:
        base, head = (home.commit_of(root, rev) for rev in request.commits)

    now = datetime.now(UTC)
    run_dir = home.new_run_dir(own, now, head)
    run: dict[str, object] = {
        "repo": str(root),
        "branch": home.branch(root),
        "main_ref": main_ref,
        "base": base,
        "head": head,
        "head_commit": home.commit_of(root, "HEAD"),
        "snapshot": snapshot,
        **_config_record(request.config_name, loaded),
        "toki": home.toki_build(),
        "started_at": now.isoformat(),
    }
    home.save_patch(run_dir, root, base, head)
    home.write_json(run_dir / "run.json", run)

    began = time.monotonic()
    warnings: list[str] = []
    result: CheckResult | None = None
    document: dict[str, Any] = {}
    failure: StepError | None = None
    try:
        if isinstance(loaded, ConfigError):
            raise StepError("config", str(loaded))
        config = loaded.config
        warnings += _no_source_root(config, lambda: home.files_at(root, head))
        from toki import pipeline  # imported here: it loads the adapters' heavy modules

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
            failure = StepError(f.stage, f.message)
    except StepError as e:
        failure = e
    except Exception as e:
        failure = StepError("check", reason_of(e))
    findings = _shown(document["findings"]) if result is not None and failure is None else []
    rebuild = None
    if failure is not None and failure.stage == "load_index":  # a reused build's files gone
        rebuild = shlex.join(
            [
                "toki",
                "index",
                "-C",
                str(root),
                "--rev",
                base,
                "--rebuild",
                *(["--config", request.config_name] if request.config_name is not None else []),
                *(["--home", str(request.home)] if request.home is not None else []),
            ]
        )
    outcome = CheckOutcome(
        base,
        head,
        tuple(findings),
        None if failure is None else (failure.stage, str(failure)),
        rebuild,
        tuple(warnings),
        run_dir,
        nothing_to_index=failure is None and result is not None and result.nothing_to_index,
    )

    run["seconds"] = round(time.monotonic() - began, 1)
    run["status"] = outcome.status
    run["failure"] = None if failure is None else {"stage": failure.stage, "message": str(failure)}
    run["warnings"] = warnings
    home.write_json(run_dir / "run.json", run)
    home.write_json(run_dir / ANSWERS, _answers(findings))

    return replace(outcome, saved=tuple(home.saved_names(run_dir)))


def not_pruned(error: str) -> str:
    """What to say when a new index was made but the old ones could not be deleted."""
    return (
        f"indexed, but old indexes were not deleted ({error}); they only take disk space, and"
        " the next new index tries again"
    )


def _config_record(name: str | None, loaded: LoadedConfig | ConfigError) -> dict[str, object]:
    """What `run.json` says of the config: where it came from, its version and its overrides
    (ADR-0021, decision 8); for one that could not be read, only the `--config` value."""
    if isinstance(loaded, ConfigError):
        return {"config": name, "config_version": None, "config_overrides": None}
    return {
        "config": loaded.source,
        "config_version": loaded.config.version,
        "config_overrides": dict(loaded.overrides),
    }


def _no_source_root(config: Config, files: Callable[[], Sequence[str]]) -> list[str]:
    """A warning, when no file of the snapshot (`files()`) is under a directory the config
    names in `source_roots`, at any depth: the repository is laid out otherwise than the config
    says. Nothing for a config that names no root, and `files` is not called then."""
    roots = config.source_roots
    if not roots or any(under_root(file, roots) is not None for file in files()):
        return []
    return [
        f"no file is under a source_roots directory ({', '.join(roots)}), so a file's module,"
        " unless a module map names it, is its whole top-level directory; name this"
        f" repository's source directories in source_roots, in its {REPOSITORY_CONFIG}"
        ' (with extends naming the config it builds on, such as extends = "v2")'
    ]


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
RECORD = (
    "Record your decision on each finding with `toki answer <finding> --agent --decision"
    f" {'|'.join(DECISIONS)} --evidence TEXT`, and only what the user said with"
    " `toki answer <finding> right|wrong [--changed|--no-change] [--note TEXT]`."
)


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
# its overrides (None for none; ADR-0021, decision 8), or None for a run whose config could not
# be read. A run saved before runs recorded overrides has none.
Group = tuple[str, str | None] | None


def _group_of_config(loaded: LoadedConfig) -> Group:
    return loaded.config.version, overrides_id(loaded.overrides)


def _group_of_run(run: dict[str, Any]) -> Group:
    version, overrides = run.get("config_version"), run.get("config_overrides") or {}
    if not isinstance(overrides, dict):
        raise ValueError("run.json's config_overrides is not a table")
    return (version, overrides_id(overrides)) if isinstance(version, str) else None


def _group_name(group: Group) -> str:
    if group is None:
        return "no readable config"
    version, overrides = group
    return version if overrides is None else f"{version} with overrides {overrides}"


@dataclass(frozen=True, slots=True)
class History:
    """What `toki history` counted (`tally`): the group and runs directory, the runs by
    status, the sessions, the findings and their answers, the findings not yet read with the
    run that last showed each, the other groups' runs, the runs skipped (each `name: why`),
    and its warnings."""

    group: str
    runs_dir: Path
    runs: dict[str, int]  # by status: ok, failed_open, unfinished, not_checked
    sessions: int
    planted_sessions: int  # sessions that showed only planted findings, left out
    findings: int
    planted: int
    read: int
    right: int
    led_to_change: int
    unread: tuple[tuple[str, str], ...]  # (finding id, run last shown in)
    others: tuple[tuple[str, int], ...]  # (group name, runs)
    skipped: tuple[str, ...]
    warnings: tuple[str, ...]

    def to_dict(self) -> dict[str, object]:
        """The document `toki history --json` prints."""
        return {
            "status": "ok",
            "config": self.group,
            "runs_dir": str(self.runs_dir),
            "runs": {"total": sum(self.runs.values()), **self.runs},
            "sessions": self.sessions,
            "planted_sessions": self.planted_sessions,
            "findings_shown": self.findings,
            "planted": self.planted,
            "read": self.read,
            "right": self.right,
            "led_to_change": self.led_to_change,
            "not_yet_read": [{"finding_id": i, "last_shown_in": r} for i, r in self.unread],
            "other_configs": [{"config": g, "runs": k} for g, k in self.others],
            "skipped": list(self.skipped),
            "warnings": list(self.warnings),
        }


def tally(runs: Path, group: Group) -> History:
    """What the runs saved in `runs` under `group` show, as counts.

    A session is a branch with a run that finished `ok` and checked at least one function,
    unless every finding its runs showed was planted. A finding counts once, however many runs
    showed it, with the user's latest answer to each question; one marked `planted` is left
    out, and one counts as leading to a change only when it is marked right too. Runs of other
    groups are named with their number; runs that cannot be read (left by an older toki, or
    damaged) are skipped and counted (D6). The counts hold no code and no finding's text, and
    may be quoted where the runs may not (ADR-0014).
    """
    n: Counter[str] = Counter()
    others: Counter[Group] = Counter()
    sessions: dict[str, set[str]] = {}  # each session's findings
    answers: dict[str, dict[str, bool]] = {}
    shown_in: dict[str, str] = {}
    unreadable: list[str] = []
    warnings: list[str] = []
    for run_dir in home.run_dirs(runs):  # oldest first
        try:
            run = home.saved(run_dir / "run.json")
            if not run:  # its group is unknown, so every group's history counts it
                raise ValueError("run.json is missing or is not a JSON object")
            if (run_group := _group_of_run(run)) != group:
                others[run_group] += 1
                continue
            status, session, shown = _run_facts(run_dir, run)
        except ValueError as e:
            unreadable.append(f"{run_dir.name}: {e}")
            continue
        n[status] += 1
        if status != "ok":
            continue
        try:
            flags = _user_flags(home.saved(run_dir / ANSWERS))
        except ValueError:
            warnings.append(f"cannot read {run_dir.name}/{ANSWERS}: its answers are not counted")
            flags = {}
        sessions.setdefault(session, set()).update(shown)
        for finding_id in shown:
            answers.setdefault(finding_id, {}).update(flags.get(finding_id, {}))
            shown_in[finding_id] = run_dir.name

    planted = {i for i, a in answers.items() if a.get("planted")}
    real = {i: a for i, a in answers.items() if i not in planted}
    tests = [s for s, ids in sessions.items() if ids and ids <= planted]
    right = {i for i, a in real.items() if a.get("right")}
    led = {i for i, a in real.items() if a.get("led_to_change")}
    warnings = [
        f"{i} is marked as leading to a change but not as right, so it is not counted as one;"
        f" if it is right, record it with `toki answer {i} right --changed`"
        for i in sorted(led - right)
    ] + warnings
    return History(
        group=_group_name(group),
        runs_dir=runs,
        runs={s: n[s] for s in ("ok", "failed_open", "unfinished", "not_checked")},
        sessions=len(sessions) - len(tests),
        planted_sessions=len(tests),
        findings=len(real),
        planted=len(planted),
        read=sum("right" in a for a in real.values()),
        right=len(right),
        led_to_change=len(led & right),
        unread=tuple((i, shown_in[i]) for i, a in sorted(real.items()) if "right" not in a),
        others=tuple(sorted((_group_name(g), k) for g, k in others.items())),
        skipped=tuple(unreadable),
        warnings=tuple(warnings),
    )


def _run_facts(run_dir: Path, run: dict[str, Any]) -> tuple[str, str, list[str]]:
    """A saved run's status, its session and the ids of the findings it showed.

    An `ok` run that had no function to check is `not_checked` here, and only an `ok` run has
    a session and findings. The findings come from `findings.json`, which nothing edits, not
    from `answers.json`. `ValueError` when `run.json` or an `ok` run's `findings.json` does
    not hold them.
    """
    status = run.get("status", "unfinished")  # still running, or killed
    if status not in ("ok", "not_checked", "failed_open", "unfinished"):
        raise ValueError("run.json holds a status this toki does not know")
    if status != "ok":
        return status, "", []
    session = run.get("branch") or run.get("head_commit")
    if not isinstance(session, str):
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
    return status, session, [f["finding_id"] for f in _shown(findings)]


def _shown(findings: Sequence[dict[str, Any]]) -> list[dict[str, Any]]:
    """The findings a run prints and asks about: every one but `not_similar` (ADR-0010)."""
    return [f for f in findings if f.get("verdict") != "not_similar"]


def _user_flags(answers: dict[str, Any]) -> dict[str, dict[str, bool]]:
    """Each finding's answered flags in a run's `answers.json`: null, or a missing key, is no
    answer. `ValueError` for a file not shaped as `_answers` writes it, or a flag not a boolean."""
    out: dict[str, dict[str, bool]] = {}
    for answer in _answer_entries(answers):
        user = answer["user"]
        flags = {name: user[name] for name in _USER_FLAGS if user.get(name) is not None}
        if not all(isinstance(value, bool) for value in flags.values()):
            raise ValueError(f"not true, false or null: {flags}")
        out[answer["finding_id"]] = flags
    return out


def _answer_entries(answers: dict[str, Any]) -> list[dict[str, Any]]:
    """The findings' entries of a run's `answers.json`, each naming its finding and holding the
    user's answer: the one reader of the file, for `history` and `answer`. `ValueError` for a
    file not shaped as `_answers` writes it."""
    findings = answers.get("findings")
    if not isinstance(findings, list):
        raise ValueError("no list of findings")
    for answer in findings:
        user = answer.get("user") if isinstance(answer, dict) else None
        if not isinstance(user, dict) or not isinstance(answer.get("finding_id"), str):
            raise ValueError(f"not a finding's answers: {answer!r}")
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
    answer, whose answer it is, and all of that answer as it now stands."""

    finding_id: str
    run_dir: Path
    who: str
    answer: dict[str, object]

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
        }


def answer(request: AnswerRequest) -> AnswerOutcome:
    """Write the answer into the `answers.json` of the latest run that showed the finding (or
    of the run named) and return it. Raises `StepError` when the repository, the run or the
    finding cannot be found, or the finding's start names more than one; `HomeError` when the
    home is refused."""
    _, own = home.repo_home_for(request.repo, request.home, create=False)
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
        where = "no saved run of this repository" if request.run is None else "that run"
        raise StepError(
            "answer",
            f"{where} showed a finding {request.finding!r}; give the id `toki check` printed"
            " (`toki history` lists the findings not yet read)",
        )
    if len(found) > 1:
        raise StepError(
            "answer",
            f"{request.finding!r} starts the ids of {len(found)} findings"
            f" ({', '.join(sorted(found))}); give more of the id",
        )
    ((finding_id, (run_dir, document)),) = found.items()
    entry = next(e for e in _answer_entries(document) if e["finding_id"] == finding_id)
    side = entry.get(request.who)
    entry[request.who] = side = {**(side if isinstance(side, dict) else {}), **request.fields}
    home.write_json(run_dir / ANSWERS, document)
    return AnswerOutcome(finding_id, run_dir, request.who, side)
