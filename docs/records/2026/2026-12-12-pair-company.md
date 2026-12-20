---
kind: record
date: 2026-12-12
status: historical
---

# A finding carries its pair's company

**Date:** 2026-12-12 · **Status:** merged into `main` (PR #82, merge `9b1a038`)
**Design:** [the abstractions design](../../backlog/abstractions-design.md), stage 1 and
section 2.1, which serves two backlog entries: [Point a finding at the abstraction that
already exists](../../backlog.md#point-a-finding-at-the-abstraction-that-already-exists)
and [Find the abstraction a family of copies calls
for](../../backlog.md#find-the-abstraction-a-family-of-copies-calls-for).

toki judges one pair at a time, so a finding could not say that the pair is two of many
copies of one rule. `search` already saw every function sharing a proven run, and every hit
above the cut, but kept only the bucket's size (`Proof.bucket`), which `toki check` did not
print. Stage 1 keeps those units as the pair's company, report-only. Neither entry's trigger
had fired; the user started the stage anyway.

How it works now: [the pipeline reference, stage 4's company and the findings
schema](../../reference/diff-check-pipeline.md#findings-schema). This record holds what was
built and what was decided on the way.

## What was built

| Step | Branch | Commit | What |
|---|---|---|---|
| 1 | `feat/pair-company` | `2a1a754` | `Company` and `Member` in `model/findings.py`, on `Pair` and `Finding`; `search` fills them (a proven pair's bucket, a cosine pair's other hits); `merge_emit` carries them; `toki check` prints a `company:` line; the instruction text, the spec's schema, the pipeline reference and the check guide describe it |
| 2 | `feat/pair-company` | `8a35459` | PR #82's review: the line counts the match openly and prints only past the pair; the overlap rule after a pair's sides swap; the site page, CLAUDE.md's toki section and two doc corrections |

Tests: `tests/test_search.py` (a proven company is the bucket `proof.bucket` counts, nearest
first, with its run; a swapped pair's company, in both diff orders; a merged pair takes the
proven company; a cosine company's hits and `at_least`), `tests/test_model.py` (the JSON's
cap of 8 and `Company.reversed`), `tests/test_merge_emit.py` (the finding carries it),
`tests/test_check.py` (the printed line), and the pinned findings JSON in
`tests/test_pipeline.py`.

## Decisions taken along the way

- **Every member is kept; the JSON lists 8.** The counts, files and modules are over all
  of them, and a pair whose sides swap can be turned exactly. Rejected: keeping only 8 and
  the counts, which loses the spread when the match leaves the shown members.
- **A proven company keeps the match among its members**, so `count` equals `proof.bucket`
  as the design asks. The review found that this made every proven finding print "1 other
  function", read as a third copy; the line now prints only when more than the match shares
  the run, and names the match ("the match and 2 other functions share the run …"). A
  cosine company leaves the match out, so the two count differently, which the schema says.
  Rejected: taking the match out of the members, which breaks `count == proof.bucket`.
- **A proven pair named the other way round is built from its new unit.** Its bucket is
  re-sorted by nearness to that unit, the old new unit takes the match's place, a diff
  function nested in the new unit leaves (the review's case), and `proof.bucket` counts the
  same set. Rejected for now: running `_matches` for every diff function and taking the new
  unit's own lookup, the exact form, which costs a restructure of `_hash_pairs` for a case
  that two diff functions share a run.
- **Modules by the F14 fallback.** `search` does not see the module map (ADR-0012, decision
  5), so under `module_map = "repository"` a finding's module count can disagree with its
  `scope`. Counting spread in `merge_emit` is the fix if stage 3 reads spread there.
- **CLAUDE.md's toki section copied from the new text**, as `toki setup` would write it, so
  sessions here explain the line they now see.

## Changes from the plan

- The design's sample line, "1 of 74 functions with this run", became "the match and 73
  other functions share the run at new lines …, 74 functions in 2 files and 2 modules".
- A cosine company's count is at most `top_k - 1` as the design says, but `top_k` when two
  diff units pair from the other unit's search and the match is not among the new unit's
  own hits.

## What is left

- Stages 2 to 5 of the [abstractions design](../../backlog/abstractions-design.md): stage 2
  (`existing`) and stage 3 (the first experiment) now wait only on their own conditions.
- A repository set up before this change keeps the old instruction text until `toki setup`
  runs again, and `toki status` does not say so: [`toki status` does not say when a
  repository's toki section is out of
  date](../../backlog.md#toki-status-does-not-say-when-a-repositorys-toki-section-or-skill-is-out-of-date).
