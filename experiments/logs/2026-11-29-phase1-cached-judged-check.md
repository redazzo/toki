# Phase 1: judged findings on a cached index

Do the judged findings at v1's cut stay the same when the index is built through the vector
cache? [ADR-0009](../../docs/decisions/0009-vector-cache-and-build-scoped-index.md) accepted
batch noise on retrieval figures alone; this measures its effect on findings (backlog, "Judged
findings on cached vectors are not measured"). On branch `feat/phase1-readiness`, uncommitted,
on top of `d1b0bf3`. It reads the threshold rows of
[2026-11-23-phase1-thresholds-and-judge](./2026-11-23-phase1-thresholds-and-judge.md), which it
does not correct.

## Question

Everything in this section was written before the run.

The `embedding_threshold = 0.65` rows of the 2026-11-23 entry (reimpl-v1 28 hits / 32 flags,
reimpl-v2 27 / 36, partial-v1 23 / 25) are the v1-equivalent judged figures: logged verdicts
replayed through stages 7 and 8 on the pairs a retrieval run of `e1-original-none` handed the
judge, at or over 0.65. That index was built before the vector cache. Since then a build reads
the raw vectors of texts an earlier build embedded from the store, and a vector depends a
little on the batch it was embedded in. The
[fragment built check rerun](./2026-11-29-fragment-built-check-rerun.md) also showed that two
builds of one commit and config are not bit-identical even without a warm cache (scores up to
0.0067 apart), so a cached build has to be judged against a fresh build made the same way, not
against the old log alone.

**Arms.** Both build the pinned base in a new data directory, under `e1-original-none`'s
retrieval config, with the code of this branch:

- *fresh*: the vector cache starts empty, so every text is embedded by this build;
- *cached*: first the commit 100 commits before the base is built into the same directory
  (fetched from the target's URL into the scratch clone), under the same config version, so
  the base build reads every text the two commits share from the cache and embeds only the
  rest. The 2026-11-25 measurements found 179 of 1002 texts not in that commit, so most
  vectors come from batches made up for another commit.

Each arm's retrieval run lists the pairs search hands the judge on the sampled cases (as
`e2_verdicts.captured_pairs`). Pairs under 0.65 are dropped, as stage 4 drops them under v1.
Every other pair gets its logged verdict from that set's `e1-original-none` judged store (by
`verdict_key`, read from a copy of the store so it is not migrated), or, if it has none, one
fresh verdict from the CLI judge (`e1-original-none`'s model, prompt and effort), shared by
both arms. Stages 7 and 8 then run on each case as in `threshold_sweep.replay`. The script stops
before any judge call if more than 100 pairs need a fresh verdict (D6 expected few or none).

**Rule.** With `DRIFT = 0.01` (about 1.5 times the largest difference two builds of one commit
have shown: 0.0065 cached against fresh in the 2026-11-25 measurements, 0.0067 between two fresh
builds in the rerun above), the cached index **passes** if both hold:

1. **Same findings as the fresh arm.** Per case, the cached arm's hit and its actionable findings
   (new unit, match unit, verdict) equal the fresh arm's, or each case that differs is explained:
   every pair at or over 0.65 in one arm and not in the other lies within `DRIFT` of 0.65 in both
   arms, or, where the other arm's search did not hand it to the judge, its cosine is at most
   `DRIFT` above the lowest cosine that arm handed the judge for the same new unit (the `top_k`
   edge). In the output, `unexplained` is empty on all three sets.
2. **Drift as assumed.** Over the pairs both arms handed the judge, no cosine differs between the
   arms by more than `DRIFT`. A larger difference fails the run even if rule 1 holds: the margin
   was then wrong.

Reported, not decisive: each arm's hits, flags, precision and pairs at or over 0.65 beside the
2026-11-23 row, and the cases the log hit that an arm misses (or the reverse). A difference from
the log that both arms share is rebuild drift (the code and its batching changed since the log),
not the cache; it bears on how far a phase 0 figure can be compared with a new build.

**Decision it makes.** Pass: ADR-0009's acceptance of batch noise extends to judged findings at
v1, and the backlog entry closes with no change. Fail: a backlog entry for what moved, with this
entry's cases.

**Dataset snapshot.** hono `v4.13.19` (`676c8f80fcafc49e6e74c847a8f0d9c44cc7faee`);
`experiments/datasets/reimpl-v1/dataset.json`
(`dd155f0719ead54221053cd7106a9cc51747c7f090db622a5a73ff908f7cddd6`), `reimpl-v2`
(`e6827876d70a133b23c2fe3515ef345d2734e45e96bc3c165d9ca2685649bd97`), `partial-v1`
(`769ea9aeda6e59347d714a564c7bcefb8820445e90546cc541dedde94c7e1c71`), each on
`--sample 30 --seed 20261121`, the cases of the 2026-11-23 entry.

**Config.** `experiments/configs/e1-original-none.toml` (the config of the logged verdicts), as
`runner.retrieval_config` for the retrieval runs; the 0.65 cut is v1's `embedding_threshold`,
applied as the 2026-11-23 replay applied it. The output's `config` holds it in full. The judged
stores are read from `.cache/experiments/<set>/e1-original-none-d02bc1d8a153`, whose recorded
settings the script checks against this config (fields added to `Config` since have moved the
default directory's hash).

**Frozen before the run** (sha256): `experiments/cached_judged_check.py`
`0ae1f8e9e9e6552727a9c9ebe2b1f56498a443bc10e0079dd7249df8193ce8ca`,
`experiments/align_grid.py` `9cab419019b02f47adf5dda0e29bc31fa48541e63bec8522d6b5223d588ef6bb`,
`experiments/runner.py` `c968d9f1925097a204dc8e202c8beb533cce84d1e73e6b91ebd20e5e49821048`,
`experiments/e2_verdicts.py` `1f39b42d96d4269d7677782db511e785023f3f3d89c4a4febec36cf44d76b7ec`,
`experiments/threshold_sweep.py`
`f6552c1dce77aac0ff7898f2568cf8d68ac544157c335e65c288470d452904b1`.

## Arms

The two of the Question, run once by `experiments/cached_judged_check.py` (`experiments/README.md`,
"Phase-1 settings") on the RTX 3050 Laptop (4 GB), Qwen3-Embedding-0.6B on the GPU in bf16, both
data directories new (in a temporary directory, not kept). The five files of the Question were
hashed before the run and not changed after. It took 121 s (wall), with the three builds.

| Build | Commit | Units (functions / blocks) | Read from the cache | Embedded | Time |
|---|---|---|---|---|---|
| fresh: base | `676c8f80` | 324 / 737 | 0 | 1002 | 25.1 s |
| cached: seed (`--back 100`) | `1c6e060d` | 308 / 720 | 0 | 973 | 24.8 s |
| cached: base | `676c8f80` | 324 / 737 | 823 | 179 | 9.8 s |

So 823 of the base's 1002 texts kept vectors embedded in the seed commit's batches, as the
2026-11-25 measurements predicted (179 not in that commit).

## Dataset snapshot

As the Question has it; 30 sampled cases per set, 90 in all, none failed open in either arm.

## Config

As the Question has it; the output's `config` is `e1-original-none` in full, and the script found
every setting the three judged stores recorded equal to it. Two pairs over the cut had no logged
verdict and were judged afresh through the CLI judge (`claude-sonnet-5-5`, `p1`, `medium`): both
`not_similar`. The output (143 kB):
[runs/2026-11-29-phase1-cached-judged-check/check.json](./runs/2026-11-29-phase1-cached-judged-check/check.json).

## Metrics

**At the 0.65 cut**, hits of 30 / actionable flags / precision / pairs at or over the cut:

| Set | Log (2026-11-23) | fresh | cached |
|---|---|---|---|
| reimpl-v1 | 28 / 32 / 0.875 / 527 | 28 / 32 / 0.875 / 526 | 28 / 32 / 0.875 / 528 |
| reimpl-v2 | 27 / 36 / 0.833 / 294 | 27 / 36 / 0.833 / 295 | 27 / 36 / 0.833 / 295 |
| partial-v1 | 23 / 25 / 0.960 / 578 | 23 / 25 / 0.960 / 577 | 23 / 25 / 0.960 / 577 |

Both arms hit exactly the cases the logged runs hit, on every set (`lost_from_log` and
`gained_on_log` empty).

**Rule 1: same findings.** All 90 cases give the same hit and the same actionable findings in
both arms (`cases_differ` 0 on each set; `unexplained` empty). Four cases have a pair over the
cut in one arm only, none of which changes a finding:

- reimpl-v1 r022 and r100: one pair each crosses the cut, 0.64880 → 0.65019 and
  0.64945 → 0.65010 (fresh → cached), within `DRIFT` of 0.65 in both arms;
- reimpl-v1 r035 and partial-v1 p010: the tenth candidate of one block swaps between the arms
  (0.66699 against 0.66648; 0.69568 against 0.69615), the `top_k` edge. The two pairs only the
  cached arm handed the judge are the two the log had never judged; both came back
  `not_similar`.

**Rule 2: drift.** Over the pairs both arms handed the judge (1108, 988 and 1071 by set), the
largest cosine difference is 0.0042, 0.0036 and 0.0056; none exceeds `DRIFT` (0.01). 238, 214 and
231 of them (about 21%) differ by more than 5e-5. Each set has 2 or 3 pairs per arm that the
other arm's search did not hand the judge, all at the `top_k` edge.

## Decision

**Pass: the cached index gives v1's judged findings.** Rule 1 holds (every case's findings equal
the fresh arm's; the four cases with a pair on one side only change nothing and are explained),
and so does rule 2 (largest drift 0.0056, under 0.01). Both arms also reproduce the 2026-11-23
0.65 rows exactly, hit for hit, so neither the cache nor the rebuild drift since phase 0 moves
a judged figure on these 90 cases. ADR-0009's acceptance of batch noise extends to judged
findings at v1; the backlog entry closes with no change.

**What it does show.** Cached and fresh vectors differ by up to about 0.006 in cosine, the size
of the drift between two fresh builds (0.0067 in the fragment rerun), and that is enough to move
pairs across 0.65 and across the tenth place: here 2 to 3 pairs per set of about 1000, none of
them changing a finding. A pair
within about 0.006 of the cut can land either way between two builds; a result that rests on
such a pair (as the 2026-11-23 cut rests on reimpl-v2 r046 at 0.668, 0.018 above it) is safe
only by that margin.

**Limits.** One run, one seed commit (100 back), one machine, the 90 sampled cases and logged
verdicts of the 2026-11-23 entry; verdicts were reused, so this says nothing about judge noise.
The transform is `none`, so a seed build fitting the transform under another commit was not
tested. Whether the cache or the GPU moves a vector is still not separated: this compares the
cached build with a fresh one, not two fresh ones.
