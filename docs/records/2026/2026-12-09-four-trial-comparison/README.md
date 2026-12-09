---
kind: record
date: 2026-12-09
status: current
---

# Four trials of toki compared: redis-py, TanStack Query, toki and hono

**Date:** 2026-12-09 · **Status:** done; nothing in toki's code was changed.

The installed toki 0.3.0 under config `v4` was tried on four repositories, each with a
planted test, six or seven replayed commits and two sweeps:
[redis-py](../2026-12-09-redis-py-trial/README.md),
[TanStack Query](../2026-12-09-tanstack-query-trial/README.md),
[toki](../2026-12-09-toki-trial/README.md) and [hono](../2026-12-09-hono-trial/README.md).
This record sets the same measures side by side, each read from a trial's saved runs or its
sweep reports, not from memory. None of the trials was pre-registered, so the figures are
leads counted after the runs, not measurements.

The [report](./four-trial-comparison.html) is the readable account. Beside the trial figures
it sets `v4`'s cut experiment's figures for hono and toki
([entry](../../../../experiments/logs/2026-12-08-phase1-v4-cut.md)), labelled as benchmark
data.

## The measures

| Measure | redis-py | TanStack | toki | hono |
|---|---|---|---|---|
| Judged results `not_similar` | 328 of 363 (90%) | 20 of 48 (42%) | 124 of 131 (95%) | 92 of 97 (95%) |
| Hits that were `intentional` | 31 of 35 | 28 of 28 | 6 of 7 | 3 of 5 |
| Lowest cosine-route hit (margin over 0.70) | 0.751 (+0.051) | 0.793 (+0.093) | 0.748 (+0.048) | 0.783 (+0.083) |
| Cut 0.75: calls saved, hits lost | 139 (38%), 0 | 6 (12%), 0 | 64 (49%), 1 | 35 (36%), 0 |
| Cut 0.80: calls saved, hits lost | 259 (71%), 8 | 19 (40%), 5 | 96 (73%), 1 | 47 (48%), 1 |
| Planted renamed copy: cosine, route | 0.774, cosine | 0.668, proof | 0.448, proof | 0.629, proof |
| Planted re-write: cosine, route | 0.850, cosine | 0.967, cosine | 0.659, missed | 0.7004, cosine |
| Sweep groups, default budget judged | 204 of 834 | 104 of 104 | 18 of 18 | 61 of 61 |
| Sweep (all judged): flagged, `intentional`, not similar | 109, 694, 31 | 7, 83, 14 | 2, 7, 9 | 7, 29, 25 |
| Sweep calls and time, default budget | 300, 25 min | 226, 16 min | 21, 2 min | 88, 7 min |
| Default budget reached the near-copies | 6 of 636 | all | all | all |
| Slowest check, of 1800 s | 1444 s | 84 s | 323 s | 236 s |
| A fix that reached one copy only | RESP2 parser, open ~10 months | preact ports, 89 and 147 days | `GitRepo`, open 12 days | aws-lambda V2, 395 days |

redis-py's full sweep (budget 1500) made 1,179 calls in 86 min; in the other three the second
sweep made none, every verdict from the cache. The cut columns replay each trial's saved
runs: pairs brought by hash proof skip the cut and are never counted as lost.

## What they say

- **Every trial found a fix that reached one copy late or never**, and toki paired each with
  its twin. Two were flagged (redis-py's in the full sweep, toki's); in TanStack and hono the
  judge named the missing change and gave `intentional`.
- **Most check calls go on `not_similar`:** 564 of 639 pooled. A cut of 0.75 would have saved
  244 and lost one hit, which the agent did not count as a real copy; 0.80 would have lost 15.
- **But planted tests reach under the cut:** three of four renamed copies scored 0.448 to
  0.668 and were found by hash proof alone; toki's planted re-write scored 0.659 and was
  missed, hono's cleared the cut by 0.0004. The benchmark's lowest hit, hono's `r046`, is
  0.714.
- **The sweep's near cut (0.85) sits in a crowd:** in every sweep the lowest judged near-copy
  group was 0.001 to 0.007 above it, 26 groups lay between 0.85 and 0.87, and the checks
  judged 26 hits between 0.70 and 0.85 that the near layer cannot group.

These are leads for the pre-registered re-check of `v4`'s cut
([backlog](../../../backlog.md#v4s-cut-rests-on-retrieval-for-the-case-that-sets-it)) and for
reading the sweep's grey band under the instruction
([backlog](../../../backlog.md#the-sweeps-cut-under-the-embedding-instruction)), not a decision.

## Backlog entries from redis-py and TanStack

| Entry | toki | hono |
|---|---|---|
| The default judge budget never reaches near-copies on a large repository | no | no |
| The sweep can pair a function with a function nested in it | no | yes (trigger met) |
| A fix to one side of a mirrored pair prints many `intentional` findings | yes (6) | no (at most 2) |
| v4 keeps jscodeshift test fixtures | no | no |
| Say when a change did not reach an intentional twin | no | yes (trigger met) |
| v3's build and migrations globs | no | no |
| The sweep's cut under the embedding instruction | yes | yes |
| v4's cut rests on retrieval for the case that sets it | yes | yes |
| Source roots below the top directory | no | yes |
| Languages other than TypeScript and Python | no | no |
| Verbatim copies judged `intentional` | no exact copies | yes |

The entries this comparison bears on carry each trial's data, added with the
[toki](../2026-12-09-toki-trial/README.md) and [hono](../2026-12-09-hono-trial/README.md)
records; this record adds no entry of its own.

## What this folder keeps

- `four-trial-comparison.html`: the report.

The measures were read from the four trials' saved runs, kept in the toki home outside every
repository, and from the sweep reports in each trial's record.
