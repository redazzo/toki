"""The order of steps of toki's everyday commands (ADR-0021, decision 3).

    toki check [--commits A..B]      (and the global -C, --home, --config, --main, --wait)
    toki history                     (and -C, --home, --config)

`check` snapshots the work, uncommitted and untracked files included, as a dangling commit and
checks it against the merge base with the main branch (`--main`, else the branch
`origin/HEAD` points at, else `main`, else `master`; the local branch before `origin`'s);
with `--commits A..B` it checks commit B against commit A instead. `pipeline.run_check` builds
the base's index when it has none (ADR-0022). It prints every finding but `not_similar`
(ADR-0010), or "not checked" when the base has no unit to index, and saves the run.
Report-only: it changes no ref, index or working file of the repository, and raises nothing
but `HomeError` (a refused home is a bad command line), so `cli.py` exits 0 after a valid
command line (N6; ADR-0021, decisions 2 and 7).

This module holds the order of steps, the text printed and the history's arithmetic. It calls
`pipeline` functions and reads their result objects; its I/O (git, the run folders) is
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
"""

import shlex
import time
from collections import Counter
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import TYPE_CHECKING, Any

from toki.adapters import home
from toki.adapters.files import REPOSITORY_CONFIG, LoadedConfig
from toki.adapters.home import HomeError, StepError
from toki.model import Config, ConfigError, overrides_id, under_root

if TYPE_CHECKING:
    from toki.pipeline import CheckResult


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


def check(
    request: CheckRequest,
    config: LoadedConfig | ConfigError,
    waiting: Callable[[], None] | None = None,
) -> str:
    """Run the check, save the run, and return the report to print. `config` is the one
    `cli.py` built, or why it could not, which fails the check open; `waiting` is called when
    the check first waits for another run's lock. Raises only `HomeError`, a bad command line:
    anything else must never block a session."""
    try:
        return _check(request, config, waiting)
    except HomeError:
        raise
    except StepError as e:
        return _failure(e.stage, str(e))
    except Exception as e:  # fail open (N6)
        return _failure("check", f"{type(e).__name__}: {e}")


def history(repo: Path, config: LoadedConfig, home_flag: Path | None) -> str:
    """The counts of the repository's saved runs under `config`, the one `cli.py` built.
    Raises `StepError` when the repository or the home cannot be found, `HomeError` when the
    home is refused."""
    _, own = home.repo_home_for(repo, home_flag, create=False)
    return tally(own / "runs", _group_of_config(config))


def _check(
    request: CheckRequest,
    loaded: LoadedConfig | ConfigError,
    waiting: Callable[[], None] | None,
) -> str:
    """Run the check, save it, and return the report to print."""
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
            raise StepError(
                "git",
                f"{looked}: nothing was checked; name this repository's main branch with --main",
            )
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
            root, own / "data", config, base, head, wait_s=request.wait_s, waiting=waiting
        )
        document = result.to_dict(loaded.overrides)
        home.write_json(run_dir / "findings.json", document)
        if result.built is not None and result.built.prune_error is not None:
            warnings.append(f"indexed, but old builds were not pruned: {result.built.prune_error}")
        if result.failure is not None:
            f = result.failure
            failure = StepError(f.stage, f"{f.error_type}: {f.message}")
    except StepError as e:
        failure = e
    except Exception as e:
        failure = StepError("check", f"{type(e).__name__}: {e}")
    findings = _shown(document["findings"]) if result is not None and failure is None else []
    if failure is not None:
        status, lines = "failed_open", [_failure(failure.stage, str(failure))]
        if failure.stage == "load_index":  # a reused build whose files are gone
            index = [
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
            lines.append(
                "toki check: the base's index may be missing or damaged; rebuild it with "
                + shlex.join(index)
            )
    elif result is not None and result.nothing_to_index:
        status, lines = (
            "not_checked",
            [
                f"toki check: not checked: no function at the base, {base[:12]}, passes the"
                " noise filter, so there is no index, and the new code was not checked, not even"
                " against itself"
            ],
        )
    else:
        status, lines = "ok", [_findings(findings)]

    run["seconds"] = round(time.monotonic() - began, 1)
    run["status"] = status
    run["failure"] = None if failure is None else {"stage": failure.stage, "message": str(failure)}
    run["warnings"] = warnings
    home.write_json(run_dir / "run.json", run)
    home.write_json(run_dir / "answers.json", _answers(findings))

    lines += [f"toki check: warning: {w}" for w in warnings]
    saved = home.saved_names(run_dir)
    lines.append(f"\nRun saved in {run_dir} ({', '.join(saved)})")
    if findings:
        lines.append(_RECORD)
    return "\n".join(lines)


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
_RECORD = (
    "Record each finding's answers in answers.json. Under `user`, write only what the user"
    " said, as true or false: "
    + "; ".join(f"`{name}` ({meaning})" for name, meaning in _USER_FLAGS.items())
    + "."
)


def _answers(findings: Sequence[dict[str, Any]]) -> dict[str, object]:
    """Room for the invoking LLM's and the user's answer to each finding."""
    return {
        "findings": [
            {
                "finding_id": f["finding_id"],
                "llm": {"decision": None, "evidence": None},
                "user": {"decision": None, "note": None, **dict.fromkeys(_USER_FLAGS)},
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


def tally(runs: Path, group: Group) -> str:
    """What the runs saved in `runs` under `group` show, as counts.

    A session is a branch with a run that finished `ok` and checked at least one function,
    unless every finding its runs showed was planted. A finding counts once, however many runs
    showed it, with the user's latest answer to each question; one marked `planted` is left
    out, and one counts as leading to a change only when it is marked right too. Runs of other
    groups are named with their number; runs that cannot be read (left by an older toki, or
    damaged) are skipped and counted in one line (D6). The report holds no code and no
    finding's text, and its counts may be quoted where the runs may not (ADR-0014).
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
            flags = _user_flags(home.saved(run_dir / "answers.json"))
        except ValueError:
            warnings.append(f"cannot read {run_dir.name}/answers.json: its answers are not counted")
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
    lines = [
        f"toki history: config {_group_name(group)}, {runs}",
        f"  runs: {sum(n.values())} ({n['failed_open']} failed open, {n['unfinished']} unfinished,"
        f" {n['not_checked']} with no function to check)",
        f"  sessions: {len(sessions) - len(tests)} (branches with a run that checked a function;"
        f" {len(tests)} more showed only planted findings, left out)",
        f"  findings shown: {len(real)} ({len(planted)} more planted, left out)",
        f"  read by a person: {sum('right' in a for a in real.values())}, right: {len(right)}",
        f"  led to an approved change: {len(led & right)}",
    ]
    lines += [
        f"  not yet read: {i}, last shown in {shown_in[i]}"
        for i, a in sorted(real.items())
        if "right" not in a
    ]
    if others:
        named = ", ".join(
            f"{_group_name(g)} ({_runs(k)})"
            for g, k in sorted(others.items(), key=lambda item: _group_name(item[0]))
        )
        lines.append(f"  other configs: {named}; run with --config to count one")
    if unreadable:
        lines.append(
            f"  skipped: {_runs(len(unreadable))} that cannot be read (left by an older toki,"
            f" or damaged), first {unreadable[0]}"
        )
    lines += [
        f"  warning: {i} is marked as leading to a change but not as right: not counted as one"
        for i in sorted(led - right)
    ]
    lines += [f"  warning: {w}" for w in warnings]
    return "\n".join(lines)


def _runs(k: int) -> str:
    return f"{k} run" if k == 1 else f"{k} runs"


def _run_facts(run_dir: Path, run: dict[str, Any]) -> tuple[str, str, list[str]]:
    """A saved run's status, its session and the ids of the findings it showed.

    An `ok` run that had no function to check is `not_checked` here, and only an `ok` run has
    a session and findings. The findings come from `findings.json`, which nothing edits, not
    from `answers.json`. `ValueError` when `run.json` or an `ok` run's `findings.json` does
    not hold them.
    """
    status = run.get("status", "unfinished")  # still running, or killed
    if status not in ("ok", "not_checked", "failed_open", "unfinished"):
        raise ValueError("run.json holds no status this script writes")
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
    findings = answers.get("findings")
    if not isinstance(findings, list):
        raise ValueError("no list of findings")
    out: dict[str, dict[str, bool]] = {}
    for answer in findings:
        user = answer.get("user") if isinstance(answer, dict) else None
        if not isinstance(user, dict) or not isinstance(answer.get("finding_id"), str):
            raise ValueError(f"not a finding's answers: {answer!r}")
        flags = {name: user[name] for name in _USER_FLAGS if user.get(name) is not None}
        if not all(isinstance(value, bool) for value in flags.values()):
            raise ValueError(f"not true, false or null: {flags}")
        out[answer["finding_id"]] = flags
    return out


_PROOF = {  # what a proof form shows: its form covers the largest equal run only
    "verbatim": "the largest matched run is a verbatim copy",
    "renamed": "the largest matched run is a copy with identifiers or literals changed",
}


def _findings(findings: Sequence[dict[str, Any]]) -> str:
    if not findings:
        return "toki check: none"
    out = [f"toki check: {len(findings)} finding(s)"]
    for f in findings:
        out.append(f"\n{f['finding_id']}  {f['verdict']} (confidence {f['confidence']})")
        out.append(f"  new:   {_where(f['new_unit'])}")
        out.append(f"  match: {_where(f['match_unit'])}")
        for r in f["matched_ranges"]:
            out.append(f"  lines: new {_lines(r['new'])} = match {_lines(r['match'])}")
        if f.get("proof"):  # ADR-0017: equal statement-run hashes, verbatim or renamed
            form = f["proof"]["form"]
            out.append(f"  proof: {_PROOF.get(form, f'{form} copy')}")
        if f["proposed_change"]:
            out.append(f"  proposed: {f['proposed_change']}")
        out.append(f"  reasoning: {f['reasoning']}")
    return "\n".join(out)


def _where(unit: dict[str, Any]) -> str:
    return f"{unit['file']}:{_lines(unit['lines'])} {unit['symbol']}"


def _lines(lines: Sequence[int]) -> str:
    return f"{lines[0]}-{lines[1]}"


def _failure(stage: str, message: str) -> str:
    return f"toki check: failed open at {stage}: {message}"
