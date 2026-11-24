# Fragment detection: option comparison on fragments-v1

Which way of finding copied fragments is worth building? On branch `feat/fragment-detection`,
on top of `089b53a`. No judge calls.

## Question

Gate 1 said go on (`2026-11-24-fragment-retrieval-baseline`). This entry compares the options
on retrieval and cost (Gate 2). Everything in this section was written before the first run.

**Arms**, each added to v1's own search (`config/v1.toml`). A window is 5 consecutive
statements of a function; a function of 5 or fewer gives none.

- **a**: windows of the checked functions (stride 1) that share a line with the diff, against
  the existing index: top 10 functions and top 10 blocks each. No index change.
- **b**: the same windows against an index of windows (stride 2), top 10.
- **c10**, **c50**: stage 6 before the cut, on each modified function and its top 10 or 50
  functions by cosine (E3's tau 0.7, gaps 1.0/0.5). The cut is on the normalised score.
- **d**: the same diff windows against index windows (stride 1) of equal normalised code. A
  reference, not eligible.

**Survival** is Fragment retrieval's (found / cases whose control is not found), over cases of
5+ statements, in D8's readings (i) all and (ii) `sub_blocks` 0 and both split parts checked.
(ii) decides. A pair counts within its arm's top k and at or above its cut.

**Cost** is the distinct (new function, match function) pairs an arm adds to v1's, per patch,
over 205 `fragments-v1` controls and every case of `reimpl-v1`, `reimpl-v2` and `partial-v1`.

**Rule (Gate 2, D4 and D11).** An arm's operating cut is the lowest of its grid (0.5 to 0.95 by
0.05; c from 0.3; d only 1.0) whose median cost over all patches is at most 5; the arm is
compared there, by (ii) with v1's pairs. The best arm wins, but `a` if it is within 5 points
(inclusive). **None**, which ends the effort without building, if the best is under 50% or no
arm has a cut. The point estimate decides; the 95% Wilson interval is reported.

**Readings**, as the script has them:

1. Statements are stage 1's flat list: a compound header is one, and nested ones count.
2. An index function's last statement is in no stride-2 window when its count is even.
3. A window is embedded as its original code, indent kept, with v1's transform.
4. Diff windows meet the index only, not the diff's other units; c's lists include those.
5. Ids stage 1 excludes, and their functions' windows, leave before ranking.
6. c keeps the cosine's order and top k; the alignment only rescores. Added functions and
   blocks are not aligned.
7. A window or block counts as its function in the cost, at the best score of the merged pairs.
8. v1's pairs are those at its own cuts (0.65, top 10), merged the same way.
9. A case is excluded if the arm's control pairs or v1's survive (the union), so `n` can differ.
10. A hit needs its window to overlap the plant, not to lie inside it.
11. Scores are rounded to 4 places and every cut is inclusive; p90 is the nearest rank.
12. A tie goes to the earlier of a, b, c10, c50. The other sets' cases are all run, unsampled.

Readings 13 and 14 were written after a failed run that produced no output: it stopped on
partial-v1 p027, where two byte-identical functions tie across rank 10. Nobody saw a result.

13. Between the offline cuts and a real search, a swap of one unit's pairs for as many of the
    same 5-decimal cosine, the last kept in its full list, is a tie, not an error; the output
    counts and names those patches. Which tied pair survives is arbitrary.
14. The cost sets are named by directory, since both reimpl sets are named `reimpl`.

**Known leniencies** (D13), reported beside the gate: the pooled median counts patches whose
functions are too small for windows as 0, so per-set medians and p90 are shown; c counts the
right function pair as found whatever its matched range; a control's own planted donor counts
as a cost.

## Arms

The six of the Question, run by `experiments/fragment_options.py` (`experiments/README.md`,
"Fragment options") on an RTX 3050 Laptop (4 GB), Qwen3-Embedding-0.6B on the GPU in bf16. An
earlier run stopped on partial-v1 p027 and wrote nothing (readings 13 and 14); this is the
first run with a result.

## Dataset snapshot

hono `v4.13.19` (`676c8f80fcafc49e6e74c847a8f0d9c44cc7faee`). `fragments-v1` (205 cases, each
with its control; survival uses the 165 of 5+ statements, 60 of them in reading (ii)), and for
the cost `reimpl-v1` (118), `reimpl-v2` (117) and `partial-v1` (100): 540 patches.

## Config

`config/v1.toml` as a retrieval config; the full config and the arms' settings are the output's
`config` and `settings`. The output is 7.7 MB, so it is committed whole but gzipped (342 kB):
[runs/2026-11-24-fragment-options/v1.json.gz](./runs/2026-11-24-fragment-options/v1.json.gz).

## Metrics

**Checks.** v1 alone gives the baseline's totals: 10/60 in (ii), 108/165 in (i), and every
case's right pairs (id, match, cosine, rank) are the baseline's, plant and control. A throwaway
script that imports nothing of the repository recomputed, from the raw rows, every count,
interval, median and p90 of the summary, the operating cuts and the gate: no difference.

**Index size.** Today 1061 units. Arm b adds 1687 windows (6.59 MiB of vectors), d 3244 fingerprints
(no vectors); a and c add none. F5's estimate for b was 1841. The 154 fewer are exactly the
154 functions whose statement count is even: stride 2 leaves out their last window (reading 2),
which F5 seems to have counted. Both counts of functions over 5 statements are 284, and d's 3244 equals F5's stride 1.

**Ties.** The offline check allowed a tie in 1 patch of 745, `partial-v1 p027` (cost only; in no
survival row). A separate throwaway run ranked the cases of 5+ statements, plant and control, to
60 deep for v1, a and b, and the order c takes: a right pair tied (to 5 decimals) across a
top-k boundary 84 times, counting each cut it was checked at, but no case, in (ii) or (i), changes between found and missed on any of them, at the v1 and
operating cuts or at no cut. Other cuts of the grid were not checked.

### At the operating cuts

**Union** is with v1's own pairs, **alone** without. A cell is found / cases not excluded, the
excluded in brackets when there are any, then survival and its interval. Added pairs are over
540 patches.

| Arm | Cut | (ii) union, decides | (ii) alone | (i) union | (i) alone | Added median | Added p90 |
|---|---|---|---|---|---|---|---|
| v1 | 0.65 | 10/60 = 0.167, 0.093–0.280 | same | 108/165 = 0.655, 0.579–0.723 | same | – | – |
| a | 0.55 | 58/60 = 0.967, 0.886–0.991 | 57/60 = 0.950, 0.863–0.983 | 155/164 (1) = 0.945, 0.899–0.971 | 146/164 (1) = 0.890, 0.833–0.929 | 4 | 13 |
| b | 0.5 | 56/60 = 0.933, 0.841–0.974 | 55/60 = 0.917, 0.819–0.964 | 153/164 (1) = 0.933, 0.884–0.962 | 142/164 (1) = 0.866, 0.805–0.910 | 5 | 12 |
| c10 | 0.3 | 24/60 = 0.400, 0.286–0.526 | 19/60 = 0.317, 0.213–0.442 | 122/165 = 0.739, 0.668–0.800 | 37/165 = 0.224, 0.167–0.294 | 0 | 0 |
| c50 | 0.3 | 41/60 = 0.683, 0.558–0.787 | 36/60 = 0.600, 0.474–0.714 | 139/165 = 0.842, 0.779–0.890 | 71/165 = 0.430, 0.357–0.507 | 0 | 0 |
| d (reference) | 1.0 | 56/60 = 0.933, 0.841–0.974 | 55/60 = 0.917, 0.819–0.964 | 154/165 = 0.933, 0.885–0.962 | 143/165 = 0.867, 0.806–0.910 | 0 | 0 |

Added pairs by set, median / p90:

| Arm | fragments-v1 controls (205) | reimpl-v1 (118) | reimpl-v2 (117) | partial-v1 (100) |
|---|---|---|---|---|
| a | 5 / 13 | 4 / 14 | 3 / 14 | 3 / 10 |
| b | 5 / 11 | 4 / 13 | 4 / 16 | 5 / 10 |
| c10 | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 0 |
| c50 | 0 / 1 | 0 / 0 | 0 / 0 | 0 / 0 |
| d | 0 / 1 | 0 / 0 | 0 / 0 | 0 / 0 |

Reading (ii) by shape, union, with 95% intervals:

| Arm | run | partial_block | inline | split |
|---|---|---|---|---|
| v1 | 2/29 = 0.069, 0.019–0.220 | 0/6 = 0.000, 0.000–0.390 | 3/20 = 0.150, 0.052–0.360 | 5/5 = 1.000, 0.566–1.000 |
| a | 27/29 = 0.931, 0.780–0.981 | 6/6 = 1.000, 0.610–1.000 | 20/20 = 1.000, 0.839–1.000 | 5/5 = 1.000, 0.566–1.000 |
| b | 29/29 = 1.000, 0.883–1.000 | 6/6 = 1.000, 0.610–1.000 | 16/20 = 0.800, 0.584–0.919 | 5/5 = 1.000, 0.566–1.000 |
| c10 | 6/29 = 0.207, 0.098–0.384 | 1/6 = 0.167, 0.030–0.564 | 12/20 = 0.600, 0.387–0.781 | 5/5 = 1.000, 0.566–1.000 |
| c50 | 14/29 = 0.483, 0.314–0.656 | 2/6 = 0.333, 0.097–0.700 | 20/20 = 1.000, 0.839–1.000 | 5/5 = 1.000, 0.566–1.000 |
| d | 29/29 = 1.000, 0.883–1.000 | 6/6 = 1.000, 0.610–1.000 | 16/20 = 0.800, 0.584–0.919 | 5/5 = 1.000, 0.566–1.000 |

Reading (ii) by shape, alone, with 95% intervals:

| Arm | run | partial_block | inline | split |
|---|---|---|---|---|
| a | 27/29 = 0.931, 0.780–0.981 | 6/6 = 1.000, 0.610–1.000 | 20/20 = 1.000, 0.839–1.000 | 4/5 = 0.800, 0.376–0.964 |
| b | 29/29 = 1.000, 0.883–1.000 | 6/6 = 1.000, 0.610–1.000 | 16/20 = 0.800, 0.584–0.919 | 4/5 = 0.800, 0.376–0.964 |
| c10 | 6/29 = 0.207, 0.098–0.384 | 1/6 = 0.167, 0.030–0.564 | 12/20 = 0.600, 0.387–0.781 | 0/5 = 0.000, 0.000–0.434 |
| c50 | 14/29 = 0.483, 0.314–0.656 | 2/6 = 0.333, 0.097–0.700 | 20/20 = 1.000, 0.839–1.000 | 0/5 = 0.000, 0.000–0.434 |
| d | 29/29 = 1.000, 0.883–1.000 | 6/6 = 1.000, 0.610–1.000 | 16/20 = 0.800, 0.584–0.919 | 4/5 = 0.800, 0.376–0.964 |

Reading (ii) by host band, union, with 95% intervals:

| Arm | 5-9 | 10-19 | 20+ | new |
|---|---|---|---|---|
| v1 | 3/19 = 0.158, 0.055–0.376 | 1/19 = 0.053, 0.009–0.246 | 1/17 = 0.059, 0.010–0.270 | 5/5 = 1.000, 0.566–1.000 |
| a | 19/19 = 1.000, 0.832–1.000 | 19/19 = 1.000, 0.832–1.000 | 15/17 = 0.882, 0.657–0.967 | 5/5 = 1.000, 0.566–1.000 |
| b | 17/19 = 0.895, 0.686–0.971 | 17/19 = 0.895, 0.686–0.971 | 17/17 = 1.000, 0.816–1.000 | 5/5 = 1.000, 0.566–1.000 |
| c10 | 8/19 = 0.421, 0.231–0.637 | 6/19 = 0.316, 0.154–0.540 | 5/17 = 0.294, 0.133–0.531 | 5/5 = 1.000, 0.566–1.000 |
| c50 | 15/19 = 0.789, 0.567–0.915 | 11/19 = 0.579, 0.363–0.769 | 10/17 = 0.588, 0.360–0.784 | 5/5 = 1.000, 0.566–1.000 |
| d | 17/19 = 0.895, 0.686–0.971 | 17/19 = 0.895, 0.686–0.971 | 17/17 = 1.000, 0.816–1.000 | 5/5 = 1.000, 0.566–1.000 |

Reading (ii) by host band, alone, with 95% intervals:

| Arm | 5-9 | 10-19 | 20+ | new |
|---|---|---|---|---|
| a | 19/19 = 1.000, 0.832–1.000 | 19/19 = 1.000, 0.832–1.000 | 15/17 = 0.882, 0.657–0.967 | 4/5 = 0.800, 0.376–0.964 |
| b | 17/19 = 0.895, 0.686–0.971 | 17/19 = 0.895, 0.686–0.971 | 17/17 = 1.000, 0.816–1.000 | 4/5 = 0.800, 0.376–0.964 |
| c10 | 8/19 = 0.421, 0.231–0.637 | 6/19 = 0.316, 0.154–0.540 | 5/17 = 0.294, 0.133–0.531 | 0/5 = 0.000, 0.000–0.434 |
| c50 | 15/19 = 0.789, 0.567–0.915 | 11/19 = 0.579, 0.363–0.769 | 10/17 = 0.588, 0.360–0.784 | 0/5 = 0.000, 0.000–0.434 |
| d | 17/19 = 0.895, 0.686–0.971 | 17/19 = 0.895, 0.686–0.971 | 17/17 = 1.000, 0.816–1.000 | 4/5 = 0.800, 0.376–0.964 |

Reading (i) by shape, union, with 95% intervals:

| Arm | run | partial_block | inline | split |
|---|---|---|---|---|
| v1 | 2/29 = 0.069, 0.019–0.220 | 0/6 = 0.000, 0.000–0.390 | 43/60 = 0.717, 0.592–0.815 | 63/70 = 0.900, 0.808–0.951 |
| a | 27/29 = 0.931, 0.780–0.981 | 6/6 = 1.000, 0.610–1.000 | 59/59 (1) = 1.000, 0.939–1.000 | 63/70 = 0.900, 0.808–0.951 |
| b | 29/29 = 1.000, 0.883–1.000 | 6/6 = 1.000, 0.610–1.000 | 55/59 (1) = 0.932, 0.838–0.973 | 63/70 = 0.900, 0.808–0.951 |
| c10 | 6/29 = 0.207, 0.098–0.384 | 1/6 = 0.167, 0.030–0.564 | 52/60 = 0.867, 0.758–0.931 | 63/70 = 0.900, 0.808–0.951 |
| c50 | 14/29 = 0.483, 0.314–0.656 | 2/6 = 0.333, 0.097–0.700 | 60/60 = 1.000, 0.940–1.000 | 63/70 = 0.900, 0.808–0.951 |
| d | 29/29 = 1.000, 0.883–1.000 | 6/6 = 1.000, 0.610–1.000 | 56/60 = 0.933, 0.841–0.974 | 63/70 = 0.900, 0.808–0.951 |

Reading (i) by shape, alone, with 95% intervals:

| Arm | run | partial_block | inline | split |
|---|---|---|---|---|
| a | 27/29 = 0.931, 0.780–0.981 | 6/6 = 1.000, 0.610–1.000 | 59/59 (1) = 1.000, 0.939–1.000 | 54/70 = 0.771, 0.660–0.854 |
| b | 29/29 = 1.000, 0.883–1.000 | 6/6 = 1.000, 0.610–1.000 | 53/59 (1) = 0.898, 0.795–0.953 | 54/70 = 0.771, 0.660–0.854 |
| c10 | 6/29 = 0.207, 0.098–0.384 | 1/6 = 0.167, 0.030–0.564 | 30/60 = 0.500, 0.377–0.623 | 0/70 = 0.000, 0.000–0.052 |
| c50 | 14/29 = 0.483, 0.314–0.656 | 2/6 = 0.333, 0.097–0.700 | 55/60 = 0.917, 0.819–0.964 | 0/70 = 0.000, 0.000–0.052 |
| d | 29/29 = 1.000, 0.883–1.000 | 6/6 = 1.000, 0.610–1.000 | 54/60 = 0.900, 0.799–0.953 | 54/70 = 0.771, 0.660–0.854 |

Reading (i) by host band, union, with 95% intervals:

| Arm | 5-9 | 10-19 | 20+ | new |
|---|---|---|---|---|
| v1 | 17/33 = 0.515, 0.352–0.675 | 15/33 = 0.455, 0.298–0.620 | 13/29 = 0.448, 0.284–0.625 | 63/70 = 0.900, 0.808–0.951 |
| a | 33/33 = 1.000, 0.896–1.000 | 33/33 = 1.000, 0.896–1.000 | 26/28 (1) = 0.929, 0.774–0.980 | 63/70 = 0.900, 0.808–0.951 |
| b | 31/33 = 0.939, 0.804–0.983 | 31/33 = 0.939, 0.804–0.983 | 28/28 (1) = 1.000, 0.879–1.000 | 63/70 = 0.900, 0.808–0.951 |
| c10 | 22/33 = 0.667, 0.496–0.802 | 20/33 = 0.606, 0.437–0.753 | 17/29 = 0.586, 0.407–0.745 | 63/70 = 0.900, 0.808–0.951 |
| c50 | 29/33 = 0.879, 0.727–0.952 | 25/33 = 0.758, 0.590–0.872 | 22/29 = 0.759, 0.579–0.878 | 63/70 = 0.900, 0.808–0.951 |
| d | 31/33 = 0.939, 0.804–0.983 | 31/33 = 0.939, 0.804–0.983 | 29/29 = 1.000, 0.883–1.000 | 63/70 = 0.900, 0.808–0.951 |

Reading (i) by host band, alone, with 95% intervals:

| Arm | 5-9 | 10-19 | 20+ | new |
|---|---|---|---|---|
| a | 33/33 = 1.000, 0.896–1.000 | 33/33 = 1.000, 0.896–1.000 | 26/28 (1) = 0.929, 0.774–0.980 | 54/70 = 0.771, 0.660–0.854 |
| b | 30/33 = 0.909, 0.764–0.969 | 30/33 = 0.909, 0.764–0.969 | 28/28 (1) = 1.000, 0.879–1.000 | 54/70 = 0.771, 0.660–0.854 |
| c10 | 14/33 = 0.424, 0.272–0.592 | 14/33 = 0.424, 0.272–0.592 | 9/29 = 0.310, 0.173–0.492 | 0/70 = 0.000, 0.000–0.052 |
| c50 | 27/33 = 0.818, 0.656–0.914 | 25/33 = 0.758, 0.590–0.872 | 19/29 = 0.655, 0.473–0.801 | 0/70 = 0.000, 0.000–0.052 |
| d | 30/33 = 0.909, 0.764–0.969 | 30/33 = 0.909, 0.764–0.969 | 29/29 = 1.000, 0.883–1.000 | 54/70 = 0.771, 0.660–0.854 |

### Across the grid

| Arm, cut | (ii) union | (ii) alone | (i) union | (i) alone | Added median / p90 |
|---|---|---|---|---|---|
| a 0.5 | 57/59 (1) = 0.966, 0.885–0.991 | 56/59 (1) | 152/161 (4) | 143/161 (4) | 9 / 21 |
| a 0.55 * | 58/60 = 0.967, 0.886–0.991 | 57/60 | 155/164 (1) | 146/164 (1) | 4 / 13 |
| a 0.6 | 58/60 = 0.967, 0.886–0.991 | 57/60 | 155/164 (1) | 146/164 (1) | 2 / 6 |
| a 0.65 | 54/60 = 0.900, 0.799–0.953 | 52/60 | 152/165 | 142/165 | 0 / 3 |
| a 0.7 | 47/60 = 0.783, 0.664–0.869 | 44/60 | 145/165 | 134/165 | 0 / 1 |
| a 0.75 | 41/60 = 0.683, 0.558–0.787 | 37/60 | 139/165 | 127/165 | 0 / 1 |
| a 0.8 | 30/60 = 0.500, 0.377–0.623 | 23/60 | 128/165 | 111/165 | 0 / 0 |
| a 0.85 | 21/60 = 0.350, 0.242–0.476 | 13/60 | 119/165 | 95/165 | 0 / 0 |
| a 0.9 | 11/60 = 0.183, 0.106–0.299 | 1/60 | 109/165 | 72/165 | 0 / 0 |
| a 0.95 | 10/60 = 0.167, 0.093–0.280 | 0/60 | 108/165 | 60/165 | 0 / 0 |
| b 0.5 * | 56/60 = 0.933, 0.841–0.974 | 55/60 | 153/164 (1) | 142/164 (1) | 5 / 12 |
| b 0.55 | 56/60 = 0.933, 0.841–0.974 | 55/60 | 153/164 (1) | 142/164 (1) | 3 / 9 |
| b 0.6 | 56/60 = 0.933, 0.841–0.974 | 55/60 | 154/165 | 143/165 | 2 / 6 |
| b 0.65 | 56/60 = 0.933, 0.841–0.974 | 55/60 | 154/165 | 143/165 | 1 / 4 |
| b 0.7 | 56/60 = 0.933, 0.841–0.974 | 55/60 | 154/165 | 143/165 | 0 / 2 |
| b 0.75 | 56/60 = 0.933, 0.841–0.974 | 55/60 | 154/165 | 143/165 | 0 / 1 |
| b 0.8 | 54/60 = 0.900, 0.799–0.953 | 52/60 | 152/165 | 140/165 | 0 / 1 |
| b 0.85 | 54/60 = 0.900, 0.799–0.953 | 52/60 | 152/165 | 140/165 | 0 / 0 |
| b 0.9 | 53/60 = 0.883, 0.778–0.942 | 51/60 | 151/165 | 139/165 | 0 / 0 |
| b 0.95 | 52/60 = 0.867, 0.758–0.931 | 50/60 | 150/165 | 138/165 | 0 / 0 |
| c10 0.3 * | 24/60 = 0.400, 0.286–0.526 | 19/60 | 122/165 | 37/165 | 0 / 0 |
| c10 0.35 | 24/60 = 0.400, 0.286–0.526 | 18/60 | 122/165 | 36/165 | 0 / 0 |
| c10 0.4 | 22/60 = 0.367, 0.256–0.493 | 16/60 | 120/165 | 34/165 | 0 / 0 |
| c10 0.45 | 19/60 = 0.317, 0.213–0.442 | 12/60 | 117/165 | 30/165 | 0 / 0 |
| c10 0.5 | 17/60 = 0.283, 0.185–0.408 | 10/60 | 115/165 | 28/165 | 0 / 0 |
| c10 0.55 | 15/60 = 0.250, 0.158–0.372 | 8/60 | 113/165 | 26/165 | 0 / 0 |
| c10 0.6 | 15/60 = 0.250, 0.158–0.372 | 8/60 | 113/165 | 26/165 | 0 / 0 |
| c10 0.65 | 14/60 = 0.233, 0.144–0.354 | 7/60 | 112/165 | 25/165 | 0 / 0 |
| c10 0.7 | 12/60 = 0.200, 0.118–0.318 | 5/60 | 110/165 | 22/165 | 0 / 0 |
| c10 0.75 | 12/60 = 0.200, 0.118–0.318 | 3/60 | 110/165 | 16/165 | 0 / 0 |
| c10 0.8 | 10/60 = 0.167, 0.093–0.280 | 1/60 | 108/165 | 8/165 | 0 / 0 |
| c10 0.85 | 10/60 = 0.167, 0.093–0.280 | 0/60 | 108/165 | 2/165 | 0 / 0 |
| c10 0.9 | 10/60 = 0.167, 0.093–0.280 | 0/60 | 108/165 | 0/165 | 0 / 0 |
| c10 0.95 | 10/60 = 0.167, 0.093–0.280 | 0/60 | 108/165 | 0/165 | 0 / 0 |
| c50 0.3 * | 41/60 = 0.683, 0.558–0.787 | 36/60 | 139/165 | 71/165 | 0 / 0 |
| c50 0.35 | 37/60 = 0.617, 0.490–0.729 | 31/60 | 135/165 | 65/165 | 0 / 0 |
| c50 0.4 | 34/60 = 0.567, 0.441–0.684 | 28/60 | 132/165 | 61/165 | 0 / 0 |
| c50 0.45 | 30/60 = 0.500, 0.377–0.623 | 23/60 | 128/165 | 55/165 | 0 / 0 |
| c50 0.5 | 25/60 = 0.417, 0.301–0.543 | 18/60 | 123/165 | 50/165 | 0 / 0 |
| c50 0.55 | 19/60 = 0.317, 0.213–0.442 | 12/60 | 117/165 | 43/165 | 0 / 0 |
| c50 0.6 | 18/60 = 0.300, 0.199–0.425 | 11/60 | 116/165 | 39/165 | 0 / 0 |
| c50 0.65 | 16/60 = 0.267, 0.171–0.390 | 9/60 | 114/165 | 35/165 | 0 / 0 |
| c50 0.7 | 13/60 = 0.217, 0.131–0.336 | 6/60 | 111/165 | 27/165 | 0 / 0 |
| c50 0.75 | 13/60 = 0.217, 0.131–0.336 | 4/60 | 111/165 | 20/165 | 0 / 0 |
| c50 0.8 | 10/60 = 0.167, 0.093–0.280 | 1/60 | 108/165 | 9/165 | 0 / 0 |
| c50 0.85 | 10/60 = 0.167, 0.093–0.280 | 0/60 | 108/165 | 2/165 | 0 / 0 |
| c50 0.9 | 10/60 = 0.167, 0.093–0.280 | 0/60 | 108/165 | 0/165 | 0 / 0 |
| c50 0.95 | 10/60 = 0.167, 0.093–0.280 | 0/60 | 108/165 | 0/165 | 0 / 0 |
| d 1.0 * | 56/60 = 0.933, 0.841–0.974 | 55/60 | 154/165 | 143/165 | 0 / 0 |

`*` marks the operating cut. Arm d has one cut.

### By hand

Pairs and cases were read in the source, arm a at 0.55 (the sampled pairs by a seeded draw, two
a set; the new finds every 12th of 48 in dataset order).

- **Newly found** by a in (ii), v1 missed: f021 (run, 0.772, rank 1), f037 (run, 0.671, rank 3),
  f049 (run, 0.699, rank 1), f086 (inline, 0.739, rank 1). In all four the best window lies
  inside the plant (at it exactly, or a part of it), the match is the donor's function, and the
  control gives no right pair at all. Real finds, not chance overlaps. b scores all four
  0.99 or more.
- **Still missed** by a: f029 (0.476) and f035 (0.448), its only two in (ii), both runs in 20+
  hosts. Both plants are declarations from a long function, which the function vector dilutes;
  b finds both (0.866 and 0.9996). b and d miss the same four, f076, f077, f083 and f088, all
  inline copies of whole functions of exactly 5 statements, which give no index window.
- **Added pairs.** Of eight drawn, six are noise: r042, r051, r017 and r072 (a string scanner
  against an accept-header parser, a CSS builder against `attributeToBuffer`, a JSON middleware
  against a JSX renderer), p058 and f035's control, at 0.557 to 0.693. One is real but
  already there: p014 (0.720), a `handleError` hono ships twice. One is the control's own
  planted donor, f028 (0.742), as D13 says.

## Decision

**Gate 2 gives arm a, at its operating cut 0.55**: 58/60 = 0.967 in (ii) against b's 56/60, c50's
41/60 and c10's 24/60. It is the best arm, so the preference for a is not needed, and it is over
the 50% floor. Arm c's cut is the grid's lowest (0.3), so its figures are not limited by cost.

What the numbers also say, which the rule does not weigh:

- **The reference arm d finds 56/60 (0.933), two fewer than a, and matches b exactly, at a
  median of 0 added pairs and p90 0**, with no embedding. It passes all the eligible arms but a
  (a tie with b) at by far the lowest cost. **All plants are verbatim copies, which favours d**:
  an exact match finds every one it has windows for, and would find no edited copy. d is not
  eligible, so this decides nothing here.
- **The operating cut spends the whole budget.** a at 0.55 adds a median of 4 pairs and a p90 of
  13; at 0.6 it is the same 58/60 for 2 and 6, and at 0.65 54/60 for 0 and 3. Nearly all the
  added pairs read were noise, so the added judge calls are mostly waste at 0.55.
- **At the same low cost b beats a.** b holds 56/60 from 0.5 to 0.75, and at 0.75 adds a median of
  0 and p90 of 1; a at 0.75 adds the same and has 41/60. The rule's preference for a, and its
  survival-only comparison, do not show this: b costs 1687 windows of index, and its four misses
  would go with a window for functions of 5 statements.
- The gap between a and b, 2 cases of 60, is within noise (0.886–0.991 against 0.841–0.974).

**Limits.** Verbatim copies on one repository (hono); `fragments-v1` has no runs of 12 and no
partial blocks of 8 or 12; (ii) has 5 splits and 6 partial blocks; retrieval only, so nothing
here measures what the judge makes of these pairs, and the cost is in pairs, not calls. The
three leniencies of the Question hold: the pooled median counts patches with no window as 0
(44 of 540 have no pair of a's at all, even at 0.5), c's found pairs ignore the matched
range, and a control's planted donor counts as a cost. The cost sets' plants are themselves
copies, so some of the added pairs there are right ones.
