from collections.abc import Mapping, Sequence

from yotadiff.model import AdapterError, FileDiff


class FakeRepo:
    """Files per revision, and diffs per (base, head), given up front."""

    def __init__(
        self,
        trees: Mapping[str, Mapping[str, str]],
        diffs: Mapping[tuple[str, str], Sequence[FileDiff]] | None = None,
    ) -> None:
        self.trees = trees
        self.diffs = diffs or {}

    def resolve(self, rev: str) -> str:
        """Revisions are their own names here; an unknown one fails like git's would."""
        if rev not in self.trees:
            raise AdapterError("fake_repo", f"unknown revision {rev!r}")
        return rev

    def files_at(self, rev: str) -> Sequence[str]:
        return sorted(self.trees[rev])

    def read_file(self, rev: str, path: str) -> str:
        return self.trees[rev][path]

    def diff(self, base: str, head: str) -> Sequence[FileDiff]:
        return self.diffs.get((base, head), ())
