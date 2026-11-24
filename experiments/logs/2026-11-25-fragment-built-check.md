# Fragment detection: the built window search against arm b

Does the window search as built find what arm b found? On branch `feat/fragment-detection`,
uncommitted, on top of `5a9e799`. No judge calls.

## Question

The spec's A7, checked by D24. Everything in this section was written before any run of the
datasets. A smoke run of two cases (f205, f183-rename_insert) came first; it changed nothing here.

**Arms.** *Built*: `build_index`, `search` and `search_windows`, composed as `pipeline.check` does.
*Logged*: arm b at 0.75 in union with v1, from the per-case rows of `2026-11-24-fragment-edits`
(fragments-v2) and `2026-11-24-fragment-options` (fragments-v1).

**Rule (D24).** Per case, compare the outcome (found, missed, excluded). **Pass** if every case
agrees, or each disagreement has a named cause: a score within 5e-5 of 0.75, D22's pair reading,
or another shown from the data. The script names only rounding.

**Readings.**

1. S4d ran arm b on fragments-v2 only. Its fragments-v1 figures reuse the rows of the earlier
   run (S4b), so those are compared, for all 205 cases and not only S4d's 60.
2. A case's outcome is S4d's: its window must overlap the plant and the original, and v1's right
   pair counts too. The built scores are not rounded; the logged ones are, to 4 places. The looser
   right *function pair*, all that stage 4 hands on, is reported (`functions_only`), not decisive.
3. The script stops if the functions of the window hits are not those of the pairs handed on.
4. D22's reading cannot change an outcome, only the cost. Cost is per patch, as D22 reads it and as
   S4d did. S4d logged it per patch for fragments-v1's controls only; those are compared pair by
   pair. Its mean of 0.306 covers 540 patches, 335 of which this check does not run.
5. Cases that agree in outcome but not in its parts (v1, window) are listed, not decisive.

**Dataset snapshot.** hono `676c8f80fcafc49e6e74c847a8f0d9c44cc7faee`; sha256 of `dataset.json`:
fragments-v1 (205) `996230dc54beccf66be2dbaf2bc8cdb1097a6c7742bcdcd0be3d5eb4e545b44e`, fragments-v2
(267) `d809442bdd8dd7c123f9300649d312cfd25724fc0775291c42c52e66bc53b210`.

**Config.** `config/v1.toml` as a retrieval config, with `windows_enabled = true` and
`window_threshold = 0.75`. The script stops unless the logged runs had the same other fields.

## Arms

The two of the Question, run by `experiments/fragment_built_check.py` (`experiments/README.md`,
"Fragment built check") on an RTX 3050 Laptop (4 GB), Qwen3-Embedding-0.6B on the GPU in bf16.
One run; the script was frozen (hashed) before it and not changed after. It took 410 s, with
the index build.

## Dataset snapshot

hono `v4.13.19` and the two datasets of the Question; their hashes were checked against it.
Each of the 472 cases ran with its plant and its control (944 patches). The `fragments-v2`
controls are their bases' controls again, so they are not new evidence.

## Config

As the Question has it; the output's `config` holds it in full, and differs from the logged runs'
only in `windows_enabled` and `window_threshold`. The output (534 kB, not gzipped):
[runs/2026-11-25-fragment-built-check/v1.json](./runs/2026-11-25-fragment-built-check/v1.json).

## Metrics

**Checks.** A throwaway script that imports nothing of the repository recomputed, from the raw rows
of the three outputs, every case's outcome, v1 and window hit on both sides, the cost means and
the controls compared pair by pair: no difference.

**Agreement.**

| Set | Cases | Agree | `unexplained` | `outcomes` |
|---|---|---|---|---|
| fragments-v1 | 205 | 205 | none | found → found 172, missed → missed 33 |
| fragments-v2 | 267 | 267 | none | found → found 221, missed → missed 46 |

No case is excluded in either. There are no disagreements, so no cause had to be named. `differ` is
empty in both sets, so v1 and the window hit also agree on each side of every case.
`functions_only` is empty in both.

By edit kind (`fragments-v2`) the built search finds, in union with v1 and by windows alone, S4d's
arm b figures: rename 45 and 43 of 51, literal 44 and 43 of 47, insert 53 and 53 of 58, delete
51 and 50 of 60, rename_insert 28 and 26 of 51.

**Scores.** A best right window exists on the same sides in both runs (179 plants of fragments-v1,
250 of fragments-v2, and 4 and 5 controls). Built and logged differ by under 5e-5 on all 438, which
is the log's rounding. No built score is within 5e-5 of 0.75; the nearest is f040-rename_insert
(0.75098, logged 0.7510). So the rounding cause was not needed.

**Cost**, function pairs added per patch. *Real* is D22's reading: pairs v1 has no function pair
of. *As S4d* leaves out those v1 has a block pair of.

| Patches | Real, mean (median / p90 / max) | As S4d, mean (median / p90 / max) | S4d, logged |
|---|---|---|---|
| fragments-v1 plant (205) | 1.010 (1 / 2 / 8) | 0.590 (0 / 2 / 4) | – |
| fragments-v1 control (205) | 1.073 (1 / 3 / 6) | 0.615 (0 / 2 / 4) | 0.615 |
| fragments-v2 plant (267) | 1.004 (1 / 2 / 4) | 1.004 (1 / 2 / 4) | – |
| fragments-v2 control (267) | 1.502 (1 / 3.4 / 6) | 1.079 (1 / 2 / 4) | – |
| all 540 logged patches | not run | not run | 0.306 |

`controls_that_differ` is empty: on all 205 fragments-v1 controls (86 with an added pair) the added
pairs, read as S4d did, are the logged ones, pair by pair.

**Index size.** 1061 units and 1687 windows, 6.59 MiB of window vectors: the logged figures.

## Decision

**A7 holds by D24's rule: pass.** All 472 cases agree (205 of 205, 267 of 267), with nothing to explain.

**What the real cost says next to 0.306.** 0.306 is S4d's count over 540 patches, and a lower bound
on what the built search adds there, since S4d dropped a function pair wherever v1 had a block pair
of the same functions (D22). On the 205 of them that this check runs, the fragments-v1 controls,
the same count is 0.615 in both runs and the real one is 1.073 (220 pairs against 126). The other
335 (reimpl-v1, reimpl-v2 and partial-v1: 0.076, 0.137 and 0.140 as S4d) have no real reading. The
real mean over 540 is therefore at least (220 + 39) / 540 = 0.480, and unknown above that. The
extra pairs are ones for which v1 already puts forward a block pair. They are pairs, not judge
calls. Whether this is acceptable is not decided here.

**Limits.** This shows that the built path finds what the arm found, not that windows are worth it:
the cases, repository and limits are those of the two logged entries. The patches are planted copies,
so their cost includes right pairs (a plant's own, and a control's planted donor) and is not that of
an ordinary diff. Both runs used one machine and model setup. Nothing here calls the judge.
