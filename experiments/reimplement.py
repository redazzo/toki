"""Generates the blind re-implementation set (A9, D6): each seed function is described by one
model call and written again from that description by another, in a neighbouring file.

    uv run python -m experiments.reimplement [--version V] [--backend B] [--model M]
        [--limit N] [--jobs J] [--out DIR]

It writes `datasets/reimpl-v<V>/` (`dataset.json` and one patch per case), in the
runner's format (`experiments/README.md`), from `datasets/seeds-v<SEEDS_VERSION>.json`. The
calls go through `llm`, by default the `cli` backend on the user's subscription (D14, D15;
`--backend api` uses the API key instead); answers are cached under
`.cache/reimpl-v<V>/<backend>/<model>/`, so a stopped run resumes and a rerun makes no call.
A failed model call writes nothing and exits non-zero (rerun to retry), so a network blip
never yields a smaller dataset. `--limit` needs `--out`, so a trial run never replaces a
committed dataset.

The protocol (D6):

1. The **describer** sees the seed's code and writes a behaviour description. It must not
   quote the body or give the function's name or its internal names. v1 asks for purpose,
   parameters, result, the steps in plain words, and edge cases. v2 drops the steps and asks
   for what the function does, not how, and its re-implementer is not told the codebase is
   hono: v1's steps read as pseudo-code and the model knows hono, so a fifth of v1's cases
   are near-copies.
2. The **neighbour** is another file of the seed's module (F14 fallback) under the source
   roots, with the same extension, drawn with a seed fixed per function. Files of at most
   `MAX_NEIGHBOUR_LINES` lines are preferred; without one, the shortest is taken.
3. The **re-implementer**, a separate blind call, sees the description and the neighbour's
   text, never the seed's file, and writes one top-level function with a name of its own,
   exported when the seed is, plus any import lines it needs.
4. The patch appends the imports, then the function, to the end of the neighbour at the
   pinned commit; the seed stays where it is and is the ground truth. `planted` is the
   function unit the parser finds in the appended lines under the answer's name, else the
   only outermost one there. A case with neither is dropped and listed under `failed`.

`similarity` is the ratio of matching parser tokens between seed and re-implementation (0
to 1), a guide for the hand check that nothing was copied. A changed prompt, rule or default
is a new version in `PROMPTS`; an old version's prompts never change, so its dataset can be
rebuilt from its cache.
"""

import argparse
import difflib
import functools
import hashlib
import json
import random
import sys
from collections.abc import Callable, Collection, Mapping, Sequence
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from experiments import llm
from experiments.common import (
    SEED,
    load_target_units,
    provenance,
    under_roots,
    unified_patch,
    write_dataset,
)
from experiments.select_seeds import Seed, load_seeds
from experiments.target import HONO, REPO_ROOT
from yotadiff import pipeline
from yotadiff.adapters.files import write_json
from yotadiff.model import Config, Level, LineRange, Unit, module_of
from yotadiff.ports import Parser

VERSION = 2  # the default; PROMPTS holds every version
SEEDS_VERSION = 1
CONFIG_VERSION = "v0"
MAX_NEIGHBOUR_LINES = 300
JOBS = 4
DATASETS = Path(__file__).parent / "datasets"
SEEDS = DATASETS / f"seeds-v{SEEDS_VERSION}.json"
CACHE = REPO_ROOT / ".cache"

DESCRIBE_SYSTEM_V1 = """\
You describe what one TypeScript function does, so that another engineer can write it from \
scratch without ever seeing it. Describe behaviour, not code: its purpose, its parameters and \
their types, what it returns, its side effects, the steps it takes in plain words, and its \
edge cases. Do not quote or paraphrase the code line by line. Do not give the function's own \
name, nor the names of its local variables or private helpers; platform and well-known library \
types (Request, URL, Promise, Uint8Array and the like) may be named. If it is a method, \
describe the object state it reads or changes as extra inputs and outputs, so that it can be \
written as a standalone function."""

DESCRIPTION_SCHEMA_V1: dict[str, object] = {
    "type": "object",
    "properties": {
        "purpose": {"type": "string"},
        "parameters": {"type": "string"},
        "returns": {"type": "string"},
        "steps": {"type": "array", "items": {"type": "string"}},
        "edge_cases": {"type": "array", "items": {"type": "string"}},
    },
    "required": ["purpose", "parameters", "returns", "steps", "edge_cases"],
    "additionalProperties": False,
}

REIMPLEMENT_SYSTEM_V1 = """\
You are a coding agent adding one function to a TypeScript codebase, the hono web framework. \
You are shown only the file the function goes into. Write idiomatic, working TypeScript that \
fits the file's style, from the description you are given. Answer with one top-level \
declaration (a `function` declaration, or a `const` bound to an arrow function) under a name \
you choose, and the import lines it needs that the file does not already have, if any."""

DESCRIBE_SYSTEM_V2 = """\
You describe what one TypeScript function does, so that another engineer can write their own \
version without ever seeing it. Say what it does, not how: its purpose, its parameters and \
their types, what it returns, its side effects, and how it behaves in edge cases. Do not \
describe its algorithm, the order of its checks or its control flow, and do not quote or \
paraphrase the code. Do not give the function's own name, nor the names of its local \
variables, constants or private helpers; describe what a constant stands for instead. \
Platform and well-known library types (Request, URL, Promise, Uint8Array and the like) may be \
named. If it is a method, describe the object state it reads or changes as extra inputs and \
outputs, so that it can be written as a standalone function."""

DESCRIPTION_SCHEMA_V2: dict[str, object] = {
    "type": "object",
    "properties": {
        "purpose": {"type": "string"},
        "parameters": {"type": "string"},
        "returns": {"type": "string"},
        "edge_cases": {"type": "array", "items": {"type": "string"}},
    },
    "required": ["purpose", "parameters", "returns", "edge_cases"],
    "additionalProperties": False,
}

REIMPLEMENT_SYSTEM_V2 = """\
You are a coding agent adding one function to a TypeScript web framework's codebase. You are \
shown only the file the function goes into. Write idiomatic, working TypeScript that fits the \
file's style, from the description you are given, in your own way. Answer with one top-level \
declaration (a `function` declaration, or a `const` bound to an arrow function) under a name \
you choose, and the import lines it needs that the file does not already have, if any."""

REIMPLEMENTATION_SCHEMA: dict[str, object] = {
    "type": "object",
    "properties": {
        "name": {"type": "string"},
        "imports": {"type": "array", "items": {"type": "string"}},
        "code": {"type": "string"},
    },
    "required": ["name", "imports", "code"],
    "additionalProperties": False,
}


@dataclass(frozen=True, slots=True)
class Prompts:
    """One version of the protocol's prompts. A version, once used, never changes."""

    version: int
    describe_system: str
    description_schema: Mapping[str, object]
    reimplement_system: str


PROMPTS = {
    1: Prompts(1, DESCRIBE_SYSTEM_V1, DESCRIPTION_SCHEMA_V1, REIMPLEMENT_SYSTEM_V1),
    2: Prompts(2, DESCRIBE_SYSTEM_V2, DESCRIPTION_SCHEMA_V2, REIMPLEMENT_SYSTEM_V2),
}


def neighbour(
    seed: Seed, files_by_module: Mapping[str, Collection[str]], line_count: Callable[[str], int],
    rng_seed: int,
) -> str | None:  # fmt: skip
    """The file the seed's re-implementation goes into (rule 2), or None if its module has
    no other file with the same extension."""
    ext = Path(seed.file).suffix
    pool = sorted(
        f for f in files_by_module.get(seed.module, ()) if f != seed.file and f.endswith(ext)
    )
    if not pool:
        return None
    short = [f for f in pool if line_count(f) <= MAX_NEIGHBOUR_LINES]
    if not short:
        return min(pool, key=lambda f: (line_count(f), f))
    return random.Random(f"{rng_seed}:{seed.id}").choice(short)


def files_by_module(units: Sequence[Unit], config: Config) -> dict[str, set[str]]:
    """The files holding a function unit under the source roots, by module: `neighbour`'s pool."""
    out: dict[str, set[str]] = {}
    for u in units:
        if u.level is Level.FUNCTION and under_roots(u.file, config.source_roots):
            out.setdefault(module_of(u.file, config.source_roots), set()).add(u.file)
    return out


def describe_prompt(unit: Unit) -> str:
    return f"Describe this function.\n\n```ts\n{unit.code}\n```\n"


def render_description(d: Mapping[str, Any]) -> str:
    """The description as the re-implementer reads it (v1's has steps, v2's has none)."""
    edges = "\n".join(f"- {e}" for e in d["edge_cases"]) or "- none"
    head = f"Purpose: {d['purpose']}\n\nParameters: {d['parameters']}\n\nReturns: {d['returns']}"
    if "steps" in d:
        head += "\n\nSteps:\n" + "\n".join(f"{n}. {s}" for n, s in enumerate(d["steps"], 1))
    return f"{head}\n\nEdge cases:\n{edges}\n"


def reimplement_prompt(description: Mapping[str, Any], path: str, source: str, export: bool) -> str:
    must = "Export it." if export else "Do not export it."
    return (
        f"The file `{path}`:\n\n```ts\n{source}\n```\n\nAdd a function to this file that does "
        f"the following. {must}\n\n{render_description(description)}"
    )


def append(source: str, imports: Sequence[str], code: str) -> tuple[str, LineRange]:
    """`source` with a blank line, the import lines, a blank line and `code` appended, and the
    lines the code takes in the result. `source` is kept as it is (a missing final line ending
    is added); the appended lines take the file's line ending."""
    eol = "\r\n" if "\r\n" in source else "\n"
    base = source if not source or source.endswith("\n") else source + eol
    added = [""]
    if imports:
        added += [s for i in imports for s in i.replace("\r\n", "\n").strip().split("\n")]
        added.append("")
    start = base.count("\n") + len(added) + 1
    body = code.replace("\r\n", "\n").strip("\n").split("\n")
    text = base + eol.join(added + body) + eol
    return text, LineRange(start, start + len(body) - 1)


def planted_unit(
    parser: Parser, path: str, text: str, appended: LineRange, name: str
) -> Unit | None:
    """The function unit in the appended lines that the answer wrote: the first named `name`
    (or a method of a class `name`), else the only outermost one if it ends on the last
    appended line (the answer misnamed its function). None otherwise: the answer's function
    is then not a unit itself (an arrow returned by an immediately invoked function, say), and
    a helper inside it must not stand in as the ground truth."""
    inside = sorted(
        (
            u
            for u in parser.parse(path, text)
            if u.level is Level.FUNCTION and appended.contains(u.lines)
        ),
        key=lambda u: (u.lines.start, -u.lines.end),
    )
    named = [u for u in inside if u.symbol == name or u.symbol.startswith(f"{name}.")]
    if named:
        return named[0]
    outermost = [u for u in inside if not any(o.lines.contains(u.lines) for o in inside if o != u)]
    if len(outermost) == 1 and outermost[0].lines.end == appended.end:
        return outermost[0]
    return None


def similarity(a: Unit, b: Unit) -> float:
    """The ratio of matching parser tokens between two units (difflib, 0 to 1)."""
    ta, tb = [t.text for t in a.tokens], [t.text for t in b.tokens]
    return round(difflib.SequenceMatcher(None, ta, tb).ratio(), 3)


class Cache:
    """One JSON file per seed and step; no directory means no caching. Each entry records a
    hash of the prompt it answers. A file that cannot be read, or whose hash is not the
    prompt's, is a miss and is written again (`write_json` writes whole files, so a stopped
    run leaves no half-written entry). Entries cached before the hash was recorded have none
    and are taken as they are."""

    def __init__(self, root: Path | None) -> None:
        self.root = root

    def get_or(
        self, seed_id: str, step: str, prompt: str, make: Callable[[], dict[str, Any]]
    ) -> dict[str, Any]:
        if self.root is None:
            return make()
        sha = hashlib.sha256(prompt.encode()).hexdigest()
        path = self.root / f"{hashlib.sha1(seed_id.encode()).hexdigest()[:16]}-{step}.json"
        try:
            cached = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            cached = None
        if isinstance(cached, dict) and cached.get("prompt_sha256", sha) == sha:
            return cached
        value = {"prompt_sha256": sha, **make()}
        write_json(path, value)
        return value


def ask_answer(
    ask: llm.Ask, system: str, prompt: str, schema: Mapping[str, object]
) -> dict[str, Any]:
    a = ask(system, prompt, schema)
    return {"answer": a.data, "model": a.model}


def make_case(
    seed: Seed, unit: Unit, path: str, read: Callable[[str], str], ask: llm.Ask, parser: Parser,
    cache: Cache, prompts: Prompts,
) -> tuple[dict[str, Any], str]:  # fmt: skip
    """The case entry and patch text for one seed going into the file at `path`. Raises
    `ValueError` when no appended function unit has the answer's name and no single one
    stands in (see `planted_unit`), and `LlmError` when a call fails."""
    asked = describe_prompt(unit)
    desc = cache.get_or(
        seed.id,
        "describe",
        f"{prompts.describe_system}\0{asked}",
        lambda: ask_answer(ask, prompts.describe_system, asked, prompts.description_schema),
    )
    source = read(path)
    prompt = reimplement_prompt(desc["answer"], path, source, seed.exported)
    impl = cache.get_or(
        seed.id,
        "reimplement",
        f"{prompts.reimplement_system}\0{prompt}",
        lambda: {
            "neighbour": path,
            **ask_answer(ask, prompts.reimplement_system, prompt, REIMPLEMENTATION_SCHEMA),
        },
    )
    # The prompt hash covers the neighbour too; this guards entries cached without a hash.
    if impl["neighbour"] != path:
        raise ValueError(f"cached answer was written for {impl['neighbour']}, not {path}")
    answer = impl["answer"]
    text, appended = append(source, answer["imports"], answer["code"])
    found = planted_unit(parser, path, text, appended, answer["name"])
    if found is None:
        raise ValueError(
            f"no function unit named {answer['name']!r}, nor a single one, in the appended "
            f"lines {appended.to_list()}"
        )
    entry = {
        "original": {"file": unit.file, "lines": unit.lines.to_list()},
        "planted": {"file": path, "lines": found.lines.to_list()},
        "seed": seed.id,
        "module": seed.module,
        "band": seed.band,
        "kind": seed.kind,
        "name": answer["name"],
        "similarity": similarity(unit, found),
        "description": desc["answer"],
        "models": {"describer": desc["model"], "reimplementer": impl["model"]},
    }
    return entry, unified_patch(path, source, text)


def generate(
    seeds: Sequence[Seed], units: Sequence[Unit], read: Callable[[str], str], ask: llm.Ask,
    parser: Parser, config: Config, rng_seed: int = SEED, cache: Cache | None = None,
    jobs: int = 1, prompts: Prompts = PROMPTS[VERSION],
) -> tuple[dict[str, object], dict[str, str]]:  # fmt: skip
    """The dataset document and its patches by relative path."""
    cache = cache or Cache(None)
    read = functools.cache(read)  # each neighbour is read to count lines, then to patch
    by_id = {u.id: u for u in units}
    module_files = files_by_module(units, config)

    def line_count(path: str) -> int:
        return len(read(path).splitlines())

    plans = []
    failed: list[dict[str, str]] = []
    for s in seeds:
        unit = by_id.get(s.id)
        path = neighbour(s, module_files, line_count, rng_seed)
        if unit is None or path is None:
            failed.append({"seed": s.id, "error": "no unit" if unit is None else "no neighbour"})
        else:
            plans.append((s, unit, path))

    def run(plan: tuple[Seed, Unit, str]) -> tuple[dict[str, Any], str] | Exception:
        try:
            return make_case(*plan, read, ask, parser, cache, prompts)
        except (ValueError, KeyError, llm.LlmError) as e:
            return e

    with ThreadPoolExecutor(max_workers=max(1, jobs)) as pool:
        results = list(pool.map(run, plans))
    cases: list[dict[str, Any]] = []
    patches: dict[str, str] = {}
    models: set[str] = set()
    calls: list[str] = []
    for (s, _, _), result in zip(plans, results, strict=True):
        if isinstance(result, llm.LlmError):
            calls.append(f"{s.id}: {result}")
            continue
        if isinstance(result, Exception):
            failed.append({"seed": s.id, "error": f"{type(result).__name__}: {result}"})
            continue
        entry, patch = result
        cid = f"r{len(cases) + 1:03d}"
        patches[f"patches/{cid}.patch"] = patch
        cases.append({"id": cid, "patch": f"patches/{cid}.patch", **entry})
        models.update(entry["models"].values())
    if calls:  # the answers that came are cached; a rerun retries only these
        raise llm.LlmError(f"{len(calls)} model call(s) failed:\n" + "\n".join(calls))
    doc = {
        **provenance(
            "reimpl", prompts.version, "experiments/reimplement.py", rng_seed, len(seeds), config
        ),
        "seeds_version": SEEDS_VERSION,
        "models": sorted(models),
        "count": len(cases),
        "failed": failed,
        "cases": cases,
    }
    return doc, patches


def main() -> None:
    args = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    args.add_argument("--limit", type=int, help="only the first N seeds (a trial run)")
    args.add_argument("--jobs", type=int, default=JOBS)
    args.add_argument("--backend", choices=llm.BACKENDS, default="cli")
    args.add_argument("--model", help="the backend's model name (default: llm.DEFAULT_MODEL)")
    args.add_argument("--version", type=int, choices=sorted(PROMPTS), default=VERSION)
    args.add_argument("--out", type=Path, help="default: datasets/reimpl-v<version>")
    a = args.parse_args()
    if a.limit and not a.out:
        args.error("--limit needs --out, so a trial run never replaces a committed dataset")
    out = a.out or DATASETS / f"reimpl-v{a.version}"
    config = Config(CONFIG_VERSION)
    seeds = load_seeds(SEEDS)
    seeds = seeds[: a.limit] if a.limit else seeds
    repo, units = load_target_units(config)

    ask, model = llm.make_ask(a.backend, a.model)

    try:
        doc, patches = generate(
            seeds,
            units,
            lambda p: repo.read_file(HONO.commit, p),
            ask,
            pipeline.make_parser(),
            config,
            cache=Cache(CACHE / f"reimpl-v{a.version}" / a.backend / model),
            jobs=a.jobs,
            prompts=PROMPTS[a.version],
        )
    except llm.LlmError as e:
        sys.exit(f"{e}\nNothing written; rerun to retry the failed calls.")
    write_dataset(out, {**doc, "backend": a.backend}, patches)
    print(f"{len(patches)} cases, {len(seeds) - len(patches)} failed -> {out}")


if __name__ == "__main__":
    main()
