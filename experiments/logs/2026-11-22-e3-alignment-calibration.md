# E3: alignment calibration

Experiment E3 of the spec ("Evaluation and rollout"): τ and the gap penalties of stage 6
(Smith-Waterman over statement-node vectors), and a starting alignment threshold. Run on
2026-11-22 (it ended after midnight) with `experiments/align_grid.py` from branch
`feat/e3-alignment-calibration`, on top of `0260b09` (main after PR #11). Same machine as E4
and E1 (RTX 3050 Laptop, 4 GB): Qwen3-Embedding-0.6B on the GPU in bf16.

**Re-run on 2026-11-23, before merge**, after PR #12's review found that the span measure
could not see a whole-unit alignment (stage 6's matched ranges never take in a signature line
or closing brace, so a full alignment of a short unit read as well under 90%). Span now
counts the unit's statement lines; each case is aligned on its own; a case that fails open
stops the run; cheaper gaps were added; each pair's score is kept for a bootstrap. This entry
reports the re-run only: the first run's scores and precision were the same, its locality
figures were wrong, and its decision (D35, `none` at τ 0.6) is superseded by D36 below. The
re-run took 66 minutes.

## Question

Which τ, `gap_open` and `gap_extend` should stage 6 use, and over which node vectors? The
rule, from the spec, written before the run: **choose settings that keep alignments local
(matched ranges well short of the whole unit on non-clones) and maximise precision.** Read
for this run as: a setting is *local* when, on every dataset, the median span of wrong pairs
(`wrong_span_median`) is at most 0.5 and at most 5% of wrong pairs cover 90% or more of a
unit (`wrong_whole_share`). Among local settings, the best mean `precision_r90` over the
three datasets wins.

The spec calibrates "after whitening", but E1 chose no transform for search (D32). Both are
tried (D33): the node vectors either untransformed or whitened to 256 dimensions. Because
stage 6 applies the search transform to node vectors, whitening only for alignment would
need a second fitted transform in the package. That is built only if whitening wins.

**E1's alignment arms are not run (D34).** The spec runs E1 "for embedding and for
alignment separately". Stage 6 embeds the original code, because statement offsets point
into it. E1 chose `original`, and `normalised` lost retrieval recall. A `both` arm for nodes
would need normalised node text with its own spans and a two-part transform in stage 6, for a
representation E1 already set aside. The alignment side of E1 is left out of phase 0.

## Arms

Two arms, each over a grid of 150 points: τ 0.0 to 0.9 in steps of 0.1, `gap_open` 0.1, 0.25,
0.5, 1.0 or 2.0, `gap_extend` 0.1, 0.25 or 0.5.

| Arm | Node vectors | Transform from |
|-----|--------------|----------------|
| `none` | L2-normalised only | `e1-original-none` (E1's choice) |
| `whiten256` | whitened to 256 directions, fitted on the index's unit vectors (as the pipeline fits it) | `e4-qwen3` (original, whiten 256) |

Both arms align the same pairs: the shortlist search hands stage 7 under `e1-original-none`
(`top_k` 10 at both levels), from its retrieval-only run. Of each case's pairs, the grid
keeps every right pair (the runner's rule) and the 5 wrong pairs with the highest cosine.
Node vectors are embedded once. Each grid point runs `stages.align.align` itself
(`experiments/README.md`, "E3 alignment grid").

## Dataset snapshot

As E4 and E1: hono `v4.13.19` (`676c8f80fcafc49e6e74c847a8f0d9c44cc7faee`), all cases of
`experiments/datasets/reimpl-v1/dataset.json` (118 cases; 1,694 pairs, 1,109 right),
`reimpl-v2` (117; 1,536, 966) and `partial-v1` (100; 1,475, 975). No case failed open. Of
these, 117, 114 and 100 cases have a right pair in the shortlist (search missed the rest).

## Config

Base config `experiments/configs/e1-original-none.toml` under its retrieval version
(`e1-original-none-retrieval`). The arms take their stored transforms from the default
retrieval `--data` of `e1-original-none.toml` and `e4-qwen3.toml`, built by E1's and E4's
retrieval runs. The output is
[runs/2026-11-22-e3-alignment-calibration/grid.json](./runs/2026-11-22-e3-alignment-calibration/grid.json):
both configs in full, each dataset's commit and case count, and the metrics of every grid
point, arm and dataset. Beside it,
[rows.json](./runs/2026-11-22-e3-alignment-calibration/rows.json) holds each pair's score per
arm and τ under v0's gaps. Commands:

```bash
uv run --group models python -m experiments.align_grid \
    experiments/datasets/reimpl-v1/dataset.json experiments/datasets/reimpl-v2/dataset.json \
    experiments/datasets/partial-v1/dataset.json \
    --config experiments/configs/e1-original-none.toml \
    --arm none=experiments/configs/e1-original-none.toml \
    --arm whiten256=experiments/configs/e4-qwen3.toml \
    --out experiments/logs/runs/2026-11-22-e3-alignment-calibration/grid.json \
    --rows experiments/logs/runs/2026-11-22-e3-alignment-calibration/rows.json
uv run python -m experiments.align_bootstrap \
    experiments/logs/runs/2026-11-22-e3-alignment-calibration/rows.json none:0.6 none:0.7
```

## Metrics

**Gap penalties make no difference, even cheap ones.** At any τ, the fifteen gap settings
(`gap_open` 0.1 to 2.0) move mean `precision_r90` by at most 0.007 and AUC by at most 0.005.
The tables use v0's gaps (`gap_open` 1.0, `gap_extend` 0.5).

**τ sweep**, pooled over the three datasets (the mean of each dataset's P@R90 and AUC; span
and whole share are the largest of the three, as the rule needs every set to pass). With no
threshold, P@R90 would be the share of right pairs, 0.648 (0.655, 0.629, 0.661 by set).

| τ | none: span | none: whole | none: P@R90 | none: AUC | whiten256: span | whiten256: whole | whiten256: P@R90 | whiten256: AUC |
|---|-----------|-------------|-------------|-----------|-----------------|------------------|------------------|----------------|
| 0.0 | 1.00 | 94% | 0.775 | 0.816 | 1.00 | 98% | 0.789 | 0.831 |
| 0.4 | 1.00 | 72% | 0.780 | 0.820 | 0.75 | 39% | 0.792 | 0.835 |
| 0.5 | 0.90 | 50% | 0.784 | 0.820 | 0.46 | 24% | 0.790 | 0.830 |
| 0.6 | 0.63 | 28% | 0.780 | 0.818 | 0.26 | 15% | 0.771 | 0.817 |
| **0.7** | **0.33** | **14%** | **0.776** | **0.804** | 0.08 | 7% | 0.709 | 0.799 |
| 0.8 | 0.10 | 6% | 0.704 | 0.775 | 0.00 (local) | 5% | 0.698 | 0.769 |
| 0.9 | 0.00 (local) | 3% | 0.648 | 0.715 | 0.00 (local) | 2% | 0.648 | 0.715 |

With no offset (τ 0), 90-98% of wrong pairs align across their whole units, as the spec
warns. Raising τ makes alignments local. Precision holds until wrong pairs stop aligning at
all; then right pairs stop aligning too, and P@R90 falls to the share of right pairs.

**Settings near the choice**, per dataset (`gap_open` 1.0, `gap_extend` 0.5):

| Set | Arm, τ | Wrong span median | Wrong ≥ 90% | AUC | P@R90 | Threshold | Right score median | Wrong score median | Match line recall |
|-----|--------|-------------------|-------------|-----|-------|-----------|--------------------|--------------------|-------------------|
| reimpl-v1 | none, 0.6 | 0.375 | 17.6% | 0.821 | 0.793 | 0.137 | 0.495 | 0.114 | 0.395 |
| reimpl-v1 | **none, 0.7** | 0.167 | 8.0% | 0.802 | 0.779 | 0.055 | 0.376 | 0.052 | 0.366 |
| reimpl-v1 | whiten256, 0.6 | 0.111 | 8.5% | 0.811 | 0.764 | 0.032 | 0.372 | 0.037 | 0.389 |
| reimpl-v2 | none, 0.6 | 0.389 | 20.2% | 0.776 | 0.742 | 0.106 | 0.377 | 0.113 | 0.389 |
| reimpl-v2 | **none, 0.7** | 0.172 | 9.5% | 0.756 | 0.725 | 0.041 | 0.261 | 0.055 | 0.354 |
| reimpl-v2 | whiten256, 0.6 | 0.111 | 9.1% | 0.757 | 0.710 | 0.021 | 0.250 | 0.041 | 0.369 |
| partial-v1 | none, 0.6 | 0.633 | 27.8% | 0.857 | 0.806 | 0.251 | 0.719 | 0.194 | 0.634 |
| partial-v1 | **none, 0.7** | 0.333 | 13.6% | 0.855 | 0.825 | 0.162 | 0.640 | 0.103 | 0.631 |
| partial-v1 | whiten256, 0.6 | 0.261 | 14.8% | 0.882 | 0.839 | 0.160 | 0.653 | 0.071 | 0.680 |

**Noise.** A bootstrap over cases (2,000 draws, each dataset's cases resampled with all their
pairs, both settings scored on each draw) gives these gaps in mean P@R90, with 95% intervals:
`none` 0.6 minus `none` 0.7: +0.004 [−0.004, +0.023]; `whiten256` 0.5 minus `none` 0.6: +0.010
[−0.008, +0.022]; `whiten256` 0.6 minus `none` 0.7: −0.005 [−0.017, +0.016]. Every interval
includes 0: over τ 0.5-0.7 the settings do not differ in precision on these sets.

**Reading the metrics.**

- `precision_r90` is the share of right pairs at or above the score that keeps 90% of right
  pairs, out of the pairs this grid kept (every right pair, the top 5 wrong per case). It
  ranks settings against each other. It is not the precision of delivered findings, which
  the judge decides; E2 measures that.
- Wrong pairs are wrong only by the datasets' ground truth (see the backlog item "A precision
  ground truth for the re-implementation sets").
- On the re-implementation sets the threshold sits at or below the median wrong score (at
  τ 0.7: 0.055 against 0.052, 0.041 against 0.055), so about half the wrong pairs pass it:
  alignment alone does not filter these sets; it ranks.
- The wrong-pair whole share stays at 8-14% where the median span is already 0.17-0.33. A
  short wrong unit (a block of three or four statements) aligns end to end at any τ that
  still lets right pairs align; this is a reading of the figures, not measured per unit.
- Line precision of the best right pair is 1.0 at every grid point and is left out of the
  table. The best right pair is usually a unit inside the ground-truth region, so its matched
  range cannot leave it. Line recall (an unaligned best pair counting 0; every case's best
  pair aligned at these settings) is low on the re-implementation sets (≈ 0.37) because the
  best-scoring right pair is often a sub-block pair, which covers only part of the original
  function. Ties on score go to the wider matched range.

## Decision

**No transform for alignment, τ 0.7, `gap_open` 1.0, `gap_extend` 0.5** go forward into E2
(D36, approved by the user; it supersedes D35, the first run's `none` at τ 0.6). The
starting alignment threshold is the `none, 0.7` P@R90 threshold, about 0.05 (0.055, 0.041,
0.162 by set). S18 sets the real one from E2's runs.

The rule, as written, picks nothing useful. Only `none` at τ 0.9 and `whiten256` at τ 0.8-0.9
are local by it, and there P@R90 has fallen to the share of right pairs (0.648-0.698): the
alignment no longer separates. The 5% whole-pair limit is what no separating setting meets
(above). So the choice reads the rule's intent instead: precision is flat within noise over
τ 0.5-0.7, so take the most local τ before it falls. For `none` that is 0.7 (median wrong
span 0.17-0.33, 8-14% whole). `whiten256` at τ 0.6 is about as local at the same precision
within noise, but needs a second fitted transform in stage 6 and the store, built before E2
for a setting E2 may switch off. If E2 enables alignment, re-test whitening for alignment
(backlog: "Whiten node vectors for alignment").

Gap penalties make no measurable difference over `gap_open` 0.1-2.0, so v0's stay.

**Inputs for later entries.** `Config.alignment_tau` and `config/v0.toml` still default to
0.5, and no committed config sets 0.7: E2's configs (S18) must set `alignment_tau = 0.7` and
cite this entry.
