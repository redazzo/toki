---
kind: reference
status: current
updated: 2026-12-13
owns: [diff-check-pipeline, data-model, ports, findings-schema, composition-root, cli, sweep]
---

# Diff-check pipeline

How the diff check is put together: the shared data model in `src/toki/model/`, the ports
in `src/toki/ports/`, the stage chain, and the findings JSON. What each stage should do,
and why, is in the [spec](../specifications/toki-diff-driven-similar-function-detection.md); this doc
does not restate it. Why it is built as pipes and filters with ports is
[ADR-0001](../decisions/0001-pipes-and-filters-with-hexagonal-edges.md). It also owns the
sweep, `toki sweep`: a second chain over a whole build that reuses stages 5 and 7 between
filters of its own
([ADR-0015](../decisions/0015-report-only-sweep-for-copies-and-near-copies.md); its
[composition](#composition-pipelinepy-and-clipy) and [report](#the-sweep-report)).

## The pipeline in one paragraph

Eight stages, one filter module each in `src/toki/stages/`, pass typed values from
`toki.model` along a chain. Every service a stage needs (git, the parser, the embedding
model, the vector index, the LLM judge, the store) reaches it as a port, a `typing.Protocol`
from `toki.ports`, passed in as an argument. Adapters in `src/toki/adapters/`
implement the ports, and only `pipeline.py` and `cli.py` wire them in (ADR-0001). Each port
also has an in-memory fake in `tests/fakes/`, so a stage is tested without models, git or
network.

```
 Repo, Parser ─► map_units ─► prepare ─► embed ─► search ─► suppress ─► align ─► judge ─► merge_emit ─► findings JSON
                 DiffUnits    Unit       Vector   Pair      Pair        Pair     Pair      Finding
                             (Embedder) (VectorIndex) (Store,     (Embedder) (Judge)
                                                      VectorIndex)
```

## Data model

All types are frozen dataclasses or `StrEnum`s, importable from `toki.model`. A stage
enriches a value with `dataclasses.replace`, never by mutation.

| Type | Module | What it is |
|---|---|---|
| `LineRange` | `ranges.py` | Inclusive, 1-based line range; `overlaps`, `contains`, `to_list` |
| `Unit` | `units.py` | A function or sub-block (`Level`; `UNIT_LEVELS` holds both; statement windows, a third level, are gone, [ADR-0016](../decisions/0016-no-statement-windows.md)), with code, `Token`s and `StatementNode`s (character offsets into `code`; a statement's `nodes` counts the named syntax nodes wholly inside it, comments left out, a compound statement's header counting only its own; `None` only in a unit not made by the parser, since the store refuses a statement without one), export status and, for a block, its `parent` function's id. `map_units` adds `change` and `changed_lines`; `prepare` adds `normalised` and `fingerprint`, and with hash proof on `runs` (its `StatementRun`s: lines, named nodes, `fingerprint` and `raw` hash of each run of `RUN_LENGTH` = 4 statements that reaches `Config.hash_min_nodes`) and `hash_only` (kept under F4's floor for its runs alone, with no vector; [ADR-0017](../decisions/0017-prove-copies-by-normalised-hash.md)) |
| `Unit.id` | `units.py` | `file:symbol:level:start-end`, stable within one revision; the key of the index and the store |
| `Structure` | `units.py` | A unit's cheap structural features from stage 3: nesting depth, loop count, call count |
| `UnitRef` | `units.py` | A unit's location without its code, as findings carry it |
| `Hunk`, `FileDiff` | `units.py` | A diff in git's terms; a path is `None` for an added or deleted file |
| `LineCommit` | `units.py` | One commit of a line range's history: `sha`, committer `date` (ISO 8601), `parents`, `path` (the range's file in that commit, as the history followed it), `files` (every file it touched against its first parent, so their count tells a bulk commit), `renames` (every `(old, new)` pair git detected in it); `renamed_path` says whether `path` itself was renamed there, which, on a history's oldest commit, means the history before the move was not followed |
| `Family`, `FamilyMember`, `FamilyCommit`, `Link`, `FamilyFacts` | `families.py` | A family of copies, proposed by path or history, not judged ([ADR-0025](../decisions/0025-families-are-facts-for-the-caller.md)). A `Link` is one proposal: a member for a shown finding's unit, by `LinkBasis` `mirror` (a mirrored path) or `cochange` (with the commits the two share). A `FamilyMember` is a unit (`UnitRef`), its module, `in_diff` (its lines are the head's, else the base's), its line history (`LineCommit`s, newest first, read where its current lines are, so a branch commit to it is in it; left out of the JSON), `history_read` and `importable` (a `Dependency`: whether every other member's module may depend on its module; `None` until set). `families(...)` joins the linked units into `Family`s: `members` (the shown findings' units first, in shown order; one member a place, `place_of`, the first given winning), `links`, `commits` (`FamilyCommit`s: the non-bulk commits that changed two or more members, or that are holes, newest first, each with the positions of the members it `changed` and `missed` and `branch`) and `finding_ids` (the shown findings with a unit among the members). `holes` are the commits with a member `missed`; `history_read` is false when any member's was not; `family_id` is `y-` and 16 hex digits over the members' places, sorted, for reference only (B4); `to_dict()` names members by position. `FamilyFacts` is the families stage's output: its `families`, and `not_read`, the ids of the shown findings it did not read because the time budget ran out |
| `DiffUnits` | `units.py` | Stage 1's output: units to check, and the `excluded` index ids (F3) |
| `Hit` | `findings.py` | One vector-index result: unit id and score |
| `Pair` | `findings.py` | A new unit and a candidate, with `Scores` (the cosine, `None` for a proven pair with a hash-only unit, and the alignment score; `Scores.cosine` gives the cosine where it must exist, raising `ValueError` on `None`: the sweep and the experiments read it), `MatchedRange`s, their `RangeSource` (`alignment`, `judge`, or `proof` for a proven pair's equal runs), the `Judgement` (`cached` when it came from the verdict cache), and for a proven pair its `Proof` (`form`, a `ProofForm`: `verbatim` or `renamed`; `bucket`, the functions other than the new unit's that share the hash; `region` and `differs`, what the judge is told, stage 4; `reversed()` swaps the sides; [ADR-0017](../decisions/0017-prove-copies-by-normalised-hash.md)), and from stage 4 its `Company` (`basis`, a `CompanyBasis`: `run` or `hits`; `members`, `Member`s: a `UnitRef`, its module and whether it is in the diff; `at_least`; `run`; `count`, `files` and `modules`; `new`, the new unit as a member, left out of the JSON; `reversed(match)` swaps the sides; [the findings schema](#findings-schema)), `None` for a sweep pair, and from stage 4 its `existing`: a tuple of at most `EXISTING_KEPT` (3) `Existing` candidates (`unit`, a `UnitRef`; `score_new` and `score_match`; `in_company`; `importable`, a `Dependency` that stage 8 sets, `None` until then), `()` when searched and none found, `None` when not searched (a block pair, a pair with a hash-only side, or a sweep pair). `label` is `"<new id> ~ <match id>"`; `fingerprints(stage)` gives both units' fingerprints, `locations(stage)` their location ids (`location_id` with prefix `l-` over each unit's file, symbol, level and fingerprint), and `key(stage)` the `pair_fingerprint` of the fingerprints, or of the location ids for a proven pair whose two fingerprints are equal, each raising `StageError` for `stage` when `prepare` has not run; `verdict_key` is the verdict-cache key (with the proof's form for a proven pair), and `placeless_verdict_key` the older key without the units' places, which only the experiments read old stores by |
| `Judgement` | `findings.py` | The judge's `Verdict`, `Confidence`, proposed change, reasoning, ranges when alignment is off, and `failed_guardrail` when bad ranges were removed; `to_dict()`/`from_dict()` give the JSON form the verdict cache stores |
| `Finding` | `findings.py` | One finding; `to_dict()` gives the JSON below |
| `Suppression` | `records.py` | A suppression-list entry (F10): both units' code fingerprints, their stage 3 vectors (both, or neither for a proven pair's entry), the reason, the `config_version` those vectors come from, and for the entry of a proven pair whose two fingerprints are equal both units' location ids (`new_location`, `match_location`; both or neither; [ADR-0017](../decisions/0017-prove-copies-by-normalised-hash.md)). `pair_fingerprint` is its order-free key, as `Pair.key` gives it: over the location ids when it has them, else the fingerprints; `vectors_for(fp, fp)` gives the stored vectors in the order asked, whichever unit was `new`, or `None` for an entry without them |
| `FittedTransform` | `records.py` | The transform fitted for one config version (N4). Vectors are `Vector`, a float32 numpy array. `apply_transform(raw, transform, parts=...)` applies it (stages 3 and 6); `width` is the width of its output |
| `OutcomeEvent`, `FailureEvent`, `FamiliesEvent` | `records.py` | Structured events (F12, N6). `OutcomeEvent.for_pair(key, outcome, version, label, reason)` builds the event of a pair that never became a finding: detail `"<reason>: <label>"`, or the label alone. `FamiliesEvent` (`kind`, `detail`, config version) says the families stage gave no families (`families_not_computed`) or none for some findings (`families_partial`) while the check kept its findings |
| `IndexInfo` | `records.py` | What an index build recorded: its id (`build`, unique), the commit, its `BuildKey`, and how many functions and sub-blocks it indexed; `check` picks the build by commit and key |
| `BuildKey` | `records.py` | What a build and its fitted transform are keyed by besides the commit ([ADR-0022](../decisions/0022-index-builds-on-demand-under-a-lock.md), decision 4): the config version, the embedder's `identity` (so a build made on a GPU is not reused on a CPU), and the index format number `INDEX_FORMAT`, bumped by any toki change that alters units, vectors or index records under an unchanged config version; toki's own version is not in it |
| `Config` | `config.py` | The one versioned configuration (N4); invalid values raise `ConfigError`. Its fields, defaults, the stage that reads each one, and the TOML file format are in the [configuration reference](./configuration.md). `config_from_mapping(data)` builds one from plain TOML values, `config_to_mapping(config)` gives them back |
| `Representation` | `config.py` | `original`, `normalised` or `both` (F5, set by E1); `texts(unit)` gives the unit's code in that representation, original first, and raises `ValueError` for a normalised text on a unit `prepare` has not passed; `parts` is how many vectors sit side by side in a unit's row (2 for `both`) |
| `CandidateGroup`, `GroupReport`, `SweepResult`, `DeliberateCopy` | `sweep.py` | The sweep's types ([ADR-0015](../decisions/0015-report-only-sweep-for-copies-and-near-copies.md); [`group`](#the-sweeps-groupunits-vectors-config---groups-scope) builds the `CandidateGroup`s and [`deliberate`](#the-sweeps-deliberategroups-entries) leaves out declared copies, [`emit_groups`](#the-sweeps-emit_groupsgroups-judged-store-config---tuplegroupreport-) makes the `GroupReport`s and [`sweep`](#composition-pipelinepy-and-clipy) chains them). A `CandidateGroup` is a copy or near-copy group (`GroupLayer`) of one level: members by id, the centre, the pairs to judge, its size in named nodes and best cosine; `without(pairs)` drops pairs with their far members; `rank` is its queue order (copies by size, then near-copies by best cosine) and `group_id` is `g-<layer>-` and 16 hex digits made like a `finding_id`. A `GroupReport` holds its pairs after judging; `status` (`GroupStatus`) is `delivered` when a pair is `reuse_existing` or `extract_shared` (`CONFIRMED_VERDICTS`), else `unjudged` when a pair has no judgement, else `left_out` when every pair is `not_similar`, else `intentional` (a pair judged `intentional`, near-copy or copy group alike). A `DeliberateCopy` is one entry of the target's `.toki/sweep.toml`; `covers(a, b)` is true when the two files match two different of its globs; a `DeliberateCount` is what one entry left out. `SweepResult.to_dict()` is the sweep's report, with its `roll_up` of the delivered groups ([the sweep report](#the-sweep-report)) |
| `TokiError`, `ConfigError`, `StageError`, `AdapterError`, `JudgeRefusedError` | `errors.py` | Typed errors; `pipeline.py` catches them and fails open. An adapter raises `AdapterError` (naming itself) when its external service fails. `JudgeRefusedError`, an `AdapterError`, is the judge's service declining one pair; stage 7 catches it and drops that pair alone |

Verdict sets: `ACTIONABLE_VERDICTS` (`reuse_existing`, `extract_shared`,
`consolidate_cluster`), and `JUDGE_VERDICTS`, all but `consolidate_cluster`, which no judge
answers: it is reserved ([ADR-0025](../decisions/0025-families-are-facts-for-the-caller.md)). `Config.enabled_verdicts` is the subset the delivery rule lets
through; it is empty by default (report-only).

Shared helpers live beside the types: `merge_ranges` and `overlaps_any` in `ranges.py`;
`path_excluded(path, globs)` (the F4 path-glob match), `glob_matches(path, glob)` (one
glob), `is_repo_glob(glob)` (not empty, not absolute, no `..`: the check both target-repository files make of a declared glob) and `under_root(path, roots)` (the part of a path below a source root matched at any
depth, or `None`: the sweep's scope, where `module_of` matches a root from the top only) in
`paths.py`; `code_fingerprint` (SHA-256 of normalised code, whitespace collapsed),
`abstract_tokens` (the normaliser's token texts: identifiers numbered by first use, literals
by type), `tokens_fingerprint` (`code_fingerprint` of those texts joined by spaces: a unit's
fingerprint, and a statement run's), `raw_fingerprint` (SHA-256 of the token texts as written:
equal on both sides of a verbatim copy) and
`pair_fingerprint` (order-free) and `verdict_key` (both units' exact code and places, in `new`, `match` order, and a proven
pair's proof form; `placeless_verdict_key` is the older key without places, which the
experiments read old stores by) and `location_id(prefix, located)` (a prefix and 16 hex digits over units' file, symbol,
level and fingerprint) in `fingerprint.py`; `finding_id(pair, stage)` (stage 8's id, a
`location_id`) in `findings.py`; `module_of` (the F14 fallback: the first
directory under a source root matched from the top of the path; a root may have several
segments, such as `src/toki`, and the longest root that matches is skipped), `function_of(unit)` (a block's parent id, a
function's own), `fingerprint_of(unit, stage)` and `location_of(unit, stage)` (a unit's
fingerprint, and its file, symbol, level and fingerprint for `location_id`; `StageError` for
`stage` when it has none: finding ids and sweep group ids both use them), `place_of(unit)` (its
file, symbol and level: what the judge is shown of where it is, and what `Pair.verdict_key`
keys beside the code), `named_nodes(unit)`
(the sum of its statements' `nodes`; `ValueError` when one is unknown), `block_symbol(function, kind, n)` and `block_kind(unit)` (a sub-block's symbol, `<function>.<kind>@<n>`, written and read back), `is_callback(unit)` (whether a block is an anonymous callback's body, `CALLBACK_KIND`), `callees(unit)` (the names a unit calls, read off its tokens: each identifier before a `(` token, its last dotted segment, less the unit's own name; by name only, for `search`'s `Existing` candidates), `within(token, start, end)` (whether a token is inside a span; one of no width must be strictly inside), `tokens_in(unit, start, end)` (a unit's tokens inside a
span of its code), `statement_runs(unit)` (each run of `RUN_LENGTH` consecutive statements with its tokens, as `prepare` hashes them and `search` finds a proof's differing tokens) and `with_vectors(units)` (all but the hash-only units, in order: the ones `embed` and the index take) in `units.py`; `components(pairs)` (connected
components, for `group`'s near-copy groups and the roll-up) in `sweep.py`; the shown rule `is_shown(verdict)` (every verdict but `not_similar`, on a `Verdict` or a saved finding's value: what `toki check` prints and the families stage reads history for; ADR-0024) in `findings.py`; and a family's facts in `families.py` (ADR-0025): `mirror_paths(path, groups)` (the same part of a path under a mirror group's other roots, below the longest root that holds it, so roots may nest: `redis/client.py` and `redis/asyncio/client.py`), `is_bulk(commit, bulk_files)` (a commit touching more files than the limit counts for no co-change and makes no hole), `history_was_read(history, shallow)` (false when the clone is shallow, the history is empty, or its oldest commit renamed the unit's file; a unit born whole in its oldest commit has its history read), `cochange_files(path, history, min_shared=, bulk_files=)` (the unit's own file, then the files at least `min_shared` of its non-bulk commits touched, most first, older names followed to current ones: where co-change candidates are looked for), `shared_commits(history, other, bulk_files)` (the non-bulk commits of both histories), and `families(members, links, findings, base=, is_ancestor=, bulk_files=)` (the `Family`s the links make; a commit is a hole when it changed some members and not one that existed then, its oldest commit being that commit or an ancestor of it; one not in the base is the branch's); `apply_transform` and `normalise_rows` (row
L2-normalisation, part by part with `parts` > 1, zero rows kept zero) in `records.py`.

**The module map** ([ADR-0012](../decisions/0012-module-map-from-repository-declarations.md)),
in `modules.py`. A `ModuleMap` holds the declared `Module`s (a name, the path globs it owns,
its entry files or `None`, the modules it may depend on, `strict`, its `public` set or
`None`, and `partial`, true when that set may miss names), its `MapSource`
(`fallback`, `derived`, `override` or `derived+override`), a `digest` of the files it was
read from, public-surface files included (`""` for the fallback), the `source_roots`, and the files it could not read,
each with the facts lost and why (`unread`). `module_of(path)` gives the module with the most specific matching glob (most
whole literal segments before the first wildcard; ties go to the first declared, and a read
map lists override modules before derived ones, so the override wins a tie); a file no
module claims is in `dir:` plus its F14 fallback module, so `src/utils/x.ts` is in
`dir:utils` even beside a declared module named `utils`. `dependency(a, b)` is `allowed`
when `a == b` or `b` is in `a`'s `depends_on`, `forbidden` when `a` is strict and `b` is not
in it (a `dir:` fallback module included), else `unknown`; not transitive. `importable(to, from_)` is `forbidden` when any module of `from_` may not depend on `to`, `allowed` when each may, else `unknown`: the rule a pair's `existing` candidate and a family's members are importable by. `is_strict(name)` is true for a declared strict
module; `open_to_both(a, b)` lists, sorted, the modules both may depend on (each side counts
when the other may depend on it). `is_public(unit)` is `None` when no declared module claims
the unit's file or that module's `public` is `None`; false when the unit is not an exported
function; true when its top-level symbol (`C` for a method `C.m`) is in `public` with its
file; otherwise false, or `None` when the module is `partial`. A missed name must not read
as "not public": for the new unit of a `reuse_existing` that would make removing a public
function look like no API change.
`ModuleMap.fallback(source_roots, unread=())` declares no module,
so every file is in its F14 module: today's rule. `to_dict()` is the findings document's
`module_map` block. `text_hash(text)` and `extend_digest(digest, hashes)` build `ModuleMap.digest`
(the adapter for the files it read, `pipeline.py` for the surface files);
`is_source_file(path)` is true for a `.ts`/`.tsx`/`.mts`/`.cts` file that is not a `.d.*`
declaration.

**Public surface** (`resolve_public(entries, exports_of, files)`, pure). A module's `public`
set is every `(file, local symbol)` its entry files export, directly or through
`export { a as b } from`, `export * from` (every name but `default`) and
`export * as ns from` (every name), followed to any depth with a visited set of
(file, name wanted); it returns the set and whether it is complete. `exports_of(file)`
gives a file's `FileExports` (own names as (exported name, local symbol), its `ReExport`s,
and `opaque`, set for an export form the walk does not model: an exported namespace,
`export =`, `export import`), or `None`. The parser gives an imported name exported again
(`import { g } from "./g"; export { g }`, or `import * as ns`, then `export { ns }`) as a
re-export from the import's source, so the walk follows it. `resolve_specifier` resolves
only a relative specifier, with `source_file`, which `adapters/module_map.py` also uses for
entry files: among `files`, the path itself when it is a `.ts`/`.tsx`/`.mts`/`.cts` source
(not a `.d.*` declaration file); an emitted or declaration name as its source (`.js` and
`.d.ts` as `.ts`, `.tsx`; `.jsx` as `.tsx`; `.mjs` and `.d.mts` as `.mts`, `.ts`, `.tsx`;
`.cjs` and `.d.cts` as `.cts`, `.ts`, `.tsx`), then as the `/index.ts` or `/index.tsx` of a
directory of that name; then the path with `.ts`, `.tsx`, `/index.ts` or `/index.tsx` added. The set is not complete when the walk meets a file `exports_of` gives
`None` for, an `opaque` file, or a specifier that resolves to no file (a package name, a
`paths` alias, a missing file); those names are left out, and the module is `partial`.

## Ports

| Port | Methods |
|---|---|
| `Repo` | `resolve(rev)` (the full commit hash), `files_at(rev)`, `read_file(rev, path)`, `diff(base, head)` with renames; `line_history(rev, path, start, end)`: the commits that changed a line range at `rev`, newest first, followed through edits and renames (`LineCommit`s); `is_shallow()`: whether the clone's history is cut; `is_ancestor(ancestor, rev)`: whether a commit is `rev` or one of its ancestors. The three history methods serve the families stage (ADR-0025) |
| `Parser` | `supports(path)`, `parse(path, source)`: functions, then their sub-blocks; `exports(path, source)`: the file's own exported names and its `export ... from` re-exports (`FileExports`) |
| `Embedder` | `name`, `identity` (names everything that can change a text's vector: the key of the vector cache), `max_tokens`, `count_tokens`, `embed(texts)`, `embed_nodes(text, spans)` (raw vectors; `embed_nodes` takes a text of any length) |
| `VectorIndex` | `add(level, ids, vectors)`, `search(level, queries, k, exclude)` (exclusions before ranking), `vectors(level, ids)` (stored vectors by id, unknown ids left out), `ids(level)` (every id held at a level, in the order added: a loaded build's units, for the sweep), `save(build)`, `load(build)` (each build kept beside the others), `writing()` (held from before `save` until the build is published), `prune(published)` (removes what was saved for builds not published, unless a `writing` is held) |
| `Judge` | `prompt_version`, `classify(pair, verdicts, want_ranges)` (ranges only with `want_ranges`; may raise `JudgeRefusedError`) |
| `Store` | `publish_build` (one build's `IndexInfo` and units with their statement runs, all or nothing; `AdapterError` for a statement without a node count), `get_builds` (the published builds, newest first), `remove_builds` (records, units and runs, all or nothing, and durably), `use_build` (which build `get_units` (units without their `runs`) and `runs_by_fingerprint` read, and `AdapterError` when it is not published or no longer is, or none is chosen), `runs_by_fingerprint(fps)` (the build's `StatementRun`s with those fingerprints, by fingerprint, each with its unit's id, ordered by unit id then lines; [ADR-0017](../decisions/0017-prove-copies-by-normalised-hash.md)), suppression list, verdict cache by (verdict key, cache version: `Config.verdict_cache_version`), fitted transform per `BuildKey` (`put_transform` keeps the first), `put_vectors`/`get_vectors` (the vector cache, by (embedder identity, text hash)), `log_event`, `close()` (the caller that opened the store closes it) |

Ports are `@runtime_checkable`. Every port's failures raise `AdapterError`, the fakes'
included. Where an adapter keeps its files is set when it is built, so
no port takes a path.

## Stages

Each stage is one function in `src/toki/stages/<name>.py`, taking `model/` values and
ports as arguments.

### 1. `map_units(repo, parser, base, head) -> DiffUnits`

Maps the diff from `base` to `head` to units (F1, F3). Files the parser does not support are
skipped on both sides, and so are units its `keep` argument rejects: the check passes
`Config.keeps_kind`, so while `Config.callback_blocks` is off a callback's sub-block is
neither checked, excluded nor counted.

- **Units to check** are the `head` units (functions and sub-blocks) that hold at least one
  added or changed line, by the diff's new-side hunk ranges. Each carries `changed_lines`
  (those ranges cut to the unit, merged) and `change`: `added` when every line of the unit is
  changed, else `modified`. Only the touched sub-blocks of a modified function are included.
  A unit that only lost lines has nothing to check and is left out.
- **Excluded ids** are `base` unit ids, because the index is built at `base` (the spec's
  open question on which commit the index reflects is settled this way for phase 0): every
  unit of a deleted or renamed file, and in a modified file every unit that overlaps a
  removed line or holds a pure insertion point (the pre-change versions). A function moved to
  another file is excluded because its lines are removed from the old file; its new copy is
  checked as `added`. A unit nested in an excluded one (an inner function, a block inside a
  touched function or loop) is excluded too, though untouched: its code is part of the head
  version of the unit around it, which would otherwise find it as a near-duplicate of
  itself. The cost is recall: for this check, other new units cannot match those untouched
  nested units. Other units the diff does not touch are neither checked nor excluded.

### 2. `prepare(units, config) -> tuple[Unit, ...]`

Filters noise and prepares the representation (F4, F5, F10). The pipeline runs the same
function on the diff's units and on every unit of the index build, so the filter is the same
on both sides (F4). Order is kept.

- **The F4 filter** drops a unit when its file matches one of `Config.exclude_globs`, when it
  is an anonymous callback's sub-block (`is_callback`) and `Config.callback_blocks` is off
  (`Config.keeps_kind`; both are `Config.dropped`, dropped whatever the unit's size), or
  when it has fewer statement nodes than `Config.min_statements` (a function, default 5) or
  `Config.min_block_statements` (a sub-block, default 3). Statement nodes are the parser's,
  so a compound statement counts its header and every statement in its bodies. Getters,
  setters and arrow functions with an expression body (one node) fall under the floor. Globs
  match the repo-relative path: `*` and `?` stay within a directory, `**/` spans any number
  of directories (none included), and a trailing `/**` matches everything below. Setting
  `exclude_globs` replaces the defaults (`DEFAULT_EXCLUDE_GLOBS`: `*.test.*`, `*.spec.*`,
  `__tests__/`, `__mocks__/`, `test/`, `tests/`, `fixtures/`, `.d.ts`/`.d.mts`/`.d.cts`,
  `node_modules/`, `vendor/`, `dist/`, `*.generated.*`, at any depth).
- **Normalised code** (`Unit.normalised`) comes from the parser's
  tokens: identifiers become `ID1`, `ID2`, ... numbered by first use within the unit (the
  same name, the same placeholder; property and type names included), literals become their
  type in capitals (`STRING`, `NUMBER`, `BOOLEAN`, `NULL`, `UNDEFINED`, `REGEX`; template
  text is `STRING` around the `${}`), and keywords and punctuation stay. Comments and blank
  lines are dropped; line breaks and each line's indentation are kept, and other space
  between tokens becomes one space. A unit with no tokens keeps its code as written. It is
  made whatever `Config.representation` says, because the fingerprint needs it; later stages
  pick their texts with `Config.representation.texts(unit)`. Python's structure tokens (no
  width) are not in it.
- **The fingerprint** (`Unit.fingerprint`) is `code_fingerprint` over the abstracted tokens
  (Python's structure tokens included) joined by single spaces, so renames, moves, layout and comments leave it unchanged, and a
  change to the logic or to which names are the same changes it. The suppression list keys
  on it (F10); the verdict cache does not (stage 5).
- **Hash proof** ([ADR-0017](../decisions/0017-prove-copies-by-normalised-hash.md)) is off
  while `Config.hash_min_nodes` is 0, and then `prepare` is as above. With it on, every unit
  not `Config.dropped` is normalised and hashed before the statement floor applies.
  `Unit.runs` holds each run of `RUN_LENGTH` (4) consecutive statements, stride 1, whose
  statements' `nodes` sum to at least `hash_min_nodes`, once per lines and hash: its lines
  (the first statement's start to the latest end), its named nodes, its `fingerprint`
  (`tokens_fingerprint` of the run's tokens, identifiers numbered within the run, as the
  `hash_proof` experiment hashed them) and its `raw` hash (`raw_fingerprint`; equal raw hashes
  make a proof `verbatim`, else `renamed`). A run with a statement of unknown node count is
  not hashed. A unit under its statement floor with at least one such run is kept with
  `hash_only` set; one with none is dropped as before. The function of a kept sub-block
  with a run is kept too, `hash_only` if under its floor, so that stage 4 finds the
  function the run belongs to (ADR-0017, decision 1): a callback's body is one statement of
  its function, so its sub-block can hold runs the function lacks. `with_vectors(units)` (`model/units.py`)
  gives the units that are not hash-only, which `embed` keeps. `build_index` stores hash-only
  units with their runs but does not embed them; `check` passes them to `search`, which pairs
  them by hash only.

### 3. `embed` (`stages/embed.py`)

Embeds units, computes their structural features and applies the versioned transform
(spec stage 3, N4). Four functions, so the pipeline can fit the transform once on the index
build and keep it through the `Store`, and a check only applies it, plus the `VectorCache` an
index build uses.

- **`embed_raw(units, embedder, config) -> Vector`** gives one raw vector per unit that is not
  hash-only (`with_vectors`; `embed` skips them too, so rows follow the other units in order), from the
  texts `config.representation.texts(unit)` picks. A text longer than
  `embedder.max_tokens` is split by `split(text, embedder, breaks)`: halved at the
  statement start nearest its middle, then each half again, until every piece fits; the
  normalised text, whose offsets differ from the parser's, is split at line starts, and
  without either a text is split at spaces, then in the middle. Nothing is truncated or
  lost. The unit's vector is the plain mean of its pieces' vectors. With
  `Representation.BOTH` the original and normalised vectors sit side by side (twice as
  wide; `Representation.parts` is 2). All pieces of all units go to the embedder in one `embed`
  call.
- **`VectorCache(store, embedder)`** is an `Embedder` over another, which an index build passes to
  `embed_raw` and `embed` as the embedder; a check does not use it. It keeps the raw vector of each piece in the store under
  `Embedder.identity` and the sha256 of the piece's text, so units, representations,
  transforms and config versions share it. It embeds each text the store lacks once,
  shortest first, 256 at a time, and writes each chunk before the next, so a stopped build
  keeps what it embedded. A vector that is not finite is a `StageError` and is not cached.
  Batching moves a vector by floating-point noise, so a cached vector can differ from a
  fresh one by that much: on hono under `src/toki/configs/v1.toml`, re-indexing 20 or 100 commits later
  against a fresh build gave vectors at cosine 0.9996 or above, and for 95-96% of the 1061
  units the same top-10 set, with scores off by at most 0.0065. Of the (unit, hit) pairs at or over
  0.65, about 1 in 200 differed. Two fresh builds by this code were identical (one
  from before the cache batched differently). Judged findings were not
  compared. `hits` and `misses` count the distinct pieces of each call. Nothing evicts an
  entry.
- **`fit_transform(raw, config) -> FittedTransform`** L2-normalises the raw vectors, then
  fits `config.transform`: `none` (normalise only), `mean_centre` (subtract the mean), or
  `whiten` (mean, then the top `config.whiten_dims` principal directions of the covariance,
  each scaled to unit variance: `matrix` is `d × k`). Directions with no variance in the fit
  set are dropped rather than scaled up, so `k` can be smaller than `whiten_dims`. Fitting
  needs at least two vectors, else `StageError`. Under `Representation.BOTH` each half is
  normalised and fitted on its own: whitening gives a block-diagonal `matrix`, both halves
  kept to the same `k` (the smaller of the two).
- **`apply_transform(raw, transform, *, parts) -> Vector`** normalises, applies
  `(v - mean) @ matrix`, and normalises again, so an inner product of two results is their
  cosine. With `parts` 2 (`Representation.BOTH`) each half is normalised on its own and the
  row scaled by `1/sqrt(2)`, so an inner product is the mean of the original and the
  normalised cosines (D30). `parts` has no default: the transform does not record it, so
  each caller passes `config.representation.parts` (stage 6 passes 1, its node vectors being
  original code). `embed(units,
  embedder, config, transform)` is `embed_raw` then `apply_transform`; no units give a
  `(0, transform.width)` array.
- **`structure(unit) -> Structure`**, from the parser's tokens: `nesting_depth` counts
  nested statement blocks below the unit's body (a brace after `)`, `=>`, `else`, `try`,
  `finally` or `do`; the unit's first brace is its body, so a `case` block, which has none,
  reads one level shallow); `loops` counts `for` and `while`; `calls` counts a name before
  `(` unless it follows `function` or its `)` is followed by `{` or `:` (a declaration),
  `new C()` included.

### 4. `search(units, vectors, excluded, index, store, config) -> tuple[Pair, ...]`

Finds candidate matches for the diff's units (spec stage 4, F3). `units` are stage 2's
output for the diff, `vectors` stage 3's rows for those with a vector (`with_vectors(units)`;
the cosine path below takes only those), `excluded` is `DiffUnits.excluded`.

- **Levels.** A function is searched only against functions and a sub-block only against
  sub-blocks, one `VectorIndex.search` call per level of `UNIT_LEVELS`.
- **Exclusions before ranking (F3).** `excluded` goes to the index, which leaves those ids
  out while it ranks, so the pre-change versions of modified units (functions and their
  sub-blocks), and the units deleted or moved by the diff, never take a top-k slot: a unit
  still gets `top_k` candidates when enough others remain.
- **Diff units against each other.** Each unit is also scored against the diff's other units
  at its level, except one in the same file whose lines overlap it (a block and a block
  nested in it). Index and diff candidates are ranked together; a unit keeps its best
  `Config.top_k`, less any below `Config.embedding_threshold`. A pair of two diff units is
  kept once, with the earlier unit as `new`, unless only the later one is `added`: then it
  is `new`: it is the new copy, so the judge's proposed change names it as what to replace.
- **Output.** One `Pair` per candidate with `Scores.embedding_cosine` set; index hits are
  turned back into units through `Store.get_units`. Pairs are grouped by the unit whose
  search found them, in unit order, best first.
- **Cosine.** Stage 3's `apply_transform` L2-normalises the transformed vectors, so the
  index's inner product is a cosine; neither the stage nor the index normalises again. The
  stage checks every row has length 1 (or 0) and raises `StageError` otherwise, and when an
  index id is missing from the store.
- **Hash pairs** ([ADR-0017](../decisions/0017-prove-copies-by-normalised-hash.md)), only
  while `Config.hash_min_nodes` is above 0; off, the store is not asked. Each diff run at or
  above the floor belongs to its unit's function (a sub-block's run to the function it sits
  in; to the unit itself when that function did not pass `prepare` or is not stored). The
  stage looks the diff runs' fingerprints up once with `Store.runs_by_fingerprint`, and
  fetches the units that hold the runs found, and their functions, with `get_units`. For each
  diff function, in unit order, and each of its fingerprints, the bucket is every other
  function with a run of that fingerprint at or above the floor: indexed ones whose unit and
  function are not in `excluded`, and other diff functions, less one in the same file whose
  lines overlap. A `modified` function skips a fingerprint that its base version (an
  excluded id with its file, symbol and level) holds: the copy was already there (D13). From
  each bucket it takes the nearest function: an indexed function before another diff
  function, so two new copies of an existing function each name the original rather than
  each other; then in the same module (`module_of`, the F14 fallback), then sharing the most
  directories, then by path and id. Of those, it makes at
  most `Config.hash_max_pairs` pairs for that function, the one with the largest run (named
  nodes) first. The cap counts only the pairs made for the function: it can also be the
  match of other diff functions' pairs, so a diff function can be in more, while judge calls
  stay bounded by 3 times the number of diff functions. Runs pair
  across levels; the pair is always function to function, and two diff functions pair once,
  named as the cosine path names them.
- **A proven pair** holds its equal runs as `matched_ranges` (`ranges_source` `proof`), one
  range a stretch: equal runs at one line offset, each overlapping a run already in the
  stretch on both sides, from the first run's start to the last's end on each side. A
  stretch whose new-side lines lie inside another kept range's is left out (same-shaped
  statements pair each run with each, one stretch a line offset), the told region always
  kept, then the widest first. Its `Proof` names the region the judge is told: the stretch
  that holds the largest run (most named nodes, then the first by lines), so two equal runs
  with other code between them are never told as one region. Its `form` is `verbatim` only
  when every run of that stretch has equal `raw` hashes; `differs` lists the identifier and
  literal texts that differ across those runs, in order, each (new, match) pair once, read from the tokens of the units
  that hold the runs (a run whose statements are not found adds none). `bucket` is the
  largest bucket the pair's function was in. When the pair is named the other way round,
  or merged into a cosine pair that is, the proof is `reversed()`. Its cosine is the two units'
  vectors' inner product, or `None` when either is hash-only (ADR-0017 decision 9). A proven pair of
  the same two units as a cosine pair (either way round) is merged into it: the cosine pair
  keeps its place and score and takes the proof, ranges and company. The others follow the cosine
  pairs. A run's lines end at its last statement's first line when that statement is
  compound (a statement node's lines are its header's), so a range can stop short of that
  statement's body. Stages 6 and 7 keep these ranges: neither aligns a proven pair nor asks
  the judge for its ranges.
- **Company** (the [abstractions design](../backlog/abstractions-design.md), 2.1;
  report-only). Every pair carries a `Company`. A cosine pair's is the new unit's other
  candidates (the `top_k`, less those below the threshold), less the match, best first, with
  `at_least` when they filled `top_k`. A proven pair's is the functions of the largest
  bucket its function was in (those `Proof.bucket` counts), nearest the new unit first
  (the bucket's sort key), with the run they share on each side. A proven pair named the
  other way round gets the bucket seen from its new unit; one merged into a cosine pair named
  the other way round gets it `reversed`, the members' order kept.
  It needs no lookup the stage does not already make. The
  [findings schema](#findings-schema) says what each field holds.
- **Existing** (the abstractions design, 2.2 and stage 2; report-only). Once the pairs are
  final (after the merge above), each function pair whose two sides have a vector gets its
  `Existing` candidates: units that may already do the pair's common job. One batched
  `VectorIndex.search` at the function level on the matches' vectors, for every such pair,
  not-similar ones included: one search per run. The port takes one `exclude` for every row,
  so it excludes only `excluded` and asks for `top_k + 2` hits; each row drops its own two
  sides, so one pair's match stays a candidate for another. A candidate is one of the new
  unit's index hits at the cut (kept from the cosine search, so a proven pair with no cosine
  twin sees them too) that the match's row also finds at or above `embedding_threshold`; not
  a member of a proven pair's company (one more copy of the run, not a helper); and not
  called by both sides by name (`callees`; one that only the match calls stays: the new unit
  may have re-written it inline). A function the diff adds is not indexed, so it is never a
  candidate. Nearest the new unit first, ties by id, at most `EXISTING_KEPT` (3).
  `in_company` marks one of the pair's company members: always so on a cosine pair, whose
  company is the new unit's other hits, so there it is more likely a third near-copy than a
  helper. A block pair, or a pair with a hash-only side, gets `None`.
- **Fail open.** A store that fails the lookup raises its `AdapterError`, and the check fails
  open (N6).

### 5. `suppress(pairs, vectors, index, store, config) -> tuple[Pair, ...]`

The suppression and verdict-cache check (spec stage 5, F10, N4). `vectors` maps the diff
units' ids to their stage 3 vectors; `index` supplies the vectors of index units.

- **Keys.** The suppression list is looked up by `Pair.key`: the `pair_fingerprint` of the
  two units' `fingerprint`s (stage 2's normalised-code fingerprints), so the key is the same
  in either order and survives moves and renames. A proven pair is keyed so too, unless its
  two fingerprints are equal (two whole copies): one entry keyed on them would cover every
  whole copy in its bucket, later copies too, so its key is the `pair_fingerprint` of the two
  units' location ids instead (file, symbol, level and fingerprint each; ADR-0017 decision
  10): its entry covers those two places with that code, and is not found after a move or
  rename. A proven pair of two unequal functions, which share only equal runs, keeps the
  fingerprint key and its entry survives a move or rename (F10). A unit without a fingerprint raises
  `StageError`.
  The verdict cache is looked up by `Pair.verdict_key`, both units' exact code and their
  file, symbol and level, in `new`, `match` order: a verdict's proposed change names which
  unit to change, and its ranges count lines, so it is reused only for the same code in the
  same direction; and the judge is shown each unit's file and symbol, which its text names,
  so pairs of the same code in other places do not share one answer. Line numbers are left
  out, so a verdict survives an edit elsewhere in either file, but not a move to another
  file or a rename; nor, for a sub-block, a block added or removed above it in its function,
  since its symbol holds its position there (`<function>.<kind>@<n>`). A unit `map_units`
  takes as `new` holds a changed line, so on that side this misses only for a block the
  branch itself changed; on the `match` side, and in a sweep run again, any such block
  misses. A check pays these misses inside `time_budget_s` (N2), a sweep within
  `sweep_judge_budget`. A miss is also a fresh draw: the judge sends no sampling parameters,
  so between two rounds of one check a block the branch changed, renumbered by a block added
  above it, can come back with another verdict (N4). For a proven
  pair the key also takes the proof's form, since the pair is asked no ranges and, under
  `p4`, told its proof: its verdict is not reused for the same units unproven, or proven in
  the other form, nor theirs for it.
- **Suppressed pairs.** A pair with a suppression entry is dropped, and a `suppressed`
  `OutcomeEvent` is logged with the pair fingerprint as its `finding_id` (the pair never
  becomes a finding) and `"<new id> ~ <match id>"` as its `detail`. It goes on only when
  either unit has drifted: the cosine distance between its current vector and the one stored
  with the entry is more than `Config.drift_threshold`. Stored vectors are matched to units
  by fingerprint, not by which unit was `new`. A drifted pair goes on without a cached
  verdict, so the judge sees it afresh.
- **Drift distance.** Cosine distance, `1 - cos`, between stage 3's output vectors
  (transformed and unit length), the same space and measure search ranks by. Whitening has
  removed the direction every raw code embedding shares, so a distance there reflects a
  change in the code, and `drift_threshold` and `embedding_threshold` read on one scale.
- **Other config versions.** An entry stored under another config version holds vectors
  from another transform (or model), which cannot be compared, so the pair stays suppressed
  (precision first, N1).
- **Entries without vectors.** An entry stored without vectors (a proven pair's,
  [ADR-0017](../decisions/0017-prove-copies-by-normalised-hash.md)) has no drift check: the
  pair stays suppressed, and no vector is read. The proof is checked again by stage 4 on
  every run, so a pair whose code changed is no longer proven, has another key, and is not
  suppressed by the entry. Nothing in the package writes entries yet.
- **Vectors.** Read only for pairs with an entry: from `vectors` first, then
  `VectorIndex.vectors`. A missing one, or one of another shape, raises `StageError`.
- **Verdict cache.** Every other pair is looked up in the cache under (`Pair.verdict_key`,
  `Config.verdict_cache_version`), the config version and the judge's identity
  ([configuration](./configuration.md#versions)); a hit is attached as `Pair.judgement` with `cached=True`, so stage 7
  skips the pair. Pairs keep their order.

### 6. `align(pairs, embedder, transform, config) -> tuple[Pair, ...]`

Smith-Waterman local alignment over statement-node vectors (spec stage 6, F6, N3). It runs
on the pairs it is given (the shortlist after stage 5); the pipeline skips it when
`Config.alignment_enabled` is false.

- **Node vectors.** Each unit's statement nodes (`Unit.statements`, character spans into
  `Unit.code`) go to `Embedder.embed_nodes` in one call per unit (D9), and the raw vectors
  go through `apply_transform` with the same `FittedTransform` as unit vectors, so a node
  cosine reads on the scale search uses. Alignment always embeds the original code, since
  the spans point into it, whatever `Config.representation` says. A transform of another
  width (e.g. fitted under `Representation.BOTH`) raises `StageError`. A unit shared by
  several pairs is embedded once per call.
- **Scoring.** A matched node pair scores `cos - alignment_tau`, so nodes no more similar
  than the background score below zero and the alignment stays local. Gaps are affine: a
  run of `L` skipped nodes costs `gap_open + (L - 1) * gap_extend` (linear is
  `gap_open == gap_extend`). Affine because `Config` already carries both penalties (N4),
  and a clone with inserted code usually gains a run of statements, which one opening cost
  and a cheaper extension fit better than a per-node charge.
- **DP.** `smith_waterman(a, b, tau, gap_open, gap_extend)` fills Gotoh's three matrices one
  anti-diagonal at a time, each step vectorised in numpy: O(n × m) work, n + m Python
  iterations (about 5 ms for 71 × 38 nodes). The traceback gives the aligned node spans; ties
  prefer stopping, then a match, so an alignment starts and ends on a matched pair.
- **Normalisation.** `normalised_score` divides the raw score by the self-alignment score of
  the unit with fewer nodes, giving 0-1 (no node pair scores more than a node with itself).
  A partial clone inside a larger unit therefore scores up to 1.0.
- **Output.** `scores.alignment` is set, and one `MatchedRange` per pair: from the first
  aligned statement node's first line to the last one's last line, on each side, with
  `ranges_source = alignment`. A pair with no positive alignment gets 0.0 and no ranges. The
  stage drops nothing; `alignment_threshold` belongs to the delivery rule (stage 8).
- **Proven pairs** ([ADR-0017](../decisions/0017-prove-copies-by-normalised-hash.md)) pass
  unchanged, with no alignment score: their ranges are the proof's, and a hash-only unit has
  no statement vectors worth aligning against a short run.

### 7. `judge(pairs, judge, store, config) -> tuple[Pair, ...]`

The LLM judge (spec stage 7, F6, F7, N3, N4). Each pair is classified into one of
`JUDGE_VERDICTS` and gets its `Judgement`; pairs keep their order.

- **Prompt version.** `judge.prompt_version` must equal `Config.prompt_version`, or the
  stage raises `StageError`: verdicts are cached under the config's prompt version, so they
  must come from that prompt.
- **Cached verdicts.** A pair stage 5 marked `cached` is not sent to the judge. Its cached
  judgement goes through the same range checks as a fresh one.
- **Alignment off** (`want_ranges`): the pair's `matched_ranges` are the judge's, with
  `ranges_source = judge`. The pair is dropped when a range is not wholly inside its unit's
  lines (`judge_range_outside_new`, `judge_range_outside_match`), when the adapter reports a
  range that cannot exist (`judge_range_impossible`), or when there are no ranges and the
  verdict is actionable (`judge_ranges_missing`). An `intentional` judgement may have none
  ([ADR-0024](../decisions/0024-intentional-pair-without-ranges-passes-f1-on-its-units.md)).
- **Alignment on:** stage 6's ranges stay; the judge is asked for none, and any it gives are
  removed from the judgement.
- **Proven pairs**, alignment on or off, are treated as under alignment on: the judge is
  asked for no ranges (`want_ranges` false, so the request says they are not needed), and
  the proof's ranges stay (`ranges_source` `proof`). Under prompt `p4` the adapter also
  tells the judge the proof, and for a `verbatim` proof leaves `not_similar` out of the
  verdicts it allows (Claude judge, "Request";
  [ADR-0017](../decisions/0017-prove-copies-by-normalised-hash.md) decision 8). The stage
  passes `JUDGE_VERDICTS` either way and checks the answer against them.
- **Refusals.** A pair the judge's service declines (`JudgeRefusedError`) is dropped
  (`judge_refused`) and not cached; the other pairs go on. Any other judge error propagates,
  and the pipeline fails open (N6).
- **Drops** are logged as `dropped_by_guardrail` outcome events, with the pair fingerprint as
  `finding_id` and `"<guardrail>: <new id> ~ <match id>"` as `detail`.
- **Verdict cache.** Each fresh judgement is stored under (`Pair.verdict_key`,
  `Config.verdict_cache_version`). Its ranges are stored relative to each unit's first line
  (line 1 is the unit's first line), so a cached verdict still points at the right lines after
  the units move within their files. A pair that comes back with `new` and `match` swapped,
  with either unit's code changed in any way, or either unit in another file or under
  another symbol, or proven when it was not (or the other way round, or in the other
  proof form), has another key and is judged afresh. A judgement that fails a range
  check is cached too, so the same pair is not paid for again. Bad ranges are replaced by the
  name of the guardrail they failed (`Judgement.failed_guardrail`), and reused, the pair fails
  it again. An entry cached before that field existed has only no ranges. A unit without a
  fingerprint raises `StageError`.

### 8. `merge_emit(pairs, store, config, module_map) -> tuple[Finding, ...]`

Turns stage 7's judged pairs into findings (spec stage 8, F1, F9, F12, F14, N3, and the
delivery rule). Findings keep the order of the first input pair of their merge group; every
finding is returned, whatever its delivery, so the JSON holds report-only findings too.

- **Range checks**, per pair, in this order. `ranges_missing`: no matched range and an
  actionable verdict, or an `intentional` one whose `ranges_source` is `alignment` (N3,
  ADR-0024; this catches an alignment-on pair for which stage 6 found no positive alignment). `outside_changed_lines`: the new unit is `modified` and no
  matched range's new side overlaps its `changed_lines` (F1); the pair is kept when any one
  range overlaps, with all its ranges. When the match unit is from the same diff, a range
  also passes when its match side holds one of that unit's changed lines (any range, for an
  `added` match unit), so a pair of two diff units passes on the changes of either. An
  `intentional` pair with no ranges (the judge gave none, as ADR-0024 allows) is checked as
  if its one range were the whole of both units, for this check only: it passes when either
  unit has a changed line, and its finding still has no ranges. Stage 1 emits a `modified`
  unit only when it holds a changed line, so on a unit from stage 1 such a pair always
  passes. An `intentional` pair whose ranges miss the changed lines is still dropped. `added` units always pass, and so
  does a `not_similar` pair (it claims no region; the judge dismissed it), which goes on to
  the delivery rule and becomes a `log` finding, so a guardrail drop always means the check
  removed a pair that claimed a similar region. Drops are logged as `dropped_by_guardrail` events with the
  finding id the pair would have had and `"<check>: <new id> ~ <match id>"` as `detail`.
- **Same target (F9).** A unit's root is its own id for a function and its `parent` for a
  sub-block. Two pairs share a target when their new units' roots are equal and their match
  units' roots are equal: a function and its own sub-blocks matching one target function or
  any of its sub-blocks, or two sub-blocks of one function matching the same target. They
  need not overlap. `not_similar` pairs claim no region and are never merged.
- **Widest (F9).** A pair's width is the number of new-unit lines its matched ranges cover
  (merged, so overlaps count once). The widest pair of a group becomes the finding, with its
  own units, ranges, scores, proof, company, `existing` candidates and judgement; the others are left out and not logged. A
  proven pair comes before every unproven one, whatever their widths (ADR-0017 decision 9).
  Ties go to a function over a sub-block, then the longer new unit, then the higher
  embedding cosine (a pair with none after one that has it), then the smaller new and match
  ids. A pair with no ranges has width 0, so it never wins over
  one that has some.
- **Scope (F14, ADR-0012).** `same_module` when `module_map.module_of` is equal for both
  units' files, else `cross_module`. `pipeline.py` passes the map; with `module_map`
  `fallback` it is `ModuleMap.fallback(Config.source_roots)`, where the module is the first
  directory under a source root. Each finding's two modules are worked out once and shared by
  scope, `public_api`, `dependency` and its outcome event.
- **`public_api`**: acting on the verdict would add, remove or re-sign a public symbol. By
  default exported means public (`Unit.exported`, set on functions; sub-blocks are never
  exported). A body that changes but keeps its signature is not an API change.

  | Verdict | What the change does | `public_api` when |
  |---|---|---|
  | `reuse_existing` | Replaces the new unit with a call to the match | the new unit is an exported function (it goes away), or the match is in another file and is not an exported function (it must be exported, after extraction if it is a sub-block) |
  | `extract_shared` | Moves both copies into a new helper both units call | the units are in different files (the helper must be exported) |
  | `consolidate_cluster` | Edits a group the finding does not list | always |
  | `intentional`, `not_similar` | Nothing | never |

  For `reuse_existing`, where the map knows a unit's module surface (`is_public` not
  `None`), that unit is judged by it instead (ADR-0012):
  removing the new unit is public only when it is in its module's surface, not when it is
  only file-exported; a match needs no export when it is in the same file or file-exported,
  and otherwise needs one that is a file export inside one module (not public) and, across
  modules, public unless the match is in its module's surface. A file-exported match in
  another module that is not in its surface is public too: it must join the surface. Under
  the fallback, or for a module with no entry files, `public_api` is as in the table.

- **`dependency`** (ADR-0012, `dependency_of`): whether acting needs a dependency the map
  allows. `null` when both units are in one module.

  | Verdict | `dependency` |
  |---|---|
  | `reuse_existing` | `module_map.dependency(new's module, match's module)` |
  | `extract_shared` | `allowed` when `open_to_both` lists a module; `forbidden` when both modules are strict and none is open to both; else `unknown` |
  | `consolidate_cluster`, `intentional`, `not_similar` | `null` |

  Only an override module with `depends_on` is strict, so under the fallback or a map
  derived from manifests alone `dependency` is never `forbidden`. An `extract_shared` that is
  `allowed` lists the modules open to both in `shared_home` (sorted, at most
  `SHARED_HOME_MAX`, 3); every other finding has an empty `shared_home`.
- **`existing`** (`existing_of`; the abstractions design, 2.2's point 2; report-only): the
  first of the pair's `Existing` candidates that both sides may import, with `importable`
  set. For the candidate's module `m` (`module_map.module_of`, so `dir:` under the fallback,
  as the sides' modules are spelled; not `Member.module`'s plain form) and each side's
  module `s`, `ModuleMap.importable(m, sides)`: `allowed` when `module_map.dependency(s, m)` is `allowed` from both sides (it
  is when `m` is `s`); a candidate either side is `forbidden` to depend on is dropped, so an
  importable runner-up is not lost behind it; otherwise `unknown`. Under the fallback map
  every cross-module dependency is `unknown`, so only a candidate in the pair's own module
  is `allowed`. `null` when no candidate is left or none was searched for. It changes no
  delivery condition.
- **Delivery rule**, exactly as the spec defines it. The conditions, by the names events
  use: `verdict` (actionable and in `Config.enabled_verdicts`), `embedding_score` (cosine at
  least `embedding_threshold`), `alignment_score` (with `alignment_enabled`, alignment at
  least `alignment_threshold`; a missing score fails), `confidence` (`high`), `scope`
  (`same_module` and not `public_api`), `dependency` (not `forbidden`). A proven finding
  meets `embedding_score` and `alignment_score` by its proof, whatever its scores, a `null`
  cosine included (ADR-0017 decision 9). All hold: `deliver`.
  Only `scope` fails: `escalate`. Otherwise `log`, so a cross-module finding that needs a
  forbidden dependency is logged, not escalated; a report-only run still shows it to the
  invoking LLM (ADR-0024). With phase 0's empty `enabled_verdicts`, every finding is `log`.
- **Finding ids** are `f-` and 16 hex digits of a SHA-256 over each unit's file, symbol,
  level and fingerprint (new unit first), not its lines: the same pair of locations with
  the same code gets the same id on every run, through edits elsewhere in the file, and a
  new id when either unit's code changes. A second finding with the same id in one run gets
  `-2`, `-3`, and so on, in output order. A unit without a fingerprint, or a pair without a
  judgement or `ranges_source`, raises `StageError`.
- **Outcome events (F12).** One per finding: `delivered`, `escalated` or `logged`, with
  `detail` `"failed: <condition>, ..."` naming the conditions that failed (none when
  delivered), `new_module` and `match_module` (each unit's module in the map), and
  `scope_fallback`, the scope the F14 fallback gives, for phase 1's comparison of the two,
  and the finding's `dependency` (ADR-0012). Events of pairs that never became findings
  leave these four `null`. A `not_similar` pair is a finding with outcome `logged` and
  `detail` starting `failed: verdict`, on added and modified units alike; older stores hold
  `dropped_by_guardrail` (`outside_changed_lines`) events for those on modified units,
  written before stage 8 let them pass the range checks.

### The families stage: `family_facts(findings, repo, parser, config, module_map, base, head, *, budget_left) -> FamilyFacts`

`stages/families.py` ([ADR-0025](../decisions/0025-families-are-facts-for-the-caller.md);
the build plan in the [abstractions design](../backlog/abstractions-design.md#build-plan-for-stages-4-and-5-2026-12-13))
proposes the families of copies a check's shown findings (`is_shown`) belong to, by path
or history, with no judge call. It runs after stage 8, on the units of both sides of each
shown finding in shown order: the new unit's lines at `head` (the snapshot commit for
uncommitted work), the match's at `base`. A unit already read for an earlier finding is
not read again. For each unit:

- **Mirrored twins.** Each path `mirror_paths(file, Config.mirror_roots)` gives is parsed at
  the base (`Repo.read_file`, `Parser.parse`) if the base has it; the first unit of the
  same symbol and level is a member (`LinkBasis.mirror`), under the statement floor or not.
- **Co-change.** The unit's line history (`Repo.line_history`) gives the files to look in
  (`cochange_files`); the candidates are the base's units of the unit's level in them, less
  the unit and the units nested in it or around it in its file (`f`, `f.g`), the nearest
  first in its own file and in line order in the others, at most
  `Config.cochange_max_candidates`. A candidate whose own line history at the base shares
  at least `Config.cochange_min_commits` non-bulk commits (`shared_commits`, more than
  `Config.cochange_bulk_files` files is bulk) is a member (`LinkBasis.cochange`).

Units `Config.dropped` drops (`exclude_globs`, callback blocks while off) are never members.
Every member but the findings' own units is read at the base. `families(...)` joins the
links into `Family`s (the findings' units first, so a diff unit wins its place over its base
copy), with `is_ancestor` from `Repo`, and each member gets `importable`, whether every
other member's module may depend on its module (`ModuleMap.importable`). Histories and
parsed files are read once a run. `budget_left` is asked before each line history is read;
when it says no, the finding being read loses what was read for it and it and every later
shown finding are `FamilyFacts.not_read`, so the lowest-ranked lose their families first.
It is the one stage given the budget as a callback rather than stopped by
`BudgetExceededError` between stages: its facts are optional, so a partial result is kept
rather than raised (N2, N6). A port's `AdapterError` is raised for the caller to fail open on. With no shown finding it
reads nothing. `pipeline.check` runs it after stage 8 in a try of its own, within the time
budget ([Composition](#composition-pipelinepy-and-clipy)). What it gives goes to [the findings
document](#the-findings-document) and `toki check --json` only; `toki check`'s text and the
instruction text do not mention families, since stage 4's measurement did not pass its rule.

### The sweep's `group(units, vectors, config) -> (groups, scope)`

A filter of the sweep, not of the check ([ADR-0015](../decisions/0015-report-only-sweep-for-copies-and-near-copies.md);
the chain is [`sweep`](#composition-pipelinepy-and-clipy)). It takes a build's units, any
level, and `vectors` for at least every unit in scope, and returns `CandidateGroup`s in
queue order (`rank`) with the number of in-scope units per level.

- **Scope** (`in_scope(unit, config)`): a function or block that stage 2's filter keeps
  (`Config.is_noise`: at least `Config.statement_floor(level)` statements, that is
  `min_statements` or `min_block_statements`, and not `Config.dropped`), under a
  `source_roots` entry at any depth (`under_root`). Out-of-scope units are read only for a
  block's function's `exported`.
- **Copy groups**, per level: in-scope units with equal fingerprints and at least
  `sweep_copy_nodes` named nodes (`named_nodes`), spanning two or more functions. A block
  group whose members all sit in the members of one function group is folded into it and
  not queued. `nodes` is the largest member's size.
- **Near-copy groups**, per level: pairs in different functions, each in the other's top
  `sweep_top_k` by cosine (brute force over unit-length vectors, in chunks of 1,024 rows), at
  `sweep_near_cut` or more, joined into connected groups. `nodes` is 0. Before the top-k is
  taken, a unit's own copy-group mates (folded groups included) are masked out, as units of
  its own function are, so a unit with `sweep_top_k` or more exact copies still finds its
  near variants; at block level, so are blocks whose function shares a function copy group
  with the unit's function, since that group already reports them.
- **Pairs:** the centre is the member with the highest summed cosine to the others, ties by
  id. It is paired with each member outside its own function, so no pair joins two units of
  one function (a member of the centre's function is not judged). In a near-copy group the
  centre is also not paired with a member of its own copy group, or (blocks) with a block
  whose function shares the centre's function copy group: the copy group covers those. `new` is the unexported
  unit (a block takes its function's `exported`), else the later id: the same every run, so
  the verdict cache answers a rerun. A pair's `embedding_cosine` is the two members' cosine;
  `best_cosine` is the highest cosine between two members of different functions.
- An in-scope unit with no vector, no fingerprint or no node count raises `StageError`.

### The sweep's `deliberate(groups, entries)`

A filter of the sweep ([ADR-0015](../decisions/0015-report-only-sweep-for-copies-and-near-copies.md),
decision 5; spec A6). It takes `group`'s `CandidateGroup`s and the `DeliberateCopy` entries
of the target's [sweep file](#the-sweep-file), and returns the groups to judge, in queue
order, with one `DeliberateCount` per entry, in file order.

- A pair is left out when its two units' files match two different globs of one entry
  (`DeliberateCopy.covers`); two files matching the same glob are not a declared copy. A pair
  two entries cover counts for the first.
- The member on the far side of a left-out pair leaves the group; the centre and the
  members of its function stay (`CandidateGroup.without`, which `sweep` also uses for pairs
  on the suppression list). Its `best_cosine` becomes the highest cosine of the pairs
  left (the cosines between other members are not known here), and the queue is sorted
  again by `rank`.
- A group with no pair left is dropped and counted in `groups` for each entry that left out
  one of its pairs. A count's `pairs` is the pairs that entry left out, in kept and dropped
  groups alike.

### The sweep's `emit_groups(groups, judged, store, config) -> tuple[GroupReport, ...]`

The sweep's last filter (ADR-0015, decisions 2 to 4; spec A1, A8). It takes the groups
`sweep` queued and `judged`, the judged pairs by `Pair.label`, and returns one `GroupReport`
per group, in the order given: the order `sweep` judged them in, which suppression can leave
out of `rank` order. A pair not in `judged` stays unjudged: its group was not
reached, its judge call failed, or a guardrail dropped the judge's answer (logged by stage 7).
`GroupReport.status` gives the group's section ([data model](#data-model)). Each group
logs one `OutcomeEvent` with its `group_id` as `finding_id`: outcome `delivered`, `logged`
(intentional and left out) or `unresolved` (unjudged), and `detail` `sweep <status>: <layer>
<level>, <n> members, centre <id>`.

## Composition: `pipeline.py` and `cli.py`

`pipeline.py` is the composition root (ADR-0001): the only module besides `cli.py` that
builds adapters (`commands.py` calls its functions and imports the two adapter modules it
needs, building none; ADR-0021, decision 3). Its three functions take ports, so tests run them on fakes
(`tests/test_pipeline.py`, `tests/test_sweep_pipeline.py`).

- **`build_index(repo, parser, embedder, index, store, config, rev, *, prune=True, progress=None) -> IndexResult`**
  resolves `rev` to a commit, parses every supported file at it that no
  `Config.exclude_globs` pattern matches (excluded files are never read; `parse_at`, which
  the experiment scripts reuse, and which drops the units `Config.keeps_kind` rejects),
  keeps the units `prepare`
  passes (both levels), embeds those that are not hash-only with `embed_raw` and a `VectorCache`, and fills `index` with them; when
  `prepare` keeps no unit with a vector it raises `NothingToIndexError` (a `StageError`) and builds nothing. Hash-only units
  ([ADR-0017](../decisions/0017-prove-copies-by-normalised-hash.md)) go in the store with the
  others, runs and all, but not in `index` or the `IndexInfo` counts; the result's `hash_only`
  counts them. Each
  build has a new id: `index.save(build)` writes the vectors under it, then
  `store.publish_build` adds the units and the `IndexInfo` in one step. A build that stops
  part-way leaves the earlier builds as they were, and no check can read it; only the vectors
  it cached are used again
  ([ADR-0022](../decisions/0022-index-builds-on-demand-under-a-lock.md)). The build is keyed by its commit and `BuildKey(config.version,
  embedder.identity)`. Once published, with `prune`, it
  prunes (`prune_builds(store, index)`, which `using_build` calls too): `old_builds` removes every build of an index format other than `INDEX_FORMAT`, and
  keeps, per build key, the latest build of each of the
  `KEEP_COMMITS` (5) most recently built commits; `store.remove_builds` removes the rest, then
  `index.prune` removes the files of every build with no record, stopped ones included. Any
  exception there is the result's `prune_error`, the build stands, and `cli.py` says so on
  stderr. The `run_*` functions pass `prune=False` and prune only when no other run holds
  the lock (below). The transform is
  fitted **once per build key, on both levels' vectors together**: when the store
  already holds one for the key it is reused, so a rebuild at a new commit keeps
  the space the thresholds were set in (N4). The store keeps the first one it is given, and a
  build reads it back, so builds that fit at the same time share one. One transform serves both levels because the
  store keeps one per key and stage 6 applies the same one to node vectors; E1 or E3
  may revisit per-level fitting. No statement windows are made
  ([ADR-0016](../decisions/0016-no-statement-windows.md)). The result names the commit, counts, the distinct
  pieces read from the vector cache and embedded (`vectors_cached`, `vectors_embedded`), `builds_pruned` (records removed), `prune_error` (null when none) and seconds per step
  (parse, prepare, embed, fit_transform, index, store, prune). Errors propagate: an index build is
  run by hand and does not fail open. No unit passing the filter is a `StageError`. The
  summary (`to_dict`) also names the `build` id, the key's `embedder` and `index_format`,
  and `reused` (false for a build).
- **`reusable_build(repo, store, key, rev) -> IndexInfo | None`** is the build a command
  uses instead of building
  ([ADR-0022](../decisions/0022-index-builds-on-demand-under-a-lock.md), decision 5): `find_build`'s
  latest build of `rev`'s commit under the `BuildKey`, or `None` when there is none.
  **`embedder_identity(config)`** gives the `identity` `make_embedder(config)` would have
  without loading a model or calling an API (for a local model it imports torch to see the
  device; `hf_embedder.identity_of`, `voyage_embedder.identity_of`), so `sweep` and a reused
  `index` find their build by key. `make_embedder` and `embedder_identity` choose the adapter
  in one private helper, which hands a local model `Config.embedding_instruction` in all
  three (the embedder, its identity and `embedder_readiness`), so a build made with an
  instruction is looked up under a key that names it. An embedder a caller builds itself is
  checked against the config: its `name` must be `Config.embedding_model`, and under an
  instruction its `identity` must end with that instruction's suffix (the same private helper
  gives it, from `hf_embedder.instruction_suffix`), so an embedder built without `instruction=` cannot
  embed bare text under an instructed version. **`build_key(config, identity=None)`** is the `BuildKey` of
  `Config.version` and `identity`, `embedder_identity(config)` when none is given; every key
  the pipeline and `experiments/` build comes from it.
  `IndexResult.reused_build` reports it: `reused` true, the record's counts, 0 for files,
  units parsed and vectors, nothing pruned, and seconds for `lookup`, `lock` (the wait for
  the data directory's locks) and `total`.
- **`check(repo, parser, embedder, index, store, judge, config, base, head, *, progress=None) -> CheckResult`**
  runs, in order: `load_index` (resolve both revisions; the
  embedder's `name` must equal `Config.embedding_model`; `find_build` takes the latest
  build of the `--base` commit under `BuildKey(Config.version, embedder.identity)`, and with
  none the `StageError` names the builds there are, each with its commit, config version
  and embedder; the key's transform must exist, else a `StageError`, as for the rest; then
  `load_build`, which loads that build's vectors and has the store read its units, so a build
  published meanwhile changes nothing for the check, and one pruned meanwhile fails it open: at
  the load, or at the next read of units from the store), then, with `Config.module_map` `repository`, a `module_map` step that reads
  the map at `head` with `module_map.read_module_map` and adds each module's public surface
  with `with_public_surfaces` (the files at `head` listed once for both; for every module with entry files: each entry file and each
  file a re-export reaches is read once at `head` and given to `Parser.exports`, then
  `resolve_public`), then stages
  1 to 8 (hash-only units skip stage 3 and are paired by hash in stage 4). Stage 8 gets the map; with `fallback` (the default) it is
  `ModuleMap.fallback(Config.source_roots)` and nothing is read. Stage 6 runs only when `Config.alignment_enabled`. Stage 5 gets the diff units'
  vectors by id and the index. `CheckResult` holds the findings, seconds per stage
  (`latency_s`, plus `setup` when adapters were built first, and `total`) and pair counts
  (`units_touched`, `excluded`, `units_checked`, `pairs_searched`, `pairs_kept`,
  `judge_calls`, `pairs_judged`, `findings`; `units_touched` and `excluded` leave out the
  callbacks' sub-blocks `Config.keeps_kind` drops, as stage 1 does, and so does
  `IndexResult.units_parsed`, since `parse_at` drops them too). After stage 8, `_families`
  runs [the families stage](#the-families-stage-family_factsfindings-repo-parser-config-module_map-base-head--budget_left---familyfacts)
  on the findings, with the resolved commits, the module map and `budget_left` the time
  left; `CheckResult.family_facts` holds what it gave and `families_reason` why it gave
  none for some or all shown findings (both in [the findings document](#the-findings-document)
  as `families` and `families_not_computed`), and its seconds are `latency_s.families`. With
  no shown finding it is not run.
- **Time budget (N2).** The clock starts when `check` is called: in `run_check`, once the
  base build is found or made, so building the adapters, the base build and any wait for
  the lock are outside it, bounded by `--wait`
  ([ADR-0022](../decisions/0022-index-builds-on-demand-under-a-lock.md), decision 6). A
  store write can wait up to 30 s for another run's (`_BUSY_S`, below) inside the budget. A stage starts only while `Config.time_budget_s` remains, and the
  judge, whose calls are the slow part, is wrapped so the budget is checked again before
  each call. A stage already running is not interrupted. Judge calls run one at a time. The
  families stage starts only while budget remains and asks again before each line history
  it reads (`_Run.time_left`), so it may overrun by one `git log -L`.
- **Fail open (N6).** `check` never raises: any exception, a `TokiError` or a bug alike,
  and a spent budget (`BudgetExceededError`) end the run with no findings and a
  `FailureEvent` (the step that was running, the error's type, its message as a person
  reads it, and the config version; the message is a `TokiError`'s `reason`, its text
  without the name of the part that raised it, or for any other error
  `model.reason_of`'s "a bug in toki stopped it (…); please report it") logged through the store; if logging fails too, the result still carries it.
  `KeyboardInterrupt` is not caught. Outcome events a stage logged before the failure stay
  in the log. The families stage fails open on its own and never drops a finding: any
  exception in it, or no time left when it would start, gives no families,
  `families_not_computed` with the reason and every shown finding's id, and a
  `FamiliesEvent` (`kind` `families_not_computed`, `detail` the reason, the config
  version); time running out while it reads keeps the families of the findings it read and
  logs `families_partial` (`detail` how many findings were not read, and why). A failed
  store write there is ignored too. A module map that cannot be read does not fail the check. Each derived file
  it could not read logs a `ModuleMapEvent` (`kind` `module_map_partial`, `file` that file,
  `detail` the facts lost and the error), and the map is used without them. A module whose
  public surface fails (any exception: a file that cannot be read or parsed, or a bug) keeps
  `public` `None` and is listed in `unread` under the file being read when it failed, with
  `public surface of <module>: <error>`, so it logs a `module_map_partial` event too. Any exception in
  the `module_map` step logs a `ModuleMapEvent` (`kind` `module_map_fallback`, `file` the
  override's path for an `OverrideError`, `files at <rev>` when the file listing failed, else
  `the module map`, `detail` the error's type and message) and the check goes on with the
  fallback map (ADR-0012).

- **`sweep(repo, index, store, judge, config, rev, *, key, progress=None) -> SweepResult`** reports the copy and
  near-copy groups of one commit's build ([ADR-0015](../decisions/0015-report-only-sweep-for-copies-and-near-copies.md)).
  It resolves `rev`, loads the latest build of that commit under `key` (the same lookup and
  `StageError` as `load_index`, which says to build it with `toki index --rev`; no transform or embedder needed: `run_sweep`
  passes `build_key(config)`), reads the [sweep file](#the-sweep-file) at the commit, and checks the judge's
  `prompt_version` against the config's. It lists the build's units with `VectorIndex.ids`
  and `Store.get_units`, takes their vectors from the index, counts the units in scope per
  level, and runs [`group`](#the-sweeps-groupunits-vectors-config---groups-scope) and
  [`deliberate`](#the-sweeps-deliberategroups-entries). Then, group by group in queue order,
  stage 5 drops pairs on the suppression list (with their far members; a group left with no
  pair is dropped) and attaches cached verdicts, and stage 7 judges the rest, one pair per
  call. A group is judged only when its uncached pairs fit in what is left of
  `Config.sweep_judge_budget`; one that does not fit is skipped (it stays unjudged) and the
  groups after it are tried, so a head group bigger than the budget blocks nothing. A judge
  call that raises logs a `FailureEvent` (step `judge`, message `<pair label>: <error>`),
  is counted, and leaves that pair unjudged; the sweep goes on, until
  `SWEEP_FAILURES_IN_A_ROW` (3) calls in a row have failed, when it stops judging and the
  groups not yet judged stay unjudged. Suppression still runs on every group. The review stage's time budget does not apply and the sweep does not fail open: a
  setup error (no build, a malformed sweep file, a prompt mismatch, a unit `group` cannot
  use) raises before any judge call. `emit_groups` ends the chain. `SweepResult` holds the
  commit, config version, units in scope and units built per level (`in_scope`, `built`),
  the groups, how many were judged (`judged_groups`: every pair put to the judge or found in
  the cache) and skipped for the budget (`skipped_groups`), the judge calls made (`calls`;
  cached verdicts are not calls, failed calls are), how many failed (`failed_calls`),
  whether failures stopped the judging (`judge_stopped`), why the last failed call failed
  (`judge_error`, its `reason`), and one count per
  deliberate-copies entry. Nothing is written
  to the suppression list; verdicts go into the verdict cache, so a second sweep of the same
  build makes no call for a pair already judged.

- **Progress.** Each of these functions and the `run_*` ones below take an optional
  `progress` callback, `pipeline.Progress`: `(step, done, total)`, `total` None when not
  known ([ADR-0021](../decisions/0021-command-line-for-everyday-use.md), decision 6). The
  pipeline calls it with `build` (done 0) when `_build_of` starts a new build, `model`
  before it makes the embedder (`run_check`'s setup, and a build that makes its own), `parse`
  after each file `parse_at` parses (of the files to parse), `embed` after each
  `Embedder.embed` call with the texts embedded so far (a build's `VectorCache` calls it per
  chunk of 256 pieces; no total), and `judge` as each judge call starts (of the check's
  `judge_calls`; no total in a sweep). Stages never see it: the pipeline reports from its own
  loops and from wrappers around the ports it hands them (`_ReportingEmbedder`, and
  `_CountingJudge`, which counts the judge calls and reports each; the check stacks its
  `_BudgetedJudge` on it, and the sweep stops on its failures in a row). `cli.py` passes it
  in, through `commands.check` for `toki check`.

`run_index(repo_root, data_dir, config, rev, *, rebuild=False, wait_s, waiting, progress,
show_bars)`, `run_check(repo_root, data_dir, config, base, head, *, wait_s, waiting,
progress, show_bars)` and `run_sweep(repo_root, data_dir, config, rev, *, wait_s, waiting,
progress, show_bars)` build the real adapters
through module-level factories (`make_repo`, `make_parser`, `make_embedder`, `make_index`,
`make_store`, `make_judge`) and call the three functions above (`run_sweep` takes its key
from `build_key(config)` and makes a parser and embedder only to build, and raises when an
adapter cannot be built). Each finds the build of its commit (`check`'s base) under the
config's key, or makes it first, through **`using_build(data_dir, store, commit, key, make,
*, wait_s, waiting, rebuild=False)`**
([ADR-0022](../decisions/0022-index-builds-on-demand-under-a-lock.md), decisions 5 to 8):
it holds `data_dir/lock` shared (`home.locked`) for as long as the caller uses the build,
so checks run side by side and a sweep blocks none of them; with no published build (or
with `rebuild`) it takes the key's own lock exclusive (`home.key_lock`) and looks again,
so two first builds of one key build once and the second uses the first's. After the
shared hold ends, a command that made a build prunes only when `home.try_locked` finds no
other holder, and then also deletes the key lock files (`home.remove_key_locks`): a build a
check is using is never pruned under it, and a skipped prune waits for the next build.
`waiting` is called when a run first waits; a wait over `wait_s` raises `LockError` (a
`StageError`). `run_check` fails open at `index` when the build fails and at `lock` when
the wait runs out; a base with no unit to index gives a `CheckResult` with
`nothing_to_index` (status `not_checked`, no failure), and `built` is the `IndexResult` of
the build it made, if any. `run_sweep` raises on a failed build or wait, and gives an empty
`SweepResult` (no group, 0 units built at either level) for a commit with nothing to index. Each factory imports its adapter module when called, and `cli.py` and `commands.py` import
`pipeline` only inside the functions that run `index`, `check` and `sweep`, so `--version`, `--help` and a bad
config exit without loading anthropic, faiss or tree-sitter. The data directory holds
`index/<build>/` (the FAISS files of each build), `index/.lock`, `store.sqlite`, `lock`
and `locks/` (the key locks). The FAISS adapter's own `index/.lock` stays beside the
directory's: `build_index` is also called by `experiments/` and tests that take no
directory lock, and the adapter's lock keeps its `prune` from removing a build being
written by one of them.
`run_check` builds the judge before the embedder, so a missing API key fails before the
model loads, and a failure while building adapters fails open as step `setup`. Tests swap
the factories with `monkeypatch` (`tests/test_cli.py`); no production flag selects fakes.
Without `rebuild`, `run_index` returns the build it finds under
`embedder_identity(config)` as reused, before it makes the parser, embedder or index, so a
reuse loads no model and writes or prunes nothing.

`cli.py` is the command line: `toki check`, `toki status`, `toki setup`, `toki history`, `toki answer`, `toki index`,
`toki sweep`, `toki instructions` and a hidden `toki review`
([ADR-0021](../decisions/0021-command-line-for-everyday-use.md), decisions 1, 4 and 7). The
global options `-C PATH` (the repository, default the one the current directory is in),
`--home DIR`, `--config CONFIG`, `--main BRANCH`, `--wait SECONDS` and `--json` are defined
once (`cli._global_options`) and go before the command or after it; a command's `--help`
shows the ones it uses, and one given after the command overrides one before it. It builds
the one config (`cli._config_of`) from `--config` (a shipped config's name or a TOML file, see the
[configuration reference](./configuration.md#the-toml-file)), else the repository's own
`.toki/config.toml` ([its rules](./configuration.md#the-repositorys-own-config)), else the
shipped `v2` (`cli.DEFAULT_CONFIG`), runs the command and prints what it gives. No command takes a data
directory or the repository as an argument: `index`, `check` and `sweep` use the
repository's `data/` under the home (`home.repo_home_for`, below).

**Output** ([ADR-0021](../decisions/0021-command-line-for-everyday-use.md), decision 5).
Every command but `instructions` prints text on stdout, its outcome in the first line,
whether or not stdout is a terminal; `cli.py` builds it from the result objects
(`_check_text` from `commands.CheckOutcome`, `_status_text` from `commands.Status`, `_setup_text` from `commands.SetupOutcome`, `_history_text` from `commands.History`,
`_answer_text` from `commands.AnswerOutcome`, `_index_text` from the `IndexResult`, `_sweep_text` from the `SweepResult`).
`sweep`'s text starts `toki sweep: 3 groups of copies to look at in <commit>` (or `no group
of copies to look at`), then a line of counts (groups judged, judge calls and how many
failed, groups judged intentional, unjudged and left out), then each delivered group with
its members and the verdict and reasoning of each confirmed pair, and, with `--out`,
`Report written to …`. With
`--json` it prints one JSON document instead, its outcome in `status`: `check` the
`CheckOutcome` (`status` `ok`, `not_checked` or `failed_open`; `base`, `head`, the findings
shown, the findings document's `families` and `families_not_computed` (empty and `null`
unless the check ran; families are in the JSON only: the text does not print them, since
stage 4's measurement did not pass, [the abstractions design](../backlog/abstractions-design.md#stage-4--run-families-as-facts)), `failure` as `stage` and `message`, `rebuild`, the command that rebuilds a damaged
base index, `warnings`, `run_dir` and the files `saved` there; the run's `findings.json`
keeps the whole findings document); `status` the `Status` (`status` `ok` or `problems`,
`repository`, `items` by name, each `found` and `problem`, and `judge_sends_code_to`); `history` its counts (`status` `ok`); `answer` the
`AnswerOutcome` (`status` `ok`, `finding_id`, `run_dir`, `answers_file`, `who`, `llm` or
`user`, and that side's whole `answer` as it now stands); `index` the
`IndexResult` summary with `status` `ok`, or `{"status": "nothing_to_index", "rev", "reason"}`;
`sweep` the sweep report, which leads with `status` (`SweepResult.status`: `ok`,
`nothing_to_index`, or `judge_failed` when every judge call failed; `failed`, with the
reason in `error`, when `--out` cannot be written). Each result object holds its own
`status`; `cli.py` works none out. A command that fails after a valid command line
(exit 1), a bad config, a refused home or a bad `answer` command line (exit 2) prints its
message on stderr and, with `--json`, `{"status": "failed" | "bad_config" | "bad_home" |
"bad_command_line", "error": <the message>}` on stdout. On a terminal the outcome line is coloured (green for nothing to look at, yellow for
findings or groups to look at, red for a check that failed open), unless `NO_COLOR` is set
to anything but empty; never with `--json`. Diagnostics stay on stderr.

**Progress** (decisions 5 and 6). `index`, `check` and `sweep` hand the pipeline a
`cli._Progress` as its `progress` callback. When stderr is a terminal and `--json` is not
given, it redraws one line on stderr, `toki check: parsing files 120 of 450` (loading the
embedding model, parsing files, embedding code: pieces done, asking the judge: pair N of M),
at most ten times a second within a step, and clears it when the command ends. Otherwise it
prints nothing for the steps. Either way, a new build prints one plain line on stderr,
`toki check: building an index of the main branch, which can take a few minutes` (of the
`--commits` base for `check --commits`, of `--rev` for `index` and `sweep`, a full hash cut
to 12 characters), since
a first build takes minutes and a coding session's command may time out. The Hugging Face
download and loading bars follow the progress line: `cli.py` passes `show_bars` (true only
when the line is live) down the same way, through `commands.check` and the `run_*`
functions to `make_embedder` and `HuggingFaceEmbedder`, so they stay off with `--json` and
off a terminal.

`index --rev` and `sweep --rev` default to `HEAD`. `check`, `index` and `sweep` wait up to
`--wait` seconds (default 2400, `home.DEFAULT_WAIT_S`) for the lock, and say on stderr when
they wait ("toki check: waiting for another run on this index", as it waits). `toki check`
and `toki sweep` build the index of their commit first when it has none, and `toki index`
reuses the commit's published build unless `--rebuild` is given (ADR-0022, decision 5): run
it with `--rebuild` on a damaged build, which a plain `index` would reuse. When the commit
has no unit past the F4 filter (`NothingToIndexError`) `index` says so (`toki index: nothing
to index: …`, or its JSON above) and exits 0: an outcome, not a failure. `sweep --out FILE`
writes the report to FILE and prints the text, or the report with `--json`, all the same.
When FILE cannot be written, it says why on stderr, still prints the report, its text under
that line or its document with `status` `failed` and the reason in `error`, and exits 1. On stderr
`sweep` warns of a level with no unit in scope although the build holds units of it (naming
`source_roots` and `.toki/config.toml`), says how many groups the budget left unjudged
(naming `sweep_judge_budget`), that old indexes were not deleted after it made the commit's
build (`prune_error`, as `index` says it), and how many judge calls failed, whether three in a row
stopped the judging, and the last one's reason (`judge_error`); a commit with nothing to
index, or a sweep whose every call failed, its report's first line says, not stderr.

**Messages** (ADR-0021, decision 1). Every message a person can see says what happened, what
it means and the next step, in plain words: no stage name, requirement or decision number,
or Python error class. `tests/test_messages.py` raises each failure a person can meet and
holds it to that. A check that failed prints `toki check: failed while <what it was doing>,
so your work was not checked` (`cli._DOING` words the step `failure.stage` names), the
reason on the next line, any rebuild command, and that the check only reports, so the work
goes on. A command that fails at a step of its own prints `toki <command>: <reason>` on
stderr. Errors from the adapters carry their fix: no API key (set it, or judge through
Claude Code with `judge_backend = "cli"`), no `claude` command (install Claude Code, or judge
through the API), a failed `claude` call (`claude -p hello` to test it), an API error by
status (a refused key, a rate limit, a busy service), git outside a repository (`-C PATH`),
a name that is no commit, no merge base (`--main` or `--commits`), the lock held too long
(`--wait`), a store of another schema (the `rm -f` that deletes it) and a model that cannot
load (the network and disk space). `pipeline` and `cli.py` say what a commit with nothing
to index lacks in one wording, `pipeline.NO_CODE_TO_INDEX`; `home.py` and `git_repo.py` run
git through one function, `git_repo.run_git`, which says that git cannot be run in one wording
(`git_repo.git_missing`) and raises each one's own error (`StepError`, `AdapterError`).
Its caller picks `--out`: a report from a non-public repository never goes inside this
working tree (ADR-0015, decision 7). `toki` with no command prints a start guide
(`cli.START_GUIDE`: the everyday commands, that the first run builds an index, and that
`check` and `sweep` send the code they compare to Anthropic) on stdout and exits 0; with
`--json`, `{"status": "ok", "guide": <the guide>}`. A command line argparse refuses prints
its usage and error on stderr and exits 2; with `--json` anywhere on it, also
`{"status": "bad_command_line", "error": <the error>}` on stdout (`cli._Parser`). Each
command's `--help` ends with examples, then the exit codes, and cites no ADR or requirement
number. How to run them is in the [README](../../README.md#usage). Exit codes, the same for
every command: 0 when it did its job (nothing to index included); 1 when it failed (no
repository at `-C`; a failed `index` or a `sweep` that cannot start or
write its report), and from `sweep` when it made judge calls and every one failed (its report
is still written); 2 for a bad command line, a bad config file, a refused home (`toki
<command>: bad home: …`, for `check` too, as ADR-0021 decision 2 counts it a bad command
line) and the hidden `review`. `check` exits 0 for anything else after a valid command line,
a check that failed open and a bad config included (ADR-0021, decision 7). `status` reports a
bad config or a refused home with everything else, then exits 2; every other problem it
finds is its job done, exit 0.

`toki check` is the everyday command
([ADR-0021](../decisions/0021-command-line-for-everyday-use.md), decisions 1 and 3). `cli.py`
parses `--commits A..B` and the global `-C`, `--main`, `--home`, `--config` and `--wait`
into a `commands.CheckRequest`, builds the config, and prints the `CheckOutcome`
`commands.check(request, config, waiting, progress)` returns (above); a config it cannot
build is passed as the `ConfigError`, and the check fails open at `config`. `commands.py`
holds the order of steps and the history's arithmetic, and returns result objects for
`cli.py` to print. It calls `pipeline.run_check` and reads the `CheckResult`: it never
calls `cli.main`, reads printed output back or writes a temporary findings file, and builds
no adapter. Without `--commits` it snapshots the work (uncommitted and untracked files, not
ignored ones) as a dangling commit and checks it against the merge base of HEAD and the main
branch (`home.main_ref`: `--main` or the branch the repository's config saves, else the branch `origin/HEAD` points at, else `main`, else
`master`; ADR-0021, decision 4, amended by ADR-0023 for a saved branch). Of a name, the local
branch is taken, or `origin`'s when there is no local one or when its merge base with HEAD
comes after the local one's (a local branch left behind, `home._nearer`). With `--commits
A..B` it checks commit B against commit A (`home.commit_of`), takes no snapshot and records
no branch; `--main` beside it is a bad command line (exit 2), since A is the base. `run_check` finds or
builds the base's index in the repository's `data/` under the lock, as above.
`adapters/home.py` holds every git call, the snapshot commit, the lock, and the reads
and writes of the home directory and its run folders, with no port (ADR-0021, decision 3).
The home is `--home`, else `TOKI_HOME`, else `$XDG_DATA_HOME/toki` (an absolute one), else
`~/.local/share/toki` (`home.default_home`, read when a run needs it, never at import);
`home.home_for` refuses one inside the repository checked or inside the checkout toki runs
from (an editable install's tree; an installed copy has none) with `home.HomeError`, which
every command, `check` included, reports as a bad command line (exit 2), and allows one inside any other working tree (ADR-0021, decision 2). Under it each repository
has its own directory, `home.repo_key` (the repository's name and a hash of its common git
directory, the same from every worktree), holding `data/` and `runs/`; `home.repo_home_for`
gives `index`, `check`, `sweep` and `history` the repository's root and that directory.
`home.locked(path, wait_s, waiting, shared=…)` holds a lock exclusive, or shared beside
other shared holders, and fails open at `lock` when one holder has kept it from this one
for over `wait_s` seconds; a waiter's clock restarts when the holder's mark in the file
changes. `home.try_locked(path)` says whether no other process holds it, holding it
exclusive meanwhile and never waiting: the test pruning makes, after its own shared hold has
ended, before it runs; `home.key_lock(own, commit, key)` names (and makes the directory of)
the file whose exclusive lock keeps two first builds of one commit and `BuildKey` from both
building ([ADR-0022](../decisions/0022-index-builds-on-demand-under-a-lock.md), decisions 7
and 8). The pipeline takes these locks in the data directory (`using_build`, above);
`commands.py` takes none of its own, and hands `run_check` the `waiting` callback `cli.py`
gives it. Each run is saved under `runs/`, its folder made once the git calls are done and
deleted again if `snapshot.patch` or the first `run.json` cannot be written, so no run is
saved without its `run.json`: `run.json` (repository, branch or null for `--commits`, main branch, base,
head, HEAD, snapshot or null, the config's source, its version and its overrides
(`config_overrides`, the keys a repository's config sets on top of the shipped one; null
with the version when the config could not be read), toki's build, start time,
then status `ok`, `not_checked` or `failed_open`, failure, warnings and seconds),
`snapshot.patch` (what the head changed since the base), `findings.json` (the findings
document, once `run_check` has run) and `answers.json` (room for the answers to each finding
shown, filled in by `toki answer`, below). The check's text lists the files saved, and ends,
when it showed a finding, with the two `toki answer` forms (`commands.RECORD`). Things it
reports itself, each in one line: no main branch (`home.main_ref` gives
None; the message names `--main`) or a `--commits` side that names no commit (it fails open
at `git` with no run saved); a bad config (it fails open at `config`, the run saved); a base build that left old builds
unpruned, a snapshot with no file under any `Config.source_roots` entry at any depth
(`home.files_at`, `under_root`), and one where no file under them (every file, when the config
names no root) is a file toki parses that `exclude_globs` keeps (`pipeline.source_files`),
each as a warning in the run; when toki parses some of those files but `exclude_globs` drops
them all, the warning names each glob that drops one, with its count: the files under the
roots, with the advice to name the source folders in `source_roots` beside it (the roots
may hold only tests), when a file outside them is parseable, else every file of the
snapshot (`commands._source_problem`, which
`toki status` shares); and, when the check failed
open at `load_index` (a reused build whose files are gone), the `toki index --rebuild`
command that rebuilds the base, with the check's `-C`, `--config` (when one was given) and
`--home`. The hidden
`toki review` takes its old options, prints that `toki check` replaced it and `toki history`
its `--tally`, and that `toki setup` replaces the toki section in `CLAUDE.md` or `AGENTS.md`,
and exits 2.

`toki history` checks nothing and saves nothing (ADR-0021, decision 1). `cli.py` takes the
global `-C PATH`, `--home` and `--config`, builds the one `Config` (a bad config is exit 2, as
for the other commands) and prints the `History` `commands.history(repo, config, home)` returns; a
repository it cannot find is said on stderr (`… is not in a git working tree: …`) with exit 1, a refused home exit 2. It counts the
runs saved under the config's group: its version and the id of its overrides
(`model.overrides_id` over `run.json`'s `config_version` and `config_overrides`;
`commands._group_of_run` and `_group_of_config`; ADR-0021 decision 8). A run saved before
runs recorded overrides has none. The heading names the group, `config v2`, or `config v2
with overrides 1a2b3c4d5e6f`; to count another group, `--config` names a config with those
overrides (`--config v2` counts the runs with none). It prints the
runs by status, the sessions (branches, or the head commit when detached, with a run that
finished `ok` and checked a function, less those that showed only planted findings), the
findings shown (each once, with the user's latest answers from `answers.json`; planted ones
left out), how many a person read and found right, and how many led to an approved change
(only when marked right too), then each finding not yet read with the run that last showed
it, and then the `toki answer` form that records the user's answer. A finding marked as
leading to a change but not as right gets a warning naming the `toki answer … right
--changed` that fixes it. Runs of other groups are named in one line with their number (`no readable config` for a
run that failed open at `config`). Runs it cannot read, a `run.json` or an `ok` run's
`findings.json` missing or not as `check` writes them (left by an older toki, or damaged),
are skipped and counted in one line naming the first and why (D6); an `answers.json` it
cannot read leaves that run's findings not yet read, with a warning. The report holds no code
and no finding's text, so its counts may be quoted where the runs may not (ADR-0014).

`toki answer FINDING …` checks nothing and saves no run (ADR-0021, decision 1; the shape is
the CLI redesign's D8). It takes the global `-C PATH`, `--home` and `--json`, and reads no
config, so a bad one cannot stop an answer. It writes one answer into the `answers.json` of
the latest run under `runs/` whose `answers.json` names the finding (`commands.answer`), or
of the run `--run RUN` names (a run folder's name, or the path `check` printed), so that
`history`, which takes each finding's latest answers, counts it; after a fix the latest run
may no longer show the finding, and the answer still goes to the run that did. It holds the
repository's `answers.lock` (beside `runs/`) from reading to writing, and writes the file
whole, so answers given side by side are all kept; after waiting 30 s for another it fails
at `lock`. FINDING is a
finding's id, or its start when no other finding's id in those runs starts so. Two forms
(`cli._answer_fields`): the person's, `toki answer FINDING right|wrong [--changed |
--no-change] [--decision reuse|extract|keep] [--note TEXT] [--planted]`, sets `user`'s
`right`, `led_to_change`, `decision`, `note` and `planted`; the agent's, `toki answer FINDING
--agent --decision reuse|extract|keep --evidence TEXT`, sets `llm`'s `decision` and
`evidence`. Fields not given keep what they hold. A command line that mixes the forms, or
lacks right or wrong (the person's) or `--decision` and `--evidence` (the agent's), is a
bad command line (exit 2, `bad_command_line`); a run or finding it cannot find, or a start
that more than one finding's id shares (each named), fails with exit 1. It prints the side
it wrote, field by field, and the file it saved.

`toki status` changes nothing and makes no network or model call (ADR-0021, decisions 1
and 10). It takes the global `-C PATH`, `--home`, `--config`, `--main` and `--json`, and
prints the `Status` `commands.status(request, config)` returns: one item per thing a check
or sweep would meet, each with what it found and any problem, ending with the fix, in this
order. `repository`: its top, branch and HEAD (no commit yet is a problem). `main_branch`:
the branch detected or named, and the merge base a check compares the work with (none found
names `--main`). `config`: the version and where it came from (`--config`'s file, the
repository's `.toki/config.toml` with the keys it sets, or shipped with toki), or a config
that cannot be read, with its error. `home`: the repository's directory under the home, or a
refused home; nothing is made. `index`: the builds in `data/store.sqlite`, read through
`pipeline.stored_builds` (the store opened read-only, `SqliteStore(path, read_only=True)`),
and whether one is built of that merge base under the config's build key
(`pipeline.build_key`, which imports torch to see the device but loads no model); a store of
another schema is a problem that quotes the store's refusal with its `rm` command (ADR-0022,
decision 11). `judge`: the model and backend, that `check` and `sweep` send the code they
compare to Anthropic (`commands.SENDS_CODE`; ADR-0020, decision 3), and
`pipeline.judge_problem`: no `claude` on the PATH (`claude_cli_judge.require_claude`) or no
API key (`anthropic_key.api_key`); whether Claude Code is signed in or a key is valid only a
call shows, so it is not checked. `embedding_model`: whether the pinned weights are in the
Hugging Face cache (`pipeline.embedder_readiness`, `hf_embedder.weights_cached`, a look at
files), or a missing Voyage key. `source_roots`: how many of HEAD's files are under the
config's source folders, and how many of those a parser reads and `exclude_globs` keeps
(`pipeline.source_files`, through a parser that tells a suffix without loading a grammar);
none under them, or none of them parseable, is the check's warning with its fix. A bad config leaves
out the judge, model, build-key and source-folder items; a refused home the index. A
repository it cannot find is exit 1.

`toki setup` is the one command that writes in the repository it works on, and it writes
config and instructions only, never data, and never commits (ADR-0021, decision 9). It takes
the global `-C PATH`, `--home`, `--main` and `--json`, `--config` naming the shipped config
the file extends (default `v2`; a file's path is a bad command line, exit 2), `--yes`, and
`--instructions CLAUDE.md|AGENTS.md`. `commands.setup_plan` finds the main branch (as
`status` does; none found is reported with its `--main` fix) and the source folders: each of
`commands.SOURCE_FOLDERS` (`src`, `lib`, `app`, `apps`, `packages`, `source`) that is a
top-level folder holding a file at HEAD that toki parses and the shipped config's
`exclude_globs` keep (`pipeline.source_files`, the files `toki status` counts). It plans two files (`commands.SetupFile`, its action a key of
`commands.SETUP_ACTIONS`): `.toki/config.toml`, `extends` and `source_roots` only
(`files.repository_config_text`, checked by the rules of any repository config before it is
offered), or `kept` when the repository has one; and the toki section of `CLAUDE.md` or
`AGENTS.md` (`files.with_instructions`): the text `toki instructions` prints, in place of
the section that starts with its heading (`## Duplicate check (toki)`, the same in every
version) and runs to the next heading of level 1 or 2 outside a fenced block, else added at
the end; `unchanged` when the file already holds it, so a second run writes nothing. The
file is the one of the two the repository has; with both or neither it is asked on a
terminal, after the section is shown (naming a file is the yes; a blank answer or the end of
input names neither), else the first holding a toki section, else `CLAUDE.md`. `cli.py` asks
before each file (its text and the question on stderr) when stdin and stderr are terminals
and neither `--yes` nor `--json` is given; with `--yes` it writes every file; otherwise it
writes none and prints each file's text (`status` `not_written`). Files are written whole,
through a temporary file, keeping the mode of the one replaced
(`files.write_repository_file`). It says that `check` and `sweep` send code to Anthropic
(`commands.SENDS_CODE`), then runs `commands.status` under the config now on disk and prints
its report under the plan (in JSON, `checks`). It exits as `status` does (2 for a bad config
or refused home; a refused home is found before any write, so nothing is written), and 1
when a file cannot be read or written, naming what it wrote before.

What `check` does, prints and saves is in the
[guide](../guides/checking-a-diff.md#check-uncommitted-work-in-one-command).

`toki instructions` runs nothing: `cli.py` prints `src/toki/instructions.md`, package data
read by `files.instructions_text()`, and exits 0. The text is the instruction a repository
puts in its `CLAUDE.md` or `AGENTS.md` so that its coding sessions run `toki check`: when
to run it, how to decide each finding, how to record the agent's and the user's answers
with `toki answer`, and where the judge is
cleared to run ([ADR-0020](../decisions/0020-judge-clearance-names-no-harness.md),
decision 3). It names the installed command and no path. How to add it is in the
[guide](../guides/checking-a-diff.md#add-the-check-to-a-repository).

## Adapters

| Adapter | Port | Notes |
|---|---|---|
| `git_repo.GitRepo(root, rename_threshold=50)` | `Repo` | Runs the `git` command line read-only. `diff` lists files with `git diff --name-status -z -M<threshold>%`, then reads each file's zero-context hunks (`-U0`); it passes options that keep output parseable whatever the user's git config, and
`--literal-pathspecs`, so a path such as `routes/[id].ts` is not read as a glob. It runs git through `git_repo.run_git`, in `git_repo.clean_environ()`, the environment less the variables that tie git to one repository (`git rev-parse --local-env-vars`: `GIT_DIR`, `GIT_INDEX_FILE` and the rest, which a git hook exports) but for the two that carry `-c` overrides, so a check run from a hook reads its own repository; this drops the object-store variables too (`GIT_OBJECT_DIRECTORY`, `GIT_ALTERNATE_OBJECT_DIRECTORIES`), by choice: they belong to the hook's repository, which need not be the one checked, so toki run from a receive hook with a quarantine, or with an alternates cache, cannot see objects held only there; `home.py`'s git calls go through `run_git` too. A copy counts as an added file. `line_history` runs `git log -L<start>,<end>:<path>` with fixed `a/` and `b/` prefixes and `core.quotePath=false`, reading each commit's path from its patch header (git's quoting undone), then one `git log --no-walk --name-status -z` over those commits for the files each touched (merges against their first parent) and its renames at the same threshold; git follows a rename it detects, so a history starts at a move only when the move fell under git's threshold. `is_shallow` asks `git rev-parse --is-shallow-repository`; `is_ancestor` lists `ancestor` less what `rev` reaches (`git rev-list -n 1`), empty meaning yes. Failures raise `AdapterError` |
| `ts_parser.TypeScriptParser()` | `Parser` | py-tree-sitter with tree-sitter-typescript; `.ts`, `.mts`, `.cts` with the TypeScript grammar, `.tsx` with the TSX grammar. Served through `multi_parser.MultiParser`. What it emits is below. Built on `tree_sitter_common`, the language-generic half of a tree-sitter parser: `TreeWalk` (the walk through a language's hooks, sub-block symbols, function units then sub-blocks), `tokens` (the token loop over a grammar's `TokenRules`) and `UnitMaker` (code, tokens and statement nodes from byte offsets, character and line offsets, node counts) |
| `py_parser.PythonParser()` | `Parser` | py-tree-sitter with tree-sitter-python; `.py` and `.pyi`. Served through `multi_parser.MultiParser`. What it emits is below. Built on `tree_sitter_common`, as the TypeScript parser is |
| `multi_parser.MultiParser(languages=LANGUAGES)` | `Parser` | What `pipeline.make_parser` gives: one parser over TypeScript and Python. `parse` and `exports` go to the first language in `LANGUAGES` whose suffixes the path ends with; `supports` is that suffix test. Each language's parser is built when a file of it is first parsed, so `supports` alone (`toki status`, `pipeline.source_files`) loads no grammar. `LANGUAGES` restates each parser's suffixes for that reason; a test holds them equal |
| `hf_embedder.HuggingFaceEmbedder(model="microsoft/unixcoder-base", device=None, batch_size=16, show_bars=None)` | `Embedder` | Below. `pipeline.make_embedder` builds it for any `Config.embedding_model` but `voyage-code-3` |
| `voyage_embedder.VoyageEmbedder(model="voyage-code-3")` | `Embedder` | Below. Built for `voyage-code-3` (`VOYAGE_MODEL`); a `Config` refuses it with alignment on; public targets only (ADR-0005) |
| `faiss_index.FaissVectorIndex(directory=None)` | `VectorIndex` | Below |
| `sqlite_store.SqliteStore(path)` | `Store` | Below |
| `module_map.read_module_map(repo, rev, source_roots, files=None)` | none | The module map at `rev`, read through the `Repo` port, each file once; it never runs a file. `files` are the files at `rev` when the caller has listed them (`pipeline.check` lists them once for the map and the public surfaces). Modules derived from the workspace manifests (below), merged with the override file, `.toki/modules.toml` in the target repository (format below); with neither, the fallback map. A derived file that cannot be read loses only its facts, listed in `unread`. Any error in the override (not TOML, an unknown key, `version` other than 1, a name starting `dir:`, no `paths`, a path glob that is absolute or holds `..`, a module declared twice, a `depends_on` naming no module in the merged map, an entry naming no source file) raises `OverrideError` (an `AdapterError`) naming the file; the whole file is refused, never half applied. The `digest` is `model.extend_digest("", ...)` over every file read: a SHA-256 over each path and the SHA-256 of its text (`text_hash`), in path order; `pipeline.with_public_surfaces` extends it the same way with the surface files. The source is `derived`, `override` or `derived+override`, or `fallback` when no module was declared. Called only by `pipeline.check` (ADR-0012) |
| `sweep_file.read_deliberate_copies(repo, rev)` | none | The sweep's deliberate copies: `.toki/sweep.toml` at `rev`, read through the `Repo` port (format below), as `DeliberateCopy` entries in file order; none when the file is absent. Any error (not TOML, an unknown key, an entry with fewer than two different `paths`, a path glob that is empty, absolute or holds `..` (`model.is_repo_glob`, as the module map's override), no `reason`) raises `SweepFileError` (an `AdapterError`) naming the file, and the sweep stops (ADR-0015, decision 3). The check never reads it |
| `files.load_config(path)`, `files.read_config_file(path)`, `files.read_config(value)`, `files.repository_config(root)`, `files.load_shipped_config(name)`, `files.shipped_config_versions()`, `files.is_config_name(value)`, `files.instructions_text()`, `files.write_json(path, doc)`, `files.dumps_json(doc)` | none | The command line's own files: the TOML config (via `tomllib`, and `config_from_mapping`, with `resolve_config` for the rules on a shipped config's version and `extends`; any failure is a `ConfigError` naming the file) and the findings document. `read_config` takes a `--config` value: a bare name loads the config of that name shipped in `src/toki/configs/` (read as package data through `importlib.resources`, so it works from a wheel; an unknown name is a `ConfigError` listing `shipped_config_versions()`), anything else is a path for `read_config_file`; `is_config_name` tells the two apart. Both give a `LoadedConfig`: the `Config`, its source, and its overrides. `repository_config` reads the repository's `.toki/config.toml`, or gives None when there is none; `load_config` gives a file's `Config` alone (`experiments/`). `dumps_json` gives the indented JSON with a trailing newline that `write_json` writes (whole: a temporary file, then a rename) and the CLI prints to stdout, so both match. In `adapters/` because file I/O stays there; only `cli.py`, `commands.py` and `adapters/home.py` (and `experiments/`, ADR-0002) use it |
| `claude_judge.ClaudeJudge(model="claude-sonnet-5-5", effort="medium", prompt_version="p1", max_tokens=16000, timeout=120.0, max_retries=2)` | `Judge` | Below. `pipeline.make_judge` builds it when `Config.judge_backend` is `api` |
| `claude_cli_judge.ClaudeCliJudge(model, effort, prompt_version="p1", timeout=120.0, retries=2)` | `Judge` | Below. Built when `Config.judge_backend` is `cli` |
| `claude_cli.cli_ask(system, prompt, schema, model, effort=None, timeout=600.0, retries=0)` | none | One blind structured call through the `claude` CLI on the subscription; used by `ClaudeCliJudge` and by `experiments/llm.py`; the only module that runs the CLI (ADR-0007). Below |

### The FAISS index

`FaissVectorIndex` keeps one FAISS `IndexFlatIP` per level: exact inner-product search, no
training, no approximation (D4). FAISS numbers rows in the order they are added, and the
adapter keeps each row's unit id beside it; a duplicate id at a level, or vectors of another
width, raise `AdapterError`. `search` turns the excluded ids it holds into an
`IDSelectorNot(IDSelectorBatch)`, so FAISS skips them while it ranks; ids it does not hold
are ignored, and asking for more hits than remain returns what remains. It does not
normalise vectors; stage 3 does. `vectors` reads rows back with
`reconstruct_batch`. `save(build)` writes `<level>.faiss` and `<level>.ids.json` (row ids in
order) for each level into `directory/<build>`, and syncs the files, that folder, `directory`
and its parent to disk before it returns; `load(build)` reads them back and checks the counts
agree. A build saved while the index held statement windows also has `window` files: `load`
ignores them, and `prune` counts them among the files `save` writes, so it removes them with
the build's folder once that build is pruned ([ADR-0016](../decisions/0016-no-statement-windows.md)). `writing()` holds a shared `flock` on `directory/.lock`; `prune` takes it
alone, or returns having removed nothing, and only then calls `published()`. It removes the
folders not named there that hold nothing but files `save` writes, and such files directly in
`directory` (the layout before schema 4). Nothing else in `directory` is touched.
An entry it cannot remove does not stop the rest: `prune` raises once at
the end, naming each. All four methods raise `AdapterError` without a directory or on an I/O failure. faiss-cpu is a
default dependency (an abi3 wheel, about 19 MB, numpy its only dependency), so the adapter's
tests run in every check. On hono v4.13.19's 1061 kept units (whitened, 256 dimensions) the
index builds in about 1 ms and a query takes under 0.2 ms.

### The SQLite store

`SqliteStore` keeps the whole store in one SQLite file through the standard library's
`sqlite3` (`":memory:"` for a store that lives only as long as the object; it is also a
context manager). A missing parent directory of the file is created. A file database runs
in WAL journal mode, and every connection with `synchronous=NORMAL`. Several commands may
use one file at once: readers go on beside a writer, every write transaction begins with its
write, and a write waits up to 30 s (`_BUSY_S`) for another connection's to end. Turning on
WAL does not wait in SQLite, so the store tries it again for as long, and two first opens of
one new file both succeed. Tables:

| Table | Key | Holds |
|---|---|---|
| `units` | (build id, unit id) | the `Unit` as JSON, tokens, statement nodes (with their node counts) and `hash_only` included; its `runs` are in `hashes` |
| `hashes` | (build id, unit id, start line, end line, fingerprint), without a rowid; indexed by (build id, fingerprint) | one `StatementRun` of a unit: its lines, named nodes, `fingerprint` and `raw` hash ([ADR-0017](../decisions/0017-prove-copies-by-normalised-hash.md)) |
| `suppressions` | `Suppression.pair_fingerprint` | both unit fingerprints, both vectors (float32 bytes) and their length, or all three NULL for a proven pair's entry, reason, config version, and both units' location ids (NULL except for a proven pair's entry) |
| `verdicts` | (verdict key, `Config.verdict_cache_version`); the columns are named `pair_fingerprint` and `config_version` | the `Judgement` as JSON (N4) |
| `transforms` | (config version, embedder identity, index format): the `BuildKey` | kind, mean, and the whitening matrix with its shape (none for mean-centring) |
| `vectors` | (embedder identity, sha256 of the text) | a raw piece vector (float32 bytes) and its length: the vector cache |
| `builds` | sequence number, the order of publication; the build id is unique | a published build's id, commit, `BuildKey` (config version, embedder identity, index format), function and block counts |
| `events` | sequence number | `outcome`, `module_map`, `failure` or `families`, a UTC timestamp, and the event's fields as JSON (F12) |
| `schema_version` | | one row: the layout version, now 7 |

A new file is made by one script, `_SCHEMA`, at `SCHEMA_VERSION`; there are no in-place
upgrades. A file of any other version, older or newer, is refused with `AdapterError`, left as
it was: the message names the file, says that deleting it loses the cached verdicts, vectors,
transforms, event log and index builds (later runs rebuild and judge again), and gives the
`rm -f` command that deletes it and its WAL files
([ADR-0022](../decisions/0022-index-builds-on-demand-under-a-lock.md), decision 11). A
change to the layout bumps the version. The script makes each table only if it is missing,
and writes the version row only into an empty table, so two processes making one new file at
once leave it as one would. A database with other tables and no `schema_version` is refused
with `AdapterError`, as is any `sqlite3` error.
`remove_builds` deletes in one transaction under `synchronous=FULL`, so it is on disk when it
returns; the file does not shrink, its free pages are reused. `get_units` and
`runs_by_fingerprint` check, after they have read, that the build's record is still there.
`get_units` leaves each unit's `runs` empty: `runs_by_fingerprint` reads them from `hashes`. With hash proof on at 30 nodes under
`src/toki/configs/v1.toml`'s other settings, a build's `units` and `hashes` take 9.3 MB on hono v4.13.19
against 7.7 MB off (1093 units, 32 hash-only, 3871 runs), and 41.2 MB on typeorm 1.1.3
against 33.3 MB (3291 units, 149 hash-only, 15177 runs): about a fifth more, most of it the
`hashes` table and its index.
Writing a key again replaces it, as the fake does, except that a build id already published
is refused. Beyond the port, `events` reads the log
back, oldest first, and `schema_version()` gives the layout version. The store's tests run
every port case against both `FakeStore` and `SqliteStore` (`tests/test_store.py`).

### The module map override file

`.toki/modules.toml`, in the repository being checked, at the `head` revision. Read only
when `Config.module_map` is `repository`
([ADR-0012](../decisions/0012-module-map-from-repository-declarations.md)); kept in the
repository so it is reviewed with the code it describes.

```toml
version = 1            # required; only 1
derive = true          # optional boolean; false: ignore the workspace manifests

[[module]]
name = "router"                    # required; not starting "dir:"
paths = ["src/router/**"]          # required: repo-relative globs, as `exclude_globs`
entries = ["src/router/index.ts"]  # optional: its entry files (source or build paths)
depends_on = ["utils"]             # optional: makes the module strict

[[module]]
name = "utils"
paths = ["src/utils/**"]
```

A file belongs to the module whose glob is most specific; files no module claims keep their
`dir:` fallback module; on a tie the override's module wins. A path with no wildcard that
is not a file in the tree is a directory: `src/core` and `src/core/` mean `src/core/**`.
Each entry resolves to its source file with `model.source_file` (`./src/x.ts`,
`dist/x.js` and `src/x` all name `src/x.ts`); an entry that names no source file is an
error, since an empty surface would say nothing is public. A module that lists
`depends_on`, even an empty list, is strict: a dependency on any module outside it is
`forbidden`, and that includes every `dir:` fallback module, which `depends_on` cannot name.
So adding `depends_on` to one module forbids its reuse of any file no module claims.
Without `depends_on` the module forbids nothing. Every name in `depends_on` must be a module of the merged map. Any other key is an
error. With `derive = true` (the default) the file's modules are added to the derived ones
(below), and one with a derived module's name replaces it whole: a field it leaves out is
unset, not inherited.

### The sweep file

`.toki/sweep.toml`, in the repository being swept, at the swept commit. Read only by a
sweep ([ADR-0015](../decisions/0015-report-only-sweep-for-copies-and-near-copies.md),
decision 5); kept in the repository so it is reviewed with the code it describes. It
declares deliberate copies: code kept in two or more places on purpose.

```toml
[[deliberate]]
paths = ["src/adapter/**", "adapters/*/src/**"]  # required: two or more different repo-relative globs
reason = "the core adapters stay until the next major; their packages succeed them"  # required
```

A pair whose two files match two different globs of one entry is not judged or reported
([`deliberate`](#the-sweeps-deliberategroups-entries)). Any other key is an error. The
file is separate from the check's suppression list (F10), which it never writes.

### Modules derived from workspace manifests

With `derive = true` or no override file, `read_module_map` reads the workspace:

- **Modules.** The root `package.json` `workspaces` (an array, or `{"packages": [...]}`),
  else `pnpm-workspace.yaml` `packages` (PyYAML's safe loader). Each glob matches package
  directories; a glob starting `!` excludes them. Every matching directory holding a
  `package.json` is one module named by its `name`, owning `<dir>/**`. A package with no
  `name`, one starting `dir:`, or a name another package already took, is left out and
  listed in `unread`.
- **Allowed edges.** Its `dependencies`, `peerDependencies` and `optionalDependencies` keys
  naming another workspace package, and its `tsconfig.json` `references` whose `path` lies in
  another package. `devDependencies` are left out. A derived module is never strict, so it
  gives `allowed` or `unknown`, never `forbidden` (ADR-0012, decision 4).
- **Entry files** (the public surface, built in `pipeline.py`). Every string leaf of
  `exports`, else `main`, `module` and `types`. A path under the tsconfig's `outDir` maps
  back to its `rootDir`; with no `rootDir`, to the one tsc infers: the common directory of
  the package's source files that `include` matches (all of them without `include`),
  outside `outDir` and `node_modules`, or the package directory when there are none. It
  then goes to its source file with `model.source_file`
  (above: a `.ts`/`.tsx` path as is, a build output such as `.js`, `.mjs`, `.d.ts` as its
  source). A wildcard leaf, or a leaf that resolves to no source file, is skipped and makes
  the module `partial`. A build output with no readable tsconfig gives `entries` `None`, as
  does no leaf resolving; a package that declared entries and got none is listed in
  `unread`.
- **tsconfig files** are JSONC: comments and trailing commas are removed outside strings.
  A relative `extends`, a string or (TypeScript 5.0) an array, is followed up to 5 deep:
  later parents over earlier ones, the child's keys over the parents', `compilerOptions` key
  by key, `outDir`, `rootDir` and `include` taken relative to the file that sets them; an
  `extends` naming a package is skipped. `references` is read from the package's own
  tsconfig only, as tsc does not inherit it.

A file that cannot be read loses only its facts: a broken tsconfig (or a file it extends)
gives its package no `references` edges, and `entries` `None` when a build output needed
it; a package whose files parse but whose facts raise (an odd shape) keeps its module with
no edges or entries, listed in `unread`; a broken package `package.json` drops that package, so its files fall to `dir:`
modules; a broken root manifest leaves no derived modules. On a 100-package fixture read
through git (202 reads) the map takes about 0.25 s; it is not cached. The public surfaces add
about 0.8 s on a 100-package fixture of 6 files per package reached from its entry file
(600 reads and parses, about 85% of it the `git show` per file); not cached either.

### The Hugging Face embedder

`HuggingFaceEmbedder` runs a local model through Hugging Face transformers. torch and
transformers are core dependencies of the package (every install brings them). They are
imported when the embedder is built, not when the module is, so a command that embeds
nothing does not load them; building it in a broken install that lacks them raises
`AdapterError`, whose message says to reinstall. The weights
download to the Hugging Face cache on first use. It runs on the GPU when torch sees CUDA,
else on the CPU (`device` forces one). The lock holds torch's default Linux build, which
bundles CUDA. Built with `show_bars` false, or without it while stderr is not a terminal
(as in a coding session, which captures stderr), it turns off transformers' and the Hub's
progress bars (weight loading, downloads), and drops the Hub's warning when
`HF_HUB_DISABLE_PROGRESS_BARS=0` keeps its bars on; otherwise the bars stay. `cli.py` sets
`show_bars` (through `make_embedder`); experiments leave it to the terminal check.

Each model it takes is a `ModelSpec` in `hf_embedder.MODELS`; any other name raises
`AdapterError`. All are natively supported by transformers, so none runs code from its
repository (D25); each loads at a pinned revision. A spec's fields (pooling, positions,
revision, `bf16`) change the vectors but are not in `Config`, so an edit to a spec needs a
new config `version` (N4). `identity` names the model, its revision, the dtype, the device
and the specials and pooling, so a change to one never reuses a cached vector, a build or a
transform; with an instruction it ends `+instruct-` and the first 16 hex digits of the
SHA-256 of what goes in front of a text, and with none it is unchanged
([ADR-0022](../decisions/0022-index-builds-on-demand-under-a-lock.md), amendment of
2026-12-08). `identity_of(model, device, instruction="")` gives it without loading the
model. Qwen3 runs in bfloat16 on a GPU and float32 on a CPU under one
version: runs that are compared run on one machine.

| Model | Input, specials included | Pooling | Vector | `max_tokens` |
|---|---|---|---|---|
| `microsoft/unixcoder-base` (default) | `<s> <encoder-only> </s> code </s>` | mean of the last layer's token states | 768 | 1020 |
| `Qwen/Qwen3-Embedding-0.6B` (bfloat16 on a GPU) | `code <\|endoftext\|>` | the last token's state | 1024 | 2047 |
| `Alibaba-NLP/gte-modernbert-base` | `[CLS] code [SEP]` | the first token's state | 768 | 2046 |

Each pools as its authors do. A text gets no instruction unless `Config.embedding_instruction`
sets one; then every text, the index's and the checked code's alike, is the instruction in
the model's format (`ModelSpec.instruction_format`, Qwen3's `Instruct: {task}\nQuery:` from
its model card, no space after `Query:`) followed by the code, tokenised as one string in
front of the specials shown above. A model with no format (UniXcoder, gte-modernbert)
refuses an instruction with `AdapterError`, from the constructor and `identity_of`, and
`embed_nodes` refuses to run with one (its spans are offsets into the bare text).
UniXcoder's 1020 is 1026 positions less RoBERTa's two padding slots and the four
specials; the other two take far longer inputs and are capped at 2048 positions so a batch
fits a 4 GB GPU. Vectors are raw (stage 3 normalises and transforms them). `count_tokens`
counts code tokens without the specials. A longer text raises `AdapterError`; stage 3 splits
before it gets that far. With an instruction, `count_tokens` counts it too, so stage 3
splits a long unit with it in place and every piece carries it. Texts are batched by length, at most `batch_size` texts and the
spec's `batch_tokens` padded tokens per batch (speed and memory, not results: a padded text
moves by floating-point noise, cosine above 0.9998 in bfloat16). On hono v4.13.19's 1061
kept units UniXcoder runs in about 14 s on an RTX 3050 (4 GB), plus about 5 s to load.

`embed_nodes(text, spans)` gives one raw vector per span (D9): the text is tokenized with the
fast tokenizer's character offsets and run once, and a span's vector is the mean of the
last-layer states of the tokens whose first character falls inside it, whitespace-only
tokens left out. A span with no token gets a zero vector. A text over `max_tokens` runs in
consecutive windows of at most `max_tokens` tokens, each cut where a span starts if one fits
(stage 3's `split` is not reachable from an adapter, and cutting at token level needs no
re-tokenizing), so only a statement longer than a window is pooled over two passes, and
tokens near a cut see no context past it. Qwen3 is a causal model, so a token's state
holds only the context to its left. On hono, aligning a function pair takes 30-70 ms
on the RTX 3050, nearly all of it the two forward passes.


### The Voyage embedder

`VoyageEmbedder` sends texts to Voyage AI's embeddings endpoint over HTTPS with
`urllib.request` (no client library), with no `input_type` (so Voyage prepends no retrieval
prompt; `Config` refuses `embedding_instruction` with this model) and truncation off. It is the one module that sends code to
Voyage, and is cleared for public target code only (ADR-0005). The key is read from
`VOYAGE_API_KEY` when it is built; a missing key raises `AdapterError`. Requests carry at
most 128 texts and 100k tokens. A rate limit (429), a server error (5xx) or a dropped
connection is retried five times, waiting 2, 4, 8, 16 and 32 s, or the server's
`Retry-After`, never over 60 s; anything else, or the last failure, raises `AdapterError`.
Each request times out after 60 s, and a timeout is not retried. The pipeline checks the
time budget between stages, not between requests, so slow requests can run a check past its
budget before it fails open (N2; backlog, "Let the time budget interrupt a running stage").
Vectors have 1024 floats. `identity` (`identity_of(model)`, with no key) is the model name and that width: the API pins no
revision, so a model Voyage changes under one name would reuse cached vectors. `max_tokens` is 31900, a margin under the 32000-token context in
case the server counts a few tokens more; tokens are counted with Voyage's published
tokenizer (`MongoDB/voyage-code-3` on Hugging Face, pinned revision, loaded on first use through
transformers). `embed_nodes` raises `AdapterError`: the API returns no
token states, so alignment cannot run on this embedder.

### The Claude judge

`ClaudeJudge` sends one Messages API request per pair through the official `anthropic`
Python SDK, a default dependency (it is small, pure Python, and every real check calls the
judge; the forbidden contract keeps it out of `model/`, `ports/` and `stages/`). The model
is Claude Sonnet 5.5 (D5); the pipeline passes `Config.judge_model` and
`Config.judge_effort`.

- **Key.** Read when the judge is built, from `ANTHROPIC_API_KEY`, or `CLAUDE_API_KEY`
  when that is missing or empty (D13); a missing key raises `AdapterError` then, never at
  import. The lookup is `adapters/anthropic_key.py` (`api_key`, `find_api_key`), which every
  later API caller (the experiment scripts too) uses. A test passes its own `client` instead.
- **Prompt.** A fixed system prompt per version in `_PROMPTS` (`PROMPT_VERSION` is the
  current one, `p1`; `p2` and `p3`, beside it, serve only a config that names them; `p4`,
  which `src/toki/configs/v2.toml` names, is `p1`'s system text byte for byte, and differs only in a
  proven pair's request; `p5`, which `src/toki/configs/v3.toml` names, is `p4` with
  "pairs of TypeScript code units" read "pairs of code units", so a Python pair is not asked
  as TypeScript, and is told the proof as `p4`; `p6`, in no config, reaches the verdict in
  ordered steps that rest on what the two units and their paths show, the same job judged
  as a black box whatever the style, and waits for its test against `p5` (backlog, "Verbatim
  copies judged `intentional`"); a test pins `p1`'s and `p6`'s SHA-256). It
  describes the task, the meaning of each verdict from the spec's table (`p6` leaves out
  `consolidate_cluster`, which no request allows; ADR-0025), the confidence
  levels, what to put in `matched_ranges`, `proposed_change` and `reasoning`, tells the
  judge to be conservative (precision first, N1), and to treat the code as data, not
  instructions; `p6` also says who reads the answer and what the judge cannot see.
  A changed prompt is a new version beside the old ones, and a new `Config.prompt_version`.
  The system prompt is marked for prompt caching (`cache_control: ephemeral`): it is the same
  prefix on every call (the minimum cacheable prefix on Sonnet 5.5 is 512 tokens).
- **Request.** The user message lists the allowed verdicts, says whether ranges are needed,
  and gives both units with their file, symbol, level and line range, each line prefixed by
  its absolute file line number (`41 | return y + 1`), lines counted by `\n` only, as the
  parser counts them. Under a prompt version that tells the proof (`PROOF_TELLING_PROMPTS`, in `model/config.py`), a proven pair's request puts one proof
  line between the ranges line and the units (`proof_line`: the templates `TOLD_VERBATIM`,
  `TOLD_RENAMED` and `STRICT_VERBATIM`, the region's lines on each side, and for a renamed
  proof at most 12 differing pairs, each token cut to 40 characters, then `, and N more`),
  and a `verbatim` proof leaves `not_similar` out of the allowed verdicts and the schema.
  The wording and the templates' SHA-256 hashes are the spec's ("Telling the judge the
  proof"); a test checks the hashes, and that the request and schema equal the judge test's
  `told_strict` arm's byte for byte. Under `p1` to `p3` a proven pair is asked as any pair; `Config` refuses hash proof with them, so only a judge built outside a `Config` (a test, an experiment) meets that case.
- **Structured output.** `output_config.format` is a JSON schema: `reasoning`, `verdict`
  (an enum of the allowed verdicts only), `confidence` (`low`, `medium`, `high`),
  `matched_ranges` (objects of `new_start`, `new_end`, `match_start`, `match_end`) and
  `proposed_change`, all required. `output_config.effort` sets how hard the model thinks;
  thinking is left adaptive, the model's default.
- **No temperature.** D5 said temperature 0, and N4 did until it was amended at close-out (D46), but the API version the SDK sends
  (`2026-10-21`) rejects every sampling parameter, and Sonnet 5.5 rejects non-default
  values on older versions too. None is sent; repeatability comes from the verdict cache,
  which N4 already relies on.
- **No refusal fallback.** Server-side fallbacks would let another model answer under the
  same config version, which N4 forbids. A refusal (`stop_reason` `refusal`) raises
  `JudgeRefusedError` instead.
- **Reading the answer.** A truncated answer (`max_tokens`), no text block, invalid JSON, a
  missing or wrongly typed field, or a verdict outside the allowed set raises
  `AdapterError`. Ranges are kept only with `want_ranges`. A range below line 1 or ending
  before it starts empties the ranges and sets `failed_guardrail` (`judge_range_impossible`),
  so stage 7 drops the pair rather than keep part of the evidence; whether ranges lie inside the units is stage 7's check.
- **Errors and retries.** The SDK retries connection errors, 408, 409, 429 and 5xx itself
  (`max_retries`, exponential backoff), each attempt bounded by `timeout`. What remains is
  raised as `AdapterError` with the status code and request id.

Tests stub the client, so they need no network; one test marked `live` calls the API. A live
test is skipped unless `TOKI_LIVE=1` is set and a key is found, whatever `-m` is passed,
so `scripts/check` never spends money; `TOKI_LIVE=1 uv run pytest -m live` runs them.

### The CLI judge

`ClaudeCliJudge` is the same judge over another transport (D18): one blind `claude -p` call
per pair on the user's Claude subscription, so it spends no API credit. Which repositories
either judge may send code from is in the
[architecture reference](./architecture.md#where-code-can-leave-the-machine). Both judges are
`PromptJudge`s (in `claude_judge.py`), which own the effort and prompt-version checks, the
prompt of each version (`system_prompt`), the user message (`request_text`), the schema
(`response_schema`) and the answer checks (`parse_judgement`); each subclass only sends the
call (`_ask`) and returns the answer's JSON. The CLI judge passes `--model` and `--effort`
from `Config`. Differences from the API judge:

- **Built only with the CLI on the `PATH`**; otherwise `AdapterError` when it is built. No
  key is read.
- **The call** is `claude_cli.cli_ask`: a fresh empty directory, no built-in tools
  (`--tools ""`), no settings files (`--setting-sources ""`), no MCP servers
  (`--strict-mcp-config`), its own system prompt, no saved session, and no `ANTHROPIC_*`,
  `CLAUDE_CODE_USE_*` or `CLAUDE_API_KEY` variable in its environment, so it signs in with
  the subscription and calls Claude directly (`--bare` is not used: it would read the key).
  The prompt goes in on stdin; the result is the CLI's JSON (`--output-format json`), whose
  `structured_output` must match the schema.
- **Errors.** A run that cannot start, times out (`timeout`), exits non-zero with no
  output, cannot encode the prompt or decode the reply as UTF-8, or returns no structured
  output raises `AdapterError`. The judge tries a transient failure (an `is_error` result,
  or a non-zero exit with no output) again up to `retries` times (2, as the API judge's client
  does; `experiments/prompt_check.py` sets 0), after 1 s and 2 s, before it raises. A timeout, a malformed result and a refusal
  are not retried, so one pair costs at most one `timeout`: 120 s per call, as the API
  judge's (`cli_ask` alone defaults to 600 s and no retries, for `llm.py`). A result whose
  `stop_reason` is `refusal` raises `JudgeRefusedError`.
- **The model is checked.** When `Config.judge_model` is a full id (`claude-...`), an answer
  whose reported model (the one with the most output tokens in `modelUsage`) does not start
  with it raises `AdapterError`, so a verdict never comes from a model the config does not
  name (N4). An alias such as `sonnet` is not checked.
- **Slower.** Each pair starts a CLI process and nothing is cached between calls, so a pair
  takes several seconds more than over the API; mind `Config.time_budget_s`.

### The TypeScript parser

`TypeScriptParser.parse` returns every function unit by position, then every sub-block by
position. Nothing is filtered (F4 is stage 2's job).

- **Function units** are functions with a body and a name: function declarations, class and
  object methods (getters, setters and constructors included), and arrow functions or
  function expressions assigned to a variable, class field, object key or member
  (`obj.k = ...`), plus named function expressions and an anonymous `export default function`
  (symbol `default`). Overload and abstract signatures have no body and are skipped; an
  anonymous callback is part of the unit around it, and its statement body is a sub-block.
- **Symbols** are dotted paths through enclosing classes, objects assigned to names, and
  units: `Router.add`, `helpers.join`, `outer.inner`. A sub-block is
  `<function>.<kind>@<n>`, numbered from 1 within its function in source order, where kind is
  `for` (also `for in`/`for of`), `while`, `do`, `if`, `else`, `try`, `catch`, `finally` or
  `case`. A callback's sub-block is `<function>.callback@<n>`, numbered from 1 apart from the
  other kinds, so that their numbers (and so finding ids) are what they were before callbacks
  had sub-blocks.
- **Export status** (F11): a top-level declaration is exported by `export` on it, an
  `export { a, b as c }` list or `export default a` (re-exports from another file are not
  followed here; the public surface follows them). A class member or object member is exported when its class or object is, unless
  it is `private` or `#name`; the members of an anonymous `export default class` are
  exported. Nested units are never exported.
- **Sub-blocks** are loops, an `if` (condition through its consequence, without the `else`),
  an `else` body (an `else if` gives an `if` block instead), a `try`, `catch` or `finally`
  body, each `case` or `default` of a switch, and the statement body of an anonymous
  callback (an arrow function or function expression that is not a function unit; an arrow
  with an expression body gives none). A sub-block belongs to the nearest enclosing function
  unit (`parent`), including when it sits in an anonymous callback; a callback outside every
  function unit (a top-level `describe(...)`) gives none. The parser always emits callbacks'
  sub-blocks; stage 2 drops them unless `Config.callback_blocks` is on.
- **Code** runs from the start of the unit's node, decorators included, with the leading
  indentation of its first line, to the end of the node. `lines` are the node's lines.
- **Tokens** cover the unit's code without comments. `literal` tokens carry `literal_type`:
  `string` (quotes, templates and JSX text), `number`, `boolean`, `null`, `undefined` or
  `regex`; a template with `${}` gives literal tokens for its text and ordinary tokens inside
  the substitutions. `identifier` covers variable, property, type and label names; `keyword`
  is any word token of the grammar, including `this`, `super` and type keywords such as
  `string`; everything else is `other`. Offsets are characters into `Unit.code`.
- **Exports.** `TypeScriptParser.exports` reads the top-level `export` statements only:
  `export` on a function, class, enum, interface, type alias or `const`/`let`/`var`
  declarator (identifiers only, not destructuring), `export default <name>` and
  `export default function f` (exported as `default`, local `f`; an anonymous one is local
  `default`, the unit's symbol), and `export { a as b }` lists give the file's own names;
  `export * from`, `export * as ns from` and `export { a as b } from` give `ReExport`s. An
  imported name exported again (`import { a } from "./x"; export { a }`) counts as the
  file's own, so the surface does not reach `x`.
- **Statement nodes** are in source order and never overlap: a simple statement is one node
  (`kind` is the tree-sitter type, e.g. `return_statement`); a compound statement gives a
  node for its header (`if (x)`, the loop clause, `catch (e)`, `case 1:`, a `do` loop's
  `while (x)`), then the statements of its bodies. A nested function or class declaration
  is one node. An arrow function with an expression body has one node of kind
  `expression`.

### The Python parser

`PythonParser.parse` returns units in the same order as the TypeScript parser, built by the
same walk, so what is said there of symbols, sub-block numbering, code, `lines` and offsets
holds here too. Where Python differs:

- **Function units** are every `def` and `async def`: top-level functions, methods, and
  functions nested in functions. A decorated one starts at its first decorator. A stub body
  (`...`) is a unit (the statement floor drops it); a lambda is part of the unit around it.
- **Symbols** are dotted paths through enclosing classes and units: `Router.add`,
  `outer.inner`.
- **Export status:** a top-level name (not inside a function or class; inside a top-level
  `if` or `try` still counts) is exported when it is in `__all__`, if the module assigns
  `__all__` once, at top level, a literal list or tuple of plain strings, and no other
  top-level statement uses it (`__all__.append`, `+=`); otherwise when it does not start with
  `_`. A tuple or list assignment (`a, b = ...`) binds each name in it. A method or nested class is exported when its class is and its
  name is a dunder or has no leading `_`. A function nested in a function is not.
- **Sub-blocks** are a `for` or `while` loop (header and body, without its `else`), an `if`
  (condition and consequence; an `elif` gives an `if` block too), an `else` body (of an `if`,
  a loop or a `try`), a `try`, `except` or `finally` body, a `with` statement, and each `case`
  of a `match`. Kinds: `for`, `while`, `if`, `else`, `try`, `except`, `finally`, `with`,
  `case`.
- **Docstrings** (a string statement first in a function, class or module body) are treated
  like comments: no token, no statement, no node count.
- **Tokens:** `literal` tokens carry `literal_type` `string` (a string, or an f-string's
  format specifier), `number` (integers and floats), `boolean` or `null` (`None`); an f-string
  with `{}` gives its delimiters (`f"`, `"`) as `other` tokens, literal tokens for its text
  and ordinary tokens inside the interpolations. `identifier` is any name (`self` included);
  `keyword` is any word token of the grammar. Indentation and line ends are syntax in Python
  but give no token, so each indented body (`block`) adds `other` **structure tokens** of no
  width (`start == end`): `<indent>` at its start, `<newline>` at the end of each statement
  in it and `<dedent>` at its end. They make code that differs only in what a body holds
  hash differently, in the fingerprint and a run's hashes. They are left out of the
  normalised text and of `structure`, so vectors do not change, and a structure token on the
  edge of a span is not in it (`model.units.within`): the same run hashes the same wherever
  it stands, and the body's last `<newline>` and `<dedent>` are not the unit's.
- **Statement nodes:** a compound statement gives a header node from its keyword through its
  `:` (`if x:`, `elif y:`, `for a in b:`, `while x:`, `with f() as g:`, `except E as e:`,
  `match x:`, `case 1:`), then the statements of its bodies; `try:`, `else:`, `finally:` and
  a bare `except:` give no header. A nested function or class definition is one node,
  decorators included. Node counts leave out `block` nodes (no braces, so a body of one
  statement would count twice) and a string's quotes, so they stay comparable with
  TypeScript's; a statement holding a body (a nested `def` or `class`) counts one node fewer
  than its TypeScript form, whose `statement_block` counts.
- **Exports.** `PythonParser.exports` gives the file's own exported top-level names (the rule
  above), functions, classes and assigned identifiers, each as (name, name); imported names
  are never among them, and there are no `ReExport`s (that waits for a Python module map).

## Findings schema

`Finding.to_dict()` writes one JSON object per finding:

```json
{
  "finding_id": "f-3fa94c1e07b2d865",
  "new_unit": {"file": "src/import/rows.ts", "symbol": "parseRows", "lines": [40, 72], "level": "function"},
  "match_unit": {"file": "src/import/csv.ts", "symbol": "readTable", "lines": [12, 58], "level": "function"},
  "matched_ranges": [{"new": [44, 61], "match": [18, 35]}],
  "matched_ranges_source": "alignment",
  "scores": {"embedding_cosine": 0.91, "alignment": 0.78},
  "proof": null,
  "company": {"basis": "hits", "count": 1, "at_least": false, "files": 1, "modules": 1, "run": null,
              "members": [{"file": "src/import/tsv.ts", "symbol": "readRows", "lines": [9, 40], "level": "function", "module": "import", "in_diff": false}],
              "more": 0},
  "existing": {"file": "src/import/tsv.ts", "symbol": "readRows", "lines": [9, 40], "level": "function",
               "score_new": 0.86, "score_match": 0.84, "in_company": true, "importable": "allowed"},
  "verdict": "extract_shared",
  "confidence": "medium",
  "proposed_change": "Extract the field-splitting loop into a helper and call it from both.",
  "reasoning": "Both loops split a line on the delimiter and trim each field.",
  "scope": "same_module",
  "public_api": false,
  "dependency": null,
  "shared_home": [],
  "delivery": "log",
  "config_version": "v1"
}
```

Against the spec's illustrative schema it adds `reasoning` (N3), `public_api` (the export half
of the scope condition), `dependency` (`allowed`, `forbidden`, `unknown` or `null`) and
`shared_home` (a list of module names) from the module map (stage 8), and `delivery` (`deliver`, `escalate` or `log`, from the delivery
rule). `finding_id` is `f-` and 16 hex digits, stable for the same locations and code (see
stage 8), not the spec's date and counter. Every finding is written, whatever its
`delivery`; a caller whose agent acts by itself passes on only `deliver`. A test (`tests/test_merge_emit.py`)
checks that this example has the keys `Finding.to_dict` writes, in its order. With alignment off, `scores.alignment` is `null` and `matched_ranges_source` is
`"judge"`. `scope` is `same_module` or `cross_module`. `proof` is `null` for a pair found by
its cosine alone, and always with hash proof off (`src/toki/configs/v1.toml`), where every other field
is as before it existed. For a proven copy
([ADR-0017](../decisions/0017-prove-copies-by-normalised-hash.md)) it is
`{"form": "verbatim" | "renamed", "bucket": n}` (`Proof`; `bucket`, the functions other than
the new unit's that share the hash), `matched_ranges_source` is `"proof"` (the equal runs'
lines), and `scores.embedding_cosine` is `null` when either unit is hash-only, and
`scores.alignment` `null` too, since stage 6 skips proven pairs.

`company` is the pair's company (`Company`, set by stage 4; the
[abstractions design](../backlog/abstractions-design.md), 2.1), report-only: no verdict, prompt
or delivery condition reads it. `basis` `run` is a proven pair's: its members are the
functions `proof.bucket` counts (so `count` equals `bucket`), nearest the new unit first, the
match among them, and `run` is the run they share as `{"new": [s, e], "match": [s, e]}`, the
largest bucket's, which need not be the run the judge is told about. `basis` `hits` is a
cosine pair's: the new unit's other search hits at or above `embedding_threshold`, less the
match, best first, and `run` is `null`; stage 4 keeps only `top_k` hits, so when they filled
it `at_least` is `true` and `count` is a floor. `count` is at most `top_k - 1` as a rule, and
`top_k` for a pair of two diff units found only from the other unit's search, when the
match is not among the new unit's own hits. `files` and `modules`
count the members' distinct files and modules (the F14 fallback, `module_of`). `members`
lists at most 8 (`COMPANY_SHOWN`), each a unit reference with its `module` and `in_diff`
(one of the diff's units, not an indexed one), and `more` how many are left out; the counts
are over all of them. A proven pair whose sides swap (two diff functions) gets the company
seen from its new unit: the old new unit takes the match's place, a diff function nested in
the new unit leaves (the overlap rule), and `proof.bucket` counts the same set; one merged
into a cosine pair named the other way round gets it `reversed` (`Company.reversed`).
`toki check` prints it as a `company:` line when there is more than the pair: for `run`
when `count` is above 1 ("the match and 2 other functions share the run at new lines
12-15, 3 functions in 2 files and 2 modules"), since the match is a member; for `hits`
when it is above 0.

`existing` is a unit that may already do the pair's common job (`Existing`, found by stage 4
and checked by stage 8; the abstractions design, 2.2), report-only like `company`: no
verdict, prompt or delivery condition reads it, and `toki check`'s text does not print it.
It is a unit reference with `score_new` and `score_match`, its cosines to the new unit and
to the match (both at or above `embedding_threshold`); `in_company`, `true` when it is one
of `company`'s members (always so on a `hits` company, where it is more likely a third
near-copy than a helper); and `importable`, `allowed` when both sides' modules may depend on
its module (its own module included) or `unknown`; a `forbidden` candidate never appears.
It is `null` when no candidate is left, and always `null` for a pair that was not searched:
a pair of sub-blocks, or one with a hash-only side (`scores.embedding_cosine` `null`).

<a id="readers-of-the-findings-json-and-the-proof-key"></a>

The one program that parses the findings JSON is toki itself (`commands.py`): `toki check`
prints a proven pair's form as a `proof:` line and a non-empty company as a `company:`
line, and reads no `scores`, and `toki history` reads
`counts.units_checked` and each finding's `finding_id` and `verdict`. A coding session
parses none: the instruction a repository adds (`toki instructions`) runs the check, and
its agent reads the printed text, though it may open the saved `findings.json` itself. Any
other reader of the JSON must accept the `proof`, `company` and `existing` keys, the
document's `families` and `families_not_computed` (which only `toki check --json` passes on), a `null` `scores.embedding_cosine` and
`scores.alignment`, and `matched_ranges_source` `"proof"`.

### The findings document

`toki check` saves the findings inside one JSON document (`CheckResult.to_dict()`), as
`findings.json` in its run folder, with the config's overrides (`config_overrides`,
`commands.with_overrides`) after `config_version` (`{}` for none; the
[configuration reference](./configuration.md#the-repositorys-own-config)); the example shows
`CheckResult.to_dict()` alone:

```json
{
  "status": "ok",
  "config_version": "v0",
  "base": "676c8f80fcafc49e6e74c847a8f0d9c44cc7faee",
  "head": "6fd1cf40c20f82f1a3ee69f2b1fffc9edb8dd3af",
  "module_map": {"source": "fallback", "digest": "", "modules": [], "unread": []},
  "findings": [],
  "families": [],
  "families_not_computed": null,
  "failure": null,
  "latency_s": {"setup": 4.7, "load_index": 0.005, "map_units": 0.006, "prepare": 0.001, "embed": 0.17, "search": 0.003, "suppress": 0.001, "judge": 0.002, "merge_emit": 0.003, "families": 0.4, "total": 5.3},
  "counts": {"units_touched": 5, "excluded": 0, "units_checked": 3, "pairs_searched": 29, "pairs_kept": 29, "judge_calls": 29, "pairs_judged": 29, "findings": 25}
}
```

`status` is `ok`, `failed_open`, or `not_checked` when the base has no unit to index (then
`findings` is empty and `failure` null); when it failed open, `findings` is empty and `failure`
holds `stage`, `error_type` and `message`. `base` and `head` are the resolved commits
(`null` when the run failed before resolving them). `module_map` names the map stage 8 used:
its `source`, the `digest` of the files it was read from (the manifests, the override and
the public-surface files), the declared modules' names and
the files it could not read; when the run failed open, the map it had by then (the fallback
when it failed before reading one). `findings` holds one object per
finding, as above (left empty in the example for space). `families` holds one object per
family of the shown findings (`Family.to_dict`, [ADR-0025](../decisions/0025-families-are-facts-for-the-caller.md);
empty when the run failed open, showed no finding, or found no family):

```json
{
  "family_id": "y-0123456789abcdef",
  "proposed_by": "path or history, not judged",
  "finding_ids": ["f-484ae4d36b46f4fb"],
  "history_read": true,
  "members": [
    {"file": "redis/client.py", "symbol": "Redis.foo", "lines": [10, 30], "level": "function",
     "module": "dir:redis", "in_diff": true, "mirrored": true, "co_changed": false,
     "history_read": true, "importable": "unknown"},
    {"file": "redis/asyncio/client.py", "symbol": "Redis.foo", "lines": [12, 33], "level": "function",
     "module": "dir:redis", "in_diff": false, "mirrored": true, "co_changed": false,
     "history_read": true, "importable": "unknown"}
  ],
  "links": [{"unit": 0, "member": 1, "basis": "mirror", "commits": []}],
  "commits": [{"sha": "…", "date": "2026-11-02T10:00:00+00:00", "changed": [1], "missed": [0], "branch": false}],
  "holes": 1
}
```

`members` are the family's units (the shown findings' units first, in shown order; each
`UnitRef` as in a finding, then its module, whether its lines are the head's (`in_diff`),
whether a mirror or co-change link touches it, whether its history was read, and
`importable`, whether every other member's module may depend on its module: `allowed`,
`forbidden` or `unknown`). `links` say which member proposed which, by position, once a
pair of members and basis; a co-change link names the commits the two share. `commits` are
the non-bulk commits that changed two or more members, or that are holes (`missed` names the
members a commit did not change that existed then), newest first; `branch` marks one between
the base and the head. `history_read` is false when any member's history was not read (a
shallow clone, or a history that starts at a rename): then the family never says it has no
hole. `families_not_computed` is `null`, or, when the families stage failed or the time
budget ran out, `reason` (what went wrong, as a person reads it) and `finding_ids`, the
shown findings it gave no family (all of them after an error; the lowest-ranked when time
ran out). A test (`tests/test_pipeline.py`)
checks this example has the keys `CheckResult.to_dict` writes, in its order, and the same
`counts`.

### The sweep report

`toki sweep` writes one JSON document (`SweepResult.to_dict()`, led by `cli.py`'s `status`,
[above](#composition-pipelinepy-and-clipy), and with `config_overrides` after
`config_version` as in the findings document; the example predates both), shown here from the hono
run regenerated from its verdict cache ([log](../../experiments/logs/2026-11-30-sweep-step2-hono-cached.md)), cut to the first
delivered group (of 12) with its text shortened, `intentional` (29 groups) left empty, and
`roll_up` cut the same way (it shows that one group, not the run's roll-up).
That run predates `built`, which sits after `in_scope`, so it is not shown; the counts after
`judged_groups` are what the run's figures imply:

```json
{
  "commit": "92f4a6f5734a646bb97398759486a290e12b0422",
  "config_version": "v1-sweep-hono",
  "in_scope": {"function": 311, "block": 713},
  "queue": 67,
  "judged_groups": 67,
  "skipped_groups": 0,
  "calls": 0,
  "failed_calls": 0,
  "judge_stopped": false,
  "judge_error": null,
  "prune_error": null,
  "left_out": 26,
  "deliberate": [{"paths": ["src/adapter/**", "adapters/*/src/**"], "reason": "the core adapters are deprecated and removed in v5; …", "pairs": 46, "groups": 30}],
  "delivered": [
    {
      "group_id": "g-copies-23ac3dfe351b64ef",
      "layer": "copies",
      "level": "block",
      "status": "delivered",
      "nodes": 110,
      "best_cosine": 1.0,
      "centre": {"file": "src/middleware/jwk/jwk.ts", "symbol": "jwk.jwk.if@4", "lines": [99, 120], "level": "block"},
      "members": [
        {"file": "src/middleware/jwk/jwk.ts", "symbol": "jwk.jwk.if@4", "lines": [99, 120], "level": "block"},
        {"file": "src/middleware/jwt/jwt.ts", "symbol": "jwt.jwt.if@4", "lines": [99, 120], "level": "block"}
      ],
      "pairs": [
        {
          "new_unit": {"file": "src/middleware/jwt/jwt.ts", "symbol": "jwt.jwt.if@4", "lines": [99, 120], "level": "block"},
          "match_unit": {"file": "src/middleware/jwk/jwk.ts", "symbol": "jwk.jwk.if@4", "lines": [99, 120], "level": "block"},
          "embedding_cosine": 1.0,
          "verdict": "extract_shared",
          "confidence": "medium",
          "reasoning": "The two blocks are line-for-line identical. …",
          "proposed_change": "Extract the cookie token lookup into a shared helper, e.g. getTokenFromCookie(ctx, options.cookie), …",
          "matched_ranges": [{"new": [99, 120], "match": [99, 120]}],
          "cached": true
        }
      ]
    }
  ],
  "intentional": [],
  "unjudged": [],
  "roll_up": {"findings": [{"groups": ["g-copies-23ac3dfe351b64ef"]}], "places": []}
}
```

`in_scope` counts the units in scope per level and `built` the build's units per level;
`queue` is the groups left after `deliberate` and the suppression list; `judged_groups` how
many were judged, `skipped_groups` how many the budget skipped (they are `unjudged`);
`calls` the judge calls made (failed ones included, cached verdicts not), `failed_calls`
how many of them failed, `judge_stopped` whether three failures in a row stopped the
judging, and `judge_error` why the last failed call failed (null when none did);
`prune_error` why old indexes were not deleted after the sweep made the commit's build (null
when they were, or when it made none); `left_out` the groups whose pairs were all judged `not_similar`, counted and not listed (ADR-0024). `deliberate` has one count per sweep-file entry. `delivered`,
`intentional` and `unjudged` list groups by status
([data model](#data-model)), each in the order the groups were judged (`rank` order, except
that a group the suppression list shrank keeps its place). A group's `nodes` is 0 for a near-copy group;
a pair not judged has `"verdict": null` and no other judgement keys. `matched_ranges` are file
lines. `cached` is true when the verdict came from the verdict cache; a pair listed in two
groups shows the later group's flag for both. A member in the centre's function, or in a
near-copy group the centre's copy group, has no pair (`group`).

`roll_up` (`roll_up(delivered)` in `sweep.py`) adds a reading aid over `delivered`, made with
no model and no new verdict, so it changes nothing that was judged (N1); the groups stay the
report's findings and it refers to them by `group_id` only (ADR-0015, decision 1). In
A group counts by its confirmed units (`GroupReport.confirmed_members`):
its members less the far member of each pair not judged `reuse_existing` or
`extract_shared` (`CandidateGroup.without`), so its centre, the members of its confirmed
pairs and the members its pairs leave out (those in the centre's function) stay, and a
member whose pair was rejected or not answered never links or places a group.
In `findings`, delivered groups whose confirmed units nest in one file (a shared unit, or a
block inside another group's function; units that only touch on one line stay apart) are
merged into one finding, transitively: each lists its groups in report order, the first
being its lead, and the findings run from most groups to fewest, ties in report order.
`places` lists each file where confirmed units of two or more findings sit (a class's
findings are listed together, and so are two classes of one file:
[places by class](../backlog.md#roll-up-places-by-class)), each with its findings' leads,
from most findings to fewest, ties by file. Groups that share no
code and no place, such as one shape of code repeated across packages, are not joined.

## Invariants

The layer rules and the I/O boundary check (which module may import which, and the
`forbidden` contracts that keep I/O in `adapters/`) are in the
[architecture reference](./architecture.md#layer-rules-and-the-io-boundary-check). Beyond
them:

1. **Model values are immutable.** Every dataclass is frozen; vectors are the one exception
   (numpy arrays inside frozen records, compared by identity).
2. **The judge never answers `consolidate_cluster`**, which is reserved (ADR-0025): stages
   pass it `JUDGE_VERDICTS`.

## Known gaps and concerns

Checked against the code on 2026-11-21.

- The time budget cannot interrupt a stage that is running: a slow embed or alignment
  overruns until it returns, and only the judge checks the budget between its calls.
- The judge cannot run at temperature 0 (the API rejects sampling parameters), so two runs
  of an uncached pair may differ; only the verdict cache makes a verdict repeatable (N4).
- Stage 7 calls the judge one pair at a time, each call a few seconds with thinking on, so
  a diff with many surviving pairs may run out of budget and fail open with no findings
  (N2). With `embedding_threshold` 0.0, a 22-line function gave 29 pairs on hono. Parallel
  calls, a lower `judge_effort`, a pair cap or a real threshold are options (S18).
- Prompt `p1` is untested against real pairs; S18 checks its precision (and Sonnet 5.5
  against Opus 5.5) on a sample. It never sees the embedding or alignment scores.
- `map_units` assumes the index was built at `base`, and `check` fails open unless the
  store holds a build of the `--base` commit. Checking against an index built at
  another commit (e.g. current main) would need the exclusion ids mapped to that commit.
- A check fails open when its build is pruned before its last read of it: its commit is
  indexed again, or five other commits are. Builds under a config version no longer used are never pruned.
- Search pairs the diff's units with each other, so two sibling sub-blocks of one new
  function that look alike (the two trimming loops of a copied trim function on hono,
  cosine 0.87) become a finding of their own.
- With whitening at 256 directions and the original representation, a copy with every
  identifier renamed scores well below an exact copy: on hono a copied
  `trimCookieWhitespace` scored 0.59 against its original, though it still ranked first
  (the next candidate 0.15). E1 (normalised code) and S18's thresholds should account for
  it.
- `search` uses an exact flat index; past a few hundred thousand units an approximate
  FAISS index (IVF or HNSW) behind the same port would be needed.
- `Config.embedding_threshold` defaults to 0.0, so a unit keeps up to `top_k` candidates
  however weak (on hono, 95 pairs for 11 functions); `src/toki/configs/v1.toml` sets 0.65, and v0
  stays at the 0.0 default.
- Suppression is keyed by normalised-code fingerprints, so a material change to either unit
  changes the key and the pair is raised anyway. The drift check only bites where the
  fingerprint holds but the vector moves: with the `original` representation, renamed
  identifiers, changed literals or comments. With `normalised` alone, drift is always 0.
- Suppression entries are never re-based: after a new config version an entry's vectors
  cannot be compared, so the pair stays suppressed for good. Nothing writes entries yet; the
  agent loop (out of phase 0's scope) will.
- `module_of` matches a source root (`Config.source_roots`) from the top of the path only:
  a root below the top must be named in full (`packages/api/src`), and one root cannot name
  every `src` in a monorepo.
- The public surface does not follow a bare specifier, a tsconfig `paths` alias, a
  wildcard `exports` leaf or an exported namespace: the module is then `partial`, and
  `is_public` gives `None` (today's file-export rule) for a unit it did not find, so a
  missed name never reads as "not public". Members of an anonymous
  `export default class` are not in the surface. A package whose entry is a build output
  and whose own `tsconfig.json` neither sets `outDir` nor extends a file that does (say,
  `outDir` only in a root tsconfig it does not extend) gets `entries` `None`, so no surface.
- Stage 8 keeps only the widest pair of a merge group: the ranges of the other pairs (e.g. a
  second, non-overlapping sub-block on the same target) are not in the finding, and those
  pairs log no event. Files directly in a source root share module `""`, so they are all
  `same_module` with each other.
- `public_api` is read from the verdict, not from the judge's proposed change, so a
  `reuse_existing` whose proposal keeps the new function as a thin wrapper still counts as
  removing it.
- tree-sitter-typescript 0.23.2 does not parse some newer generic call-signature syntax: 8
  of hono v4.13.19's 458 TypeScript files have an error node, mostly in type declarations.
  tree-sitter recovers, so those files still give the units it can find, but a unit spanning
  an error may have wrong bounds.
- The F4 statement floor counts statement nodes, so a long single-expression arrow function
  (one node) is dropped however much it does, and a unit's size in lines plays no part.
- hono v4.13.19 keeps its AWS Lambda adapter twice (`adapters/aws-lambda/` and
  `src/adapter/aws-lambda/`); with the whole repo indexed, those copies match each other.
- Whitening at the default 256 directions, fitted on hono's 737 kept sub-blocks, pulls apart
  small blocks that differ only in a literal (`case 34: escape = '&quot;'` against
  `case 60: escape = '&lt;'`: cosine 0.08). Fewer directions keep such near-copies closer
  (mean 0.90 at 32). E1 chose no transform for search (D32) and E3 none for alignment
  (D36), so the configs they carry forward do not use `whiten_dims`; `src/toki/configs/v0.toml`
  and `Config`'s default still whiten to 256 until v1 replaces them
  ([E3 log](../../experiments/logs/2026-11-22-e3-alignment-calibration.md)).
- Node vectors go through the transform fitted on pooled unit vectors. Statement-level
  states are distributed differently (raw node cosine on hono: mean 0.22; after the unit
  transform: mean 0.04, p90 0.15, p99 0.66), so the transform decorrelates them but was not
  fitted for them. E3 tried only this unit-fitted whitening against none; a transform fitted
  on node vectors is untried.
- Alignment embeds original code only. E1's alignment arms are set aside (D34): they would
  need the statement spans mapped into the normalised text, and a transform of the node
  vectors' width (under `Representation.BOTH` stage 6 raises `StageError`; under `normalised`
  the transform comes from normalised unit vectors, another space from the original-code node
  vectors).
- A matched range runs from the first aligned statement to the last, so it leaves out a
  unit's signature line and closing brace (the 11 hono aws-lambda copies score 1.0 and span
  every statement node, about 85% of their lines).
- The `alignment_tau` default (0.5) is the prototype's. E3 chose τ 0.7 with no transform and
  kept the gaps at 1.0/0.5 (D36); E2's configs set it. On hono, τ 0 lets 90% or more of wrong
  pairs align end to end, and even at τ 0.7 8-14% of wrong pairs (mostly short blocks, by
  reading) still do ([E3 log](../../experiments/logs/2026-11-22-e3-alignment-calibration.md)).
- With alignment on, two behaviours besides the alignment score change the findings
  ([E2 log](../../experiments/logs/2026-11-23-e2-alignment-value.md)). The judge, told
  ranges are not needed, answers `extract_shared` less and `intentional` more on true
  duplicates (on E2's 90 cases, 107 pairs actionable only when asked for ranges, 6 only when
  not). And stage 8 merges on stage 6's ranges, which every pair has whatever its verdict,
  so an `intentional` pair can be the widest of its group and turn the finding into a logged
  one; with alignment off, an `intentional` judgement with no ranges is dropped at stage 7
  first. In E2 the first cost 4 of 9 lost hits and the second 5. E2 left alignment off (D39);
  backlog: "Ask the judge for ranges when alignment is on".
- `structure` reads tokens, not the syntax tree, so its counts are approximate (e.g. a
  `case` block reads one level shallow, a call through `a[k](x)` is missed).
- Unit symbols are written as in the source, so a computed member (`this[method]`) keeps its
  brackets; two units with the same symbol in one file differ by line range in `Unit.id`.

## Key files

| File | What it holds |
|---|---|
| `src/toki/model/` | The data model and its pure helpers |
| `src/toki/ports/` | One Protocol per external service |
| `src/toki/stages/` | One module per stage, plus the sweep's `group`, `deliberate` and `emit_groups` |
| `src/toki/adapters/` | One module per adapter, plus `files.py` (the command line's config and output files, and the instruction text), `anthropic_key.py` (the API key lookup), `claude_cli.py` (one blind `claude -p` call), `module_map.py` (the module map from the target repository), `sweep_file.py` (the sweep's deliberate copies) and `home.py` (the home, its lock and the I/O of `toki check`) |
| `src/toki/pipeline.py` | The composition root: `build_index`, `parse_at`, `check`, the time budget and fail-open, `sweep` and its judge-call budget, the adapter factories |
| `src/toki/cli.py` | `toki check`, `toki status`, `toki setup`, `toki history`, `toki answer`, `toki index`, `toki sweep`, `toki instructions` and the hidden `toki review`; the global options, the start guide, help and exit codes |
| `src/toki/commands.py` | `toki check`: the order of its steps, its printed report and the run it saves; `toki history`'s counts; `toki answer`'s write into a saved run; `toki status`'s look at what a check would meet; `toki setup`'s plan of the files it writes (ADR-0021) |
| `src/toki/instructions.md` | The instruction `toki instructions` prints, package data: a repository's `CLAUDE.md` or `AGENTS.md` section that has its coding sessions run `toki check` |
| `src/toki/configs/` | The shipped configs, package data: `v0.toml` (the prototype, every field spelled out; equal to `Config`'s defaults, a test checks it), `v1.toml` (phase 1) and `v2.toml` (v1 with hash proof; what the commands run without `--config`) |
| `tests/fakes/` | An in-memory fake per port (on the test path as `fakes`; `FakeJudge` records each call's pair, verdicts and `want_ranges`, and takes a `prompt_version`; `FakeRepo` takes line histories by `(rev, path, start, end)`, follows their commits' parents for `is_ancestor`, and records each `line_history` call in `history_calls`); `toy_ts_units`, a line-based stand-in for the TypeScript parser (regex tokens, one statement node per line) |
| `tests/fixtures/` | `GitFixture`, a throwaway git repository for tests (on the test path as `fixtures`) |
| `tests/test_experiments.py` | The experiment harness (`experiments/README.md`): seed selection and the runner's scoring on a `GitFixture` with fakes; the partial-clone generator with the real TypeScript parser; POJ-104 loading and MAP@R on a tiny archive |
| `tests/test_reimplement.py` | The blind re-implementation generator with a scripted model: the re-implementer never sees the seed, the patch lands in a same-module neighbour, failures and the cache; `experiments/llm.py`: the blind CLI call's flags and environment, the API call's request and parsing, the backend switch |
| `tests/test_check.py`, `tests/test_history.py`, `tests/test_answer.py`, `tests/test_status.py`, `tests/test_wheel.py` | `toki check`, `toki history`, `toki answer` and the hidden `review` through `cli.main` with real git, FAISS and SQLite and fake parser, embedder and judge; the history's counts over runs written by hand; the built wheel, with its config and instruction text, installed with no checkout on the path (`--no-deps`, borrowing this environment's packages, so nothing is downloaded) |
| `tests/test_pipeline.py`, `tests/test_cli.py` | End-to-end runs on a `GitFixture`: the pipeline on fakes, and the CLI with real git, FAISS and SQLite and fake parser, embedder and judge |
| `tests/test_sweep_pipeline.py`, `tests/test_group.py`, `tests/test_deliberate.py`, `tests/test_sweep_model.py` | The sweep: its chain on fakes (report, rerun, budget, failing judge, sections, CLI), its stages, the sweep file and its types |
| `pyproject.toml` | The import-linter contracts; torch and transformers among the core dependencies, the empty `models` dependency group (kept so `uv sync --group models` still works) and the `models` pytest marker (a test that loads a real model, skipped unless its weights are in the Hugging Face cache); the `live` marker for tests that call a paid API (each skipped unless `TOKI_LIVE=1` and a key is set); `pythonpath` puts `tests/` and the repository root on the path, so tests import `fakes`, `fixtures` and `experiments` |

## Where to go next

| You want | Read |
|---|---|
| How the parts fit, the layer rules, where code leaves the machine | [Architecture](./architecture.md) |
| What each stage must do | [Spec](../specifications/toki-diff-driven-similar-function-detection.md) |
| Why pipes and filters with ports | [ADR-0001](../decisions/0001-pipes-and-filters-with-hexagonal-edges.md) |
| Every `Config` field and the TOML format | [Configuration reference](./configuration.md) |
