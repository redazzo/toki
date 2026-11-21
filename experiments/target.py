"""The pinned target repository (D1) and the fetcher that clones it into the git-ignored
cache, `.cache/targets/<name>`.

    uv run python -m experiments.target

Idempotent: an existing clone is kept, after checking that it holds the pinned commit.
"""

import subprocess
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
CACHE = REPO_ROOT / ".cache" / "targets"


@dataclass(frozen=True, slots=True)
class Target:
    name: str
    url: str
    tag: str
    commit: str

    def to_dict(self) -> dict[str, str]:
        return {"name": self.name, "url": self.url, "tag": self.tag, "commit": self.commit}


HONO = Target(
    "hono", "https://github.com/honojs/hono", "v4.13.19", "676c8f80fcafc49e6e74c847a8f0d9c44cc7faee"
)


def fetch(target: Target = HONO, cache: Path = CACHE) -> Path:
    """The clone of `target` under `cache`, made with a shallow clone of its tag if absent.

    Raises `RuntimeError` when the clone does not hold the pinned commit (a moved tag, or an
    old clone of another commit).
    """
    dest = cache / target.name
    if not dest.exists():
        cache.mkdir(parents=True, exist_ok=True)
        # Clone beside `dest` and rename, so an interrupted clone leaves no `dest` behind.
        with tempfile.TemporaryDirectory(dir=cache, prefix=f".{target.name}-") as tmp:
            part = Path(tmp) / target.name
            subprocess.run(
                ["git", "clone", "--quiet", "--depth", "1", "--branch", target.tag, target.url,
                 part],
                check=True,
            )  # fmt: skip
            part.rename(dest)
    found = subprocess.run(
        ["git", "-C", dest, "rev-parse", "--verify", "--quiet", f"{target.commit}^{{commit}}"],
        capture_output=True,
        text=True,
    )
    if found.returncode != 0:
        raise RuntimeError(f"{dest} does not hold {target.name} @ {target.commit}")
    return dest


if __name__ == "__main__":
    try:
        print(fetch())
    except (RuntimeError, subprocess.CalledProcessError) as e:
        sys.exit(f"fetch failed: {e}")
