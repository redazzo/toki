---
kind: decision
date: 2026-12-12
status: current
---

# ADR-0025: toki tells the calling agent the families of copies it finds, and the agent decides on an abstraction

- **Status:** Proposed
- **Date:** 2026-12-12
- **Builds on:** [ADR-0024](./0024-intentional-pair-without-ranges-passes-f1-on-its-units.md):
  the judge filters and the invoking LLM decides, with the user's yes. This ADR applies that
  split to families of copies as well as pairs.
- **Amends, once accepted:** [ADR-0015](./0015-report-only-sweep-for-copies-and-near-copies.md),
  only as far as the sweep's report gains a family section (decision 1); the abstractions
  design's stage 4 already said its family layer needs ADR-0015 amended.

## Context

toki judges one pair at a time. A new unit in a family of copies (sync and asyncio twins,
one adapter per framework, four copies of one retry step) is shown as one finding per member,
each judged alone. The [abstractions design](../backlog/abstractions-design.md) planned to
find families from a pair's company (statement-run hashes and cosine hits) and, in its
stage 5, to have the judge see a family and name the abstraction it calls for (the spec's
`consolidate_cluster`). Two runs on 2026-12-12 say both halves of that plan are weak. Neither
was pre-registered, so their figures are leads:

- **The company cannot see the families.** Stage 3's experiment
  ([log](../../experiments/logs/2026-12-12-abstractions-company-size.md)) found that three of
  four known families had no company: their members are edited copies, which share no exact
  statement run, and cosine hits stop at `top_k`. In the
  [trial repeat](../../experiments/logs/2026-12-12-judge-prompt-p6-trial-repeat.md),
  `in_company` was true on 117 of 119 `existing` candidates, whatever they were.
- **Families do show, in paths and history.** Most of the repeat's families were one symbol
  at one relative path under sibling roots (`packages/<framework>-query/src/…`, `redis/…`
  against `redis/asyncio/…`, hono's `adapters/*`). The rest were found by commits that changed
  members together (hono's `64d4cd22`, one BOM fix in four `createResult` copies; redis-py's
  `2669787b`, four copies of one retry step) or that reached one member late (hono's aws-lambda
  V2, 395 days after V1 and ALB).
- **The judge decides worst exactly where context matters.** Reviewers read 259 changed
  verdicts against the code. The pair judge was inconsistent on mirrored trees: like twins
  of pure logic, changed in lockstep, kept `intentional` in one place and flagged in another.
  About 8 of its "X lacks Y" claims were wrong, about code outside the unit it saw. Where
  history settled a case, the judge never saw that history. A judge shown a whole family
  would still see code only.
- **Many siblings are not copies.** 21 of 60 `existing` items in one reviewer's share were
  another router or another framework adapter: the same role, a different algorithm. An
  abstraction proposed for those would be noise.

The calling agent has what the judge lacks: the repository, its history, and the task.
ADR-0024 already lets it decide each pair with evidence. But the instruction text
(`src/toki/instructions.md`, written into each repository's `CLAUDE.md` by `toki setup`)
says: "Judge the pair in the finding. Do not widen it to other copies or propose extracting a
smaller part of it." That keeps a session from turning a duplicate check into a refactor, and
it also stops the agent from using what toki could tell it about a family.

## Decision

In the context of a duplicate check whose output a coding agent reads, facing families of
copies that a pair judge cannot see whole and a company that cannot find, we decided for
**toki finding families from facts and reporting them, and the calling agent deciding whether
an abstraction fits** (and against a judge that names the abstraction for a family, and
against keeping each pair alone) to achieve family-level advice that rests on the repository
and its history, accepting more for the agent to read and a result that is measured by the
agent's and the user's answers, not by a verdict.

1. **Families are facts.** toki finds a family from mirrored paths (one symbol at one
   relative path under sibling roots) and from co-change (members edited in the same commits),
   with hash proofs where they exist, not from a cosine cut or a company. For each family it
   reports its members and places, which members are mirrored, the commits that changed
   members together, the holes (a member that missed a commit the others got), and whether
   each side can import from the other (the module map, ADR-0012). No judge call makes these
   facts.
2. **No judge proposes an abstraction.** The pair judge screens: it says whether a pair does
   the same job, which removes most judged pairs (564 of 639 in the 2026-12-09 trials were `not_similar`). No
   prompt asks it, or a family judge, which abstraction to build. The spec's
   `consolidate_cluster` verdict is not enabled by a judge: a family-level proposal comes
   from the agent.
3. **The caller decides, under a guard.** When the family facts ship, the instruction text's
   "judge the pair, do not widen it" rule is replaced. The agent may propose an abstraction
   for a family, with evidence: the members, the co-change, the holes, the importability, and
   the failure that changing one member and forgetting another would cause (condition (1)).
   Keeping the copies stays the default. Siblings that do one role in different ways are not
   a family to share. The agent reports and asks; it changes nothing for a family without
   the user's yes, and a family-level change is not made in the session that found it unless
   the user says so. Each pair finding is still decided by the pair rules.
4. **What the agent reads is ranked and compact.** A family is one block (count, places,
   holes, the commits that changed members together), not one finding per member. Families
   with a hole come first. Precision before recall (N1) now applies to what the agent is
   shown, as well as to what the judge flags.

### Alternatives considered

- **A judge that names the family's abstraction (the design's stage 5).** It sees code, not
  history or the task, and the repeat shows the pair judge at its least reliable on exactly
  these calls.
- **Find families from the company.** Stage 3 found most families have none.
- **Keep the pair rule and only fold findings.** Fewer lines to read, but the agent still
  may not act on what the family shows, and the holes, the most useful fact, go unsaid.
- **Give the judge the repository and its history.** Dearer per pair, and the caller already
  has both.

## Consequences

- **Positive:** a session sees a family as one thing, with the drift that makes it worth
  sharing named as a fact. The judge's work narrows to the screen it does well. Fewer
  judge calls on mirrored families.
- **Negative / accepted trade-offs:** the agent reads more per family and can be wrong: it
  may lean to tidy-up refactors or to doing nothing. The evidence rules and the user's yes
  are the check, so they stay. A family-level outcome is measured from `toki answer` and
  `toki history`, the agent's decisions and the user's `right` or `wrong`, not from a verdict
  against labels. Mirrored-path detection must be told what counts as a sibling root for
  each layout. Co-change adds git calls to a check (N2): it is read for delivered findings
  only.
- **Invariants this protects:** no family fact comes from a judge; no change is made for a
  family without the user's yes; each pair is still judged by the pair rules.

## References

- [Abstractions design](../backlog/abstractions-design.md), 2.3 and stages 4 and 5, revised
  with this proposal.
- The instruction text, `src/toki/instructions.md` (the pair rule this replaces when the
  facts ship), and the toki section of `CLAUDE.md`.
- Backlog: [Find the abstraction a family of copies calls
  for](../backlog.md#find-the-abstraction-a-family-of-copies-calls-for),
  [A fix to one side of a mirrored pair prints many `intentional`
  findings](../backlog.md#a-fix-to-one-side-of-a-mirrored-pair-prints-many-intentional-findings),
  [The coding agent kept a real copy whose two sides had already
  drifted](../backlog.md#the-coding-agent-kept-a-real-copy-whose-two-sides-had-already-drifted).
