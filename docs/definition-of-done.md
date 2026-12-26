---
kind: reference
status: current
updated: 2026-12-26
owns: [definition-of-done]
---

# Definition of done

This page says when toki is practically done, and records how far we are.

**The job.** When a coding session writes code that copies or re-writes something already in
the repository, toki tells the session. The session suggests what to do, and a person
approves any change.

**Practically done** means toki does that job on real work. Everything after that is
improvement, not unfinished work.

## How to use this page

- Tick a box (`[x]`) only when the work is merged into `main`. Add the date it was merged,
  as `git log` shows it, and a link to the evidence.
- Tick it in the same branch as the work that earns it.
- Work that is under way but not merged goes in the **Status** line of its section.
- If an item turns out to be wrong or not needed, change it here and say why. Do not drop it
  quietly.
- The numbers in sections 2 and 3 are starting points. Change them if they prove wrong, and
  say why.

## Where we are

As of 2026-12-06: the groundwork is in place and section 1 is done. Sections 2 and 3 are
what is left before done. Section 2 has not started. Section 3 has two sessions counted and
no finding yet. The command line was redesigned so that someone new can use toki without
learning its insides (under "First improvements after done"); the trial repository needs
its instructions refreshed with `toki setup` before its sessions count again.

Under way, not yet merged (2026-12-14): the AI judge is being removed. A finding will state
only facts (a proof of copying, or how alike an embedding model finds the two pieces, and
where both are), every finding will be shown, and the coding session will decide each one,
with a person's yes for any change
([ADR-0027](./decisions/0027-findings-are-facts-and-the-caller-decides.md)). Version 6, the
same as version 5 without the judge, becomes what the check runs unless told otherwise.
Sections 2 and 3 were written for version 2 and the judge; their Status lines say what
changes.

## Already in place

- [x] **The whole check works, start to finish.** It reads a change, finds the functions in
  it, looks for similar code across the repository, and asks a judge (an AI model) whether
  each match is a real duplicate. 2026-11-23,
  [phase 0 record](./records/2026/2026-11-21-phase-0-prototype-and-benchmark/README.md).
  (The judge is being removed: see "Where we are".)
- [x] **Its settings were chosen by measurement, not by guess.** They are saved as
  `config/v1.toml` (version 1). 2026-11-23, same record.
- [x] **It finds re-written functions.** On an open-source project, it found 28 of 30 and
  27 of 30 functions that had been written again from a description. 2026-11-23,
  [the test log](../experiments/logs/2026-11-23-phase1-thresholds-and-judge.md).
- [x] **It runs inside a real coding session.** One command checks work in progress and
  reports what it found. It changes nothing by itself. 2026-11-29,
  [first-use record](./records/2026/2026-11-25-first-use-with-yotamake.md).
- [x] **A repeat run reuses earlier work and gives the same findings.** 2026-11-29,
  [readiness record](./records/2026/2026-11-29-phase-1-readiness.md).
- [x] **It can report on a whole repository.** `toki sweep` lists the copies and
  near-copies already there, and groups related ones together. 2026-12-02,
  [sweep record](./records/2026/2026-11-30-sweep-step2.md),
  [how to run it](./guides/running-a-sweep.md).

## 1. It catches short copies

**Why.** Version 1 skips functions of fewer than five statements, and its judge tends to
wave short copies through as too small to matter. On a set of real copied code, the search
reached about six in ten copies, and most of the misses were in small functions
([copied fragments](./records/2026/2026-12-02-real-copied-fragments.md),
[small functions](./records/2026/2026-12-03-copies-in-small-functions.md)).

**The fix.** If two pieces of code are the same once names and values are set aside, that
proves one was copied from the other. No guessing is needed. Version 2 finds such pairs
directly, wherever four or more statements in a row match and are not trivially small, and
tells the judge the copy is proven. The work is called "hash proof".

**Status (2026-12-04).** Done, and merged into `main` on 2026-12-04. Version 2 is now what
the one-command check runs unless told otherwise. A known limit: on the test set the judge,
even when told of the proof, still set aside about half of the proven copies worth fixing
([backlog](./backlog.md#proven-worth-copies-still-set-aside-as-intentional)). Section 3 will
show whether that matters on real work. With the judge removed (under way, 2026-12-14),
nothing sets a proven copy aside: every one is shown, and the session decides it.

- [x] Measured before building: finding such pairs adds few judge calls, at most about one
  extra pair in every four changes. 2026-12-04,
  [the yield log](../experiments/logs/2026-12-03-fragment-hash-proof-yield.md). (This item
  first also claimed that the method reaches the short copies worth fixing. It did reach 12
  of the 14 that version 1 skips, but the test set was made by the same rule, so that was
  expected. Whether it reaches short copies on real work is section 3's question.)
- [x] Measured before building: a judge that is told a copy is proven flags more of the
  copies worth fixing, and hardly any more of the ones that are not. It flagged 30 of 58
  worth fixing, against 17 when not told, and 2 of 39 not worth fixing, against 1.
  2026-12-04, [the judge log](../experiments/logs/2026-12-03-judge-prompt-hash-proof.md).
- [x] The design is written down and accepted
  ([ADR-0017](./decisions/0017-prove-copies-by-normalised-hash.md), and the spec).
  2026-12-04.
- [x] Built: toki stores a fingerprint of each short stretch of code, finds equal ones
  in a change, and marks those findings as proven copies. 2026-12-04,
  [hash-proof record](./records/2026/2026-12-03-hash-proof.md).
- [x] Built: the judge is told when a copy is proven. 2026-12-04, same record.
- [x] The new settings are saved as `config/v2.toml` (version 2). 2026-12-04, same record.

## 2. Version 2 makes nothing worse

**Status (2026-12-04).** Not started: none of the three has been measured for version 2. Two
related results are in, both from the
[hash-proof record](./records/2026/2026-12-03-hash-proof.md#runs-against-the-built-code).
Under version 1's settings, the new code gave exactly the same findings as the old code on a
test change, so the build did not disturb version 1. And one small test change took 11
seconds to check with the new matching switched on, against 5 without, before the judge was
told of proofs. Neither shows what version 2 does.

**Status (2026-12-14).** Under way, not merged: with the judge removed, version 6 is what
the check runs, so these bars will be read for version 6. A check without a judge gives the
same findings every time on the same index, so the scoring rule below, which works around a
judge that changed its answers, will no longer be needed. The first and third bars stand as
written; the second compared judged findings, and its meaning without a judge is for the
user to settle.

- [ ] It still finds re-written functions: at most one case fewer than version 1's 28 of 30
  and 27 of 30, on the same two test sets.
- [ ] Where no copy is proven, it reports the same findings as version 1.
- [ ] It still runs in the background without holding up a session: of the runs that have
  functions to check, the middle one (the median) takes under 5 minutes, with the
  repository already indexed. (In the trial, version 1 took 1 to 4 minutes, usually about 3.
  A run that also had to index the repository took about 8.)

**How the first two are scored.** Asked the same question twice, the judge changes its
answer often enough to move a run by a few cases
([the test log](../experiments/logs/2026-11-23-phase1-thresholds-and-judge.md)), so a fresh
version 2 run could pass or fail either bar by chance. Reuse version 1's recorded judge
answers for the pairs that have no proof, and judge only the proven pairs afresh. Any
difference then comes from version 2. (Added at PR #42's review, with the measure for the
third.)

## 3. It proves useful on real work

This is the uncertain one. In the first trial, ten runs gave no finding that anyone acted
on. The whole-repository report has shown its worth; the check on changes has not yet.

**Status (2026-12-05).** Under way: the count in the trial repository shows 3 runs in 2
sessions under version 2, and no finding shown, so none of the four items below is met yet.
Version 2 became the default for the one-command check on 2026-12-04, so sessions in the
trial repository run it from now on. Each saved run keeps the findings it showed, with a place for the person's
answers: whether the finding was right, whether it led to an approved change, and whether
the copy was planted as a test. `toki answer` records an answer, and `toki history` counts
the sessions, findings and answers
([how to record and count them](./guides/checking-a-diff.md#record-and-count-the-answers)).
Since the command-line redesign (2026-12-06), the instructions pasted into the trial
repository name a command that is gone; until `toki setup` replaces them there, its
sessions stop at that command and nothing is counted.
toki can now read Python too, and toki's own repository runs it on itself since
2026-12-07, so its own coding sessions count here as a second real repository.
It cannot tell whether a session was held up, only whether a run failed or never finished.
The trial repository is private, so this page holds counts only and quotes no finding.
Under way, not merged (2026-12-14): with the judge removed, every pair over the cut is shown,
most of them not copies, and the session decides each; the items below will be read for
version 6, the new default. Whether sessions under version 2 still count is for the user to
settle.

- [ ] Version 2 has run in at least 10 real coding sessions that changed at least one
  function toki checks, on at least one real repository. A session run only to test a
  planted copy does not count.
- [ ] At least 3 of its findings led to a change that was merged and kept: existing code
  reused, or a shared helper made. The audit in the next item must also judge each of those
  decisions right.
- [ ] An agent panel has audited the coding agent's decision on every finding shown in those
  sessions, at least 10 in all
  ([ADR-0041](./decisions/0041-precision-audits-by-a-person-or-an-agent-panel.md),
  decision 2). At least 4 in 5 of all the decisions were right, and at least 4 in 5 of those
  to reuse or extract. Right means the decision fits the evidence rules `toki check` prints.
  Copies planted as a test do not count. A person's audit counts too.
- [ ] No session was held up or broken by the check.

**When this section fails.** If 20 sessions have been counted and fewer than 3 findings have
led to a change that was merged and kept, this section has failed. toki is then not nearly done: the
whole-repository report is the finished part, and the check on changes needs a rethink, not
polish. (In a hand check of an earlier whole-repository run, 42 of 44 groups were worth
acting on once deliberate copies were set aside:
[the audit](../experiments/logs/2026-11-30-sweep-step1-audit.md).)

The stop at 20 sessions, the floor of 10 findings and the meaning of "right" were set by the
user at PR #42's review (2026-12-04). Without them the section could not fail, and 4 in 5
could rest on a handful of findings.

Two rules were added at PR #45's review (2026-12-05), when the counting was built: a session
run only to test a planted copy is not a session, and a change counts only for a finding
judged right. Without them, test runs and findings nobody judged right could meet the first
two items.

On 2026-12-26 the user agreed to let an agent panel's audit take the place of a person reading
every finding and approving the changes, since coding agents now act on findings without asking
([ADR-0044](./decisions/0044-the-driving-model-decides-and-acts-on-findings-without-asking.md)).
"Right" is now asked of each decision, not of each finding: every pair over the cut is shown,
and most are not copies. `toki history` does not count decisions or merged changes yet
([backlog](./backlog.md#toki-history-does-not-count-what-the-coding-agents-decided-or-changed)),
so the audit counts them from the saved runs and the merged branches.

## First improvements after done

These affect daily use, so they come first once sections 1 to 3 are ticked.

- [ ] A small edit to an old function no longer raises duplication that was already there
  ([backlog](./backlog.md#a-small-edit-flags-duplication-that-was-already-there)).
- [x] Any repository can add the check, not one only: toki installs as a tool with one
  command, and prints the instruction that makes a repository's coding sessions run it
  ([how to add it](./guides/checking-a-diff.md#add-the-check-to-a-repository)). (This item
  first planned to put the check into the Yotamake plugin, so that every project using that
  plugin would get it. On 2026-12-05 the user chose to make toki a tool of its own instead,
  so the plugin step was dropped.) 2026-12-05, tagged `v0.1.0` on 2026-12-06,
  [stand-alone record](./records/2026/2026-12-05-toki-stand-alone.md).
- [ ] Someone new to toki can use it without learning how it stores things. Inside a
  repository, `toki setup` writes its settings and the coding-session instructions after a
  yes, `toki status` says what is missing and how to fix it, and `toki check` works with no
  options, building what it needs on the way. Every message says what happened and what to
  do next, and every command prints plain text unless asked for JSON. (Added on 2026-12-06,
  when the user asked for the redesign: once any repository could add the check, the next
  thing in the way of daily use was a command line that only its author could drive.)
  Built on 2026-12-06 ([command-line redesign record](./records/2026/2026-12-06-cli-redesign/README.md)),
  but not yet ticked, by the user's choice at the pull request's review: whether every
  message says what to do next waits on the user's review of the rewritten messages, and
  whether someone new can use it waits on toki's first use on real work in the trial
  repository. On 2026-12-20 the least-surprise effort, not yet merged, held every
  message, option, exit code and `toki setup` question to one set of rules and walked
  through toki as a newcomer; the user reviewed its message list on 2026-12-21 and
  signed it off on 2026-12-22
  ([record](./records/2026/2026-12-20-toki-least-surprise/README.md)). What is left is
  toki's first use on real work in the trial repository.

## Not needed for done

Each of these is a later improvement or a separate choice. None of them holds up done. This
page does not change the
[spec](./specifications/toki-diff-driven-similar-function-detection.md).

- **Safeguards for acting without a person's approval.** Since 2026-12-26 the coding agent
  acts on findings alone, by the user's decision
  ([ADR-0044](./decisions/0044-the-driving-model-decides-and-acts-on-findings-without-asking.md)).
  What would make that safer is still to come: knowing which functions tests cover
  ([backlog](./backlog.md#per-function-coverage)), remembering which pairs to leave alone
  ([backlog](./backlog.md#nothing-writes-the-suppression-list)), and an audit showing that
  9 in 10 of the agent's decisions are right.
- **A formal audit of 100 findings.** The
  [spec](./specifications/toki-diff-driven-similar-function-detection.md) asks for one
  before the report-only stage counts as passed. Keep reading findings as they come; section
  3 is the practical bar.
- **A one-line statement repeated across very small functions.** A known miss, which version
  2 does not fix
  ([backlog](./backlog.md#a-statement-repeated-across-small-functions-goes-unseen)).
- **Speed.** The judge, which took most of a check's time, is being removed; what is left
  is git, loading the model and embedding
  ([backlog](./backlog.md#check-latency-git-model-load-and-batching)).
- **Features built but switched off.** Line-by-line alignment
  ([backlog](./backlog.md#alignment-re-test)) and the repository's own module map
  ([backlog](./backlog.md#choose-the-module-map-setting-from-phase-1)). No evidence asks for
  either yet.
- **Languages other than TypeScript and Python**
  ([backlog](./backlog.md#languages-other-than-typescript-and-python)).
- **Everything else in the [backlog](./backlog.md).** Each entry says what should make
  someone pick it up.
