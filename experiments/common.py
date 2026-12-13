"""Helpers the experiment scripts share: the seed, loading the target's units, the pool
rules (source roots, unique fingerprints), the seeded round robin, the provenance block of a
generated document, writing a test-diff dataset and its patches, opening an existing store
and reading a cached verdict from it, listing every unit and vector of a build, a local
repository's data directory, and the `--config` / `--out` handling of the runners."""

import difflib
import io
import json
import random
import sys
from collections import Counter
from collections.abc import Iterable, Iterator, Mapping, Sequence
from contextlib import closing, contextmanager
from pathlib import Path

from experiments.target import HONO, Target, fetch
from toki import pipeline
from toki.adapters.files import dumps_json, load_config, write_json
from toki.adapters.home import default_home
from toki.adapters.home import repo_key as repo_key  # re-exported for the scripts
from toki.adapters.sqlite_store import SqliteStore
from toki.model import Config, Judgement, Level, Pair, Unit, Vector
from toki.model import tokens_in as tokens_in  # re-exported for the scripts
from toki.ports import Repo, Store, VectorIndex

# The one random seed every script defaults to.
SEED = 20261121


@contextmanager
def existing_store(data: Path) -> Iterator[SqliteStore]:
    """The store in `data`, which must exist (opening a missing one would make it empty)."""
    path = data / "store.sqlite"
    if not path.is_file():
        raise FileNotFoundError(f"no store in {data}; run the arm first")
    with closing(SqliteStore(path)) as store:
        yield store


def stored_verdict(
    store: Store, pair: Pair, config: Config, *, placeless: bool = False
) -> Judgement | None:
    """A pair's cached verdict in a store judged under `config`: under the key stage 7 writes
    (`Config.verdict_key`, `Config.verdict_cache_version`), else under the plain version, used
    before the judge's identity joined the cache version. The fallback is safe only for a
    store known to be judged under `config` (`runner.data_dir`, which hashes every setting,
    or a `logged_dir` check).

    With `placeless`, also under the key without the units' places
    (`Pair.placeless_verdict_key`), used before they joined it: for scripts that reproduce
    runs logged from such stores. Its text may be another pair's of the same code, and a
    store judged both before and after places joined the key answers through it for a pair
    the new code never judged, so a new run leaves it off and judges such pairs afresh."""
    key = config.verdict_key(pair)
    keys = (key, pair.placeless_verdict_key) if placeless else (key,)
    for key in keys:
        for version in (config.verdict_cache_version, config.version):
            found = store.get_verdict(key, version)
            if found is not None:
                return found
    return None


def build_ids(data: Path, build: str) -> dict[Level, list[str]]:
    """Every function and block id of `build` in the index under `data`, read from the
    `<level>.ids.json` files `FaissVectorIndex.save` writes: no port lists a build (F1)."""
    root = data / "index" / build
    return {
        level: json.loads((root / f"{level.value}.ids.json").read_text(encoding="utf-8"))
        for level in (Level.FUNCTION, Level.BLOCK)
    }


def all_units(
    index: VectorIndex, store: Store, ids: Mapping[Level, Sequence[str]]
) -> dict[Level, tuple[list[Unit], Mapping[str, Vector]]]:
    """Per level, the stored units of a loaded build (`pipeline.load_build`) with their
    vectors, for `ids` (`build_ids`). Raises `ValueError` when an id lacks either."""
    out = {}
    for level, wanted in ids.items():
        units, vectors = store.get_units(wanted), index.vectors(level, wanted)
        missing = [i for i in wanted if i not in units or i not in vectors]
        if missing:
            raise ValueError(f"{len(missing)} {level} ids without a unit or vector: {missing[0]}")
        out[level] = ([units[i] for i in wanted], vectors)
    return out


def private_home(root: Path) -> Path:
    """Where the experiments keep the private repository at `root`'s data and outputs, outside
    every repository (ADR-0014, decision 4), under toki's home (the adapter's own default, so
    the two cannot drift); `sweep.py` writes there and `sweep_judge.py` reads it back."""
    return default_home() / repo_key(root) / "experiments"


def load_target_units(config: Config, target: Target = HONO) -> tuple[Repo, list[Unit]]:
    """The repository of `target` (fetched if absent) and every unit parsed at its commit,
    before the F4 filter, of a kind `config` keeps (`pipeline.parse_at`)."""
    repo = pipeline.make_repo(fetch(target))
    _, units = pipeline.parse_at(repo, pipeline.make_parser(), config, target.commit)
    return repo, units


def kinds_kept(units: Iterable[Unit], config: Config) -> list[Unit]:
    """The parser's `units` of a kind `config` keeps (`Config.keeps_kind`), as
    `pipeline.parse_at` gives them: for a generator that parses a file itself."""
    return [u for u in units if config.keeps_kind(u)]


def under_roots(path: str, roots: Sequence[str]) -> bool:
    """Whether `path` lies under one of `roots` (`Config.source_roots`), matched from the top
    of the path as `module_of` matches them; a root may have several segments (`src/toki`)."""
    dirs = path.split("/")[:-1]
    return any(dirs[: len(r)] == r for r in (root.strip("/").split("/") for root in roots))


def unique_by_fingerprint[U: Unit](units: Sequence[U]) -> list[U]:
    """The units whose normalised fingerprint no other unit in `units` shares, in order."""
    counts = Counter(u.fingerprint for u in units)
    return [u for u in units if counts[u.fingerprint] == 1]


def interleave[T](streams: Sequence[Iterable[T]]) -> Iterator[T]:
    """One item from each stream in turn, pass after pass, skipping the exhausted ones."""
    its = [iter(s) for s in streams]
    while its:
        alive = []
        for it in its:
            for item in it:
                yield item
                alive.append(it)
                break
        its = alive


def shuffle_groups[T](groups: Sequence[list[T]], rng: random.Random) -> list[list[T]]:
    """Shuffles each group in place with `rng`, then returns the groups in shuffled order."""
    for g in groups:
        rng.shuffle(g)
    order = list(groups)
    rng.shuffle(order)
    return order


def round_robin[T](groups: Sequence[list[T]], rng: random.Random) -> Iterator[T]:
    """The seeded round robin: `shuffle_groups` right away (so later draws from `rng` follow
    it), then one item from the end of each non-empty group in turn, pass after pass."""
    return interleave([reversed(g) for g in shuffle_groups(groups, rng)])


def provenance(
    name: str, version: int, script: str, seed: int, requested: int, config: Config,
    target: Target = HONO,
) -> dict[str, object]:  # fmt: skip
    """The head of a generated dataset document: what it is and how it was made."""
    return {
        "name": name,
        "version": version,
        "target": target.to_dict(),
        "script": script,
        "seed": seed,
        "requested": requested,
        "config_version": config.version,
    }


def config_arg(path: Path | None) -> Config:
    """The config of a `--config FILE` option: that TOML file, or the built-in `v0`."""
    return load_config(path) if path else Config("v0")


def emit(doc: object, out: Path | None) -> None:
    """Writes a run's JSON document to `out`, or to stdout without one."""
    if out:
        write_json(out, doc)
    else:
        sys.stdout.write(dumps_json(doc))


def newline_lines(text: str) -> list[str]:
    """`text`'s lines with their endings, split on `\\n` only, as git and the parser count
    them (`str.splitlines` also splits on form feed, U+2028 and others)."""
    return io.StringIO(text, newline="\n").readlines()


def unified_patch(path: str, old: str, new: str) -> str:
    """A unified diff of one file that `git apply` takes, marking a missing final newline."""
    out = []
    for line in difflib.unified_diff(
        newline_lines(old), newline_lines(new), f"a/{path}", f"b/{path}"
    ):
        out.append(line if line.endswith("\n") else line + "\n\\ No newline at end of file\n")
    return "".join(out)


def write_dataset(out: Path, doc: Mapping[str, object], patches: Mapping[str, str]) -> None:
    """Writes a test-diff dataset: its patches by relative path, then `dataset.json`. Patches
    a previous run left in `patches/` that this one does not write are removed."""
    (out / "patches").mkdir(parents=True, exist_ok=True)
    for stale in (out / "patches").glob("*.patch"):
        if f"patches/{stale.name}" not in patches:
            stale.unlink()
    for name, text in patches.items():
        (out / name).write_text(text, encoding="utf-8", newline="")
    write_json(out / "dataset.json", doc)
