"""Generates the synthetic partial-clone set (A10): each case lifts a sub-block out of one
target function and plants it inside an unrelated function, then records both ranges.

    uv run python -m experiments.partial_clones [--count N] [--seed S]

It writes `datasets/partial-v<VERSION>/` (`dataset.json` and one patch per case), in the
runner's format (`experiments/README.md`). A **donor** is a loop or `if` sub-block that passes
the F4 filter of the built-in `v0` config and whose normalised fingerprint no other sub-block
shares. A **host** is a function that passes F4, in another module (F14 fallback), whose first
statement is a simple statement ending its line. The donor's code, re-indented, goes in right
after that statement. Donors are drawn round robin over modules with a fixed seed, and each
host is used once. A changed rule or default is a new `VERSION`.
"""

import argparse
import difflib
import functools
import random
from collections import defaultdict
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path

from experiments.common import (
    SEED,
    load_target_units,
    provenance,
    round_robin,
    under_roots,
    unique_by_fingerprint,
)
from experiments.target import HONO
from yotadiff.adapters.files import write_json
from yotadiff.model import Config, Level, LineRange, Unit, module_of
from yotadiff.stages.prepare import prepare

VERSION = 1
COUNT = 100
CONFIG_VERSION = "v0"
OUT = Path(__file__).parent / "datasets" / f"partial-v{VERSION}"

# Sub-blocks that are whole statements on their own (an `else`, `case`, `catch` or bare
# `try` body is not), so the lifted code still parses where it lands.
DONOR_KINDS = frozenset({"for", "while", "do", "if"})
# Statement-node kinds that are the header of a compound statement, or an arrow's
# expression body: inserting after one would split the statement.
_NOT_SIMPLE = frozenset({"if_statement", "for_statement", "for_in_statement", "while_statement",
                         "do_statement", "switch_statement", "catch_clause", "switch_case",
                         "switch_default", "expression"})  # fmt: skip
Host = tuple[Unit, int]  # a host function and its insertion line


def block_kind(unit: Unit) -> str:
    """The kind in a sub-block's symbol, e.g. `for` in `Router.add.for@2`."""
    return unit.symbol.rsplit(".", 1)[-1].split("@")[0]


def donors(units: Sequence[Unit], config: Config) -> list[Unit]:
    """Loop and `if` sub-blocks under the source roots that pass F4, with a unique
    fingerprint among all sub-blocks that pass it."""
    blocks = unique_by_fingerprint([u for u in units if u.level is Level.BLOCK])
    return [
        u
        for u in blocks
        if block_kind(u) in DONOR_KINDS and under_roots(u.file, config.source_roots)
    ]


def insertion_line(host: Unit) -> int | None:
    """The file line after which code can go in `host`: the end of its first statement, when
    that is a simple statement on a later line than the function's start and nothing follows
    it on its last line. Otherwise None."""
    if not host.statements:
        return None
    first = host.statements[0]
    eol = host.code.find("\n", first.end)
    rest = host.code[first.end : eol if eol >= 0 else len(host.code)]
    if first.kind in _NOT_SIMPLE or first.lines.start == host.lines.start or rest.strip():
        return None
    return first.lines.end


def hosts(units: Sequence[Unit], config: Config) -> list[Host]:
    """Function units under the source roots that pass F4 and have an insertion line, each
    with that line."""
    found = (
        (u, insertion_line(u))
        for u in units
        if u.level is Level.FUNCTION and under_roots(u.file, config.source_roots)
    )
    return [(u, line) for u, line in found if line is not None]


def _indent(line: str) -> str:
    return line[: len(line) - len(line.lstrip())]


def plant(donor: Unit, donor_source: str, after: int, host_source: str) -> tuple[str, LineRange]:
    """The host file with the donor's code re-indented to the line `after` (the host's
    insertion line) and inserted after it, and the lines the donor's code takes in the
    result. The planted lines take the line ending of the host's insertion line (CRLF or LF)."""
    lines = host_source.splitlines(keepends=True)
    base = _indent(donor_source.splitlines()[donor.lines.start - 1])
    to = _indent(lines[after - 1])
    eol = "\r\n" if lines[after - 1].endswith("\r\n") else "\n"
    planted = [
        to + (s.removeprefix(base) if s.startswith(base) else s.lstrip()) if s.strip() else ""
        for s in donor.code.replace("\r\n", "\n").split("\n")
    ]
    text = "".join(lines[:after]) + "".join(s + eol for s in planted) + "".join(lines[after:])
    return text, LineRange(after + 1, after + len(planted))


def unified_patch(path: str, old: str, new: str) -> str:
    """A unified diff of one file that `git apply` takes, marking a missing final newline."""
    out = []
    for line in difflib.unified_diff(
        old.splitlines(keepends=True), new.splitlines(keepends=True), f"a/{path}", f"b/{path}"
    ):
        out.append(line if line.endswith("\n") else line + "\n\\ No newline at end of file\n")
    return "".join(out)


def pick(
    donor_pool: Sequence[Unit], host_pool: Sequence[Host], count: int, seed: int, config: Config
) -> list[tuple[Unit, Host]]:
    """Up to `count` (donor, host) pairs: donors round robin over their modules, each with
    the next unused host from another module, all shuffled with `seed`."""
    rng = random.Random(seed)
    by_module: dict[str, list[Unit]] = defaultdict(list)
    for u in sorted(donor_pool, key=lambda u: u.id):
        by_module[module_of(u.file, config.source_roots)].append(u)
    queue = round_robin([by_module[m] for m in sorted(by_module)], rng)
    free = sorted(host_pool, key=lambda h: h[0].id)
    rng.shuffle(free)
    pairs: list[tuple[Unit, Host]] = []
    for donor in queue:
        if len(pairs) >= count:
            break
        module = module_of(donor.file, config.source_roots)
        host = next((h for h in free if module_of(h[0].file, config.source_roots) != module), None)
        if host is not None:
            free.remove(host)
            pairs.append((donor, host))
    return pairs


def generate(
    units: Sequence[Unit], read: Callable[[str], str], count: int, seed: int, config: Config
) -> tuple[dict[str, object], dict[str, str]]:
    """The dataset document and its patches by relative path, from the parsed units of the
    target commit and a reader of its files (each file read once)."""
    read = functools.cache(read)  # one file can give several donors, or a donor and a host
    prepared = prepare(units, config)
    donor_pool, host_pool = donors(prepared, config), hosts(prepared, config)
    cases, patches = [], {}
    pairs = pick(donor_pool, host_pool, count, seed, config)
    for n, (donor, (host, after)) in enumerate(pairs, 1):
        source = read(host.file)
        text, planted = plant(donor, read(donor.file), after, source)
        name = f"patches/p{n:03d}.patch"
        patches[name] = unified_patch(host.file, source, text)
        cases.append(
            {
                "id": f"p{n:03d}",
                "patch": name,
                "original": {"file": donor.file, "lines": donor.lines.to_list()},
                "planted": {"file": host.file, "lines": planted.to_list()},
                "donor": donor.symbol,
                "host": host.ref.to_dict(),
                "kind": block_kind(donor),
                "statements": len(donor.statements),
            }
        )
    doc = {
        **provenance("partial", VERSION, "experiments/partial_clones.py", seed, count, config),
        "donors": len(donor_pool),
        "hosts": len(host_pool),
        "count": len(cases),
        "cases": cases,
    }
    return doc, patches


def write(out: Path, doc: Mapping[str, object], patches: Mapping[str, str]) -> None:
    (out / "patches").mkdir(parents=True, exist_ok=True)
    for name, text in patches.items():
        (out / name).write_text(text, encoding="utf-8", newline="")
    write_json(out / "dataset.json", doc)


def main() -> None:
    args = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    args.add_argument("--count", type=int, default=COUNT)
    args.add_argument("--seed", type=int, default=SEED)
    a = args.parse_args()
    config = Config(CONFIG_VERSION)
    repo, units = load_target_units(config)
    doc, patches = generate(
        units, lambda p: repo.read_file(HONO.commit, p), a.count, a.seed, config
    )
    write(OUT, doc, patches)
    print(f"{doc['count']} cases ({doc['donors']} donors, {doc['hosts']} hosts) -> {OUT}")


if __name__ == "__main__":
    main()
