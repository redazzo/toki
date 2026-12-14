---
kind: decision
date: 2026-11-27
status: superseded
---

# ADR-0012: Scope and dependency rules come from a module map read from the repository's own declarations

- **Status:** Superseded by [ADR-0027](./0027-findings-are-facts-and-the-caller-decides.md) (2026-12-14). Accepted, amended 2026-11-27
- **Date:** 2026-11-27
- **Builds on:** [ADR-0001](./0001-pipes-and-filters-with-hexagonal-edges.md): file reads stay
  in adapters, and stages get data and ports. [ADR-0010](./0010-judge-filters-invoking-llm-decides.md):
  a report shows the invoking LLM every finding except `not_similar`, so facts the system
  computes reach it even while nothing is delivered.

## Context

F14 asks for scope to be "computed rather than judged" from a module map and each function's
export status. Phase 0 built only the fallback: `module_of` (`src/toki/model/units.py`)
makes the first directory under a source root the module, and a symbol exported from its
file counts as public. The delivery rule reads both through the `scope` condition.

The fallback gets three things wrong, or cannot know them:

- **Module edges.** In a workspace monorepo (`packages/api`, `packages/web`) every package
  sits under one top-level directory, so the fallback calls them all one module. A package
  that is a single module is split into several by its subdirectories.
- **Public surface.** The fallback treats a file export as public API. A same-module
  `reuse_existing` fails the scope condition when the match sits in another file and is not
  exported from it (exporting it counts as an API change), or when the new unit is exported
  from its file (removing it counts as one). Inside one module neither touches the module's
  public surface, which is what its package's entry point exports.
- **Dependency direction.** `reuse_existing` across modules makes the new unit's module
  depend on the match's module. Where the repository does not allow that dependency, the
  advice is wrong as written: the fix is `extract_shared` into a module both may use, or
  nothing. The judge sees two units and cannot know this. Today such a finding is escalated
  to a human like any other cross-module one.

Most repositories already declare all three, in files their own tools read: workspace
manifests, each package's `dependencies` and `exports`, TypeScript project references. A map
kept by hand beside them would go stale with nothing to notice. The only parser is
TypeScript/TSX, so these are the declarations that matter now.

## Decision

In the context of stage 8's scope and delivery decisions, facing a fallback that misreads
module edges, public surfaces and dependency direction, we decided for **a module map
derived from the repository's declarative manifests, with an optional override file kept in
the repository, falling back to F14's rule** (and against a hand-written map alone, executing
the repository's tool configs, or asking the judge) to achieve scope and dependency facts
that track the code without upkeep, accepting a parser of several manifest formats and a
small new field in the findings.

1. **A `ModuleMap` is a pure value in `model/`.** It names each module, the paths it owns,
   its entry files (its public surface) and the modules it may depend on. It answers which
   module a file is in, whether a symbol is public, and whether one module may depend on
   another: `allowed`, `forbidden` or `unknown`. `module_of` becomes the map that the F14
   fallback builds, so stage 8 asks one interface either way.
2. **It is derived from declarations, never from executed code.** An adapter reads the
   repository's manifests (JSON, JSONC, YAML, TOML) through the `Repo` port at the revision
   being checked: workspace manifests give the modules, package manifests and tsconfig
   references give allowed edges, and package entry points give the public surface. The
   design doc lists the exact fields. A config written in JavaScript (`eslint.config.js`,
   `.dependency-cruiser.js`) is not run; what it holds goes in the override file. No new
   port: the map is data passed to stage 8, built in `pipeline.py` from the `Repo` and
   `Parser` ports, which already exist. The public surface is resolved when the map is
   built, so the value stage 8 gets already holds it.
3. **An override file in the repository has the last word.** `.toki/modules.toml`, when
   present, adds modules, replaces derived ones of the same name, declares entry files and
   allowed dependencies, and can turn derivation off. It is reviewed with the code it
   describes.
4. **Only the override forbids.** Manifests record what a package imports today, not what
   it may import, so a derived edge makes a dependency `allowed` and its absence leaves it
   `unknown`. A dependency is `forbidden` only when an override module lists `depends_on`
   and the target is not in it. `unknown` changes nothing from today.
5. **Stage 8 uses the map; nothing earlier does.** Scope, `public_api` and a new
   `dependency` field on each cross-module finding come from the map. A cross-module
   finding whose action needs a `forbidden` dependency fails a new delivery condition and is
   logged, not escalated. Search, the index and the judge's prompt do not see the map.
6. **It is opt-in by config version, and fails open.** A new `Config` field picks
   `fallback` or `repository`; `config/v1.toml` keeps `fallback`. A derived file that
   cannot be read loses only the facts it gives; an override that cannot be read makes the
   check use the fallback. Both are logged (N6). The findings output names the map's source
   and a digest of the files it was built from.

### Alternatives considered

- **A hand-written map alone.** Duplicates what the manifests already say, and drifts from
  them unnoticed. Kept as the override, for what manifests cannot say.
- **Run the repository's tool configs** (ESLint boundaries, dependency-cruiser, Nx). Runs
  the target's code in the review stage, and needs Node and its packages installed.
- **Ask the judge.** F14 rules it out: scope is computed, not judged. The judge sees two
  units, not the repository.
- **Use the map in search and indexing too** (per-package source roots, filtering
  candidates by layer). Could lose recall that has not been measured; it needs its own
  experiment first.

## Consequences

- **Positive:** scope is right in workspace monorepos. A same-module reuse that needs only a
  file export, or removes a file export no entry point re-exports, stops failing the scope
  condition. Advice that would break a
  declared dependency rule reaches neither the agent nor a human as actionable, and the
  invoking LLM sees why in report-only runs. A repository can state its structure in one
  reviewed file.
- **Negative / accepted trade-offs:** parsers for several manifest formats, plus re-export
  resolution in the TypeScript parser to find a module's public surface, run once per check
  for every module with entry points. A repository whose dependency rules live only in
  JavaScript configs gets `unknown` until it writes an override. A delivery decision
  now depends on repository files as well as the config version, so the output records the
  map's digest. The spec's delivery rule gains a condition.
- **Invariants this protects:** no stage reads a manifest; stages get a `ModuleMap` value.
  No target code is executed to build the map. A missing or broken map never blocks a
  check (N6). `unknown` never counts as `forbidden`. The verdict cache key is unchanged,
  because the judge never sees the map.

## References

- Design and build plan: `docs/backlog/module-map.md` while the build is open; the
  [pipeline reference](../reference/diff-check-pipeline.md) once it is built. (Not linked:
  backlog detail is deleted when its work is done.)
- Spec F14 and the delivery rule:
  [the spec](../specifications/toki-diff-driven-similar-function-detection.md)
- Today's scope and `public_api` rules:
  [pipeline reference](../reference/diff-check-pipeline.md)
- `module_of`: `src/toki/model/units.py`; `scope_of` and `public_api`:
  `src/toki/stages/merge_emit.py`

## Amendment, 2026-11-27

From the review of PR #24, which built the map. No numbered decision changes.

- **Built.** The design and build are recorded in
  [the module map record](../records/2026/2026-11-27-module-map/README.md);
  `docs/backlog/module-map.md` no longer exists. How it works is in the
  [pipeline reference](../reference/diff-check-pipeline.md).
- **A partial surface is not "not public".** An imported name exported again is now
  followed as a re-export. A surface the walk still cannot follow in full (a path alias, a
  package name, a wildcard entry) gives "unknown" for a unit it did not find, so today's file-export rule applies to it. Reading a missed name as
  "not public" would make removing a public function look like no API change.
- **The override wins a glob tie** with a derived module, as decision 3 implies.
- **The digest covers the public-surface files** as well as the manifests and the override,
  so it changes whenever a delivery decision's inputs do.

## Amendment, 2026-12-05

[ADR-0018](./0018-rename-yotadiff-to-toki.md) renamed the project from yotadiff to toki and
replaced the name in this ADR in place, `.yotadiff/modules.toml` becoming
`.toki/modules.toml`, as a one-off exception to "never edited". What each decision says is
unchanged.
