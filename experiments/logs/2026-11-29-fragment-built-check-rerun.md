# Fragment detection: the built window search, rerun on the vector cache

Does the window search still find what arm b found, now that `build_index` embeds through the
vector cache? A rerun of [2026-11-25-fragment-built-check](./2026-11-25-fragment-built-check.md),
which it does not correct. On branch `feat/phase1-readiness`, uncommitted, on top of `d1b0bf3`.
No judge calls.

## Question

Everything in this section was written before the run.

That entry's run (410 s, 472 of 472 cases agreeing) came before `c3c2e12`
(`feat(index): reuse cached vectors, and publish each build whole`), after which `build_index`
embeds every unit and window in batches through `VectorCache` rather than straight from the
embedder. Batches that are made up differently pad differently, so bf16 vectors may move. This
run asks whether the built path still passes A7 by D24's rule, and whether its scores are those
of the 2026-11-25 run.

**Arms.** *Built*: as in the 2026-11-25 entry, on the code of this branch, in a new data
directory (so the vector cache starts empty and the build fills it). *Logged*: arm b at 0.75
in union with v1, from the same two logged entries as before. The 2026-11-25 output
([v1.json](./runs/2026-11-25-fragment-built-check/v1.json)) is the second point of comparison.

**Rule.** The run **passes** if both hold:

1. **D24, as before.** Per case, the outcome (found, missed, excluded) agrees with the logged
   arm, or each disagreement has a named cause: a score within `NEAR` (5e-5) of 0.75, D22's
   pair reading, or another shown from the data. In the output, `unexplained` must be empty
   (or every case in it explained here) in both sets.
2. **Same as the last built run.** Every case's `v1` and `hit` on both sides equal the
   2026-11-25 output's, and wherever either run has a best right window, both do and their
   scores differ by at most `NEAR`. A difference larger than that, but which changes no
   outcome, is reported with its size and does not fail the run on its own if rule 1 holds;
   it is then the finding.

Reported, not decisive: the index size (units, windows), the cost table against the
2026-11-25 one, `differ`, `functions_only` and `controls_that_differ`.

**Dataset snapshot.** As the 2026-11-25 entry: hono `676c8f80fcafc49e6e74c847a8f0d9c44cc7faee`;
fragments-v1 (205) `996230dc54beccf66be2dbaf2bc8cdb1097a6c7742bcdcd0be3d5eb4e545b44e`,
fragments-v2 (267) `d809442bdd8dd7c123f9300649d312cfd25724fc0775291c42c52e66bc53b210`.

**Config.** `config/v1.toml` as a retrieval config, with `windows_enabled = true` and
`window_threshold = 0.75`, as before. The script stops unless the logged runs had the same
other fields.

**Frozen before the run** (sha256): `experiments/fragment_built_check.py`
`e9609a918c23a5b62da7f8919640b4f4f859f29465770547b51b13da00f91caa`,
`experiments/fragment_retrieval.py`
`333d94482273c1713e775e4b9bfe522af789679bef8c94c509365768d355d805`,
`experiments/fragment_edit_options.py`
`6642f26ceefcfc309eb4961d0e9624ab6d60a5a75a292b376bb5be6840e07894`,
`experiments/runner.py` `c968d9f1925097a204dc8e202c8beb533cce84d1e73e6b91ebd20e5e49821048`.

## Arms

The two of the Question, run by `experiments/fragment_built_check.py` (`experiments/README.md`,
"Fragment built check") on the same RTX 3050 Laptop (4 GB), Qwen3-Embedding-0.6B on the GPU in
bf16, in a new data directory (`.cache/experiments/fragments-v1/v1-retrieval-8fbed9c06a9d`, so the
vector cache started empty). One run; the four files of the Question were hashed before it and
not changed after. It took 393 s (wall), with the index build; the 2026-11-25 run took 410 s.

## Dataset snapshot

hono `v4.13.19` (`676c8f80`) and the two datasets of the Question; the script checked their hashes.
Each of the 472 cases ran with its plant and its control (944 patches).

## Config

As the Question has it; the output's `config` holds it in full. It differs from the 2026-11-25
output's only in `module_map = "fallback"`, a field added since (ADR-0012) that the window search
does not read, and from the logged runs' only in that field, `windows_enabled` and
`window_threshold`. The output (534 kB, not gzipped):
[runs/2026-11-29-fragment-built-check-rerun/v1.json](./runs/2026-11-29-fragment-built-check-rerun/v1.json).

## Metrics

**Checks.** A throwaway script that imports nothing of the repository compared the two outputs
case by case and side by side (`v1`, `hit`, `functions`, `window`, `added`, `added_s4d`) and
their `index_size`, `cost` and `agreement` blocks.

**Rule 1: agreement with the logged arm.**

| Set | Cases | Agree | `unexplained` | `outcomes` |
|---|---|---|---|---|
| fragments-v1 | 205 | 205 | none | found → found 172, missed → missed 33 |
| fragments-v2 | 267 | 267 | none | found → found 221, missed → missed 46 |

No case is excluded. `differ` and `functions_only` are empty in both sets. Both `agreement` blocks
equal the 2026-11-25 output's.

**Rule 2: against the 2026-11-25 run.** `v1`, `hit` and `functions` are the same on both sides of
all 472 cases, and a best right window exists on the same 438 sides (179 + 4 in fragments-v1,
250 + 5 in fragments-v2). Their scores are not all within `NEAR`:

| Best right window scores | Count |
|---|---|
| bit-identical | 234 of 438 |
| differ by at most 5e-5 | 274 of 438 |
| differ by more than 5e-5 | 164 of 438 |
| differ by more than 1e-3 | 54 of 438 |
| largest difference | 0.0067 (fragments-v2 f074-rename plant: 0.80067 → 0.79398) |

The median difference is 0 and the 90th percentile 0.0013. No score crossed 0.75. The nearest to
it now is fragments-v2 f099-rename_insert plant, 0.74897, a miss in both runs; f040-rename_insert,
the nearest last time (0.75098), is now 0.75120.

**Where the scores move.** The index vectors of the two runs, read from their (git-ignored) data
directories, the 2026-11-25 one being `v1-retrieval-ab32b1328778` (its config is this run's less
`module_map`): of 324 function, 737 block and 1687 window vectors, 216, 535 and 867 are
bit-identical; the rest differ, with cosine at least 0.99977, 0.99960 and 0.99930 to their old
selves. The ids are the same at each level, so the index holds the same units and windows with
slightly different vectors for about a third to a half of them. That is what embedding through
`VectorCache` in batches of a different make-up would do in bf16, but one run of each does not
show that the cache is the cause rather than run-to-run GPU nondeterminism. Diff-side vectors are
not stored, so whether they moved too is not known.

**Cost**, function pairs added per patch (means; the 2026-11-25 figure in brackets).

| Patches | Real | As S4d | S4d, logged |
|---|---|---|---|
| fragments-v1 plant (205) | 1.000 (1.010) | 0.585 (0.590) | – |
| fragments-v1 control (205) | 1.068 (1.073) | 0.610 (0.615) | 0.615 |
| fragments-v2 plant (267) | 1.011 (1.004) | 1.011 (1.004) | – |
| fragments-v2 control (267) | 1.502 (1.502) | 1.079 (1.079) | – |

Five patches' added pairs differ from the 2026-11-25 run, each by one wrong pair crossing 0.75:
three lost (fragments-v1 f177 plant, f194 plant, f195 control) and two gained (fragments-v2
f092-rename plant, f107-insert plant). So `controls_that_differ` now holds fragments-v1 f195: S4d
logged one added pair there (`method-not-allowed/index.ts:partOne` against
`css/common.ts:buildStyleString`) that this run does not add. Last time it was empty.

**Index size.** 1061 units and 1687 windows, 6.59 MiB of window vectors: as logged.

## Decision

**A7 still holds on the vector cache: pass.** Rule 1 holds (472 of 472 cases agree, nothing to
explain), and so does rule 2's decisive part: every outcome and every part of it (`v1`, window
hit) is the 2026-11-25 run's, on the same sides.

**The finding is the score drift.** 164 of 438 best right window scores differ from the last run
by more than `NEAR` (5e-5), up to 0.0067, because about half the index vectors are no longer
bit-identical. `NEAR` is the log's 4-place rounding, and D24 reads it that way; it is not a
run-to-run margin. On this setup a score within about 0.007 of a threshold (here 0.75) can land
on either side between two builds of the same commit and config. Nothing here sat that close, so
no outcome moved, but five patches' added wrong pairs did, and with them one fragments-v1 control
against S4d's log. A later check that compares built runs score by score should allow a margin of
that size, or compare against a build made the same way.

**Limits.** One run, one machine and model setup, the cases and repository of the 2026-11-25
entry. Nothing here calls the judge. Whether the cache or the GPU moved the vectors is not shown.
