"""Selects the seed functions the re-implementation test re-implements (A9), from the pinned
target commit, and writes them to `datasets/seeds-v<VERSION>.json`.

    uv run python -m experiments.select_seeds [--count N] [--seed S]

Candidates are the function units under the source roots that pass the F4 filter of the
built-in `v0` config (`prepare`), minus any whose normalised fingerprint occurs more than
once among all indexed functions (an exact copy makes the right original ambiguous). They
are spread by drawing round robin over modules (F14 fallback), and within each module over
(size band, kind of logic) strata, each shuffled with a fixed seed. A changed rule or default
is a new `VERSION`.
"""

import argparse
import json
import random
from collections import Counter, defaultdict
from collections.abc import Iterable, Iterator, Sequence
from dataclasses import dataclass
from itertools import islice
from pathlib import Path

from experiments.common import (
    SEED,
    interleave,
    load_target_units,
    provenance,
    shuffle_groups,
    under_roots,
    unique_by_fingerprint,
)
from yotadiff.adapters.files import write_json
from yotadiff.model import Config, Level, TokenKind, Unit, module_of
from yotadiff.stages.embed import structure
from yotadiff.stages.prepare import prepare

VERSION = 1
COUNT = 120  # 100+ (A9), with room to drop a few that fail generation in S13
CONFIG_VERSION = "v0"
OUT = Path(__file__).parent / "datasets" / f"seeds-v{VERSION}.json"

# Size bands by statement count (the unit F4's floor counts); the last is open-ended.
BANDS = ((5, "small"), (10, "medium"), (20, "large"))
_TEXT_CALLS = {"split", "match", "replace", "replaceAll", "slice", "substring", "indexOf",
               "charCodeAt", "startsWith", "endsWith", "trim", "test", "exec"}  # fmt: skip
_BRANCHES = {"if_statement", "switch_statement"}


def band(unit: Unit) -> str:
    n = len(unit.statements)
    # Below the first floor (only if F4's floor drops under it) counts as the first band.
    return next((name for floor, name in reversed(BANDS) if n >= floor), BANDS[0][1])


def kind(unit: Unit) -> str:
    """A rough kind of logic, the first that applies: text (regex or string calls), loop,
    async (`await`), branching (two or more if/switch), else straight."""
    if any(t.literal_type == "regex" or t.text in _TEXT_CALLS for t in unit.tokens):
        return "text"
    if structure(unit).loops:
        return "loop"
    if any(t.kind is TokenKind.KEYWORD and t.text == "await" for t in unit.tokens):
        return "async"
    if sum(s.kind in _BRANCHES for s in unit.statements) >= 2:
        return "branching"
    return "straight"


def candidates(units: Iterable[Unit], config: Config) -> list[Unit]:
    """Function units under the source roots that pass F4 and whose fingerprint no other
    indexed function shares (counted over every file the index holds, not just the roots)."""
    fns = unique_by_fingerprint([u for u in prepare(units, config) if u.level is Level.FUNCTION])
    return [u for u in fns if under_roots(u.file, config.source_roots)]


def select(units: Sequence[Unit], count: int, seed: int, config: Config) -> list[Unit]:
    """`count` units (or all, if fewer), drawn round robin over modules, then strata."""
    rng = random.Random(seed)
    strata: dict[str, dict[tuple[str, str], list[Unit]]] = defaultdict(lambda: defaultdict(list))
    for u in sorted(units, key=lambda u: u.id):
        strata[module_of(u.file, config.source_roots)][band(u), kind(u)].append(u)
    modules = [
        _by_turn(shuffle_groups([strata[m][k] for k in sorted(strata[m])], rng))
        for m in sorted(strata)
    ]
    rng.shuffle(modules)
    return list(islice(interleave(modules), count))


def _by_turn(groups: list[list[Unit]]) -> Iterator[Unit]:
    """A module's strata in turn: at its n-th draw, the end of stratum n mod the strata left
    (an emptied stratum drops out, so this is not a plain round robin; seeds-v1 depends on
    it)."""
    turn = 0
    while groups:
        g = groups[turn % len(groups)]
        yield g.pop()
        if not g:
            groups.remove(g)
        turn += 1


def document(
    picked: Sequence[Unit], pool: int, count: int, seed: int, config: Config
) -> dict[str, object]:
    def tally(key: str) -> dict[str, int]:
        return dict(sorted(Counter(str(s[key]) for s in seeds).items()))

    seeds = [
        {
            "id": u.id,
            "file": u.file,
            "symbol": u.symbol,
            "lines": u.lines.to_list(),
            "module": module_of(u.file, config.source_roots),
            "statements": len(u.statements),
            "band": band(u),
            "kind": kind(u),
            "exported": u.exported,
        }
        for u in sorted(picked, key=lambda u: u.id)
    ]
    return {
        **provenance("seeds", VERSION, "experiments/select_seeds.py", seed, count, config),
        "candidates": pool,
        "count": len(seeds),
        "by_module": tally("module"),
        "by_band": tally("band"),
        "by_kind": tally("kind"),
        "seeds": seeds,
    }


@dataclass(frozen=True, slots=True)
class Seed:
    """The fields of a seed entry that later scripts read."""

    id: str
    file: str
    module: str
    band: str
    kind: str
    exported: bool


def load_seeds(path: Path = OUT) -> list[Seed]:
    """The seeds of a `seeds-v<N>.json` that `document` wrote, in its order."""
    doc = json.loads(path.read_text(encoding="utf-8"))
    return [
        Seed(d["id"], d["file"], d["module"], d["band"], d["kind"], bool(d["exported"]))
        for d in doc["seeds"]
    ]


def main() -> None:
    args = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    args.add_argument("--count", type=int, default=COUNT)
    args.add_argument("--seed", type=int, default=SEED)
    a = args.parse_args()
    config = Config(CONFIG_VERSION)
    _, units = load_target_units(config)
    pool = candidates(units, config)
    doc = document(select(pool, a.count, a.seed, config), len(pool), a.count, a.seed, config)
    write_json(OUT, doc)
    print(f"{doc['count']} of {len(pool)} candidates -> {OUT}")
    print("modules", doc["by_module"], "\nbands", doc["by_band"], "\nkinds", doc["by_kind"])


if __name__ == "__main__":
    main()
