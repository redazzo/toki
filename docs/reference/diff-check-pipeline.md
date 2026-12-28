---
kind: reference
status: current
updated: 2026-12-28
owns: [diff-check-pipeline, data-model, ports, findings-schema, composition-root, cli, sweep]
---

# Diff-check pipeline

How the diff check is put together: the shared data model in `src/toki/model/`, the ports
in `src/toki/ports/`, the stage chain, and the findings JSON. What each stage should do,
and why, is in the [spec](../specifications/toki-diff-driven-similar-function-detection.md); this doc
does not restate it. Why it is built as chains of filters with ports is
[ADR-0033](../decisions/0033-chains-of-filters-with-ports-and-two-composition-roots.md). It also owns the
sweep, `toki sweep`: a second chain over a whole build that reuses stage 5 between
filters of its own
([ADR-0037](../decisions/0037-a-report-only-sweep-lists-copy-groups-for-a-reader-to-decide.md);
its [composition](#composition-pipelinepy-and-clipy) and [report](#the-sweep-report)).

## The pipeline in one paragraph

Seven stages, one filter module each in `src/toki/stages/`, pass typed values from
`toki.model` along a chain; stage 7, the LLM judge, is removed
([ADR-0035](../decisions/0035-findings-are-facts-and-the-caller-decides-each-one.md), decision 1; its code is at
the tag `judge-final`), and the stages keep their numbers. Every service a stage needs
(git, the parser, the embedding model, the vector index, the store) reaches it as a port, a `typing.Protocol`
from `toki.ports`, passed in as an argument. Adapters in `src/toki/adapters/`
implement the ports, and only `pipeline.py` and `cli.py` wire them in (ADR-0033, decision 5). Each port
also has an in-memory fake in `tests/fakes/`, so a stage is tested without models, git or
network.

```
 Repo, Parser ─► map_units ─► prepare ─► embed ─► search ─► suppress ─► align ─► merge_emit ─► findings JSON
                 DiffUnits    Unit       Vector   Pair      Pair        Pair     Finding
                             (Embedder) (VectorIndex) (Store,     (Embedder)
                                                      VectorIndex)
```

## Data model

All types are frozen dataclasses or `StrEnum`s, importable from `toki.model`. A stage
enriches a value with `dataclasses.replace`, never by mutation.

| Type | Module | What it is |
|---|---|---|
| `LineRange` | `ranges.py` | Inclusive, 1-based line range; `overlaps`, `intersection`, `contains`, `to_list` |
| `Unit` | `units.py` | A function or sub-block (`Level`; `UNIT_LEVELS` holds both; statement windows, a third level, are gone, [ADR-0036](../decisions/0036-copies-are-proven-by-normalised-hash-and-search-has-no-statement-windows.md), decision 1), with code, `Token`s and `StatementNode`s (character offsets into `code`; a statement's `nodes` counts the named syntax nodes wholly inside it, comments left out, a compound statement's header counting only its own; `None` only in a unit not made by the parser, since the store refuses a statement without one), export status and, for a block, its `parent` function's id. `map_units` adds `change`, `changed_lines` and, on a `modified` unit, `base`, its `BasePlace` (file and lines in the base commit, and the `symbol` of the base unit there, `None` when no unit holds them); `base_place` gives that for any unit, an index unit's being its own place; `prepare` adds `normalised` and `fingerprint`, and with hash proof on `runs` (its `StatementRun`s: lines, named nodes, `fingerprint` and `raw` hash of each run of `RUN_LENGTH` = 4 statements that reaches `Config.hash_min_nodes`) and `hash_only` (kept under F4's floor for its runs alone, with no vector; [ADR-0036](../decisions/0036-copies-are-proven-by-normalised-hash-and-search-has-no-statement-windows.md)) |
| `Unit.id` | `units.py` | `file:symbol:level:start-end`, stable within one revision; the key of the index and the store |
| `Structure` | `units.py` | A unit's cheap structural features from stage 3: nesting depth, loop count, call count |
| `UnitRef` | `units.py` | A unit's location without its code, as findings carry it |
| `Hunk`, `FileDiff` | `units.py` | A diff in git's terms; a path is `None` for an added or deleted file. `FileDiff.base_lines(lines)` maps a range of the new side to the old side (stage 1), `head_lines` the old side to the new (stage 8) |
| `DiffUnits` | `units.py` | Stage 1's output: units to check, the `excluded` index ids (F3), and the diff's files (`diffs`) |
| `ToHead` | `units.py` | Moves a base place to the checked tree through the diff's files (`ToHead.of(diffs)`; `lines`, `ref`): stage 8, for indexed units |
| `Hit` | `findings.py` | One vector-index result: unit id and score |
| `Pair` | `findings.py` | A new unit and a candidate, with `Scores` (the cosine, `None` for a proven pair with a hash-only unit, and the alignment score; `Scores.cosine` gives the cosine where it must exist, raising `ValueError` on `None`: the sweep and the experiments read it), `MatchedRange`s, their `RangeSource` (`alignment`; `proof` for a proven pair's equal runs; `units`, both units' whole ranges, which stage 8 gives a pair with neither), and for a proven pair its `Proof` (`form`, a `ProofForm`: `verbatim` or `renamed`; `bucket`, the functions other than the new unit's that share the hash; `region`, the region a proven finding points at, and `differs`, the tokens that differ there, stage 4; `reversed()` swaps the sides; [ADR-0036](../decisions/0036-copies-are-proven-by-normalised-hash-and-search-has-no-statement-windows.md)), and from stage 4 its `Company` (`basis`, a `CompanyBasis`: `run` or `hits`; `members`, `Member`s: a `UnitRef`, its module and whether it is in the diff; `at_least`; `run`; `count`, `files` and `modules`; `new`, the new unit as a member, left out of the JSON; `reversed(match)` swaps the sides; [the findings schema](#findings-schema)), `None` for a sweep pair, and from stage 4 its `existing`: a tuple of at most `EXISTING_KEPT` (3) `Existing` candidates (`unit`, a `UnitRef`; `score_new` and `score_match`; `in_company`; `importable`, a `Dependency` that stage 8 sets, `None` until then), `()` when searched and none found, `None` when not searched (a block pair, a pair with a hash-only side, or a sweep pair). `label` is `"<new id> ~ <match id>"`; `fingerprints(stage)` gives both units' fingerprints, `locations(stage)` their location ids (`location_id` with prefix `l-` over each unit's file, symbol, level and fingerprint), and `key(stage)` the `pair_fingerprint` of the fingerprints, or of the location ids for a proven pair whose two fingerprints are equal, each raising `StageError` for `stage` when `prepare` has not run. `Verdict`, `Judgement`, `Confidence` and the verdict-cache keys went with the judge (ADR-0027) |
| `Finding` | `findings.py` | One finding, facts only (ADR-0035, decision 2): its `kind` (`FindingKind`: `proof` or `cosine`, from `proof`), units, their places in the base, ranges, scores, `embedding_model`, proof, company and `existing`; `to_dict()` gives the JSON below |
| `Suppression` | `records.py` | A suppression-list entry (F10): both units' code fingerprints, their stage 3 vectors (both, or neither for a proven pair's entry), the reason, the `config_version` those vectors come from, and for the entry of a proven pair whose two fingerprints are equal both units' location ids (`new_location`, `match_location`; both or neither; [ADR-0036](../decisions/0036-copies-are-proven-by-normalised-hash-and-search-has-no-statement-windows.md), decision 10). `pair_fingerprint` is its order-free key, as `Pair.key` gives it: over the location ids when it has them, else the fingerprints; `vectors_for(fp, fp)` gives the stored vectors in the order asked, whichever unit was `new`, or `None` for an entry without them |
| `FittedTransform` | `records.py` | The transform fitted for one config version (N4). Vectors are `Vector`, a float32 numpy array. `apply_transform(raw, transform, parts=...)` applies it (stages 3 and 6); `width` is the width of its output |
| `OutcomeEvent`, `FailureEvent` | `records.py` | Structured events (F12, N6). `OutcomeEvent.for_pair(key, outcome, version, label, reason)` builds the event of a pair that never became a finding: detail `"<reason>: <label>"`, or the label alone |
| `IndexInfo` | `records.py` | What an index build recorded: its id (`build`, unique), the commit, its `BuildKey`, and how many functions and sub-blocks it indexed; `check` picks the build by commit and key |
| `BuildKey` | `records.py` | What a build and its fitted transform are keyed by besides the commit ([ADR-0040](../decisions/0040-index-builds-the-vector-cache-and-the-embedder-identity.md), decision 7): the config version, the embedder's `identity` (so a build made on a GPU is not reused on a CPU), and the index format number `INDEX_FORMAT`, bumped by any toki change that alters units, vectors or index records under an unchanged config version; toki's own version is not in it |
| `Config` | `config.py` | The one versioned configuration (N4); invalid values raise `ConfigError`. Its fields, defaults, the stage that reads each one, and the TOML file format are in the [configuration reference](./configuration.md). `config_from_mapping(data)` builds one from plain TOML values, `config_to_mapping(config)` gives them back |
| `Representation` | `config.py` | `original`, `normalised` or `both` (F5, set by E1); `texts(unit)` gives the unit's code in that representation, original first, and raises `ValueError` for a normalised text on a unit `prepare` has not passed; `parts` is how many vectors sit side by side in a unit's row (2 for `both`) |
| `CandidateGroup`, `SweepResult`, `DeliberateCopy` | `sweep.py` | The sweep's types ([ADR-0037](../decisions/0037-a-report-only-sweep-lists-copy-groups-for-a-reader-to-decide.md); [`group`](#the-sweeps-groupunits-vectors-config---groups-scope) builds the `CandidateGroup`s and [`deliberate`](#the-sweeps-deliberategroups-entries) leaves out declared copies, [`emit_groups`](#the-sweeps-emit_groupsgroups-store-config---tuplecandidategroup-) logs each group and [`sweep`](#composition-pipelinepy-and-clipy) chains them). A `CandidateGroup` is a copy or near-copy group (`GroupLayer`) of one level: members by id, the centre, its pairs (the centre with each other member outside its function), its size in named nodes and best cosine; `without(pairs)` drops pairs with their far members; `rank` is its queue order (copies by size, then near-copies by best cosine); `group_id` is `g-<layer>-` and 16 hex digits made like a `finding_id`; `to_dict()` is its form in the report, with no verdict. A `DeliberateCopy` is one entry of the target's `.toki/sweep.toml`; `covers(a, b)` is true when the two files match two different of its globs; a `DeliberateCount` is what one entry left out. `SweepResult.to_dict()` is the sweep's report, every group listed, with its `roll_up` ([the sweep report](#the-sweep-report)) |
| `TokiError`, `ConfigError`, `StageError`, `AdapterError` | `errors.py` | Typed errors; `pipeline.py` catches them and fails open. An adapter raises `AdapterError` (naming itself) when its external service fails |

No verdict type is left: a run saved before ADR-0027 holds the judge's verdicts as strings,
and only `is_shown` reads them.

Shared helpers live beside the types: `merge_ranges` and `overlaps_any` in `ranges.py`;
`path_excluded(path, globs)` (the F4 path-glob match), `glob_matches(path, glob)` (one
glob), `is_repo_glob(glob)` (not empty, not absolute, no `..`: the check both target-repository files make of a declared glob) and `under_root(path, roots)` (the part of a path below a source root matched at any
depth, or `None`: the sweep's scope, where `module_of` matches a root from the top only) in
`paths.py`; `code_fingerprint` (SHA-256 of normalised code, whitespace collapsed),
`abstract_tokens` (the normaliser's token texts: identifiers numbered by first use, literals
by type), `tokens_fingerprint` (`code_fingerprint` of those texts joined by spaces: a unit's
fingerprint, and a statement run's), `raw_fingerprint` (SHA-256 of the token texts as written:
equal on both sides of a verbatim copy) and
`pair_fingerprint` (order-free) and `location_id(prefix, located)` (a prefix and 16 hex digits over units' file, symbol,
level and fingerprint) in `fingerprint.py`; `finding_id(pair, stage)` (stage 8's id, a
`location_id`) in `findings.py`; `module_of` (the F14 fallback: the first
directory under a source root matched from the top of the path; a root may have several
segments, such as `src/toki`, and the longest root that matches is skipped), `function_of(unit)` (a block's parent id, a
function's own), `fingerprint_of(unit, stage)` and `location_of(unit, stage)` (a unit's
fingerprint, and its file, symbol, level and fingerprint for `location_id`; `StageError` for
`stage` when it has none: finding ids and sweep group ids both use them), `place_of(unit)` (its
file, symbol and level), `named_nodes(unit)`
(the sum of its statements' `nodes`; `ValueError` when one is unknown), `block_symbol(function, kind, n)` and `block_kind(unit)` (a sub-block's symbol, `<function>.<kind>@<n>`, written and read back), `is_callback(unit)` (whether a block is an anonymous callback's body, `CALLBACK_KIND`), `callees(unit)` (the names a unit calls, read off its tokens: each identifier before a `(` token, its last dotted segment, less the unit's own name; by name only, for `search`'s `Existing` candidates), `within(token, start, end)` (whether a token is inside a span; one of no width must be strictly inside), `tokens_in(unit, start, end)` (a unit's tokens inside a
span of its code), `statement_runs(unit)` (each run of `RUN_LENGTH` consecutive statements with its tokens, as `prepare` hashes them and `search` finds a proof's differing tokens) and `with_vectors(units)` (all but the hash-only units, in order: the ones `embed` and the index take) in `units.py`; `components(pairs)` (connected
components, for `group`'s near-copy groups and the roll-up) in `sweep.py`; `is_shown(verdict)` (whether a saved run showed a finding with that verdict value: every finding since ADR-0027, which has none, and in a run saved before it every one but `not_similar`; what `toki history` and `toki answer` count) in `findings.py`; `apply_transform` and `normalise_rows` (row
L2-normalisation, part by part with `parts` > 1, zero rows kept zero) in `records.py`.

**The module map** ([ADR-0038](../decisions/0038-a-module-map-from-the-repositorys-declarations-gives-stage-8-facts.md)),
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
in it (a `dir:` fallback module included), else `unknown`; not transitive. `importable(to, from_)` is `forbidden` when any module of `from_` may not depend on `to`, `allowed` when each may, else `unknown`: the rule a pair's `existing` candidate is importable by. `is_public(unit)` is `None` when no declared module claims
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
| `Repo` | `resolve(rev)` (the full commit hash), `files_at(rev)`, `read_file(rev, path)`, `diff(base, head)` with renames |
| `Parser` | `supports(path)`, `parse(path, source)`: functions, then their sub-blocks; `exports(path, source)`: the file's own exported names and its `export ... from` re-exports (`FileExports`) |
| `Embedder` | `name`, `identity` (names everything that can change a text's vector: the key of the vector cache), `max_tokens`, `count_tokens`, `embed(texts)`, `embed_nodes(text, spans)` (raw vectors; `embed_nodes` takes a text of any length) |
| `VectorIndex` | `add(level, ids, vectors)`, `search(level, queries, k, exclude)` (exclusions before ranking), `vectors(level, ids)` (stored vectors by id, unknown ids left out), `ids(level)` (every id held at a level, in the order added: a loaded build's units, for the sweep), `save(build)`, `load(build)` (each build kept beside the others), `writing()` (held from before `save` until the build is published), `prune(published)` (removes what was saved for builds not published, unless a `writing` is held) |
| `Store` | `publish_build` (one build's `IndexInfo` and units with their statement runs, all or nothing; `AdapterError` for a statement without a node count), `get_builds` (the published builds, newest first), `remove_builds` (records, units and runs, all or nothing, and durably), `use_build` (which build `get_units` (units without their `runs`) and `runs_by_fingerprint` read, and `AdapterError` when it is not published or no longer is, or none is chosen), `runs_by_fingerprint(fps)` (the build's `StatementRun`s with those fingerprints, by fingerprint, each with its unit's id, ordered by unit id then lines; [ADR-0036](../decisions/0036-copies-are-proven-by-normalised-hash-and-search-has-no-statement-windows.md)), suppression list, fitted transform per `BuildKey` (`put_transform` keeps the first), `put_vectors`/`get_vectors` (the vector cache, by (embedder identity, text hash)), `log_event`, `close()` (the caller that opened the store closes it) |

Ports are `@runtime_checkable`. Every port's failures raise `AdapterError`, the fakes'
included. Where an adapter keeps its files is set when it is built, so
no port takes a path.

## Stages

Each stage is one function in `src/toki/stages/<name>.py`, taking `model/` values and
ports as arguments.

### 1. `map_units(repo, parser, base, head) -> DiffUnits`

Maps the diff from `base` to `head` to units (F1, F3), and returns the diff's files too
(`DiffUnits.diffs`), for stage 8's tree lines. Files the parser does not support are
skipped on both sides, and so are units its `keep` argument rejects: the check passes
`Config.keeps_kind`, so while `Config.callback_blocks` is off a callback's sub-block is
neither checked, excluded nor counted.

- **Units to check** are the `head` units (functions and sub-blocks) that hold at least one
  added or changed line, by the diff's new-side hunk ranges. Each carries `changed_lines`
  (those ranges cut to the unit, merged) and `change`: `added` when every line of the unit is
  changed, else `modified`. A `modified` unit also carries `base`, its place in the base
  commit (the old path, if renamed): the base unit of its level that holds the most of its
  unchanged lines, with that unit's lines and `symbol`, or its own lines mapped through the
  hunks (`FileDiff.base_lines`) when none does ([findings schema](#findings-schema)); an
  `added` one has none. Only the touched sub-blocks of a modified function are included.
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
  on it (F10).
- **Hash proof** ([ADR-0036](../decisions/0036-copies-are-proven-by-normalised-hash-and-search-has-no-statement-windows.md), decision 11) is off
  while `Config.hash_min_nodes` is 0, and then `prepare` is as above. With it on, every unit
  not `Config.dropped` is normalised and hashed before the statement floor applies.
  `Unit.runs` holds each run of `RUN_LENGTH` (4, `model/units.py`: the
  [hash match](../../experiments/logs/2026-11-29-fragment-hash-match.md) measurement
  chose runs of 4 among the lengths it compared, and the
  [yield and cost run](../../experiments/logs/2026-12-03-fragment-hash-proof-yield.md)
  set the floor over them; a new length bumps `INDEX_FORMAT`, ADR-0036 decision 12) consecutive
  statements, stride 1, whose
  statements' `nodes` sum to at least `hash_min_nodes`, once per lines and hash: its lines
  (the first statement's start to the latest end), its named nodes, its `fingerprint`
  (`tokens_fingerprint` of the run's tokens, identifiers numbered within the run, as the
  `hash_proof` experiment hashed them) and its `raw` hash (`raw_fingerprint`; equal raw hashes
  make a proof `verbatim`, else `renamed`). A run with a statement of unknown node count is
  not hashed. A unit under its statement floor with at least one such run is kept with
  `hash_only` set; one with none is dropped as before. The function of a kept sub-block
  with a run is kept too, `hash_only` if under its floor, so that stage 4 finds the
  function the run belongs to (ADR-0036, decision 3): a callback's body is one statement of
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
  is `new`: it is the new copy, so the finding names it as the new side.
- **Output.** One `Pair` per candidate with `Scores.embedding_cosine` set; index hits are
  turned back into units through `Store.get_units`. Pairs are grouped by the unit whose
  search found them, in unit order, best first.
- **Cosine.** Stage 3's `apply_transform` L2-normalises the transformed vectors, so the
  index's inner product is a cosine; neither the stage nor the index normalises again. The
  stage checks every row has length 1 (or 0) and raises `StageError` otherwise, and when an
  index id is missing from the store.
- **Hash pairs** ([ADR-0036](../decisions/0036-copies-are-proven-by-normalised-hash-and-search-has-no-statement-windows.md), decision 6), only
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
  match of other diff functions' pairs, so a diff function can be in more, while proven
  pairs stay bounded by 3 times the number of diff functions. Runs pair
  across levels; the pair is always function to function, and two diff functions pair once,
  named as the cosine path names them.
- **A proven pair** holds its equal runs as `matched_ranges` (`ranges_source` `proof`), one
  range a stretch: equal runs at one line offset, each overlapping a run already in the
  stretch on both sides, from the first run's start to the last's end on each side. A
  stretch whose new-side lines lie inside another kept range's is left out (same-shaped
  statements pair each run with each, one stretch a line offset), the told region always
  kept, then the widest first. Its `Proof` names the region a proven finding points at: the stretch
  that holds the largest run (most named nodes, then the first by lines), so two equal runs
  with other code between them are never told as one region. Its `form` is `verbatim` only
  when every run of that stretch has equal `raw` hashes; `differs` lists the identifier and
  literal texts that differ across those runs, in order, each (new, match) pair once, read from the tokens of the units
  that hold the runs (a run whose statements are not found adds none). `bucket` is the
  largest bucket the pair's function was in. When the pair is named the other way round,
  or merged into a cosine pair that is, the proof is `reversed()`. Its cosine is the two units'
  vectors' inner product, or `None` when either is hash-only (ADR-0036, decision 7). A proven pair of
  the same two units as a cosine pair (either way round) is merged into it: the cosine pair
  keeps its place and score and takes the proof, ranges and company. The others follow the cosine
  pairs. A run's lines end at its last statement's first line when that statement is
  compound (a statement node's lines are its header's), so a range can stop short of that
  statement's body. Stage 6 keeps these ranges: it does not align a proven pair.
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

The suppression check (spec stage 5, F10). `vectors` maps the diff units' ids to their
stage 3 vectors; `index` supplies the vectors of index units. It no longer attaches cached
verdicts: toki has no judge
([ADR-0035](../decisions/0035-findings-are-facts-and-the-caller-decides-each-one.md), decision 1); the store's
`verdicts` table stays, unused.

- **Keys.** The suppression list is looked up by `Pair.key`: the `pair_fingerprint` of the
  two units' `fingerprint`s (stage 2's normalised-code fingerprints), so the key is the same
  in either order and survives moves and renames. A proven pair is keyed so too, unless its
  two fingerprints are equal (two whole copies): one entry keyed on them would cover every
  whole copy in its bucket, later copies too, so its key is the `pair_fingerprint` of the two
  units' location ids instead (file, symbol, level and fingerprint each; ADR-0036, decision
  10): its entry covers those two places with that code, and is not found after a move or
  rename. A proven pair of two unequal functions, which share only equal runs, keeps the
  fingerprint key and its entry survives a move or rename (F10). A unit without a fingerprint raises
  `StageError`.
- **Suppressed pairs.** A pair with a suppression entry is dropped, and a `suppressed`
  `OutcomeEvent` is logged with the pair fingerprint as its `finding_id` (the pair never
  becomes a finding) and `"<new id> ~ <match id>"` as its `detail`. It goes on only when
  either unit has drifted: the cosine distance between its current vector and the one stored
  with the entry is more than `Config.drift_threshold`. Stored vectors are matched to units
  by fingerprint, not by which unit was `new`. A drifted pair goes on.
- **Drift distance.** Cosine distance, `1 - cos`, between stage 3's output vectors
  (transformed and unit length), the same space and measure search ranks by. Whitening has
  removed the direction every raw code embedding shares, so a distance there reflects a
  change in the code, and `drift_threshold` and `embedding_threshold` read on one scale.
- **Other config versions.** An entry stored under another config version holds vectors
  from another transform (or model), which cannot be compared, so the pair stays suppressed
  (precision first, N1).
- **Entries without vectors.** An entry stored without vectors (a proven pair's,
  [ADR-0036](../decisions/0036-copies-are-proven-by-normalised-hash-and-search-has-no-statement-windows.md)) has no drift check: the
  pair stays suppressed, and no vector is read. The proof is checked again by stage 4 on
  every run, so a pair whose code changed is no longer proven, has another key, and is not
  suppressed by the entry. Nothing in the package writes entries yet.
- **Vectors.** Read only for pairs with an entry: from `vectors` first, then
  `VectorIndex.vectors`. A missing one, or one of another shape, raises `StageError`.
- **Order.** Pairs keep their order.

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
  stage drops nothing; stage 8 drops a pair left with no range. `alignment_threshold` was
  the delivery rule's; it went with it and is now a judge key, ignored (ADR-0035, decision 11).
- **Proven pairs** ([ADR-0036](../decisions/0036-copies-are-proven-by-normalised-hash-and-search-has-no-statement-windows.md)) pass
  unchanged, with no alignment score: their ranges are the proof's, and a hash-only unit has
  no statement vectors worth aligning against a short run.

### 7. The judge (removed)

The LLM judge (spec stage 7) is removed
([ADR-0035](../decisions/0035-findings-are-facts-and-the-caller-decides-each-one.md), decision 1): its stage,
the `Judge` port, the Claude judges over the API and the `claude` CLI, its prompts and the
verdict cache's use. Stage numbers stay. How it worked, up to the tag `judge-final`, is in
this reference at that tag.

### 8. `merge_emit(pairs, store, config, module_map) -> tuple[Finding, ...]`

Turns the pairs that reach it into findings, facts only (spec stage 8, F1, F9, F12, F14, N3;
[ADR-0035](../decisions/0035-findings-are-facts-and-the-caller-decides-each-one.md)). It also takes
`diffs`, stage 1's `DiffUnits.diffs` (**Tree lines** below). Findings keep
the order of the first input pair of their merge group. There is no verdict, delivery rule,
scope, `public_api` or `dependency`: every finding goes to the caller, which decides it.

- **Ranges** (`with_ranges`). A pair with no `ranges_source` (alignment off, not proven) gets
  one range, both units' whole lines, with `ranges_source = units` (ADR-0035, decision 3).
  A proven pair keeps its proof's runs, an aligned pair stage 6's range.
- **Range checks** (`check_ranges`), per pair, in this order. `ranges_missing`: no matched
  range, which only an aligned pair can have (stage 6 found no positive alignment; N3).
  `outside_changed_lines`: the new unit is `modified` and no matched range's new side
  overlaps its `changed_lines` (F1); the pair is kept when any one range overlaps, with all
  its ranges. When the match unit is from the same diff, a range also passes when its match
  side holds one of that unit's changed lines (any range, for an `added` match unit), so a
  pair of two diff units passes on the changes of either. Stage 1 emits a `modified` unit
  only when it holds a changed line, so a pair with whole-unit ranges always passes; only a
  proven or aligned pair can be dropped. `added` units always pass. Drops are logged as
  `dropped_by_guardrail` events with the finding id the pair would have had and
  `"<check>: <new id> ~ <match id>"` as `detail`.
- **Same target (F9).** A unit's root is its own id for a function and its `parent` for a
  sub-block. Two pairs share a target when their new units' roots are equal and their match
  units' roots are equal: a function and its own sub-blocks matching one target function or
  any of its sub-blocks, or two sub-blocks of one function matching the same target. They
  need not overlap.
- **Widest (F9).** A pair's width is the number of new-unit lines its matched ranges cover
  (merged, so overlaps count once). The widest pair of a group becomes the finding, with its
  own units, ranges, scores, proof, company and `existing` candidates; the others are left
  out and not logged. A proven pair comes before every unproven one, whatever their widths
  (ADR-0035, decision 3). Ties go to a function over a sub-block, then the longer new unit,
  then the higher embedding cosine (a pair with none after one that has it), then the
  smaller new and match ids.
- **`embedding_model`**: `Config.embedding_model` when the finding has a cosine, `null` for
  a proven pair with a hash-only unit (no cosine). With the run's `config_version`, which
  pins the embedding instruction, it says where the cosine came from (ADR-0035, decision 2).
- **`existing`** (`existing_of`; the abstractions design, 2.2's point 2; report-only): the
  first of the pair's `Existing` candidates that both sides may import, with `importable`
  set. For the candidate's module `m` (`module_map.module_of`, so `dir:` under the fallback,
  as the sides' modules are spelled; not `Member.module`'s plain form) and each side's
  module `s`, `ModuleMap.importable(m, sides)`: `allowed` when `module_map.dependency(s, m)` is `allowed` from both sides (it
  is when `m` is `s`); a candidate either side is `forbidden` to depend on is dropped, so an
  importable runner-up is not lost behind it; otherwise `unknown`. Under the fallback map
  every cross-module dependency is `unknown`, so only a candidate in the pair's own module
  is `allowed`. `null` when no candidate is left or none was searched for. `pipeline.py`
  passes the map; with `module_map` `fallback` it is `ModuleMap.fallback(Config.source_roots)`.
- **Tree lines** (`_in_head`). Every line number in a finding is the checked tree's. An
  indexed unit has the base commit's lines, so stage 8 moves them through stage 1's
  `DiffUnits.diffs` (`ToHead`, `FileDiff.head_lines`), and a renamed file's path to its new
  one: the match when it is indexed, with the match side of the ranges and of the company's
  `run`, the company's members not `in_diff`, and `existing`. The move is a shift, exact,
  because search never returns an excluded id, and stage 1 excludes every base unit a hunk
  removes lines from or inserts into and every unit of a deleted or renamed file. The ids,
  the range checks, the merging and `match_base` use the lines from before the move.
- **Finding ids** are `f-` and 16 hex digits of a SHA-256 over each unit's file, symbol,
  level and fingerprint (new unit first), not its lines: the same pair of locations with
  the same code gets the same id on every run, through edits elsewhere in the file, and a
  new id when either unit's code changes. A second finding with the same id in one run gets
  `-2`, `-3`, and so on, in output order. A unit without a fingerprint raises `StageError`.
- **Outcome events (F12).** One per finding, `delivered` (every finding goes to the
  caller), with `new_module` and `match_module`, each unit's module in the map. Events of
  pairs that never became findings leave them `null`. Older stores also hold `escalated`
  and `logged` events with `scope_fallback` and `dependency`, written while the delivery
  rule ran; `OutcomeEvent` no longer has those fields.

### The sweep's `group(units, vectors, config) -> (groups, scope)`

A filter of the sweep, not of the check ([ADR-0037](../decisions/0037-a-report-only-sweep-lists-copy-groups-for-a-reader-to-decide.md);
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
  one function (a member of the centre's function has no pair). In a near-copy group the
  centre is also not paired with a member of its own copy group, or (blocks) with a block
  whose function shares the centre's function copy group: the copy group covers those. `new` is the unexported
  unit (a block takes its function's `exported`), else the later id: the same every run. A pair's `embedding_cosine` is the two members' cosine;
  `best_cosine` is the highest cosine between two members of different functions.
- An in-scope unit with no vector, no fingerprint or no node count raises `StageError`.

### The sweep's `deliberate(groups, entries)`

A filter of the sweep ([ADR-0037](../decisions/0037-a-report-only-sweep-lists-copy-groups-for-a-reader-to-decide.md),
decision 5; spec A6). It takes `group`'s `CandidateGroup`s and the `DeliberateCopy` entries
of the target's [sweep file](#the-sweep-file), and returns the groups left, in queue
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

### The sweep's `emit_groups(groups, store, config) -> tuple[CandidateGroup, ...]`

The sweep's last filter ([ADR-0037](../decisions/0037-a-report-only-sweep-lists-copy-groups-for-a-reader-to-decide.md),
decisions 2 and 4). It takes the groups `sweep` queued and returns them all, in the order
given: the queue order, which suppression can leave out of `rank` order. No group is judged,
so none is held back. Each group logs one `OutcomeEvent` with its `group_id` as
`finding_id`, outcome `delivered`, and `detail` `sweep: <layer> <level>, <n> members, centre
<id>`.

## Composition: `pipeline.py` and `cli.py`

`pipeline.py` is the composition root (ADR-0033, decision 5): the only module besides `cli.py` that
builds adapters (`commands.py` calls its functions and imports the two adapter modules it
needs, building none; ADR-0033, decision 5). Its three functions take ports, so tests run them on fakes
(`tests/test_pipeline.py`, `tests/test_sweep_pipeline.py`).

- **`build_index(repo, parser, embedder, index, store, config, rev, *, prune=True, progress=None) -> IndexResult`**
  resolves `rev` to a commit, parses every supported file at it that no
  `Config.exclude_globs` pattern matches (excluded files are never read; `parse_at`, which
  the experiment scripts reuse, and which drops the units `Config.keeps_kind` rejects),
  keeps the units `prepare`
  passes (both levels), embeds those that are not hash-only with `embed_raw` and a `VectorCache`, and fills `index` with them; when
  `prepare` keeps no unit with a vector it raises `NothingToIndexError` (a `StageError`) and builds nothing. Hash-only units
  ([ADR-0036](../decisions/0036-copies-are-proven-by-normalised-hash-and-search-has-no-statement-windows.md)) go in the store with the
  others, runs and all, but not in `index` or the `IndexInfo` counts; the result's `hash_only`
  counts them. Each
  build has a new id: `index.save(build)` writes the vectors under it, then
  `store.publish_build` adds the units and the `IndexInfo` in one step. A build that stops
  part-way leaves the earlier builds as they were, and no check can read it; only the vectors
  it cached are used again
  ([ADR-0040](../decisions/0040-index-builds-the-vector-cache-and-the-embedder-identity.md), decision 5). The build is keyed by its commit and `BuildKey(config.version,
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
  ([ADR-0036](../decisions/0036-copies-are-proven-by-normalised-hash-and-search-has-no-statement-windows.md), decision 1). The result names the commit, counts, the distinct
  pieces read from the vector cache and embedded (`vectors_cached`, `vectors_embedded`), `builds_pruned` (records removed), `prune_error` (null when none) and seconds per step
  (parse, prepare, embed, fit_transform, index, store, prune). Errors propagate: an index build is
  run by hand and does not fail open. No unit passing the filter is a `StageError`. The
  summary (`to_dict`) also names the `build` id, the key's `embedder` and `index_format`,
  and `reused` (false for a build).
- **`reusable_build(repo, store, key, rev) -> IndexInfo | None`** is the build a command
  uses instead of building
  ([ADR-0040](../decisions/0040-index-builds-the-vector-cache-and-the-embedder-identity.md), decision 8): `find_build`'s
  latest build of `rev`'s commit under the `BuildKey`, or `None` when there is none.
  **`embedder_identity(config)`** gives the `identity` `make_embedder(config)` would have
  without loading a model or calling an API (for a local model it imports torch to see the
  device; `hf_embedder.identity_of`, `openai_embedder.identity_of`), so `sweep` and a reused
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
- **`check(repo, parser, embedder, index, store, config, base, head, *, progress=None) -> CheckResult`**
  takes no judge and makes no model call but the embedder's
  ([ADR-0035](../decisions/0035-findings-are-facts-and-the-caller-decides-each-one.md), decision 1). It runs, in order: `load_index` (resolve both revisions; the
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
  1 to 6 and 8 (hash-only units skip stage 3 and are paired by hash in stage 4). Stage 8 gets the map; with `fallback` (the default) it is
  `ModuleMap.fallback(Config.source_roots)` and nothing is read. Stage 6 runs only when `Config.alignment_enabled`. Stage 5 gets the diff units'
  vectors by id and the index. `CheckResult` holds the findings, seconds per stage
  (`latency_s`, plus `setup` when adapters were built first, and `total`) and pair counts
  (`units_touched`, `excluded`, `units_checked`, `pairs_searched`, `pairs_kept`,
  `findings`; runs saved before ADR-0027 also hold `judge_calls` and `pairs_judged`; `units_touched` and `excluded` leave out the
  callbacks' sub-blocks `Config.keeps_kind` drops, as stage 1 does, and so does
  `IndexResult.units_parsed`, since `parse_at` drops them too).
- **Time budget (N2).** The clock starts when `check` is called: in `run_check`, once the
  base build is found or made, so building the adapters, the base build and any wait for
  the lock are outside it, bounded by `--wait`
  ([ADR-0040](../decisions/0040-index-builds-the-vector-cache-and-the-embedder-identity.md), decision 9). A
  store write can wait up to 30 s for another run's (`_BUSY_S`, below) inside the budget. A stage starts only while `Config.time_budget_s` remains. A stage
  already running is not interrupted.
- **Fail open (N6).** `check` never raises: any exception, a `TokiError` or a bug alike,
  and a spent budget (`BudgetExceededError`) end the run with no findings and a
  `FailureEvent` (the step that was running, the error's type, its message as a person
  reads it, and the config version; the message is a `TokiError`'s `reason`, its text
  without the name of the part that raised it, for a file or folder toki cannot use (an
  `OSError`) its path, what the system said and a step, and for any other error
  `model.reason_of`'s "a bug in toki stopped it (…); please report it"; and the error's
  `fix`, below) logged through the store; if logging fails too, the result still carries it.
  `KeyboardInterrupt` is not caught: `cli.py` stops the command (exit 130, below). Outcome events a stage logged before the failure stay
  in the log. A module map that cannot be read does not fail the check. Each derived file
  it could not read logs a `ModuleMapEvent` (`kind` `module_map_partial`, `file` that file,
  `detail` the facts lost and the error), and the map is used without them. A module whose
  public surface fails (any exception: a file that cannot be read or parsed, or a bug) keeps
  `public` `None` and is listed in `unread` under the file being read when it failed, with
  `public surface of <module>: <error>`, so it logs a `module_map_partial` event too. Any exception in
  the `module_map` step logs a `ModuleMapEvent` (`kind` `module_map_fallback`, `file` the
  override's path for an `OverrideError`, `files at <rev>` when the file listing failed, else
  `the module map`, `detail` the error's type and message) and the check goes on with the
  fallback map (ADR-0038, decision 6).

- **`sweep(repo, index, store, config, rev, *, key) -> SweepResult`** reports the copy and
  near-copy groups of one commit's build
  ([ADR-0037](../decisions/0037-a-report-only-sweep-lists-copy-groups-for-a-reader-to-decide.md)).
  It resolves `rev`, loads the latest build of that commit under `key` (the same
  lookup and `StageError` as `load_index`, which says to build it with `toki index --rev`;
  no transform or embedder needed: `run_sweep` passes `build_key(config)`), and reads the
  [sweep file](#the-sweep-file) at the commit. It lists the build's units with
  `VectorIndex.ids` and `Store.get_units`, takes their vectors from the index, counts the
  units in scope per level, and runs [`group`](#the-sweeps-groupunits-vectors-config---groups-scope)
  and [`deliberate`](#the-sweeps-deliberategroups-entries). Then, group by group in queue
  order, stage 5 drops pairs on the suppression list (with their far members; a group left
  with no pair is dropped), and `emit_groups` ends the chain. No judge and no model is
  called, so there is no call budget and no failed call. The review stage's time budget does
  not apply and the sweep does not fail open: a setup error (no build, a malformed sweep
  file, a unit `group` cannot use) raises. `SweepResult` holds the commit, config version,
  embedding model, units in scope and units built per level (`in_scope`, `built`), the
  groups, and one count per deliberate-copies entry. Nothing is written to the suppression
  list.

- **Progress.** Each of these functions and the `run_*` ones below take an optional
  `progress` callback, `pipeline.Progress`: `(step, done, total)`, `total` None when not
  known ([ADR-0033](../decisions/0033-chains-of-filters-with-ports-and-two-composition-roots.md), decision 6). The
  pipeline calls it with `build` (done 0) when `_build_of` starts a new build, `model`
  before it makes the embedder (`run_check`'s setup, and a build that makes its own), `parse`
  after each file `parse_at` parses (of the files to parse), `embed` after each
  `Embedder.embed` call with the texts embedded so far (a build's `VectorCache` calls it per
  chunk of 256 pieces; no total). Stages never see it: the pipeline reports from its own
  loops and from a wrapper around the port it hands them (`_ReportingEmbedder`). `cli.py` passes it
  in, through `commands.check` for `toki check`.

`run_index(repo_root, data_dir, config, rev, *, rebuild=False, wait_s, waiting, progress,
show_bars)`, `run_check(repo_root, data_dir, config, base, head, *, wait_s, waiting,
progress, show_bars)` and `run_sweep(repo_root, data_dir, config, rev, *, wait_s, waiting,
progress, show_bars)` build the real adapters
through module-level factories (`make_repo`, `make_parser`, `make_embedder`, `make_index`,
`make_store`) and call the three functions above (`run_sweep` takes its key
from `build_key(config)` and makes a parser and embedder only to build, and raises when an
adapter cannot be built). Each finds the build of its commit (`check`'s base) under the
config's key, or makes it first, through **`using_build(data_dir, store, commit, key, make,
*, wait_s, waiting, rebuild=False)`**
([ADR-0040](../decisions/0040-index-builds-the-vector-cache-and-the-embedder-identity.md), decisions 8 to 11):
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
config exit without loading torch, faiss or tree-sitter. The data directory holds
`index/<build>/` (the FAISS files of each build), `index/.lock`, `store.sqlite`, `lock`
and `locks/` (the key locks). The FAISS adapter's own `index/.lock` stays beside the
directory's: `build_index` is also called by `experiments/` and tests that take no
directory lock, and the adapter's lock keeps its `prune` from removing a build being
written by one of them.
`run_check` and `run_sweep` build no judge (ADR-0035, decision 1); a failure in `run_check` while building adapters fails open as
step `setup`. Tests swap
the factories with `monkeypatch` (`tests/test_cli.py`); no production flag selects fakes.
Without `rebuild`, `run_index` returns the build it finds under
`embedder_identity(config)` as reused, before it makes the parser, embedder or index, so a
reuse loads no model and writes or prunes nothing.

`cli.py` is the command line: `toki check`, `toki status`, `toki setup`, `toki history`, `toki answer`, `toki index`,
`toki sweep` and `toki instructions`
([ADR-0039](../decisions/0039-the-command-line-and-the-files-it-reads-and-writes-in-a-repository.md), decisions 1, 3 and 5). The
global options `-C PATH` (the repository, default the one the current directory is in),
`--home DIR`, `--config CONFIG`, `--main BRANCH`, `--wait SECONDS` and `--json` are defined
once (`cli._global_options`) and go before the command or after it; a command's `--help`
shows the ones it uses, and one given after the command overrides one before it. One the
command does not use is refused as a bad command line (exit 2) on either side of it
(`cli._parse`; `toki --wait 5 status`, `toki --json instructions`), never taken and
ignored, with that command's usage and `toki <command>: error: unrecognized arguments: …`. A relative path given to `--config`, `--home` or `--out` is read from the current
directory, not from `-C`'s, as each one's help says for `-C`. It builds
the one config (`cli._config_of`) from `--config` (a shipped config's name or a TOML file, see the
[configuration reference](./configuration.md#the-toml-file)), else the repository's own
`.toki/config.toml` ([its rules](./configuration.md#the-repositorys-own-config)), else the
shipped `v6`, or `v6-cpu` where toki is installed with the CPU-only torch (`cli.default_config`; ADR-0048), runs the command and prints what it gives. No command takes a data
directory or the repository as an argument: `index`, `check` and `sweep` use the
repository's `data/` under the home (`home.repo_home_for`, below).

**Output** ([ADR-0039](../decisions/0039-the-command-line-and-the-files-it-reads-and-writes-in-a-repository.md), decision 4).
Every command but `instructions` prints text on stdout, its outcome in the first line,
whether or not stdout is a terminal; `cli.py` builds it from the result objects
(`_check_text` from `commands.CheckOutcome`, `_status_text` from `commands.Status`, `_setup_text` from `commands.SetupOutcome`, `_history_text` from `commands.History`,
`_answer_text` from `commands.AnswerOutcome`, `_index_text` from the `IndexResult`, `_sweep_text` from the `SweepResult`).
`check`'s text starts `toki check: 2 findings` (or `none`), then `  compared with <base, 12
characters>, where your branch left <main branch>, under config <version>` (the run's base
commit, the main branch it is on as a person names it, `main` or `origin/main`, and the
config version, once; ADR-0035, decision 2; without the branch for `--commits`), then each
finding: its id and how it was found (`cosine 0.912
(<model>)`, or `proof`, with its cosine when it has one), its `new:` and `match:` units as
`file:start-end symbol`, each followed by `(base 43-60)` (`(base <old path>:43-60)` in a
renamed file, `(base 43-60 <symbol>)` when the base unit there is another) when its place in
the base commit differs, or `(all lines new)` when it has
none there, a `lines:` line per matched range that is not both units' whole
lines (a proof's runs, or alignment's range), a `proof:` line for a proven pair and a
`company:` line (below); then any warnings, the run folder and, when it showed a finding,
the decision rules (below).
`sweep`'s text starts `toki sweep: 3 groups of copies to look at in <commit>` (or `no group
of copies to look at`), then `  under config <version>, cosines from <model>`, then each
group with its id, size, layer (`copies` or `near copies`) and best cosine and its members,
and, with `--out`,
`Report written to …`. With
`--json` it prints one JSON document instead, its outcome in `status`: `check` the
`CheckOutcome` (`status` `ok`, `not_checked` or `failed_open`; `base`, `main` (the main
branch's name, `null` for `--commits` or a check that failed before it found the branch),
`head`,
`config_version` (`null` when the config could not be built), the findings shown (every one
in the findings document), `failure` as `stage` and `message`, `error`, the same message
(`null` when the check did not fail), so that every command's failure document has `status`
and `error` (ADR-0039, decision 5, amended), `rebuild`, the command that rebuilds a damaged
base index, `warnings`, `run_dir` and the files `saved` there; the run's `findings.json`
keeps the whole findings document); `status` the `Status` (`status` `ok` or `problems`,
`repository`, `items` by name, each `found` and `problem`); `history` its counts (`status` `ok`); `answer` the
`AnswerOutcome` (`status` `ok`, `finding_id`, `run_dir`, `answers_file`, `who`, `llm` or
`user`, and that side's whole `answer` as it now stands); `index` the
`IndexResult` summary with `status` `ok`, or `{"status": "nothing_to_index", "rev", "reason"}`;
`sweep` the sweep report, which leads with `status` (`SweepResult.status`: `ok` or
`nothing_to_index`; `failed`, with the reason in `error`, when `--out` cannot be written). Each result object holds its own
`status`; `cli.py` works none out. A command that fails after a valid command line
(exit 1), a bad config, a refused home, no repository or a bad `answer` command line (exit
2), or that
Ctrl-C stops (exit 130), prints its message on stderr and, with `--json`, `{"status":
"failed" | "bad_config" | "bad_home" | "bad_command_line" | "stopped", "error": <the
message>}` on stdout. On a terminal the outcome line is coloured (green for nothing to look at, yellow for
findings or groups to look at, red for a check that failed open), unless `NO_COLOR` is set
to anything but empty; never with `--json`. Diagnostics stay on stderr, but for the
warnings of `check` and `history`, which are lines of their text on stdout (`toki check:
warning: …`), so that a session reading stdout sees them beside the findings; `index` and
`sweep` warn on stderr ([backlog](../backlog.md#toki-check-and-toki-history-print-warnings-in-their-own-text)).

**Progress** (decisions 5 and 6). `index`, `check` and `sweep` hand the pipeline a
`cli._Progress` as its `progress` callback. When stderr is a terminal and `--json` is not
given, it redraws one line on stderr, `toki check: reading files 120 of 450` (loading the
embedding model, reading files, `embedding code: 40 functions and blocks done`),
at most ten times a second within a step, and clears it when the command ends. Otherwise it
prints nothing for the steps. Either way, a new build prints one plain line on stderr,
`toki check: making an index of the main branch, which can take a few minutes` (of the
`--commits` base for `check --commits`, of `--rev` for `index` and `sweep`, a full hash cut
to 12 characters), since
a first build takes minutes and a coding session's command may time out. The Hugging Face
download and loading bars follow the progress line: `cli.py` passes `show_bars` (true only
when the line is live) down the same way, through `commands.check` and the `run_*`
functions to `make_embedder` and `HuggingFaceEmbedder`, so they stay off with `--json` and
off a terminal.

**Hosted services, reported** (ADR-0034, decision 4). When the config names a hosted
service, toki says so: `toki status` shows it, and every run that sends code names it before
sending. `commands.hosted_service(config)` gives `pipeline.HostedService` (`url`, `host`,
`key_env`), or None for a local model or an address the embedder refuses, whose own error
says why. `commands.sending_to(config)` gives what
`check`, `index` and `sweep` print on stderr before they start ("toki check: sending code to
openrouter.ai (https://openrouter.ai/api/v1/embeddings, the key in OPENROUTER_API_KEY), to
embed it"; "no key" for a service with no key variable); None for a local model.

`index --rev` and `sweep --rev` default to `HEAD`. `check`, `index` and `sweep` wait up to
`--wait` seconds (default 2400, `home.DEFAULT_WAIT_S`) for the lock, and say on stderr when
they wait ("toki check: waiting for another run on this index", as it waits). `toki check`
and `toki sweep` build the index of their commit first when it has none, and `toki index`
reuses the commit's published build unless `--rebuild` is given (ADR-0040, decision 8): run
it with `--rebuild` on a damaged build, which a plain `index` would reuse. When the commit
has no unit past the F4 filter (`NothingToIndexError`) `index` says so (`toki index: nothing
to index: …`, or its JSON above) and exits 0: an outcome, not a failure. `sweep --out FILE`
writes the report to FILE and prints the text, or the report with `--json`, all the same.
FILE is written as a file of the person's own (`files.write_report`): the mode of the file
it replaces, else the one the umask gives a new file, not the user-only mode of the home's
files. When FILE cannot be written, it says why on stderr, still prints the report, its text under
that line or its document with `status` `failed` and the reason in `error`, and exits 1. On stderr
`sweep` warns of a level with no unit in scope although the build holds units of it (naming
`source_roots` and `.toki/config.toml`) and that old indexes were not deleted after it made
the commit's build (`prune_error`, as `index` says it); a commit with nothing to index its
report's first line says, not stderr.

**Messages** (ADR-0039, decision 1). Every message a person can see says what happened, what
it means and the next step, in plain words: no stage name, requirement or decision number,
or Python error class. `tests/test_messages.py` raises each failure a person can meet and
holds it to that. A check that failed prints `toki check: failed while <what it was doing>,
so your work was not checked` (`cli._DOING` words the step `failure.stage` names), the
reason on the next line, any rebuild command, and that the check only reports, so the work
goes on. A failure becomes text one way in every command. The place that raises says what
happened and the step to take, in its `TokiError`'s `reason` (`StepError`, `adapters/home.py`'s
error for a step of an everyday command, is one too); `model.reason_of` words any error,
an `OSError` as its path, what the system said (no `[Errno N]`) and a step by its kind (no
space left, no permission, no such file, a file where a folder goes), and only what is
left as a bug in toki. A stage or adapter names no command-line option: an error whose
step needs one names its kind in `TokiError.fix` (`model.WAIT`: the lock held too long),
and `commands.said` adds the step's words for a command that takes the option (`or wait
longer with --wait SECONDS` in `check`, `index` and `sweep`; `answer` takes no `--wait`, so
its lock message ends with "run again once it ends"); `FailureEvent.fix` carries it out of
a check. `cli._run` catches, once for every command, a `TokiError` or an `OSError` and
prints `toki <command>: <reason>` on stderr (exit 1; exit 2 for a refused home or no
repository, below), and `cli.main` catches Ctrl-C and
prints `toki <command>: stopped` (exit 130), each with `--json` as a document too, so no
command prints a traceback. Errors from the adapters carry their fix: git outside a
repository (`-C PATH`), a name that is no commit, no merge base (`--main` or `--commits`),
the lock held too long (`--wait`, as above), a store of another schema (the `rm -f` that
deletes it, quoted), a store SQLite cannot use (the file, SQLite's words and a step by its
result code: another program holds it, no space, no permission, damaged), an index that
cannot be saved or loaded (its folder, the system's words and the step, `os_words` and
`os_step`),
git that exits non-zero (`git_repo.failed_git`: what toki was doing, git's words, and to
check that `git status` works), a `.toki/sweep.toml` git cannot read (git's reason, without
the part's name) or that is invalid (each check ends with what the file should hold), and
a model that cannot load (the network and disk space). An index found damaged names its
fix by kind (`model.REBUILD`), and `commands.said` adds `rebuild it with` the quoted
`toki index … --rebuild` command for `index` and `sweep` (`cli._rebuild_of`, from their
`-C`, `--rev`, `--config` and `--home`; each command passes `said` the steps it can offer,
`cli._steps`); `check` prints it on its own line, above.
A pair set aside as answered whose vectors are of another width (another embedding model
under the same config version) is not damage: its message says to run under that model or
give the config a version of its own. The embedding model's failures follow the same rule: one
that runs out of memory says to run one check, index or sweep at a time, and any other
failure of the model asks for a bug report (`hf_embedder.model_failed`); a hosted service
that cannot be reached names its host, says why in words and points at the connection and
`embedding_url`; an HTTP refusal names the key variable for 401 and 403 and a step for each
other status; an answer that is not embeddings, or the wrong number of them, says what
`embedding_url` and `embedding_model` should name. A library's own text goes in as its
first line, with no `[Errno N]` (`model.words_of`); a model or tokenizer that cannot load
gives only that line's first sentence (`model.first_sentence`), as transformers puts its
advice to its own callers after it. A commit with one function or block to
index says it needs two (stage 3's transform is fitted on two or more vectors). A config
that cannot be built names the key and what to set: a value of the wrong kind in a config
file's words (`expected a whole number, got the text "10"`, `model.config._takes` and
`_given`), a value out of range with its value and its range, and each refusal the key that
turns it off; every command that reads a config adds `commands.FIX_CONFIG` ("fix it, or name
another with --config"), and `setup`, whose `--config` takes only a shipped config's name,
says to name one of them or leave it out. Only a `--config` value suggests a file's path
(`files.read_config`); `extends` and `setup --config` take a name alone. The judge's keys
are "no longer used": a file's are to be deleted, a shipped config's need nothing done
(`commands.ignored_keys_warning`). `pipeline` and `cli.py` say what a commit with nothing
to index lacks in one wording, `pipeline.NO_CODE_TO_INDEX`; `home.py` and `git_repo.py` run
git through one function, `git_repo.run_git`, which says that git cannot be run in one wording
(`git_repo.git_missing`) and raises each one's own error (`StepError`, `AdapterError`).
Its caller picks `--out`: a report from a non-public repository never goes inside this
working tree (ADR-0034, decision 8). `toki` with no command prints a start guide
(`cli.START_GUIDE`: the everyday commands, that the first check makes an index, and that
`check` and `sweep` send code only to the embedding model) on stdout and exits 0; with
`--json`, `{"status": "ok", "guide": <the guide>}`. It takes no other global option: `toki
-C x` is refused as a command line argparse refuses (exit 2), as an option a command does
not use is. A command line argparse refuses prints
its usage and error on stderr and exits 2; with `--json` anywhere on it, also
`{"status": "bad_command_line", "error": <the error>}` on stdout (`cli._Parser`). Each
command's `--help` ends with examples, then the exit codes, and cites no ADR or requirement
number. How to run them is in the [README](../../README.md#usage). Exit codes, the same for
every command: 0 when it did its job (nothing to index included); 1 when it failed (a
failed `index` or a `sweep` that cannot start or
write its report; a file or folder it cannot use); 2 for a bad command line (an unknown
command or an option the command does not use among them, `toki review` too: the hidden
command that said what replaced it is removed,
[ADR-0039](../decisions/0039-the-command-line-and-the-files-it-reads-and-writes-in-a-repository.md),
decision 1), a bad config file, a refused home (`toki
<command>: bad home: …`, for `check` too, as ADR-0043, decision 1, counts it a bad command
line), or no repository: a `-C` that names no directory, or a place in no git working tree
(`home.NoRepositoryError`, `toki <command>: there is no folder …` or `… is not in a git
repository: …`, each ending with `-C PATH`; `bad_command_line` with `--json`; ADR-0039,
decision 5, amended). `check` exits 0 for anything else after a valid command line,
a check that failed open, a bad config and no repository included (ADR-0039, decision 5). Ctrl-C stops any
command, `check` included, with exit 130 (ADR-0039, decision 5, amended). `status` reports a
bad config or a refused home with everything else, then exits 2; every other problem it
finds is its job done, exit 0.

`toki check` is the everyday command
([ADR-0039](../decisions/0039-the-command-line-and-the-files-it-reads-and-writes-in-a-repository.md), decision 1; [ADR-0033](../decisions/0033-chains-of-filters-with-ports-and-two-composition-roots.md), decision 5). `cli.py`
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
`master`; ADR-0039, decisions 3 and 7). Of a name, the local
branch is taken, or `origin`'s when there is no local one or when its merge base with HEAD
comes after the local one's (a local branch left behind, `home._nearer`). With `--commits
A..B` it checks commit B against commit A (`home.commit_of`), takes no snapshot and records
no branch; `--main` beside it is a bad command line (exit 2), since A is the base. `run_check` finds or
builds the base's index in the repository's `data/` under the lock, as above.
`adapters/home.py` holds every git call, the snapshot commit, the lock, and the reads
and writes of the home directory and its run folders, with no port (ADR-0033, decision 3).
The home is `--home`, else `TOKI_HOME`, else `$XDG_DATA_HOME/toki` (an absolute one), else
`~/.local/share/toki` (`home.default_home`, read when a run needs it, never at import);
`home.home_for` refuses one inside the checkout toki runs
from (an editable install's tree; an installed copy has none) with `home.HomeError`, which
every command, `check` included, reports as a bad command line (exit 2), and allows one inside any other working tree, the repository checked included ([ADR-0043](../decisions/0043-a-home-may-be-inside-the-repository-checked-and-git-ignores-it.md)). `home.repo_home` writes a `.gitignore` of `*` (`home.SELF_IGNORE`) into each repository's folder under the home, if none is there, so git ignores the folder whole and the snapshot never holds it. Under it each repository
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
building ([ADR-0040](../decisions/0040-index-builds-the-vector-cache-and-the-embedder-identity.md), decision
10). The pipeline takes these locks in the data directory (`using_build`, above);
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
when it showed a finding, with the decision rules (`files.decision_rules_text()`, the text
`toki instructions --decide` prints, below;
[ADR-0042](../decisions/0042-the-decision-rules-come-from-the-tool-and-the-section-says-when-to-check.md),
decision 3); a check that failed, was not checked or found nothing prints none, and `--json`
never carries them. Things it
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
open at any step on an error that says the index is damaged or incomplete
(`TokiError.fix` is `model.REBUILD`: a reused build's file gone or unreadable, its two files
of a level that disagree, no transform for it, an id the store does not hold, no vector for
a unit, a build an older toki made), the `toki index --rebuild` command that rebuilds the
base (`commands.rebuild_command`), with the check's `-C`, `--config` (when one was given)
and `--home`. A check that ran out of time names the step that used it, and its message
ends with where to raise `time_budget_s` (`model.MORE_TIME`; `commands.more_time`): the
config file it ran under, else, for a shipped config `--config` named, a file that extends
it, else `toki setup` and the repository's `.toki/config.toml`.

`toki history` checks nothing and saves nothing (ADR-0039, decision 1). `cli.py` takes the
global `-C PATH`, `--home` and `--config`, builds the one `Config` (a bad config is exit 2, as
for the other commands) and prints the `History` `commands.history(repo, config, home)` returns; a
repository it cannot find is said on stderr (`… is not in a git repository: …`) with exit 2, as a refused home is; that is only when git says so (`not a git repository`, or `must be run in a work tree` inside `.git` or a bare repository; git is run in the C locale so its words are untranslated), and git refusing a repository another way (one another user owns, say) is exit 1 with git's words. It counts the
runs saved under the config's group: its version and the id of its overrides
(`model.overrides_id` over `run.json`'s `config_version` and `config_overrides`: each key
with its JSON value, sorted by key, which a person can write in a config file;
`commands._group_of_run` and `_group_of_config`; ADR-0039, decision 6). A run saved before
runs recorded overrides has none. The heading names the group and the runs directory,
`config v2, saved runs in …`, or `config v2 with source_roots = ["src"], saved runs in …`; to
count another group, `--config` names a config with those overrides (`--config v2` counts
the runs with none). It prints the runs by status (`failed` for a check that failed open), the
branches (`sessions` and `planted_sessions` in `--json`: a branch, or the head commit when
detached, with a run that finished `ok` and checked a function, less those that showed only
findings planted as tests), the
findings shown (each once, with the user's latest answers from `answers.json`; planted ones
left out), how many a person answered and found a real copy (`read` and `right` in `--json`,
the keys from before 0.10.0), and how many led to an approved change
(only when marked a copy too). `--json` alone also lists each finding no person answered
(`not_yet_read`) with the run that last showed it: no one need answer
([ADR-0044](../decisions/0044-the-driving-model-decides-and-acts-on-findings-without-asking.md), decision 4), so the text does not ask. A finding marked as
leading to a change but not as a real copy gets a warning naming the `toki answer … copy
--changed` that fixes it. Runs of other groups are named in one line with their number, and how to count one; runs
that failed open at `config` (`History.no_config`; `no readable config` among
`other_configs` in JSON) get a line of their own,
as no `--config` counts them. Runs it cannot read, a `run.json` or an `ok` run's
`findings.json` missing or not as `check` writes them (left by an older toki, or damaged),
are skipped and counted in one line naming the first and why (D6), ending with the step (fix
each by hand, or delete its folder); an `answers.json` it cannot read leaves that run's
findings unanswered, with a warning that says why and to fix it by hand. The report holds no code
and no finding's text, so its counts may be quoted where the runs may not (ADR-0034, decision 9).

`toki answer FINDING …` checks nothing and saves no run (ADR-0039, decision 1; the shape is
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
(`cli._answer_fields`): the person's, `toki answer FINDING copy|not-copy [--changed |
--no-change] [--decision reuse|extract|keep] [--note TEXT] [--planted]`, sets `user`'s
`right` (true for `copy`), `led_to_change`, `decision`, `note` and `planted`; the agent's, `toki answer FINDING
--agent --decision reuse|extract|keep --evidence TEXT`, sets `llm`'s `decision` and
`evidence`. The person's form needs `copy` or `not-copy` (`right` and `wrong`, the words before
0.10.0, are still taken: read after a list of the agent's decisions, "right" was taken to mean
"the agent is right"; `toki history` counts a change only for a finding marked a copy); any other field not given keeps what it holds. A command line that mixes the forms, or
lacks `copy` or `not-copy` (the person's) or `--decision` and `--evidence` (the agent's), is a
bad command line (exit 2, `bad_command_line`); a run or finding it cannot find, or a start
that more than one finding's id shares (each named), fails with exit 1. It prints the side
it wrote, field by field, each field it changed with what it held before (`replaced` in
`--json`), and the file it saved; for the person's answer, also how `toki history` counts it:
under the config of the run that holds it (`counted_under` in `--json`, null when that run's
config is not known), or not at all for a copy planted as a test.

`toki status` changes nothing and makes no network or model call (ADR-0039, decision 1;
ADR-0034, decision 2). It takes the global `-C PATH`, `--home`, `--config`, `--main` and `--json`, and
prints the `Status` `commands.status(request, config)` returns: one item per thing a check
or sweep would meet, each with what it found and any problem, ending with the fix, in this
order. `repository`: its top, branch and HEAD (no commit yet is a problem). `main_branch`:
the branch detected or named, and the merge base a check compares the work with (none found
names `--main`). `config`: the version and where it came from (`--config`'s file, the
repository's `.toki/config.toml` with the keys it sets, or shipped with toki), or a config
that cannot be read, with its error. `home`: the repository's directory under the home, or a
refused home, or a problem when it, or the nearest of its parents that exists, cannot be
written (`home.unwritable`); nothing is made. `index`: the builds in `data/store.sqlite`, read through
`pipeline.stored_builds` (the store opened read-only, `SqliteStore(path, read_only=True)`),
and whether one is built of that merge base under the config's build key
(`pipeline.build_key`, which imports torch to see the device but loads no model); a store of
another schema is a problem that quotes the store's refusal with its `rm` command (ADR-0040,
decision 12). There is no judge item: toki has no judge, and no command sends code to
Anthropic (ADR-0034, decision 2). `embedding_model`: whether the pinned weights are in the
Hugging Face cache (`pipeline.embedder_readiness`, `hf_embedder.weights_cached`, a look at
files), or for a hosted API its token limit and where it came from
(`pipeline.embedder_limit`), or what stops it: a missing key, or a model of unknown context
with no `embedding_max_tokens`. `embedding_service`, for a hosted model only: its host, address and key variable
(`commands.hosted_service`, "openrouter.ai (https://openrouter.ai/api/v1/embeddings, the key
in OPENROUTER_API_KEY)"), never a problem (ADR-0034, decision 4). `source_roots`: how many of HEAD's files are under the
config's source folders, and how many of those a parser reads and `exclude_globs` keeps
(`pipeline.source_files`, through a parser that tells a suffix without loading a grammar);
none under them, or none of them parseable, is the check's warning with its fix. A bad config leaves
out the model, build-key and source-folder items; a refused home the index. A
repository it cannot find is exit 2, a bad command line.

`toki setup` is the one command that writes in the repository it works on, and it writes
config and instructions only, never data, and never commits
([ADR-0045](../decisions/0045-setup-may-write-a-second-skill-for-the-rest-of-toki.md),
decisions 4 and 5). It takes
the global `-C PATH`, `--home`, `--main` and `--json`, `--config` naming the shipped config
the file extends (default `v6`, or `v6-cpu` with the CPU-only torch; a file's path is a bad command line, exit 2), `--yes`, `--instructions CLAUDE.md|AGENTS.md`, and `--no-skill`. `commands.setup_plan` finds the main branch (as
`status` does; none found is reported with its `--main` fix; a `--main` that names no branch,
in a repository git says has a commit and no `.toki/config.toml`, is a bad command line,
exit 2 (`commands.NoBranchError`), refused by `commands.check_main` before any question, as it would be saved in the new
config; git failing otherwise stops setup with git's words, exit 1) and the source folders: each of
`commands.SOURCE_FOLDERS` (`src`, `lib`, `app`, `apps`, `packages`, `source`) that is a
top-level folder holding a file at HEAD that toki parses and the shipped config's
`exclude_globs` keep (`pipeline.source_files`, the files `toki status` counts). It plans up to four files (`commands.SetupFile`, its action a key of
`commands.SETUP_ACTIONS`): `.toki/config.toml`, `extends` and `source_roots` only
(`files.repository_config_text`, checked by the rules of any repository config before it is
offered; where the shipped config names a local model, the file also holds, as comments,
the keys that would name a hosted service in its place, their values empty, for a person
to fill in, as a toki installed without a local model's packages needs:
[ADR-0047](../decisions/0047-an-install-carries-only-what-its-machine-needs-chosen-by-an-install-script.md)), or `kept` when the repository has one; and the toki section of `CLAUDE.md` or
`AGENTS.md` (`files.with_instructions`): the text `toki instructions` prints, in place of
the section that starts with its heading (`## Duplicate check (toki)`, the same in every
version) and runs to the next heading of level 1 or 2 outside a fenced block, else added at
the end, after a blank line; `unchanged` when the file already holds it, so a second run
writes nothing. Every other character of the file stays, line ends included, and the
section takes the line end of the file's first line; files are written with no newline
translation. The file is `--instructions`, else the one of the two the repository has, else,
with both, the one that holds a toki section (`commands.instruction_file`); when that leaves
both or neither it is asked on a terminal (`[1 CLAUDE.md, 2 AGENTS.md, N neither]`; a blank
answer or the end of input names neither), else `CLAUDE.md`. Picking the file is not the
yes to write it
([ADR-0045](../decisions/0045-setup-may-write-a-second-skill-for-the-rest-of-toki.md),
decision 4). When that
file is `CLAUDE.md` and `--no-skill` is not given, the last two are the skills
(`files.SKILL_FILES`), `.claude/skills/toki-check/SKILL.md`, the text of `src/toki/skill.md`,
and `.claude/skills/toki/SKILL.md`, the text of `src/toki/toki_skill.md`
(`files.skill_text(name)`). Each is a file toki owns whole, so `create` when there is none, `current`
when it equals the shipped text, and `rewrite` (replaced whole) for any other text, even
text that is not UTF-8; like the other files, it is written through a symbolic link. `toki-check`
says when it applies, and points at the check and the rules it prints; `toki` names the
command for each other request and holds the steps of a sweep, with `toki instructions
--decide` for how to decide its groups. Neither holds a decision rule. With `AGENTS.md`
neither is offered. `cli.py` asks
before each file (its text and the question on stderr) when stdin and stderr are terminals
and neither `--yes` nor `--json` is given, in a question that says what writing does
(`SetupAction.question`: `Create …?`, `Add the toki section to …?`, `Replace the toki section
of …?`, `Replace …?`), and a replacement's lead says that the edits made to what it replaces
go; `y` or `yes` is a yes, `n`, `no`, a blank answer or the end of input a no, and any other
answer, to either kind of question, is said to be one it does not take, with the answers it
takes, and asked again. With `--yes` it writes every file; otherwise it writes none and
prints each file's text (`status` `not_written`). Files are written whole, through a
temporary file, keeping the mode of the one replaced (`files.write_repository_file`). An
instruction file that is not UTF-8 text is reported with the byte where it stops being
UTF-8 and the step to save it as UTF-8 text, and nothing is written. Under the main branch
and the source folders, the summary has a line for each file, one for each file not offered
and why (`SetupPlan.left_out`: no section when no file was named; each skill with
`AGENTS.md`, with `--no-skill`, or with no section), one for each of `--main` and `--config`
given while `.toki/config.toml` is kept, which takes neither (`SetupPlan.not_applied`; the
main branch shown is then the saved or found one), and, after a write, the next step:
commit the files, then `toki check` (`SetupOutcome.next`). In JSON these are `left_out`,
`not_applied` and `next`; with `--json`, which asks no one, `next` says so and how to write
the files. It then runs `commands.status` under the config now on disk and prints
its report under the plan (in JSON, `checks`). It exits as `status` does (2 for a bad config,
a refused home or no repository; a refused home and no repository are found before any
write, so nothing is written), and 1
when a file cannot be read or written, naming what it wrote before.

What `check` does, prints and saves is in the
[guide](../guides/checking-a-diff.md#check-your-work-in-one-command).

`toki instructions` runs nothing: `cli.py` prints one of two texts the package ships and exits
0
([ADR-0042](../decisions/0042-the-decision-rules-come-from-the-tool-and-the-section-says-when-to-check.md),
decision 3; ADR-0045, decision 1; ADR-0044, decisions 1 to 5). Plain, it prints the section,
`src/toki/instructions.md` (`files.instructions_text()`): what a repository puts in its
`CLAUDE.md` or `AGENTS.md` so that its coding sessions run `toki check`, at most 25 lines. It
says when to run the check, how long it takes, its exit codes, the outcome lines that mean it
did not check, that the check only reports, to follow the rules printed after the findings
(and to get them with `toki instructions --decide` when a check prints findings and none, or
to say that the installed toki is older than the section), that what to do about each finding,
a code change included, is the session's decision, and to report what it changed, what it
would change and how many it kept. With `--decide` it prints the decision rules,
`src/toki/deciding.md` (`files.decision_rules_text()`), the text `toki check` prints after its
findings: what each line of a finding states (the `compared with` line, `proof` or `cosine
<score> (<model>)`, `new:`, `match:` and their `base` lines, `lines:`, `proof:` and
`company:`), how to decide each finding (keep by default; reuse, extract, a shared part or a
family's abstraction only under ADR-0044's two conditions, with evidence; the `git log -L`
history question), that the session acts on its decisions without asking, how to record them,
and an answer the user volunteers, with `toki answer`, and what the report holds. Neither text
names a judge or says anything about code sent to a language model, since no command sends any
([ADR-0034](../decisions/0034-code-goes-only-where-the-person-running-it-names.md), decision
2), and both name the installed command and no path. `tests/test_messages.py` holds the four
texts (the skills too) to what the tool does: each option they name is one its command takes,
their answer words are the ones `toki answer` takes, and the lines they name are lines `toki
check` prints. How to add the section is in the
[guide](../guides/checking-a-diff.md#add-the-check-to-a-repository).

## Adapters

| Adapter | Port | Notes |
|---|---|---|
| `git_repo.GitRepo(root, rename_threshold=50)` | `Repo` | Runs the `git` command line read-only. `diff` lists files with `git diff --name-status -z -M<threshold>%`, then reads each file's zero-context hunks (`-U0`); it passes options that keep output parseable whatever the user's git config, and
`--literal-pathspecs`, so a path such as `routes/[id].ts` is not read as a glob. It runs git through `git_repo.run_git`, in `git_repo.clean_environ()`, the environment less the variables that tie git to one repository (`git rev-parse --local-env-vars`: `GIT_DIR`, `GIT_INDEX_FILE` and the rest, which a git hook exports) but for the two that carry `-c` overrides, so a check run from a hook reads its own repository; this drops the object-store variables too (`GIT_OBJECT_DIRECTORY`, `GIT_ALTERNATE_OBJECT_DIRECTORIES`), by choice: they belong to the hook's repository, which need not be the one checked, so toki run from a receive hook with a quarantine, or with an alternates cache, cannot see objects held only there; `home.py`'s git calls go through `run_git` too. A copy counts as an added file. Failures raise `AdapterError` |
| `ts_parser.TypeScriptParser()` | `Parser` | py-tree-sitter with tree-sitter-typescript; `.ts`, `.mts`, `.cts` with the TypeScript grammar, `.tsx` with the TSX grammar. Served through `multi_parser.MultiParser`. What it emits is below. Built on `tree_sitter_common`, the language-generic half of a tree-sitter parser: `TreeWalk` (the walk through a language's hooks, sub-block symbols, function units then sub-blocks), `tokens` (the token loop over a grammar's `TokenRules`) and `UnitMaker` (code, tokens and statement nodes from byte offsets, character and line offsets, node counts) |
| `py_parser.PythonParser()` | `Parser` | py-tree-sitter with tree-sitter-python; `.py` and `.pyi`. Served through `multi_parser.MultiParser`. What it emits is below. Built on `tree_sitter_common`, as the TypeScript parser is |
| `multi_parser.MultiParser(languages=LANGUAGES)` | `Parser` | What `pipeline.make_parser` gives: one parser over TypeScript and Python. `parse` and `exports` go to the first language in `LANGUAGES` whose suffixes the path ends with; `supports` is that suffix test. Each language's parser is built when a file of it is first parsed, so `supports` alone (`toki status`, `pipeline.source_files`) loads no grammar. `LANGUAGES` restates each parser's suffixes for that reason; a test holds them equal |
| `hf_embedder.HuggingFaceEmbedder(model="microsoft/unixcoder-base", device=None, batch_size=16, show_bars=None)` | `Embedder` | Below. `pipeline.make_embedder` builds it unless `Config.hosted_embedder` |
| `openai_embedder.OpenAICompatibleEmbedder(model, service)` | `Embedder` | Below. Built when `Config.hosted_embedder`: `embedding_url` is set; a `Config` refuses it with alignment on; any target whose config names it (ADR-0034, decision 4; ADR-0046, decision 1) |
| `faiss_index.FaissVectorIndex(directory=None)` | `VectorIndex` | Below |
| `sqlite_store.SqliteStore(path)` | `Store` | Below |
| `module_map.read_module_map(repo, rev, source_roots, files=None)` | none | The module map at `rev`, read through the `Repo` port, each file once; it never runs a file. `files` are the files at `rev` when the caller has listed them (`pipeline.check` lists them once for the map and the public surfaces). Modules derived from the workspace manifests (below), merged with the override file, `.toki/modules.toml` in the target repository (format below); with neither, the fallback map. A derived file that cannot be read loses only its facts, listed in `unread`. Any error in the override (not TOML, an unknown key, `version` other than 1, a name starting `dir:`, no `paths`, a path glob that is absolute or holds `..`, a module declared twice, a `depends_on` naming no module in the merged map, an entry naming no source file) raises `OverrideError` (an `AdapterError`) naming the file; the whole file is refused, never half applied. The `digest` is `model.extend_digest("", ...)` over every file read: a SHA-256 over each path and the SHA-256 of its text (`text_hash`), in path order; `pipeline.with_public_surfaces` extends it the same way with the surface files. The source is `derived`, `override` or `derived+override`, or `fallback` when no module was declared. Called only by `pipeline.check` (ADR-0038, decision 5) |
| `sweep_file.read_deliberate_copies(repo, rev)` | none | The sweep's deliberate copies: `.toki/sweep.toml` at `rev`, read through the `Repo` port (format below), as `DeliberateCopy` entries in file order; none when the file is absent. Any error (not TOML, an unknown key, an entry with fewer than two different `paths`, a path glob that is empty, absolute or holds `..` (`model.is_repo_glob`, as the module map's override), no `reason`) raises `SweepFileError` (an `AdapterError`) naming the file, and the sweep stops (ADR-0037, decisions 5 and 6). The check never reads it |
| `files.load_config(path)`, `files.read_config_file(path)`, `files.read_config(value)`, `files.repository_config(root)`, `files.load_shipped_config(name)`, `files.shipped_config_versions()`, `files.is_config_name(value)`, `files.instructions_text()`, `files.decision_rules_text()`, `files.write_json(path, doc)`, `files.dumps_json(doc)` | none | The command line's own files: the TOML config (via `tomllib`, and `config_from_mapping`, with `resolve_config` for the rules on a shipped config's version and `extends`; any failure is a `ConfigError` naming the file) and the findings document, and the two texts `toki instructions` prints (package data). `read_config` takes a `--config` value: a bare name loads the config of that name shipped in `src/toki/configs/` (read as package data through `importlib.resources`, so it works from a wheel; an unknown name is a `ConfigError` listing `shipped_config_versions()`), anything else is a path for `read_config_file`; `is_config_name` tells the two apart. Both give a `LoadedConfig`: the `Config`, its source, and its overrides. `repository_config` reads the repository's `.toki/config.toml`, or gives None when there is none; `load_config` gives a file's `Config` alone (`experiments/`). `dumps_json` gives the indented JSON with a trailing newline that `write_json` writes (whole: a temporary file, then a rename) and the CLI prints to stdout, so both match. In `adapters/` because file I/O stays there; only `cli.py`, `commands.py` and `adapters/home.py` (and `experiments/`, ADR-0033, decision 5) use it |

The judges (`claude_judge.py`, `claude_cli_judge.py`), the API key lookup (`anthropic_key.py`)
and the blind `claude -p` call left the package with the judge
([ADR-0034](../decisions/0034-code-goes-only-where-the-person-running-it-names.md), decisions 2 and 6):
the call is now `experiments/claude_cli.py`, for `experiments/llm.py`
([experiments/README.md](../../experiments/README.md)).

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
the build's folder once that build is pruned ([ADR-0036](../decisions/0036-copies-are-proven-by-normalised-hash-and-search-has-no-statement-windows.md), decision 1). `writing()` holds a shared `flock` on `directory/.lock`; `prune` takes it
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
| `hashes` | (build id, unit id, start line, end line, fingerprint), without a rowid; indexed by (build id, fingerprint) | one `StatementRun` of a unit: its lines, named nodes, `fingerprint` and `raw` hash ([ADR-0036](../decisions/0036-copies-are-proven-by-normalised-hash-and-search-has-no-statement-windows.md)) |
| `suppressions` | `Suppression.pair_fingerprint` | both unit fingerprints, both vectors (float32 bytes) and their length, or all three NULL for a proven pair's entry, reason, config version, and both units' location ids (NULL except for a proven pair's entry) |
| `verdicts` | (`pair_fingerprint`, `config_version`) | the judge's cached verdicts as JSON: unused since ADR-0027, kept so the schema stays at 7 until its next change |
| `transforms` | (config version, embedder identity, index format): the `BuildKey` | kind, mean, and the whitening matrix with its shape (none for mean-centring) |
| `vectors` | (embedder identity, sha256 of the text) | a raw piece vector (float32 bytes) and its length: the vector cache |
| `builds` | sequence number, the order of publication; the build id is unique | a published build's id, commit, `BuildKey` (config version, embedder identity, index format), function and block counts |
| `events` | sequence number | `outcome`, `module_map` or `failure`, a UTC timestamp, and the event's fields as JSON (F12) |
| `schema_version` | | one row: the layout version, now 7 |

A new file is made by one script, `_SCHEMA`, at `SCHEMA_VERSION`; there are no in-place
upgrades. A file of any other version, older or newer, is refused with `AdapterError`, left as
it was: the message names the file, says that deleting it loses what it saved, the code it
embedded and the records of its indexes and runs (later runs make the index again), and gives the
`rm -f` command that deletes it and its WAL files
([ADR-0040](../decisions/0040-index-builds-the-vector-cache-and-the-embedder-identity.md), decision 12). A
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
([ADR-0038](../decisions/0038-a-module-map-from-the-repositorys-declarations-gives-stage-8-facts.md), decision 3); kept in the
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
sweep ([ADR-0037](../decisions/0037-a-report-only-sweep-lists-copy-groups-for-a-reader-to-decide.md),
decision 5); kept in the repository so it is reviewed with the code it describes. It
declares deliberate copies: code kept in two or more places on purpose.

```toml
[[deliberate]]
paths = ["src/adapter/**", "adapters/*/src/**"]  # required: two or more different repo-relative globs
reason = "the core adapters stay until the next major; their packages succeed them"  # required
```

A pair whose two files match two different globs of one entry is not reported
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
  gives `allowed` or `unknown`, never `forbidden` (ADR-0038, decision 4).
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
transformers are the package's `local` extra: an install for hosted models leaves them out
([Install toki as a tool](../guides/installing-toki.md#1-install-the-tool)). They are
imported when the embedder is built, not when the module is, so a command that embeds
nothing does not load them; building it in an install that lacks them raises
`AdapterError`, whose message gives the install script's command that adds them. The weights
download to the Hugging Face cache on first use. It runs on the GPU when torch sees CUDA,
else on the CPU (`device` forces one). The lock holds both of torch's Linux builds: the default, which
bundles CUDA and which `uv sync` installs, and the CPU-only one of the `local-cpu` extra
([ADR-0047](../decisions/0047-an-install-carries-only-what-its-machine-needs-chosen-by-an-install-script.md)). Built with `show_bars` false, or without it while stderr is not a terminal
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
([ADR-0040](../decisions/0040-index-builds-the-vector-cache-and-the-embedder-identity.md), decision
1). `identity_of(model, device, instruction="")` gives it without loading the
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


### The hosted embedder

`OpenAICompatibleEmbedder` sends texts to an embedding API with OpenAI's `/embeddings`
request shape (a model and a list of texts in, rows of `index` and `embedding` out) over
HTTP(S) with `urllib.request` (no client library), with no `input_type` (so the service
prepends no retrieval prompt; `Config` refuses `embedding_instruction` with a hosted model).
It is the one module that sends code to an embedding service, from any target whose config
names it (ADR-0034, decision 4; ADR-0046, decision 1). `address_of(config)` gives the address, host and key
variable that `toki status` and each run name (`pipeline.hosted_service`), before any limit
is looked at. A `Service` says where and how:
`service_for(config)` gives the config's `embedding_url` and `embedding_key_env`, labelled
with the address's host; no service has an address, key variable or request field built in
(ADR-0046). A config with no hosted model, an
address with no host or a bad port, and an `http://` address with a key variable whose host
is not a loopback one (`localhost`, or a loopback IP address such as `127.0.0.1` or `::1`)
raise `AdapterError`. The key is
read from the service's variable when the embedder is built (`api_key`), without the
whitespace around it; an unset or blank one, or one holding a space, a control character or
a non-ASCII character, raises `AdapterError` naming the variable, never the value, and a
service with no variable gets no `Authorization` header. No redirect is followed: a 3xx
reply raises `AdapterError` naming where it pointed, so the body and the key go only to the
configured address.
Requests carry at most the service's `batch_texts` and `batch_tokens`: the config's
`embedding_batch_texts` and `embedding_batch_tokens`, else 128 texts and 100k tokens (or
the token limit, when larger); a set token batch under the limit raises `AdapterError`. A
rate limit (429), a server error (5xx)
or a dropped connection is retried five times, waiting 2, 4, 8, 16 and 32 s, or the
server's `Retry-After`, never over 60 s; anything else, or the last failure, raises
`AdapterError` with the service's host, the status, the start of the error body and the step
for that status. Each request times out after 60 s, and a
timeout is not retried. The pipeline checks the time budget between stages, not between
requests, so slow requests can run a check past its budget before it fails open (N2;
backlog, "Let the time budget interrupt a running stage"). A reply with an `error` member
that is not empty, even under HTTP 200, raises `AdapterError` with its message (`"error":
null` beside the data is no error); one that is not that shape,
or whose width differs from the first reply's, raises `AdapterError` too. `identity`
(`identity_of(model, service)`, with no key and no call) is the label, the model and the
token limit: `openrouter.ai:qwen/qwen3-embedding-8b/max40960` (ADR-0046, decision 2); the
batch sizes are not in it. An API
pins no revision, so a model a service changes under one name would reuse cached vectors.
`embed_nodes` raises `AdapterError`: an API returns no token states, so alignment cannot
run on this embedder.

A service's width is the first reply's, and its tokens are counted as UTF-8 bytes, an upper bound for byte-level tokenizers, under a `max_tokens` that
`service_for` sets: the config's `embedding_max_tokens`, else the model's context in
`KNOWN_CONTEXTS` (matched by the name after the last `/`), else it raises `AdapterError`
saying to set `embedding_max_tokens`, so `toki status` names the problem and a check fails
open (ADR-0046, decision 3). `limit_from` says which, and `pipeline.embedder_limit`
gives both to `toki status`. Stage 3 splits longer units first. Which models suit code is in the
[configuration reference](./configuration.md#hosted-embedders).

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

`Finding.to_dict()` writes one JSON object per finding, facts only
([ADR-0035](../decisions/0035-findings-are-facts-and-the-caller-decides-each-one.md), decision 2):

```json
{
  "finding_id": "f-3fa94c1e07b2d865",
  "kind": "cosine",
  "new_unit": {"file": "src/import/rows.ts", "symbol": "parseRows", "lines": [40, 72], "level": "function"},
  "match_unit": {"file": "src/import/csv.ts", "symbol": "readTable", "lines": [12, 58], "level": "function"},
  "new_base": {"file": "src/import/rows.ts", "lines": [31, 60], "symbol": "parseRows"},
  "match_base": {"file": "src/import/csv.ts", "lines": [12, 58], "symbol": "readTable"},
  "matched_ranges": [{"new": [40, 72], "match": [12, 58]}],
  "scores": {"embedding_cosine": 0.91, "alignment": null},
  "embedding_model": "Qwen/Qwen3-Embedding-0.6B",
  "proof": null,
  "company": {"basis": "hits", "count": 1, "at_least": false, "files": 1, "modules": 1, "run": null,
              "members": [{"file": "src/import/tsv.ts", "symbol": "readRows", "lines": [9, 40], "level": "function", "module": "import", "in_diff": false}],
              "more": 0},
  "existing": {"file": "src/import/tsv.ts", "symbol": "readRows", "lines": [9, 40], "level": "function",
               "score_new": 0.86, "score_match": 0.84, "in_company": true, "importable": "allowed"}
}
```

`kind` is `cosine` for a pair found by its embedding cosine and `proof` for a proven copy
(`FindingKind`, from `proof`). `embedding_model` is the model behind `scores.embedding_cosine`
(`Config.embedding_model`), `null` when the cosine is. The run names its base commit and
config version once, in the findings document, not in each finding.

`new_base` and `match_base` say where each unit is in that base commit (`Unit.base_place`),
for `git log -L` on it. Every other line number in a finding is the checked tree's: a diff
unit's own, an indexed unit's moved through the diff (stage 8, "Tree lines"); stage 4 searches
the diff's units against each other, so the match can be one of the diff's too. An indexed
unit's base place is its own file, lines and symbol. A `modified` unit's is the base
unit of its level that holds the most of its unchanged lines, which map through the diff
exactly (`FileDiff.base_lines`; the smallest on a tie, so an inner function and not the one
around it): that unit's lines and `symbol`. Another `symbol` says the unit was renamed, or
replaced that code in place. `null` means every line of the unit is new. Runs saved before 2026-12-18 lack
both keys, and those saved before 2026-12-19 lack `symbol`. Their limits:

- Where no base unit of the level holds an unchanged line (code that was outside any unit),
  they are the unit's lines mapped through the diff and `symbol` is `null`; an end that falls
  in a rewritten hunk then takes the hunk's whole old side.
- `null` is not "no history": a unit moved from elsewhere, or wholly re-written, has it too.
- Runs saved before 2026-12-19 give an indexed unit's lines, in `match_unit`, the match side
  of `matched_ranges`, `company` and `existing`, as the base commit's.

`finding_id` is `f-` and
16 hex digits, stable for the same locations and code (see stage 8), not the spec's date and
counter. Every finding is written and shown; the caller decides each one. A test
(`tests/test_merge_emit.py`) checks that this example has the keys `Finding.to_dict` writes,
in its order. With alignment off (every shipped config), `scores.alignment` is `null` and a
cosine finding's one range is both units' whole lines; with it on, the range is stage 6's.
`proof` is `null` for a pair found by its cosine alone, and always with hash proof off
(`src/toki/configs/v1.toml`). For a proven copy
([ADR-0036](../decisions/0036-copies-are-proven-by-normalised-hash-and-search-has-no-statement-windows.md)) it is
`{"form": "verbatim" | "renamed", "bucket": n}` (`Proof`; `bucket`, the functions other than
the new unit's that share the hash), `matched_ranges` are the equal runs' lines, and
`scores.embedding_cosine` (and so `embedding_model`) is `null` when either unit is
hash-only, and `scores.alignment` `null` too, since stage 6 skips proven pairs. A finding has
no verdict, confidence, proposed change, reasoning, scope, `public_api`, `dependency`,
`shared_home`, delivery, `matched_ranges_source` or `config_version` (each finding carried
them until ADR-0027; runs saved before it still hold them).

`company` is the pair's company (`Company`, set by stage 4; the
[abstractions design](../backlog/abstractions-design.md), 2.1), report-only. `basis` `run` is a proven pair's: its members are the
functions `proof.bucket` counts (so `count` equals `bucket`), nearest the new unit first, the
match among them, and `run` is the run they share as `{"new": [s, e], "match": [s, e]}`, the
largest bucket's, which need not be the proof's `region`. `basis` `hits` is a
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
and checked by stage 8; the abstractions design, 2.2), report-only like `company`;
`toki check`'s text does not print it.
It is a unit reference with `score_new` and `score_match`, its cosines to the new unit and
to the match (both at or above `embedding_threshold`); `in_company`, `true` when it is one
of `company`'s members (always so on a `hits` company, where it is more likely a third
near-copy than a helper); and `importable`, `allowed` when both sides' modules may depend on
its module (its own module included) or `unknown`; a `forbidden` candidate never appears.
It is `null` when no candidate is left, and always `null` for a pair that was not searched:
a pair of sub-blocks, or one with a hash-only side (`scores.embedding_cosine` `null`).

<a id="readers-of-the-findings-json-and-the-proof-key"></a>

The one program that parses the findings JSON is toki itself (`commands.py`, `cli.py`):
`toki check` prints each finding's `kind` with its cosine and `embedding_model`, a proven
pair's form as a `proof:` line and a non-empty company as a `company:` line, and `toki
history` reads `counts.units_checked` and each finding's `finding_id`, and in a run saved
before ADR-0027 its `verdict` (`is_shown`: such a run showed every finding but
`not_similar`). A coding session parses none: the section a repository adds (`toki
instructions`) runs the check, and its agent reads the printed text and the decision rules after it, though it may open the
saved `findings.json` itself. Any other reader of the JSON must accept a `null`
`scores.embedding_cosine`, `embedding_model` and `scores.alignment`.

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
  "failure": null,
  "latency_s": {"setup": 4.7, "load_index": 0.005, "map_units": 0.006, "prepare": 0.001, "embed": 0.17, "search": 0.003, "suppress": 0.001, "merge_emit": 0.003, "total": 4.9},
  "counts": {"units_touched": 5, "excluded": 0, "units_checked": 3, "pairs_searched": 29, "pairs_kept": 29, "findings": 25}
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
finding, as above (left empty in the example for space). A test (`tests/test_pipeline.py`)
checks this example has the keys `CheckResult.to_dict` writes, in its order, and the same
`counts`.

### The sweep report

`toki sweep` writes one JSON document (`SweepResult.to_dict()`, led by `cli.py`'s `status`,
[above](#composition-pipelinepy-and-clipy)), with `config_overrides` after `config_version`
when the config extends a shipped one, as in the findings document. The example is the first
group of the hono run ([log](../../experiments/logs/2026-11-30-sweep-step2-hono-cached.md)),
in the form a sweep writes since
[ADR-0027](../decisions/0027-findings-are-facts-and-the-caller-decides.md): the judge's
fields are gone, and the other groups are cut, as is `roll_up`'s rest. That run predates
`built` and `embedding_model`, so their values here are placeholders:

```json
{
  "status": "ok",
  "commit": "92f4a6f5734a646bb97398759486a290e12b0422",
  "config_version": "v1-sweep-hono",
  "embedding_model": "<the config's embedding model>",
  "in_scope": {"function": 311, "block": 713},
  "built": {"function": 0, "block": 0},
  "prune_error": null,
  "deliberate": [{"paths": ["src/adapter/**", "adapters/*/src/**"], "reason": "the core adapters are deprecated and removed in v5; …", "pairs": 46, "groups": 30}],
  "groups": [
    {
      "group_id": "g-copies-23ac3dfe351b64ef",
      "layer": "copies",
      "level": "block",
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
          "embedding_cosine": 1.0
        }
      ]
    }
  ],
  "roll_up": {"findings": [{"groups": ["g-copies-23ac3dfe351b64ef"]}], "places": []}
}
```

`embedding_model` is the model the cosines come from; `in_scope` counts the units in scope
per level and `built` the build's units per level; `prune_error` says why old indexes were
not deleted after the sweep made the commit's build (null when they were, or when it made
none). `deliberate` has one count per sweep-file entry. `groups` lists every group left
after `deliberate` and the suppression list, in queue order (`rank` order, except that a
group the suppression list shrank keeps its place), with no verdict: the reader decides each
(ADR-0044, decision 7). A group's `nodes` is 0 for a near-copy group. Each pair is the
centre and one other member, with its cosine; a member in the centre's function, or in a
near-copy group the centre's copy group, has no pair (`group`).

`roll_up` (`roll_up(groups)` in `sweep.py`) adds a reading aid over `groups`, made with no
model; the groups stay the report's leads and it refers to them by `group_id` only. A group
counts by its members. In `findings`, groups whose members nest in one file (a shared unit,
or a block inside another group's function; units that only touch on one line stay apart)
are merged into one finding, transitively: each lists its groups in report order, the first
being its lead, and the findings run from most groups to fewest, ties in report order.
`places` lists each file where members of two or more findings sit (a class's findings are
listed together, and so are two classes of one file:
[places by class](../backlog.md#roll-up-places-by-class)), each with its findings' leads,
from most findings to fewest, ties by file. Groups that share no code and no place, such as
one shape of code repeated across packages, are not joined.

## Invariants

The layer rules and the I/O boundary check (which module may import which, and the
`forbidden` contracts that keep I/O in `adapters/`) are in the
[architecture reference](./architecture.md#layer-rules-and-the-io-boundary-check). Beyond
them:

1. **Model values are immutable.** Every dataclass is frozen; vectors are the one exception
   (numpy arrays inside frozen records, compared by identity).
2. **No stage or command calls a model but the embedder** (ADR-0035, decision 1; ADR-0034, decision 2): no
   `claude` CLI and no Anthropic API call from the package.

## Known gaps and concerns

Checked against the code on 2026-11-21.

- The time budget cannot interrupt a stage that is running: a slow embed or alignment
  overruns until it returns.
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
  one module with each other.
- The module map still reads each module's public surface (`with_public_surfaces`), which
  only `public_api` used; since ADR-0027 nothing reads it but the map's `digest`.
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
- With alignment on, stage 8 merges on stage 6's ranges, which are narrower than the whole
  units a cosine finding points at with it off; E2 measured alignment with the judge in the
  chain ([E2 log](../../experiments/logs/2026-11-23-e2-alignment-value.md)) and left it off
  (D39), so how it changes judge-free findings is not measured.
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
| `src/toki/adapters/` | One module per adapter, plus `files.py` (the command line's config and output files, and the section, decision rules and skills), `module_map.py` (the module map from the target repository), `sweep_file.py` (the sweep's deliberate copies) and `home.py` (the home, its lock and the I/O of `toki check`) |
| `src/toki/pipeline.py` | The composition root: `build_index`, `parse_at`, `check`, the time budget and fail-open, `sweep`, the adapter factories |
| `src/toki/cli.py` | `toki check`, `toki status`, `toki setup`, `toki history`, `toki answer`, `toki index`, `toki sweep` and `toki instructions`; the global options, the start guide, help and exit codes |
| `src/toki/commands.py` | `toki check`: the order of its steps, its printed report and the run it saves; `toki history`'s counts; `toki answer`'s write into a saved run; `toki status`'s look at what a check would meet; `toki setup`'s plan of the files it writes (ADR-0045) |
| `src/toki/instructions.md` | The section `toki instructions` prints, package data: a repository's `CLAUDE.md` or `AGENTS.md` section that has its coding sessions run `toki check` |
| `src/toki/deciding.md` | The decision rules `toki check` prints after its findings and `toki instructions --decide` alone, package data: how to decide and record each finding |
| `src/toki/skill.md` | The skill `toki setup` writes to `.claude/skills/toki-check/SKILL.md` with `CLAUDE.md`, package data: run `toki check` and follow the rules it prints; no decision rule |
| `src/toki/toki_skill.md` | The skill `toki setup` writes to `.claude/skills/toki/SKILL.md` with `CLAUDE.md`, package data: the command for each request but the check, and the steps of a sweep; no decision rule |
| `src/toki/configs/` | The shipped configs, package data: `v0.toml` (the prototype, every field spelled out; equal to `Config`'s defaults, a test checks it), `v1.toml` (phase 1), `v2.toml` (v1 with hash proof) to `v6.toml` (v5 without the judge's keys; what the commands run without `--config`), and `v6-cpu.toml` (v6 with a smaller embedding model and its cut; what they run instead where toki is installed with the CPU-only torch, ADR-0048) |
| `tests/fakes/` | An in-memory fake per port (on the test path as `fakes`); `toy_ts_units`, a line-based stand-in for the TypeScript parser (regex tokens, one statement node per line) |
| `tests/fixtures/` | `GitFixture`, a throwaway git repository for tests, `CliRepo`, one with a home and config that the tests of the everyday commands run them in, and `use_another_repos_git_variables`, which sets git's hook variables to another repository (on the test path as `fixtures`) |
| `tests/test_experiments.py` | The experiment harness (`experiments/README.md`): seed selection and the runner's scoring on a `GitFixture` with fakes; the partial-clone generator with the real TypeScript parser; POJ-104 loading and MAP@R on a tiny archive |
| `tests/test_reimplement.py` | The blind re-implementation generator with a scripted model: the re-implementer never sees the seed, the patch lands in a same-module neighbour, failures and the cache; `experiments/llm.py`: the API call's request and parsing, the backend switch; `tests/test_claude_cli.py`, `experiments/claude_cli.py`'s blind CLI call: its flags and environment |
| `tests/test_check.py`, `tests/test_history.py`, `tests/test_answer.py`, `tests/test_status.py`, `tests/test_wheel.py` | `toki check`, `toki history`, `toki answer` and `toki review`, now an unknown command, through `cli.main` with real git, FAISS and SQLite and fake parser and embedder; the history's counts over runs written by hand; the built wheel, with its config, the section, the decision rules and the skills, installed with no checkout on the path (`--no-deps`, borrowing this environment's packages, so nothing is downloaded) |
| `tests/test_pipeline.py`, `tests/test_cli.py` | End-to-end runs on a `GitFixture`: the pipeline on fakes, and the CLI with real git, FAISS and SQLite and fake parser and embedder |
| `tests/test_sweep_pipeline.py`, `tests/test_group.py`, `tests/test_deliberate.py`, `tests/test_sweep_model.py` | The sweep: its chain on fakes (report, deliberate copies, suppression, setup errors, CLI), its stages, the sweep file and its types |
| `pyproject.toml` | The import-linter contracts; torch and transformers as the `local` extra (and `local-cpu`, the same with torch from PyTorch's CPU index, by `tool.uv.sources`), which the `models` dependency group names and `dev` includes (so `uv sync` installs them in a checkout, and `uv sync --group models` still works) and the `models` pytest marker (a test that loads a real model, skipped unless its weights are in the Hugging Face cache); the `live` marker for tests that call a paid API (each skipped unless `TOKI_LIVE=1` and a key is set; none does now that the judge is gone); `anthropic` in the `dev` group only, for `experiments/llm.py`; `pythonpath` puts `tests/` and the repository root on the path, so tests import `fakes`, `fixtures` and `experiments` |

## Where to go next

| You want | Read |
|---|---|
| How the parts fit, the layer rules, where code leaves the machine | [Architecture](./architecture.md) |
| What each stage must do | [Spec](../specifications/toki-diff-driven-similar-function-detection.md) |
| Why chains of filters with ports | [ADR-0033](../decisions/0033-chains-of-filters-with-ports-and-two-composition-roots.md) |
| Every `Config` field and the TOML format | [Configuration reference](./configuration.md) |
