"""The `Repo` port over a local git repository, through the `git` command line."""

import codecs
import os
import re
import subprocess
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path

from toki.model import AdapterError, FileDiff, Hunk, LineCommit

# Options that keep `git diff` output machine-readable whatever the user's git config says.
_DIFF_OPTS = (
    "--no-color",
    "--no-ext-diff",
    "--no-textconv",
    "--no-relative",
    "--ignore-submodules",
)

# Keeps the diff headers of `git log -L` as `a/<path>` and `b/<path>`, unquoted unless the
# path holds a control character, a quote or a backslash, whatever the user's config says.
_PATCH_OPTS = ("--src-prefix=a/", "--dst-prefix=b/")
_UNQUOTED = ("-c", "core.quotePath=false")

# Separates the commits of `git log` output: no commit header or path holds it, and a
# patch line of source code would not.
_COMMIT_MARK = "\x01"

_HUNK_HEADER = re.compile(r"^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@")


def git_missing(error: OSError) -> str:
    """What to say when git itself cannot be run, for every adapter that starts it."""
    return f"cannot run git ({error.strerror or error}): install git"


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


def run_git(
    root: Path,
    *args: str,
    error: Callable[[str], Exception],
    options: Sequence[str] = (),
    env: Mapping[str, str] | None = None,
    failed: str | None = None,
) -> bytes:
    """git's output for `git <options> <args>`, its subcommand first in `args`, run in `root`
    in `clean_environ()` plus `env`: every adapter that starts git starts it here. Raises
    `error(reason)` when git cannot be run, or with `failed` (else git's own words) when it
    exits non-zero."""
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
        raise error(failed or f"git {args[0]} failed: {said}")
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

    def _git(self, *args: str, failed: str | None = None, options: Sequence[str] = ()) -> bytes:
        # Paths are literal: `routes/[id].ts` must not match `routes/i.ts` as a glob.
        return run_git(
            self.root,
            *args,
            error=_adapter_error,
            options=("--literal-pathspecs", *options),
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

    def line_history(self, rev: str, path: str, start: int, end: int) -> Sequence[LineCommit]:
        """`git log -L` for the range, then one `git log --no-walk` for the files each of
        its commits touched (against the first parent, renames at `rename_threshold`)."""
        out = self._git(
            "log",
            *_DIFF_OPTS,
            *_PATCH_OPTS,
            f"--format={_COMMIT_MARK}%H%x00%cI%x00%P",
            f"-L{start},{end}:{path}",
            "--end-of-options",
            rev,
            options=_UNQUOTED,
        )
        commits: list[tuple[str, str, tuple[str, ...], str | None]] = []
        for chunk in out.decode("utf-8", "replace").split(_COMMIT_MARK)[1:]:
            header, _, patch = chunk.partition("\n")
            sha, date, parent_shas = header.split("\0")
            commits.append((sha, date, tuple(parent_shas.split()), _patched_path(patch)))
        touched = self._touched([sha for sha, *_ in commits])
        history: list[LineCommit] = []
        for sha, date, parents, followed in commits:
            files, renames = touched.get(sha, ((), ()))
            # A newer commit's path, else the asked one, when git printed no header.
            here = followed or (history[-1].path if history else path)
            history.append(LineCommit(sha, date, parents, here, files, renames))
        return history

    def _touched(
        self, shas: Sequence[str]
    ) -> dict[str, tuple[tuple[str, ...], tuple[tuple[str, str], ...]]]:
        """Per commit, the files it touched and the renames in it."""
        if not shas:
            return {}
        out = self._git(
            "log",
            *_DIFF_OPTS,
            "--no-walk=unsorted",
            "--root",
            "--diff-merges=first-parent",
            "--name-status",
            "-z",
            f"-M{self.rename_threshold}%",
            f"--format={_COMMIT_MARK}%H",
            "--end-of-options",
            *shas,
        )
        touched = {}
        for chunk in out.decode("utf-8", "replace").split(_COMMIT_MARK)[1:]:
            sha, *fields = chunk.split("\0")
            changes = parse_name_status([f.lstrip("\n") for f in fields])
            files = tuple(p for _, old, new in changes if (p := new or old))
            renames = tuple(
                (old, new) for status, old, new in changes if status == "R" and old and new
            )
            touched[sha.strip()] = (files, renames)
        return touched

    def is_shallow(self) -> bool:
        out = self._git("rev-parse", "--is-shallow-repository")
        return out.decode("utf-8", "replace").strip() == "true"

    def is_ancestor(self, ancestor: str, rev: str) -> bool:
        # Lists `ancestor` unless `rev` reaches it: empty means it is an ancestor, or `rev`.
        out = self._git("rev-list", "-n", "1", "--end-of-options", ancestor, f"^{rev}", "--")
        return not out.strip()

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
        # A copy is a new file: its source is unchanged.
        return [
            (None if status == "C" else old, new) for status, old, new in parse_name_status(fields)
        ]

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


def parse_name_status(fields: Sequence[str]) -> list[tuple[str, str | None, str | None]]:
    """`(status letter, old path, new path)` per file of `--name-status -z` output split at
    NUL, up to the first empty field. A path is `None` when absent (an added file's old, a
    deleted file's new); a copy's old path is its source."""
    changes: list[tuple[str, str | None, str | None]] = []
    i = 0
    while i < len(fields) and fields[i]:
        status = fields[i][0]
        if status in "RC":
            changes.append((status, fields[i + 1], fields[i + 2]))
            i += 3
            continue
        path = fields[i + 1]
        if status == "A":
            changes.append((status, None, path))
        elif status == "D":
            changes.append((status, path, None))
        else:  # M, T (type change), U (unmerged)
            changes.append((status, path, path))
        i += 2
    return changes


def _patched_path(patch: str) -> str | None:
    """The new-side path of the first file header (`+++ b/<path>`) in a patch, git's
    C-style quoting undone; `None` when there is none."""
    for line in patch.splitlines():
        if line.startswith("+++ "):
            # git ends a header whose path holds a space with a tab.
            name = line[4:].removesuffix("\t")
            if name.startswith('"'):
                name = codecs.escape_decode(name[1:-1].encode())[0].decode("utf-8", "replace")
            return name[2:] if name.startswith("b/") else None
    return None
