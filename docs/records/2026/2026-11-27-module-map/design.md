---
kind: record
date: 2026-11-27
status: current
---

# A real module map — design for scope and dependency rules

**Date:** 2026-11-27 · **Status:** built (sessions 1–4), not yet turned on by a config
version. Part of the [module map record](./README.md). This was the backlog detail document
while the build was open; section 1 describes the system before it. How the map works now
is in the [pipeline reference](../../../reference/diff-check-pipeline.md#the-module-map-override-file).
**Symptom:** stage 8 computes scope from the F14 fallback, which merges every package of a
workspace monorepo into one module, treats any file export as public API, and cannot tell
that a suggested reuse would break the repository's dependency rules.

The decision, its alternatives and its invariants are in
[ADR-0012](../../../decisions/0012-module-map-from-repository-declarations.md). This page holds the
detail: the map's shape, where each fact comes from, the override file, what stage 8 does
with it, and the build in sessions. "Stage" on this page always means a pipeline stage; the
build steps are "sessions" (section 3).

---

## 1. What the fallback does today

- `module_of(path, source_roots)` (`src/yotadiff/model/units.py:182`): drop a leading source
  root, then the first directory is the module; a file directly in a root is in `""`.
  `scope_of` (`src/yotadiff/stages/merge_emit.py:201`) compares the two units' modules.
- `public_api` (`merge_emit.py:174`, the table in the
  [pipeline reference](../../../reference/diff-check-pipeline.md)) reads `Unit.exported`, which the
  parser sets when a function is exported from its *file*. For `reuse_existing` it is true
  when the new unit is file-exported (its export goes away), or when the match is in another
  file and not file-exported (it must be exported). A file-exported match is callable, so
  that case passes. Both failing cases count as API changes even inside one module.
- Neither the judge nor stage 8 knows which modules may depend on which.

With `source_roots = ["src"]` (`config/v1.toml`), a repository laid out as `packages/*/src`
gets one module, `packages`. Inferred from the code; no phase-1 finding has been checked for
it yet (section 4).

## 2. Design

### 2.1 The `ModuleMap` value (`model/modules.py`)

```python
@dataclass(frozen=True, slots=True)
class Module:
    name: str  # "@acme/api", or "dir:<name>" for a fallback module
    paths: tuple[str, ...]  # globs it owns, e.g. ("packages/api/**",)
    entries: tuple[str, ...] | None  # its entry files; None = surface unknown
    public: frozenset[tuple[str, str]] | None  # (file, symbol) its entries export
    depends_on: frozenset[str]  # modules a manifest or the override lets it import
    strict: bool  # True only when the override lists depends_on


class Dependency(StrEnum):
    ALLOWED = "allowed"
    FORBIDDEN = "forbidden"
    UNKNOWN = "unknown"


@dataclass(frozen=True, slots=True)
class ModuleMap:
    modules: tuple[Module, ...]
    source: MapSource  # fallback | derived | override | derived+override
    digest: str  # sha256 of the files read, "" for the fallback

    def module_of(self, path: str) -> str: ...
    def dependency(self, from_: str, to: str) -> Dependency: ...
    def is_public(self, unit: Unit) -> bool | None: ...  # None = surface unknown
```

- **A file's module** is the module with the most specific matching glob (most literal path
  segments before the first wildcard). A file no module claims goes to the F14 fallback's
  module for it, named `dir:<name>`. The prefix keeps it from colliding with a declared
  module of the same name (an unclaimed `src/utils/x.ts` beside a package named `utils`).
- **`dependency(a, b)`**: `allowed` when `a == b` or `b` is in `a.depends_on`; `forbidden`
  when `a.strict` and `b` is not in `a.depends_on`; else `unknown`. Only the override sets
  `strict` (ADR-0012, decision 4): a manifest records what a package imports today, not what
  it may import. Not transitive.
- **`is_public(unit)`**: `None` when the unit's module has `public = None`; else whether
  `(unit.file, unit.symbol)` is in it. Pure: the surface is resolved when the map is built
  (2.4).
- **`ModuleMap.fallback(source_roots)`** builds today's behaviour: one module per first
  directory under a source root, `entries` and `public` `None`, `depends_on` empty, `strict`
  false. `module_of` in `model/units.py` stays as the helper it uses.

### 2.2 Deriving the map (`adapters/module_map.py`)

One function, `read_module_map(repo, rev, source_roots, files=None) -> ModuleMap`, reading through the
`Repo` port at the revision the check reads units from (`head`). It returns the merged map
(2.3): the modules, edges and entry files, and in `unread` each file it could not read with
the facts lost; no separate facts type is needed. It never runs a file.

| Fact | Read from |
|---|---|
| Modules | Root `package.json` `workspaces` (array, or `{packages: [...]}`), else `pnpm-workspace.yaml` `packages`. Each glob is expanded against `Repo.files_at(rev)`; every directory holding a `package.json` is one module, named by its `name`, owning `<dir>/**`. |
| Allowed edges | A package's `dependencies`, `peerDependencies` and `optionalDependencies` keys that name another workspace package, plus its tsconfig `references` that point into another package. `devDependencies` are left out: they would make production code's reuse of test-only code `allowed`; leaving them out gives `unknown`, not `forbidden`. |
| Entry files | The package's `exports` (every string leaf, all conditions), else `main`, `module`, `types`. A path to a `.ts`/`.tsx` file is used as is. A build output (`dist/x.js`, `dist/x.d.ts`) maps back through the tsconfig `outDir` → `rootDir`, then to its source with `model.source_file`, the resolver re-export specifiers use too (`.ts`, `.tsx`, then `/index.ts`, `/index.tsx`; `.mjs` also `.mts`). No entry that resolves to a source file: `entries=None`. |

**File formats.** `package.json` is strict JSON (`json`). tsconfig files are JSONC: comments
and trailing commas are stripped by a small tokenizer that respects strings, then `json`
parses the rest. `extends` is followed for relative paths, to a depth of 5, with the child's
keys overriding the parent's; an `extends` naming a package (`@tsconfig/node20`) stops there,
and the keys it would give are unknown. `pnpm-workspace.yaml` is read with PyYAML's safe
loader, a new dependency used only here. The override is TOML (`tomllib`).

**A file that cannot be read loses only its facts.** A tsconfig that fails to parse gives that
package no `references` edges and, when `outDir`/`rootDir` were needed, `entries=None`. A
`package.json` that fails to parse drops that package, so its files fall to `dir:` modules.
A root workspace manifest that fails leaves no derived modules. Each is listed in `unread`
and logged (2.6). Only the override is all or nothing (2.3).

No workspace manifest: no derived modules, and the fallback stands unless the override
declares some. A repository with one package (the pinned target, hono) is in this case.

Not read, because they are JavaScript: `eslint.config.js` (boundaries, Nx
`enforce-module-boundaries`), `.dependency-cruiser.js`, `nx.json` plugins. Nx `project.json`
`tags` with constraints in a JSON ESLint config could be added later as another source, on
demand. Until then such a repository writes its rules in the override.

### 2.3 The override file (`.yotadiff/modules.toml` in the target repository)

```toml
version = 1
derive = true          # false: ignore the manifests and use only this file

[[module]]
name = "router"
paths = ["src/router/**"]
entries = ["src/router/index.ts"]
depends_on = ["utils", "http"]     # makes the module strict: anything else is forbidden

[[module]]
name = "@acme/web"                 # same name as a derived module: replaces it whole
paths = ["packages/web/**"]
depends_on = ["@acme/ui"]
```

- With `derive = true`, override modules are added to the derived ones, and one with a
  derived module's name replaces it whole. A field left out of a replacing module is unset,
  not inherited, so what a module says is all in one place. A module without `depends_on`
  is not strict.
- `depends_on` names must be modules in the final map; an unknown name is an error. A name
  starting `dir:` is an error.
- An unknown key, a bad glob, or a `version` other than 1 is an error. An error in the
  override makes the whole map fall back (2.6): a half-applied override would give rules
  nobody wrote.

### 2.4 Public surface

A module's `public` set holds every `(file, symbol)` its entry files export, directly or
through re-exports (`export { a } from`, `export * from`, `export { a as b } from`) with
relative specifiers, followed to any depth with a visited set. A re-export whose specifier
does not resolve to a file leaves that name out, and the module's `public` stays a set (a
partial surface errs towards "not public", which the delivery rule still guards across
modules with the `scope` condition).

**Who computes it, and when.** `pipeline.check` builds the whole map before stage 1 runs:
it calls `read_module_map`, then, for every module with `entries`, reads each entry file and
each file a re-export reaches through `Repo.read_file`, asks the `Parser` port for its
exports and re-exports, and resolves the set with the pure function
`resolve_public(entries, exports_of, files)` in `model/modules.py`. Stage 8 gets the finished
value and reads nothing. This needs a new `Parser` method returning a file's exports and
re-exports, implemented in `ts_parser.py`.

The cost is one parse per entry file and per barrel it reaches, for every module, on every
check. Session 4 measured it on a 100-package fixture (6 files reached per package, 600
reads and parses through git): about 0.8 s, most of it the `git show` per file, against a
120 s budget (N2). It is not cached; if it shows in phase 1, cache `public` by
`(head, digest)` or batch the reads.

### 2.5 What stage 8 does with the map

The stage function `merge_emit` takes a `ModuleMap` beside `Config`; `pipeline.check`
passes it in.

- **Scope:** `same_module` when `map.module_of` agrees for both files.
- **`public_api`** for `reuse_existing`, with `is_public` known (not `None`):
  - the new unit's removal is an API change when `is_public(new)`, not when it is only
    file-exported;
  - the match is callable when it is in the same file or file-exported, as today, so inside
    one module a file-exported match is still no API change;
  - a match that is not callable needs an export: inside one module that is a file export,
    not an API change; across modules the match must also join the module's surface, so it
    is an API change unless `is_public(match)`.

  With `is_public` `None` for a unit, that unit is judged by today's rule. Under
  `module_map = "fallback"` every module's `public` is `None`, so `public_api` is exactly
  today's. The other verdicts' rows are unchanged.
- **`dependency`** (new finding field, `null` when `same_module`):

  | Verdict | Value |
  |---|---|
  | `reuse_existing` | `dependency(new's module, match's module)` |
  | `extract_shared` | `allowed` when some module is open to both, meaning both may depend on it (either unit's own module counts when the other may depend on it); `forbidden` when both modules are strict and no module is open to both; else `unknown` |
  | `consolidate_cluster`, `intentional`, `not_similar` | `null` |

  An `extract_shared` that is `forbidden` could still be met by a new shared package. That
  is deliberate: both modules' rules were written by hand in the override, and a new package
  is a decision for the people who wrote them, outside a finding.
- **Delivery rule:** a new condition, `dependency`, fails when the field is `forbidden`.
  `escalate` still means "only `scope` failed", so a cross-module finding that also fails
  `dependency` is logged. The invoking LLM still sees it in a report (ADR-0010), with the
  field saying why.
- **Shared home hint:** for `extract_shared` with `dependency: allowed`, the finding lists
  the candidate modules in `shared_home` (sorted, at most 3), so the invoking LLM need not
  work them out.

### 2.6 Config, output and fail-open

- **`Config.module_map`**: `"fallback"` (default, and `config/v1.toml`) or `"repository"`.
  A new config version turns it on. Changing it changes scope and delivery, so it is part of
  the version (N4); the verdict cache key does not change.
- **Output:** the check result carries `module_map: {source, digest, modules, unread}`;
  each finding carries `dependency` and `shared_home`; each outcome event for a finding
  names its two modules and, during phase 1, the scope the fallback would have given
  (`scope_fallback`), for the comparison in section 4.
- **Fail open (N6):** each derived file that cannot be read is logged as a
  `module_map_partial` event naming the file and the facts lost, and the map is built
  without them (2.2). An override error raises `AdapterError`; `pipeline.check` logs a
  `module_map_fallback` event naming the file and the error, and goes on with
  `ModuleMap.fallback`. A missing override file is not an error.
- **Budget (N2):** one `package.json` and one or more tsconfig files per package, plus the
  entry files and barrels of 2.4, each read through git once per check. In a large
  monorepo that is hundreds of reads. Not cached at first; sessions 2 and 4 measure it and
  cache by `(head, digest)` if it shows. Session 2: about 0.25 s for 100 packages (202 reads
  through git), well inside the budget, so not cached.

### 2.7 Docs and the spec

The spec owns the delivery rule, so session 3 adds the `dependency` condition there, and
points its open question on the module map's source at ADR-0012. The pipeline reference owns
the scope, `public_api` and findings-schema detail; configuration.md owns the new field;
architecture.md lists the new adapter module beside `files.py`. CLAUDE.md's **Modules** line
names adapters with no port, and gains `module_map.py`.

## 3. Sessions

Each is one session on its own branch, run as the multi-session effort
`.scratchpad/2026-11-27-module-map/`.

### Session 1 — map value, override file, scope — built

`model/modules.py` (`Module`, `ModuleMap`, `Dependency`, `fallback`), the override parser in
`adapters/module_map.py`, `Config.module_map`, `pipeline.check` building the map, and stage 8
taking it for scope. Fallback path proven unchanged by the existing stage 8 tests (section
4).

### Session 2 — derive from workspace manifests — built

`package.json` / `pnpm-workspace.yaml` modules, dependency edges, tsconfig JSONC and
`extends`, per-file degradation; `exports` entries resolved to source files (kept for
session 4). Fixture repositories in tests, built through the git fake.

### Session 3 — dependency field and delivery condition — built

The `dependency` and `shared_home` fields, the delivery condition, the findings schema, the
spec's delivery rule, outcome-event fields.

### Session 4 — public surface through re-exports — built

The parser's exports and re-exports method (`Parser.exports`), `resolve_public` in
`model/modules.py`, the public set built in `pipeline.check` (`with_public_surfaces`),
`is_public` in `public_api`. Measured at about 0.8 s per 100 packages of 6 reached files,
within the budget (N2); not cached.

## 4. How to tell it worked

- **Phase 1 comparison.** On report-only runs with `module_map = "repository"`, count the
  findings whose `scope` differs from `scope_fallback`, and read a sample of each kind.
  The map is worth turning on for delivery when those differences are right, by a reader
  who knows the repository.
- **Dependency precision.** Every `forbidden` finding in the sample is one a maintainer
  agrees should not be acted on as written; an `unknown` one is never held back.
- **Fallback unchanged.** With `module_map = "fallback"`, every finding's `scope`,
  `public_api` and `delivery`, and every outcome event's kind and detail, are as today. The
  only differences are added fields: `module_map` on the check result, `dependency`
  (`unknown` or `null`, since no fallback module is strict) and `shared_home` on findings,
  and the two module names and `scope_fallback` on outcome events.
