---
kind: record
date: 2026-12-14
status: current
---

# The caller rerun: six cases with toki v0.6.1 and without toki

**Date:** 2026-12-14 to 2026-12-15 · **Status:** done on the branch `docs/caller-rerun`
(sessions S0 to S4 and the close-out, under autopilot), awaiting the user's review, commit
and merge.
**Design:** the pre-registered head of [the experiment
entry](../../../experiments/logs/2026-12-14-phase1-caller-rerun.md). **Before it:** [The
judge removed](./2026-12-14-remove-the-judge.md).

The facts-caller trial scored six caller sessions against what hono's and redis-py's
maintainers later did (6 of 6), but every session had toki, so it could not say whether toki
added anything. With the judge gone (ADR-0027) and the pair rule allowing a shared part
(ADR-0028, shipped in `v0.6.1`), the user asked for a rerun across the test repositories to
see the decisions made, the abstractions proposed, and whether toki is useful; not the cuts.

The [experiment entry](../../../experiments/logs/2026-12-14-phase1-caller-rerun.md) holds the
question, arms, scoring, metrics and decision. This record holds what was done, in what
order, and what was decided on the way.

## What was built

All on `docs/caller-rerun`, cut from `main` at `44236e4` (`v0.6.1`); nothing is committed
yet, so no step has a commit of its own.

| Step | What |
|---|---|
| S0 | The plan: three questions (decisions, abstractions, usefulness), arms A (toki `v0.6.1`) and N (no toki, same clone, prompt and model), Ap (planted) for an E case A misses, two runs a case, the six cases only. |
| S1 | The entry's pre-registered head (questions, a scoring rule for each, the decision rule H, K, P, arms, dataset, config, a read-only allow-list) and the run folder's driver (`make-clones.sh`, `run-session.sh`, `plant-check.sh`, `collect.sh`, `toki-planted`) and configs, hashed in `head.sha256` before any run. |
| S2 | 26 sessions: A and N, two runs of the six cases, and Ap on E1 in both runs; each session's report, turns, cost and time, and A's and Ap's saved runs, in the run folder. toki showed the copies in E2, E3, E4, K1 and K2 in both runs and missed E1, as before. |
| S3 | The user's review, on a side-by-side page built outside the tree: all 89 findings of A's run 1 answered `right` (recorded with `toki answer` in each session's home), and yes to all six of A's run-1 proposals. |
| S4 | The scoring and decision added after the head (its hash unchanged); A's run-1 findings files collected again with the user's answers; the backlog updated. |

## The result

By the pre-registered rule the rerun is **harmful on the stricter reading of one session and
useful on the other** ([Decision](../../../experiments/logs/2026-12-14-phase1-caller-rerun.md#decision)).
A r2's K1 recorded keep but offered to extract a part of the sync and async
`discover_master`, which redis-py keeps mirrored; read as a share, K fails (A 2 of 4 K
sessions, N 4 of 4) and the result is harmful; read as keep, K holds and, with H (A 4 of 8 E
sessions, N 2) and P (89 of 89 right), the result is useful. Either way toki **gained E2**
(both A sessions extracted the line tokenizer the maintainers later extracted; no N session
tied the copies together) and **lost K1** (A r1 extracted a part of the mirror under
ADR-0028's allowance). On E4 both arms proposed the maintainers' helper; E1 and E3 were
missed by both. A cost 61% more than N and took 2.5 times as long.

The user's answers do not separate: every finding was called right and every proposal put to
them got a yes, K1's included, which the maintainers' history scores unwanted. Asked what a
yes meant, the user said a sound reading of the code and a change they would accept. So on
K1 the user and the maintainers disagree: the harm the rule scores is a change the user would
take. The review labels copies, not decisions, and cannot score the agent's 79 keeps.

## Decisions taken along the way

- **A no-toki arm (N), two runs a case, the six cases only, no arm O.** N is the only way to
  answer "is toki useful"; the text before ADR-0028 had already run on these cases in the
  facts-caller trial, so A was set beside that run rather than running it again.
- **A read-only allow-list** (read-only `git` and file commands and `toki`; no edits, test or
  package runners), after the facts-caller trial's session ran `npx tsc` and fetched an
  unrelated package. No session fetched anything, but the list denied multi-line
  `toki answer` scripts.
- **The user reviewed run 1 of arm A only**, on a page kept outside the tree; findings recorded
  as `right` or `wrong`, proposals in a table.
- **A r2's K1 scored as a share**, the reading that does not flatter toki, with the other
  reading's result given beside it.
- **The two proposals S3's page left out** (N r1's E4 helper and Ap r1's `styleObjectToString`)
  were put to the user in chat; yes to both, in the same sense.
- **No ADR written yet.** The rule sends a harmful result's change to a new ADR: narrowing
  ADR-0028's part allowance (for example, no part proposal on a pair the repository documents
  as mirrored). It is in the backlog as a change due; since the verdict turns on one session
  of four read either way, the user decides when it is written.

## Changes from the plan

- S3 needed the user's answer in chat for one K2 finding the page's export missed, and S4
  paused to ask what a yes meant and for the two proposals the page left out.
- 8 of the 89 findings gave the fix's match lines, not the base's; the review page showed the
  base's code by hand.

## What is left

- Whether a new ADR narrows ADR-0028's part allowance —
  [backlog item](../../backlog/remove-judge-check-review.md#let-the-caller-propose-extracting-a-smaller-part-of-a-pair)
- The text before ADR-0028 on `v0.6.1`'s build (arm O) on E3, and a way to record a proposal —
  [backlog entry](../../backlog.md#trial-the-family-rule-on-a-family-and-record-family-proposals)
- Separating toki's instruction text from its findings —
  [backlog entry](../../backlog.md#separate-tokis-decision-rules-from-its-findings-in-a-caller-trial)
- Measuring the caller's decisions on a labelled set —
  [backlog entry](../../backlog.md#nothing-measures-the-callers-decisions)
- Multi-line `toki answer` denied by a trial's allow-list — fixed on 2026-12-20 in the
  [rules working check's driver](../../../experiments/logs/2026-12-20-phase1-rules-working-check.md#config)
- Match line numbers in a file the branch also changed — fixed on
  2026-12-18: [a finding's base lines](../../reference/diff-check-pipeline.md#findings-schema)
