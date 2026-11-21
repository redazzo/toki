"""The `Repo` port: a git repository's files and diffs."""

from collections.abc import Sequence
from typing import Protocol, runtime_checkable

from yotadiff.model import FileDiff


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
