"""Generates the inline-fragment set (B2): each case asks a model for a new function, in another
file of a donor function's module, that needs the donor's behaviour and writes it inline among
its own statements, as a coding agent copying existing logic would.

    uv run python -m experiments.fragment_inline [--version V] [--count N] [--seed S]
        [--backend B] [--model M] [--limit N] [--jobs J] [--out DIR]

It writes `datasets/fragments-inline-v<V>/` (`dataset.json` and one patch per case) in the
runner's format (`experiments/README.md`). The model calls, the cache and failed calls work
as in `reimplement` (its `Cache`, under `.cache/fragments-inline-v<V>/<backend>/<model>/`): a
failed call writes nothing and exits non-zero, and `--limit` needs `--out`.

The rules:

1. A **donor** is a function unit under the source roots that passes the F4 filter of the
   built-in `v0` config, has `MIN_STATEMENTS` to `MAX_STATEMENTS` statements, holds no
   sub-block that passes F4 (so the copy lines up with no unit of the donor), and has a
   normalised fingerprint no other indexed function shares. `--count` donors are drawn as
   `select_seeds.select` draws seeds: round robin over modules, then size band and kind.
2. The **host** is another file of the donor's module, as `reimplement.neighbour` picks it.
3. One blind call sees the host file and the donor's code, and answers with a new function's
   name, its purpose in one sentence, its imports and its code (prompt `PROMPTS[V]`). The
   function is appended to the host, as in `reimplement.append`; `planted_unit` finds it.
4. The **copied run** is found by token alignment: tokens are compared with identifiers as one
   kind and literals by type (`_key`), so renames still align. A statement of the new
   function is copied when at least `COPIED` of its tokens align to the donor's; the run is
   the longest stretch of consecutive copied statements (the parser's flat statement list).
   `planted` is the run's lines, `original` the donor's lines its aligned tokens cover.
5. A case is **rejected**, and counted under its reason in `rejected`, when: the answer has no
   function unit (`no_unit`); it names the donor, a top-level function (`calls_donor`; a
   method's name is too common to test); its run is under `MIN_RUN` statements (`short_run`);
   or the run is the whole function, with no statement of its own (`whole_function`).

`similarity` is the ratio of matching raw tokens between donor and new function (as in
`reimplement`), and `sub_blocks` the sub-blocks that pass F4 inside `planted` after the patch.
A changed prompt, rule or default is a new version.
"""

import argparse
import difflib
import functools
import re
import sys
from collections import Counter
from collections.abc import Callable, Sequence
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

from experiments import llm
from experiments.common import (
    SEED,
    load_target_units,
    provenance,
    unified_patch,
    write_dataset,
)
from experiments.reimplement import (
    CACHE,
    Cache,
    append,
    ask_answer,
    files_by_module,
    neighbour,
    planted_unit,
    similarity,
)
from experiments.select_seeds import Seed, band, candidates, kind, select
from experiments.target import HONO
from yotadiff import pipeline
from yotadiff.model import (
    Config,
    Level,
    LineRange,
    Token,
    TokenKind,
    Unit,
    module_of,
)
from yotadiff.ports import Parser
from yotadiff.stages.prepare import prepare

VERSION = 1
COUNT = 120
CONFIG_VERSION = "v0"
MIN_STATEMENTS, MAX_STATEMENTS = 5, 15
MIN_RUN = 5  # the window size: a shorter run is not what this set tests
COPIED = 0.8
JOBS = 4
DATASETS = Path(__file__).parent / "datasets"

INLINE_SYSTEM_V1 = """\
You are a coding agent adding one function to a TypeScript codebase, the hono web framework. \
You are shown the file the function goes into and an existing function from elsewhere in the \
codebase. Write a new function for this file that does something the file plausibly needs, \
and whose work includes what the existing function does, with other statements of its own \
before or after that part. Write that part inline, as an engineer who copies the existing \
code and adapts it: keep its statements and their order, and rename only what the new context \
requires. Do not call, import or mention the existing function. Fit the file's style. Answer \
with the new function's name, one sentence on what it is for, the import lines it needs that \
the file does not already have (if any), and its code: one top-level declaration (a `function` \
declaration, or a `const` bound to an arrow function)."""

INLINE_SCHEMA: dict[str, object] = {
    "type": "object",
    "properties": {
        "name": {"type": "string"},
        "purpose": {"type": "string"},
        "imports": {"type": "array", "items": {"type": "string"}},
        "code": {"type": "string"},
    },
    "required": ["name", "purpose", "imports", "code"],
    "additionalProperties": False,
}

PROMPTS = {1: INLINE_SYSTEM_V1}  # a version, once used, never changes


class RejectedError(ValueError):
    """An answer the rules drop; `reason` is the key it is counted under."""

    def __init__(self, reason: str, detail: str = "") -> None:
        super().__init__(f"{reason}: {detail}" if detail else reason)
        self.reason = reason


def donors(units: Sequence[Unit], config: Config) -> list[Unit]:
    """The donor pool (rule 1), before the draw."""
    blocks = [u for u in prepare(units, config) if u.level is Level.BLOCK]
    return [
        u
        for u in candidates(units, config)
        if MIN_STATEMENTS <= len(u.statements) <= MAX_STATEMENTS
        and not any(b.file == u.file and u.lines.contains(b.lines) for b in blocks)
    ]


def as_seed(unit: Unit, config: Config) -> Seed:
    module = module_of(unit.file, config.source_roots)
    return Seed(unit.id, unit.file, module, band(unit), kind(unit), unit.exported)


def inline_prompt(path: str, source: str, donor: Unit) -> str:
    return (
        f"The file `{path}`:\n\n```ts\n{source}\n```\n\nThe existing function, in "
        f"`{donor.file}`:\n\n```ts\n{donor.code}\n```\n\nAdd the new function to `{path}`.\n"
    )


def _key(t: Token) -> str:
    """A token as alignment compares it: literals as `prepare` abstracts them, but every
    identifier alike (`prepare` numbers them by first use, which a rename shifts)."""
    if t.kind is TokenKind.IDENTIFIER:
        return "ID"
    if t.kind is TokenKind.LITERAL:
        return (t.literal_type or "literal").upper()
    return t.text


def _line(unit: Unit, offset: int) -> int:
    return unit.lines.start + unit.code.count("\n", 0, offset)


def copied_run(donor: Unit, new: Unit) -> tuple[LineRange, LineRange, int] | None:
    """The copied run (rule 4): its lines in `new`, the donor lines it aligns to, and its
    statement count. None when no statement of `new` is copied."""
    match = difflib.SequenceMatcher(
        None, [_key(t) for t in donor.tokens], [_key(t) for t in new.tokens], autojunk=False
    )
    to_donor = {
        j + k: i + k for i, j, n in match.get_matching_blocks() for k in range(n)
    }  # new token index -> donor token index

    tokens = [
        [k for k, t in enumerate(new.tokens) if s.start <= t.start and t.end <= s.end]
        for s in new.statements
    ]  # each statement's token indices
    copied = [bool(ts) and sum(k in to_donor for k in ts) >= COPIED * len(ts) for ts in tokens]
    best, start = (0, 0), None
    for k, c in enumerate([*copied, False]):
        if c and start is None:
            start = k
        elif not c and start is not None:
            best, start = max(best, (k - start, start)), None
    size, first = best
    if size == 0:
        return None
    run = new.statements[first : first + size]
    aligned = [
        donor.tokens[to_donor[k]].start
        for ts in tokens[first : first + size]
        for k in ts
        if k in to_donor
    ]
    planted = LineRange(run[0].lines.start, max(s.lines.end for s in run))
    original = LineRange(_line(donor, min(aligned)), _line(donor, max(aligned)))
    return planted, original, size


def names_donor(donor: Unit, new: Unit, imports: Sequence[str]) -> bool:
    """Whether the answer names a top-level donor function (rule 5)."""
    if "." in donor.symbol:
        return False
    word = re.compile(rf"\b{re.escape(donor.symbol)}\b")
    return any(
        t.kind is TokenKind.IDENTIFIER and t.text == donor.symbol for t in new.tokens
    ) or any(word.search(i) for i in imports)


def make_case(
    donor: Unit, path: str, read: Callable[[str], str], ask: llm.Ask, parser: Parser,
    cache: Cache, version: int, config: Config,
) -> tuple[dict[str, Any], str]:  # fmt: skip
    """The case entry and patch text for one donor going into the file at `path`. Raises
    `RejectedError` (rule 5) and `LlmError` when the call fails."""
    system, source = PROMPTS[version], read(path)
    prompt = inline_prompt(path, source, donor)
    got = cache.get_or(
        donor.id,
        "inline",
        f"{system}\0{prompt}",
        lambda: {"host": path, **ask_answer(ask, system, prompt, INLINE_SCHEMA)},
    )
    answer = got["answer"]
    text, appended = append(source, answer["imports"], answer["code"])
    new = planted_unit(parser, path, text, appended, answer["name"])
    if new is None:
        raise RejectedError("no_unit", f"{answer['name']!r} in lines {appended.to_list()}")
    if names_donor(donor, new, answer["imports"]):
        raise RejectedError("calls_donor", donor.symbol)
    found = copied_run(donor, new)
    planted, original, size = found or (None, None, 0)
    if planted is None or original is None or size < MIN_RUN:
        raise RejectedError("short_run", f"{size} statements")
    if size == len(new.statements):
        raise RejectedError("whole_function", f"{size} statements")
    after = [u for u in prepare(parser.parse(path, text), config) if u.level is Level.BLOCK]
    entry = {
        "original": {"file": donor.file, "lines": original.to_list()},
        "planted": {"file": path, "lines": planted.to_list()},
        "statements": size,
        "sub_blocks": sum(planted.contains(u.lines) for u in after),
        "donor": donor.ref.to_dict(),
        "donor_statements": len(donor.statements),
        "function": new.ref.to_dict(),
        "function_statements": len(new.statements),
        "module": module_of(donor.file, config.source_roots),
        "band": band(donor),
        "kind": kind(donor),
        "name": answer["name"],
        "purpose": answer["purpose"],
        "similarity": similarity(donor, new),
        "model": got["model"],
    }
    return entry, unified_patch(path, source, text)


def generate(
    units: Sequence[Unit], read: Callable[[str], str], ask: llm.Ask, parser: Parser,
    config: Config, count: int = COUNT, rng_seed: int = SEED, cache: Cache | None = None,
    jobs: int = 1, version: int = VERSION, limit: int | None = None,
) -> tuple[dict[str, object], dict[str, str]]:  # fmt: skip
    """The dataset document and its patches by relative path."""
    cache = cache or Cache(None)
    read = functools.cache(read)
    pool = donors(units, config)
    drawn = select(pool, count, rng_seed, config)[:limit]
    module_files = files_by_module(units, config)

    def line_count(path: str) -> int:
        return len(read(path).splitlines())

    failed: list[dict[str, str]] = []
    plans: list[tuple[Unit, str]] = []
    for d in drawn:
        host = neighbour(as_seed(d, config), module_files, line_count, rng_seed)
        if host is None:
            failed.append({"donor": d.id, "reason": "no_host"})
        else:
            plans.append((d, host))

    def run(plan: tuple[Unit, str]) -> tuple[dict[str, Any], str] | Exception:
        try:
            return make_case(*plan, read, ask, parser, cache, version, config)
        except (ValueError, KeyError, llm.LlmError) as e:
            return e

    with ThreadPoolExecutor(max_workers=max(1, jobs)) as workers:
        results = list(workers.map(run, plans))
    cases: list[dict[str, Any]] = []
    patches: dict[str, str] = {}
    calls: list[str] = []
    for (donor, _), result in zip(plans, results, strict=True):
        if isinstance(result, llm.LlmError):
            calls.append(f"{donor.id}: {result}")
        elif isinstance(result, Exception):
            reason = result.reason if isinstance(result, RejectedError) else "error"
            failed.append({"donor": donor.id, "reason": reason, "detail": str(result)})
        else:
            entry, patch = result
            cid = f"i{len(cases) + 1:03d}"
            patches[f"patches/{cid}.patch"] = patch
            cases.append({"id": cid, "patch": f"patches/{cid}.patch", **entry})
    if calls:  # the answers that came are cached; a rerun retries only these
        raise llm.LlmError(f"{len(calls)} model call(s) failed:\n" + "\n".join(calls))
    doc = {
        **provenance(
            "fragments-inline", version, "experiments/fragment_inline.py", rng_seed, count, config
        ),
        "donor_pool": len(pool),
        "drawn": len(drawn),
        "models": sorted({c["model"] for c in cases}),
        "rejected": dict(sorted(Counter(f["reason"] for f in failed).items())),
        "count": len(cases),
        "failed": failed,
        "cases": cases,
    }
    return doc, patches


def main() -> None:
    args = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    args.add_argument("--count", type=int, default=COUNT, help="donors to draw")
    args.add_argument("--seed", type=int, default=SEED)
    args.add_argument("--limit", type=int, help="only the first N donors drawn (a trial run)")
    args.add_argument("--jobs", type=int, default=JOBS)
    args.add_argument("--backend", choices=llm.BACKENDS, default="cli")
    args.add_argument("--model", help="the backend's model name (default: llm.DEFAULT_MODEL)")
    args.add_argument("--version", type=int, choices=sorted(PROMPTS), default=VERSION)
    args.add_argument("--out", type=Path, help="default: datasets/fragments-inline-v<version>")
    a = args.parse_args()
    if a.limit and not a.out:
        args.error("--limit needs --out, so a trial run never replaces a committed dataset")
    out = a.out or DATASETS / f"fragments-inline-v{a.version}"
    config = Config(CONFIG_VERSION)
    repo, units = load_target_units(config)
    ask, model = llm.make_ask(a.backend, a.model)
    try:
        doc, patches = generate(
            units,
            lambda p: repo.read_file(HONO.commit, p),
            ask,
            pipeline.make_parser(),
            config,
            count=a.count,
            rng_seed=a.seed,
            cache=Cache(CACHE / f"fragments-inline-v{a.version}" / a.backend / model),
            jobs=a.jobs,
            version=a.version,
            limit=a.limit,
        )
    except llm.LlmError as e:
        sys.exit(f"{e}\nNothing written; rerun to retry the failed calls.")
    write_dataset(out, {**doc, "backend": a.backend}, patches)
    print(f"{len(patches)} cases, {doc['rejected']} rejected -> {out}")


if __name__ == "__main__":
    main()
