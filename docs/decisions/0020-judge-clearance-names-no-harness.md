---
kind: decision
date: 2026-12-05
status: superseded
---

# ADR-0020: The judges are cleared for any repository a Claude coding agent works on, whatever runs toki

- **Status:** Superseded by [ADR-0027](./0027-findings-are-facts-and-the-caller-decides.md) (2026-12-14). Accepted (2026-12-05), on the user's approval of the stand-alone effort's plan
  and its design. Written under autopilot, with the wording of decision 1 taken as
  recommended; the user confirmed it at the review of pull request #48.
- **Date:** 2026-12-05
- **Work record:** [toki made a tool of its own](../records/2026/2026-12-05-toki-stand-alone.md)
- **Amends:** [ADR-0007](./0007-claude-judges-for-any-target.md), decision 2: its first
  condition, "the harness's coding agent works on that repository", reads as decision 1
  here. Its second condition and its decisions 1 and 3 stand.
- **Builds on:** [ADR-0010](./0010-judge-filters-invoking-llm-decides.md): the invoking LLM
  that reads the findings is the coding agent this clearance rests on.

## Context

N5 says no source code leaves the approved environment unless the service receiving it is
cleared for it. ADR-0007 cleared both judge backends for a repository under two conditions:
the harness's coding agent works on it, and the account's terms are accepted for that code.
Its reason was that "toki runs inside the Yotamake harness, after a coding agent (Claude
Code) has written the diff", so the judge sends Anthropic a subset of code that agent has
already sent. ADR-0014 (decision 3, for `experiments/llm.py`) and ADR-0015 (decision 7, for
sweep pairs) reuse those conditions and repeat the words "the harness's coding agent".

toki is becoming a tool of its own, installed and run in any repository with no harness
around it ([ADR-0019](./0019-toki-review-is-a-command-in-the-package.md)). The reason for
the clearance never needed the harness: it needs a Claude coding agent that already sends
the repository's code to Anthropic. The wording does need it, and read literally it clears
nothing once toki runs outside Yotamake. A stand-alone tool also brings a case ADR-0007 did
not have to name: a person who runs toki by hand on a repository no coding agent works on.

## Decision

In the context of the judges' clearance (ADR-0007), facing a condition worded for one
harness, we decided for **the same condition without the harness: a Claude coding agent
works on the repository** (and against clearing any repository the account's holder chooses,
or keeping the wording) to keep the clearance resting on the reason given for it, accepting
that toki cannot check the condition and that a run by hand on other code is the user's own
to clear.

1. **The first condition names no harness.** Both judges (`judge_backend` `cli` and `api`)
   are cleared for any repository **a Claude coding agent works on**, under the account's
   accepted terms. A Claude coding agent is Claude Code or another agent that sends the
   repository's code to Anthropic in order to work on it, inside a harness or not. The
   argument is ADR-0007's, unchanged: the judge sends code that agent has already sent, to
   the same company, and adds no new recipient.
2. **The second condition stands as written.** The terms of the account in use are accepted
   for that code: the subscription the `claude` CLI is logged in to, or the organisation
   that owns the API key. A change of account, terms or settings means the clearance is
   checked again.
3. **A run by hand on any other repository is outside the clearance.** When a person runs
   `toki review`, `toki check` or `toki sweep` on a repository that no Claude coding agent
   works on, this ADR does not clear the judge for it. Whoever runs it must first clear it
   themselves: decide that the code may go to Anthropic under the account in use. toki does
   not and cannot check either condition; the install guide and the instruction text toki
   prints say so plainly.
4. **What reuses ADR-0007's conditions inherits this wording.** ADR-0014, decision 3
   (`experiments/llm.py`) and ADR-0015, decision 7 (sweep pairs) apply ADR-0007's two
   conditions; where they say "the harness's coding agent", they mean the condition as
   decision 1 states it. Neither decision changes.

### Alternatives considered

- **"Any repository the account's holder chooses to run toki on."** Simpler for a tool run
  by hand, but wider: the holder's choice becomes the clearance, and it no longer follows
  from the reason ADR-0007 gives, which holds only where an agent already sends the code.
  ADR-0007 rejected clearing "any repository outright" for the same reason.
- **Keep ADR-0007's wording.** Then no run outside Yotamake is cleared, though the reason
  holds for it, and every doc that states the rule names a harness toki no longer needs.
- **Supersede ADR-0007 with a full restatement.** The change replaces no numbered decision:
  decision 2 still clears both backends under the same two conditions, and this is
  ADR-0007's first amendment. One reworded condition does not need the whole rule again.
- **Have toki check the condition.** It cannot know whether an agent works on a repository,
  nor what an account's terms allow.

## Consequences

- **Positive:** the clearance reads the same whatever runs toki; no risk already accepted
  changes; the case of a hand run on other code is named instead of left to inference.
- **Negative / accepted trade-offs:** the condition rests on the user's honesty about how
  they use toki, as it always did; a reader of ADR-0007, ADR-0014 or ADR-0015 has to read
  "the harness's coding agent" through this ADR; the guide and the instruction text carry a
  warning that the code cannot enforce.
- **Invariants this protects:** source code leaves the environment through either judge
  only from a repository a Claude coding agent works on, under the account's accepted terms;
  the other routes keep their own clearances (ADR-0005, ADR-0014).

## References

- [ADR-0007](./0007-claude-judges-for-any-target.md): the clearance this amends.
- [ADR-0014](./0014-experiments-send-cleared-target-code-to-an-llm.md), decision 3, and
  [ADR-0015](./0015-report-only-sweep-for-copies-and-near-copies.md), decision 7: the
  decisions that reuse it.
- [Architecture reference](../reference/architecture.md#where-code-can-leave-the-machine):
  the egress routes and the conditions.
