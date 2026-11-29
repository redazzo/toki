# Docs ledger

Every change a durable doc must reflect, logged by the session that made it. Close-out
works through this file; nothing here may be left `open` when the folder is deleted.

Status values: `done` (the doc was changed in that session), `open` (still to do; say who
does it), `none` (checked; no doc needs it, and why).

## Changes

| Session | What changed | Doc that owns it | Status |
|---|---|---|---|
| S1 | Verdict cache keyed by `Config.verdict_cache_version` (version + prompt, backend, model, effort, ranges source) | `docs/reference/configuration.md` "Versions"; pipeline reference (stage 5, stage 7, `Store` port, `verdicts` table) | done |
| S1 | N4 and stage 5 of the spec amended: the cache key includes the judge's identity | the spec (N4, stage 5) | done |
| S1 | Backlog: "Cached verdicts are never evicted" states the new key; "The index does not record the settings that shaped it" gains the full-config digest (Q1 (b)); "Phase 0 experiment scripts no longer find their judged stores" notes old stores are keyed by plain version | `docs/backlog.md` | done |
| S1 | Upgrading drops every cached verdict once (old rows miss and are re-judged; a check may hit the time budget) | `docs/guides/upgrading-yotadiff.md` step 5 (PR #30 review) | done |
| S1 | What the judge identity leaves out (request text, schema, allowed verdicts ride on `prompt_version`; aliases, snapshots); key is a JSON list | `docs/reference/configuration.md` "Versions" | done |
| S1 | Verdict cache keyed by name and judge settings | `docs/guides/changing-the-configuration.md` step 1 | done |
| S2 | `StatementNode.nodes`: the parser counts named nodes per statement; stored in the units JSON, `None` in older builds | pipeline reference (`Unit` row, `units` table) | done |
| S2 | `statement_windows` takes `size` and `whole` (experiments only; pipeline unchanged) | pipeline reference ("Statement windows") | done |
| S2 | New runner `experiments/hash_match.py` and log `2026-11-29-fragment-hash-match` | `experiments/README.md` ("Hash match") | done |
| S3 | New generator `experiments/fragment_inline.py` and dataset format `fragments-inline-v<N>` (no dataset yet) | `experiments/README.md` (Datasets) | done |
| S3 | PR #32 review: `calls_donor` narrowed, new `mentions_donor`, `planted`/`original` through closing braces, `method` key, `no_host`/`error` reasons documented, selection effect names the prompt | `experiments/README.md` (Datasets) | done |
| S4 | `fragment_inline`: donors may hold a sub-block (Q14 (b)); the whole pool is drawn; `--review` file (reason `review`); seeded `part` per case (`in_sample`, `labels`, `held_out`) and `parts` in the document | `experiments/README.md` (Datasets) | done |
| S4 | v1 not frozen (80 kept of 196); prompt v2 (copy in the function's own body), the run allows one uncopied statement (`GAP`, key `edited`), `whole_function` by span (Q15) | `experiments/README.md` (Datasets); logs `2026-11-29-fragment-inline-v1` and `-v2` | done |
| Close-out | Record of S1–S4 and the stop (Q16) | `docs/records/2026/2026-11-29-copy-judging.md`; records index regenerated | done |
| Close-out | The two High entries and "Prove copies by normalised hash" point at real copies from the sweep's step 1; hash measurement marked done with its result | `docs/backlog.md` | done |
| Close-out | Backlog lines below filed: "Copies nested in a closure", "Before building hash proof", "`fragment_inline` before it is run again" | `docs/backlog.md` | done |
| Close-out | `fragments-inline` README text links the record | `experiments/README.md` | done |
| Close-out | S1–S4 `done` rows re-read against the code (`Config.verdict_cache_version`, `StatementNode.nodes`, the runners); renames grepped in `docs/` and CLAUDE.md: no stale hit | — | none |
| Close-out | S5's retrieval-rule note (PR #32 point 2): S5 skipped; the README's "Selection effect" already names the prompt | — | none |
| Close-out | ADR candidates (S8: Q8 windows, Q11 hashing): S8 skipped, no decision taken; the backlog says hashing needs an ADR when built | — | none |

## Renames and removals

Old names that docs may still use. Close-out greps `docs/` and CLAUDE.md for each one.

| Session | Old name | New name, or "removed" |
|---|---|---|
| S1 | `Store.put_verdict`/`get_verdict` parameters `pair_fingerprint`, `config_version` | `verdict_key`, `cache_version` (the table's columns keep their names) |
| S1 | `cached_judged_check.attach(pairs, verdicts, version)` | `attach(pairs, verdicts, config)` |
| S3 | `reimplement._answer` | `reimplement.ask_answer` (and `files_by_module` split out of `generate`; no behaviour change) |

## For close-out

- **Record:** S3: the inline-fragment generator (Q3: LLM inlining; Q4: Claude reviews every kept case, the user spot-checks 10). One blind call per donor; token alignment with identifiers as one kind finds the copied run; rejections counted by reason. The donor pool is only 81 at the pinned commit (Q14 for S4).
- **Record:** S2: hash proof measured offline; feasible at runs of 4 statements with at least 20 named nodes (91% / 94.5% of eligible verbatim plants, no control hit, 0.425 other pairs a patch, 20/20 sampled hono collisions copies, but the evidence is mostly hono's mirrored adapters and 12 independent function pairs, 4 borderline). The parser now counts named nodes per statement (Q2: user chose a real node count over a token stand-in).
- **Record:** S1: the verdict cache now keys on the judge's identity (Q1 (a)); existing cached verdicts are re-judged once after the upgrade. Three suppress tests had looked verdicts up by the pair fingerprint rather than the verdict key, so they passed without testing the cache; fixed.
- **Backlog:**
  - S3 (PR #32 review, not acted on): `names_donor` tells a use of the donor's name from a property, key or local by the tokens beside it, a second copy of the test in `fragment_edits._renamed`; it still counts a method key (`{ name() {} }`) or a second declarator (`const a = 1, name = 2`) as a call. A walk of the syntax tree in `experiments/` would settle both, and give the comments `mentions_donor` reads from the gaps between tokens; that is a parser set-up outside the `Parser` port, so a design decision. `reimplement --limit 0` means no limit, where `fragment_inline` now refuses it.
  - S2 (review, not acted on because `ts_parser.py` and `hash_match.py` were hashed for the logged run): the node count walks the tree a second time and sorts every named node (`adapters/ts_parser.py` `_named_nodes`, `_node_count`), on every production parse, for a field only experiments read (measured in the PR #31 review: hono's 289 files parse in 1.36 s against 1.23 s, about 10%). Fold it into the `_tokens` walk (or push `reversed(children)` and drop the sort; loop a `range`, not a slice). If S8 builds hash proof: make `StatementNode.nodes` required behind a store schema bump instead of the four-field fallback (`sqlite_store.py` `_unit_from_json`), and split `prepare`'s normalise-and-fingerprint step from the F4 filter so callers need not lower `min_statements` to get fingerprints (`hash_match.hashed`).
  - S2 (PR #31 review), for a `hash_match` v2 if S8 wants one: count eligibility from the flat statements in the planted lines, not the dataset's `statements` (`hash_match._cell`); keep each pair's new and match locations so the cost can be broken down; pass `sets` through `summarise` or drop the parameter (`hash_match.run`). For S8: count collisions on a second, larger and less tidy repository before deciding Q11 (the log's Decision asks for it). Process: commit an experiment's Question and the script hashes before the run, so "written before" can be checked.
  - S2: runs come from a function's flat statements, so code in a callback that is not a unit has no runs (11 `partial-v1` plants); runs of sub-blocks would close it. For S8's hashing plan, not the backlog, unless S8 does not build hashing.
- **Backlog:** S4 (`/simplify`, not acted on: the script is hashed in the v2 log and no dataset was split by it): `fragment_inline.parts` is a second seeded stratified split beside `runner.sample` (largest-remainder quotas); if the generator is reused, move those quotas into `common` and call them from both. Minor: `parts` tally from `part.values()`, `run.planted` inline. Altitude: the freeze rule sits in the generator as an exception (`parts` raises under 120, so a short set is written only via the trial path); parts should be a step after `generate` with sizes passed in, `split` should not repeat `limit is None`, and `COUNT` should default to the pool's size. `/code-review` (real, not acted on for the same reason; the combination was never run): with `--limit` and `--review` together, review entries for donors outside the limit count as unknown and the run raises after its calls; check against the whole pool instead (`generate`, the `unknown` check). Design read: the run, whole-function and donor rules are not keyed by `--version` (v1's prompt now runs under v2's rules); README says an earlier version is rebuilt from its hashed script; gate the rules on version if the generator is reused.
- **Backlog:** S4: copies nested in a closure (a local function or callback holding the donor) are a real kind no set tests: v1's model wrote 71 of its 92 `short_run` answers that way or with a mid-run edit, and v2's prompt rules them out. A set of them needs a run over the closure's own statements (the parser's flat list holds a closure as one statement).
- **S5:** its retrieval rule should name the prompt as a cause of the upper bound (copies near-verbatim by instruction), not only the 5-statement floor (PR #32 review, point 2).
- **ADR candidates:** S8 (Q8 windows, Q11 hashing). S1 amended N4's key, but under the rule N4 already stated; no ADR needed (a guard, not a new decision).
