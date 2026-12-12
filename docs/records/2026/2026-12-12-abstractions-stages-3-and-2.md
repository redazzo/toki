---
kind: record
date: 2026-12-12
status: current
---

# Abstractions stages 3 and 2, and the 0.5.0 release prepared

**Date:** 2026-12-12 · **Status:** open (on `feat/abstractions-trial-release`, not yet
merged)
**Design:** [the abstractions design](../../backlog/abstractions-design.md), stages 2 and 3,
whose plan was reviewed and merged as PR #83. **Before it:** [A finding carries its pair's
company](./2026-12-12-pair-company.md) (stage 1).

Stage 1 put a pair's company in the finding, which fired stage 3's trigger: a pre-registered
experiment on whether the company's size separates families of copies from idioms written
twice. The user asked for stage 2, a unit near both sides that may already do the pair's job,
to be built in the same effort although its trigger had not fired (no known positive), and
for a release so that installs get the `company:` line and the new instruction text. The
work ran as one autopilot effort of six sessions; the installed trial in another repository
waits for the release.

How it works now: [the pipeline reference, stage 4's `Existing`, stage 8's `existing` and the
findings schema](../../reference/diff-check-pipeline.md#findings-schema); the experiment is
in [its log entry](../../../experiments/logs/2026-12-12-abstractions-company-size.md). This
record holds what was built, in what order, and what was decided on the way.

## What was built

All on `feat/abstractions-trial-release`, uncommitted until the merge question; it lands as
one commit, with the version bump as its own commit after it.

| Step | What |
|---|---|
| S0 | Analysis and the plan; the stage 2 plan and stage 3 pre-registration went into the design doc as PR #83 for review (`af814c5`, `18a3267`, `2f8ba95`; merged `e53867c`) |
| S1 | Stage 3, arm (i): `experiments/company_size.py` (`pin` fixes the set before any store is read, `run` scores it), `experiments/configs/abstractions-company.toml`, the log entry with the pre-registration copied before the run, its outputs under `experiments/logs/runs/2026-12-12-abstractions-company-size/`, the new experiment tag `abstractions` |
| S2 | Arm (ii) not run (D5 below); recorded in the log and the design doc. No code |
| S3 | `Existing` and `EXISTING_KEPT` (3) in `model/findings.py`, `Pair.existing`; the pure `callees(unit)` in `model/units.py`; `_with_existing` in `stages/search.py`, one batched function-level search on the matches' vectors after the pairs are final, with `_cosine_pairs` now handing on each diff function's hits |
| S4 | `existing_of` in `stages/merge_emit.py` (allowed, unknown, or a `forbidden` candidate dropped); `Finding.existing` and its JSON key after `company`; the pipeline reference, the spec's schema, CLAUDE.md's shared-code list and the design doc's stage 2 as built |
| S5 | Release preparation: the two backlog entries the stages serve, the upgrade guide's verdict-key note now naming 0.5.0. The version strings wait for the bump commit |

Tests: `tests/test_model.py` (`callees`; `Existing` unset at first), `tests/test_search.py`
(a unit near both sides is a candidate; a proven pair's bucket members, a function both
sides call, a block pair and a hash-only side are not; a diff function is never a candidate;
at most three, nearest first, in one search; `f-b74ca9c0`'s shape names none),
`tests/test_merge_emit.py` (allowed only when both sides may import, a forbidden candidate
dropped for the next, `None` for not searched and none found, the fallback's `dir:` module,
the JSON), and the pinned findings JSON in `tests/test_pipeline.py`.

## What the experiment found

Arm (i) came out **unseen**. Fifteen of the 59 negatives read have a company (counts 7, 2
and thirteen of 1), so the set was measurable, but three of the four families have none: the
redis-py recorder's shared code is three statements a function, under a run's four, so it
forms no run at any floor, and the re-auth listeners and the `scan_iter` loops form runs that
no other function shares. Only lit-query has a company, of 2. So the company, built from
equal statement-run hashes, cannot see most families; co-change would not fix that and was
not run, and stage 4's trigger did not fire.

## Decisions taken along the way

- **Stage 3 before stage 2** (D4). Stage 3 changes no production code and its result does
  not depend on stage 2.
- **Arm (ii) skipped, by the user's choice after arm (i)** (D5). Its pre-registered decision
  needs at least three of the four families told their company, and only one has one, so
  its up to 84 `claude` calls could decide nothing.
- **Stage 2 built ahead of its trigger, report-only and in the JSON only** (D3). With no
  positive to test on, and a cosine pair's candidate likely a third near-copy, `toki check`
  prints nothing for it and the instruction text does not mention it until real output has
  been read by hand. Rejected: printing the design's two text forms now.
- **Candidates as the merged design doc has them** (D7): up to three on the pair, nearest
  the new unit first; `in_company` marks a company member (always so on a cosine pair, never
  on a proven one, whose bucket is left out); only a function both sides call is excluded,
  since one only the match calls is the case where the new unit re-wrote it inline; a
  `forbidden` candidate is dropped so an importable runner-up is not lost behind it.
  `importable` reuses `Dependency` rather than a new type.
- **`null` in the JSON both when not searched and when none was found.** `Pair.existing`
  tells them apart (`None` and `()`), but a reader can tell an unsearched pair from its
  levels and its `null` cosine, so the finding keeps one shape.
- **One batched search per run.** The search runs before the judge, so it covers every
  function pair with both vectors, not-similar ones included. The design's N2 rule, once "at
  most one index search per finding", now reads "one batched index search per run".
- **The tag, push and installed trial wait for the merge** (D1, D2): each needs the user's
  yes, and the trial changes another repository.

## Changes from the plan

- Arm (ii) and co-change were not run (above).
- The plan's `existing:` line in `toki check`'s text and the instruction text's line were
  left out; stage 2 is JSON-only, as the reviewed design doc says.
- The release stops at preparation: no version string changed on the branch, as for
  v0.4.0, so the bump is the effort's last commit.

## What is left

- Printing `existing` and the instruction text's line, after a hand read of real output; and
  stage 2's positive, still to find — the design's
  [stage 2](../../backlog/abstractions-design.md#stage-2--built-existing)
- A company that can see the families — [backlog
  entry](../../backlog.md#a-pairs-company-cannot-see-most-families-of-copies)
- Tag `v0.5.0`, push, and run the installed tool in the trial repository — [backlog
  entry](../../backlog.md#run-the-installed-toki-check-end-to-end-in-the-trial-repository)
