# E3: alignment calibration

Experiment E3 of the spec ("Evaluation and rollout"): τ and the gap penalties of stage 6
(Smith-Waterman over statement-node vectors), and a starting alignment threshold. Run on
2026-11-22 (it ended after midnight) with `experiments/align_grid.py` from branch
`feat/e3-alignment-calibration`, on top of `0260b09` (main after PR #11). Same machine as E4
and E1 (RTX 3050 Laptop, 4 GB): Qwen3-Embedding-0.6B on the GPU in bf16. The grid took 40
minutes.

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

Two arms, each over a grid of 90 points: τ 0.0 to 0.9 in steps of 0.1, `gap_open` 0.5, 1.0
or 2.0, `gap_extend` 0.1, 0.25 or 0.5.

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
`reimpl-v2` (117; 1,536, 966) and `partial-v1` (100; 1,475, 975).

## Config

Base config `experiments/configs/e1-original-none.toml` under its retrieval version
(`e1-original-none-retrieval`). The arms take their stored transforms from the default
retrieval `--data` of `e1-original-none.toml` and `e4-qwen3.toml`, built by E1's and E4's
retrieval runs. The output is
[runs/2026-11-22-e3-alignment/grid.json](./runs/2026-11-22-e3-alignment/grid.json): the
metrics of every grid point, arm and dataset. Command:

```bash
uv run --group models python -m experiments.align_grid \
    experiments/datasets/reimpl-v1/dataset.json experiments/datasets/reimpl-v2/dataset.json \
    experiments/datasets/partial-v1/dataset.json \
    --config experiments/configs/e1-original-none.toml \
    --arm none=experiments/configs/e1-original-none.toml \
    --arm whiten256=experiments/configs/e4-qwen3.toml \
    --out experiments/logs/runs/2026-11-22-e3-alignment/grid.json
```

## Metrics

**Gap penalties barely matter.** At any τ, the nine gap settings move `precision_r90` by at
most 0.006 and AUC by at most 0.003 (pooled). τ alone sets locality. The table uses v0's
gaps (`gap_open` 1.0, `gap_extend` 0.5).

**τ sweep**, pooled over the three datasets (the mean of each dataset's metric; span is the
largest `wrong_span_median` of the three):

| τ | none: span | none: P@R90 | none: AUC | whiten256: span | whiten256: P@R90 | whiten256: AUC |
|---|-----------|-------------|-----------|-----------------|------------------|----------------|
| 0.0 | 0.83 | 0.775 | 0.816 | 0.83 | 0.789 | 0.831 |
| 0.4 | 0.79 | 0.780 | 0.821 | 0.60 | 0.792 | 0.835 |
| 0.5 | 0.70 | 0.784 | 0.820 | **0.38 (local)** | **0.790** | **0.830** |
| 0.6 | **0.50 (local)** | **0.780** | **0.818** | 0.20 | 0.771 | 0.817 |
| 0.7 | 0.28 | 0.776 | 0.804 | 0.07 | 0.709 | 0.799 |
| 0.8 | 0.08 | 0.704 | 0.775 | 0.00 | 0.698 | 0.769 |

With no offset (τ 0), a quarter of the wrong pairs on partial-v1 align across 90% or more of
a unit, as the spec warns. Raising τ makes alignments local, and precision holds until τ
passes the point where wrong pairs stop aligning at all; then right pairs stop aligning too.

**The first local setting of each arm**, per dataset (`gap_open` 1.0, `gap_extend` 0.5):

| Set | Arm, τ | Wrong span median | Wrong ≥ 90% | AUC | P@R90 | Threshold | Right score median | Wrong score median | Match line recall |
|-----|--------|-------------------|-------------|-----|-------|-----------|--------------------|--------------------|-------------------|
| reimpl-v1 | none, 0.6 | 0.286 | 2.7% | 0.821 | 0.793 | 0.137 | 0.495 | 0.114 | 0.393 |
| reimpl-v1 | whiten256, 0.5 | 0.190 | 1.9% | 0.827 | 0.795 | 0.086 | 0.456 | 0.073 | 0.393 |
| reimpl-v2 | none, 0.6 | 0.311 | 3.3% | 0.776 | 0.742 | 0.106 | 0.377 | 0.113 | 0.389 |
| reimpl-v2 | whiten256, 0.5 | 0.200 | 1.8% | 0.779 | 0.741 | 0.066 | 0.333 | 0.074 | 0.396 |
| partial-v1 | none, 0.6 | 0.500 | 4.0% | 0.857 | 0.806 | 0.251 | 0.719 | 0.194 | 0.634 |
| partial-v1 | whiten256, 0.5 | 0.381 | 1.0% | 0.883 | 0.834 | 0.225 | 0.722 | 0.116 | 0.680 |

**Reading the metrics.**

- `precision_r90` is the share of right pairs at or above the score that keeps 90% of right
  pairs, out of the pairs this grid kept (every right pair, the top 5 wrong per case). It
  ranks settings against each other. It is not the precision of delivered findings, which
  the judge decides; E2 measures that.
- Wrong pairs are wrong only by the datasets' ground truth (see the backlog item "A precision
  ground truth for the re-implementation sets"). Pairs come in groups per case (a function and
  its blocks), so the pair counts overstate how many independent samples there are. A
  1-point difference is within that noise.
- Line precision of the best right pair is 1.0 at every grid point and is left out of the
  table. The best right pair is usually a unit inside the ground-truth region, so its matched
  range cannot leave it. Line recall is the informative half. It is low on the
  re-implementation sets (≈ 0.39) because the best-scoring right pair is often a sub-block
  pair, which covers only part of the original function.

## Decision

**No transform for alignment, τ 0.6, `gap_open` 1.0, `gap_extend` 0.5** go forward into E2
(D35, approved by the user). The starting alignment threshold is the `none, 0.6` P@R90
threshold, about 0.1 (0.137, 0.106, 0.251 by set). S18 sets the real one from E2's runs.

By the rule, `whiten256` at τ 0.5 wins. It is local on every set, and its mean
`precision_r90` is 0.790 against 0.780 for `none` at τ 0.6, its first local setting. It also
leads on AUC on every set (0.830 against 0.818 pooled). The lead is about 1 point and within
the noise above. Taking it would need a second fitted transform in stage 6 and the store,
built before E2 for a setting E2 may switch off. So the simpler arm goes forward. If E2
enables alignment, re-test whitening for alignment (backlog: "Whiten node vectors for
alignment").

Gap penalties make no measurable difference, so v0's stay.
