"""The labelled pair set of a judge-prompt check (`prompt_check --set`): sweep pairs a person
labelled worth acting on or not.

    uv run python -m experiments.prompt_set CANDIDATES OUT --runs DIR [--runs DIR ...] \\
        --data DIR [--intentional REPORT] [--hand FILE] [--repo PATH] [--seed N]

The pool: each item of a `--runs` directory's `labels.json` (a `sweep_judge` run's hand
reads) in the copies, near-copies and grey-band layers whose read showed two units
(`keys.json`'s `read`), and each pair of `--hand` (a hand read made the same way: `pairs`, each
with `new`, `match` and `worth`, judged at the copies layer). A pair labelled twice keeps its
first label. Kinds: `right`, a copies-layer pair worth acting on; `wrong`, a pair of any layer
not worth acting on; `near`, a near-copies pair worth acting on. A grey-band pair worth acting
on is left out.

Parts. A pair whose two units are members of one `intentional` copy group of the
`--intentional` sweep report goes to `development`: its reasoning has been read, so it cannot
be a clean held-out case (F9 of the p3 effort). Of the rest, `held_out` takes every `right`
pair (at most `HELD_RIGHT`, by the seeded round robin over verbatim and renamed) and
`HELD_WRONG` `wrong` pairs (round robin over layers); `development` also takes `DEV_EXTRA`
`wrong` and `DEV_EXTRA` `near` pairs of what is left, the same way. All draws use `--seed`.

A pair's `new` is the unit its run judged as new (`calls.json`), else the later id; `form` is
`verbatim` when both units' lines match ignoring indentation and blank lines, else `renamed`
for a copies-layer pair. The units' code comes from the build of CANDIDATES (`sweep.py`'s
candidates JSON) in the store under `--data`. OUT holds the target, commit, build, seed, the
SHA-256 of every input, and the pairs with both units.

Candidates of a local repository are private: the run needs `--repo` and keeps OUT outside
this repository and the target (ADR-0014, decision 4). It sends no code to a model, so, like
`sweep.py`, it needs no accepted ADR-0014; `prompt_check.py`, which judges the set, does.
"""

import argparse
import hashlib
import json
import random
import sys
from collections.abc import Collection, Iterable, Mapping, Sequence
from dataclasses import dataclass, replace
from itertools import islice
from pathlib import Path
from typing import Any

from experiments.common import SEED, existing_store, round_robin
from experiments.sweep import private_out, private_root
from experiments.target import REPO_ROOT
from yotadiff.adapters.files import write_json
from yotadiff.model import Level, LineRange, Unit

LAYERS = ("copies", "near_copies", "grey_band")
HELD_RIGHT, HELD_WRONG, DEV_EXTRA = 20, 10, 3


@dataclass(frozen=True)
class Labelled:
    """One labelled pair of the pool: unit ids (`new` as judged), layer, label, source, and
    whether its run delivered it (`p1` called it actionable; None for a hand read)."""

    new: str
    match: str
    layer: str
    worth: bool
    source: str
    form: str | None = None
    delivered: bool | None = None

    @property
    def kind(self) -> str | None:
        if not self.worth:
            return "wrong"
        return {"copies": "right", "near_copies": "near"}.get(self.layer)


def oriented(a: str, b: str, judged: Collection[str]) -> tuple[str, str]:
    """(new, match) as a `"<new> ~ <match>"` label in `judged` has it, else the later id new."""
    if f"{b} ~ {a}" in judged:
        return b, a
    if f"{a} ~ {b}" in judged:
        return a, b
    return (a, b) if a > b else (b, a)


def run_pairs(name: str, labels: Mapping[str, Any], keys: Mapping[str, Any],
              judged: Iterable[str]) -> list[Labelled]:  # fmt: skip
    """One run's labelled two-unit items, layer by layer, oriented by `judged`."""
    labels_seen = set(judged)
    out = []
    for layer in LAYERS:
        for item, label in labels.get(layer, {}).items():
            key = keys[layer][item]
            read = key["read"]
            if len(read) == 2:
                new, match = oriented(read[0], read[1], labels_seen)
                out.append(Labelled(new, match, layer, label["worth"], f"{name}/{item}",
                                    delivered=key.get("delivered")))  # fmt: skip
    return out


def pool(sources: Iterable[Iterable[Labelled]]) -> list[Labelled]:
    """Every pair once, with the first label it was given."""
    seen: dict[frozenset[str], Labelled] = {}
    for p in (p for s in sources for p in s):
        seen.setdefault(frozenset((p.new, p.match)), p)
    return list(seen.values())


def form_of(p: Labelled, units: Mapping[str, Unit]) -> str | None:
    """`verbatim` when both units' non-blank lines match ignoring indentation, else
    `renamed` for a copies-layer pair, else None."""

    def lines(u: Unit) -> list[str]:
        return [s for s in (line.strip() for line in u.code.splitlines()) if s]

    if lines(units[p.new]) == lines(units[p.match]):
        return "verbatim"
    return "renamed" if p.layer == "copies" else None


def contaminated(p: Labelled, groups: Sequence[frozenset[str]]) -> bool:
    """Whether both units of `p` are members of one of `groups`."""
    return any({p.new, p.match} <= g for g in groups)


def _draw(pairs: Sequence[Labelled], by: str, n: int, rng: random.Random) -> list[Labelled]:
    """`n` of `pairs` by the seeded round robin over their `by` attribute."""
    groups: dict[object, list[Labelled]] = {}
    for p in sorted(pairs, key=lambda p: (p.new, p.match)):
        groups.setdefault(getattr(p, by), []).append(p)
    ordered = [groups[k] for k in sorted(groups, key=str)]
    return list(islice(round_robin(ordered, rng), n))


def split(pairs: Sequence[Labelled], groups: Sequence[frozenset[str]],
          seed: int) -> list[tuple[str, Labelled]]:  # fmt: skip
    """(part, pair) for each pair the set takes, as the module docstring says."""
    rng = random.Random(seed)
    kept = [p for p in pairs if p.kind is not None]
    dev = [p for p in kept if contaminated(p, groups)]
    clean = [p for p in kept if not contaminated(p, groups)]
    held = _draw([p for p in clean if p.kind == "right"], "form", HELD_RIGHT, rng)
    held += _draw([p for p in clean if p.kind == "wrong"], "layer", HELD_WRONG, rng)
    left = [p for p in clean if p not in held]
    for kind in ("wrong", "near"):
        dev += _draw([p for p in left if p.kind == kind], "layer", DEV_EXTRA, rng)
    return [("held_out", p) for p in held] + [("development", p) for p in dev]


def unit_doc(u: Unit) -> dict[str, object]:
    """What the judge is shown of a unit: where it is and its code."""
    return u.ref.to_dict() | {"code": u.code}


def unit_from(d: Mapping[str, Any]) -> Unit:
    """The inverse of `unit_doc`."""
    return Unit(d["file"], d["symbol"], Level(d["level"]), LineRange(*d["lines"]), d["code"])


def set_rows(chosen: Sequence[tuple[str, Labelled]],
             units: Mapping[str, Unit]) -> list[dict[str, object]]:  # fmt: skip
    """The set's pairs, numbered within each part and kind."""
    counts: dict[str, int] = {}
    rows: list[dict[str, object]] = []
    for part, p in chosen:
        stratum = f"{part}_{p.kind}"
        counts[stratum] = counts.get(stratum, 0) + 1
        rows.append({
            "id": f"{stratum}-{counts[stratum]:02d}", "part": part, "kind": p.kind,
            "layer": p.layer, "form": p.form, "worth": p.worth, "source": p.source,
            "delivered": p.delivered,
            "new": unit_doc(units[p.new]), "match": unit_doc(units[p.match]),
        })  # fmt: skip
    return rows


def baseline_delivered(rows: Iterable[Mapping[str, Any]]) -> tuple[int, int, int]:
    """Held-out `right` pairs: those their sweep run's `p1` delivered, those with no run
    (a hand read, unknown), and all of them."""
    right = [r["delivered"] for r in rows if r["part"] == "held_out" and r["kind"] == "right"]
    return sum(d is True for d in right), sum(d is None for d in right), len(right)


def intentional_copy_groups(report: Mapping[str, Any]) -> list[frozenset[str]]:
    """The member ids of each `intentional` copy group of a sweep report."""

    def uid(u: Mapping[str, Any]) -> str:
        return f"{u['file']}:{u['symbol']}:{u['level']}:{u['lines'][0]}-{u['lines'][1]}"

    return [frozenset(uid(m) for m in g["members"])
            for g in report["intentional"] if g["layer"] == "copies"]  # fmt: skip


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _name(path: Path) -> str:
    """`path` relative to this repository when it lies inside it."""
    resolved = path.resolve()
    return str(resolved.relative_to(REPO_ROOT)) if resolved.is_relative_to(REPO_ROOT) else str(path)


def main(argv: Sequence[str] | None = None) -> int:
    a = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    a.add_argument("candidates", type=Path, help="sweep.py's candidates JSON of the runs")
    a.add_argument("out", type=Path, help="the set's JSON")
    a.add_argument("--runs", type=Path, action="append", required=True,
                   help="a sweep_judge output directory with labels.json; repeatable")  # fmt: skip
    a.add_argument("--data", type=Path, required=True, help="the build's index and store")
    a.add_argument("--intentional", type=Path, help="a sweep report (F9: development only)")
    a.add_argument("--hand", type=Path, help="a hand read of more copies-layer pairs")
    a.add_argument("--repo", type=Path, help="the local repository of private candidates")
    a.add_argument("--seed", type=int, default=SEED)
    args = a.parse_args(argv)
    doc = json.loads(args.candidates.read_bytes())
    out = args.out
    if doc["target"].get("private"):
        out = private_out("prompt_set", private_root("prompt_set", args.repo, sends=False), out)
    inputs = [args.candidates]
    sources: list[list[Labelled]] = []
    for run in args.runs:
        files = [run / n for n in ("labels.json", "keys.json", "calls.json")]
        inputs += files
        labels, keys, calls = (json.loads(f.read_bytes()) for f in files)
        sources.append(run_pairs(run.name, labels, keys, (c["pair"] for c in calls)))
    if args.hand:
        inputs.append(args.hand)
        hand = json.loads(args.hand.read_bytes())["pairs"]
        sources.append([Labelled(h["new"], h["match"], "copies", h["worth"], f"hand/{i}")
                        for i, h in enumerate(hand, 1)])  # fmt: skip
    groups: list[frozenset[str]] = []
    if args.intentional:
        inputs.append(args.intentional)
        groups = intentional_copy_groups(json.loads(args.intentional.read_bytes()))
    pairs = pool(sources)
    with existing_store(args.data) as store:
        store.use_build(doc["build"])
        units = store.get_units({i for p in pairs for i in (p.new, p.match)})
    missing = {i for p in pairs for i in (p.new, p.match)} - units.keys()
    if missing:
        sys.exit(f"prompt_set: {len(missing)} units not in build {doc['build']}")
    pairs = [replace(p, form=form_of(p, units)) for p in pairs]
    rows = set_rows(split(pairs, groups, args.seed), units)
    done, unknown, right = baseline_delivered(rows)
    print(f"prompt_set: of {right} held-out right pairs, the sweep runs' p1 already delivered "
          f"{done} ({unknown} hand reads unknown)", file=sys.stderr)  # fmt: skip
    write_json(out, {
        "target": doc["target"], "commit": doc["commit"], "build": doc["build"],
        "seed": args.seed, "inputs": {_name(p): _sha(p) for p in inputs}, "pairs": rows,
    })  # fmt: skip
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
