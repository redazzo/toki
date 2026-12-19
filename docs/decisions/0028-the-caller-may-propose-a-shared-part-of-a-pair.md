---
kind: decision
date: 2026-12-14
status: superseded
---

# ADR-0028: The caller may propose extracting a part that both sides of a pair share

- **Status:** Superseded by [ADR-0035](./0035-findings-are-facts-and-the-caller-decides-each-one.md) (2026-12-20). Accepted (2026-12-14), on the user's decision that day, after their review of
  the 49 findings of `feat/remove-judge`'s duplicate check.
- **Date:** 2026-12-14
- **Amends:** [ADR-0026](./0026-the-caller-finds-families-in-the-findings.md): decision 3's
  last clause, "the agent still proposes no smaller part of a pair", is replaced by decision 1
  below. The rest of decision 3, the family rule, stands.
- **Builds on:** [ADR-0027](./0027-findings-are-facts-and-the-caller-decides.md): toki
  judges nothing, and the calling agent decides every finding, with the user's yes before any
  change.

## Context

The instruction text (`src/toki/instructions.md`, which `toki setup` writes into each
repository's `CLAUDE.md`) tells the calling agent to decide each finding on its pair alone,
"and do not propose extracting a smaller part of it".
[ADR-0025](./0025-families-are-facts-for-the-caller.md) gave the reason, that it keeps a
session from turning a duplicate check into a refactor, and ADR-0026 kept the rule.

The rule decides a pair as two whole units. Two functions can do different jobs and still
share one step: in toki's own check of `feat/remove-judge` (2026-12-14),
`experiments/floor_search.py` `open_target` and `experiments/fragment_retrieval.py`
`open_harness` read different datasets, but each ends by loading a build into a `Harness`
in the same four lines (`floor_search.py`'s `harness()`). Changing that step on one side and
not the other would make the two experiments measure against different units without saying
so, and both sides can import a shared one. The agent decided keep, because the whole
functions differ and the rule forbade naming the step. The user answered that the finding is
right and the keep "kinda wrong ... as we need to introduce the ability to pull out common
parts from a function".

The [family rule trial](../../experiments/logs/2026-12-13-abstractions-family-rule-trial.md)
(2026-12-13) ran a text that allowed the shared smaller part, beside a looser condition for
extraction. The caller used the smaller-part allowance three times: right in E1 and E2 (the
line parser redis-py's maintainers later extracted), wrong in K1 (a step of a sync and async
mirror the maintainers keep). The trial had no arm under the shipped text, so it does not
separate the allowance's effect from the looser condition's; this decision takes the
allowance only, under the shipped conditions.

## Decision

In the context of a calling agent deciding toki's findings one pair at a time, facing pairs
whose whole functions differ but which share one step, we decided for **letting the agent
propose extracting a part both sides share, under the same two conditions as a whole pair**
(and against keeping the pair rule, and against a looser condition for parts) to achieve
advice on the copy that is really there, accepting that the agent will sometimes propose a
part the maintainers would keep.

1. **A shared part may be proposed.** When the two pieces of a finding do different jobs but
   a part of each (a step, a loop, a run of statements) does the same one, the agent may
   recommend extracting that part. The pair's two conditions apply to the part: (1) changing
   it on one side and not the other would make the program wrong or inconsistent, and the
   agent names that failure; (2) both sides can import the shared code, and the agent says
   from where. Evidence is file and line, as for a pair.
2. **Keep stays the default.** A common part that is boilerplate (a guard, an error check, a
   request wrapper, a handler skeleton) that has never drifted is kept, as for a pair. The
   agent records the part in its decision's evidence: `toki answer --agent --decision
   extract` with the part's lines on both sides.
3. **Nothing else changes.** Each finding is still decided on its own pair; other copies are
   for the family rule; the agent reports and asks, and changes nothing without the user's
   yes.

### Alternatives considered

- **Keep the pair rule.** The agent keeps missing a shared step inside two functions that
  differ, as in the case above, and the user has to find it.
- **The trial text's looser condition** (extract when one shared function would be simpler
  for every caller). Not taken: the trial did not show its effect, and it was not asked for.

## Consequences

- **Positive:** a finding whose copy is one step of two different functions can lead to the
  right extraction. The agent's evidence names the part, so the user can check it.
- **Negative / accepted trade-offs:** more proposals for the user to answer, and some wrong
  ones: the trial's K1, where a mirror kept on purpose had drifted, is the kind to expect.
  The guard is the two conditions, the keep reasons, and the user's yes. The rule ships
  before a trial of its own; a paired run of the six trial cases under the old and new text
  is a backlog entry, and how agents use the rule is read from their recorded answers.
  `toki answer` has no field for the part: its lines live in the evidence text.
- **Invariants this protects:** no change is made for a finding without the user's yes; the
  two conditions decide every extraction, whole or part.

## References

- [ADR-0026](./0026-the-caller-finds-families-in-the-findings.md), amended.
- The [family rule trial](../../experiments/logs/2026-12-13-abstractions-family-rule-trial.md).
- The backlog's [review of the remove-judge check](../backlog/remove-judge-check-review.md).
- The instruction text, `src/toki/instructions.md`, and the toki section of `CLAUDE.md`.
