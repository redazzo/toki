---
kind: record
date: 2026-12-02
status: current
---

# Judge prompt p3: a labelled sweep pair set, and a prompt that failed its rule

**Date:** 2026-12-02 · **Status:** open (branch `test/judge-prompt-p3`, not yet merged)
**Before it:** [Track B: copies found but not judged](./2026-11-29-copy-judging.md),
[sweep step 1](./2026-11-29-sweep-step1.md), [sweep step 2](./2026-11-30-sweep-step2.md).

The backlog entry "Verbatim copies judged `intentional`" (High) waited for real copies to
test a new prompt on, and the sweep supplied them: on hono `p1` called verbatim copies of
specific logic `intentional` because they sat in "parallel, self-contained modules", and on
the private repository most copies it called `intentional` were short guards that differ
only in literals. The work built a labelled set from the sweep runs' hand reads, drafted a
prompt `p3` from its development part, and ran a pre-registered `p1`-against-`p3`
experiment, to adopt `p3` only if it passed. It did not pass, so nothing reached production.

How it works now: the set's runners in [`experiments/README.md`](../../../experiments/README.md)
("Judge prompt"), the prompt versions in the
[pipeline reference](../../reference/diff-check-pipeline.md) (stage 7, "Prompt"), the run in
[its log entry](../../../experiments/logs/2026-12-02-judge-prompt-p3.md). This record holds
what was built, in what order, and what was decided on the way.

## What was built

One branch for the whole effort (autopilot), cut from `main` at `b1130c6`.

| Step | What |
|---|---|
| S0 | Analysis: the backlog entry's trigger checked against the sweep's logs and reports, and met; a plan of four sessions |
| S1 | New `experiments/prompt_set.py` builds a labelled pair set per repository from `sweep_judge.py` runs' hand reads plus a further blind hand read: `right` copies, `wrong` pairs of any layer, `near` copies; pairs whose reasoning had been read go to the development part, the rest are drawn into held-out and development parts with the common seed. `prompt_check.py` gains `--set`, `--parts` and per-form counts (verbatim or renamed). `adr_accepted` moved from `sweep_judge.py` to `sweep.py` to break an import cycle, still importable from both. Hono: 27 pairs (held out 5 copies and 10 wrong pairs); the private repository: 45 pairs (held out 13 and 10). Hono's set is under `experiments/logs/runs/2026-12-02-judge-prompt-p3/`; the private set lives outside the working tree |
| S2 | Prompt `p3` in `adapters/claude_judge.py` beside `p1` and `p2`, in no config: `intentional` needs a design reason the code or its place shows, short boilerplate is `not_similar`, doubt never resolves to `intentional`; the rest is `p1`'s word for word. The log entry's Question, Arms (frozen SHA-256s), Dataset snapshot and Config, written before any call |
| S3 | The run: hono 162 calls, the private repository 270, none failed. Metrics and Decision in the log entry: **`p3` fails** |
| S4 | Nothing in code. Backlog entries updated; this record |

Tests: `tests/test_prompt_set.py` (reading the runs' pairs and labels, the verbatim or
renamed form, the seeded draw with read pairs in development, the round trip into
`prompt_check`, per-form counts, the private-set guard); `tests/test_prompt_check.py` (`p3`
is a known prompt version, not the default, and keeps `p1`'s text around the verdict
rules).

## What was learned

- **The held-out part had no room to gain.** `p1` made every held-out copy actionable by
  majority (53 of 54 calls, 18 of 18 pairs, both repositories summed; `p3` 52 and 18). The
  copies `p1` calls `intentional`, the ones that started the work, had all had their
  reasoning read, so the design put them in the development part.
- **On those copies `p3` gives `not_similar`, not a finding.** Hono 1 of 18 calls
  actionable, the private repository 0 of 9: the verdicts move out of the report's
  `intentional` section without reaching the delivered groups.
- **`p3` is cleaner on precision.** Held-out wrong pairs actionable fell on both
  repositories (hono 7 to 4 calls, the private repository 2 to 0), and on the private
  repository it gave no `intentional` verdict at all (45 of 135 calls under `p1`). Its own
  text names a deprecated copy beside its replacement as a reason, and hono's 3 held-out
  wrong copies are all of that kind.

These readings came after the verdicts and do not change the Decision.

## Decisions taken along the way

The effort's questions D1–D8 lived in its working folder. The ones that last:

- **A prompt-only `p3` (D1).** Telling the judge that the units' normalised code matches
  would change the `Judge` port's input and partly reverse ADR-0008, so it needs an ADR
  first; and on the private repository matching normalised code alone does not make a group
  worth acting on.
- **Read cases go to development (D3).** Copies whose reasoning S0 had read could not be
  held out; the cost, few held-out copies `p1` gets wrong, is what sank the experiment.
- **`p2`'s rule, read across two runs (D4, D8).** More held-out copies actionable, summed
  over both repositories, and no more held-out wrong pairs in either; by calls and by
  majority of 3, both agreeing. The user approved the spend and this reading before the run.
- **Judging the private repository's pairs through `ClaudeCliJudge` stays within
  ADR-0014**, since the judges are cleared under ADR-0007 and the private set and outputs
  stay outside the working tree.

## Changes from the plan

- S4 adopted nothing: no new config version, and `model/sweep.py`'s comment that `p1` calls
  real copies `intentional` and ADR-0015's `intentional` section stay as they are (D6 not
  needed).
- S1's diff was about 500 lines without the generated set, a little over the session-size
  guide.
- The end-of-effort review found the private-output guard copied in three scripts, with
  `prompt_check.py` not refusing output inside the target repository (ADR-0014, decision 4).
  After the run, at the user's request, two helpers, `sweep.private_root` and
  `private_out`, replaced the copies in all four scripts and `prompt_check.py` gained `--repo`; the log entry's note after the run records
  it. This run's private outputs were outside both repositories.

## What is left

- A next prompt attempt, on held-out copies `p1` misses, labelled blind —
  [backlog entry](../../backlog.md#verbatim-copies-judged-intentional)
- Hash proof, which `p3`'s result bears on —
  [backlog entry](../../backlog.md#prove-copies-by-normalised-hash-before-the-judge)
- The user's audit of 4 of the private repository's hand-read copy groups. They are in the
  development part only, so the audit cannot change the Decision; its result is for the
  next attempt's labels.
