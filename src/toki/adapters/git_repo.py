"""The `Repo` port over a local git repository, through the `git` command line."""

import os
import re
import subprocess
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path

from toki.model import AdapterError, FileDiff, Hunk, os_words

# Options that keep `git diff` output machine-readable whatever the user's git config says.
_DIFF_OPTS = (
    "--no-color",
    "--no-ext-diff",
    "--no-textconv",
    "--no-relative",
    "--ignore-submodules",
)

_HUNK_HEADER = re.compile(r"^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@")


def git_missing(error: OSError) -> str:
    """What to say when git itself cannot be run, for every adapter that starts it."""
    return f"cannot run git ({os_words(error)}): install git"


# The variables that tie git to one repository (`git rev-parse --local-env-vars`), less the
# two that carry `-c` overrides, which git itself keeps when it runs another repository.
_REPO_VARS = frozenset(
    {
        "GIT_ALTERNATE_OBJECT_DIRECTORIES",
        "GIT_COMMON_DIR",
        "GIT_CONFIG",
        "GIT_DIR",
        "GIT_GRAFT_FILE",
        "GIT_IMPLICIT_WORK_TREE",
        "GIT_INDEX_FILE",
        "GIT_NO_REPLACE_OBJECTS",
        "GIT_OBJECT_DIRECTORY",
        "GIT_PREFIX",
        "GIT_REPLACE_REF_BASE",
        "GIT_SHALLOW_FILE",
        "GIT_WORK_TREE",
    }
)


def clean_environ() -> dict[str, str]:
    """The environment less what a git hook exports, which would point git at another
    repository: every adapter that starts git runs it in this."""
    return {k: v for k, v in os.environ.items() if k not in _REPO_VARS}


# What toki was doing when git failed, by git's subcommand: the words of `failed_git`.
_DOING = {
    "add": "copy your uncommitted work, to check it",
    "write-tree": "copy your uncommitted work, to check it",
    "commit-tree": "copy your uncommitted work, to check it",
    "ls-tree": "list the files of a commit",
    "show": "read a file of a commit",
    "diff": "compare two commits",
    "merge-base": "find where your branch left the main branch",
    "for-each-ref": "list the branches",
    "symbolic-ref": "find the main branch",
    "branch": "read the current branch",
}


def failed_git(subcommand: str, said: str) -> str:
    """What to say when `git <subcommand>` exits non-zero with `said` on its stderr: what toki
    was doing, git's own words, and a step."""
    doing = _DOING.get(subcommand, "read the repository")
    return (
        f"git could not {doing} (git {subcommand}: {said or 'no reason given'}); check that"
        " `git status` works in this repository, then run it again"
    )


def run_git(
    root: Path,
    *args: str,
    error: Callable[[str], Exception],
    options: Sequence[str] = (),
    env: Mapping[str, str] | None = None,
    failed: str | None = None,
    refuse: Callable[[int, str], Exception | None] | None = None,
) -> bytes:
    """git's output for `git <options> <args>`, its subcommand first in `args`, run in `root`
    in `clean_environ()` plus `env`: every adapter that starts git starts it here. Raises
    `error(reason)` when git cannot be run, and when it exits non-zero, the error `refuse`
    makes of its exit code and stderr, else `error` with `failed` (else git's own words)."""
    try:
        done = subprocess.run(
            ["git", "-C", str(root), *options, *args],
            capture_output=True,
            check=False,
            env={**clean_environ(), **(env or {})},
        )
    except OSError as exc:
        raise error(git_missing(exc)) from exc
    if done.returncode != 0:
        said = done.stderr.decode("utf-8", "replace").strip()
        if refuse is not None and (refused := refuse(done.returncode, said)) is not None:
            raise refused
        raise error(failed or failed_git(args[0], said))
    return done.stdout


def _adapter_error(reason: str) -> AdapterError:
    return AdapterError("git_repo", reason)


def no_commit(rev: str) -> str:
    """What to say when `rev` names no commit of the repository."""
    return (
        f"no commit named {rev!r} in this repository: give a branch, tag or commit that exists"
        " (`git log --oneline` lists them)"
    )


class GitRepo:
    """Reads files and diffs from the git repository at `root`. Never writes to it.

    Renames and moves are detected with `git diff -M` at `rename_threshold` percent
    similarity (git's default is 50).
    """

    def __init__(self, root: Path, rename_threshold: int = 50) -> None:
        self.root = root
        self.rename_threshold = rename_threshold

    def _git(self, *args: str, failed: str | None = None) -> bytes:
        # Paths are literal: `routes/[id].ts` must not match `routes/i.ts` as a glob.
        return run_git(
            self.root,
            *args,
            error=_adapter_error,
            options=("--literal-pathspecs",),
            failed=failed,
        )

    def resolve(self, rev: str) -> str:
        out = self._git(
            "rev-parse", "--verify", "--end-of-options", f"{rev}^{{commit}}", failed=no_commit(rev)
        )
        return out.decode("utf-8", "replace").strip()

    def files_at(self, rev: str) -> Sequence[str]:
        out = self._git("ls-tree", "-r", "-z", "--name-only", "--full-tree", rev)
        return [p for p in out.decode("utf-8", "replace").split("\0") if p]

    def read_file(self, rev: str, path: str) -> str:
        return self._git("show", f"{rev}:{path}").decode("utf-8", "replace")

    def diff(self, base: str, head: str) -> Sequence[FileDiff]:
        """One `FileDiff` per changed file, with zero-context hunks (`git diff -U0`)."""
        return [
            FileDiff(old, new, self._hunks(base, head, old, new))
            for old, new in self._changed_paths(base, head)
        ]

    def _changed_paths(self, base: str, head: str) -> list[tuple[str | None, str | None]]:
        out = self._git(
            "diff",
            *_DIFF_OPTS,
            "--name-status",
            "-z",
            f"-M{self.rename_threshold}%",
            base,
            head,
        )
        fields = out.decode("utf-8", "replace").split("\0")
        paths: list[tuple[str | None, str | None]] = []
        i = 0
        while i < len(fields) and fields[i]:
            status = fields[i][0]
            if status in "RC":
                old, new = fields[i + 1], fields[i + 2]
                paths.append((None if status == "C" else old, new))
                i += 3
                continue
            path = fields[i + 1]
            if status == "A":
                paths.append((None, path))
            elif status == "D":
                paths.append((path, None))
            else:  # M, T (type change), U (unmerged)
                paths.append((path, path))
            i += 2
        return paths

    def _hunks(self, base: str, head: str, old: str | None, new: str | None) -> tuple[Hunk, ...]:
        pathspec = sorted({p for p in (old, new) if p is not None})
        out = self._git(
            "diff",
            *_DIFF_OPTS,
            "-U0",
            f"-M{self.rename_threshold}%",
            base,
            head,
            "--",
            *pathspec,
        )
        return parse_hunks(out.decode("utf-8", "replace"))


def parse_hunks(patch: str) -> tuple[Hunk, ...]:
    """The hunk headers of a unified diff of one file. An omitted count means 1."""
    hunks = []
    for line in patch.splitlines():
        m = _HUNK_HEADER.match(line)
        if m:
            old_start, old_count, new_start, new_count = m.groups()
            hunks.append(
                Hunk(
                    int(old_start),
                    1 if old_count is None else int(old_count),
                    int(new_start),
                    1 if new_count is None else int(new_count),
                )
            )
    return tuple(hunks)
