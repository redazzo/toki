---
kind: record
date: 2026-11-25
status: current
---

# First use with Yotamake: a report-only trial on one repository

**Date:** 2026-11-25 to 2026-11-29 · **Status:** done; yotadiff changes merged into `main`
(PRs #21, #22), this record with PR #26

yotadiff found real duplicates in a smoke test, but nothing ran it during a coding session, and
its judge decided what to do with a match without seeing the repository. This work put the
check into the user's own Claude Code sessions on one private TypeScript repository,
`yotate-video-vault`, report-only: the judge filters, the invoking LLM decides, the user
approves ([ADR-0010](../../decisions/0010-judge-filters-invoking-llm-decides.md)).

How it works now: the guide's
[one-command check](../../guides/checking-a-diff.md#check-uncommitted-work-in-one-command),
the pipeline reference's [stage 7](../../reference/diff-check-pipeline.md#7-judgepairs-judge-store-config---tuplepair-) and
[stage 8](../../reference/diff-check-pipeline.md#8-merge_emitpairs-store-config-module_map---tuplefinding-),
and the spec's delivery rule. This record holds what was built, what the trial showed, and
what was decided on the way.

## What was built

| Step | Repository, branch | Commit | What |
|---|---|---|---|
| S0 | — | — | Smoke test on three branches (323 pairs, 3 actionable findings, all right); a first plan, then replaced by this one |
| S1 | yotadiff, `fix/keep-rangeless-intentional` | `228d366`, `9c311c2` | ADR-0010 and the spec's delivery rule; `intentional` without ranges kept on added units; `failed_guardrail` on cached judgements |
| S2 | yotadiff, `feat/review-command` | `bc070cd`, `2ce53ca`, `3b90ee5` | ADR-0011; `scripts/review.py`: snapshot of uncommitted work, lock, report, saved runs |
| — | yotadiff, `fix/review-lock-wait` | `8f794ad`, `f244fb5`, `bc24789` | A run waits at most 2400 s for the lock, then fails open; runs that start together get their own directory |
| S3 | yotate-video-vault, `chore/duplicate-check-step` | `ed773e7f` | A "Duplicate check" instruction in that repository's `CLAUDE.md`: run in the background at review, decide per finding, cite evidence, change nothing without a yes, record the answers |
| S4 | yotadiff, `docs/first-use` | — | The trial review below, three backlog entries and a data point on a fourth, this record |

PR #21 merged on 2026-11-27. It changed which findings `v1` emits: a range-less `intentional`
on an added unit is now kept, where before it was dropped. Findings under `v1` from before and
after that date are not like-for-like. Every trial run below is from after it.

Tests: `tests/test_judge.py` and `tests/test_merge_emit.py` (the range gates, fresh and
cached), `tests/test_review.py` (snapshot, lock, report, saved runs).

## What the trial showed

The saved runs are under `~/.local/share/yotadiff/<repo>-<hash>/runs/`, outside every
repository, as they quote private code. Ten runs on 2026-11-28 covered seven branches; all
finished with status `ok`.

- **Findings.** 330 pairs judged (249 judge calls; the rest came from the verdict cache), from
  105 units checked. The judge called 325 `not_similar`, three `intentional` and two
  `extract_shared`. So the judge, not the F1 check, dismissed nearly every pair. Of the 285
  outcome events logged as `dropped_by_guardrail` (`outside_changed_lines`), 281 are
  `not_similar` pairs on modified units, there only because a `not_similar` verdict carries no
  ranges, so it always fails that check
  (a backlog entry then, since fixed: [stage 8](../../reference/diff-check-pipeline.md#8-merge_emitpairs-store-config-module_map---tuplefinding-)). The
  other four are F1 at work: two range-less `intentional` pairs on modified units, and one
  `extract_shared` pair, checked in two runs, whose range lay outside the changed lines (see the
  audit below). The 44 `not_similar` pairs on added units are logged with a detail that starts
  `failed: verdict` and are in the findings JSON, which the script does not print. Outcome
  events of dropped pairs do not hold the verdict, so these counts match each event's two units
  to the verdict cache by their code: the cache holds only four judgements other than
  `not_similar`, the one finding below and the three drops just named.
- **What reached the invoking LLM.** One finding: two sibling enqueue methods of one class
  (`intentional`, `medium`, cosine 0.83). The LLM answered "keep both", citing what differs
  and that the shared steps are already helpers, and edited nothing. Autopilot was on in that
  session, so the LLM took its own answer; `answers.json` has no user answer, and the user's
  view is not recorded. No reuse or extract advice came up, so none was refused.
- **Dismissals audited.** 20 dismissals sampled at random (seeded), 12 from the dropped pairs
  and 8 from the emitted ones, across cosine 0.65 to 0.81; two pairs came up twice, so 18
  distinct. On reading the units (the smaller ones in full, the long hooks and components by
  their outline) and the judge's reasoning, all 18 verdicts are right: callers and callees, client and
  server sides of one protocol, two Worker entry points, a hook and the component that uses
  it. One cached judgement was `extract_shared` at `low` confidence: a ten-line block two
  import hooks share. Its range lies outside the changed lines, and the match's own comment
  says it mirrors the other on purpose, so dropping it under F1 was right. With the smoke
  test's 20, 38 distinct dismissals have now been read and none hid a duplicate.
- **Misses.** One known: a one-line state updater repeated across small functions in one file
  ([issue #25](https://github.com/redazzo/yotadiff/issues/25)). The four existing copies sit
  in functions under the F4 floor, so none was indexed. Of the three new copies, one is in a
  function under the floor, so it was not checked; two are in `updateOnboardingState`, which
  passes the floor and was checked, but had nothing indexed to match. Review agents in that
  session found it. See [the backlog entry](../../backlog.md#a-statement-repeated-across-small-functions-goes-unseen).
- **Time.** 11 to 12 s when the diff has no TypeScript function to check; 48 to 218 s
  (median 178 s) otherwise. The judge takes 91% of it, about 4.5 s a call. All well within
  `v1`'s 1800 s budget, and the check ran in the background, so no session waited on it.
- **The one finding predates its diff.** Both enqueue methods were already in the base; the
  diff added one call to each. That is the case the backlog entry
  ["A small edit flags duplication that was already there"](../../backlog.md#a-small-edit-flags-duplication-that-was-already-there)
  describes, though here the parallel edit is itself a reason to look.
- **Recall probe.** The audit shows precision, not recall, so on 2026-11-29 six plants, five
  duplicates and one control, were made as uncommitted work in a temporary worktree of the
  same repository, each built from a real function there, and checked in one run with its own
  data directory (status
  `ok`, 456 s including a fresh index; 18 units checked, 89 pairs judged):

  | Plant | Expected | Result |
  |---|---|---|
  | 1. Exact copy under a new name, in another file | Found | `reuse_existing`, `high`, cosine 0.94 |
  | 2. Copy with every identifier renamed | Found | `reuse_existing`, `medium`, 0.81 |
  | 3. Copy with independent statements and keys reordered | Found | `reuse_existing`, `medium`, 0.96 |
  | 4. A copied 13-statement loop inside a larger new function | Found | `extract_shared`, `high`, 0.87, function to function, its ranges on the loop; the loop's own block pair merged into it (F9) |
  | 5. A one-line updater repeated in four short functions (issue #25's shape) | Missed | Missed: 3 statements a function and 2 a block, under F4's 5 and 3, so stage 2 dropped all eight units |
  | 6. Plant 1's source shape doing a different job | No finding | None: it passed F4 (14 statements), but no candidate reached 0.65, so nothing was judged |

  Three more findings came out: plant 1 against its original's caller (`reuse_existing`,
  `medium`, 0.73, naming the original as what to reuse), and two `intentional` "no change"
  pairs, two adjacent branches inside plant 1 (copied with it) and plant 3 against a sibling
  fetch. None is wrong, but each would cost the invoking LLM a read. Above F4, 4 of 4
  duplicates were found, and the control raised nothing. This is one run on one repository,
  with plants made by someone who knows the pipeline, so it shows the stages work end to end, not how often real duplicates are caught.
  The temporary worktree and its plants were not kept, so the table cannot be re-run as it
  stands.

## Decisions taken along the way

- **The judge filters, the invoking LLM decides, the user approves.** The judge sees two units
  and guesses; the LLM in the session sees the repository. ADR-0010, accepted 2026-11-26.
- **No new config version for the changed guardrail.** No setting N4 lists changed, cached
  verdicts stay valid, and delivery is unchanged (ADR-0010). Hence the date above.
- **Range-less `intentional` kept on added units only.** On a modified unit nothing shows the
  match touches the change (spec F1).
- **The command is a script outside the package, runs are kept outside every repository.**
  It needs git and files without new ports (ADR-0011); runs quote private code.
- **The instruction lives in the target's `CLAUDE.md`, not the Yotamake plugin.** The plugin
  stays generic. Moving the step into it waits until the trial shows it earns its place; ten
  runs with no actionable finding do not yet, so it stays put
  ([backlog](../../backlog.md#move-the-duplicate-check-step-into-the-yotamake-plugin)).
- **The invoking LLM's prompt was tested before use.** On pairs that should stay apart, the
  first prompt merged two; it was fixed once and passed on fresh pairs. The pairs were the
  user's pick, read from a short answer and not confirmed.

## Changes from the plan

- The first plan (reuse a published build, record changed lines, a judged check on cached
  vectors, a rollout guide) was set aside for first use; its items stay in the backlog. The
  lock in `scripts/review.py` covers the re-index race for the trial. Of the rest, recording
  changed lines matters more now, as the one finding shows.
- The one session with a finding ran under autopilot, so no user answer was recorded for it.

## What is left

- Outcome events blame the guardrail for `not_similar` pairs — since fixed ([stage 8](../../reference/diff-check-pipeline.md#8-merge_emitpairs-store-config-module_map---tuplefinding-))
- A statement repeated across small functions goes unseen — [backlog entry](../../backlog.md#a-statement-repeated-across-small-functions-goes-unseen)
- Move the step into the Yotamake plugin — [backlog entry](../../backlog.md#move-the-duplicate-check-step-into-the-yotamake-plugin)
- A small edit flags duplication that was already there — [backlog entry](../../backlog.md#a-small-edit-flags-duplication-that-was-already-there)
- N1's report-only gate needs 100 audited findings; the trial gave one, so phase 1's audit has to supply them.
