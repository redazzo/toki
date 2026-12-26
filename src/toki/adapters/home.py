"""Each repository's home under toki's own, and the I/O on it: the git calls on the repository
checked, the snapshot commit, the lock, and the run folders (ADR-0033, decision 3).

The home is `--home`, else `TOKI_HOME`, else `$XDG_DATA_HOME/toki`, else `~/.local/share/toki`
(`home_for`), and a repository's own directory under it is named by `repo_key`. Runs and builds
quote private code, so a home inside toki's own checkout is refused, and each repository's
directory holds a `.gitignore` that ignores it whole, so a home inside a repository is never
added to it (`repo_home`; ADR-0043). The lock (`locked`) is held
shared by commands that use a build, side by side, and exclusive to make one; pruning asks
`try_locked` first (ADR-0040, decisions 10 and 11). Nothing here opens a network connection or
calls a model (N5). No port: only `toki.commands`, `toki.cli`, `toki.pipeline` (the lock) and
`experiments/` call it, and nothing swaps it, as with `files.py`.
"""

import argparse
import fcntl
import hashlib
import json
import math
import os
import shutil
import sys
import tempfile
import time
from collections.abc import Callable, Iterator, Sequence
from contextlib import contextmanager
from datetime import datetime
from importlib import metadata
from pathlib import Path
from typing import IO, Any

from toki.adapters import files
from toki.adapters.git_repo import no_commit, run_git
from toki.model import WAIT, BuildKey, TokiError

_POLL_S = 1.0
# How long one other holder may keep the lock from a run: the longest holder is a first build
# of a base, which takes minutes; a run's own check budget (1800 s under v2) is not waited on,
# since checks hold the lock shared, side by side.
DEFAULT_WAIT_S = 2400.0


def seconds(text: str) -> float:
    """A `--wait` value: a finite number of seconds, zero or more."""
    try:
        value = float(text)
    except ValueError:
        value = math.nan
    if not math.isfinite(value) or value < 0:
        raise argparse.ArgumentTypeError(f"not a number of seconds, zero or more: {text!r}")
    return value


# The snapshot is nobody's commit, and must not need the user's identity.
_IDENTITY = {
    f"GIT_{role}_{field}": value
    for role in ("AUTHOR", "COMMITTER")
    for field, value in (("NAME", "toki"), ("EMAIL", "toki@example.invalid"))
}


class StepError(TokiError):
    """A command cannot go on; `stage` names the step that failed. `str()` is the message
    alone, as `reason` is."""

    def __init__(self, stage: str, message: str, fix: str | None = None) -> None:
        super().__init__(message, fix=fix)
        self.stage = stage


class HomeError(StepError):
    """The home named is refused: a bad command line, exit 2 for every command (ADR-0039,
    decision 2)."""

    def __init__(self, message: str) -> None:
        super().__init__("home", message)


class NoRepositoryError(StepError):
    """`-C` names no directory, or a place in no git working tree: a bad command line, exit 2
    in every command but `check`, which fails open (ADR-0039, decision 5, amended 2026-12-20)."""

    def __init__(self, message: str) -> None:
        super().__init__("git", message)


# --- The repository checked: read, and unreferenced objects added, nothing else ---------------


def repo_root(repo: Path) -> Path:
    """The top of the working tree `repo` is in; `NoRepositoryError` when it is no directory,
    or git says it is in no repository; `StepError`, with git's words, when git cannot be run
    or fails otherwise (it refuses a repository another user owns, say)."""
    if not repo.is_dir():
        raise NoRepositoryError(f"there is no folder {repo}: name a repository with -C PATH")

    def no_repository(code: int, said: str) -> StepError | None:
        # git's words, read in its own untranslated locale: outside any repository, or in
        # one with no working tree (inside `.git`, or a bare repository).
        if "not a git repository" not in said and "must be run in a work tree" not in said:
            return None
        return NoRepositoryError(
            f"{repo.resolve()} is not in a git repository: run toki inside a repository, or"
            " name one with -C PATH"
        )

    top = run_git(
        repo,
        "rev-parse",
        "--show-toplevel",
        error=_step_error,
        env={"LC_ALL": "C"},
        refuse=no_repository,
    )
    return Path(os.fsdecode(top).strip())


class _NoCommitError(Exception):
    """`git rev-parse --verify -q` found no commit: it exits 1 and says nothing."""


def _unborn(code: int, said: str) -> Exception | None:
    return _NoCommitError() if code == 1 and not said else None


def has_commit(root: Path) -> bool:
    """Whether the repository at `root` has a commit at HEAD: False in one with no commit
    yet; `StepError` when git cannot be run or fails otherwise."""
    try:
        run_git(
            root, "rev-parse", "--verify", "-q", "HEAD^{commit}", error=_step_error, refuse=_unborn
        )
    except _NoCommitError:
        return False
    return True


def repo_key(root: Path) -> str:
    """A directory name for the repository, the same from each of its worktrees."""
    common = _git_path(root, "--git-common-dir")
    name = common.parent.name if common.name == ".git" else common.name
    return f"{name}-{hashlib.sha256(os.fsencode(common)).hexdigest()[:8]}"


def main_ref(root: Path, main: str | None) -> str | None:
    """The main branch's ref: the local branch, or `origin`'s when there is no local one (a
    clone that never checked it out) or when it shares a later commit with HEAD (a local
    branch left behind). With `main` (`--main`): that branch, else `main` as git reads it (a
    tag or commit, say). Without: the branch `origin/HEAD` points at, else `main`, else
    `master` (ADR-0039, decision 3). None when git knows none of them."""
    names = [main] if main is not None else [_origin_head(root), "main", "master"]
    pairs = [
        (f"refs/heads/{name}", f"refs/remotes/origin/{name}")
        for name in dict.fromkeys(n for n in names if n)
    ]
    refs = [ref for pair in pairs for ref in pair]
    listed = _git(root, "for-each-ref", "--format=%(refname) %(objectname)", *refs)
    found = dict(line.split(" ", 1) for line in listed.splitlines())
    for local, remote in pairs:
        if local in found:
            same = found[local] == found.get(remote, found[local])
            return local if same else _nearer(root, local, remote)
        if remote in found:
            return remote
    if main is not None:
        try:
            commit_of(root, main)
        except StepError:
            return None
        return main
    return None


def _nearer(root: Path, local: str, remote: str) -> str:
    """`local`, unless `remote`'s merge base with HEAD comes after `local`'s: then the local
    branch was left behind, and a check against it would count commits already on `origin`
    as the work's. A branch that shares no commit with HEAD loses to one that does."""
    mine, theirs = (_merge_base_or_none(root, ref) for ref in (local, remote))
    if theirs is None or mine == theirs:
        return local
    if mine is None:
        return remote
    try:
        _git(root, "merge-base", "--is-ancestor", mine, theirs)
    except StepError:  # `theirs` is not after `mine`
        return local
    return remote


def _merge_base_or_none(root: Path, ref: str) -> str | None:
    try:
        return merge_base(root, ref)
    except StepError:
        return None


def _origin_head(root: Path) -> str | None:
    """The branch `origin/HEAD` points at (`git clone` sets it), or None."""
    try:
        ref = _git(root, "symbolic-ref", "--quiet", "refs/remotes/origin/HEAD")
    except StepError:
        return None
    return ref.removeprefix("refs/remotes/origin/") or None


def merge_base(root: Path, ref: str) -> str:
    """The merge base of HEAD and `ref`; `StepError` saying what to do when there is none."""
    failed = (
        f"HEAD and {ref.removeprefix('refs/heads/')} share no commit, so there is no commit to"
        " compare your work with: name the branch it started from with --main, or check two"
        " commits with `toki check --commits A..B`"
    )
    return _git(root, "merge-base", "HEAD", ref, failed=failed)


def branch(root: Path) -> str:
    """The branch checked out, or "" on a detached HEAD."""
    return _git(root, "branch", "--show-current")


def commit_of(root: Path, rev: str) -> str:
    """The commit `rev` names, in full; `StepError` when it names none."""
    # The same rule as `GitRepo.resolve`, which `commands.py` may not build (ADR-0033, 5).
    argv = ("rev-parse", "--verify", "--end-of-options", f"{rev}^{{commit}}")
    return _git(root, *argv, failed=no_commit(rev))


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
        _git(root, "add", "-A", options=("-c", "core.hooksPath=/dev/null"), env=env)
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


def _git(
    root: Path,
    *args: str,
    options: Sequence[str] = (),
    env: dict[str, str] | None = None,
    failed: str | None = None,
) -> str:
    return os.fsdecode(_git_bytes(root, *args, options=options, env=env, failed=failed)).strip()


def _git_bytes(
    root: Path,
    *args: str,
    options: Sequence[str] = (),
    env: dict[str, str] | None = None,
    failed: str | None = None,
) -> bytes:
    """`git_repo.run_git`, raising `StepError`."""
    return run_git(root, *args, error=_step_error, options=options, env=env, failed=failed)


def _step_error(reason: str) -> StepError:
    return StepError("git", reason)


# --- The home directory and its run folders ----------------------------------------------------


# The `.gitignore` in each repository's directory under the home (ADR-0043).
SELF_IGNORE = "# Written by toki: its indexes and runs quote code, so git ignores them all.\n*\n"


def default_home() -> Path:
    """Where homes go without `--home`: `TOKI_HOME`, else `$XDG_DATA_HOME/toki`, else
    `~/.local/share/toki`. An empty variable counts as unset, and so does a relative
    `XDG_DATA_HOME`, which the XDG spec says to ignore. Read when a run needs it, never at
    import, so a command that does not use it starts without a home directory."""
    if toki_home := os.environ.get("TOKI_HOME"):
        return Path(toki_home).expanduser()
    xdg = os.environ.get("XDG_DATA_HOME", "")
    if xdg and Path(xdg).is_absolute():
        return Path(xdg) / "toki"
    return Path.home() / ".local" / "share" / "toki"


def home_for(flag: Path | None) -> Path:
    """The home: `flag` (`--home`), else `default_home()`, made absolute. Refused (`HomeError`)
    when it is inside the checkout toki runs from: runs quote the code checked, which must not
    land in toki's working tree (ADR-0034, decision 8). A home inside the repository checked,
    or any other working tree, is allowed: `repo_home` makes git ignore it (ADR-0043)."""
    chosen = (flag or default_home()).expanduser().resolve()
    checkout = _toki_checkout()
    if checkout is not None and chosen.is_relative_to(checkout):
        raise HomeError(
            f"the home {chosen} is inside toki's checkout, {checkout}: runs and indexes quote"
            " the code checked, so they stay outside it; name a home elsewhere with --home or"
            " TOKI_HOME",
        )
    return chosen


def _toki_checkout() -> Path | None:
    """The working tree toki runs from (an editable install's `src/toki`), or None for an
    installed copy, which has none to protect."""
    src = Path(__file__).resolve().parents[2]  # adapters, toki, src
    top = src.parent
    if src.name == "src" and (top / ".git").exists() and (top / "pyproject.toml").is_file():
        return top
    return None


# The distribution's name, which is not the package's: `toki` on PyPI is another project
# (ADR-0039, decision 10 and its amendment).
DISTRIBUTION = "toki-check"


def toki_build() -> dict[str, str | None]:
    """The toki that runs: its package version, and the commit it was installed from where the
    installer recorded one (a git install's `direct_url.json`), else None. The version alone
    stays the same between releases."""
    dist = metadata.distribution(DISTRIBUTION)
    try:
        commit = json.loads(dist.read_text("direct_url.json") or "{}")["vcs_info"]["commit_id"]
    except (ValueError, KeyError, TypeError):
        commit = None
    return {"version": dist.version, "commit": commit if isinstance(commit, str) else None}


def repo_home_for(repo: Path, flag: Path | None, *, create: bool = True) -> tuple[Path, Path]:
    """The top of the repository `repo` is in, and its own directory under the home `flag`
    names (`home_for`), which holds the `data/` that `index`, `check` and `sweep` share and the
    `runs/` (ADR-0043, decision 1). The directory is created (`repo_home`) unless `create` is
    false. Raises `StepError` when the repository or the home cannot be found, `HomeError` when
    the home is refused."""
    root = repo_root(repo)
    chosen = home_for(flag)
    return root, repo_home(chosen, root) if create else chosen / repo_key(root)


def repo_home(home: Path, root: Path) -> Path:
    """The repository's own directory under `home`, both created if missing, for the user only,
    with a `.gitignore` that ignores the directory whole: a home inside a repository is then
    never added to it, by toki's snapshot or by `git add` (ADR-0043). It goes in the
    repository's directory, not the home's top, which may be the repository's own top."""
    own = home / repo_key(root)
    home.mkdir(mode=0o700, parents=True, exist_ok=True)
    own.mkdir(mode=0o700, exist_ok=True)
    ignore = own / ".gitignore"
    if not ignore.exists():
        ignore.write_text(SELF_IGNORE)
    return own


def new_run_dir(own: Path, now: datetime, head: str) -> Path:
    """A new folder for a run of commit `head` started at `now`, under `own`'s `runs`."""
    runs = own / "runs"
    runs.mkdir(mode=0o700, exist_ok=True)
    # Two runs of the same work can start in the same microsecond: mkdtemp keeps them apart.
    return Path(tempfile.mkdtemp(prefix=f"{now:%Y%m%dT%H%M%S.%f}-{head[:8]}-", dir=runs))


def remove_run_dir(run_dir: Path) -> None:
    """Delete a run's folder and what is in it, as far as it can be."""
    shutil.rmtree(run_dir, ignore_errors=True)


def save_patch(run_dir: Path, root: Path, base: str, head: str) -> None:
    """Keep what `head` changed since `base`: a snapshot commit is dangling, so git will prune
    it."""
    patch = _git_bytes(
        root, "diff", "--no-color", "--no-ext-diff", "--no-textconv", "--no-relative", base, head
    )
    (run_dir / "snapshot.patch").write_bytes(patch)


def write_json(path: Path, document: object) -> None:
    """A run's JSON document in `path`, written whole (`files.write_json`), so a reader never
    meets a half-written one."""
    files.write_json(path, document)


def saved(path: Path) -> dict[str, Any]:
    """A run's JSON document, or {} when it is missing or is no JSON object."""
    try:
        document = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return document if isinstance(document, dict) else {}


def saved_names(run_dir: Path) -> list[str]:
    """The names of the files a run folder holds: its JSON documents and its patch."""
    return sorted(p.name for p in run_dir.iterdir() if p.suffix in (".json", ".patch"))


def is_made(own: Path) -> bool:
    """Whether the repository's own directory under the home, `own`, has been made yet."""
    return own.is_dir()


def unwritable(own: Path) -> Path | None:
    """The folder that keeps a run from making or writing `own`: `own`, or the nearest of its
    parents that exists, when this user cannot write in it. None when it can."""
    folder = next(p for p in (own, *own.parents) if p.exists())
    return None if os.access(folder, os.W_OK | os.X_OK) else folder


def run_dirs(runs: Path) -> list[Path]:
    """The run folders in `runs`: named by start time, so oldest first."""
    return sorted(runs.glob("*/"))


def key_lock(own: Path, commit: str, key: BuildKey) -> Path:
    """The file an exclusive lock on, held while making the build of `commit` under `key`, keeps
    two first builds of one key from both building (ADR-0040, decision 10). Creates its
    directory, `<own>/locks`, not the file."""
    name = json.dumps([commit, key.config_version, key.embedder, key.index_format])
    locks = own / "locks"
    locks.mkdir(mode=0o700, exist_ok=True)
    return locks / f"{hashlib.sha256(name.encode()).hexdigest()[:16]}.lock"


def remove_key_locks(own: Path) -> None:
    """Delete the files `key_lock` named under `own`. Only for a run that holds `own`'s lock
    alone (`try_locked`): every key lock is taken under a shared hold of it, so then none is
    held or waited on, and a later one is made again."""
    for path in (own / "locks").glob("*.lock"):
        path.unlink(missing_ok=True)


@contextmanager
def locked(
    path: Path,
    wait_s: float,
    waiting: Callable[[], None] | None = None,
    *,
    shared: bool = False,
) -> Iterator[None]:
    """The lock at `path`, exclusive, or with `shared` held side by side with other shared
    holders (ADR-0040, decision 10). Creates the file, not its directory.

    Fails open at `lock` (N6) when one holder has kept the lock from this one for over
    `wait_s` seconds. Each holder writes its pid and start time into the file, and a waiter
    restarts its clock when that changes, so a queue of healthy runs, each within `wait_s`,
    never times out. The system releases the lock when the process ends, however it ends.
    `waiting` is called once, when the run first waits. The `StepError` leaves `--wait` out,
    which not every command takes: its `fix` is `WAIT`, which a command that takes it words.
    """
    with path.open("a+") as f:  # "a+", not "w": a waiter must not erase the holder's mark
        mode = fcntl.LOCK_SH if shared else fcntl.LOCK_EX
        _acquire(f, mode, path, wait_s, waiting)
        yield


@contextmanager
def try_locked(path: Path) -> Iterator[bool]:
    """Whether the lock at `path` is free: True with it held exclusive meanwhile, False at once
    when any other holder has it, shared or exclusive. Never waits, never fails for a held
    lock. Pruning asks it after its own shared hold has ended, so that it cannot remove a build
    another command uses (ADR-0040, decision 11). Creates the file, not its directory."""
    with path.open("a+") as f:
        try:
            fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            yield False
        else:
            _mark(f)
            yield True


def _acquire(
    f: IO[str], mode: int, path: Path, wait_s: float, waiting: Callable[[], None] | None
) -> None:
    holder, since, waited = None, time.monotonic(), False
    while True:
        try:
            fcntl.flock(f, mode | fcntl.LOCK_NB)
            break
        except BlockingIOError:
            now, mark = time.monotonic(), os.pread(f.fileno(), 64, 0)
            if mark != holder:
                holder, since = mark, now
            elif now - since >= wait_s:
                message = (
                    f"another toki run has held this repository's lock ({path}) for over"
                    f" {wait_s:g} s: run again once it ends"
                )  # a command that takes --wait adds it (`WAIT`)
                raise StepError("lock", message, WAIT) from None
            if not waited:
                if waiting is not None:
                    waiting()
                waited = True
            time.sleep(min(_POLL_S, max(0.0, since + wait_s - now)))
    _mark(f)


def _mark(f: IO[str]) -> None:
    """Write this holder's pid and start time, which restarts each waiter's clock."""
    f.truncate(0)
    f.write(f"{os.getpid()} {time.time_ns()}")
    f.flush()


def discard_stdout() -> None:
    """Point stdout at /dev/null: after its reader has gone away, the interpreter's last flush
    would fail again at exit."""
    devnull = os.open(os.devnull, os.O_WRONLY)
    os.dup2(devnull, sys.stdout.fileno())
    os.close(devnull)
