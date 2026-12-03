---
kind: record
date: 2026-12-03
status: current
---

# Hash proof: equal statement-run hashes prove copies, built off by default

**Date:** 2026-12-03 · **Status:** done, on branch `feat/hash-proof` (PR #43);
[ADR-0017](../../decisions/0017-prove-copies-by-normalised-hash.md) accepted 2026-12-04, and
`config/v2.toml` the default of `scripts/review.py`
**Design:** [ADR-0017](../../decisions/0017-prove-copies-by-normalised-hash.md) and the
[spec](../../specifications/Yotamake-Diff-Driven-Similar-Function-Detection.md) ("Proven
copy", "Telling the judge the proof"). **Before it:** [copies in small
functions](./2026-12-03-copies-in-small-functions.md).

Short copies were lost twice: spec F4 never indexes functions under 5 statements, and `p1`
called the short copies it saw `intentional`, "too small to share". Lowering the floor to 4
found the copies but the judge set 12 of the 14 worth acting on aside. An equal normalised
hash proves copying without a cosine, reaches code under F4's floor, and is a fact the judge
can be given. The effort measured that first, then decided, then built it, behind a setting
that is off by default.

How it works now: the [pipeline reference](../../reference/diff-check-pipeline.md) (stage 2
"Hash proof", stage 4 "Hash pairs" and "A proven pair", stages 5 to 8, the Claude judge's
request, the findings schema, the SQLite store) and the
[configuration reference](../../reference/configuration.md) (`hash_min_nodes`,
`hash_max_pairs`, `p4`, `config/v2.toml`). This record holds what was measured, decided and
built, and what was assumed on the way.

## What was measured

Both measurements used public targets only (ADR-0014), and each committed its question, rule
and frozen script hashes before its run.

- **S1, yield and cost** ([log](../../../experiments/logs/2026-12-03-fragment-hash-proof-yield.md);
  pre-registration `3fecfab`, results `318d9a7`; no model call). New runner
  `experiments/hash_proof.py`: whole-unit hashes and runs of 4 statements (within units and
  over sub-blocks), at floors of 20, 30 and 40 named nodes, one pair a bucket, cost counted
  as the judge would get it. The rule passed with **runs at floor 30**: 12 of the 14 worth
  copies F4 drops, at 0.242, 0.063 and 0.089 hash pairs a patch on typeorm, mikro-orm and
  ionic-framework (bar 1.0 on each). Whole units failed yield at every floor (9 at 20, 7 at
  30); runs at 40 reached 4. Run yield is high by construction, as the set was harvested by
  equal runs. On hono every pair came from the control patches: one pair a bucket removes the
  adapter mirror's cost. Typeorm's own functions read as new pair with 0.738 others at run@30,
  from buckets of up to 41 functions, which sized the total cap. One control hit
  (typeorm-e000) at floors 20 and 30; the per-bucket pick sometimes named a group member, not
  the original (d047, d053).
- **S2, the judge told the proof** ([log](../../../experiments/logs/2026-12-03-judge-prompt-hash-proof.md);
  pre-registration `4275e70`, results `8c6fae1`). New runner `experiments/hash_proof_judge.py`,
  paired, every arm through `experiments/llm.py`, 3 calls a pair, majority verdict, on
  `fragments-real-v1`'s held-out two thirds: 97 of its 106 duplications have a run-hash proof
  at 20 nodes (58 worth, 39 not); 660 calls, all `claude-sonnet-5-5`, none retried. **The
  `told_strict` arm passed** (`p1`'s system text, a proof line in the request, `not_similar`
  ruled out for a verbatim proof): 30 of 58 worth pairs actionable against `p1`'s 17 (gained
  14, lost 1; 95% interval of the paired difference 0.104 to 0.333), and 2 not-worth pairs
  actionable against 1, exactly at the bar (typeorm-d067). With `not_similar` allowed the
  gain was inconclusive (22 against 17, interval −0.033 to 0.202). Slices: spec-F4 drops 5 of
  10 against 2; run@30 26 of 47 against 16; verbatim 15 of 19 against 7. Telling the proof
  moved calls mostly out of `not_similar`, not out of `intentional`: 28 of the 58 worth pairs
  are still not actionable.

## What was decided

[ADR-0017](../../decisions/0017-prove-copies-by-normalised-hash.md) (S3, Proposed, before any
product code): runs of 4 statements within units at 30 named nodes; a proof is `verbatim`
when the raw tokens are equal, else `renamed`; one pair a bucket and at most 3 a diff
function, largest run first (3 is the 95th percentile of typeorm's own functions read as new,
and no cap of 3, 5 or 10 cut a right pair in S1); `excluded`, the overlap rule, runs pairing
across levels, and a `modified` function not flagged for a copy its base had; the judge told
the proof as prompt `p4` with `p1`'s system text; a nullable cosine; a proven pair's
suppression keyed on location ids with no drift; off by default, and `config/v2.toml` made
once with the floor, the cap and `p4` together. The spec was amended to match (F2, F4, F10,
stages 2 and 4 to 8, the delivery rule, the finding object, "Proven copy", "Telling the judge
the proof" with the three templates' SHA-256 hashes).

Two later changes, both decided in the effort's main conversation under autopilot, for the
user to confirm with the ADR:

- **The bucket names an indexed original first (S7).** In S6's timed run on hono, two new
  copies of `mergePath` in one diff paired with each other, and the existing original was
  never named. The pick is now an indexed function before another diff function, then the
  same module, the most shared directories, path; ADR-0017 decision 6 and spec stage 4 were
  edited, and a test reproduces the case.
- **The verdict-cache key takes the proof form (S8).** A proven pair is asked no ranges and,
  under `p4`, told its proof, so its verdict must not be reused for the same units unproven,
  or proven in the other form. `verdict_key` adds the form for a proven pair; an unproven
  pair's key is unchanged, so v1 caches stay valid.

## What was built

One mother branch, `feat/hash-proof`, cut from `main` at `0e2f9eb`. S1 and S2's experiment
commits are on it (D16); everything else is uncommitted until the effort's review.

| Step | What |
|---|---|
| S0 | Analysis and plan, reviewed in PR #41 (closed unmerged) and again before approval |
| S1, S2 | The two measurements above; `statement_runs` takes `any_level`; `llm.make_ask` takes an effort; `sweep_judge.run_layer` takes a budget and `is_limit` counts only the CLI adapter's limit failures |
| S3 | ADR-0017 (Proposed), the spec amendment, the backlog rewritten (docs only) |
| S4 | `model/fingerprint.py`: `abstract_tokens` (moved from `prepare`), `tokens_fingerprint`, `raw_fingerprint`; `StatementRun`, `Unit.runs`, `Unit.hash_only`, `RUN_LENGTH` 4; `Config.hash_min_nodes` (0, off) and `hash_max_pairs` (3); `prepare` hashes runs before the F4 floor and keeps sub-floor units with a run as hash-only. Run hashes equal the S1 runner's (tested) |
| S5 | Store schema 5: a `hashes` table, `Store.runs_by_fingerprint`, node counts required by `publish_build`, nullable `suppressions` vectors; `model.with_vectors`; `build_index` stores hash-only units with their runs and does not embed them; `embed` skips them; the sweep is unchanged by them (A12) |
| S6 | `search` pairs equal runs: one store lookup, exclusions, overlap, the base rule, one a bucket, the cap, equal runs merged, folded into a cosine pair of the same units; `check` routes hash-only diff units past `embed`; a failing lookup fails open |
| S7 | `Finding.proof` and the JSON key `proof`; `Scores.embedding_cosine` is `float \| None` (`Scores.cosine` narrows); delivery by proof; merge prefers a proven pair; suppression by location ids; `align` passes proven pairs through and `judge` asks them for no ranges; the bucket pick above |
| S8 | Prompt `p4` (`p1`'s system text byte for byte; the frozen `told_strict` proof line, hash-checked; `not_similar` left out for a verbatim proof); `Proof.region`, `differs`, `reversed()`; the verdict-cache key above; `config/v2.toml` |
| Close-out | This record, the backlog, CLAUDE.md |

Tests: `tests/test_hash_proof.py` and `tests/test_hash_proof_judge.py` (the runners);
`test_prepare` (run hashes, hash-only units), `test_store` (schema 5, location columns),
`test_search` (A2 to A5, A8's base rule, the bucket pick, regions), `test_merge_emit`
(delivery, JSON, tie-break), `test_suppress`, `test_embed`, `test_align`, `test_judge` (no
ranges, cache key by form), `test_claude_judge` (`p4`, the template hashes, the request equal
to `told_strict`), `test_pipeline` (end to end, fail open, the pinned finding literal gaining
only `"proof": None`), `test_sweep_pipeline` (A12), `test_cli` (v2 pinned as v1 plus three).

## Runs against the built code

All on public targets, with stores and copies in the session scratchpad, not in the tree.

- **A11, time budget (S6).** hono v4.13.19, a test config of v1 plus `hash_min_nodes = 30`
  and `hash_max_pairs = 3`, CLI judge; a head commit adding a renamed and a verbatim copy of
  `mergePath` (both hash-only), a 5-statement near-copy and a comment edit: 10.7 s in all,
  5.5 s of it one judge call, 1 pair, 1 finding (`reuse_existing`, high). v1 on the same diff:
  5.0 s, no pair. The budget is 1800 s. The base index with proof on took 31 s and kept 32
  hash-only units.
- **A10, v1 unchanged (S7).** hono v4.13.19 copy, a head commit with a renamed copy of
  `utils/url.ts`, a copy of `utils/body.ts` and a modified `cookie.ts` function; the real
  TypeScript parser, fake embedder, index and store, a deterministic fake judge,
  `config/v1.toml`. The code at `HEAD` and the working tree gave the same 234 findings, every
  field equal, with only `"proof": null` added after `scores`; the same with `reuse_existing`
  and `extract_shared` enabled (142 log, 92 escalate).
- **`scripts/review.py` under v2 (S8).** A scratch git fixture, the real TypeScript parser,
  the real `p4` adapter with a canned answer, a fake embedder named as v2's model: the
  renamed proof line was sent (`sum` -> `total`, `250` -> `100`), and the finding carried
  `proof` `{renamed, 1}`, a `null` cosine and source `"proof"`.

**D9, the store's size cost (S5).** At floor 30 under v1's other settings, a build's `units`
and `hashes` take 9.3 MB on hono v4.13.19 against 7.7 MB off (32 hash-only units, 3871 runs)
and 41.2 MB on typeorm 1.1.3 against 33.3 MB (149 hash-only, 15177 runs): about a fifth more,
mostly the `hashes` table and its index; the hash-only units themselves are 0.2 and 0.9 MB.

## Things a later reader should know

- **Ten experiment scripts were edited after their logs froze their hashes.** S7 made the
  cosine optional, and `align_grid`, `cached_judged_check`, `floor_judged`,
  `fragment_options`, `fragment_retrieval`, `judge_check`, `prompt_check`, `runner`,
  `sweep_judge` and `threshold_sweep` each took a one-token swap from `embedding_cosine` to
  `Scores.cosine`. No behaviour changed on cosine pairs and no log was edited. A rerun of a
  pinned log uses the script at that log's commit, where the hash matches.
- **The 4-to-5 migration drops old builds.** It removes every build holding a statement
  stored without a node count, with its units (derived data, as the 3-to-4 migration did
  under ADR-0009). Their index files stay on disk until the next `yotadiff index`, and a
  check against such a base fails open until it is indexed again.
- **Node counts are required by the store, not the model.** `StatementNode.nodes` stays
  `int | None`, since experiments and tests build units without counts; `publish_build`
  refuses a statement without one.
- **`config/v2.toml` was not the default when the build finished.** On 2026-12-04 the user
  made it `scripts/review.py`'s default (see "Accepted and rolled out"). The CLI without
  `--config` still uses the built-in `v0`.
- **A base whose only kept units are hash-only has nothing to index**, so a tiny repository
  is not checked (S5's rule; the backlog entry on such bases).
- **A run's range can stop short of its last statement's body** when that statement is
  compound, since a statement node's lines are its header's.

## Decisions taken along the way

Three answers were the user's: the setup (D10: committed for PR #41's review, then local),
approval with autopilot (D15), and committing S1 and S2's pre-registration and results on the
mother branch (D16). Under autopilot every other question took its recommendation
(`assumed`), all on 2026-12-03:

- **D1, scope:** runs within units, by S1's rule (whole units reached 9 of 14, under 10).
- **D2, floor:** named nodes plus a run length of 4; the highest passing of 20, 30, 40: 30.
- **D3, what the judge is told:** a proof line in the request, `p1`'s system text unchanged;
  verbatim "identical token for token", renamed "identical after identifiers and literals are
  abstracted" with the differing ones named; the matched lines; size alone no reason for
  `intentional`.
- **D4, the rules:** S1 at least 10 of the 14 worth copies and under 1.0 pairs a patch on each
  of three repositories; S2 paired, with the 95% interval above 0 and at most 1 more not-worth
  pair actionable.
- **D5, repositories:** typeorm, mikro-orm, ionic-framework, hono beside them; mirrors in.
- **D6, labels:** no new labelling; fragments-real-v1's held-out two thirds, with the slices
  runs would add reported apart.
- **D7, cosine:** optional, `None` for a hash-only unit; merge by proof, then width, then
  cosine; no embedding on the fly.
- **D8, `not_similar` for verbatim:** both forms tested; S2 picked ruling it out.
- **D9, hash-only units stored whole**, hashes in their own table, one row a run.
- **D11, cap:** one pair a bucket and a total of 3 a diff function (the value set in S3).
- **D12, suppression:** keyed on location ids, no drift, nullable vectors.
- **D13, base rule:** a `modified` function is not flagged for a copy its base version had.
- **D14, levels:** runs pair across levels; pairs are function to function.
- The S7 bucket pick and the S8 verdict-cache key, above.

**Accepted and rolled out (2026-12-04).** At the review of PR #43 the user accepted
ADR-0017, confirmed every `assumed` answer above (D1 to D9, D11 to D14) together with the S7
bucket pick and the S8 verdict-cache key, and made `config/v2.toml` the configuration
`scripts/review.py` runs by default. The guides and the README now run v2. After the merge the
findings' readers were checked: the Yotamake plugin reads none, and `scripts/review.py`, the
one reader, reads none of the fields v2 changes.

**Changed at PR #43's review (2026-12-04).** The review found the proof region spanning
every equal run at the largest run's line offset, first start to last end, whether the runs
touched or not, so two equal runs with different code between them could be told as one
region "identical token for token", with `not_similar` ruled out. The region is now the
stretch of overlapping equal runs holding the largest run, and its form is that stretch's.
The rest of the review was taken up too: a proven pair's ranges drop a stretch inside
another's new-side lines; the cap and its invariant are worded as pairs made for each diff
function; `Config` refuses hash proof under a prompt that does not tell it
(`PROOF_TELLING_PROMPTS`); a proven pair is keyed on locations only when its two
fingerprints are equal. ADR-0017 carries an amendment note.

S2 built its proof regions the same way (`proof_of` in `experiments/hash_proof_judge.py`).
Each of its 148 items was checked after the review: its runs were recomputed from the unit
code `items.json` stores (floor 20, `config/v1.toml`), and its told region compared with the
stretches of equal runs at its offset. **None of the 97 held-out items** (26 verbatim, 71
renamed) had a region spanning disjoint runs, so no held-out pair was told a false fact and
S2's result, scored on the held-out part only, stands as logged. One of the 51 development
items did (`typeorm-d016`, verbatim, two stretches), but the lines between its two runs were
token-identical too, so even its told fact was true. The S2 log is unchanged.

## Changes from the plan

- **A13 partly met by design.** Under local autopilot the spec change and ADR-0017 land in the
  effort's one commit, not merged before S4, and the ADR stays Proposed until the user accepts
  it. `config/v2.toml` first appears in S8, with the floor, the cap and `p4` together.
- The port method is `runs_by_fingerprint` (ADR-0017's term), not the plan's
  `spans_by_fingerprint`.
- S6 used an interim cosine of −1.0 for a proven pair with a hash-only unit, because the
  optional cosine broke 32 type checks in 12 experiment files; S7 replaced it with `None`.
- Asking a proven pair for no ranges moved from S8 to S7; `matched_ranges_source` `"proof"`
  goes beyond A6's list, following from A7.
- S2's log lists the script hashes where it meant the request templates' hashes; the
  templates are quoted word for word there and the script is frozen, so S3 computed the three
  template hashes from it and put them in the ADR and the spec.
- S1, S2 and S5 to S8 each ran over the 400-line session guide (S1 and S2 mostly log text
  and outputs, the build sessions mostly tests); none was split.

## What is left

- The 28 worth proven copies still set aside —
  [backlog entry](../../backlog.md#proven-worth-copies-still-set-aside-as-intentional)
- Narrower ranges when a cosine pair is also proven —
  [backlog entry](../../backlog.md#narrower-ranges-for-proven-cosine-pairs)
- Node counts required by the store, not the model —
  [backlog entry](../../backlog.md#node-counts-are-required-by-the-store-not-the-model)
- The sweep's copy layer told its proof —
  [backlog entry](../../backlog.md#the-sweeps-copy-layer-is-not-told-its-proof)
- Whole-unit hashes, D1's untaken arm —
  [backlog entry](../../backlog.md#whole-unit-hashes)
- The parser's node-count walk and the floor runners —
  [backlog entry](../../backlog.md#left-by-the-hash-proof-build)
