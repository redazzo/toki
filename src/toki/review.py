"""`toki review`: check a session's work, uncommitted and untracked files included, for
duplicated code.

    toki review [REPO] [--main BRANCH] [--config CONFIG] [--home DIR] [--wait SECONDS]
    toki review [REPO] --tally [--config CONFIG] [--home DIR]

Snapshots the work as a dangling commit, indexes the merge base with the main branch (the
local branch, else `origin`'s) unless it is indexed already, checks the snapshot against it,
prints every finding but `not_similar` (ADR-0010), or "not checked" when the base has no unit
to index, and saves the run. Report-only: it changes no ref, index or working file of REPO,
and always exits 0 unless the command line is bad (N6).

This module holds the order of steps, the text printed and the tally's arithmetic. Its I/O
(git, the lock, the run folders) is `adapters/review_home.py`, and it runs `toki index` and
`toki check` through the callable `cli.py` hands it, so it builds no adapter and opens no
network connection itself (ADR-0019).

Runs quote private code, so they stay outside every repository, in
`~/.local/share/toki/<repo>-<hash>/` unless `--home` says otherwise.

`--tally` checks nothing: it counts REPO's saved runs under the config's version (sessions,
findings shown, and the user's answers to them) and prints the counts.
"""

import argparse
import io
import math
import sys
import time
from collections import Counter
from collections.abc import Callable, Sequence
from contextlib import redirect_stderr, redirect_stdout
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from toki.adapters import review_home
from toki.adapters.files import (
    config_version_named,
    is_config_name,
    load_config_named,
)
from toki.adapters.review_home import ReviewError
from toki.model import ConfigError, under_root

# The shipped config a review runs under without `--config`.
DEFAULT_CONFIG = "v2"
# How long one other run may hold the lock: under v2 a run usually takes indexing plus at most its
# 1800 s check budget (checked only between stages, so a stage can run over).
DEFAULT_WAIT_S = 2400.0

# The `toki` command line, as `cli.main`: its arguments in, its exit code out.
Toki = Callable[[Sequence[str]], int]


def run(args: argparse.Namespace, toki: Toki, nothing_to_index: int) -> int:
    """Run the review, or the tally, for arguments `add_arguments` declared. `toki` runs
    `index` and `check`; `nothing_to_index` is the exit code of an `index` that found no unit.
    Always 0: it must never block a session."""
    try:
        report = _tally(args) if args.tally else _review(args, toki, nothing_to_index)
    except ReviewError as e:
        report = _failure(e.stage, str(e))
    except Exception as e:  # fail open (N6)
        report = _failure("review", f"{type(e).__name__}: {e}")
    _say(report)
    return 0


def _say(report: str) -> None:
    """Print the report; a reader that has gone away (`| head`, a closed pipe) is no failure."""
    try:
        print(report, flush=True)
    except OSError:
        review_home.discard_stdout()


def _review(args: argparse.Namespace, toki: Toki, nothing_to_index: int) -> str:
    """Run the review, save it, and return the report to print."""
    root = review_home.repo_root(args.repo)
    home = review_home.repo_home(_home(args), root)
    main_ref = review_home.main_ref(root, args.main)
    if main_ref is None:
        raise ReviewError(
            "git",
            f"no main branch {args.main!r}, locally or on origin: nothing was checked;"
            " name this repository's main branch with --main",
        )
    base = review_home.merge_base(root, main_ref)
    # Before the lock, so the work checked is the work as it was asked.
    head = review_home.snapshot(root)

    now = datetime.now(UTC)
    run_dir = review_home.new_run_dir(home, now, head)
    run: dict[str, object] = {
        "repo": str(root),
        "branch": review_home.branch(root),
        "main_ref": main_ref,
        "base": base,
        "head_commit": review_home.head_commit(root),
        "snapshot": head,
        "config": args.config,
        "config_version": _version_or_none(args.config),
        "toki": review_home.toki_build(),
        "started_at": now.isoformat(),
    }
    review_home.save_patch(run_dir, root, base, head)
    review_home.write_json(run_dir / "run.json", run)

    began = time.monotonic()
    failure: ReviewError | None = None
    document: dict[str, Any] | None = {"findings": []}
    warnings: list[str] = []
    try:
        warnings += _no_source_root(args.config, review_home.files_at(root, head))
        with review_home.locked(home / "lock", args.wait, _waiting):
            document = _index_and_check(
                root,
                home / "data",
                args.config,
                base,
                head,
                run_dir,
                warnings,
                toki,
                nothing_to_index,
            )
    except ReviewError as e:
        failure = e
    except Exception as e:
        failure = ReviewError("review", f"{type(e).__name__}: {e}")
    findings = [] if document is None else _shown(document["findings"])
    if failure is not None:
        status, lines = "failed_open", [_failure(failure.stage, str(failure))]
        if failure.stage == "load_index":  # a reused build whose files are gone (ADR-0013 (d))
            lines.append(
                "toki review: the base's index may be missing or damaged; rebuild it with"
                " `toki index` without `--if-missing`"
            )
    elif document is None:
        status, lines = (
            "not_checked",
            [
                f"toki review: not checked: no function at the base, {base[:12]}, passes the"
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
    review_home.write_json(run_dir / "run.json", run)
    review_home.write_json(run_dir / "answers.json", _answers(findings))

    lines += [f"toki review: warning: {w}" for w in warnings]
    saved = review_home.saved_names(run_dir)
    lines.append(f"\nRun saved in {run_dir} ({', '.join(saved)})")
    if findings:
        lines.append(_RECORD)
    return "\n".join(lines)


def _no_source_root(config_name: str, files: Sequence[str]) -> list[str]:
    """A warning, when no file of the snapshot is under a directory the config names in
    `source_roots`, at any depth: the repository is laid out otherwise than the config says.
    Nothing for a config that names no root, or cannot be read: `index` fails open on that."""
    try:
        roots = load_config_named(config_name).source_roots
    except ConfigError:
        return []
    if not roots or any(under_root(file, roots) is not None for file in files):
        return []
    return [
        f"no file is under a source_roots directory ({', '.join(roots)}), so a file's module,"
        " unless a module map names it, is its whole top-level directory; name this"
        " repository's source directories in source_roots, in a config of your own (--config)"
    ]


def _version_or_none(config_name: str) -> str | None:
    """The config's version for the run record; None when it cannot be read, since `index`
    then fails open and says why."""
    try:
        return config_version_named(config_name)
    except ConfigError:
        return None


def _home(args: argparse.Namespace) -> Path:
    """`--home`, or the default, read only now (never at import)."""
    return args.home or review_home.default_home()


def _waiting() -> None:
    print("toki review: waiting for another run", file=sys.stderr)


def _index_and_check(
    root: Path,
    data: Path,
    config: str,
    base: str,
    head: str,
    run_dir: Path,
    warnings: list[str],
    toki: Toki,
    nothing_to_index: int,
) -> dict[str, Any] | None:
    """The findings document of `toki check`, after `toki index --if-missing` of the
    base, which reuses the base's build when there is one (ADR-0013). None, with no check,
    when the base has no unit to index (exit `nothing_to_index`; the pipeline reference says
    what that skips).

    What a successful step wrote to stderr (old builds not pruned, say) goes to `warnings`.
    """
    common = [str(root), "--data", str(data), "--config", config]
    code, err = _toki(toki, "index", *common, "--rev", base, "--if-missing")
    if code == nothing_to_index:
        return None
    if code != 0:
        raise ReviewError("index", err or f"exit code {code}")
    if err:
        warnings.append(err)
    out = run_dir / "findings.json"
    code, err = _toki(toki, "check", *common, "--base", base, "--head", head, "--out", str(out))
    document = None if code != 0 else review_home.read_document(out)
    if document is None:
        raise ReviewError("check", err or f"exit code {code}, no findings document")
    failure = document["failure"]
    if failure is not None:
        raise ReviewError(failure["stage"], f"{failure['error_type']}: {failure['message']}")
    return document


def _toki(toki: Toki, *argv: str) -> tuple[int, str]:
    """Run the toki command line in this process: its exit code and stderr."""
    err = io.StringIO()
    try:
        with redirect_stdout(io.StringIO()), redirect_stderr(err):
            code = toki(argv)
    except SystemExit as e:  # argparse rejected the arguments passed on
        raise ReviewError(argv[0], err.getvalue().strip() or f"exit code {e.code}") from e
    except Exception as e:  # `index` raises what is not a TokiError
        raise ReviewError(argv[0], f"{type(e).__name__}: {e}") from e
    return code, err.getvalue().strip()


# The user's answers `--tally` counts, each true, false or null (not answered).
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


def _tally(args: argparse.Namespace) -> str:
    """The tally of the repository's saved runs under the config's version."""
    try:
        version = config_version_named(args.config)
    except ConfigError as e:
        raise ReviewError("config", str(e)) from e
    root = review_home.repo_root(args.repo)
    return tally(review_home.runs_dir(_home(args), root), version)


def tally(runs: Path, version: str) -> str:
    """What the runs saved in `runs` under config `version` show, as counts.

    A session is a branch with a run that finished `ok` and checked at least one function,
    unless every finding its runs showed was planted. A finding counts once, however many runs
    showed it, with the user's latest answer to each question; one marked `planted` is left
    out, and one counts as leading to a change only when it is marked right too. The report
    holds no code and no finding's text, and its counts may be quoted where the runs may not
    (ADR-0014).
    """
    n: Counter[str] = Counter()
    sessions: dict[str, set[str]] = {}  # each session's findings
    answers: dict[str, dict[str, bool]] = {}
    shown_in: dict[str, str] = {}
    warnings: list[str] = []
    for run_dir in review_home.run_dirs(runs):  # oldest first
        try:
            run = review_home.saved(run_dir / "run.json")
            if not run:  # its version is unknown, so every version's tally names it
                raise ValueError("run.json is missing or is not a JSON object")
            if run.get("config_version") != version:
                continue
            status, session, shown = _run_facts(run_dir, run)
        except ValueError as e:
            n["unreadable"] += 1
            warnings.append(f"cannot read {run_dir.name}: {e}: the run is not counted")
            continue
        n[status] += 1
        if status != "ok":
            continue
        try:
            flags = _user_flags(review_home.saved(run_dir / "answers.json"))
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
        f"toki review tally: config {version}, {runs}",
        f"  runs: {sum(n.values())} ({n['failed_open']} failed open, {n['unfinished']} unfinished,"
        f" {n['not_checked']} with no function to check, {n['unreadable']} unreadable)",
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
    lines += [
        f"  warning: {i} is marked as leading to a change but not as right: not counted as one"
        for i in sorted(led - right)
    ]
    lines += [f"  warning: {w}" for w in warnings]
    return "\n".join(lines)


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
    document = review_home.saved(run_dir / "findings.json")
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
        return "toki review: none"
    out = [f"toki review: {len(findings)} finding(s)"]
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
    return f"toki review: failed open at {stage}: {message}"


def _seconds(text: str) -> float:
    """A `--wait` value: a finite number of seconds, zero or more."""
    try:
        value = float(text)
    except ValueError:
        value = math.nan
    if not math.isfinite(value) or value < 0:
        raise argparse.ArgumentTypeError(f"not a number of seconds, zero or more: {text!r}")
    return value


def _config(text: str) -> str:
    """A `--config` value as it is passed on and saved: a path in its shortest spelling, unless
    that would turn a file (`./v2`) into a shipped config's name."""
    short = str(Path(text))
    return text if short != text and is_config_name(short) else short


def add_arguments(parser: argparse.ArgumentParser) -> None:
    """Declare the review's arguments on `parser`, the `review` subcommand's."""
    parser.add_argument("repo", type=Path, nargs="?", default=Path("."), help="default: here")
    parser.add_argument("--main", default="main", help="the main branch (default: main)")
    parser.add_argument(
        "--config",
        type=_config,
        default=DEFAULT_CONFIG,
        help=f"a shipped config's name, or a TOML file's path (default: {DEFAULT_CONFIG})",
    )
    parser.add_argument(
        "--home",
        type=Path,
        default=None,
        help="where data and runs go (default: ~/.local/share/toki)",
    )
    parser.add_argument(
        "--wait",
        type=_seconds,
        default=DEFAULT_WAIT_S,
        help=f"seconds to wait for another run on this repository (default: {DEFAULT_WAIT_S:g})",
    )
    parser.add_argument(
        "--tally",
        action="store_true",
        help="check nothing: count the saved runs under --config's version and their answers",
    )
