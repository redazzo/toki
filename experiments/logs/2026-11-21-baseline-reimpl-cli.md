# Baseline: v0 on the re-implementation sets, judge through the CLI (sampled)

A `baseline` entry: this run decides nothing. It records what the v0 pipeline finds on the
blind re-implementation sets (A9), so that E4 and later entries have a starting point. The
run was made in session S13b, from 2026-11-21 to 2026-11-22, on branch `feat/cli-judge`
before its commit (the hash is in the S13b log).

## Question

What recall, precision and localisation does v0 reach on `reimpl-v1` and `reimpl-v2`, with
the judge on, and how do they vary by similarity band? No decision rule.

## Arms

One arm, `v0-cli`: v0 with the judge reached through the `claude` CLI on the user's
subscription instead of the API (D18; same prompt `p1`, schema, model and effort), and
`time_budget_s` 3600 so that no case fails open on judge latency (D19). Alignment off, so
the judge supplies the matched ranges.

## Dataset snapshot

`experiments/datasets/reimpl-v1/dataset.json` (118 cases) and
`experiments/datasets/reimpl-v2/dataset.json` (117 cases), both at hono `v4.13.19`
(`676c8f80fcafc49e6e74c847a8f0d9c44cc7faee`). A sample of 30 cases from each
(`runner --sample 30 --seed 20261121`), drawn in proportion to the similarity bands (D19:
the full sets would need about 10,000 judge calls). The case ids are in each run's output.

## Config

[`experiments/configs/v0-cli.toml`](../configs/v0-cli.toml), `version` `v0-cli`. The full
block is the `config` key of each run's output:
[reimpl-v1.json](./runs/2026-11-21-baseline-reimpl-cli/reimpl-v1.json),
[reimpl-v2.json](./runs/2026-11-21-baseline-reimpl-cli/reimpl-v2.json). Judge model
`claude-sonnet-5-5`, effort `medium`.

## Metrics

| Set | Band | Cases | Hits | Recall | Flags | Right | Precision | Match cov. | New cov. |
|-----|------|-------|------|--------|-------|-------|-----------|------------|----------|
| v1  | all     | 30 | 29 | 0.967 | 37 | 30 | 0.811 | 0.932 | 0.861 |
| v1  | <0.6    |  8 |  7 | 0.875 | 10 |  7 | 0.700 | 0.902 | 0.813 |
| v1  | 0.6-0.9 | 16 | 16 | 1.000 | 21 | 17 | 0.810 | 0.921 | 0.832 |
| v1  | >=0.9   |  6 |  6 | 1.000 |  6 |  6 | 1.000 | 1.000 | 1.000 |
| v2  | all     | 30 | 28 | 0.933 | 43 | 34 | 0.791 | 0.857 | 0.824 |
| v2  | <0.6    | 13 | 11 | 0.846 | 20 | 14 | 0.700 | 0.728 | 0.663 |
| v2  | 0.6-0.9 | 14 | 14 | 1.000 | 20 | 17 | 0.850 | 0.937 | 0.926 |
| v2  | >=0.9   |  3 |  3 | 1.000 |  3 |  3 | 1.000 | 1.000 | 1.000 |

No case failed open. Judge calls: v1 1,120 (median 29.5 per case, max 131), v2 983 (median
20, max 147), about 4.5 s per call; the two runs ran side by side and took about 1 h 25 min
in all, index builds included. Check latency per case: median 127 s (v1) and 89 s (v2), max 617 s and 688 s, nearly
all of it the judge. Flags by verdict: v1 29 `reuse_existing`, 8 `extract_shared`; v2 29 and
14.

**Precision is a lower bound.** Every one of the 16 flags scored wrong has the planted
re-implementation as its new unit; its match is another existing unit, 10 of them in the
seed's own file (siblings the seed calls or wraps, such as `constantTimeEqualString` beside
`timingSafeEqual` in `src/utils/buffer.ts`). The one read by hand (v2 `r105`) is a real
duplicate of that sibling. The ground truth names only the seed, so such flags count
against precision. Misses: v1 `r100`; v2 `r011`, `r039`, each with no flag at all.

## Decision

None (baseline). Three inputs for later entries:

- At v0's `top_k` 10 and both levels, the judge, not retrieval, sets the cost: about 40 calls
  and over a minute per check, past N2's 120 s budget. E4 and the threshold work in S18 need
  to cut the pairs sent to the judge.
- Precision needs a ground truth that admits other true duplicates, or a hand check of the
  wrong flags, before it is read against the 80% target (D10).
- Recall drops only in the `<0.6` band; the sample has few `>=0.9` cases (6 and 3).
