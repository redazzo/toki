import subprocess
from pathlib import Path

# Isolates fixture commits from the user's git config (identity, signing, hooks).
_GIT = (
    "git",
    "-c",
    "user.name=fixture",
    "-c",
    "user.email=fixture@example.invalid",
    "-c",
    "commit.gpgsign=false",
    "-c",
    "core.hooksPath=/dev/null",
)


class GitFixture:
    """A throwaway git repository in `root`: write, delete and move files, then commit.

    `commit` returns the new commit's hash, so tests can diff any two of them.
    """

    def __init__(self, root: Path, *, init: bool = True) -> None:
        self.root = root
        root.mkdir(parents=True, exist_ok=True)
        if init:
            self._git("init", "-q", "-b", "main")

    def clone(self, dest: Path, *, depth: int | None = None) -> "GitFixture":
        """A clone of this repository in `dest`, with `origin` pointing here; shallow, cut
        at `depth` commits, when that is given."""
        # git makes a local clone shallow only through a `file://` URL.
        source = str(self.root) if depth is None else self.root.as_uri()
        cut = () if depth is None else ("--depth", str(depth))
        subprocess.run([*_GIT, "clone", "-q", *cut, source, str(dest)], check=True)
        return GitFixture(dest, init=False)

    def _git(self, *args: str) -> str:
        done = subprocess.run(
            [*_GIT, "-C", str(self.root), *args], capture_output=True, text=True, check=True
        )
        return done.stdout.strip()

    def write(self, path: str, text: str) -> None:
        target = self.root / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text)

    def delete(self, path: str) -> None:
        self._git("rm", "-q", path)

    def move(self, old: str, new: str) -> None:
        (self.root / new).parent.mkdir(parents=True, exist_ok=True)
        self._git("mv", old, new)

    def commit(self, message: str = "change") -> str:
        self._git("add", "-A")
        self._git("commit", "-q", "--allow-empty", "-m", message)
        return self._git("rev-parse", "HEAD")
