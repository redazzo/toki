---
kind: record
date: 2026-11-29
status: historical
---

# Track B: copies found but not judged (closed after S4)

**Date:** 2026-11-29 · **Status:** complete (stopped early by choice, Q16)
**Before it:** [Fragment detection](./2026-11-24-fragment-detection.md),
[Phase 1 readiness](./2026-11-29-phase-1-readiness.md).

Three backlog entries say the same thing from different sides: copied fragments are found
but the judge does not call them duplicates ("Copied fragments are found but not judged
duplicates", High), the judge calls verbatim copies `intentional` ("Verbatim copies judged
`intentional`", High), and copying can be proved by a normalised hash without asking the
judge ("Prove copies by normalised hash before the judge"). The 2026-11-25 judged fragment
run had failed because the planted lines made no sense in their hosts, so the plan was to
build a realistic set of inline copies, search and judge it under `p1`, label pairs by hand,
try a new prompt, and decide windows, the prompt and hashing at a gate (S8) from the logs.

The effort ran S1–S4 and then stopped. S5–S8 were skipped: synthetic inline copies need an
invented reason to exist in their host, which brings back the implausibility the set was
meant to remove. Real copies are to come from the full-repo sweep's first step
([the sweep design](../../backlog/sweep-design.md)), as a new effort.

How it works now: the verdict cache key is in the
[configuration reference](../../reference/configuration.md) ("Versions") and the
[pipeline reference](../../reference/diff-check-pipeline.md) (stages 5 and 7); the runners
and dataset formats are in [`experiments/README.md`](../../../experiments/README.md). This
record holds what was done and what was learned.

## What was built

One branch per session, cut from `main`.

| Step | What |
|---|---|
| S1 | The verdict cache keys on `Config.verdict_cache_version`: the config version plus the judge's identity (prompt, backend, model, effort, ranges source), not the version alone (PR #30). Changing the judge under one version no longer reuses its old verdicts. Upgrading drops every cached verdict once, so the first checks re-judge ([upgrade guide](../../guides/upgrading-yotadiff.md), step 5). Three suppress tests had looked verdicts up by the pair fingerprint instead of the verdict key, so they passed without testing the cache; fixed |
| S2 | The parser counts named nodes per statement (`StatementNode.nodes`, stored in the units JSON, `None` in older builds); the user chose a real node count over a token stand-in (Q2). New runner `experiments/hash_match.py` measures hash proof offline (PR #31; [log](../../../experiments/logs/2026-11-29-fragment-hash-match.md)) |
| S3 | `experiments/fragment_inline.py`: one blind model call per donor function writes a new function in a random host file of the donor's module that inlines the donor's body; token alignment, with identifiers as one kind, finds the copied run; every rejection is counted by reason. Claude reviews every kept case and the user spot-checks 10 (Q3, Q4) (PR #32) |
| S4 | Two generations, neither frozen ([v1 log](../../../experiments/logs/2026-11-29-fragment-inline-v1.md), [v2 log](../../../experiments/logs/2026-11-29-fragment-inline-v2.md)). Donors may hold a sub-block (Q14), so the pool is 196 at the pinned commit (81 without one) |

## What was learned

- **Hash proof is feasible.** Runs of 4 flat statements, stride 1, with at least 20 named
  nodes find 91% of `partial-v1`'s eligible verbatim plants and 94.5% of `fragments-v1`'s,
  hit no control, add 0.425 other pairs a patch, and all 20 sampled hono collisions were
  copies. The collision evidence is thin, though: mostly hono's mirrored adapters and 12
  independent function pairs, 4 of them borderline. An insert or delete loses about half
  of the edited copies. Building it would need an ADR reversing part of ADR-0008.
- **A random host makes the model invent a purpose.** v1 kept 80 of 196 donors, short of
  the 120 the freeze rule asks for: 71 of its 92 `short_run` answers copied at least 80% of
  the donor's tokens, and a hand-read sample of them nested the copy in a closure or
  callback, or edited a statement mid-run (Q15). v2's prompt asks for the copy in the function's own body and its run allows one
  uncopied statement. It kept 126, but the hand review dropped 32: 26 functions the host
  had no need for, 2 copies feeding nothing, and 4 that would not run (3 with bad import
  paths, found by a mechanical check). That left 94. Most drops are the same flaw the
  2026-11-25 set had, so the user stopped the effort (Q16).
- **Copies nested in a closure** are a real kind of copy that no set tests (backlog).
- **The donor pool is small**: 196 functions at the pinned commit (81 without a
  sub-block), across 7 modules.

## Decisions on the way

Questions Q1–Q16 lived in the effort's working folder. The ones that last: Q1 (key the
verdict cache on the judge's identity; a full-config digest goes to the index-settings
backlog entry), Q2 (a real node count), Q14 (donors may hold a sub-block; the
`sub_blocks` key separates them), Q15 (prompt v2 and a one-gap run rather than a second
host per donor), Q16 (stop). S1 amended N4's cache key under the rule N4 already stated,
so it needed no ADR. The gate's decisions on windows (Q8) and hashing (Q11) were not made.
S3 went over the session size guide (about 520 lines) and was kept as one session without
asking the user.
