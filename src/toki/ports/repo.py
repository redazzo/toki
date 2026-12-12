"""The `Repo` port: a git repository's files, diffs and line history."""

from collections.abc import Sequence
from typing import Protocol, runtime_checkable

from toki.model import FileDiff, LineCommit


@runtime_checkable
class Repo(Protocol):
    """A git repository. A failure (an unknown revision or path, git itself) raises
    `AdapterError`."""

    def resolve(self, rev: str) -> str:
        """The full commit hash `rev` names (a branch, tag, short hash or `HEAD~1`)."""
        ...

    def files_at(self, rev: str) -> Sequence[str]:
        """Every file path in the tree at `rev`, relative to the repo root."""
        ...

    def read_file(self, rev: str, path: str) -> str:
        """The text of `path` at `rev`."""
        ...

    def diff(self, base: str, head: str) -> Sequence[FileDiff]:
        """The changes from `base` to `head`, one entry per file, renames and moves detected."""
        ...

    def line_history(self, rev: str, path: str, start: int, end: int) -> Sequence[LineCommit]:
        """The commits that changed lines `start` to `end` (1-based, inclusive) of `path`
        at `rev`, newest first, as `git log -L` follows them back through edits and
        renames. A commit that only moved the file without touching the range is not one
        of them. In a shallow clone the oldest is wherever the history was cut."""
        ...

    def is_shallow(self) -> bool:
        """Whether the clone's history is cut (`git clone --depth`), so that a line
        history may stop before the range was written."""
        ...

    def is_ancestor(self, ancestor: str, rev: str) -> bool:
        """Whether commit `ancestor` is `rev` or one of its ancestors: whether a commit is
        older than another on its line, or already in a base."""
        ...
