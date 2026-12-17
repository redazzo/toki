---
kind: record
date: 2026-12-16
status: current
---

# First use without the judge: one session on the trial repository

**Date:** 2026-12-16 (read and written up on 2026-12-18) · **Status:** the session is done;
its four fixes wait on branches there for the user's review.

The user ran toki `v0.6.1` (`v6`, no judge,
[ADR-0027](../../decisions/0027-findings-are-facts-and-the-caller-decides.md)) in an ordinary
Claude Code session on `yotate-video-vault`, the private repository of the
[first-use record](./2026-11-25-first-use-with-yotamake.md). It is the first real use since
the judge was removed, and not an experiment: no rule was written first, there is one
session, and nothing was run without toki to compare it with. The figures come from the
saved runs, the session's sweep reports and its transcript, all kept outside this tree. The
code is described here, not named
([ADR-0014](../../decisions/0014-experiments-send-cleared-target-code-to-an-llm.md), decision 5).

## What was done

1. The user asked for a sweep of `main` (`4b50bee5`). It covered one top-level folder and
   listed 64 groups.
2. The user asked for the configuration to cover all the source. It now extends `v6` and
   lists five source roots, so 698 of 711 functions are swept, where 390 were. The sweep was
   run again and listed 93 groups (19 copy, 74 near-copy).
3. The session read the groups it thought plausible, and looked at the git history of some.
   It proposed four fixes, the user said yes to all and went to bed, and the session made
   each on its own branch, with a test that failed on the old code.
4. It ran `toki check` on each of the four branches before committing.

## What it showed

**The sweep led to three fixes of copies that had drifted.** In each, one side had got a
change that the other needed:

| What had drifted | Groups, by place among the 93 | Effect of the drift |
|---|---|---|
| A request timeout, written out in six methods of one client class and missing from a seventh | 2, 3, 5 | a hung save leaves a control disabled |
| An evaluation tool's own copy of a model client, without the later handling of network failures | 9, 36 | a dropped connection counts as a failed task |
| Two job error handlers, one of which does not say that content was blocked | 52 | the user sees a generic failure |

- The user confirmed the second and third as real copies. For the first they said yes to
  the fix; the question whether it is a copy was asked once and not answered.
- The first was already in a judged sweep report of 2026-12-09, which the session read
  beside the new one, so it is not a find of the judge-free sweep alone. The other two are
  in folders that sweep did not cover.
- The fourth fix is not toki's: the session saw an unrelated timer bug while reading code
  near a group.
- The order buried one of the three: the first two fixes each had a group in the top ten,
  and the third came from place 52. The session said that it judged many groups by their
  names only, so drift may be left in them.

**The check gave nothing to act on.** Its runs took 5 to 11 seconds each with the index
built, and none failed open:

| Branch | Findings | Agent's decisions |
|---|---|---|
| Evaluation client | 7 | 7 keep |
| Job error handlers (the second of two runs; both showed the same 12) | 12 | 12 keep |
| Request timeout | 10, two of them proven copies | 10 keep |
| Timer | 6 | 6 keep |

Most were a caller and its callee, the two ends of one request, or a component and its
parent. The two proven copies, kept on a branch that set out to remove a copy, are the ones
to read first. The first three branches took duplication out, so this says little about whether
the check finds a copy in new code. The agent's decisions were not audited.

**How far the session followed the instruction text** (the current text, which it had
before its first check):

- It ran the check on every branch and recorded a decision with evidence for all 35
  findings.
- It did not list the findings in its report or ask whether each was right, as the text
  says; it said that the checks found no copies worth merging. The user had asked not to be
  asked to validate anything overnight, which explains not stopping, but not the missing
  list. `toki history` counts 0 of the 35 read by a person.
- The transcript shows no `git log -L` after the checks began; the history it cites for a
  finding came from its earlier reading of the sweep.

**What the session could not see.** Nine of the 35 findings carry a pointer to an existing
abstraction (`existing`) in the saved runs. The session ran `toki check` without `--json`, and
the text output does not print `existing`, nor does the instruction text mention it, so the
session had nothing to weigh. The nine have not been read by hand.

## What it means

A sweep, read by an agent that also looks at the history, found drift that mattered in a
repository in daily use. That is a lead against the
[sweep usefulness experiment](./2026-12-15-sweep-usefulness.md)'s "not shown useful to a
caller", not a reversal of it: one session, on its user's own repository, with no arm
without toki. The experiment asked whether a session matched what maintainers later
consolidated; here the value was in finding a change that had missed its twin.

## What is left

- Rank a sweep's groups by drift:
  [backlog entry](../../backlog.md#the-sweeps-order-buries-the-copies-that-mattered)
- The report that left its findings out:
  [backlog entry](../../backlog.md#a-session-can-leave-its-findings-out-of-the-report)
- The user's answers on two sweep groups had nowhere to go:
  [backlog entry](../../backlog.md#toki-answer-cannot-record-an-answer-on-a-sweep-group)
- A check on new code, a person's answers, and the nine `existing` pointers:
  [backlog entry](../../backlog.md#run-the-installed-toki-check-end-to-end-in-the-trial-repository)
