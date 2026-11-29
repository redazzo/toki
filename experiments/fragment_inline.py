"""Generates the inline-fragment set (B2): each case asks a model for a new function, in another
file of a donor function's module, that needs the donor's behaviour and writes it inline among
its own statements, as a coding agent copying existing logic would.

    uv run python -m experiments.fragment_inline [--version V] [--count N] [--seed S]
        [--backend B] [--model M] [--limit N] [--jobs J] [--review FILE] [--out DIR]

It writes `datasets/fragments-inline-v<V>/` (`dataset.json` and one patch per case) in the
runner's format (`experiments/README.md`). The model calls, the cache and failed calls work
as in `reimplement` (its `Cache`, under `.cache/fragments-inline-v<V>/<backend>/<model>/`): a
failed call writes nothing and exits non-zero, and `--limit` (1 or more) needs `--out`.

The rules:

1. A **donor** is a function unit under the source roots that passes the F4 filter of the
   built-in `v0` config, has `MIN_STATEMENTS` to `MAX_STATEMENTS` statements, and has a
   normalised fingerprint no other indexed function shares. It may hold a sub-block that
   passes F4, which block search can match alone; `sub_blocks` counts them in the copy.
   `--count` donors are drawn as `select_seeds.select` draws seeds: round robin over
   modules, then size band and kind.
2. The **host** is another file of the donor's module, as `reimplement.neighbour` picks it.
3. One blind call sees the host file and the donor's code, and answers with a new function's
   name, its purpose in one sentence, its imports and its code (prompt `PROMPTS[V]`). The
   function is appended to the host, as in `reimplement.append`; `planted_unit` finds it.
4. The **copied run** is found by token alignment: tokens are compared with identifiers as one
   kind and literals by type (`_key`), so renames still align. A statement of the new
   function is copied when at least `COPIED` of its tokens align to the donor's. The run is
   the stretch of the parser's flat statement list with the most copied statements, where
   at most `GAP` uncopied statements lie between two copied ones (an edit inside the copy);
   its size is its copied statements, `edited` its others. `planted` is the run's lines,
   `original` the donor's lines its aligned tokens cover, each through the braces that close
   a block opened inside it (no statement holds that `}`).
5. A case is **rejected**, and counted under its reason in `rejected`, when: the answer has no
   function unit (`no_unit`); it uses the name of the donor, a top-level function
   (`calls_donor`: the new function takes the name, an import binds it, or the code uses it
   as a free name; a property, an object key and a name the code declares itself do not
   count, and a method's name is too common to test); a comment names that donor
   (`mentions_donor`); its run is under `MIN_RUN` statements (`short_run`); or the run spans
   the whole function, with no statement of its own before or after it (`whole_function`).
   A donor whose module has no other file is counted as `no_host`, and an answer that lacks
   a key or breaks a rule's assumptions as `error`.
6. A case the review drops (it does not make sense in its host) is counted as `review`: the
   `--review` file is a JSON object from donor id to the reason, applied before cases are
   numbered, so the cache and that file rebuild the frozen set.
7. Each kept case gets a `part`, drawn by `--seed` (`parts`): `in_sample` (`IN_SAMPLE`
   cases, for drafting a prompt), `labels` (`LABELS`, hand-labelled before any verdict on
   them is read) and `held_out` (the rest, at least `HELD_OUT`). Cases with and without a
   sub-block are spread over the parts in proportion. With fewer than all three sizes kept,
   the first two shrink to `SHORT_PARTS`; with fewer than those and `HELD_OUT`, it fails.
   A trial run (`--limit`) draws no parts.

`similarity` is the ratio of matching raw tokens between donor and new function (as in
`reimplement`), `sub_blocks` the sub-blocks that pass F4 inside `planted` after the patch, and
`method` whether the donor is a method or constructor (its body may use `this`).
A changed prompt, rule or default is a new version.
"""

import argparse
import difflib
import functools
import json
import random
import re
import sys
from collections import Counter
from collections.abc import Callable, Mapping, Sequence
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any, NamedTuple

from experiments import llm
from experiments.common import (
    SEED,
    load_target_units,
    provenance,
    unified_patch,
    write_dataset,
)
from experiments.fragment_edits import _bind, _entries, declared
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

VERSION = 2
COUNT = 196  # the whole donor pool at the pinned commit
CONFIG_VERSION = "v0"
MIN_STATEMENTS, MAX_STATEMENTS = 5, 15
MIN_RUN = 5  # the window size: a shorter run is not what this set tests
COPIED = 0.8
GAP = 1  # uncopied statements allowed between two copied ones in a run (v2)
JOBS = 4
IN_SAMPLE, LABELS, HELD_OUT = 30, 50, 60
SHORT_PARTS = (20, 40)  # IN_SAMPLE and LABELS when fewer than all three sizes are kept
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

# v2: v1 nested many copies in a local function or callback (the 2026-11-29 v1 log entry).
INLINE_SYSTEM_V2 = INLINE_SYSTEM_V1.replace(
    "rename only what the new context requires. ",
    "rename only what the new context requires. Put those statements directly in the new "
    "function's body, among its own statements: not inside a local function, an arrow "
    "function or a callback you add around them. ",
)

PROMPTS = {1: INLINE_SYSTEM_V1, 2: INLINE_SYSTEM_V2}  # a version, once used, never changes


class RejectedError(ValueError):
    """An answer the rules drop; `reason` is the key it is counted under."""

    def __init__(self, reason: str, detail: str) -> None:
        super().__init__(detail)
        self.reason = reason


def is_method(unit: Unit) -> bool:
    """Whether a function unit is a method or constructor (its symbol is `Class.name`)."""
    return "." in unit.symbol


def donors(units: Sequence[Unit], config: Config) -> list[Unit]:
    """The donor pool (rule 1), before the draw."""
    return [
        u
        for u in candidates(units, config)
        if MIN_STATEMENTS <= len(u.statements) <= MAX_STATEMENTS
    ]


def as_seed(unit: Unit, config: Config) -> Seed:
    module = module_of(unit.file, config.source_roots)
    return Seed(unit.id, unit.file, module, band(unit), kind(unit), unit.exported)


def parts(cases: Sequence[dict[str, Any]], rng_seed: int) -> dict[str, str]:
    """Each case id's part (rule 7)."""
    n = len(cases)
    sizes = (IN_SAMPLE, LABELS) if n >= IN_SAMPLE + LABELS + HELD_OUT else SHORT_PARTS
    if n < sum(sizes) + HELD_OUT:
        raise ValueError(f"{n} cases kept, under the {sum(sizes) + HELD_OUT} the parts need")
    rng = random.Random(rng_seed)
    ranked: list[tuple[float, str]] = []
    for clean in (True, False):  # each stratum shuffled, then merged by rank within it
        ids = sorted(c["id"] for c in cases if (c["sub_blocks"] == 0) is clean)
        rng.shuffle(ids)
        ranked += [((i + 0.5) / len(ids), cid) for i, cid in enumerate(ids)]
    order = [cid for _, cid in sorted(ranked)]
    names = ["in_sample"] * sizes[0] + ["labels"] * sizes[1]
    return {cid: names[i] if i < len(names) else "held_out" for i, cid in enumerate(order)}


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


def _closed(unit: Unit, first: int, last: int) -> LineRange:
    """The lines of the tokens `first` to `last` of `unit`, taken through the braces right
    after them that close a block opened among them."""
    ts, depth = unit.tokens, 0
    start = _line(unit, ts[first].start)
    for t in ts[first : last + 1]:
        if t.kind is TokenKind.OTHER and t.text in ("{", "${"):
            depth += 1
        elif t.kind is TokenKind.OTHER and t.text == "}":
            depth = max(0, depth - 1)  # one that closes a block opened before `first`
    while depth and last + 1 < len(ts) and ts[last + 1].text == "}":
        last, depth = last + 1, depth - 1
    return LineRange(start, _line(unit, ts[last].end - 1))


class Run(NamedTuple):
    """A copied run (rule 4)."""

    planted: LineRange  # its lines in the new function
    original: LineRange  # the donor lines it aligns to
    size: int  # its copied statements
    edited: int  # its other statements, between copied ones
    whole: bool  # it spans every statement of the new function


def copied_run(donor: Unit, new: Unit) -> Run | None:
    """The copied run (rule 4), or None when no statement of `new` is copied."""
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
    copied = [
        k
        for k, ts in enumerate(tokens)
        if ts and sum(i in to_donor for i in ts) >= COPIED * len(ts)
    ]
    if not copied:
        return None
    runs = [[copied[0]]]
    for k in copied[1:]:
        if k - runs[-1][-1] - 1 <= GAP:
            runs[-1].append(k)
        else:
            runs.append([k])
    best = max(runs, key=len)  # the first of the longest
    first, last = best[0], best[-1]
    run = [k for ts in tokens[first : last + 1] for k in ts]  # its token indices, in order
    aligned = [to_donor[k] for k in run if k in to_donor]  # ascending, as `run` is
    return Run(
        _closed(new, run[0], run[-1]),
        _closed(donor, aligned[0], aligned[-1]),
        len(best),
        last - first + 1 - len(best),
        first == 0 and last == len(tokens) - 1,
    )


_QUOTED = re.compile(r"""(['"]).*?\1""")


def _word(name: str) -> re.Pattern[str]:
    """`name` as a whole identifier (`$` is a letter of one, so `\\b` would not do)."""
    return re.compile(rf"(?<![\w$]){re.escape(name)}(?![\w$])")


def names_donor(name: str, new: Unit, imports: Sequence[str]) -> bool:
    """Whether the answer uses the donor's `name` (rule 5, `calls_donor`): the new function
    takes it, an import line binds it (its module path is not read), or the code uses it as a
    free name. A property (`c.env`), an object key or typed parameter (`env:` after `{`, `,`
    or `(`) is no such use, and none counts when the code declares the name itself: as a
    parameter of the new function, or as `fragment_edits.declared` and a nested `function`
    or `class` find it."""
    if new.symbol == name or any(_word(name).search(_QUOTED.sub("", i)) for i in imports):
        return True
    ts = new.tokens
    texts = ["", *(t.text for t in ts), ""]
    around = [
        (texts[k], texts[k + 2])  # the tokens before and after each use
        for k, t in enumerate(ts)
        if t.kind is TokenKind.IDENTIFIER and t.text == name
    ]
    opened = next((k for k, t in enumerate(ts) if t.text == "("), None)  # the parameter list
    own = [] if opened is None else [n for j in _entries(ts, opened) for n in _bind(ts, j)]
    if name in (*own, *declared(ts)) or any(b in ("function", "class") for b, _ in around):
        return False
    return any(b not in (".", "?.") and not (a == ":" and b in ("{", ",", "(")) for b, a in around)


def mentions_donor(name: str, new: Unit, text: str, appended: LineRange) -> bool:
    """Whether a comment of the answer has the donor's `name` (rule 5, `mentions_donor`): as
    a word in the new function's code outside its tokens, where only comments and spaces
    are, or in the appended lines outside that code. A string literal of the function is not
    read: a donor's own strings may hold its name (`'style'`)."""
    region = "".join(text.splitlines(keepends=True)[appended.start - 1 : appended.end])
    ends, starts = [0, *(t.end for t in new.tokens)], [*(t.start for t in new.tokens), None]
    between = (new.code[a:b] for a, b in zip(ends, starts, strict=True))
    return any(_word(name).search(part) for part in (region.replace(new.code, "", 1), *between))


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
    if not is_method(donor):  # a method's name is too common to test
        if names_donor(donor.symbol, new, answer["imports"]):
            raise RejectedError("calls_donor", donor.symbol)
        if mentions_donor(donor.symbol, new, text, appended):
            raise RejectedError("mentions_donor", donor.symbol)
    run = copied_run(donor, new)
    if run is None or run.size < MIN_RUN:
        raise RejectedError("short_run", f"{run.size if run else 0} statements")
    if run.whole:
        raise RejectedError("whole_function", f"{run.size} statements")
    planted = run.planted
    after = [u for u in prepare(parser.parse(path, text), config) if u.level is Level.BLOCK]
    entry = {
        "original": {"file": donor.file, "lines": run.original.to_list()},
        "planted": {"file": path, "lines": planted.to_list()},
        "statements": run.size,
        "edited": run.edited,
        "sub_blocks": sum(planted.contains(u.lines) for u in after),
        "donor": donor.ref.to_dict(),
        "donor_statements": len(donor.statements),
        "method": is_method(donor),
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
    review: Mapping[str, str] | None = None, split: bool = False,
) -> tuple[dict[str, object], dict[str, str]]:  # fmt: skip
    """The dataset document and its patches by relative path. `review` maps a donor id the
    review drops to its reason (rule 6); with `split`, each case gets its part (rule 7)."""
    review = review or {}
    cache = cache or Cache(None)
    read = functools.cache(read)
    pool = donors(units, config)
    drawn = select(pool, count, rng_seed, config)[:limit]
    module_files = files_by_module(units, config)

    def line_count(path: str) -> int:
        return len(read(path).splitlines())

    failed: list[dict[str, object]] = []

    def fail(d: Unit, reason: str, detail: str) -> None:
        failed.append({"donor": d.id, "method": is_method(d), "reason": reason, "detail": detail})

    plans: list[tuple[Unit, str]] = []
    for d in drawn:
        host = neighbour(as_seed(d, config), module_files, line_count, rng_seed)
        if host is None:
            fail(d, "no_host", module_of(d.file, config.source_roots))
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
        elif isinstance(result, RejectedError):
            fail(donor, result.reason, str(result))
        elif isinstance(result, Exception):
            fail(donor, "error", f"{type(result).__name__}: {result}")
        elif donor.id in review:
            fail(donor, "review", review[donor.id])
        else:
            entry, patch = result
            cid = f"i{len(cases) + 1:03d}"
            patches[f"patches/{cid}.patch"] = patch
            cases.append({"id": cid, "patch": f"patches/{cid}.patch", **entry})
    if calls:  # the answers that came are cached; a rerun retries only these
        raise llm.LlmError(f"{len(calls)} model call(s) failed:\n" + "\n".join(calls))
    if unknown := sorted(set(review) - {d.id for d, _ in plans}):
        raise ValueError(f"the review names donors with no case: {unknown}")
    if split:
        part = parts(cases, rng_seed)
        cases = [{**c, "part": part[c["id"]]} for c in cases]
    doc = {
        **provenance(
            "fragments-inline", version, "experiments/fragment_inline.py", rng_seed, count, config
        ),
        "donor_pool": len(pool),
        "drawn": len(drawn),
        "models": sorted({c["model"] for c in cases}),
        "rejected": dict(sorted(Counter(f["reason"] for f in failed).items())),
        "count": len(cases),
        "parts": dict(sorted(Counter(c["part"] for c in cases if "part" in c).items())),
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
    args.add_argument("--review", type=Path, help="JSON: donor id -> why the review drops it")
    args.add_argument("--out", type=Path, help="default: datasets/fragments-inline-v<version>")
    a = args.parse_args()
    if a.limit is not None and a.limit < 1:
        args.error("--limit must be 1 or more")
    if a.limit is not None and not a.out:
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
            review=json.loads(a.review.read_text(encoding="utf-8")) if a.review else None,
            split=a.limit is None,
        )
    except llm.LlmError as e:
        sys.exit(f"{e}\nNothing written; rerun to retry the failed calls.")
    write_dataset(out, {**doc, "backend": a.backend}, patches)
    print(f"{len(patches)} cases, {doc['rejected']} rejected -> {out}")


if __name__ == "__main__":
    main()
