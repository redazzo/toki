---
kind: decision
date: 2026-12-03
status: superseded
---

# ADR-0016: Statement windows are removed; search compares units only

- **Status:** Superseded by [ADR-0036](./0036-copies-are-proven-by-normalised-hash-and-search-has-no-statement-windows.md) (2026-12-20). Accepted, amended 2026-12-14
- **Date:** 2026-12-03
- **Supersedes:** [ADR-0008](./0008-statement-windows-for-fragments.md): all six of its
  decisions are replaced. Windows are no longer an index level, a search path or a config
  setting.
- **Amends:** [ADR-0013](./0013-index-if-missing-reuses-a-published-build.md): decision 2
  (a build without the windows the config wants is not reused) drops out; `--if-missing`
  reuses a build by commit and config version alone.
- **Builds on:** [ADR-0001](./0001-pipes-and-filters-with-hexagonal-edges.md): the stages,
  ports and composition root stay as they are.

## Context

ADR-0008 added statement windows to find copied runs of statements that line up with no unit,
and kept them off (`windows_enabled = false`) until a judged run passed a rule written before
it. That rule was never met:

- **Judged, on planted copies.** Of 60 plants, none was judged a duplicate at `high`
  confidence and 7 at any confidence. In the reasons read by hand, the judge called the planted
  lines stray or pasted by mistake, so the set, not only windows, was in question
  ([judged run](../../experiments/logs/2026-11-25-fragment-judged.md)). The built search had
  found what the experiment found on all 472 synthetic cases
  ([built check](../../experiments/logs/2026-11-25-fragment-built-check.md)).
- **Searched, on real copies.** `fragments-real-v1` holds copied fragments harvested from
  three public repositories (typeorm, mikro-orm, ionic-framework), with labels written before
  any score ([the set](../../experiments/logs/2026-12-02-fragment-real-set.md)). The search,
  with windows at 0.75 and their pairs capped at `top_k` per new function, was scored on its
  162 duplications against a rule written before the run
  ([real search](../../experiments/logs/2026-12-02-fragment-real-search.md)):
  - survival with windows was 0.603 (76 of 126 after exclusions; Wilson 0.516–0.684), against
    a bar of 0.9. v1 alone reached 0.595 (75 of 126). Windows found three cases v1 did not,
    one of which counts under the rule.
  - Windows added 1.290 pairs per control patch on typeorm and 1.651 on mikro-orm, against a
    limit of 1.0 on each repository (ionic-framework 0.500).
  - 34 of the 50 misses were copies whose host or donor function is under `min_statements`:
    such a function is neither indexed nor checked, so it gets no windows either.
- **Edited copies** are where windows did better: 0.800 against v1's 0.600 on the set's 20
  edited cases left after exclusions, outside the rule. Control cost was over 1.0 on two of the
  three repositories there too.
- **Cost.** Windows multiply the index: 5739 window vectors beside 2999 units on typeorm, 6898
  beside 3661 on mikro-orm. The code spans the model, `search`, `merge_emit`, the composition
  root, the store and the vector index.

The user decided on 2026-12-02, on these figures, that windows do not work on real copied
fragments and are removed, with no judge calls spent on the real set.

## Decision

In the context of stages 2 to 4, facing copied fragments that line up with no unit, we decided
for **search that compares functions with functions and sub-blocks with sub-blocks only, with
no statement windows** (and against keeping windows off but built, or keeping them for edited
copies) to keep the index, the search stage and the config to what a measured result supports,
accepting that such a fragment is found only when v1's unit pairs find it.

1. **No statement windows.** The index holds functions and sub-blocks. There is no window
   level, no window search, no window score on a pair or in the findings JSON, and no
   `windows_enabled` or `window_threshold` setting.
2. **The delivery rule's embedding condition** is the pair's cosine reaching
   `embedding_threshold`, as before ADR-0008.
3. **A missed fragment is an accepted miss** under precision before recall (N1). The largest
   share of the misses, copies in functions under `min_statements`, is a separate problem from
   windows and is not decided here.
4. **Exact normalised matching is left open.** ADR-0008 rejected it in favour of windows; this
   ADR does not carry that rejection over. Proving copies by normalised hash (backlog, "Prove
   copies by normalised hash before the judge") changes the index schema and gets its own ADR
   when it is built.

### Alternatives considered

- **Keep windows built but off.** Code across the model, two stages, the composition root and
  two adapters, and a level in the index, for a path no config may turn on, with no result
  that would justify turning it on.
- **Keep windows for edited copies.** Their better showing rests on 20 cases outside the rule,
  with control cost over the limit on two repositories, and no judged run.
- **Judge the real set first.** A judge cannot rescue a search that adds one case over v1.

## Consequences

- **Positive:** the index shrinks to its units, and an index build embeds only them. Search,
  `merge_emit`, the composition root, the store, the vector index and `Config` lose a path that
  no shipped config used.
- **Negative / accepted trade-offs:** a copied run that is neither a whole function nor a
  sub-block, inside a function v1 does not pair with its donor, is missed. Edited copies of
  that kind have no search path. The store's `windows` count, added by its first migration,
  is left in the schema rather than migrated away, written NULL. The vector index no longer
  writes `window` files; it ignores those of older builds on load and still prunes them. The
  experiment runners that imported the removed code (the fragment built-check, judged and
  real-search runners) are deleted with their tests; their logs and outputs stay, and git
  history holds the code they ran.
- **Invariants this protects:** every vector in the index belongs to a unit that can be
  judged, suppressed, cached and reported.

## References

- [Real search](../../experiments/logs/2026-12-02-fragment-real-search.md), the decisive run,
  and [the real set](../../experiments/logs/2026-12-02-fragment-real-set.md).
- [Judged run](../../experiments/logs/2026-11-25-fragment-judged.md) and
  [built check](../../experiments/logs/2026-11-25-fragment-built-check.md), the earlier
  fragment runs.
- [Hash match](../../experiments/logs/2026-11-29-fragment-hash-match.md), the offline
  measurement behind the hash-proof backlog entry.

## Amendment, 2026-12-14

[ADR-0027](./0027-findings-are-facts-and-the-caller-decides.md) removes the judge and, with it, the delivery rule. Decision 2, the delivery rule's
embedding condition, lapses: `embedding_threshold` is search's cut, and every pair over it
is shown to the caller. Decisions 1, 3 and 4 stand.
