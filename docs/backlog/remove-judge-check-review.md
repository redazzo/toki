---
kind: reference
status: current
updated: 2026-12-26
---

# Review of the remove-judge branch's duplicate check

**Date:** 2026-12-14 · **Status:** in progress

What the user's review of one `toki check` run raised: the check of the `feat/remove-judge`
branch ([PR #90](https://github.com/redazzo/toki/pull/90)) under `v6`, 49 findings against
`main` at `fe4644e`. This file holds only items from that run; the
[backlog](../backlog.md#review-of-the-remove-judge-branchs-duplicate-check) links here.

## Let the caller propose extracting a smaller part of a pair

- **Added:** 2026-12-14
- **Status:** trialled; a change is due by the rerun's rule. The rule is changed by
  [ADR-0028](../decisions/0028-the-caller-may-propose-a-shared-part-of-a-pair.md)
  (2026-12-14). The [caller rerun](../../experiments/logs/2026-12-14-phase1-caller-rerun.md#decision)
  ran its text: harmful by that entry's rule on the stricter reading of one session, useful
  on the other (below). Left: the change that entry's rule asks for, a new ADR narrowing
  the part allowance, which [ADR-0044](../decisions/0044-the-driving-model-decides-and-acts-on-findings-without-asking.md),
  decision 2, now holds (for example, no part proposal on a pair the repository documents as
  mirrored); the verdict rests on one session read either way, so the user decides when it is
  written. Also left: the run of the text before ADR-0028 on
  E3 that
  [the family rule entry](../backlog.md#trial-the-family-rule-on-a-family-and-record-family-proposals)
  names.
- **Trigger to act:** the next change to `src/toki/instructions.md`, or another part
  proposal on code a repository keeps mirrored on purpose.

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

The [caller rerun](../../experiments/logs/2026-12-14-phase1-caller-rerun.md#question-2-abstractions)
(2026-12-14, `v0.6.1`, two runs of the six cases with toki and two without) used the
allowance well on E2 (both runs proposed the line tokenizer the maintainers later extracted)
and on the planted E1. On K1 one session extracted the non-network part of the sync and
async `discover_master` and their caught-error tuple, citing a real drift; the other kept
the pair and offered the same part. The maintainers keep that mirror, and redis-py's
`AGENTS.md` names it; the text before ADR-0028 kept it. Its decision rule read this as
harmful (K fails, on the stricter reading of the second session). The user answered yes to
all of run 1's part proposals, K1's included (a yes meant a sound reading of the code and a
change the user would accept), and called every finding right, so no answer marks a part
proposal wrong: on K1 the user would take what the maintainers' history, and so the rule,
scores as harm. Weigh that before narrowing the allowance. One change a new ADR could weigh: no part proposal on a pair
the repository documents as mirrored.

**Worth.** Lets the caller name the shared step where two functions do different jobs
around it, the case a whole-pair rule cannot reach; the cost is wrong extractions like K1's.
