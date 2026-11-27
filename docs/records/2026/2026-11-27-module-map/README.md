---
kind: record
date: 2026-11-27
status: current
---

# A module map for scope, public API and dependency rules

**Date:** 2026-11-27 · **Status:** open, on `feat/module-map`, not yet merged into `main`
**Design:** [ADR-0012](../../../decisions/0012-module-map-from-repository-declarations.md)
and the [build design](./design.md).

Stage 8 took scope from the F14 fallback (the first directory under a source root). That
merges every package of a workspace monorepo into one module, counts any file export as public
API, and cannot tell that a suggested reuse would break the repository's dependency rules.
ADR-0012 chose a module map read from the repository's own declarations, with an override
file, handed to stage 8 as a value.

How it works now: the pipeline reference
([data model](../../../reference/diff-check-pipeline.md#data-model),
[stage 8](../../../reference/diff-check-pipeline.md#8-merge_emitpairs-store-config-module_map---tuplefinding-),
[the override file](../../../reference/diff-check-pipeline.md#the-module-map-override-file),
[derivation](../../../reference/diff-check-pipeline.md#modules-derived-from-workspace-manifests))
and the `module_map` field in [configuration](../../../reference/configuration.md). The
delivery rule's `dependency` condition is in the
[spec](../../../specifications/Yotamake-Diff-Driven-Similar-Function-Detection.md). This
record holds what was built, in what order, and what was decided on the way.

## What was built

All on `feat/module-map` (cut from `main` at `bd5d309`), run as a multi-session effort under
autopilot and landed as one change.

| Step | What |
|---|---|
| S1 | `model/modules.py` (`Module`, `ModuleMap`, `Dependency`, `MapSource`, `ModuleMap.fallback` with `dir:` names), `glob_matches` in `model/paths.py`, `Config.module_map` (`fallback` default, `repository`), `adapters/module_map.py` reading the override file `.yotadiff/modules.toml`, the `module_map` step in `pipeline.check` with fail-open and a `module_map_fallback` event, stage 8 scope from the map, the `module_map` block in the findings document, `new_module`/`match_module`/`scope_fallback` on outcome events |
| S2 | Modules derived from `package.json` `workspaces` or `pnpm-workspace.yaml` (PyYAML, safe loader), allowed edges from `dependencies`/`peerDependencies`/`optionalDependencies` and tsconfig `references` (JSONC, relative `extends`), entry files mapped back through `outDir` to `rootDir`; per-file degradation with `module_map_partial` events; merge with the override |
| S3 | `Finding.dependency` and `Finding.shared_home`, `ModuleMap.is_strict` and `open_to_both`, the `dependency` delivery condition (a `forbidden` finding is `log`, not `escalate`), `OutcomeEvent.dependency`; the spec's delivery rule and open question |
| S4 | `Parser.exports` and `TypeScriptParser.exports`, `FileExports`/`ReExport`, `resolve_public`, `resolve_specifier`, `ModuleMap.is_public`, `pipeline.with_public_surfaces`; stage 8 `public_api` reads the surface for `reuse_existing` |
| Close-out | Reference docs checked against the code, this record, backlog entries |

Tests: `tests/test_modules.py` (the map value, the override reader, derivation on fixture
repositories through the repo fake, `resolve_public`), `tests/test_merge_emit.py` (scope,
`public_api` with and without a surface, `dependency` per verdict, `shared_home`, delivery),
`tests/test_pipeline.py` (override scope, a forbidden reuse logged, a broken tsconfig logged,
a surface making a module-internal reuse no API change, the `module_map` block),
`tests/test_ts_parser.py` (exports and re-exports). The existing stage 8 and pipeline tests
pass with their assertions unchanged under `module_map = "fallback"`, apart from the fields
the module map adds.

Cost, measured on 100-package fixtures read through the real git adapter: the map about
0.25 s (202 reads), the public surfaces about 0.8 s more (600 reads and parses, about 85% of
it `git show`). Neither is cached; the budget is 120 s (N2).

## Decisions taken along the way

Under autopilot the recommended answer was taken where the user had not answered; each is
marked "assumed".

- **The override lives in the target repository, at `.yotadiff/modules.toml`** (assumed), so
  it is reviewed with the code it describes; not a path passed on the command line.
- **PyYAML for `pnpm-workspace.yaml`** (assumed): pnpm repositories declare workspaces only
  there. Used only in `adapters/module_map.py`; `yaml` joins the import-linter `forbidden`
  contract for `model/`, `ports/` and `stages/`.
- **A finding that needs a `forbidden` dependency is `log`, not `escalate`** (assumed): the
  report still shows it to the invoking LLM (ADR-0010).
- **The public surface was built now rather than deferred** (assumed): module-internal reuse
  is half of ADR-0012's motivation.
- **No config version turns the map on** (assumed): a production setting must trace to
  evidence, so phase 1's comparison runs choose it. `config/v1.toml` keeps the fallback.
- **`read_module_map` returns a `ModuleMap`, not a separate facts type**: `ModuleMap.unread`
  carries each file not read with the facts lost, which was all a `MapFacts` type would have
  added. The design was aligned.
- **`dependency` is on outcome events too**, though the design listed only the modules and
  `scope_fallback`, so phase 1 can count `forbidden` findings for precision.
- **Sessions over the size line were accepted** by the user: S1 (about 670 lines, a third
  tests) and S2 (about 500) were kept whole rather than split.

## Changes from the plan

- The plan's per-session branches (`feat/module-map-scope` and so on) were not used: local
  autopilot built every session on the mother branch, uncommitted, to land as one change.
- A cross-module `reuse_existing` whose match is file-exported but not in its module's
  surface has `public_api: true` (it must join the surface). The field changes; delivery
  does not, since such a finding already fails `scope`.
- Gaps found while building, written into the pipeline reference's known gaps: the surface
  does not follow an imported name exported again, a bare specifier or a tsconfig `paths`
  alias, nor members of an anonymous `export default class`; a package whose `outDir` is only
  in a root tsconfig it does not extend gets no surface.

## What is left

- Choose `module_map` for phase 1 from the comparison runs —
  [backlog entry](../../../backlog.md#choose-the-module-map-setting-from-phase-1)
- Follow more of the public surface —
  [backlog entry](../../../backlog.md#public-surface-gaps-imported-names-and-path-aliases)
- Cache or batch the map's reads —
  [backlog entry](../../../backlog.md#cache-or-batch-the-module-maps-reads)
- Nx tags and JSON ESLint boundaries as another source —
  [backlog entry](../../../backlog.md#nx-project-tags-as-a-module-map-source)
