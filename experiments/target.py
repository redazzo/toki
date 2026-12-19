"""The pinned target repositories (hono, D1; the fragment harvest's; toki itself, for Python)
and the fetcher that clones one into the git-ignored cache, `.cache/targets/<name>`.

    uv run python -m experiments.target   # hono

Idempotent: an existing clone is kept, after checking that it holds the pinned commit. Only a
repository pinned here is a public target (ADR-0034, decision 7).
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

# The copied-fragments harvest's pick (experiments/README.md, "Fragment harvest").
TYPEORM = Target(
    "typeorm", "https://github.com/typeorm/typeorm", "1.1.3",
    "7a2707cb6a956db1e0c9d43e77ed00a324286f51",
)  # fmt: skip
MIKRO_ORM = Target(
    "mikro-orm", "https://github.com/mikro-orm/mikro-orm", "v7.2.13",
    "0b67de86038ebf519f3fd8521f70d07bdbd5390e",
)  # fmt: skip
IONIC = Target(
    "ionic-framework", "https://github.com/ionic-team/ionic-framework", "v9.0.14",
    "0bd039080e1aeafddbde9d050e8a2a3cb6a06465",
)  # fmt: skip
# toki's own code, the Python target (experiments/README.md, "Python on toki"), at a tag on
# github.com/redazzo/toki.
TOKI = Target(
    "toki", "https://github.com/redazzo/toki", "python-experiment-2026-12-07",
    "4249a2aeedba739f7cfa3b2c7c1bdb7515c94334",
)  # fmt: skip
# Python repositories for v5's glob check (experiments/logs/2026-12-10-phase1-v5-globs.md): a
# package named `build`, a second Python repository from the trials, and a framework with both
# its own migration code and numbered migrations.
PYPA_BUILD = Target(
    "build", "https://github.com/pypa/build", "1.6.1",
    "89cccef40df9011f03bec18cf52c53d1096ed6ee",
)  # fmt: skip
REDIS_PY = Target(
    "redis-py", "https://github.com/redis/redis-py", "v8.2.0",
    "84a89958a55c64c538a24f7eb412eaea117c40cf",
)  # fmt: skip
DJANGO = Target(
    "django", "https://github.com/django/django", "6.1.4",
    "839abf0081a919cce3b73c11830df1a3482f2443",
)  # fmt: skip
# The config the Python threshold check on toki runs under (v3 with `source_roots`
# `["src/toki"]`).
TOKI_CONFIG = REPO_ROOT / "experiments" / "configs" / "v3-toki.toml"
# Every target by name, for the scripts that take `--target`.
TARGETS = {t.name: t for t in (HONO, TYPEORM, MIKRO_ORM, IONIC, TOKI, PYPA_BUILD, REDIS_PY, DJANGO)}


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
