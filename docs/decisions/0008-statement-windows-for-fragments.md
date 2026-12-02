---
kind: decision
date: 2026-11-24
status: superseded
---

# ADR-0008: Statement windows find copied fragments, and put forward their functions

- **Status:** Superseded by [ADR-0016](./0016-no-statement-windows.md)
- **Date:** 2026-11-24
- **Builds on:** [ADR-0001](./0001-pipes-and-filters-with-hexagonal-edges.md): the stages,
  ports and composition root stay as they are.

## Context

Search compares functions with functions and sub-blocks with sub-blocks. A copied run of
statements that is neither has only its whole function's vector, where it is diluted. Measured
on hono, retrieval only:

- v1 finds 2 of 49 copied statement runs and 0 of 26 partial blocks
  ([baseline](../../experiments/logs/2026-11-24-fragment-retrieval-baseline.md)).
- On 60 such cases with edited copies, at equal cost (mean added function pairs per check at
  most 0.5), windows on both sides at 0.75 find 83% on average, windows on the diff side only
  64%, exact normalised matching 53%, alignment before the cut 39%, v1 17%
  ([edits](../../experiments/logs/2026-11-24-fragment-edits.md)). The edits are synthetic, and
  no judge was run.
- The windows add 1,687 vectors to an index of 1,061.

Suppression (F10) needs a current vector for both units of a pair, from the diff or the index.
The verdict cache, F9's merge and the findings schema know functions and sub-blocks.

## Decision

In the context of stages 2 to 4, facing copied fragments that line up with no unit, we decided
for **statement windows indexed beside the units, whose hits put forward the pair of enclosing
functions** (and against judging windows or merged regions, diff-side windows, exact matching
and alignment before the cut) to find those fragments with one more judge call per function
pair and no new kind of finding, accepting a larger index and a judge that reads whole
functions to find a fragment.

1. **A window is 5 consecutive statements of a function that passes F4 and has more than 5.**
   Index side: every second start. Diff side: every start, kept when the window holds a changed
   line. Windows are embedded like units (same representation and transform).
2. **Windows are an index level, not a finding level.** `Level.WINDOW` exists for the
   `VectorIndex` and the store. No window reaches stages 5 to 8.
3. **A hit at or above `window_threshold` (0.75) puts forward the two enclosing functions** as
   one pair, once per pair of functions, with the best window cosine in `Scores.window`. A pair
   search already found keeps its own cosine and gains the window score.
4. **Exclusion (F3) covers windows:** a window of an excluded function is excluded before
   ranking. Diff windows are searched against the index only, not against each other.
5. **The delivery rule's embedding condition** holds when the function cosine reaches
   `embedding_threshold` or the window cosine reaches `window_threshold`.
6. **Off by default** (`windows_enabled = false`). A config turns it on only after a judged run
   passes a rule written before it.

### Alternatives considered

- **Judge the window pair.** The judge would see 5 statements of a longer copy, without context.
- **Judge a merged region.** It has no vector in the index, so a suppressed region would raise
  in stage 5 and fail the check open; it also needs a new level in the cache, merge and schema.
- **Diff-side windows only.** No index growth, but 64% against 83% at equal cost.
- **Exact normalised matching.** Cheapest (0.11 added pairs a check), but one inserted or
  deleted statement defeats it (16 of 58, 21 of 60).
- **Alignment before the cut.** 39%, and it needs node vectors for every candidate.
- **Leave it.** Precision first (N1) allows a miss, but this one is near total for two shapes.

## Consequences

- **Positive:** suppression, the verdict cache, F1's changed-line check and F9's merge work
  unchanged, since they still see function pairs.
- **Negative / accepted trade-offs:** an index build embeds about 2.6 times as many units. New
  `Config` fields change every config digest. A store and index built before need rebuilding,
  and `IndexInfo` needs the first SQLite migration. A pair suppressed as `intentional` hides
  later fragments between the same two functions until either function's code changes enough
  to change its fingerprint. Two new functions in one diff that share a fragment are not
  caught. A finding's public-API and scope checks read the whole functions.
- **Unmeasured:** whether the judge finds a fragment in two whole functions, and precision.
  Prompt `p1` calls some verbatim copies `intentional`. The judged run settles both before any
  config turns this on.
- **Invariants this protects:** no window is judged, suppressed, cached or reported.

## References

- [The option comparison](../../experiments/logs/2026-11-24-fragment-options.md) on verbatim
  copies, whose rule favoured noisy cuts.
- [The spec](../specifications/Yotamake-Diff-Driven-Similar-Function-Detection.md): F1 to F4,
  F6, stages 2 to 4.
