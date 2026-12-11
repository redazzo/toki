---
kind: record
date: 2026-12-11
status: current
---

# Verdict keys take each unit's place: the fix, and two sweeps of hono that checked it

**Date:** 2026-12-11 · **Status:** done, on branch `fix/verdict-key-locations` (PR #77)

The four trials of 2026-12-09 found that a sweep report re-run from the verdict cache gave
some pairs a sibling pair's text: 22 of 211 pairs on TanStack Query, 22 of 299 on redis-py,
1 of 57 on hono ([redis-py trial](./2026-12-09-redis-py-trial/README.md)). `Pair.verdict_key`
hashed the two units' code and a proof's form but not where the units are, so pairs of the
same code in other places shared one cache row, which kept the last answer written.

## What changed

The key now takes each unit's file, symbol and level (`place_of`) beside its code, in `new`,
`match` order. The same helper feeds the judge's prompt and the finding ids. The cost, and the
cases a place does not tell apart, are in stage 5 of the
[pipeline reference](../../reference/diff-check-pipeline.md) and in the backlog's
[A sweep can list one pair in two groups](../../backlog.md#a-sweep-can-list-one-pair-in-two-groups).
Experiments still read stores written under the old key (`placeless_verdict_key`), for
replaying logged runs only ([experiments/README.md](../../../experiments/README.md)).

## The check on hono

Run by hand, not pre-registered, so not an experiment: the counts are leads, not
measurements. On hono at `f2d18687`, under the hono trial's config, a fresh sweep with the
new key and then a second one read wholly from the cache:

- **Cache replay.** Both gave the same verdict and text for all 56 listed pairs (the trial: 1
  of 57 differed).
- **The trial's one pair, judged apart.** `setMetric.if@1` with `endTime.if@1`
  (`src/middleware/timing/timing.ts`) came back `not_similar`, and its sibling
  `startTime.if@1` with `endTime.if@1` `intentional`, where the cache had given both one
  answer.
- **Calls.** 88 judge calls, as in the trial's first sweep.
- **Groups.** 8 delivered and 28 `intentional` groups, against the trial's 7 and 29. Seven
  groups differed: three changed status between delivered and `intentional`, and four were
  listed in one report and left out as not similar in the other. Every pair missed the cache,
  so this is the judge answering afresh
  ([Two fresh sweeps of one commit report different groups](../../backlog.md#two-fresh-sweeps-of-one-commit-report-different-groups)).
