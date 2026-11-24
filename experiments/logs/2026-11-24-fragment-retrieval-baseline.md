# Fragment detection: retrieval baseline on fragments-v1

Does search lose copied fragments that line up with no unit? Run on 2026-11-24 from branch
`feat/fragment-detection`, on top of `089b53a`. Same machine as E1–E4 (RTX 3050 Laptop,
4 GB): Qwen3-Embedding-0.6B on the GPU in bf16. No judge calls.

## Question

Is a window or pre-search alignment worth comparing, or does `config/v1.toml` find these
fragments already? Everything in this section was written before the first run.

**Measure.** Each patch runs through stages 1–4 with `embedding_threshold` 0 and `top_k` 50 at
both levels; the v1 cuts (0.65, top 10) are applied offline. The script stops unless the
offline cut of every patch gives exactly the pairs of a v1 search on the same vectors. A
right pair has a match unit that overlaps the case's `original` and a new unit that overlaps
the planted region.

- A case is **found** if a right pair survives both cuts.
- Its **control is found** if, in the control run, a pair of a new unit overlapping the
  control's planted region and a match unit overlapping the case's own `original` survives
  them. Such cases are excluded and counted, so **survival** is found / cases not excluded.
- Intervals are 95% Wilson.

**Rule (Gate 1).** Stop the effort if at least 90% of plants of 5+ statements are found in
every host band with at least 10 cases not excluded; otherwise go on. The point estimate
decides, not its interval. 3-statement plants are reported, not decisive. Two readings, both
computed; if they disagree, the user decides:

- (i) every case of 5+ statements, by band;
- (ii) only those with `sub_blocks` 0 and, for a split, both new functions passing F4.

"5+ statements" is the case's `statements` field. The 20 splits of `length` 3 (smaller part)
hold 6 to 17 statements, so reading (i) counts them, though a part of each is under F4's 5;
since that is arguable, (i) is also given by `length` as a check.

## Arms

One arm: `config/v1.toml`, as it stands. Each case runs twice, with its own patch and with its
control's (another donor of the same cell, planted in the same place), through
`experiments/fragment_retrieval.py` (`experiments/README.md`, "Fragment retrieval"). No judge
is called, so this measures retrieval only.

## Dataset snapshot

hono `v4.13.19` (`676c8f80fcafc49e6e74c847a8f0d9c44cc7faee`);
`experiments/datasets/fragments-v1/dataset.json`, all 205 cases: run 49, partial_block 26,
inline 60, split 70. Every one is a verbatim copy. Short cells: run 8 (9 cases), partial_block
5 (6), split 8 (17), split 12 (13); every other filled cell has 20. Empty: run 12,
partial_block 8 and 12, inline 3. The dataset was frozen before this run.

## Config

`config/v1.toml` as a retrieval config (`version` `v1-retrieval`, `prompt_version`
`flag-all`): Qwen3-Embedding-0.6B, representation original, transform none, `top_k` 10 at both
levels, `embedding_threshold` 0.65, F4 at 5 statements (functions) and 3 (blocks), alignment
off. The full config is the output's `config` key, and every number below comes from that
output:
[runs/2026-11-24-fragment-retrieval-baseline/v1-fragments-v1.json](./runs/2026-11-24-fragment-retrieval-baseline/v1-fragments-v1.json).
The offline cuts gave exactly a v1 search's pairs on all 410 patches (the script stops
otherwise). A second, throwaway script that does not import the first recomputed every count,
interval and gate reading from the output's case rows, with no difference.

## Metrics

In every table, **Found** is cases found / cases not excluded. **Kinds** is the widest
surviving right pair: a function pair, a block pair, or only a block whose new unit lies
wholly inside the plant (`function inside` never occurred). **Misses** gives the reason for
each miss. **No case was excluded at the v1 cuts**: no control was found at 0.65 and top 10.

By shape:

| Shape | Found | Survival | 95% interval | Kinds: function / block / block inside | Misses: below cut / outside top 50 / outside top 10 / F4 |
|---|---|---|---|---|---|
| all | 108/205 | 0.527 | 0.459–0.594 | 73 / 0 / 35 | 62 / 28 / 0 / 7 |
| run | 2/49 | 0.041 | 0.011–0.137 | 2 / 0 / 0 | 33 / 14 / 0 / 0 |
| partial_block | 0/26 | 0.000 | 0.000–0.129 | 0 / 0 / 0 | 12 / 14 / 0 / 0 |
| inline | 43/60 | 0.717 | 0.592–0.815 | 13 / 0 / 30 | 17 / 0 / 0 / 0 |
| split | 63/70 | 0.900 | 0.808–0.951 | 58 / 0 / 5 | 0 / 0 / 0 / 7 |

By shape and length:

| Shape, length | Found | Survival | 95% interval | Kinds: function / block / block inside | Misses: below cut / outside top 50 / outside top 10 / F4 |
|---|---|---|---|---|---|
| run 3 | 0/20 | 0.000 | 0.000–0.161 | 0 / 0 / 0 | 13 / 7 / 0 / 0 |
| run 5 | 2/20 | 0.100 | 0.028–0.301 | 2 / 0 / 0 | 12 / 6 / 0 / 0 |
| run 8 | 0/9 | 0.000 | 0.000–0.299 | 0 / 0 / 0 | 8 / 1 / 0 / 0 |
| partial_block 3 | 0/20 | 0.000 | 0.000–0.161 | 0 / 0 / 0 | 9 / 11 / 0 / 0 |
| partial_block 5 | 0/6 | 0.000 | 0.000–0.390 | 0 / 0 / 0 | 3 / 3 / 0 / 0 |
| inline 5 | 9/20 | 0.450 | 0.258–0.658 | 1 / 0 / 8 | 11 / 0 / 0 / 0 |
| inline 8 | 15/20 | 0.750 | 0.531–0.888 | 5 / 0 / 10 | 5 / 0 / 0 / 0 |
| inline 12 | 19/20 | 0.950 | 0.764–0.991 | 7 / 0 / 12 | 1 / 0 / 0 / 0 |
| split 3 | 13/20 | 0.650 | 0.433–0.819 | 8 / 0 / 5 | 0 / 0 / 0 / 7 |
| split 5 | 20/20 | 1.000 | 0.839–1.000 | 20 / 0 / 0 | 0 / 0 / 0 / 0 |
| split 8 | 17/17 | 1.000 | 0.816–1.000 | 17 / 0 / 0 | 0 / 0 / 0 / 0 |
| split 12 | 13/13 | 1.000 | 0.772–1.000 | 13 / 0 / 0 | 0 / 0 / 0 / 0 |

Gate 1, reading (i): every case of 5+ statements, by host band (`new` is the splits, which
have no host):

| Host band | Found | Survival | 95% interval | Kinds: function / block / block inside | Misses: below cut / outside top 50 / outside top 10 / F4 |
|---|---|---|---|---|---|
| 5-9 | 17/33 | 0.515 | 0.352–0.675 | 7 / 0 / 10 | 14 / 2 / 0 / 0 |
| 10-19 | 15/33 | 0.455 | 0.298–0.620 | 4 / 0 / 11 | 13 / 5 / 0 / 0 |
| 20+ | 13/29 | 0.448 | 0.284–0.625 | 4 / 0 / 9 | 13 / 3 / 0 / 0 |
| new | 63/70 | 0.900 | 0.808–0.951 | 58 / 0 / 5 | 0 / 0 / 0 / 7 |

Gate 1, reading (ii): only cases with `sub_blocks` 0 and, for a split, both parts passing F4:

| Host band | Found | Survival | 95% interval | Kinds: function / block / block inside | Misses: below cut / outside top 50 / outside top 10 / F4 |
|---|---|---|---|---|---|
| 5-9 | 3/19 | 0.158 | 0.055–0.376 | 3 / 0 / 0 | 14 / 2 / 0 / 0 |
| 10-19 | 1/19 | 0.053 | 0.009–0.246 | 1 / 0 / 0 | 13 / 5 / 0 / 0 |
| 20+ | 1/17 | 0.059 | 0.010–0.270 | 1 / 0 / 0 | 13 / 3 / 0 / 0 |
| new | 5/5 | 1.000 | 0.566–1.000 | 5 / 0 / 0 | 0 / 0 / 0 / 0 |

Reading (i) by `length` (the check the Question names) differs from (i) only in `new`, where
the 20 splits of length 3 drop out: 50/50.

Both readings' cases by shape:

| Shape, 5+ | Found | Survival | 95% interval | Kinds: function / block / block inside | Misses: below cut / outside top 50 / outside top 10 / F4 |
|---|---|---|---|---|---|
| run | 2/29 | 0.069 | 0.019–0.220 | 2 / 0 / 0 | 20 / 7 / 0 / 0 |
| partial_block | 0/6 | 0.000 | 0.000–0.390 | 0 / 0 / 0 | 3 / 3 / 0 / 0 |
| inline | 43/60 | 0.717 | 0.592–0.815 | 13 / 0 / 30 | 17 / 0 / 0 / 0 |
| split | 63/70 | 0.900 | 0.808–0.951 | 58 / 0 / 5 | 0 / 0 / 0 / 7 |

| Shape, reading (ii) | Found | Survival | 95% interval | Kinds: function / block / block inside | Misses: below cut / outside top 50 / outside top 10 / F4 |
|---|---|---|---|---|---|
| run | 2/29 | 0.069 | 0.019–0.220 | 2 / 0 / 0 | 20 / 7 / 0 / 0 |
| partial_block | 0/6 | 0.000 | 0.000–0.390 | 0 / 0 / 0 | 3 / 3 / 0 / 0 |
| inline | 3/20 | 0.150 | 0.052–0.360 | 3 / 0 / 0 | 17 / 0 / 0 / 0 |
| split | 5/5 | 1.000 | 0.566–1.000 | 5 / 0 / 0 | 0 / 0 / 0 / 0 |

Plants of length 3, reported and not decisive (a split of length 3 holds 6 to 17 statements,
so it is in reading (i)):

| Shape, length 3 | Found | Survival | 95% interval | Kinds: function / block / block inside | Misses: below cut / outside top 50 / outside top 10 / F4 |
|---|---|---|---|---|---|
| run | 0/20 | 0.000 | 0.000–0.161 | 0 / 0 / 0 | 13 / 7 / 0 / 0 |
| partial_block | 0/20 | 0.000 | 0.000–0.161 | 0 / 0 / 0 | 9 / 11 / 0 / 0 |
| split | 13/20 | 0.650 | 0.433–0.819 | 8 / 0 / 5 | 0 / 0 / 0 / 7 |

Splits by part (a part's row counts only the pairs right for it; `either` is the case):

| Split, length | Found | Survival | 95% interval | Kinds: function / block / block inside | Misses: below cut / outside top 50 / outside top 10 / F4 |
|---|---|---|---|---|---|
| part 0, 3 | 6/20 | 0.300 | 0.145–0.519 | 4 / 0 / 2 | 0 / 0 / 0 / 14 |
| part 0, 5 | 17/20 | 0.850 | 0.640–0.948 | 14 / 0 / 3 | 3 / 0 / 0 / 0 |
| part 0, 8 | 16/17 | 0.941 | 0.730–0.990 | 15 / 0 / 1 | 1 / 0 / 0 / 0 |
| part 0, 12 | 13/13 | 1.000 | 0.772–1.000 | 13 / 0 / 0 | 0 / 0 / 0 / 0 |
| part 1, 3 | 8/20 | 0.400 | 0.219–0.613 | 4 / 0 / 4 | 0 / 0 / 0 / 12 |
| part 1, 5 | 20/20 | 1.000 | 0.839–1.000 | 20 / 0 / 0 | 0 / 0 / 0 / 0 |
| part 1, 8 | 17/17 | 1.000 | 0.816–1.000 | 16 / 0 / 1 | 0 / 0 / 0 / 0 |
| part 1, 12 | 13/13 | 1.000 | 0.772–1.000 | 13 / 0 / 0 | 0 / 0 / 0 / 0 |
| either, 3 | 13/20 | 0.650 | 0.433–0.819 | 8 / 0 / 5 | 0 / 0 / 0 / 7 |
| either, 5 | 20/20 | 1.000 | 0.839–1.000 | 20 / 0 / 0 | 0 / 0 / 0 / 0 |
| either, 8 | 17/17 | 1.000 | 0.816–1.000 | 17 / 0 / 0 | 0 / 0 / 0 / 0 |
| either, 12 | 13/13 | 1.000 | 0.772–1.000 | 13 / 0 / 0 | 0 / 0 / 0 / 0 |

Survival at other cuts (`top_k` 10), over the same candidates, with the cases each cut
excludes in brackets:

| Cut | All (excluded) | 5+ statements (excluded) | Reading (ii)'s cases (excluded) |
|---|---|---|---|
| 0.5 | 125/202 = 0.619 (3) | 121/162 = 0.747 (3) | 26/60 = 0.433 (0) |
| 0.55 | 120/204 = 0.588 (1) | 118/164 = 0.720 (1) | 21/60 = 0.350 (0) |
| 0.6 | 113/205 = 0.551 (0) | 113/165 = 0.685 (0) | 15/60 = 0.250 (0) |
| 0.65 | 108/205 = 0.527 (0) | 108/165 = 0.655 (0) | 10/60 = 0.167 (0) |
| 0.7 | 104/205 = 0.507 (0) | 104/165 = 0.630 (0) | 6/60 = 0.100 (0) |

Median pairs a patch hands the judge at the v1 cuts (all shapes from `median_pairs`, per shape
from the case rows):

| Shape | Plant | Control |
|---|---|---|
| all | 5 | 7 |
| run | 3 | 3 |
| partial_block | 3 | 3 |
| inline | 6 | 8.5 |
| split | 11.5 | 9 |

**By hand.** Ten cases were read (patch, best right pair, control), the first of each kind in
dataset order (the first two run hits), so mostly hosts of the 5–9 band:

- Misses: f021 (run 5, best cosine 0.464, rank 37), f041 (run 8, 0.604, rank 3), f070
  (partial_block 5, 0.534, rank 10), f076 (inline 5, 0.485, rank 21), f138 (split 3: neither
  part passes F4, so no unit is checked). The first three put a short run from a long
  function in a host; the only right pair is the two whole functions, which differ in all
  but the copy. f076 is a whole 5-statement function pasted in a host of 8.
- Hits: f024 (run 5, 0.665) and f036 (run 5, 0.681), both just over the cut, with a host of 6
  statements and donor functions of 15 and 10; f105 (inline 8, 0.669); f078 (inline 5), found
  at 0.9998 by two `if` blocks inside the plant and not by its function pair (0.525); f156
  (split 5), whose best pair is also a block at 0.9998, though the case counts as `function`
  because partTwo's function pair survives too (0.779).
- Each looks as its numbers say. Of the ten controls, only f041's gave a right pair at all
  (0.458, rank 20), far from found.

## Decision

**Gate 1: go on.** Both readings fail in all three bands of existing hosts, so they agree
and the effort is not stopped here:

- (i): `5-9` 17/33 = 0.515, `10-19` 15/33 = 0.455, `20+` 13/29 = 0.448, all below 0.9. `new`
  is exactly at it (63/70 = 0.900, which the inclusive rule passes) and does not change the
  outcome.
- (ii): `5-9` 3/19 = 0.158, `10-19` 1/19 = 0.053, `20+` 1/17 = 0.059. `new` has 5 cases
  (5/5) and does not decide.

The highest upper bound of a failing band's interval is 0.675 in (i) and 0.376 in (ii), well
under 0.9. What the numbers say:

- Runs and partial blocks of simple statements are almost all lost: 2/49 and 0/26 found.
- Inline copies are found by length (9/20, 15/20, 19/20 at 5, 8, 12), mostly through a
  sub-block inside them (30 of 43). Without one, 3/20 are found.
- A split is found whenever F4 lets a part be checked: all 7 misses are parts under F4, and
  5, 8 and 12 give 50/50.
- No cut in the sweep rescues reading (ii)'s cases: 0.5 finds 26/60. Of the 34 left,
  18 are below 0.5, 10 have no right pair in the top 50 and 6 have one over the cut but outside the top 10.

The decision is only to go on to compare options; it changes no setting. It rests on:

- **Verbatim copies only.** Renamed or edited fragments were not measured.
- **Small and unfilled cells.** run 8 has 9 cases, partial_block 5 has 6 and (ii)'s splits 5;
  run 12, partial_block 8 and 12, and inline 3 have none. 12-statement runs and 8-statement
  partial blocks are unknown.
- **One target repository**, hono. Nothing here says how another codebase would do.
- **Retrieval, not judging.** A found pair need not be flagged. Nothing here measures
  precision, or the cost of a lower cut in pairs judged.
- **Controls** match the place, and the statement count except in splits, but not the
  sub-blocks or lines; none was found at the v1 cuts, so no exclusion bears on the result.

