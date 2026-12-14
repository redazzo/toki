---
kind: reference
status: current
updated: 2026-12-14
---

# Review of the remove-judge branch's duplicate check

**Date:** 2026-12-14 · **Status:** in progress

What the user's review of one `toki check` run raised: the check of the `feat/remove-judge`
branch ([PR #90](https://github.com/redazzo/toki/pull/90)) under `v6`, 49 findings against
`main` at `fe4644e`. This file holds only items from that run; the
[backlog](../backlog.md#review-of-the-remove-judge-branchs-duplicate-check) links here.

## Let the caller propose extracting a smaller part of a pair

- **Added:** 2026-12-14
- **Status:** in progress. The rule is changed by
  [ADR-0028](../decisions/0028-the-caller-may-propose-a-shared-part-of-a-pair.md)
  (2026-12-14), shipped before a trial of its own. Left: the paired run of the six trial
  cases under the old and the new text, in
  [the family rule entry](../backlog.md#trial-the-family-rule-on-a-family-and-record-family-proposals),
  and the user's answers to the agents' part proposals.
- **Trigger to act:** the next field trial, or a part proposal the user answers wrong.

Until ADR-0028, the instruction's pair rule said "Decide each finding on its pair alone, and do not propose
extracting a smaller part of it" (`src/toki/instructions.md`, and this repository's
`CLAUDE.md`, which `toki setup` writes from it).
[ADR-0025](../decisions/0025-families-are-facts-for-the-caller.md) (superseded) gave the
reason, that it keeps a session from turning a duplicate check into a refactor, and
[ADR-0026](../decisions/0026-the-caller-finds-families-in-the-findings.md), which superseded
it, kept the rule. The user asked for the rule to allow a smaller part, from a finding in
this run: `experiments/floor_search.py` `open_target` against
`experiments/fragment_retrieval.py` `open_harness`. As whole functions the two differ by the
dataset each reads; the last step of each, loading a build into a `Harness`, is the same four
lines (`floor_search.py`'s `harness()`), and both sides can import a shared one. The rule
kept the agent from proposing that part: it decided keep, and the user answered that the
finding is right and the keep "kinda wrong", "as we need to introduce the ability to pull out
common parts from a function".

The [family rule trial](../../experiments/logs/2026-12-13-abstractions-family-rule-trial.md)
ran a text that allowed the smaller part: the caller used it three times, right twice (E1,
and E2, the line parser redis-py's maintainers later extracted) and wrong once (K1, a part
of a sync and async mirror the maintainers keep). Changing the rule goes against ADR-0026's
text, so ADR-0028 amends it; the paired run would say whether the allowance does more good
than harm.

**Worth.** Lets the caller name the shared step where two functions do different jobs
around it, the case a whole-pair rule cannot reach; the cost is wrong extractions like K1's.
