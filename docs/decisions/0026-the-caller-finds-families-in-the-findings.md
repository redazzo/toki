---
kind: decision
date: 2026-12-13
status: superseded
---

# ADR-0026: The calling agent finds families of copies in toki's findings, and toki computes none

- **Status:** Superseded by [ADR-0035](./0035-findings-are-facts-and-the-caller-decides-each-one.md) (2026-12-20). Accepted (2026-12-13), on the user's yes; amended 2026-12-14
- **Date:** 2026-12-13
- **Supersedes:** [ADR-0025](./0025-families-are-facts-for-the-caller.md). Its decision 1
  (toki finds families from mirrored paths and co-change) and decision 4 (a ranked family
  block) are withdrawn; its decisions 2 and 3 stand, restated here.
- **Builds on:** [ADR-0024](./0024-intentional-pair-without-ranges-passes-f1-on-its-units.md):
  the judge filters, the invoking LLM decides, with the user's yes.

## Context

ADR-0025 had toki propose each shown finding's family of copies from facts: members by
mirrored path (the config's `mirror_roots`) and by co-change in each unit's line history,
with the holes (commits that changed some members and not others). A family block would
replace the "judge the pair, do not widen it" rule in the instruction text once a
measurement showed the method found families without showing many sibling groups.

That method was built on 2026-12-13 and measured, pre-registered, by the abstractions
design's stage 4 ([log](../../experiments/logs/2026-12-13-abstractions-families.md)). No arm
passed. Mirror and co-change together found 1 of the 4 known families and 9 of the 18 named
ones, against 7 of the 11 siblings, and 53% of the groups read blind were siblings or
unrelated code. Every unrelated group came from co-change: neighbouring functions in one
file, or a function and the one it calls. Mirror links were precise but need roots set by
hand for each repository. In the field re-run, redis-py's mirror links were all real
sync/async pairs and most of its co-change links were noise.

Two observations point away from a better detector:

- **The calling model already sees families in the report.** In earlier sessions, the
  agent reading `toki check`'s findings spotted likely abstractions from the findings
  themselves (the user's experience). Stage 4's 18 named families were named by review
  passes over toki's sweep and check reports, with no family facts, and those passes told
  siblings from copies, which co-change cannot. That set is defined by what readers named,
  so it shows that readers can find families, not what they miss; and the readers were
  review passes, not a coding session reading its own check.
- **The agent already reads the history.** In the field re-run, the redis-py session, with
  no family facts, ran `git log -L` on both sides of each of its 13 findings, as the
  instruction text asks, and grounded each decision in it.

What stops the agent acting on a family it sees is the instruction text's rule, "Judge the
pair in the finding. Do not widen it to other copies", not a missing fact.

## Decision

In the context of a duplicate check whose report a coding agent reads, facing families of
copies that the agent can see across findings but may not act on, we decided for **the
instruction text letting the agent propose one abstraction for a family it finds, under a
guard, with toki computing no family facts** (and against toki finding families from paths
and history, and against keeping each pair alone) to achieve family-level advice from the
reader best placed to give it, accepting that families toki's findings do not point at go
unnoticed.

1. **toki computes no families.** `toki check` reports pair findings, each with its
   `company:` line where it has one, as before ADR-0025. It reads no line history for
   families and prints or saves no family facts. The families stage built for ADR-0025 is
   removed; its experiment's log and outputs stay.
2. **No judge proposes an abstraction for a family** (ADR-0025's decision 2, unchanged). The
   pair judge screens pairs. The spec's `consolidate_cluster` verdict stays reserved and no
   judge answers it.
3. **The caller decides, under a guard** (ADR-0025's decision 3, now on its own). The
   instruction text replaces "do not widen it" with a family rule: after deciding each
   finding on its pair, the agent may propose one abstraction for a family the findings
   show, looking for its other members in the repository, but only when, as for a pair,
   it names the failure that changing one member and forgetting another would cause and
   every member can import the shared code, with evidence (file and line). It lists the
   members, says from `git log -L` on each whether one was changed without the others, and
   in a large family says which members it did not read. Siblings that do one job in
   different ways are left out. Keeping the copies
   is the default. The agent reports and asks, and makes no change for a family in the
   session that found it unless the user says so. Each finding is still decided by the pair
   rules, and the agent still proposes no smaller part of a pair.

### Alternatives considered

- **Ship mirror-root families only.** The precise half of the method, but it finds nothing
  until someone writes each repository's roots, and what it finds the agent can see from
  the paths in the findings.
- **Keep the stage, JSON only.** No reader uses it, and it adds git calls to every check
  within the time budget (N2) for facts the measurement found unreliable.
- **Keep the pair rule.** The agent keeps seeing families it may not name.

## Consequences

- **Positive:** the family rule ships now, on the evidence that the agent reads families
  well. `toki check` loses the families stage's git calls and its code.
- **Negative / accepted trade-offs:** a family whose other members no finding points at is
  found only if the agent looks. Holes are no longer listed: the agent finds drift by
  running `git log -L` on each member, as the pair rules already ask. The agent may lean to
  tidy-up proposals; the evidence rules and the user's yes are the check. The rule ships
  without a trial of its own case: the three field trials on 2026-12-13 each gave one
  two-member finding or none, so they show the rule does no harm on a single pair, not that
  agents use it well on a family of three or more. How well agents use it is read from
  their reports in field trials: `toki answer` records one finding at a time, so no family
  proposal is recorded where `toki history` can count it (a backlog entry).
- **Invariants this protects:** no family fact or abstraction comes from a judge; no change
  is made for a family without the user's yes; each pair is still decided by the pair rules.

## References

- [ADR-0025](./0025-families-are-facts-for-the-caller.md), superseded, and its
  [stage 4 measurement](../../experiments/logs/2026-12-13-abstractions-families.md).
- The [families record](../records/2026/2026-12-13-families-as-facts.md): what was built,
  measured and removed.
- The instruction text, `src/toki/instructions.md`, and the toki section of `CLAUDE.md`.
- [Abstractions design](../backlog/abstractions-design.md).

## Amendment, 2026-12-14

[ADR-0028](./0028-the-caller-may-propose-a-shared-part-of-a-pair.md) replaces decision 3's
last clause, "the agent still proposes no smaller part of a pair": the agent may now propose
extracting a part both sides of a pair share, under the pair's two conditions. The rest of
decision 3, the family rule, and decisions 1 and 2 stand.
