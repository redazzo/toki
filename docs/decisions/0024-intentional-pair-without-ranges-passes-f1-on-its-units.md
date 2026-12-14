---
kind: decision
date: 2026-12-12
status: superseded
---

# ADR-0024: The judge filters, the invoking LLM decides, and an `intentional` pair without ranges is checked on its whole units

- **Status:** Superseded by [ADR-0027](./0027-findings-are-facts-and-the-caller-decides.md) (2026-12-14). Accepted 2026-12-12.
- **Date:** 2026-12-12
- **Work record:** [An `intentional` pair with no ranges is checked on the whole of both
  units](../records/2026/2026-12-12-intentional-pair-without-ranges.md)
- **Supersedes:** [ADR-0010](./0010-judge-filters-invoking-llm-decides.md): decisions 1, 2
  and 4 carry over unchanged; decision 3 no longer drops an `intentional` pair without
  ranges on a `modified` unit.
- **Builds on:** [ADR-0007](./0007-claude-judges-for-any-target.md): the judge may run on any
  repository the coding agent works on.

## Context

ADR-0010 (2026-11-26) let the judge filter and the invoking LLM decide, with the repository
at hand and the user's yes; its context, a smoke test on three branches of a private
repository, still holds. Its decision 3 let an `intentional` finding have no line ranges when
the judge supplies them, but only on an `added` unit: on a `modified` unit nothing showed
that the match touches the change (F1), so stage 8's `outside_changed_lines` check dropped
it.

That drop hides the finding toki exists for. A fix to one copy is a change to a `modified`
unit, and its twin is most often judged `intentional`. A field replay of the four 2026-12-09
trials' checks under prompts `p5` and `p6`
([log](../../experiments/logs/2026-12-12-judge-prompt-p6-trial-replay.md); not
pre-registered, so its figures are leads):

- `p5` gave no ranges for 906 of 1,510 cached `intentional` verdicts (60%), `p6` for 29 of
  814 (4%). Both prompts ask for ranges; leaving them out is the model's habit.
- `outside_changed_lines` dropped 152 pairs under `p5` and 55 under `p6`.
- Under `p5` the preact `useBaseQuery` twin of TanStack Query's `ed20b6d75`, the react fix
  that preact got 89 and 147 days later, was judged `intentional` with no ranges and shown
  nowhere.

## Decision

In the context of report-only use in a coding session, facing a judge that sees two units and
not the repository, we decided for **a judge that filters, an invoking LLM that decides with
the repository at hand, and a user who approves** (and against acting on the judge's verdict,
and giving the judge the repository) to achieve advice that rests on evidence, accepting more
reading by the invoking LLM and the user.

1. **A report may show the invoking LLM every finding except `not_similar`**, whatever its
   `delivery`. The LLM reports what it would do, with evidence. It edits nothing for a
   finding without the user's yes.
2. **The delivery rule is unchanged.** It still governs what an agent may act on without the
   user.
3. **An `intentional` finding needs no line ranges when the judge supplies them.** On a
   `modified` unit, F1 checks such a pair as if its one range were the whole of both units:
   it passes when either unit has a changed line. Stage 1 emits a `modified` unit only when
   it holds a changed line, so on any unit stage 1 builds such a pair always passes. The
   whole units stand in for this check only; the finding still has no ranges. An actionable verdict still needs ranges, and so
   does `intentional` when alignment supplies them.
4. **A bad range still drops the pair, fresh or cached.** The cache entry names the guardrail
   its ranges failed.

### Alternatives considered

- **Act on the judge's verdict.** It guesses about code it cannot see.
- **Give the judge the repository.** Slower and dearer per pair, and the invoking LLM already
  has it.
- **Keep ADR-0010's drop on a `modified` unit.** It throws away, after paying for it, the
  finding that names a one-sided fix.
- **Let an `intentional` pair without ranges skip F1**, as `not_similar` does. The same
  output on every unit stage 1 builds, but a second rule beside the one every other verdict
  follows.
- **Ask for ranges harder, in a new prompt** (carried over from ADR-0010). It needs a new
  prompt version and an experiment, and throws away paid judgements until then. `p6` gives
  ranges far more often, but no prompt makes the model give them every time.
- **Treat an `intentional` answer without ranges as missing ranges, and ask again.** Still
  loses the twin unless the pair is re-asked, at one more judge call per pair (N2).

## Consequences

- **Positive:** an `intentional` twin of a changed function that the judge gave no ranges
  is shown, at no extra judge call. This covers only pairs with no ranges: an `intentional`
  pair whose ranges miss the changed lines is still dropped, and in a one-sided fix the new
  lines are the part the twin lacks, so a judge that names the shared region precisely can
  still lose the twin (backlog: "An `intentional` pair whose ranges miss a one-sided fix is
  dropped").
- **Negative / accepted trade-offs:** some findings show no lines, only both units and the
  reasoning. More findings per run, all report-only, and on a `modified` unit any changed
  line counts for such a pair, even where the likeness predates the diff (backlog: "A small
  edit flags duplication that was already there"). A cache entry written before ADR-0010
  does not name its guardrail, so an `intentional` one with bad ranges reads as one with
  none, and is kept; so is a `not_similar` one, as before. On a `modified` unit such an
  entry was dropped by F1 until this decision, and is now shown.
- **Invariants this protects:** a finding without ranges is never delivered or escalated:
  only `intentional` findings may lack ranges, and they are report-only.
- **No new config version.** No setting N4 lists changes and cached verdicts stay valid; the
  findings under one version grow by the kept ones, so `toki history` counts from before and
  after 2026-12-12 under one version are not like for like.

## References

- `check_ranges` in `src/toki/stages/merge_emit.py`; `check_ranges` in
  `src/toki/stages/judge.py` (stage 7's range guardrails).
- [The pipeline reference, stage 8's range checks](../reference/diff-check-pipeline.md).
