---
kind: reference
status: current
updated: 2026-12-03
owns: [definition-of-done]
---

# Definition of done

This page says when yotadiff is practically done, and records how far we are.

**The job.** When a coding session writes code that copies or re-writes something already in
the repository, yotadiff tells the session. The session suggests what to do, and a person
approves any change.

**Practically done** means yotadiff does that job on real work. Everything after that is
improvement, not unfinished work.

## How to use this page

- Tick a box (`[x]`) only when the work is merged into `main`. Add the date and a link to the
  evidence.
- Tick it in the same branch as the work that earns it.
- Work that is under way but not merged goes in the **Status** line of its section.
- If an item turns out to be wrong or not needed, change it here and say why. Do not drop it
  quietly.
- The numbers in sections 2 and 3 are starting points. Change them if they prove wrong, and
  say why.

## Where we are

As of 2026-12-03: the groundwork is in place. Sections 1 to 3 are what is left before done.
Section 1 is being built. Sections 2 and 3 have not started.

## Already in place

- [x] **The whole check works, start to finish.** It reads a change, finds the functions in
  it, looks for similar code across the repository, and asks a judge (an AI model) whether
  each match is a real duplicate. 2026-11-23,
  [phase 0 record](./records/2026/2026-11-21-phase-0-prototype-and-benchmark/README.md).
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
- [x] **It can report on a whole repository.** `yotadiff sweep` lists the copies and
  near-copies already there, and groups related ones together. 2026-12-01,
  [sweep record](./records/2026/2026-11-30-sweep-step2.md),
  [how to run it](./guides/running-a-sweep.md).

## 1. It catches short copies

**Why.** yotadiff skips functions of fewer than five statements, and the judge tends to wave
short copies through as too small to matter. On a set of real copied code, the search
reached about six in ten copies, and most of the misses were in small functions
([copied fragments](./records/2026/2026-12-02-real-copied-fragments.md),
[small functions](./records/2026/2026-12-03-copies-in-small-functions.md)).

**The fix.** If two pieces of code are the same once names and values are set aside, that
proves one was copied from the other. No guessing is needed. yotadiff will find such pairs
directly, and tell the judge the copy is proven. The work is called "hash proof".

**Status (2026-12-03).** In progress on branch `feat/hash-proof`. Both measurements have
been run there and passed, and the build is under way. Nothing is merged yet.

- [ ] Measured before building: the method reaches the short copies worth fixing, without
  flooding the judge with extra pairs.
- [ ] Measured before building: a judge that is told a copy is proven flags more of the
  copies worth fixing, and hardly any more of the ones that are not.
- [ ] The design is written down and accepted (ADR-0017, and the spec).
- [ ] Built: yotadiff stores a fingerprint of each short stretch of code, finds equal ones
  in a change, and marks those findings as proven copies.
- [ ] Built: the judge is told when a copy is proven.
- [ ] The new settings are saved as `config/v2.toml` (version 2).

## 2. Version 2 makes nothing worse

- [ ] It still finds re-written functions: at most one case fewer than version 1's 28 of 30
  and 27 of 30, on the same two test sets.
- [ ] Where no copy is proven, it reports the same findings as version 1.
- [ ] It still runs in the background without holding up a session: a normal change is
  checked in under 5 minutes. (Version 1 took about 3 minutes in the trial.)

## 3. It proves useful on real work

This is the uncertain one. In the first trial, ten runs gave no finding that anyone acted
on. The whole-repository report has shown its worth; the check on changes has not yet.

- [ ] Version 2 has run in at least 10 real coding sessions that changed code, on at least
  one real repository.
- [ ] At least 3 of its findings led to a change a person approved: existing code reused, or
  a shared helper made.
- [ ] A person has read every finding it showed in those sessions, and at least 4 in 5 were
  right.
- [ ] No session was held up or broken by the check.

**If this section fails.** If version 2 still finds almost nothing worth acting on, yotadiff
is not nearly done. The whole-repository report is then the finished part, and the check on
changes needs a rethink, not polish. (In a hand check of an earlier whole-repository run, 42
of 44 groups were worth acting on once deliberate copies were set aside:
[the audit](../experiments/logs/2026-11-30-sweep-step1-audit.md).)

## First improvements after done

These affect daily use, so they come first once sections 1 to 3 are ticked.

- [ ] A small edit to an old function no longer raises duplication that was already there
  ([backlog](./backlog.md#a-small-edit-flags-duplication-that-was-already-there)).
- [ ] The check runs in every Yotamake project, not in one repository only
  ([backlog](./backlog.md#move-the-duplicate-check-step-into-the-yotamake-plugin)).

## Not needed for done

Each of these is a later improvement or a separate choice. None of them holds up done.

- **Acting without a person's approval.** The original plan has yotadiff's findings acted on
  by the coding agent alone. That needs more: knowing which functions tests cover
  ([backlog](./backlog.md#per-function-coverage)), remembering which pairs to leave alone
  ([backlog](./backlog.md#nothing-writes-the-suppression-list)), and 9 in 10 findings being
  right. It is a separate decision to take once yotadiff is in daily use.
- **A formal audit of 100 findings.** The
  [spec](./specifications/Yotamake-Diff-Driven-Similar-Function-Detection.md) asks for one
  before the report-only stage counts as passed. Keep reading findings as they come; section
  3 is the practical bar.
- **A one-line statement repeated across very small functions.** A known miss, which version
  2 does not fix
  ([backlog](./backlog.md#a-statement-repeated-across-small-functions-goes-unseen)).
- **Speed.** The judge is asked about one pair at a time, which takes most of a check's time
  ([backlog](./backlog.md#check-latency-git-model-load-and-batching)).
- **Features built but switched off.** Line-by-line alignment
  ([backlog](./backlog.md#alignment-re-test)) and the repository's own module map
  ([backlog](./backlog.md#choose-the-module-map-setting-from-phase-1)). No evidence asks for
  either yet.
- **Languages other than TypeScript**
  ([backlog](./backlog.md#languages-other-than-typescript)).
- **Everything else in the [backlog](./backlog.md).** Each entry says what should make
  someone pick it up.
