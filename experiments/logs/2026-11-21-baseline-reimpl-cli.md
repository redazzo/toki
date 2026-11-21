# Baseline: v0 on the re-implementation sets, judge through the CLI (sampled)

A `baseline` entry: this run decides nothing. It records what the v0 pipeline finds on the
blind re-implementation sets (A9), so that E4 and later entries have a starting point. The
runs were made on 2026-11-21 with the code of commit `ab3f14a` (branch `feat/cli-judge`).
The fixes to the PR #8 review that land with this entry (CLI judge retries, a check of the
reported model, UTF-8 for the CLI call) would not change these results: no call failed and
no case failed open.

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
[v0-cli-reimpl-v1.json](./runs/2026-11-21-baseline-reimpl-cli/v0-cli-reimpl-v1.json),
[v0-cli-reimpl-v2.json](./runs/2026-11-21-baseline-reimpl-cli/v0-cli-reimpl-v2.json).
Judge model `claude-sonnet-5-5`, effort `medium`.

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
in all, index builds included. Check latency per case: median 127 s (v1) and 89 s (v2),
max 617 s and 688 s, nearly all of it the judge. Flags by verdict: v1 29 `reuse_existing`,
8 `extract_shared`; v2 29 and 14.

**Precision is a lower bound.** Every one of the 16 flags scored wrong has the planted
re-implementation as its new unit; its match is another existing unit, 10 of them in the
seed's own file (siblings the seed calls or wraps, such as `constantTimeEqualString` beside
`timingSafeEqual` in `src/utils/buffer.ts`). The one read by hand (v2 `r105`) is a real
duplicate of that sibling. The ground truth names only the seed, so such flags count
against precision.

**Recall is likely optimistic.** The sets are less blind than intended
(`experiments/README.md`, "Known limits"): the describer often names hono, and
re-implementations import the seed's siblings. And 30 cases give wide 95% Wilson intervals: v1 29/30 is about 0.83 to 0.99, v2
28/30 about 0.79 to 0.98; in the `<0.6` band, 7/8 is about 0.53 to 0.98 and 11/13 about 0.58
to 0.96.

**The three misses have different causes** (`counts` in the run outputs, and the runs'
stores):

| Case | Units touched | Units checked | Judge calls | Pairs judged | Cause |
|------|---------------|---------------|-------------|--------------|-------|
| v2 `r039` | 2 | 0 | 0 | 0 | stage 2 (`prepare`) dropped both units; it never reached search |
| v2 `r011` | 2 | 2 | 20 | 20 | the judge flagged none of its pairs |
| v1 `r100` | 25 | 16 | 131 | 118 | the judge flagged none; its 13 dropped pairs, 7 of them seed pairs, were `intentional` |

`r039` is a miss of the F4 noise filter (`min_statements`), not of retrieval or the judge.

**Judge calls that gave no judged pair.** 78 of the 2,103 calls (33 in v1, 45 in v2, about
3.7%) did not leave stage 7 as a judged pair. All 78 were dropped by the
`judge_ranges_missing` guardrail, with no refusals: the judge gave no matched ranges for a
verdict other than `not_similar`. 77 of the verdicts were `intentional`, which is not
actionable, so no flag was lost. One, in v1, was `reuse_existing` (`constantTimeEqual` beside
`timingSafeEqualString`, not a seed pair), so one wrong flag was lost.

## Decision

None (baseline). Four inputs for later entries:

- At v0's `top_k` 10 and both levels, the judge, not retrieval, sets the cost: a mean of 37
  and 33 calls per check (median 29.5 and 20) and over a minute per check, past N2's 120 s
  budget. E4 and the threshold work in S18 need to cut the pairs sent to the judge.
- Precision needs a ground truth that admits other true duplicates, or a hand check of the
  wrong flags, before it is read against the 80% target (D10).
- All three misses are in the `<0.6` band; the sample has few `>=0.9` cases (6 and 3).
- The judge answers `intentional` without matched ranges, which the guardrail drops (77
  calls here). The prompt or the guardrail should settle whether a non-actionable verdict
  needs ranges.
