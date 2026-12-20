---
kind: decision
date: 2026-12-20
status: current
---

# ADR-0038: A module map read from the repository's own declarations gives stage 8 facts, never a gate

- **Status:** Accepted (2026-12-20), on the user's approval of the rationalisation plan
  that day. Written under autopilot; the user reads the text in the effort's report, and
  the merge answer is the acceptance.
- **Date:** 2026-12-20
- **Supersedes:**
  [ADR-0027](./0027-findings-are-facts-and-the-caller-decides.md), decisions 14 to 19, which
  restated [ADR-0012](./0012-module-map-from-repository-declarations.md) without its scope,
  `public_api`, `dependency` field and delivery condition. Restated unchanged in substance
  and shorter: the exact files and fields read, and how globs and entries resolve, are the
  pipeline reference's, not this ADR's. The decision map below says where each went.
- **Builds on:** [ADR-0033](./0033-chains-of-filters-with-ports-and-two-composition-roots.md),
  decisions 2 to 4 (the map is a `model/` value; `module_map.py` is an adapter module with
  no port, read through the `Repo` port by `pipeline.py`);
  [ADR-0035](./0035-findings-are-facts-and-the-caller-decides-each-one.md), decisions 2
  and 5 (a finding's facts, `company` and `existing` among them; both sides must be able to
  import shared code).

## Context

The spec's F14 asks for each unit's module to be computed, not judged. Phase 0 built only a
fallback: the first directory under a source root is the module (`module_of`). In a
workspace monorepo that calls every package one module, and it knows nothing of which
module may depend on which. ADR-0012 (2026-11-27) read a module map from the repository's
own declarations, with an override file, to give stage 8 scope and dependency facts for the
judge's delivery rule. ADR-0027 (2026-12-14) removed the judge and the delivery rule, kept
the map for the facts a finding still states, and restated ADR-0012 as its decisions 14 to
19, inside an ADR about findings.

The map's facts are now three: where each unit sits, the modules `company` counts, and
whether both sides of a pair may import the unit `existing` names. That is what this ADR
restates, as one subject in one file, with the detail of the manifests left to the
reference that already holds it.

## Decision

In the context of stage 8's facts about modules, facing a module map whose decisions lived
inside the ADR on findings, we decided for **a pure module map, derived from the target
repository's declarative files and an override file it keeps, that only the override can
make strict, read by stage 8 alone for facts, opt-in and failing open** (and against a
hand-written map alone, running the repository's tool configs, or letting the map gate a
finding) to achieve module facts that track the code without upkeep, accepting a reader of
several manifest formats that today covers JavaScript and TypeScript workspaces only.

1. **A `ModuleMap` is a pure value in `model/`.** It names each module, the paths it owns,
   its entry files and the modules it may depend on. It answers which module a file is in,
   and whether one module may depend on another: `allowed`, `forbidden` or `unknown`. The
   F14 fallback (`module_of`, each directory under a source root a module) is a `ModuleMap`
   too, so stage 8 asks one interface either way.
2. **It is derived from declarations, never from executed code.** An adapter module reads
   the repository's declarative files through the `Repo` port at the revision checked:
   workspace manifests give the modules, package manifests and project references the
   allowed edges, and package entry points the entry files. A config written in a
   programming language is not run; what it holds goes in the override file. The map is
   data `pipeline.py` builds and passes to stage 8; there is no port for it. The
   [pipeline reference](../reference/diff-check-pipeline.md#modules-derived-from-workspace-manifests)
   lists the files and fields read.
3. **An override file in the repository has the last word.** `.toki/modules.toml`, when
   present, adds modules, replaces derived ones of the same name (and wins a tie with one),
   declares entry files and allowed dependencies, and can turn derivation off. It is
   reviewed with the code it describes. The
   [pipeline reference](../reference/diff-check-pipeline.md#the-module-map-override-file)
   owns its format.
4. **Only the override forbids.** Manifests record what a package imports today, not what it
   may import, so a derived edge makes a dependency `allowed` and its absence leaves it
   `unknown`. A dependency is `forbidden` only when an override module lists `depends_on`
   and the target is not in it. `unknown` never counts as `forbidden`.
5. **Stage 8 reads the map for facts, and nothing else reads it.** The map says where each
   unit of a finding sits, which modules `company` counts, and whether both sides may import
   the unit `existing` names (`allowed` or `unknown`; a candidate either side is `forbidden`
   to depend on is not offered). It gives no scope, `public_api`, `dependency` field or
   delivery condition, and it never drops or holds back a finding. Search, the index, the
   embedder and the sweep do not see it; where search ranks a hash pair's match by module,
   it uses the F14 fallback (`module_of`) whatever the config's map
   ([ADR-0036](./0036-copies-are-proven-by-normalised-hash-and-search-has-no-statement-windows.md),
   decision 8).
6. **It is opt-in by config, and fails open.** `Config.module_map` picks `fallback` or
   `repository`; which shipped configs set which, the
   [configuration reference](../reference/configuration.md) owns. A derived file that
   cannot be read loses only the facts it gives; an override that cannot be read makes the
   check use the fallback. Both are logged (N6). The findings output names the map's source
   and a digest of the files it was built from.

### Alternatives considered

- **Leave decisions 14 to 19 in ADR-0027.** The module map would stay the subject of an ADR
  about findings, whose other decisions have gone to [ADR-0034](./0034-code-goes-only-where-the-person-running-it-names.md), ADR-0035 and [ADR-0037](./0037-a-report-only-sweep-lists-copy-groups-for-a-reader-to-decide.md).
- **Restate ADR-0012 in full, with the manifests' fields.** Those details (which manifest,
  which key, how a build path maps back to its source) change with each language the map
  learns, and the pipeline reference already holds them.
- **A hand-written map alone, or running the repository's tool configs.** As ADR-0012
  found: a hand-written map duplicates the manifests and drifts unnoticed (it is kept as
  the override, for what manifests cannot say); running a tool config runs the target's
  code and needs its toolchain installed.

## Consequences

- **Positive:** one short file says what the map is for, now that no gate reads it. A new
  manifest format or field is a change to the adapter and the reference, not an ADR.
- **Negative / accepted trade-offs:** derivation reads JavaScript and TypeScript workspace
  manifests only, so a Python repository gets the fallback unless it writes an override. A
  repository whose dependency rules live only in code configs gets `unknown` until it does.
  Every finding's modules depend on repository files as well as the config version, so the
  output records the map's digest.
- **Invariants this protects:** no stage reads a manifest; stage 8 gets a `ModuleMap` value.
  No target code is executed to build the map. A missing or broken map never blocks a check
  (N6). `unknown` never counts as `forbidden`. The map never removes a finding.

## Decision map

Every decision of the ADR this supersedes in part, and where it is now.

| Old decision | Now |
|---|---|
| ADR-0027 d14 (`ModuleMap` a pure value; what it names and answers; `module_of` as a map) | d1 |
| ADR-0027 d15 (derived from declarations by an adapter through `Repo`; nothing executed; no new port) | d2; the files and fields read moved to the [pipeline reference](../reference/diff-check-pipeline.md#modules-derived-from-workspace-manifests) |
| ADR-0027 d15 (manifest formats: JSON, JSONC, YAML, TOML) | moved to the pipeline reference, which lists what is read as built |
| ADR-0027 d16 (the override file has the last word, wins a glob tie; reviewed with the code) | d3; its format in the [pipeline reference](../reference/diff-check-pipeline.md#the-module-map-override-file) |
| ADR-0027 d17 (only the override forbids; `unknown` never `forbidden`) | d4 |
| ADR-0027 d18 (stage 8 uses the map for facts; no scope, `public_api`, `dependency` or delivery; search, index and embedder do not see it) | d5 |
| ADR-0027 d19 (opt-in by config version; fails open, logged; source and digest in the output) | d6; which configs set it moved to the configuration reference |
| ADR-0027 Supersedes line, ADR-0012 d1–d6 and its first amendment | through ADR-0027 d14–d19 above; ADR-0012 d5's scope, `public_api`, `dependency` and delivery condition lapsed with the delivery rule in ADR-0027 |

## References

- [Pipeline reference](../reference/diff-check-pipeline.md): stage 8, the
  [override file](../reference/diff-check-pipeline.md#the-module-map-override-file) and
  [modules derived from workspace manifests](../reference/diff-check-pipeline.md#modules-derived-from-workspace-manifests).
- [Configuration reference](../reference/configuration.md): `module_map` and `source_roots`.
- [ADR-0012](./0012-module-map-from-repository-declarations.md) and the
  [module map record](../records/2026/2026-11-27-module-map/README.md): the evidence,
  alternatives and design behind the map.
- [Spec](../specifications/toki-diff-driven-similar-function-detection.md): F14 and N6.
