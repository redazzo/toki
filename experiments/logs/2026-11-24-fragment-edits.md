# Fragment detection: the options on edited copies (fragments-v2)

Which way of finding copied fragments still works when the copy was edited? On branch
`feat/fragment-detection`, on top of `7a3c086`. No judge calls.

## Question

`2026-11-24-fragment-options` compared the options on verbatim plants, which favours exact
matching (arm d) and left its cost unweighed. This entry compares them again at equal, low
cost on edited plants. Everything in this section was written before any run on `fragments-v2`.

**Arms**, as in that entry's Question, each in union with v1's own search (`config/v1.toml`):
**a** (diff windows against today's index), **b** (against index windows), **c50** (stage 6
before the cut, top 50) and **d** (windows of equal normalised code, now eligible). c10 is left out.

**Cost** is the logged one, not measured again here: that entry's output
(`runs/2026-11-24-fragment-options/v1.json.gz`, 540 patches). Each arm runs at its lowest grid
cut with a mean of at most 0.5 added pairs there, which fixes the cuts: **a 0.7, b 0.75,
c50 0.3, d 1.0**. The script recomputes the means and stops if one is over 0.5 or a lower
grid cut would also do.

**Cases.** `fragments-v2`: the 60 D8 (ii) cases of `fragments-v1`, each edit kind applied to the
plant alone: `rename` 51, `literal` 47, `insert` 58, `delete` 60, `rename_insert` 51 (267). A kind
a case cannot take is skipped, so kinds do not cover the same bases.

**Survival** is Fragment retrieval's: found / cases whose control is not found, in union with
v1 (decides) and alone, per edit kind, with the 95% Wilson interval. Every case is scored: no
5-statement floor (33 `delete` cases fall under it or under F4), and an F4 drop is a miss (D17).

**Rule (D16).** An arm's figure is the unweighted mean over the five kinds of its survival in
union with v1. The simplest arm within 5 points of the best (inclusive) wins, in the order
d, a, b, c50. **None** if the best is under 50% (as Gate 2 read it: the best arm's figure, not
the winner's). The point estimate decides. The outcome is a recommendation; the user chooses.

**Readings**, as the script has them: the 14 of `2026-11-24-fragment-options`, and:

1. A kind's survival enters the mean unrounded, and a kind with no case left is an error.
2. Exclusion is per arm (its control pairs or v1's survive), so `n` can differ between arms.
3. Context, not for the rule: v1 alone; each arm at the neighbouring grid cuts; survival by
   shape within a kind; and the verbatim figure, the logged rows of the same 60 bases at the
   same cuts, over all 60 and over the bases each kind has.
4. Noise, also context: the 95% interval of the difference between two arms' figures, from 2000
   seeded resamples of the 60 bases, since a base's kinds are not independent. An interval
   with 0 in it is called within noise. It does not enter the rule, and the throwaway script
   that recomputes the run from its raw rows makes it.

## Arms

The four of the Question, run by `experiments/fragment_edit_options.py` (`experiments/README.md`,
"Fragment edit options") on an RTX 3050 Laptop (4 GB), Qwen3-Embedding-0.6B on the GPU in bf16.
One run; the script was frozen (hashed) before it and not changed after.

## Dataset snapshot

hono `v4.13.19` (`676c8f80fcafc49e6e74c847a8f0d9c44cc7faee`). `fragments-v2` (267 cases of 60
bases, each with its base's control). Cost and verbatim figures: the logged run on `fragments-v1`.

## Config

`config/v1.toml` as a retrieval config; the output's `config` holds it in full. The output is
3.1 MB, so it is gzipped (122 kB):
[runs/2026-11-24-fragment-edits/v1.json.gz](./runs/2026-11-24-fragment-edits/v1.json.gz).

## Metrics

**Checks.** A throwaway script that imports nothing of the repository recomputed, from the raw
rows, every survival cell (1793), the means, the cost and the outcome: no difference. The offline
check allowed no tie. No control was found for any case at any of these cuts, so nothing is excluded.

**Cost**, mean added pairs over the 540 logged patches: d 0.109, a 0.370 (0.924 at 0.65), b 0.306
(0.626 at 0.7), c50 0.096 at its grid's lowest cut. Each is at most 0.5, at its lowest such cut.

**Survival** in union with v1 (decides), then alone, found / cases, survival, 95% interval:

| Arm, cut | rename | literal | insert | delete | rename_insert | Mean |
|---|---|---|---|---|---|---|
| d 1.0 | 40/51 = 0.784, 0.654–0.875 | 45/47 = 0.957, 0.858–0.988 | 16/58 = 0.276, 0.178–0.402 | 21/60 = 0.350, 0.242–0.476 | 14/51 = 0.275, 0.171–0.409 | 0.528 |
| a 0.7 | 37/51 = 0.725, 0.591–0.829 | 38/47 = 0.809, 0.675–0.896 | 34/58 = 0.586, 0.458–0.704 | 40/60 = 0.667, 0.541–0.773 | 21/51 = 0.412, 0.288–0.548 | 0.640 |
| b 0.75 | 45/51 = 0.882, 0.766–0.945 | 44/47 = 0.936, 0.828–0.978 | 53/58 = 0.914, 0.814–0.963 | 51/60 = 0.850, 0.739–0.919 | 28/51 = 0.549, 0.414–0.677 | 0.826 |
| c50 0.3 | 19/51 = 0.373, 0.253–0.510 | 29/47 = 0.617, 0.474–0.742 | 22/58 = 0.379, 0.266–0.508 | 24/60 = 0.400, 0.286–0.526 | 9/51 = 0.176, 0.096–0.303 | 0.389 |
| v1 | 9/51 = 0.176, 0.096–0.303 | 9/47 = 0.191, 0.104–0.325 | 9/58 = 0.155, 0.084–0.269 | 9/60 = 0.150, 0.081–0.261 | 9/51 = 0.176, 0.096–0.303 | 0.170 |
| d alone | 39/51 = 0.765, 0.632–0.860 | 44/47 = 0.936, 0.828–0.978 | 11/58 = 0.190, 0.109–0.309 | 17/60 = 0.283, 0.185–0.408 | 8/51 = 0.157, 0.082–0.280 | 0.466 |
| a alone | 34/51 = 0.667, 0.530–0.780 | 34/47 = 0.723, 0.582–0.831 | 31/58 = 0.534, 0.408–0.657 | 38/60 = 0.633, 0.507–0.744 | 18/51 = 0.353, 0.236–0.490 | 0.582 |
| b alone | 43/51 = 0.843, 0.720–0.918 | 43/47 = 0.915, 0.801–0.966 | 53/58 = 0.914, 0.814–0.963 | 50/60 = 0.833, 0.720–0.907 | 26/51 = 0.510, 0.377–0.641 | 0.803 |
| c50 alone | 13/51 = 0.255, 0.155–0.389 | 23/47 = 0.489, 0.353–0.628 | 17/58 = 0.293, 0.192–0.420 | 18/60 = 0.300, 0.199–0.425 | 1/51 = 0.020, 0.003–0.103 | 0.271 |

**Verbatim, the same bases** (logged rows, union, no edit), by the bases each kind has:

| Arm | rename | literal | insert | delete | rename_insert | All 60 |
|---|---|---|---|---|---|---|
| d | 49/51 | 45/47 | 55/58 | 56/60 | 49/51 | 56/60 = 0.933, 0.841–0.974 |
| a | 40/51 | 40/47 | 45/58 | 47/60 | 40/51 | 47/60 = 0.783, 0.664–0.869 |
| b | 49/51 | 45/47 | 55/58 | 56/60 | 49/51 | 56/60 = 0.933, 0.841–0.974 |
| c50 | 35/51 | 32/47 | 39/58 | 41/60 | 35/51 | 41/60 = 0.683, 0.558–0.787 |

**Neighbouring grid cuts** (context; union, and the mean alone):

| Arm, cut | rename | literal | insert | delete | rename_insert | Mean | Mean alone |
|---|---|---|---|---|---|---|---|
| a 0.65 | 45/51 | 43/47 | 40/58 | 48/60 | 28/51 | 0.767 | 0.736 |
| a 0.75 | 29/51 | 28/47 | 23/58 | 31/60 | 14/51 | 0.470 | 0.387 |
| b 0.7 | 48/51 | 45/47 | 53/58 | 53/60 | 35/51 | 0.876 | 0.853 |
| b 0.8 | 40/51 | 43/47 | 47/58 | 47/60 | 18/51 | 0.729 | 0.683 |
| c50 0.35 | 18/51 | 22/47 | 20/58 | 21/60 | 9/51 | 0.338 | 0.213 |

**By shape** (union, found by d, a, b, c50 of the cases; every cell's interval is in the output).
v1 alone has 2 runs, no partial block, 2 or 3 inline and every split but one `delete`:

| Shape | rename | literal | insert | delete | rename_insert |
|---|---|---|---|---|---|
| run | 20, 15, 22, 4 of 26 | 20, 13, 19, 8 of 20 | 3, 10, 28, 4 of 29 | 7, 13, 25, 6 of 29 | 3, 7, 13, 2 of 26 |
| partial_block | 4, 4, 6, 0 of 6 | 6, 6, 6, 2 of 6 | 0, 5, 6, 0 of 6 | 0, 5, 6, 0 of 6 | 0, 2, 3, 0 of 6 |
| inline | 12, 14, 13, 11 of 15 | 14, 14, 14, 14 of 16 | 9, 15, 15, 14 of 19 | 10, 18, 16, 14 of 20 | 7, 8, 8, 3 of 15 |
| split | 4, 4, 4, 4 of 4 | 5, 5, 5, 5 of 5 | 4, 4, 4, 4 of 4 | 4, 4, 4, 4 of 5 | 4, 4, 4, 4 of 4 |

**Noise** (resampled bases, from that throwaway script): the means' 95% intervals are d 0.453–0.604, a 0.543–0.738, b 0.761–0.886,
c50 0.287–0.489. Differences: b−d 0.298 (0.229–0.367), b−a 0.187 (0.091–0.285), b−c50 0.437
(0.331–0.543), a−d 0.111 (0.023–0.199), d−c50 0.139 (0.059–0.216), a−c50 0.251 (0.154–0.347).
None holds 0.

### By hand

A seeded draw: two found (by the arm alone, not v1) and two missed cases per kind for b and for
d, read in the patch (the original's code for f025 and f104, from their other patches); their
controls give no right pair.

- **b, found:** f037 and f027 (rename, 0.92, 0.87), f104 and f094 (literal, 0.99 up), f037 and f028
  (insert, 0.80, 0.79), f071 and f074 (delete, 0.89, 0.91), f047 and f046 (rename_insert, 0.79,
  0.81). All real: both windows lie on the copied lines, or one statement off them (f028's match;
  f046, f047, f071 and f074 take one host line).
- **b, missed:** f033 and f028 (rename, 0.73, 0.74) and f027 (rename_insert, 0.71) rank 1 or 2 but fall
  under 0.75: they are declarations, or long nested code, that lose their names. f077, f083
  (literal) and f088 (insert, delete, rename_insert) have no index window: their donors have exactly
  5 statements. f031 (insert, 0.56) and f028 (delete, 0.54) are weak matches.
- **d, found:** f101, f041 (rename), f025, f109 (literal), f109, f099 (insert, rename_insert), f102,
  f047 (delete): in all, 5 copied statements in a row stay unbroken by the edit.
- **d, missed:** f025 and f104 (rename) break the fingerprint itself: `{ children }` becomes
  `{ children: value3 }`, and `match` was both a variable and the property in `path.match`, which the
  normaliser numbers alike until only the variable is renamed. f077, f083 (literal) and f076
  (delete) have 5-statement donors. f071, f022 (insert), f086 (delete), f049, f040 (rename_insert)
  keep no 5 statements in a row.

## Decision

**By D16's rule: b, at 0.75** (mean 0.826). Neither d (0.528), a (0.640) nor c50 (0.389) is within
5 points. It is a recommendation; the user chooses, and nothing is built.

- **What an edit does to d.** Verbatim 56/60 (0.933); edited mean 0.528, and 0.466 alone. Literals
  do nothing (45/47, as verbatim) and renames cost 9 of 51 (49 to 40). A one-statement change costs
  most: `insert` 16/58 and `rename_insert` 14/51, v1's 9 included. Alone, d finds 0 of 39 `insert`
  cases of length 5 (a lower bound for an inline) and 11 of 19 longer ones, and 3 of 41 and 14
  of 19 for `delete`: it needs 5 unbroken statements.
- **b loses little to one edit** (0.85 to 0.94) but drops to 28/51 under `rename_insert`, where 7
  misses score 0.70 to 0.75; at 0.7 it has 35/51 for 0.626 added pairs, over the limit.
- **The arms differ by more than noise** in their means, all six pairs. Within one kind
  intervals often overlap: d, a and b on `rename` and `literal`, a and b on `delete`.
- **At the same cost b beats a** in every kind; a at 0.65 (0.767, at 0.924 added pairs) is still
  under b at 0.75. d's 0.528 is close to the 50% floor, which did not decide.

**Limits.** Edits are synthetic and mechanical, not an agent's, and one or two kinds at a time. One
repository. Retrieval only: nothing here measures what the judge makes of the pairs. The cost was
measured on other patches (verbatim controls and other datasets), and is in pairs, not calls; b
also costs 1687 index windows (6.59 MiB). Small cells: 6 partial blocks, 4 or 5 splits, which v1
finds already. Kinds share bases and skip different ones. Window size and plant length (39 of
58 `insert` cases are of length 5) are tied, which works against d by construction. b's and
d's 5-statement donors have no window, in any kind.
