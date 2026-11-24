---
kind: reference
status: current
updated: 2026-11-24
owns: [open-work-register]
---

# Backlog

**The** register of open engineering work: everything outstanding that is not already an ADR
or an in-flight branch.

**Format.** One `##` entry per item, each carrying **Added** and a **Trigger to act**: the
observable condition that should make someone pick it up. An item with no trigger is a wish,
not a backlog entry. Items with substantial written analysis keep a detail document in
`backlog/` and link to it from here. An entry may carry **Priority: High**; those sit at the
top.

**Done means gone.** Delete the entry when the work lands, and write a
[record](./records/README.md) if it was worth explaining.

---

## Score a merged finding by its group's best cosine

- **Added:** 2026-11-22
- **Trigger to act:** a finding dropped by the `embedding_score` delivery condition whose merge
  group held a pair above `embedding_threshold`, or the phase-1 config review.

Stage 8 gives a merged finding the scores of its widest pair (`merge_emit._best`), usually
the function-level one, so a group whose block pair scored 0.92 can carry the function
pair's 0.70. The delivery rule reads that cosine against `embedding_threshold`, so such a
finding can fail `embedding_score` although a pair in its group passed. The E4 runner works
around the same thing for its ranking (`FlagAllJudge.take`, `rank_cosine`). Recording the
group's best cosine on the `Finding` (a new field, so a findings-schema change) would fix
both, and would let the runner drop its workaround; using it for delivery changes
production behaviour (N1), so it is a decision, not a refactor.

## An `embedding_backend` field in `Config`

- **Added:** 2026-11-22
- **Trigger to act:** a second API embedder, or a local model whose name could clash with an
  API model's.

`pipeline.make_embedder` picks the Voyage adapter when `Config.embedding_model` is
`VOYAGE_MODEL`, so `model/config.py` knows one adapter's model name (to refuse it with
alignment on). A `embedding_backend = "local" | "voyage"` field, like `judge_backend`, would
move that knowledge out of the model layer. It changes every config digest (old `--data`
directories are refused or rebuilt), so it waits for a reason.

## Halve an embedding batch on CUDA out of memory

- **Added:** 2026-11-22
- **Trigger to act:** an `AdapterError` from a CUDA out-of-memory error in an index build or
  check, on a GPU the batch budgets were not sized for.

`HuggingFaceEmbedder` sizes batches by `ModelSpec.batch_tokens`, set for a 4 GB GPU. On a
smaller one an out-of-memory error fails the call. Retrying the batch in halves, down to one
text, would adapt without a new spec; vectors move only by floating-point noise.

## Parallel Voyage requests

- **Added:** 2026-11-22
- **Trigger to act:** a Voyage index build takes a noticeable share of an experiment's time,
  or a check's embed stage on Voyage exceeds its share of the time budget (N2).

`VoyageEmbedder` sends one request at a time. A few in parallel, within Voyage's per-minute
limits, would cut an index build's time. The retry and backoff rules apply to each request.

## MCP backend for experiment model calls

- **Added:** 2026-11-21
- **Trigger to act:** an MCP server that serves model calls (sampling) is available to use,
  or a data-generation run needs to go through one.

`experiments/llm.py` has two backends, `cli` and `api` (D15, ADR-0003); the user asked for
MCP as a third. MCP is a protocol, not a model service, so it needs a named server that
offers sampling. Add it as a third `make_ask` backend behind the same `Ask` signature, with
the same blindness rules (no tools, no files).

## A blind re-implementation tier the model does not recall

- **Added:** 2026-11-21
- **Trigger to act:** an experiment reads recall off `reimpl-v1` or `reimpl-v2` and the
  result decides a setting, or a third re-implementation version is planned.

The PR #6 review found that both tiers are less blind than intended (`experiments/README.md`,
"Known limits"): the describer writes "Hono" into about 43% of descriptions, and the
re-implementer imports names from the seed's own file, some unexported, so it draws on its
memory of hono. A v3 (v2's prompts are frozen) could tell the describer not to name the
codebase, drop or flag cases whose re-implementation imports from the seed's file, or use
a pinned target the model is less likely to know.

## Verbatim copies judged `intentional`

- **Added:** 2026-11-23
- **Trigger to act:** the next judge prompt version, or phase 1's audit finds verbatim
  duplicates logged as `intentional`.

On partial-v1, whose planted blocks are verbatim copies, the judge called the copied block
`intentional` (or `not_similar`) in 7 of 30 cases in E2, cosine 0.96 to 1.0. S18b's judge
check re-judged them: Sonnet 5.5 and Opus 5.5 both still call 3 of the 7 `intentional`
(p012, p045, p047), so it is the prompt, not the model
(`experiments/logs/2026-11-23-phase1-thresholds-and-judge.md`). Read the reasoning in
`runs/2026-11-23-phase1-thresholds-and-judge/pairs.json`, then tighten what prompt `p1`
says `intentional` means (a copy planted inside an unrelated function is not an intended
variant) and re-run the partial-clone set.

## Ask the judge for ranges when alignment is on

- **Added:** 2026-11-23
- **Trigger to act:** alignment is re-tested (phase 2, or any re-run of E2), or the next
  judge prompt version.

With `alignment_enabled`, stage 7 tells the judge ranges are not needed and stage 6 supplies
them, and stage 8 checks and merges on stage 6's ranges. In E2
(`experiments/logs/2026-11-23-e2-alignment-value.md`) both cost the alignment arm hits
before its score was used. The prompt change made the judge answer `extract_shared` less and
`intentional` more on right pairs (107 pairs actionable only when ranges were asked for, 6
only when not; no change on wrong pairs): 4 of the 9 lost cases. And in the F9 merge, where
every pair has stage 6's ranges whatever its verdict, an `intentional` pair was the widest of
its group, so the finding was logged rather than flagged: the other 5 (the range checks lost
none). To test the score on its own: ask the judge for ranges in both arms, keep the judge's
ranges for stage 8's range checks and merge, and carry stage 6's score and ranges beside
them. Or find why naming ranges changes the verdict and fix the prompt, and settle whether a
non-actionable pair should win a merge at all.

## Ranges for a non-actionable verdict

- **Added:** 2026-11-22
- **Trigger to act:** a run with alignment off where `judge_ranges_missing` drops matter,
  or the next judge prompt version.

With alignment off, stage 7 drops a judgement with no matched ranges unless its verdict is
`not_similar`. In the re-implementation baseline, 77 of 78 such drops were `intentional`
(`experiments/logs/2026-11-21-baseline-reimpl-cli.md`): no flag is lost, but each is a paid
judge call logged as a guardrail drop rather than a judged pair, and it is not cached with
its verdict's meaning. Settle whether `intentional` needs ranges, in the prompt or in
`check_ranges`.

## Replay a cached guardrail drop exactly

- **Added:** 2026-11-21
- **Trigger to act:** a cached pair whose outcome differs from its fresh run shows up in the
  logs, or the judge prompt starts returning ranges for `not_similar`.

`judge` (`src/yotadiff/stages/judge.py:95`) caches a judgement a range guardrail dropped
without its ranges, since out-of-unit ranges cannot be made relative. On reuse, a
`not_similar` dropped for bad ranges now passes, and any other verdict is logged as
`judge_ranges_missing` rather than the guardrail that first failed. Either store the
failed guardrail with the entry and replay it, or decide that `not_similar` carries no
ranges (strip them before the check) and update the guardrail tests.

## Keep untouched nested units searchable when their enclosing unit changes

- **Added:** 2026-11-21
- **Trigger to act:** E2 or S18 shows a missed duplicate of an inner function or block
  whose enclosing unit the same diff changed, or recall work in phase 1.

`map_units._gone_or_changed` (`src/yotadiff/stages/map_units.py:52`) excludes every base
unit nested in a changed unit, so a head unit cannot match its own base copy. An untouched
nested unit has no head copy among the diff units, so other new code cannot match it for
that check (a recall cost, accepted under N1). The more general fix: keep those units in
the index and, in `search`, drop a stored hit only when it lies inside the query's own
base location (same file, base lines mapped from the hunks `map_units` already reads).

## Re-base suppression entries across config versions, and rethink drift

- **Added:** 2026-11-21
- **Trigger to act:** the first new config version after suppression entries exist, or
  phase 1 setting `drift_threshold` from logged data.

Suppression entries keep the vectors of the config version that wrote them, so after a new
version they can no longer be compared and stay suppressed for good. A script would re-embed
both units of each entry under the new version. Separately, entries are keyed by
normalised-code fingerprints (F10), so any material change already changes the key: drift
only catches renames or literal changes under the `original` representation, and is always 0
under `normalised`. F10's drift rule may need rewording. See
[the pipeline reference](./reference/diff-check-pipeline.md), stage 5.

## Upgrade tree-sitter-typescript

- **Added:** 2026-11-21
- **Trigger to act:** a grammar release that parses newer generic call-signature syntax, or a
  finding whose unit bounds are wrong because of an error node.

tree-sitter-typescript 0.23.2 leaves error nodes in 8 of hono v4.13.19's 458 files. Units
next to an error node may get wrong line ranges.

## Review the `public_api` rule against real proposals

- **Added:** 2026-11-21
- **Trigger to act:** phase 3 entry, or the first audit of proposed refactors.

Stage 8 reads "public API change" as adding, removing or re-signing an exported symbol. A
`reuse_existing` that keeps the new function as a thin wrapper still counts as removing the
export. Stage 8 also keeps only the widest pair's ranges when it merges (F9); a second,
separate matching region in the same function is lost.

## Let the time budget interrupt a running stage

- **Added:** 2026-11-21
- **Trigger to act:** logged latency shows one stage alone exceeding the review stage's budget
  (N2).

The budget is checked before each stage and between judge calls, but a stage already running
(embedding a large diff, say) runs to the end.

## Incremental index updates, and stale units after re-indexing

- **Added:** 2026-11-21
- **Trigger to act:** phase 1 runs checks against a repository that moves, so a full rebuild
  per base commit costs more than a check is worth; incremental index updates (F2); or
  indexing a second commit into the same data directory.

Phase 0 meets F2 with a full rebuild at the diff's base commit (out of scope in the phase 0
record). An update on merge would re-parse and re-embed only the changed files, remove the
units they lost, and keep the config version's transform.

`yotadiff index` at a new commit leaves earlier builds' units in the store. Phase 0 builds
one index per data directory. If the index is ever built at a commit other than the diff's
base (a spec open question), `map_units`' exclusion ids also need mapping to that commit.

## Approximate vector index

- **Added:** 2026-11-21
- **Trigger to act:** exact search takes a noticeable share of the time budget on a target
  repo.

FAISS `IndexFlatIP` is exact and fast at hono's size (about 0.06 ms a query over 1061
vectors). IVF or HNSW can sit behind the same `VectorIndex` port.

## Check latency: git, model load and batching

- **Added:** 2026-11-21
- **Trigger to act:** phase 1 sets the review stage's time budget (N2), or logged check
  latency approaches it.

Phase 0 favours simple code over speed. Known costs: one `git` subprocess per file (index
build) and about three per changed file (check), where `git cat-file --batch` and one
`git diff` pass would do; the embedding model and index load even when a diff has nothing
to embed (4.7 s of a 4.9 s check on hono, with UniXcoder; Qwen3-Embedding-0.6B, E4's
choice, is about 5× larger); each text is tokenised more than once;
alignment runs one unbatched forward pass per unit and repeats stage 3's pass for diff
units; every sqlite write commits on its own. Judge calls are sequential (see
[the pipeline reference](./reference/diff-check-pipeline.md), Known gaps).

## Run the Voyage arm of E4

- **Added:** 2026-11-22
- **Trigger to act:** S18 cuts `top_k` or `embedding_threshold` to where retrieval rank
  differs between arms (recall@k below 1 for some arm), or a precision ground truth makes
  E4's precision comparison readable.

[E4](../experiments/logs/2026-11-22-e4-embedding-model.md) ran without voyage-code-3
(skipped, D26; low priority). The adapter and `experiments/configs/e4-voyage.toml` are ready; set
`VOYAGE_API_KEY`. ADR-0005 clears Voyage for public targets only. Spend less than E4's local arms did: run reimpl-v1 and reimpl-v2 only (partial-v1
separated no arm), POJ-104 with `--per-class 100`, and one `--data` for both sets so hono is
embedded once (the default `--data` is per dataset; check first that the store holds no
per-dataset state). Log a new E4 entry that names the old one. See also "Parallel Voyage
requests".

## F4 drops short re-implementations

- **Added:** 2026-11-22
- **Trigger to act:** the next re-implementation dataset version. S18b kept
  `min_statements` 5 in `config/v1.toml` (no experiment measured it) and deferred this (D43).

Every retrieval miss in E4 (reimpl-v1 `r039`; reimpl-v2 `r004`, `r039`, `r065`) is a
planted unit stage 2 dropped before search, in every arm; the S13b baseline found `r039`
too. The seeds passed F4, so these re-implementations came out shorter than the floor. Name
the rule per case (`min_statements` or the sub-block floor), then decide: the generator
should make re-implementations pass F4 (the misses are test artefacts), or the floor of 5
statements is too strict for real duplicates.

## A precision ground truth for the re-implementation sets

- **Added:** 2026-11-22
- **Trigger to act:** the next experiment whose decision turns on precision against the 80%
  target (the phase-1 thresholds, S18). E1 (S16) did not: every judged arm was above
  the target, so it was left unbuilt (D31). E2 (S17) was a trigger and left it unbuilt too:
  its precision split turned on one to three flags, but arm (b) also lost hits and
  localisation, so a precision gain of a flag or two at lower recall would not have counted
  as an improvement (a judgement; E2 log, "Decision"). S18b's threshold did not turn on precision either
  (no cut below 0.65 drops a wrong flag), so phase 1's human-audited sample (N1) is now the
  trigger. S18b's judge check found both models keep flagging sibling pairs a reader would
  call duplicates (`jwt`/`jwk`, `stream`/`streamSSE`).

The re-implementation sets name only the seed as the original, so a flag on a real
duplicate of the seed's sibling counts as wrong, and precision is a lower bound (S13b
baseline). With 30-case samples and that bound, E4's precision split between arms was within
noise. Hand-label the wrong flags of each judged run, or extend the cases' ground truth to
list other true duplicates, so experiments can read precision against the target.

Precision also counts flags, not duplicates: when units nest, one duplicate gives several
right flags (E4, `r019` on reimpl-v2: three right flags in each arm for one planted function,
against `createCssContext` and two functions inside it), so an arm can gain precision by
repeating itself. All 3 of UniXcoder's extra right flags on reimpl-v2 were repeats of this
kind. Count the ground truth by distinct duplicate; how much that moves the baseline's
figures is unmeasured.

## Embedding dtype and device in `Config`

- **Added:** 2026-11-22
- **Trigger to act:** phase 1 runs the check on more than one kind of machine (GPU and
  CPU). S18b looked at it when writing `config/v1.toml` and deferred it (D43): v1's comment
  names the caveat.

`adapters/hf_embedder.py` runs Qwen3-Embedding-0.6B (E4's choice) in bf16 on CUDA and fp32
on CPU, under one config version, so one `version` can give two sets of vectors (N4). A
dtype (or device) field in `Config` would make that part of the digest. Like the
`embedding_backend` field, it changes every config digest (old `--data` directories are
refused or rebuilt).

## Whiten node vectors for alignment

- **Added:** 2026-11-23
- **Trigger to act:** alignment is re-tested (phase 2, or any re-run of E2), or a later
  re-run of E3.

E3 found node vectors whitened to 256 directions about as precise as untransformed ones and
more local at a given τ (`whiten256` at τ 0.6: median wrong span 0.11-0.26, P@R90 0.771;
`none` at τ 0.7: 0.17-0.33, 0.776; a case bootstrap puts the gap at −0.005 [−0.017, +0.016]).
No difference within noise, so the simpler arm went forward (D36,
`experiments/logs/2026-11-22-e3-alignment-calibration.md`). E3 tried only the transform
fitted on unit vectors; one fitted on node vectors, whose cosines are distributed
differently (pipeline reference, "Known gaps and concerns"), is untried and belongs in the same re-test.
Using whitening only for alignment needs a second fitted transform: stage 6 applies the search
transform today, and E1 set that to none. That means a `Config` field, a stored transform per
config version, and `pipeline` passing it to stage 6. Re-test with E2's judged runs before
building it.

## Refuse alignment under a representation other than `original`

- **Added:** 2026-11-23
- **Trigger to act:** alignment is turned on in a production config (`config/v1.toml`), or
  in any config whose representation is not `original`, or `Config` validation is next
  changed.

Stage 6's node vectors are of the original code, so a transform fitted under `both` (twice
as wide) fails at run time with a `StageError`, and one fitted under `normalised` (same
width, other code) is applied silently. `Config.__post_init__` refuses alignment with Voyage
but not these. `experiments/align_grid.py`'s pre-check refuses them for E3 only. Add
`alignment_enabled and representation is not original -> ConfigError` to `Config`, then let
`align_grid.check_arms` rely on it. In the same change, refuse a `nan` or infinite
`gap_open` or `gap_extend` (`math.isfinite`): `gap_open < 0` is false for both, so
`align_grid --gap-open nan` passes the pre-check and fails only after the slow shortlist.

## Re-check E3's τ before alignment is re-tested

- **Added:** 2026-11-23
- **Trigger to act:** alignment is re-tested (phase 2, or any re-run of E2), or a later
  re-run of E3.

D36 chose τ 0.7 over 0.6 on locality, calling precision flat within noise over τ 0.5-0.7
(`experiments/logs/2026-11-22-e3-alignment-calibration.md`). The PR #12 review found that
true of mean P@R90 only. A quick bootstrap over cases from E3's `rows.json` (not the repo's
tool) put τ 0.6 ahead on mean AUC (+0.014 [+0.008, +0.020]), P@R80 (+0.012 [+0.002,
+0.021]) and P@R95 (+0.033 [+0.012, +0.069]), mostly on the two re-implementation sets;
the mean P@R90 gap of +0.004 averages +0.015 and +0.017 there against −0.018 on
partial-v1. τ 0.7 is also the last grid step before right pairs stop aligning: 4.5% of
right pairs on each re-implementation set score 0 at τ 0.7 (0.2-0.4% at 0.6, 17-22% at
0.8), and past 10% the R90 threshold falls to 0. The grid has no point between. Before the
re-test: add τ 0.65 and 0.75, report the unaligned share of right pairs beside P@R90, give
`align_bootstrap` a `--metric` option (AUC, another recall level, per dataset), and
bootstrap the locality figures from the per-pair spans `--rows` now writes, and test the
log's reading that the 8-14% whole share comes from short wrong units against the
per-pair statement-line counts it writes beside them.

## A renamed-clone set for the representation choice

- **Added:** 2026-11-22
- **Trigger to act:** before the representation is revisited (E1 is re-run, or live findings
  in phase 1 or 2 show duplicates missed after a rename).

E1 (S16) chose the `original` representation over `normalised`, but none of its datasets
has the same logic written with other identifiers and literals, which normalisation is meant
to catch: partial-v1 plants verbatim copies, and the re-implementations keep the vocabulary
their task forces on them. A set that renames every identifier and changes literals in
copied units (Type-2 clones), with the same runner, would show what `original` gives up there
and whether `both` earns its place.

## The full-repo sweep

- **Added:** 2026-11-24
- **Trigger to act:** the spec's sweep phase is planned, or phase 1 asks for existing
  duplicates beside new ones.

F11's sweep, every unit against the index rather than only the diff's units, was out of
scope for phase 0. The stages take a diff; a sweep needs another entry point in
`pipeline.py` that feeds stored units to stages 4–8, a pair cap, and a way to group findings
across the repository.

## Per-function coverage

- **Added:** 2026-11-24
- **Trigger to act:** the delivery rule or the judge needs to know whether a unit is tested,
  or the spec's F13 is planned.

F13 (per-function test coverage as a signal) was out of scope for phase 0. Nothing reads
coverage data today; it would enter through a new port and an adapter for the coverage
format.

## A real module map

- **Added:** 2026-11-24
- **Trigger to act:** a finding's scope or `public_api` is wrong because the fallback
  misreads a module, or a target repository's layout does not fit "first directory under a
  source root".

Phase 0 uses F14's fallback (`module_of` in `src/yotadiff/model/units.py`): the module is the
first directory under a source root, and an exported symbol is public. A module map read
from the repository (package manifests, path aliases, a config file) would replace it.

## Languages other than TypeScript

- **Added:** 2026-11-24
- **Trigger to act:** a phase 1 target repository is not TypeScript.

Only the TypeScript parser adapter exists (`adapters/ts_parser.py`); POJ-104 ran
embedding-only (D7). A new language needs a `Parser` adapter (units, sub-blocks, tokens,
statement nodes), F4 globs for its tests and generated files, and a re-check of the
thresholds, which phase 0 set on TypeScript. The
[adapter guide](./guides/adding-an-adapter.md) has the steps.

## Detect a stale fitted transform

- **Added:** 2026-11-24
- **Trigger to act:** `representation = "both"` is chosen, or the next change to the
  `transforms` table's schema.

A stored transform is keyed by config version alone. D30 changed how `both` is fitted (per
half) without a new version or a new column, so a store fitted before it holds a transform
that means something else under the same key (`FittedTransform` in
`src/yotadiff/model/records.py`; `build_index` reuses it in `src/yotadiff/pipeline.py`).
Store a fit-format version, or `parts`, with the row and refuse a mismatch, as `check`
refuses an index of another commit or version.

## Stage 6: cache by code, and the self-alignment score

- **Added:** 2026-11-24
- **Trigger to act:** alignment is turned on in a config, or any change to stage 6.

Stage 6 caches node vectors and self-scores by `Unit.id`
(`src/yotadiff/stages/align.py:65-76`), which is stable only within one revision: a head unit
and a base unit with the same id and different code would share vectors. Key the cache by
`(unit.id, unit.code)` or the fingerprint; `experiments/align_grid.align_by_case` can then
go. Separately, `_self_score` runs a full Smith-Waterman per unit, where with normalised rows
the score is `len(x) * (1 - tau)` except for all-zero rows; an O(1) form must handle those.

## One delivery-cut sweep for the experiments

- **Added:** 2026-11-24
- **Trigger to act:** a third experiment tunes a cut, or `e2_compare.sweep` and
  `threshold_sweep.at_cut` need the same change.

`experiments/e2_compare.py` and `experiments/threshold_sweep.py` each sweep a cut over
flags. Phase 0 kept them as two small functions. A shared sweep beside `runner.metrics`
must replay stage 8 at each cut, as `threshold_sweep` does: a sweep over merged findings
misreads hits, because F9 decides which pair's scores a finding carries (phase 0 record,
D44).

## Experiment data directories keyed by every config field

- **Added:** 2026-11-24
- **Trigger to act:** a judge-only experiment (backend, model, prompt, effort) that has to
  re-index and re-embed the target although nothing upstream changed.

`experiments.runner.data_dir` hashes the whole config, so a change to a judge field
rebuilds the index and the transform. Keying the index and transform on the fields of stages
1–6, and the verdict cache on the judge's, would let such arms share an index.

## Type-check `tests/` and put `experiments/` under the import contracts

- **Added:** 2026-11-24
- **Trigger to act:** the next change to `scripts/check`'s type-check, or a bug a type
  check of the tests would have caught.

`scripts/check` runs `mypy src experiments`; `mypy tests` reports 29 errors in 5 files
(2026-11-24), mostly missing annotations and implicit re-exports. The import-linter
contracts cover only the package, so `experiments/` is checked by review alone (ADR-0002
allows it to import anything). Smaller duplication found on the way: the scripted
`subprocess.run` CLI fake is copied in three test modules (a shared one in `tests/fakes/`
would do), and `experiments.llm.parse_api` repeats `claude_judge.response_data`.

## Structural features are computed but unused

- **Added:** 2026-11-24
- **Trigger to act:** a precision or ranking change that could use structure, or the next
  change to stage 3.

`stages/embed.structure` computes nesting depth, loop count and call count (F5's structural
features), but no stage reads them; only `experiments/select_seeds.py` uses them. Wire them
into search or the judge's prompt, with an experiment, or drop them.

## High-confidence verdicts are rare

- **Added:** 2026-11-24
- **Trigger to act:** phase 3 planning, when the delivery rule starts to need `high`
  confidence.

In phase 0's judged runs few actionable verdicts carried `high` confidence. The delivery
rule needs it from phase 3, so as the prompt stands most findings would not be delivered.
Measure the share on phase 1's logs and decide whether the prompt or the rule changes.

## A duplicated fragment that no unit lines up with

- **Added:** 2026-11-24
- **Trigger to act:** phase 1's audit finds a duplicated run of statements that no finding
  flagged, or alignment is re-tested (phase 2, or any re-run of E2).

A sub-block is the body of a loop, an `if`/`else`, a `try`/`catch`/`finally` or a `switch`
case (`adapters/ts_parser.py`). A run of duplicated statements added at the top level of a
long function has no sub-block, so its only vector is the whole function's, where the
fragment is diluted and can fall under `embedding_threshold`. The same holds for a copy split
across two new functions, or one that covers only part of a block: units are compared level
with level, and none lines up with the original. Stage 6 was meant to cover this and is off
in `config/v1.toml`. Found by reading the code, not measured: partial-v1 plants only copies
that are themselves sub-blocks. Build a set that plants top-level statement runs of several
lengths inside functions of several sizes, and measure how many survive the cut with
alignment off and on. If many are lost, the options are statement-window units or alignment
for modified functions only; either changes what is indexed or judged, so it is a decision.

## A small edit flags duplication that was already there

- **Added:** 2026-11-24
- **Trigger to act:** phase 1's audit finds a finding whose duplication predates the diff, or
  the first verdict is enabled for delivery (phase 3 planning).

A modified function is compared whole, and a match counts when one of its matched ranges
holds a changed line (F1, `merge_emit`'s `outside_changed_lines` check). When a function was
already a near-duplicate before the diff, the matched range covers most of it, so changing
one line inside it raises the old duplication as if the diff had introduced it. The design
leaves duplication outside the diff to the sweep, and an agent told to refactor here edits
far more than it changed. Found by reading the code, not measured. Measure it on phase 1's
logs: for each finding on a modified unit, the share of the matched new-side range that is
changed lines. If low shares are common, the options are a minimum share in the F1 check, or
comparing the unit's base version too and dropping a pair that already matched there; either
changes which findings are emitted (N1), so it is a decision.
