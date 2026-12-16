---
kind: record
date: 2026-12-15
status: current
---

# The sweep experiments: is `toki sweep` useful under v0.6.1 with no judge

**Date:** 2026-12-15 to 2026-12-16 · **Status:** done on the branch `docs/sweep-experiments`
(sessions S0 to S4 and the close-out, under autopilot), awaiting the user's review, commit
and merge.
**Design:** the pre-registered head of [the experiment
entry](../../../experiments/logs/2026-12-15-phase1-sweep-usefulness.md) (its first 250
lines). **Before it:** [The caller rerun](./2026-12-14-caller-rerun.md).

The caller rerun asked whether `toki check` is useful to a calling session, and tested
`check` only. Every sweep figure until then came from a judged sweep, no sweep had been scored
against what maintainers later did, and no caller had acted on a sweep report. After the
rerun the user asked to "complete sweep experiments as well": volume, recall against the
maintainers' later consolidations, precision, and usefulness to a caller, under `v0.6.1`
(`v6`, no judge, [ADR-0027](../../decisions/0027-findings-are-facts-and-the-caller-decides.md)).

The [experiment entry](../../../experiments/logs/2026-12-15-phase1-sweep-usefulness.md) holds the
questions, scoring, metrics and decision. How a sweep works now is in the
[pipeline reference](../../reference/diff-check-pipeline.md#the-sweep-report) and the
[sweep guide](../../guides/running-a-sweep.md). This record holds what was done, in what
order, and what was decided on the way.

## What was built

All on `docs/sweep-experiments`, stacked on `docs/caller-rerun` (PR #93), which was not yet
merged when the effort started; nothing is committed yet, so no step has a commit of its own.
No package code changed.

| Step | What |
|---|---|
| S0 | The plan: four questions (volume X1, recall X2, precision X3, usefulness to a caller X4), the rerun's six cases plus two one-sided fixes as eight commits, each swept twice from a fresh home, a 100-group sample, one X4 session per case and arm. |
| S1 | The entry's pre-registered head (questions, a scoring rule for each, the decision rule, arms, dataset, config) and the run folder's drivers, configs and `ground-truth.json`, hashed in `head.sha256` before any run. |
| S2 | 16 sweeps (eight commits of hono, redis-py and toki, twice each), the mechanical recall scoring, the seeded sample, and 12 X4 sessions (arm S given the report, arm N not, six cases each). |
| S3 | The review: the 100 sampled groups judged by Claude Opus subagents at the user's request (two independent passes, then an adjudicator on disagreements; the passes agreed on 92 of 100), and the 117 X4 proposals, which the user accepted all without reading each. |
| S4 | Metrics and Decision added after the head (its hash unchanged), the index row filled in, and the backlog updated. |

## The result

By the pre-registered rule: **a sound list, not shown useful to a caller**
([Decision](../../../experiments/logs/2026-12-15-phase1-sweep-usefulness.md#decision)).

- **The list is stable and mostly real.** Two fresh sweeps of each commit gave byte-identical
  reports. Six of the eight targets were listed in both runs; E2 was missed by the statement
  floor and E3 by the cut. The sweep listed E1, the hono copy that `check` cannot reach (the
  caller rerun's search-scope miss). By the model judges, most sampled groups were real
  copies, every copy group among them.
- **The copies that mattered are buried.** On redis-py the sweep lists hundreds of groups a
  commit, and three of the four redis-py targets it listed came at ranks 251 to 459, behind groups that
  mostly join the sync and async stacks.
- **A caller did no better with the report.** Arms S and N each matched the maintainers on
  the same two of four extract cases (E1, E3) and kept both mirrors (K1, K2). No session
  given the report named E4's copies, which it listed at rank 302. One run per case and arm,
  so this is a lead, not evidence. And the test could hardly have passed: it needed arm S
  to match two more extract cases than arm N, but the report listed only two of the four
  (E1 and E4; the head foresaw the E2 miss), and N matched E1 without it. So the report
  could add one case at most, and "not shown useful" is weak evidence either way. The
  sharper finding is E4: listed, and not named.

The figures are in the entry's Metrics; this record does not restate them.

## Decisions taken along the way

The entry cites these by number (D1, D5, D6, D8, D9); the numbers are the effort's own and
are not the phase 0 decisions of the same names. D1 to D6 were accepted as recommended when
the user approved the plan (2026-12-15).

- **D0. What it is for:** the user, after the caller rerun: "Lets complete sweep experiments
  as well" (the rerun tested `check` only).
- **D1. X4 included, one session per case and arm** (six cases, two arms, 12 sessions): the
  only part that asks whether the report is useful to a caller.
- **D2. The commits to sweep:** the rerun's six cases plus two one-sided fixes (redis-py's
  RESP2 race guard, toki's `GitRepo._git`); sweeps run locally and send no code to a model.
- **D3. A sample of 100 groups,** stratified by kind (copy or near) and by repository: N1's
  bar for a precision claim.
- **D4. Each sweep twice from a fresh home**, to see whether recall is stable; both runs
  agreed exactly, so stability decided nothing.
- **D5. The shipped sweep defaults** (cut 0.85, top-k 10), unchanged, and no cut measured;
  no setting changes on this entry.
- **D6. Answers in a table in the run folder**, since `toki answer` cannot record an answer
  on a sweep group.
- **D7. Autopilot,** on the user's yes to the plan.
- **D8. All 117 X4 proposals accepted unread, at the user's request** ("For part 2 accept
  all"), so the proposal count carries no information.
- **D9. Model judges for the 100 groups, at the user's request** ("I trust the opus model"):
  a prompt from the entry's definitions, two passes (the second in reverse order), and a
  third agent on the items where they differed. Both prompts are in the run folder's
  `review/` (`prompt.md`, `adjudicator-prompt.md`).

**The caller rerun's D9**, which the entry also cites for the meaning of a yes on worth, is
that effort's decision on what a yes meant: a sound reading of the code and a change the user
would accept ([the caller rerun record](./2026-12-14-caller-rerun.md)). The entry quotes
that meaning where it cites it.

## Changes from the plan

The entry's [deviations](../../../experiments/logs/2026-12-15-phase1-sweep-usefulness.md#deviations-from-the-head)
list them. In short:

- **Precision scored by a model, not by the user.** The head said the user's answers; the
  decision applies its precision test to the model's in their place. When the experiment was
  scored that meant no audited precision claim; ADR-0029, accepted after it, counts the panel
  as the audit (below).
- **The proposal test carries no information**, since the user accepted every proposal.
- **The X4 allow-list did not bar the `Agent` tool.** Three sessions started subagents, and
  the twelve cost $35.91 against an estimate of $6–10.
- **One session's saved result held only a closing note**; its report was recovered from the
  transcript and scored from that.
- **The results first went in a file of their own** to keep the entry's whole-file hash; they
  were moved back into the entry after its 250-line head, which is what `head.sha256` hashes,
  as the caller rerun did, so the entry stays one file.

## Candidates for an ADR

- **Model judges may meet the audit.** ADR-0027, decision 12 (ADR-0015, decision 6) kept the
  report as leads until 100 sweep findings were audited under N1, which asked for a
  human-audited sample. After this experiment the user decided that an agent panel on Claude
  Opus 5.5 or above (two blind judges and an adjudicator) counts as the audit at every gate N1
  names: [ADR-0029](../../decisions/0029-an-agent-panel-may-audit-precision.md) (Accepted,
  2026-12-16). This experiment's panel predates the rule and misses two of its conditions
  (no model id recorded for each judge; the adjudicator had a clarification of worth the
  judges had not); the user decided (2026-12-17) that it counts all the same, as the sweep's
  first audit: 62 of 100 right. The report stays leads (ADR-0029, decision 4).

## What is left

- The sweep's order buries the copies that mattered —
  [backlog entry](../../backlog.md#the-sweeps-order-buries-the-copies-that-mattered)
- `toki answer` cannot record an answer on a sweep group —
  [backlog entry](../../backlog.md#toki-answer-cannot-record-an-answer-on-a-sweep-group)
- Nested-function pairs among the wrong groups —
  [backlog entry](../../backlog.md#the-sweep-can-pair-a-function-with-a-function-nested-in-it)
- The cut under the embedding instruction (L2 at 0.851, E3 missed) —
  [backlog entry](../../backlog.md#the-sweeps-cut-under-the-embedding-instruction)
- E2 under the statement floor —
  [backlog entry](../../backlog.md#real-consolidations-toki-misses)
- The trial driver's allow-list and the `Agent` tool —
  [backlog entry](../../backlog.md#trial-drivers-run-the-claude-cli-outside-claude_clipy)
- The rest of the sweep's open work —
  [backlog entry](../../backlog.md#the-full-repo-sweep)
- Record each judge's model id in the next panel audit (ADR-0029, decision 1); this one
  recorded the session's model only.
- Check a panel's answers against the user's on about 20 of the 100 groups —
  [backlog entry](../../backlog.md#no-agent-panels-answers-have-been-checked-against-a-persons)
- Next time, commit or push the entry's head before the first run, so that git shows the
  order and the pre-registration is not only self-attested (`head.sha256`'s time is written
  by the same session).
