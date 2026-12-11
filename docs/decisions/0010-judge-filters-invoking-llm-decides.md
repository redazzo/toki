---
kind: decision
date: 2026-11-26
status: superseded
---

# ADR-0010: The judge filters, the invoking LLM decides, and the user approves

- **Status:** Superseded by [ADR-0024](./0024-intentional-pair-without-ranges-passes-f1-on-its-units.md)
- **Date:** 2026-11-26
- **Builds on:** [ADR-0007](./0007-claude-judges-for-any-target.md): the judge may run on any
  repository the coding agent works on.

## Context

The spec has the judge choose what to do with a match, and only findings that pass the
delivery rule reach the agent. In a smoke test on three branches of a private repository
(2026-11-26):

- Of 323 pairs the judge called 291 `not_similar`, 22 `intentional` and 10 actionable. All
  three actionable findings were right. Twenty dismissals were looked at; none was a missed
  duplicate.
- It called a copy of an identical function `intentional`, guessing how the two sides are
  built. An LLM with the repository chose a shared file and cited one that both sides import.
  That is one finding and one run, with a prompt that pushes towards sharing.
- 15 pairs were dropped because the judge gave no line ranges. By the totals all were
  `intentional`. The judge prompt does not ask for an empty list there, but the judge often
  gives one.

## Decision

In the context of report-only use in a coding session, facing a judge that sees two units and
not the repository, we decided for **a judge that filters, an invoking LLM that decides with the
repository at hand, and a user who approves** (and against acting on the judge's verdict, and
giving the judge the repository) to achieve advice that rests on evidence, accepting more
reading by the invoking LLM and the user.

1. **A report may show the invoking LLM every finding except `not_similar`**, whatever its
   `delivery`. The LLM reports what it would do, with evidence. It edits nothing for a
   finding without the user's yes.
2. **The delivery rule is unchanged.** It still governs what an agent may act on without the
   user.
3. **An `intentional` finding needs no line ranges when the judge supplies them** and the new
   unit is `added`. On a `modified` unit nothing shows that the match touches the change (F1),
   so it is still dropped. An actionable verdict still needs ranges, and so does `intentional`
   when alignment supplies them.
4. **A bad range still drops the pair, fresh or cached.** The cache entry names the guardrail
   its ranges failed.

### Alternatives considered

- **Act on the judge's verdict.** It guesses about code it cannot see.
- **Give the judge the repository.** Slower and dearer per pair, and the invoking LLM already
  has it.
- **Ask for ranges harder, in a new prompt.** It needs a new prompt version and an experiment,
  and throws away paid judgements until then.

## Consequences

- **Positive:** an added copy the judge sets aside as `intentional` can be looked at again.
- **Negative / accepted trade-offs:** some findings show no lines, only both units and the
  reasoning. More findings per run, all report-only. A cache entry written before this
  decision does not name its guardrail, so an `intentional` one with bad ranges reads as one
  with none, and is kept; so is a `not_similar` one, as before.
- **Invariants this protects:** a finding without ranges is never delivered or escalated.
- **No new config version.** No setting N4 lists changes and cached verdicts stay valid;
  delivery is the same for every pair. The findings under one version grow by the kept ones.
