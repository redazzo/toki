"""Generates the synthetic partial-clone set (A10): each case lifts a sub-block out of one
target function and plants it inside an unrelated function, then records both ranges.

    uv run python -m experiments.partial_clones [--count N] [--seed S] [--target toki]

It writes `datasets/partial-v<VERSION>/` for hono (TypeScript), or
`datasets/partial-toki-v<VERSION>/` for toki's own code (Python), each `dataset.json` and one
patch per case, in the runner's format (`experiments/README.md`). A **donor** is a loop or
`if` sub-block (Python: also `with`, not `elif`) that passes the F4 filter of the target's
config (hono: the built-in `v0`; toki: `configs/v3-toki.toml`) and whose normalised
fingerprint no other sub-block shares. A **host** is a function that passes F4, in another
module (F14 fallback), whose first statement is a simple statement ending its line (Python:
also starting it, on one line, so the planted code takes its indent). The donor's code,
re-indented, goes in right after that statement. Donors are drawn round robin over modules
with a fixed seed, and each host is used once. A changed rule or default is a new `VERSION`.
"""

import argparse
import functools
import random
from collections import defaultdict
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path

from experiments.common import (
    SEED,
    load_target_units,
    provenance,
    round_robin,
    under_roots,
    unified_patch,
    unique_by_fingerprint,
    write_dataset,
)
from experiments.target import HONO, TOKI, TOKI_CONFIG, Target
from toki.adapters.files import load_config
from toki.model import Config, Level, LineRange, Unit, module_of
from toki.stages.prepare import prepare

VERSION = 1
COUNT = 100
CONFIG_VERSION = "v0"
DATASETS = Path(__file__).parent / "datasets"

# Sub-blocks that are whole statements on their own (an `else`, `case`, `catch` or bare
# `try` body is not), so the lifted code still parses where it lands.
DONOR_KINDS = frozenset({"for", "while", "do", "if"})
# Statement-node kinds that are the header of a compound statement, or an arrow's
# expression body: inserting after one would split the statement.
NOT_SIMPLE = frozenset({"if_statement", "for_statement", "for_in_statement", "while_statement",
                         "do_statement", "switch_statement", "catch_clause", "switch_case",
                         "switch_default", "expression"})  # fmt: skip
Host = tuple[Unit, int]  # a host function and its insertion line


@dataclass(frozen=True, slots=True)
class Language:
    """What a grammar changes in the rules."""

    donor_kinds: frozenset[str]  # sub-block kinds that are whole statements
    not_simple: frozenset[str]  # statement kinds a host's first statement must not be
    # The host's first statement must start its line and end on it (Python, where the
    # planted code takes that line's indent, so it must be the body's).
    whole_line: bool = False
    # Kinds of a donor's first statement that make it no whole statement (Python's `elif`).
    not_donor_heads: frozenset[str] = frozenset()


TYPESCRIPT = Language(DONOR_KINDS, NOT_SIMPLE)
PYTHON = Language(
    frozenset({"for", "while", "if", "with"}),  # a `try` sub-block has no `except`
    frozenset({"if_statement", "elif_clause", "for_statement", "while_statement",
               "with_statement", "match_statement", "case_clause", "except_clause",
               "function_definition", "class_definition", "decorated_definition"}),
    whole_line=True,
    not_donor_heads=frozenset({"elif_clause"}),
)  # fmt: skip


@dataclass(frozen=True, slots=True)
class Plan:
    """A target's dataset: its name, the target, its grammar's rules and its config."""

    name: str
    target: Target
    language: Language
    config: Callable[[], Config]

    @property
    def out(self) -> Path:
        return DATASETS / f"{self.name}-v{VERSION}"


PLANS = {
    "hono": Plan("partial", HONO, TYPESCRIPT, lambda: Config(CONFIG_VERSION)),
    "toki": Plan("partial-toki", TOKI, PYTHON, lambda: load_config(TOKI_CONFIG)),
}


def block_kind(unit: Unit) -> str:
    """The kind in a sub-block's symbol, e.g. `for` in `Router.add.for@2`."""
    return unit.symbol.rsplit(".", 1)[-1].split("@")[0]


def donors(units: Sequence[Unit], config: Config, language: Language = TYPESCRIPT) -> list[Unit]:
    """Sub-blocks of the donor kinds under the source roots that pass F4, with a unique
    fingerprint among all sub-blocks that pass it."""
    blocks = unique_by_fingerprint([u for u in units if u.level is Level.BLOCK])
    return [
        u
        for u in blocks
        if block_kind(u) in language.donor_kinds
        and not (u.statements and u.statements[0].kind in language.not_donor_heads)
        and under_roots(u.file, config.source_roots)
    ]


def insertion_line(host: Unit, language: Language = TYPESCRIPT) -> int | None:
    """The file line after which code can go in `host`: the end of its first statement, when
    that is a simple statement on a later line than the function's start and nothing follows
    it on its last line (and, for a `whole_line` language, nothing precedes it on its first,
    which is its last). Otherwise None."""
    if not host.statements:
        return None
    first = host.statements[0]
    eol = host.code.find("\n", first.end)
    rest = host.code[first.end : eol if eol >= 0 else len(host.code)]
    if first.kind in language.not_simple or first.lines.start == host.lines.start or rest.strip():
        return None
    if language.whole_line:
        before = host.code[host.code.rfind("\n", 0, first.start) + 1 : first.start]
        if before.strip() or first.lines.start != first.lines.end:
            return None
    return first.lines.end


def hosts(units: Sequence[Unit], config: Config, language: Language = TYPESCRIPT) -> list[Host]:
    """Function units under the source roots that pass F4 and have an insertion line, each
    with that line."""
    found = (
        (u, insertion_line(u, language))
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
    units: Sequence[Unit], read: Callable[[str], str], count: int, seed: int, config: Config,
    plan: Plan = PLANS["hono"],
) -> tuple[dict[str, object], dict[str, str]]:  # fmt: skip
    """The dataset document and its patches by relative path, from the parsed units of the
    target commit and a reader of its files (each file read once)."""
    read = functools.cache(read)  # one file can give several donors, or a donor and a host
    prepared = prepare(units, config)
    language = plan.language
    donor_pool, host_pool = donors(prepared, config, language), hosts(prepared, config, language)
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
        **provenance(
            plan.name, VERSION, "experiments/partial_clones.py", seed, count, config, plan.target
        ),
        "donors": len(donor_pool),
        "hosts": len(host_pool),
        "count": len(cases),
        "cases": cases,
    }
    return doc, patches


def main() -> None:
    args = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    args.add_argument("--count", type=int, default=COUNT)
    args.add_argument("--seed", type=int, default=SEED)
    args.add_argument("--target", choices=sorted(PLANS), default="hono")
    a = args.parse_args()
    plan = PLANS[a.target]
    config = plan.config()
    repo, units = load_target_units(config, plan.target)
    doc, patches = generate(
        units, lambda p: repo.read_file(plan.target.commit, p), a.count, a.seed, config, plan
    )
    write_dataset(plan.out, doc, patches)
    print(f"{doc['count']} cases ({doc['donors']} donors, {doc['hosts']} hosts) -> {plan.out}")


if __name__ == "__main__":
    main()
