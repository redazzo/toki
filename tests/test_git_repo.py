"""The git adapter against throwaway repositories (`fixtures.GitFixture`)."""

from pathlib import Path

import pytest
from fixtures import GitFixture

from toki.adapters.git_repo import GitRepo, parse_hunks
from toki.model import AdapterError, FileDiff, Hunk
from toki.ports import Repo

TEN = "".join(f"line {i}\n" for i in range(1, 11))


def test_parse_hunks_reads_omitted_counts_as_one() -> None:
    patch = "diff --git a/x b/x\n@@ -3 +3,2 @@ ctx\n-a\n+b\n+c\n@@ -9,0 +11 @@\n+d\n"
    assert parse_hunks(patch) == (Hunk(3, 1, 3, 2), Hunk(9, 0, 11, 1))


@pytest.fixture
def fx(tmp_path: Path) -> GitFixture:
    return GitFixture(tmp_path / "repo")


def test_satisfies_the_port(fx: GitFixture) -> None:
    assert isinstance(GitRepo(fx.root), Repo)


def test_resolve_gives_the_full_commit_hash(fx: GitFixture) -> None:
    fx.write("a.ts", "one\n")
    r1 = fx.commit()
    fx.write("a.ts", "two\n")
    r2 = fx.commit()
    repo = GitRepo(fx.root)
    assert repo.resolve("HEAD") == repo.resolve("main") == r2
    assert repo.resolve("HEAD~1") == repo.resolve(r1[:8]) == r1
    with pytest.raises(AdapterError, match="no commit named 'no-such-rev'"):
        repo.resolve("no-such-rev")


def test_a_hooks_git_variables_do_not_redirect_it(
    fx: GitFixture, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    fx.write("a.ts", "one\n")
    mine = fx.commit()
    other = GitFixture(tmp_path / "other")
    other.write("x.ts", "export const x = 1;\n")
    other.commit("other")
    monkeypatch.setenv("GIT_DIR", str(other.root / ".git"))
    monkeypatch.setenv("GIT_INDEX_FILE", str(other.root / ".git" / "index"))
    assert GitRepo(fx.root).resolve("HEAD") == mine


def test_files_and_contents_at_a_revision(fx: GitFixture) -> None:
    fx.write("src/a.ts", "one\n")
    fx.write("dir with space/b.ts", "two\n")
    r1 = fx.commit()
    fx.write("src/a.ts", "changed\n")
    fx.commit()
    repo = GitRepo(fx.root)
    assert sorted(repo.files_at(r1)) == ["dir with space/b.ts", "src/a.ts"]
    assert repo.read_file(r1, "src/a.ts") == "one\n"
    assert repo.read_file(r1, "dir with space/b.ts") == "two\n"


def test_diff_reports_modified_added_and_deleted_files(fx: GitFixture) -> None:
    fx.write("src/mod.ts", TEN)
    fx.write("src/gone.ts", "x\ny\n")
    base = fx.commit()
    fx.write("src/mod.ts", TEN.replace("line 3\n", "LINE 3\n").replace("line 8\n", ""))
    fx.write("src/new.ts", "a\nb\nc\n")
    fx.delete("src/gone.ts")
    head = fx.commit()
    diffs = {(d.old_path, d.new_path): d.hunks for d in GitRepo(fx.root).diff(base, head)}
    assert diffs == {
        ("src/mod.ts", "src/mod.ts"): (Hunk(3, 1, 3, 1), Hunk(8, 1, 7, 0)),
        (None, "src/new.ts"): (Hunk(0, 0, 1, 3),),
        ("src/gone.ts", None): (Hunk(1, 2, 0, 0),),
    }


def test_a_glob_like_path_gets_only_its_own_hunks(fx: GitFixture) -> None:
    # As a glob, `r/[id].ts` would also match `r/i.ts` and merge its hunks in.
    fx.write("r/[id].ts", TEN)
    fx.write("r/i.ts", TEN)
    base = fx.commit()
    fx.write("r/[id].ts", TEN.replace("line 2\n", "LINE 2\n"))
    fx.write("r/i.ts", TEN.replace("line 9\n", "LINE 9\n"))
    head = fx.commit()
    diffs = {d.new_path: d.hunks for d in GitRepo(fx.root).diff(base, head)}
    assert diffs == {"r/[id].ts": (Hunk(2, 1, 2, 1),), "r/i.ts": (Hunk(9, 1, 9, 1),)}


def test_diff_detects_renames_with_and_without_edits(fx: GitFixture) -> None:
    fx.write("src/a.ts", TEN)
    fx.write("src/b.ts", TEN.replace("line", "row"))
    base = fx.commit()
    fx.move("src/a.ts", "lib/a.ts")
    fx.move("src/b.ts", "lib/b.ts")
    fx.write("lib/b.ts", TEN.replace("line", "row").replace("row 10\n", "row 10\nrow 11\n"))
    head = fx.commit()
    assert sorted(GitRepo(fx.root).diff(base, head), key=lambda d: d.new_path or "") == [
        FileDiff("src/a.ts", "lib/a.ts", ()),
        FileDiff("src/b.ts", "lib/b.ts", (Hunk(10, 0, 11, 1),)),
    ]


def test_git_failure_raises_adapter_error(fx: GitFixture) -> None:
    fx.write("a.ts", "x\n")
    fx.commit()
    with pytest.raises(AdapterError, match="git_repo"):
        GitRepo(fx.root).read_file("no-such-rev", "a.ts")
