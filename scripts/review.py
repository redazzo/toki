"""Check a session's work, uncommitted and untracked files included, for duplicated code.

    .venv/bin/python scripts/review.py [REPO] [--main BRANCH] [--config FILE] [--home DIR]
                                       [--wait SECONDS]
    .venv/bin/python scripts/review.py [REPO] --tally [--config FILE] [--home DIR]

Snapshots the work as a dangling commit, indexes the merge base with the main branch (the
local branch, else `origin`'s) unless it is indexed already, checks the snapshot against it,
prints every finding but `not_similar` (ADR-0010), or "not checked" when the base has no unit
to index, and saves the run. Report-only: it changes no ref, index or working file of REPO,
and always exits 0 unless the command line is bad (N6). It calls the `yotadiff` command line
and builds no adapter itself.

Runs quote private code, so they stay outside every repository, in
`~/.local/share/yotadiff/<repo>-<hash>/` unless `--home` says otherwise.

`--tally` checks nothing: it counts REPO's saved runs under the config's version (sessions,
findings shown, and the user's answers to them) and prints the counts.
"""

import argparse
import fcntl
import hashlib
import io
import json
import math
import os
import shutil
import subprocess
import sys
import tempfile
import time
import tomllib
from collections import Counter
from collections.abc import Iterator, Sequence
from contextlib import contextmanager, redirect_stderr, redirect_stdout
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from yotadiff import cli

DEFAULT_CONFIG = Path(__file__).resolve().parents[1] / "config" / "v2.toml"
DEFAULT_HOME = Path.home() / ".local" / "share" / "yotadiff"
# How long one other run may hold the lock: under v2 a run usually takes indexing plus at most its
# 1800 s check budget (checked only between stages, so a stage can run over).
DEFAULT_WAIT_S = 2400.0
_POLL_S = 1.0

# The snapshot is nobody's commit, and must not need the user's identity.
_IDENTITY = {
    f"GIT_{role}_{field}": value
    for role in ("AUTHOR", "COMMITTER")
    for field, value in (("NAME", "yotadiff"), ("EMAIL", "yotadiff@example.invalid"))
}


class ReviewError(Exception):
    """The run cannot go on; `stage` names the step that failed."""

    def __init__(self, stage: str, message: str) -> None:
        super().__init__(message)
        self.stage = stage


def main(argv: Sequence[str] | None = None) -> int:
    """Run the review, or the tally. Always 0: it must never block a session."""
    args = _parser().parse_args(argv)
    try:
        report = _tally(args) if args.tally else _review(args)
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
        # Point stdout at /dev/null, or the interpreter's last flush fails again at exit.
        devnull = os.open(os.devnull, os.O_WRONLY)
        os.dup2(devnull, sys.stdout.fileno())
        os.close(devnull)


def _review(args: argparse.Namespace) -> str:
    """Run the review, save it, and return the report to print."""
    root = Path(_git(args.repo, "rev-parse", "--show-toplevel"))
    home = args.home / _repo_key(root)
    args.home.mkdir(mode=0o700, parents=True, exist_ok=True)
    home.mkdir(mode=0o700, exist_ok=True)
    main_ref = _main_ref(root, args.main)
    base = _git(root, "merge-base", "HEAD", main_ref)
    head = snapshot(root)  # before the lock, so the work checked is the work as it was asked

    now = datetime.now(UTC)
    runs = home / "runs"
    runs.mkdir(mode=0o700, exist_ok=True)
    # Two runs of the same work can start in the same microsecond: mkdtemp keeps them apart.
    run_dir = Path(tempfile.mkdtemp(prefix=f"{now:%Y%m%dT%H%M%S.%f}-{head[:8]}-", dir=runs))
    run: dict[str, object] = {
        "repo": str(root),
        "branch": _git(root, "branch", "--show-current"),
        "main_ref": main_ref,
        "base": base,
        "head_commit": _git(root, "rev-parse", "HEAD"),
        "snapshot": head,
        "config": str(args.config),
        "config_version": _config_version(args.config),
        "started_at": now.isoformat(),
    }
    # The snapshot commit is dangling, so git will prune it: keep what it changed.
    patch = _git_bytes(
        root, "diff", "--no-color", "--no-ext-diff", "--no-textconv", "--no-relative", base, head
    )
    (run_dir / "snapshot.patch").write_bytes(patch)
    _write_json(run_dir / "run.json", run)

    began = time.monotonic()
    failure: ReviewError | None = None
    document: dict[str, Any] | None = {"findings": []}
    warnings: list[str] = []
    try:
        with _locked(home / "lock", args.wait):
            document = _index_and_check(
                root, home / "data", args.config, base, head, run_dir, warnings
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
                "yotadiff review: the base's index may be missing or damaged; rebuild it with"
                " `yotadiff index` without `--if-missing`"
            )
    elif document is None:
        status, lines = (
            "not_checked",
            [
                f"yotadiff review: not checked: no function at the base, {base[:12]}, passes the"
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
    _write_json(run_dir / "run.json", run)
    _write_json(run_dir / "answers.json", _answers(findings))

    lines += [f"yotadiff review: warning: {w}" for w in warnings]
    saved = sorted(p.name for p in run_dir.glob("*.json"))
    lines.append(f"\nRun saved in {run_dir} ({', '.join(saved)})")
    if findings:
        lines.append(_RECORD)
    return "\n".join(lines)


def snapshot(root: Path) -> str:
    """A commit of the working tree on top of HEAD, untracked files included, ignored ones not.

    It is built in a copy of the index and no ref points at it, so the repository's own index,
    working tree and refs stay as they are; only unreferenced objects are added.
    """
    index = _git_path(root, "--git-path", "index")
    with tempfile.TemporaryDirectory(prefix="yotadiff-") as tmp:
        copy = Path(tmp) / "index"
        if index.exists():
            # copy2: git compares a file's time to the index's own to spot a racy edit.
            shutil.copy2(index, copy)
        env = {"GIT_INDEX_FILE": str(copy)}
        _git(root, "-c", "core.hooksPath=/dev/null", "add", "-A", env=env)
        tree = _git(root, "write-tree", env=env)
    return _git(
        root, "commit-tree", "--no-gpg-sign", tree, "-p", "HEAD", "-m", "snapshot", env=_IDENTITY
    )


def _index_and_check(
    root: Path, data: Path, config: Path, base: str, head: str, run_dir: Path, warnings: list[str]
) -> dict[str, Any] | None:
    """The findings document of `yotadiff check`, after `yotadiff index --if-missing` of the
    base, which reuses the base's build when there is one (ADR-0013). None, with no check,
    when the base has no unit to index (exit 3; the pipeline reference says what that skips).

    What a successful step wrote to stderr (old builds not pruned, say) goes to `warnings`.
    """
    common = [str(root), "--data", str(data), "--config", str(config)]
    code, err = _yotadiff("index", *common, "--rev", base, "--if-missing")
    if code == cli.EXIT_NOTHING_TO_INDEX:
        return None
    if code != 0:
        raise ReviewError("index", err or f"exit code {code}")
    if err:
        warnings.append(err)
    out = run_dir / "findings.json"
    code, err = _yotadiff("check", *common, "--base", base, "--head", head, "--out", str(out))
    if code != 0 or not out.exists():
        raise ReviewError("check", err or f"exit code {code}, no findings document")
    document: dict[str, Any] = json.loads(out.read_text(encoding="utf-8"))
    failure = document["failure"]
    if failure is not None:
        raise ReviewError(failure["stage"], f"{failure['error_type']}: {failure['message']}")
    return document


def _yotadiff(*argv: str) -> tuple[int, str]:
    """Run the yotadiff command line in this process: its exit code and stderr."""
    err = io.StringIO()
    try:
        with redirect_stdout(io.StringIO()), redirect_stderr(err):
            code = cli.main(argv)
    except SystemExit as e:  # argparse rejected the arguments passed on
        raise ReviewError(argv[0], err.getvalue().strip() or f"exit code {e.code}") from e
    except Exception as e:  # `index` raises what is not a YotadiffError
        raise ReviewError(argv[0], f"{type(e).__name__}: {e}") from e
    return code, err.getvalue().strip()


@contextmanager
def _locked(path: Path, wait_s: float) -> Iterator[None]:
    """One run at a time per data directory: two first builds of one base would both build,
    and the second would prune the first under the check reading it (ADR-0013).

    Fails open at `lock` (N6) when one run has held the lock for over `wait_s` seconds. The holder
    writes its pid and start time into the file, and a waiter restarts its clock when that changes,
    so a queue of healthy runs, each within `wait_s`, never times out. The system releases the lock
    when the process ends, however it ends.
    """
    with path.open("a+") as f:  # "a+", not "w": a waiter must not erase the holder's mark
        holder, since, waited = None, time.monotonic(), False
        while True:
            try:
                fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except BlockingIOError:
                now, mark = time.monotonic(), os.pread(f.fileno(), 64, 0)
                if mark != holder:
                    holder, since = mark, now
                elif now - since >= wait_s:
                    message = f"one run has held {path} for over {wait_s:g} s"
                    raise ReviewError("lock", message) from None
                if not waited:
                    print("yotadiff review: waiting for another run", file=sys.stderr)
                    waited = True
                time.sleep(min(_POLL_S, max(0.0, since + wait_s - now)))
        f.truncate(0)
        f.write(f"{os.getpid()} {time.time_ns()}")
        f.flush()
        yield


def _config_version(config: Path) -> str | None:
    """The config's `version`, so a run that fails open still says what it ran under."""
    try:
        with config.open("rb") as f:
            version = tomllib.load(f).get("version")
    except (OSError, tomllib.TOMLDecodeError):
        return None
    return version if isinstance(version, str) else None


def _write_json(path: Path, document: object) -> None:
    path.write_text(json.dumps(document, indent=2) + "\n", encoding="utf-8")


def _repo_key(root: Path) -> str:
    """A directory name for the repository, the same from each of its worktrees."""
    common = _git_path(root, "--git-common-dir")
    name = common.parent.name if common.name == ".git" else common.name
    return f"{name}-{hashlib.sha256(os.fsencode(common)).hexdigest()[:8]}"


def _main_ref(root: Path, main: str) -> str:
    """The main branch: the local one, else `origin`'s (a clone that never checked it out),
    else `main` as git reads it (a tag or commit, say)."""
    for ref in (f"refs/heads/{main}", f"refs/remotes/origin/{main}", main):
        try:
            _git(root, "rev-parse", "--verify", "--quiet", f"{ref}^{{commit}}")
        except ReviewError:
            continue
        return ref
    raise ReviewError("git", f"no main branch {main!r}, locally or on origin")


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
    version = _config_version(args.config)
    if version is None:
        raise ReviewError("config", f"no version in {args.config}")
    root = Path(_git(args.repo, "rev-parse", "--show-toplevel"))
    return tally(args.home / _repo_key(root) / "runs", version)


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
    for run_dir in sorted(runs.glob("*/")):  # named by start time, so oldest first
        try:
            run = _saved(run_dir / "run.json")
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
            flags = _user_flags(_saved(run_dir / "answers.json"))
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
        f"yotadiff review tally: config {version}, {runs}",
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
    document = _saved(run_dir / "findings.json")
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


def _saved(path: Path) -> dict[str, Any]:
    """A run's JSON document, or {} when it is missing or is no JSON object."""
    try:
        document = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return document if isinstance(document, dict) else {}


_PROOF = {  # what a proof form shows: its form covers the largest equal run only
    "verbatim": "the largest matched run is a verbatim copy",
    "renamed": "the largest matched run is a copy with identifiers or literals changed",
}


def _findings(findings: Sequence[dict[str, Any]]) -> str:
    if not findings:
        return "yotadiff review: none"
    out = [f"yotadiff review: {len(findings)} finding(s)"]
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
    return f"yotadiff review: failed open at {stage}: {message}"


def _git_path(root: Path, *args: str) -> Path:
    """A path `git rev-parse` prints, made absolute: git may print it relative to `root`.

    Not `--path-format=absolute`: git before 2.31 echoes that option back instead.
    """
    # realpath: in the main checkout git prints `.git` unresolved, in a linked worktree the
    # symlink's target; both must give one path, as `_repo_key` hashes it.
    return (root / _git(root, "rev-parse", *args)).resolve()


def _git(root: Path, *args: str, env: dict[str, str] | None = None) -> str:
    return os.fsdecode(_git_bytes(root, *args, env=env)).strip()


def _git_bytes(root: Path, *args: str, env: dict[str, str] | None = None) -> bytes:
    done = subprocess.run(
        ["git", "-C", str(root), *args],
        capture_output=True,
        check=False,
        env={**_clean_environ(), **(env or {})},
    )
    if done.returncode != 0:
        raise ReviewError("git", done.stderr.decode("utf-8", "replace").strip())
    return done.stdout


def _clean_environ() -> dict[str, str]:
    """The environment less what a git hook exports, which would point git at another repository."""
    hook_vars = {"GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_COMMON_DIR", "GIT_PREFIX"}
    return {k: v for k, v in os.environ.items() if k not in hook_vars}


def _seconds(text: str) -> float:
    """A `--wait` value: a finite number of seconds, zero or more."""
    try:
        value = float(text)
    except ValueError:
        value = math.nan
    if not math.isfinite(value) or value < 0:
        raise argparse.ArgumentTypeError(f"not a number of seconds, zero or more: {text!r}")
    return value


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Check a session's work for duplicated code.")
    parser.add_argument("repo", type=Path, nargs="?", default=Path("."), help="default: here")
    parser.add_argument("--main", default="main", help="the main branch (default: main)")
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG, help="default: v2")
    parser.add_argument("--home", type=Path, default=DEFAULT_HOME, help="where data and runs go")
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
    return parser


if __name__ == "__main__":
    raise SystemExit(main())
