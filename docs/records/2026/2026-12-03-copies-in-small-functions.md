---
kind: record
date: 2026-12-03
status: current
---

# Copies in small functions: F4's floor measured at 4 and not adopted

**Date:** 2026-12-02 (planning) to 2026-12-03 · **Status:** open, on branch
`test/small-functions`, not yet merged into `main`
**Before it:** [real copied fragments](./2026-12-02-real-copied-fragments.md).

On the real fragment set, 34 of the 50 copies search missed were F4 drops: the donor or host
function is under `min_statements` 5, so it is neither indexed nor checked (typeorm 13,
ionic-framework 21; [the fragment search](../../../experiments/logs/2026-12-02-fragment-real-search.md#metrics)).
No experiment ever chose 5. The work asked whether a floor of 4 finds those copies at a cost
the judge can bear, and whether the judge then calls them actionable. It found them, but
the judge set most of them aside, so the floor stays 5.

How it works now: nothing in the product changed. F4 and `min_statements` 5 are as the
[pipeline reference](../../reference/diff-check-pipeline.md) and `config/v1.toml` say; the
runners are in [`experiments/README.md`](../../../experiments/README.md) ("Floor search",
"Floor judged", "Floor sweep"); what the measurement leaves open is in the backlog's
["F4 drops short re-implementations"](../../backlog.md#f4-drops-short-re-implementations).
This record holds what was built, in what order, and what was decided on the way.

## What was built

One branch for the whole effort (autopilot), cut from `main` at `a4b6745`, after the
copied-fragments effort merged (PR #39). All of it is experiments and docs.

| Step | What |
|---|---|
| S0 | Analysis and plan (2026-12-02), reviewed before approval. All 34 drops are 4-statement functions, because the harvest seeds every copy at 4 statements, so floor 4 recovers them by construction and the set cannot judge floors below 4. A node-count arm was dropped: it finds no more than floor 4 at any N; at 20 and 30 nodes it indexes more than floor 4, and at 40 and 50 nodes (−4% to +31% over floor 5) it recovers few drops and loses found cases |
| S1 | New `experiments/floor_search.py`: arms `floor5` and `floor4`, v1 search only; survival per arm, each excluding by its own controls; function pairs added and dropped per patch; a diff-side reading (each newly admitted function searched as a diff touching it would search it, against a seeded sample of functions of 5 statements or more); `summary.json` with the rule's three stops. It holds v1-only copies of the helpers the window runners took with them (`check_manifest`, `make_base`, `open_target`) |
| S2 | Both arms run on `fragments-real-v1`, plus hono's `reimpl-v1`/`reimpl-v2` retrieval and the sweep's counts on hono. New `experiments/floor_sweep.py` (sweep judge calls with `runner.FlagAllJudge`, no model) and two configs, `experiments/configs/phase1-floor4.toml` and `phase1-floor4-sweep-hono.toml` ([log](../../../experiments/logs/2026-12-03-phase1-floor-search.md)). `check_manifest` now skips the set's builder and its config, which PR #39 changed without changing the set |
| S3 | New `experiments/floor_judged.py`: collects floor 4's added pairs (checked against S2's run), draws a seeded sample, judges resumably under `p1`, writes a blind labelling sheet and the rule's summary ([log](../../../experiments/logs/2026-12-03-phase1-floor-judged.md)) |
| S4 | No ADR, no spec change. `docs/backlog.md`: the F4 entry rewritten with what was measured; its node-count part with S0's counts; the issue #25 entry, with a new part "Copies of fewer than 4 statements"; hash proof's trigger marked met and its step 4 given the reading below |
| S5 | Skipped: no config v2 |
| S6 | This record |

Tests: `tests/test_floor_search.py` (each arm at its own floor, the diff side excluding the
function itself, the summary against the baseline, the manifest check),
`tests/test_floor_sweep.py` (the sweep counted within the budget and without),
`tests/test_floor_judged.py` (stand-in pairs, the draw, majority verdicts with a missing
answer counted as harm, the blind sheet, resuming and stopping at a usage limit). All use
port fakes, no GPU.

## What the runs showed

- **Search ([log](../../../experiments/logs/2026-12-03-phase1-floor-search.md#metrics)).**
  Floor 4 recovers 29 of the 34 drops (0.853), all 14 labelled worth acting on among them,
  and loses no case floor 5 finds; survival 0.828 against 0.595. The diff side holds on every
  repository: newly admitted functions reach fewer pairs than the sample. Index-side cost,
  added function pairs per control patch: typeorm 0.839, mikro-orm 0.674, ionic-framework
  **1.472** against a bar of 1.0 (1.229 without its largest patch). The index grows 13–25%.
  On hono no hit is lost and reimpl-v2 `r004` is found; the sweep goes from 98 to 103 judge
  calls, far under its budget of 300.
- **Judged under `p1` ([log](../../../experiments/logs/2026-12-03-phase1-floor-judged.md#metrics)).**
  858 calls, none failed, about 20 minutes. Benefit fails: only 2 of the 14 newly found worth
  copies get an actionable verdict (0.143, Wilson 0.040–0.399); the other 12 are
  `intentional` on every call, the code "too small to share". Harm is low: 1 of 70 held-out
  patches and 0 of 21 newly admitted functions had an added pair judged actionable and
  labelled not worth. Only 3 of 286 judged pairs were actionable, all with a set label, so
  no blind label was needed.
- **Two gates on one idea.** F4 and `p1`'s "real and substantial" rule both treat small code
  as noise, so lowering the floor alone hands on copies the judge then sets aside. Size is
  related to worth but does not decide it. On the set's 162 hash-equal duplications, all 95
  labelled worth carry the kind `copy` and all 67 not worth `idiom` or `mirror`, but the kind
  is the labeller's reason for the label, not independent evidence; and 4 of the 12 copies
  `p1` set aside were first labelled not worth, so "`p1` is wrong about short copies" is
  likely rather than settled. By form and named nodes, the share worth acting on is verbatim 20–39 0.61, 40–59
  0.75, 60+ 1.00; renamed 0.29, 0.59, 0.92. A normalised-equal hash proves copying; it does
  not decide worth for small renamed copies.
- **`not_similar` stays.** Asked whether hash proof makes `not_similar` unneeded: no. It is
  used on the cosine path, in the sweep's dismissal and in stage 8, and an equal normalised
  hash also covers code of the same shape and different content, the `idiom` labels. A first
  wording in the backlog proposed dropping it for proven copies; it was corrected before
  close-out: the judge is told what the hash proved (`not_similar` ruled out only for a
  verbatim copy), and size alone is no reason for `intentional` on a proven copy.

## Decisions taken along the way

The effort's questions lived in its working folder. Two were the user's:

- **Go on past a failed cost bar (D10, the user).** By the search rule, written before the
  run, ionic-framework's index-side cost meant stop. The user chose to go on, so the judged
  run's harm test would decide on precision (N1). Both the log's Decision and the logs index
  record it as an override.
- **Floor 4 not adopted (D11, the user, after discussion).** The judged rule failed on
  benefit; `min_statements` stays 5 and `config/v1.toml` is unchanged. The readings point to
  hash proof instead: find copies below the floor by equal normalised hash and tell the
  judge what the hash proved, so size alone is no reason for `intentional` on a proven copy.

Under autopilot, unanswered questions took their recommendations (`assumed`):

- **Two arms, floor 5 and floor 4 (D2).** No node-count arm and no floors 3 or 2: on this
  set they add only cost. The node counts went into the backlog instead.
- **The search rule (D3):** recovery of at least 80% of the drops with at most 1 case lost;
  added pairs per control patch at most 1.0 on each repository; the diff side at most the
  sample's mean plus 1.0.
- **The judged rule (D4):** `p1`, v1's judge settings, three calls a pair, majority; at
  least half of the newly found worth copies actionable; at most 5% harm on held-out patches
  and on newly admitted functions, labelled blind.
- **Copies under 4 statements out of scope (D6).** A harvest at `RUN = 2` or 3 waits in the
  backlog for a second real miss of issue #25's shape.
- **Split S1 only if over size (D8).** It was over, but not split (below).

## Changes from the plan

- S1, S2 and S3 each ran over the session-size guideline (about 530, 520 and 700 lines,
  mostly runners, logs and config copies). D8's split of S1 would have moved only the
  diff-side part, about 70 lines, and S2 needed both, so nothing was split.
- S5 was skipped and S4 took the plan's failed branch: backlog entries instead of an ADR and
  a spec change.
- The plan named a branch per session; under autopilot all sessions ran on one mother branch,
  `test/small-functions`.
- S3's judge took about 20 minutes of wall time, not the hours the plan expected.

## What is left

- Hash proof, the next effort, with its own analysis, spec change and ADR —
  [backlog entry](../../backlog.md#prove-copies-by-normalised-hash-before-the-judge)
- Floor 4 again once short proven copies are judged differently —
  [backlog entry](../../backlog.md#f4-drops-short-re-implementations)
- A node-count floor, on a set with shorter copies —
  [backlog entry](../../backlog.md#a-node-count-floor-instead-of-a-statement-count)
- Copies of fewer than 4 statements, and issue #25 —
  [backlog entry](../../backlog.md#copies-of-fewer-than-4-statements)
