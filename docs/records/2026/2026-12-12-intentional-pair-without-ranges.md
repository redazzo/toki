---
kind: record
date: 2026-12-12
status: current
---

# An `intentional` pair with no ranges is checked on the whole of both units

**Date:** 2026-12-12 · **Status:** on branch `fix/intentional-no-ranges-f1`
**Design:** the backlog entry this closes, "An `intentional` pair with no ranges is dropped
on a modified unit", option (c), chosen by the user;
[ADR-0024](../../decisions/0024-intentional-pair-without-ranges-passes-f1-on-its-units.md),
which supersedes [ADR-0010](../../decisions/0010-judge-filters-invoking-llm-decides.md)
because its decision 3 required the drop.

Stage 7 accepts an `intentional` judgement with no `matched_ranges`, but stage 8's
`outside_changed_lines` check (F1) then dropped every such pair whose new unit was
`modified`: with no range, none could overlap a changed line. That threw away the finding
toki exists for, the twin of a function a fix changed. In the
[p6 against p5 field replay](../../../experiments/logs/2026-12-12-judge-prompt-p6-trial-replay.md),
`p5` gave no ranges for 60% of its `intentional` verdicts (`p6` for 4%), the check dropped
152 pairs under `p5` and 55 under `p6`, and under `p5` the preact `useBaseQuery` twin of
TanStack Query's `ed20b6d75` was dropped this way.

How it works now: [the pipeline reference, stage 8's range
checks](../../reference/diff-check-pipeline.md). This record holds what changed and why.

## What was built

- `check_ranges` in `src/toki/stages/merge_emit.py`: an `intentional` pair with no ranges
  is checked as if its one range were the whole of both units, for the F1 check only. It
  passes when either unit has a changed line; its finding still has no ranges.
- Tests in `tests/test_merge_emit.py`: such a pair on a modified unit is kept, with no
  ranges; it is still dropped when neither unit has a changed line; an `intentional` pair
  whose ranges miss the changed lines is still dropped.

## Decisions taken along the way

- **A new ADR first.** The backlog entry said only option (b) touched ADR-0010, but its
  decision 3 dropped these pairs by name, so (c) replaces it too; the design read caught
  this. ADR-0024 restates ADR-0010 with decision 3 rewritten, as the decisions README asks
  when a numbered decision is replaced.
- **Option (c), the whole units, for the F1 check only.** It shows the twin whenever its
  unit changed, whatever the judge's habit with ranges, keeps one rule for every verdict,
  and costs no judge call. Rejected: (a), letting an `intentional` pair with no ranges pass
  as `not_similar` does, which gives the same output on modified units but a second rule;
  and (b), treating it as `ranges_missing`, which still loses the twin unless the pair is
  re-asked at one more judge call (N2).

## What is left

- More `intentional` findings to read, which the folding in [A fix to one side of a mirrored
  pair prints many `intentional`
  findings](../../backlog.md#a-fix-to-one-side-of-a-mirrored-pair-prints-many-intentional-findings)
  would cut.
- For these pairs any changed line counts, the case [A small edit flags duplication that
  was already there](../../backlog.md#a-small-edit-flags-duplication-that-was-already-there)
  is about.
