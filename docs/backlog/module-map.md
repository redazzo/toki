# A real module map — design for scope and dependency rules

**Date:** 2026-11-27 · **Status:** open; design accepted (ADR-0012), nothing built
**Symptom:** stage 8 computes scope from the F14 fallback, which merges every package of a
workspace monorepo into one module, counts any file export as public API, and cannot tell
that a suggested reuse would break the repository's dependency rules.

The decision, its alternatives and its invariants are in
[ADR-0012](../decisions/0012-module-map-from-repository-declarations.md). This page holds the
detail: the map's shape, where each fact comes from, the override file, what stage 8 does
with it, and the build in sessions.

---

## 1. What the fallback does today

- `module_of(path, source_roots)` (`src/yotadiff/model/units.py:182`): drop a leading source
  root, then the first directory is the module; a file directly in a root is in `""`.
  `scope_of` (`src/yotadiff/stages/merge_emit.py:201`) compares the two units' modules.
- `public_api` (`merge_emit.py`, the table in the
  [pipeline reference](../reference/diff-check-pipeline.md)) reads `Unit.exported`, which the
  parser sets when a function is exported from its *file*. A `reuse_existing` whose match is
  in another file and not exported counts as a public API change, even inside one module.
- Neither the judge nor stage 8 knows which modules may depend on which.

With `source_roots = ["src"]` (`config/v1.toml`), a repository laid out as `packages/*/src`
gets one module, `packages`. Inferred from the code; no phase-1 finding has been checked for
it yet (section 4).

## 2. Design

### 2.1 The `ModuleMap` value (`model/modules.py`)

```python
@dataclass(frozen=True, slots=True)
class Module:
    name: str                          # "@acme/api", or a directory name under the fallback
    paths: tuple[str, ...]             # globs it owns, e.g. ("packages/api/**",)
    entries: tuple[str, ...] | None    # its entry files; None = public surface unknown
    depends_on: frozenset[str] | None  # modules it may import; None = not declared

class Dependency(StrEnum):
    ALLOWED = "allowed"
    FORBIDDEN = "forbidden"
    UNKNOWN = "unknown"

@dataclass(frozen=True, slots=True)
class ModuleMap:
    modules: tuple[Module, ...]
    source: MapSource                  # fallback | derived | override | derived+override
    digest: str                        # sha256 of the files read, "" for the fallback

    def module_of(self, path: str) -> str: ...
    def dependency(self, from_: str, to: str) -> Dependency: ...
    def is_public(self, unit: Unit) -> bool | None: ...   # None = surface unknown
```

- **A file's module** is the module with the most specific matching glob (most literal path
  segments before the first wildcard). A file no module claims goes to the F14 fallback's
  module for it, so every file has a module.
- **`dependency(a, b)`**: `allowed` when `a == b` or `b` is in `a.depends_on`; `forbidden`
  when `a.depends_on` is declared and `b` is not in it; else `unknown`. Not transitive: a
  package may import only what it declares.
- **`ModuleMap.fallback(source_roots)`** builds today's behaviour: one module per first
  directory under a source root, `entries=None`, `depends_on=None`. `module_of` in
  `model/units.py` stays as the helper it uses.

### 2.2 Deriving the map (`adapters/module_map.py`)

One function, `read_module_map(repo, rev, source_roots) -> ModuleMap`, reading through the
`Repo` port at the revision the check reads units from (`head`). JSON with the standard
library, TOML with `tomllib`, YAML with PyYAML's safe loader (a new dependency, used only
here, for `pnpm-workspace.yaml`). It never runs a file.

| Fact | Read from |
|---|---|
| Modules | Root `package.json` `workspaces` (array, or `{packages: [...]}`), else `pnpm-workspace.yaml` `packages`. Each glob is expanded against `Repo.files_at(rev)`; every directory holding a `package.json` is one module, named by its `name`, owning `<dir>/**`. |
| Allowed dependencies | A package's `dependencies`, `devDependencies`, `peerDependencies` and `optionalDependencies` keys that name another workspace package, plus its `tsconfig.json` `references` that point into another package. A workspace package's set is always declared, so an undeclared one is `forbidden`. |
| Entry files | The package's `exports` (every string leaf, all conditions), else `main`, `module`, `types`. A path to a `.ts`/`.tsx` file is used as is. A build output (`dist/x.js`, `dist/x.d.ts`) maps back through the package's tsconfig `outDir` → `rootDir`, trying `.ts`, `.tsx`, then `/index.ts`. No entry that resolves to a source file: `entries=None`. |

No workspace manifest: no derived modules, and the fallback stands unless the override
declares some. A repository with one package (the pinned target, hono) is in this case.

Not read, because they are JavaScript: `eslint.config.js` (boundaries, Nx
`enforce-module-boundaries`), `.dependency-cruiser.js`, `nx.json` plugins. Nx `project.json`
`tags` with constraints in a JSON ESLint config could be added later as a fourth source, on
demand.

### 2.3 The override file (`.yotadiff/modules.toml` in the target repository)

```toml
version = 1
derive = true          # false: ignore the manifests and use only this file

[[module]]
name = "router"
paths = ["src/router/**"]
entries = ["src/router/index.ts"]
depends_on = ["utils", "http"]     # omit to leave this module's dependencies undeclared

[[module]]
name = "@acme/web"                 # same name as a derived module: replaces it whole
paths = ["packages/web/**"]
depends_on = ["@acme/ui"]
```

- With `derive = true`, override modules are added to the derived ones, and one with a
  derived module's name replaces it whole. A field left out of a replacing module is
  `None`, not inherited, so what a module says is all in one place.
- `depends_on` names must be modules in the final map; an unknown name is an error.
- An unknown key, a bad glob, or a `version` other than 1 is an error. Errors make the whole
  map fall back (2.6), not a partial map.

### 2.4 Public surface

`is_public(unit)` is true when the unit's module has `entries` and the unit's symbol is
exported from one of them, directly or through re-exports (`export { a } from`,
`export * from`, `export { a as b } from`) with relative specifiers, followed to any depth
with a visited set. `None` when the module's `entries` is `None`; stage 8 then uses
`Unit.exported`, as today.

This needs the parser to report each file's re-exports: a new `Parser` method returning
`(specifier, imported name or "*", exported name)` tuples, implemented in `ts_parser.py`.
The resolution itself (relative specifier → file, extension and `/index` probing) is pure
and lives in `model/modules.py`, over the file list. It runs once per check, for the entry
files of the modules the findings touch.

### 2.5 What stage 8 does with the map

The stage function `merge_emit` takes a `ModuleMap` beside `Config`; `pipeline.check`
builds it once and passes it in.

- **Scope:** `same_module` when `map.module_of` agrees for both files.
- **`public_api`:** the table in the pipeline reference, with "exported" read as `is_public`
  when it is not `None`. The one other change: a `reuse_existing` whose match is in another
  file of the *same module* and not file-exported needs only a file export, which is not a
  public API change. Across modules it still is, unless the match is already public.
- **`dependency`** (new finding field, `null` when `same_module`):

  | Verdict | Edge checked |
  |---|---|
  | `reuse_existing` | new unit's module → match's module |
  | `extract_shared` | `allowed` when some module is open to both, meaning both may depend on it (either unit's own module counts when the other may depend on it); `forbidden` when both modules' sets are declared and no module is open to both; else `unknown` |
  | `consolidate_cluster`, `intentional`, `not_similar` | not computed (`null`) |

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
- **Output:** the check result carries `module_map: {source, digest, modules}`, and each
  outcome event for a finding names its two modules and, during phase 1, the scope the
  fallback would have given (`scope_fallback`), for the comparison in section 4.
- **Fail open (N6):** any error reading or parsing a manifest or the override raises
  `AdapterError`; `pipeline.check` logs a `module_map_fallback` event naming the file and
  the error, and goes on with `ModuleMap.fallback`. A missing override file is not an error.
- **Budget (N2):** a handful of small files read through git once per check. Not cached;
  measure it in S2 and cache by `(head, digest)` only if it shows.

### 2.7 Docs and the spec

The spec owns the delivery rule, so S3 adds the `dependency` condition there. The pipeline
reference owns the scope, `public_api` and findings-schema detail; configuration.md owns the
new field; architecture.md lists the new adapter module beside `files.py`. CLAUDE.md's
**Modules** line names adapters with no port, and gains `module_map.py`.

## 3. Stages

Each is one session on its own branch.

### Stage 1 — map value, override file, scope — open

`model/modules.py` (`Module`, `ModuleMap`, `Dependency`, `fallback`), the override parser in
`adapters/module_map.py`, `Config.module_map`, `pipeline.check` building the map, and stage 8
taking it for scope. Fallback path proven identical to today by the existing stage 8 tests.

### Stage 2 — derive from workspace manifests — open

`package.json` / `pnpm-workspace.yaml` modules, dependency edges and tsconfig references;
`exports` entries resolved to source files (kept for stage 4). Fixture repositories in tests,
built through the git fake.

### Stage 3 — dependency field and delivery condition — open

The `dependency` and `shared_home` fields, the delivery condition, the findings schema, the
spec's delivery rule, outcome-event fields.

### Stage 4 — public surface through re-exports — open

The parser's re-export method, resolution in `model/modules.py`, `is_public` in
`public_api`. The largest stage; it can wait until phase 1 shows `public_api` misfires.

## 4. How to tell it worked

- **Phase 1 comparison.** On report-only runs with `module_map = "repository"`, count the
  findings whose `scope` differs from `scope_fallback`, and read a sample of each kind.
  The map is worth turning on for delivery when those differences are right, by a reader
  who knows the repository.
- **Dependency precision.** Every `forbidden` finding in the sample is one a maintainer
  agrees should not be acted on as written; an `unknown` one never is held back.
- **Fallback unchanged.** With `module_map = "fallback"`, findings and outcome events match
  today's byte for byte, apart from the added `module_map` block.
