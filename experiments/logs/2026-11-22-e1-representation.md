# E1: code representation, embedding side

Experiment E1 of the spec ("Evaluation and rollout"), embedding side: which code
representation stage 3 embeds, and (added for this run, D28) which vector transform. The
alignment side of E1 runs after E3 (S17). The runs were made on 2026-11-22 with the code of
branch `feat/e1-representation` on top of `ca9e028` (main after PR #10), which makes
`representation = "both"` score the mean of the two cosines (D30). Same machine as E4 (RTX
3050 Laptop, 4 GB): Qwen3-Embedding-0.6B on the GPU in bf16.

## Question

Which representation gives the best recall on the re-implementation test at the precision
target (80%, D10)? The rule, from the spec, written before the run: **pick the arm with the
highest recall on the re-implementation test at the precision target (N1); prefer the simpler
arm if the gap is under 5 points.** Simplest first: original, normalised, both.

Added for this run (D28): which transform, since E4 found that whitening lowered every
model's POJ-104 MAP@R and `whiten_dims` 256 was set for UniXcoder's 768 dimensions (Qwen3 has
1024). The spec has no rule for the transform; the same rule is applied, with no transform
as the simplest arm.

Method (D29): every arm with no judge (`runner --retrieval`) on all cases of three datasets,
plus POJ-104 MAP@R for the new transform. Judged 30-case runs only for arms that beat the
E4 arm (original, whitened to 256) or tie the best arm; if every arm ties, the simpler arm
wins without a judged run.

## Arms

Nine arms: representation × transform, on E4's choice (Qwen3-Embedding-0.6B, D27).

| Representation | What is embedded |
|----------------|------------------|
| `original` | the unit's code as written |
| `normalised` | identifiers to numbered placeholders, literals to their type (stage 2, F5) |
| `both` | both, side by side; each half transformed and normalised on its own, so a score is the mean of the two cosines (D30) |

| Transform | Setting |
|-----------|---------|
| `none` | L2-normalise only |
| `w256` | whitening, 256 directions (v0's, and E4's) |
| `w1024` | whitening, 1024 directions (Qwen3's full width) |

Configs: `experiments/configs/e1-<representation>-<transform>.toml`; the `original-w256` arm
is `e4-qwen3.toml`, and its runs are E4's
([qwen3-*.json](./runs/2026-11-22-e4-embedding-model/)), made on the same code for that arm
(`parts` is 1 for `original`, so the D30 change does not reach it). Every other setting is
v0-cli's (`top_k` 10 at both levels, alignment off, judge `claude-sonnet-5-5` through the CLI).

## Dataset snapshot

As E4: hono `v4.13.19` (`676c8f80fcafc49e6e74c847a8f0d9c44cc7faee`);
`experiments/datasets/reimpl-v1/dataset.json` (118 cases), `reimpl-v2` (117),
`partial-v1` (100); judged runs on `--sample 30 --seed 20261121` (the S13b and E4 case ids);
POJ-104 test split (12,000 programs, SHA-256 as in E4).

## Config

Each run's full config is the `config` key of its output in
[runs/2026-11-22-e1-representation/](./runs/2026-11-22-e1-representation/):
`<arm>-judged-<dataset>.json` for the judged runs (`version` `e1-<arm>`), and
`original-w1024-poj104.json`. The 24 retrieval runs (`version` `e1-<arm>-retrieval`, 82 MB
of flags) are not committed, since they can be made again (user, 2026-11-22):
`retrieval-summary.json` keeps each run's config, metrics, metrics by band, and per case its
band, hit, rank, `units_checked` and the right flag's best `rank_cosine`. To recreate one:
`uv run --group models python -m experiments.runner experiments/datasets/<dataset>/dataset.json
--config experiments/configs/e1-<arm>.toml --retrieval --out <arm>-<dataset>.json`.

## Metrics

**Retrieval only**, all cases. As in E4, recall, rank and MRR measure what search hands the
judge (`experiments/README.md`, "Retrieval only"); precision and coverage are left out.

| Set | Arm | Recall | Recall@1 | Recall@5 | MRR | Recall@1, `<0.6` band |
|-----|-----|--------|----------|----------|-----|-----------------------|
| reimpl-v1 | original-none    | 0.992 | **0.975** | 0.992 | **0.983** | 0.935 |
| reimpl-v1 | original-w256    | 0.992 | 0.958 | 0.992 | 0.975 | 0.903 |
| reimpl-v1 | original-w1024   | 0.983 | 0.763 | 0.966 | 0.861 | 0.484 |
| reimpl-v1 | normalised-none  | 0.958 | 0.847 | 0.949 | 0.894 | 0.645 |
| reimpl-v1 | normalised-w256  | 0.983 | 0.856 | 0.958 | 0.904 | 0.677 |
| reimpl-v1 | normalised-w1024 | 0.932 | 0.805 | 0.924 | 0.859 | 0.581 |
| reimpl-v1 | both-none        | 0.992 | 0.949 | 0.992 | 0.970 | 0.871 |
| reimpl-v1 | both-w256        | 0.992 | 0.941 | 0.992 | 0.966 | 0.806 |
| reimpl-v1 | both-w1024       | 0.992 | 0.890 | 0.992 | 0.939 | 0.645 |
| reimpl-v2 | original-none    | 0.974 | **0.932** | 0.974 | **0.953** | 0.878 |
| reimpl-v2 | original-w256    | 0.974 | 0.906 | 0.974 | 0.939 | 0.816 |
| reimpl-v2 | original-w1024   | 0.932 | 0.658 | 0.915 | 0.777 | 0.449 |
| reimpl-v2 | normalised-none  | 0.940 | 0.735 | 0.872 | 0.805 | 0.551 |
| reimpl-v2 | normalised-w256  | 0.940 | 0.786 | 0.906 | 0.846 | 0.633 |
| reimpl-v2 | normalised-w1024 | 0.889 | 0.709 | 0.846 | 0.779 | 0.510 |
| reimpl-v2 | both-none        | 0.974 | 0.923 | 0.974 | 0.949 | 0.857 |
| reimpl-v2 | both-w256        | 0.974 | 0.897 | 0.974 | 0.934 | 0.796 |
| reimpl-v2 | both-w1024       | 0.974 | 0.829 | 0.966 | 0.895 | 0.673 |

The `<0.6` band holds 31 cases of reimpl-v1 and 49 of reimpl-v2; the `>=0.9` band is 1.0 for
every arm but `original-w1024` (0.958, 0.917).

partial-v1: recall and recall@5 are 1.0 for every arm; recall@1 is 1.0 for every arm but
`normalised-none` (0.970) and `normalised-w256` (0.980).

**Misses.** The `original` and `both` arms (bar `original-w1024`) miss the same cases as E4
(v1 `r039`; v2 `r004`, `r039`, `r065`), all dropped by stage 2 before search. The
`normalised` arms add real retrieval misses: the planted unit reached search but the seed was
not among its `top_k` 10 (e.g. `normalised-none` v1 `r032`, `r079`, `r087`, `r094`; v2
`r012`, `r072`, `r085`, `r092`). Placeholder identifiers throw away the names Qwen3 leans on.

**POJ-104 MAP@R** (12,000 programs), original: raw (= `none`) 0.974; whitened to 256 0.402
(E4); whitened to 1024 0.259.

**Judged**, 30-case samples, `original-none` against the E4 arm (`original-w256`,
[E4's qwen3 runs](./runs/2026-11-22-e4-embedding-model/)). No case failed open. Judge calls
that gave no judged pair: v1 36 (1,110 calls, 1,074 pairs judged), v2 47 (991, 944). Every
one was dropped by the `judge_ranges_missing` guardrail, and every one of those verdicts was
`intentional` (the runs' stores: outcome events and cached verdicts), so no flag was lost to
a dropped call, as in the [baseline](./2026-11-21-baseline-reimpl-cli.md).

| Set | Arm | Hits | Recall | Flags | Right | Precision (95% Wilson) | Match cov. | New cov. | Judge calls | Check latency median |
|-----|-----|------|--------|-------|-------|------------------------|------------|----------|-------------|----------------------|
| v1 | original-w256 | 29 | 0.967 | 36 | 31 | 0.861 (0.71–0.94) | 0.920 | 0.849 | 1,104 | 131 s |
| v1 | original-none | 28 | 0.933 | 33 | 29 | 0.879 (0.73–0.95) | 0.902 | 0.825 | 1,110 | 129 s |
| v2 | original-w256 | 28 | 0.933 | 38 | 31 | 0.816 (0.67–0.91) | 0.912 | 0.870 | 982 | 90 s |
| v2 | original-none | 27 | 0.900 | 37 | 31 | 0.838 (0.69–0.92) | 0.919 | 0.896 | 991 | 94 s |

**The extra misses are the judge's**, one per set: v1 `r050` and v2 `r099`. In both, the
right pair reached the judge in both arms (in `original-none` at rank 1 of the retrieval
run; `r099` was rank 2 under `original-w256`), and this run's judge flagged none of the
case's pairs where E4's had flagged the right one (`extract_shared` both times). The stores
show the judge read the right pairs and answered `intentional`: for `r050` the cached verdict
on the seed pair calls the two `createContext`s "line-for-line identical" but too small to
couple; for `r099` the judge answered `intentional` on the seed's sub-block pairs (logged as
`judge_ranges_missing`, since it gave no ranges). For `r050` the two arms searched the same
10 pairs. The other misses are E4's (v1 `r100`; v2
`r011`, `r039`). Flags by verdict, `original-none`: v1 30 `reuse_existing`, 3
`extract_shared`; v2 25 and 12. The runs took 85 min (v1) and 76 min (v2).

The baseline's caveats hold ([baseline](./2026-11-21-baseline-reimpl-cli.md), "Recall is
likely optimistic" and "Precision is a lower bound").

## Decision

**Representation `original`, transform `none`** go forward into E3 and the phase-1 config
(D32, approved by the user).

By the rule. Representation: `both` ties `original` on retrieval recall in every transform
and ranks below it; `normalised` loses recall on both sets (real retrieval misses, not stage
2 drops). No representation beats the simplest, so `original` stands without a judged run of
the others (D29). Transform: judged recall is one case lower than whitening to 256 on each
set (3.3 points, under the rule's 5), both arms are above the 80% precision target on both
sets, and the two extra misses are judge variance on pairs both arms handed the judge
(Metrics). So the simpler arm, no transform, wins. The precision ground truth was not built:
the decision does not turn on precision (D31).

**Why original wins.** Normalisation (`stages/prepare.py`, `_normalised_tokens`) replaces
every identifier with a numbered placeholder and every literal with its type, API calls,
property names and string constants included. What is left is structure, which many
functions share, so recall@1 falls much further than recall. What survives an independent
rewrite is the vocabulary the task forces on it, its domain terms and framework APIs, and
that is real signal; the embedder was also trained on code with real names, and
placeholder code is unlike what it learned from. The claim is only that identifiers and
literals carry most of the signal here; the test does not show that better naming helps.

The sets are not fully blind (`experiments/README.md`, "Known limits of both tiers"): the
model knows hono, and 41 of 118 v1 and 32 of 117 v2 re-implementations reuse the seed's
function name. Leaving out those cases does not change the result. Recall@1 on the cases
with a new name, v2 (84 cases): `original-none` 0.917, `original-w256` 0.881,
`both-none` 0.905, `normalised-none` 0.690, `normalised-w256` 0.750. The gap between
original and normalised (no transform) widens from 20 points on all cases to 23; on v1 (77
cases) it holds at 13 (0.987 against 0.857). Re-implementations that import helpers from the
seed's file (about 13 v1 and 9 v2 cases by regex) were not filtered out.

The blind spot is the same logic written with other vocabulary, which normalisation is
meant to catch. No dataset here tests it: partial-v1 plants verbatim copies (re-indented),
so every arm scores recall 1.0 there, and the re-implementations keep the vocabulary
the task forces on them.

Two things point the same way: with no transform Qwen3 ranks the right match higher on hono
(recall@1 0.975 and 0.932 against 0.958 and 0.906, most of the gain in the `<0.6` band) and on
POJ-104 (MAP@R 0.974 against 0.402); whitening to 1024 is worst on both. Against it, the
spec calibrates alignment on whitened vectors, against cosine inflation (stage 6, E3).

Inputs for later entries:

- E3 (S17): the spec's "after whitening" now meets a search transform of `none`. Run E3's
  grid with no transform and with whitening, and choose by its rule (D33). Stage 6 applies
  the search transform to node vectors, so whitened alignment alone would need a second
  fitted transform.
- S18: calibrate `embedding_threshold` on raw Qwen3 cosines (no transform), which sit high
  and close together. In the `original-none` retrieval runs the right match's `rank_cosine`
  has median 0.971 (v1) and 0.954 (v2), minimum 0.768 and 0.668, while the median wrong
  candidate is 0.583. Whitened to 256 (E4) the same figures are 0.937 and 0.909, minimum
  0.507 and 0.433, against 0.199 and 0.204.
- No dataset tests renamed clones, where `normalised` could earn its place: see the
  backlog, "A renamed-clone set for the representation choice".
- `Representation.BOTH` now scores the mean of two cosines (D30); it stays available but is
  not chosen. Its alignment arm in E1's second entry (S17) needs stage 6 to handle a
  two-part transform: stage 6 refuses one today.
