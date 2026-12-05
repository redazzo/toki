"""The I/O of `toki review`: the git calls on the repository checked, the snapshot commit, the
lock, and the files of the home directory and its run folders (ADR-0019).

Runs quote private code, so they stay outside every repository, under `default_home()` unless
the command says otherwise. Nothing here opens a network connection or calls a model (N5).
No port: `toki.review` is the one caller and nothing swaps it, as with `files.py`.
"""

import fcntl
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from datetime import datetime
from importlib import metadata
from pathlib import Path
from typing import Any

from toki.adapters.files import dumps_json

_POLL_S = 1.0

# The snapshot is nobody's commit, and must not need the user's identity.
_IDENTITY = {
    f"GIT_{role}_{field}": value
    for role in ("AUTHOR", "COMMITTER")
    for field, value in (("NAME", "toki"), ("EMAIL", "toki@example.invalid"))
}


class ReviewError(Exception):
    """The run cannot go on; `stage` names the step that failed."""

    def __init__(self, stage: str, message: str) -> None:
        super().__init__(message)
        self.stage = stage


# --- The repository checked: read, and unreferenced objects added, nothing else ---------------


def repo_root(repo: Path) -> Path:
    """The top of the working tree `repo` is in."""
    return Path(_git(repo, "rev-parse", "--show-toplevel"))


def repo_key(root: Path) -> str:
    """A directory name for the repository, the same from each of its worktrees."""
    common = _git_path(root, "--git-common-dir")
    name = common.parent.name if common.name == ".git" else common.name
    return f"{name}-{hashlib.sha256(os.fsencode(common)).hexdigest()[:8]}"


def main_ref(root: Path, main: str) -> str | None:
    """The main branch: the local one, else `origin`'s (a clone that never checked it out),
    else `main` as git reads it (a tag or commit, say). None when git knows none of them."""
    for ref in (f"refs/heads/{main}", f"refs/remotes/origin/{main}", main):
        try:
            _git(root, "rev-parse", "--verify", "--quiet", f"{ref}^{{commit}}")
        except ReviewError:
            continue
        return ref
    return None


def merge_base(root: Path, ref: str) -> str:
    """The merge base of HEAD and `ref`."""
    return _git(root, "merge-base", "HEAD", ref)


def branch(root: Path) -> str:
    """The branch checked out, or "" on a detached HEAD."""
    return _git(root, "branch", "--show-current")


def head_commit(root: Path) -> str:
    return _git(root, "rev-parse", "HEAD")


def snapshot(root: Path) -> str:
    """A commit of the working tree on top of HEAD, untracked files included, ignored ones not.

    It is built in a copy of the index and no ref points at it, so the repository's own index,
    working tree and refs stay as they are; only unreferenced objects are added.
    """
    index = _git_path(root, "--git-path", "index")
    with tempfile.TemporaryDirectory(prefix="toki-") as tmp:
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


def files_at(root: Path, rev: str) -> list[str]:
    """The path of every file in commit `rev`, from the top of the repository."""
    listed = _git_bytes(root, "ls-tree", "-r", "-z", "--name-only", rev)
    return [os.fsdecode(name) for name in listed.split(b"\0") if name]


def _git_path(root: Path, *args: str) -> Path:
    """A path `git rev-parse` prints, made absolute: git may print it relative to `root`.

    Not `--path-format=absolute`: git before 2.31 echoes that option back instead.
    """
    # realpath: in the main checkout git prints `.git` unresolved, in a linked worktree the
    # symlink's target; both must give one path, as `repo_key` hashes it.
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


# --- The home directory and its run folders ----------------------------------------------------


def default_home() -> Path:
    """Where runs go without `--home`: `~/.local/share/toki`. Read when a run needs it, never
    at import, so a command that does not use it starts without a home directory."""
    return Path.home() / ".local" / "share" / "toki"


def toki_build() -> dict[str, str | None]:
    """The toki that runs: its package version, and the commit it was installed from where the
    installer recorded one (a git install's `direct_url.json`), else None. The version alone
    stays the same between releases."""
    dist = metadata.distribution("toki")
    try:
        commit = json.loads(dist.read_text("direct_url.json") or "{}")["vcs_info"]["commit_id"]
    except (ValueError, KeyError, TypeError):
        commit = None
    return {"version": dist.version, "commit": commit if isinstance(commit, str) else None}


def runs_dir(home: Path, root: Path) -> Path:
    """Where the repository's runs are saved under `home`. Creates nothing."""
    return home / repo_key(root) / "runs"


def repo_home(home: Path, root: Path) -> Path:
    """The repository's own directory under `home`, both created if missing, for the user only."""
    own = home / repo_key(root)
    home.mkdir(mode=0o700, parents=True, exist_ok=True)
    own.mkdir(mode=0o700, exist_ok=True)
    return own


def new_run_dir(own: Path, now: datetime, head: str) -> Path:
    """A new folder for a run of snapshot `head` started at `now`, under `own`'s `runs`."""
    runs = own / "runs"
    runs.mkdir(mode=0o700, exist_ok=True)
    # Two runs of the same work can start in the same microsecond: mkdtemp keeps them apart.
    return Path(tempfile.mkdtemp(prefix=f"{now:%Y%m%dT%H%M%S.%f}-{head[:8]}-", dir=runs))


def save_patch(run_dir: Path, root: Path, base: str, head: str) -> None:
    """Keep what the snapshot changed since `base`: the commit is dangling, so git will prune it."""
    patch = _git_bytes(
        root, "diff", "--no-color", "--no-ext-diff", "--no-textconv", "--no-relative", base, head
    )
    (run_dir / "snapshot.patch").write_bytes(patch)


def write_json(path: Path, document: object) -> None:
    path.write_text(dumps_json(document), encoding="utf-8")


def read_document(path: Path) -> dict[str, Any] | None:
    """The findings document `toki check` wrote to `path`, or None when there is no file."""
    if not path.exists():
        return None
    document: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
    return document


def saved(path: Path) -> dict[str, Any]:
    """A run's JSON document, or {} when it is missing or is no JSON object."""
    try:
        document = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return document if isinstance(document, dict) else {}


def saved_names(run_dir: Path) -> list[str]:
    """The names of the JSON files a run folder holds."""
    return sorted(p.name for p in run_dir.glob("*.json"))


def run_dirs(runs: Path) -> list[Path]:
    """The run folders in `runs`: named by start time, so oldest first."""
    return sorted(runs.glob("*/"))


@contextmanager
def locked(path: Path, wait_s: float, waiting: Callable[[], None] | None = None) -> Iterator[None]:
    """One run at a time per data directory: two first builds of one base would both build,
    and the second would prune the first under the check reading it (ADR-0013).

    Fails open at `lock` (N6) when one run has held the lock for over `wait_s` seconds. The holder
    writes its pid and start time into the file, and a waiter restarts its clock when that changes,
    so a queue of healthy runs, each within `wait_s`, never times out. The system releases the lock
    when the process ends, however it ends. `waiting` is called once, when the run first waits.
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
                    if waiting is not None:
                        waiting()
                    waited = True
                time.sleep(min(_POLL_S, max(0.0, since + wait_s - now)))
        f.truncate(0)
        f.write(f"{os.getpid()} {time.time_ns()}")
        f.flush()
        yield


def discard_stdout() -> None:
    """Point stdout at /dev/null: after its reader has gone away, the interpreter's last flush
    would fail again at exit."""
    devnull = os.open(os.devnull, os.O_WRONLY)
    os.dup2(devnull, sys.stdout.fileno())
    os.close(devnull)
