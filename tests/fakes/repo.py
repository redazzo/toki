from collections.abc import Mapping, Sequence

from toki.model import AdapterError, FileDiff, LineCommit


class FakeRepo:
    """Files per revision, diffs per (base, head) and line histories per
    (rev, path, start, end), given up front.

    Ancestry follows the parents of every commit in `histories`, plus `parents` for commits
    no history lists. `history_calls` records each `line_history` call, in order."""

    def __init__(
        self,
        trees: Mapping[str, Mapping[str, str]],
        diffs: Mapping[tuple[str, str], Sequence[FileDiff]] | None = None,
        *,
        histories: Mapping[tuple[str, str, int, int], Sequence[LineCommit]] | None = None,
        parents: Mapping[str, Sequence[str]] | None = None,
        shallow: bool = False,
    ) -> None:
        self.trees = trees
        self.diffs = diffs or {}
        self.histories = histories or {}
        self.shallow = shallow
        self.parents: dict[str, tuple[str, ...]] = {
            c.sha: c.parents for history in self.histories.values() for c in history
        }
        self.parents.update({sha: tuple(ps) for sha, ps in (parents or {}).items()})
        self.history_calls: list[tuple[str, str, int, int]] = []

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

    def line_history(self, rev: str, path: str, start: int, end: int) -> Sequence[LineCommit]:
        self.history_calls.append((rev, path, start, end))
        return self.histories.get((rev, path, start, end), ())

    def is_shallow(self) -> bool:
        return self.shallow

    def is_ancestor(self, ancestor: str, rev: str) -> bool:
        seen: set[str] = set()
        todo = [rev]
        while todo:
            sha = todo.pop()
            if sha == ancestor:
                return True
            if sha not in seen:
                seen.add(sha)
                todo.extend(self.parents.get(sha, ()))
        return False
