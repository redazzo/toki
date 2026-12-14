---
kind: reference
status: current
updated: 2026-12-14
owns: [open-work-register]
---

# Backlog

**The** register of open engineering work: everything outstanding that is not already an ADR
or an in-flight branch.

**Format.** One `##` entry per item, each carrying **Added** and a **Trigger to act**: the
observable condition that should make someone pick it up. An item with no trigger is a wish,
not a backlog entry. Items with substantial written analysis keep a detail document in
`backlog/` and link to it from here. An entry may carry **Priority: High**; those sit at the
top. An entry may end with a **Worth.** paragraph: what doing it would gain, and its limits.

Entries are in rank order (last ranked 2026-12-10): bugs by how wrong they make toki's
output, then other work by what it adds to toki's purpose, finding copies and re-writes that
are worth acting on. An entry ranks by its highest part. A `###` part is a smaller item that
its entry absorbs, or that shares its trigger; it keeps its own trigger.

**Done means gone.** Delete the entry when the work lands, and write a
[record](./records/README.md) if it was worth explaining.

---

## Run the installed `toki check` end to end in the trial repository

- **Added:** 2026-12-05 (updated 2026-12-12, after the upgrade to v0.5.0 and the trial
  repeat)
- **Priority:** High
- **Trigger to act:** the next session in the trial repository (yotate-video-vault) that
  changes code and so runs `toki check` under v0.5.0.

Where it stands on 2026-12-12. The installed tool is upgraded to `v0.5.0`, and `toki status`
there says ready: its home is not refused (no store to delete) and holds a built index.
Its `.toki/config.toml` (`extends = "v2"`) and a `## Duplicate check (toki)` section came in
an earlier commit there, and v2 runs already counted 4 runs over 2 sessions, 4 findings, all
read by a person and all right, none leading to a change. On 2026-12-12 `toki setup --yes`
replaced that section with the current text, and the older `### Duplicate check (toki)`
section, which still named `toki review`, was removed by hand (see
[the entry on stale copies](#a-stale-toki-section-under-another-heading-is-left-in-place)).
Neither change is committed there yet: that is the user's.

What is left: the first session there that follows the current text and runs `toki check`
on real work under v0.5.0. Check that the embedder and judge run, that the run lands under
toki's home, that `toki answer` records the answers and `toki history` counts the run, and
note whether the session follows the text. Copy counts only into this repository
([ADR-0014](./decisions/0014-experiments-send-cleared-target-code-to-an-llm.md)). Each step
that changes that repository is the user's to approve.

A hono coding session was planned beside this one; the [trial
repeat](../experiments/logs/2026-12-12-judge-prompt-p6-trial-repeat.md) of 2026-12-12 (the
four 2026-12-09 trials re-run under v0.5.0 and the committed `p6`, with four planted
`existing` positives) replaced it. This session still stands: the repeat re-ran saved
commits, while this is a coding session on new work, following the current text.

The repeat was the hand read of `existing` that stage 2 of the
[abstractions design](./backlog/abstractions-design.md#stage-2--built-existing) waited for
(see [the existing-abstraction entry](#point-a-finding-at-the-abstraction-that-already-exists)).
Here, run the checks with `--json` too, and read each finding's `existing` against the code
in the same way (a helper the new code could have called, a third near-copy, or noise): the
repeat found no helper outside its plants, so a real one here would be stage 2's first
unplanted positive. The judge prompt does
not change on this read: telling the judge the company or `existing` waits for an experiment
that shows it helps (the design's stage 3; its stage 5 no longer judges a family: ADR-0026).

### Pin a trial's snapshot commits with a ref

- **Added:** 2026-12-12 (the trial repeat)
- **Trigger to act:** the next trial that snapshots planted copies into a commit.

`toki check` of uncommitted work makes a snapshot commit that no branch or tag holds. The
2026-12-09 trials' planted copies lived only in such commits, dangling in clones under a
RAM-backed `/tmp`: a `git clone --mirror` or a reboot would have lost them, and the repeat
had to copy the clones whole and pin them under `refs/snapshots/` first. A trial that plants
copies should commit them on a named local branch (as the repeat's
`p6c/planted-existing` plants were), or pin the snapshot with a ref, in a clone kept outside
any scratchpad.

## The full-repo sweep

- **Added:** 2026-11-24
- **Priority:** High (ranked 2026-12-10, re-ranked 2026-12-11, for three parts: sweep output
  that is wrong or missing: *Two fresh sweeps of one commit report different groups*, *The
  sweep can pair a function with a function nested in it*, and *The default judge budget
  barely reaches near-copies on a large repository*)
- **Trigger to act:** the spec's sweep phase is planned, or phase 1 asks for existing
  duplicates beside new ones. The trigger covers the design notes' first step, the
  experiment, as well as the build.

F11's sweep, every unit against the index rather than only the diff's units, was out of
scope for phase 0. The stages take a diff; a sweep needs another entry point in
`pipeline.py` that feeds stored units to stages 4–8, a pair cap, and a way to group findings
across the repository.

A design is agreed in outline ([the design notes](./backlog/sweep-design.md), 2026-11-29): find
copies by fingerprint, judge only near-copies above a high cut, and match containers (classes,
files, directories) whose functions pair off, since on the trial repository three of the four
duplicated abstractions found held no pair above the proposed near-copy cut (four cases, one
repository). Groups come from judged pairs, the run
keeps to a judge-call budget, and language and platform knowledge comes in as pluggable facts.

Step 1, the logged experiment, ran on 2026-11-30 and **failed its rule**
([the design, step 1](./backlog/sweep-design.md#3-steps); the
[Decision](../experiments/logs/2026-11-30-sweep-step1-private.md#decision)). The container
layer found nothing worth acting on (2 delivered, 0 block findings). The copy and near-copy
layers pass on the trial repository alone and fail pooled with hono, on hand reads that call
hono's deprecated-adapter copies not worth acting on; the user's audit of all 64 delivered
groups left it failing pooled (copies 20 of 35, near-copies 22 of 29), and passing with the
deliberate adapter copies left out (20 of 20, 22 of 24). On the user's yes (2026-11-30), a
smaller step 2 outside step 1's rule is built: a report-only `toki sweep` of the
copy and near-copy layers
([ADR-0015](./decisions/0015-report-only-sweep-for-copies-and-near-copies.md);
[record](./records/2026/2026-11-30-sweep-step2.md)), run once on hono. The container
layer, `consolidate_cluster` and a multi-match findings schema stay open, and the sub-entries
below are what step 2 left. Rolling up a report's related groups is its own entry,
[The sweep report does not roll up related groups](#the-sweep-report-does-not-roll-up-related-groups).

### Two fresh sweeps of one commit report different groups

- **Added:** 2026-12-11
- **Trigger to act:** a sweep report that a coding session acts on is compared with an
  earlier one of the same commit, or before any precision figure is claimed for the sweep
  (ADR-0015, decision 6).

The judge sends no sampling parameters (N4), so the cache is what makes a report repeat;
a sweep whose pairs all miss the cache is judged afresh. On hono at `f2d18687`, under the
same config and the same 88 calls, the trial's first sweep (2026-12-09) and the sweep after
places joined the verdict key (2026-12-11), where every pair missed, reported 7 delivered
and 29 `intentional` groups, then 8 and 28. Seven groups differed: three changed status
between delivered and `intentional`, and four were listed in one report but left out as
not similar in the other. So one sweep's groups near the line between verdicts are one
draw, not a settled answer, and a change to the verdict key or the judge's identity redraws
them all. Asking twice and reporting where the answers disagree would show which groups
are unsettled, at twice the calls. How the variance splits between confidence levels has
not been looked at ([record](./records/2026/2026-12-11-verdict-key-places.md#the-check-on-hono)).

### The sweep can pair a function with a function nested in it

- **Added:** 2026-12-09
- **Trigger to act:** met on 2026-12-09 (a second such pair, below); next, the next change
  to `group`'s pairing rule.

`group` pairs only units in different functions (`src/toki/stages/group.py`, module
docstring), and a nested function is a function of its own (`function_of`). So an outer
function can pair with a closure inside it, whose text it contains: on redis-py,
`BackgroundScheduler._execute_recurring_coro` (`redis/background.py:296-355`) with its
`on_complete` (lines 311-336), judged `extract_shared` ([redis-py trial](./records/2026/2026-12-09-redis-py-trial/README.md)). It was 1 pair in 1454. Never
pairing two units of one file where one's lines contain the other's would fix it.

TanStack Query's sweep judged no such pair among 211, but two delivered groups list a block
and a block nested in it as separate members: `g-near_copies-f2d21dd16623cebf`'s 10 blocks
are three loops of `createPersister.ts` and blocks inside them, and
`g-near_copies-714c16f77627f306` holds `matchQuery.if@1` and its own `if@2`
([TanStack Query trial](./records/2026/2026-12-09-tanstack-query-trial/README.md)). Not a
second pair, so the trigger is not met; the same containment rule would apply to members.

The trigger was met on 2026-12-09 on hono 5.0.0 ([hono trial](./records/2026/2026-12-09-hono-trial/README.md)): the delivered group
`g-near_copies-01ccef1e8cfaee6f` paired jwk's factory `jwk` (`src/middleware/jwk/jwk.ts:49-174`)
with the handler it returns, `jwk.jwk` (lines 78-173), at 0.929. The judge called that pair
`not_similar`, so it cost a call but no wrong flag.

### The default judge budget barely reaches near-copies on a large repository

- **Added:** 2026-12-09
- **Trigger to act:** met on 2026-12-09; next, a sweep whose report has `skipped_groups`
  above 0 and most of its near-copy groups `unjudged`, or a change to `sweep_judge_budget`
  or the queue's order.

The queue puts copies first by size, then near-copies (`CandidateGroup.rank`). On redis-py
(834 groups; [redis-py trial](./records/2026/2026-12-09-redis-py-trial/README.md)) copies took about 240 of the default 300 calls: 204 groups judged, among
them 6 of the 636 near-copy groups (1 delivered, 5 `intentional`), and 630 near-copy groups
`unjudged`. Raised to 1500, the sweep judged all 834 in 1179 calls (86 min)
and delivered 67 near-copy groups, among them a race fix made in one of two parser copies
only (`redis/_parsers/resp3.py`, not `resp2.py`). The summary names the skipped groups and
the setting to raise, but not that nearly a whole layer went unjudged. A share of the budget
kept for near-copies, or a summary line saying how many near-copy groups were judged, would
fix it.

It did not recur on TanStack Query: 104 groups, all judged in 226 calls, so a second sweep
at 1500 made no call and gave the same groups and statuses from the verdict cache
([TanStack Query trial](./records/2026/2026-12-09-tanstack-query-trial/README.md)). Two
repositories suggest it is a matter of repository size.

<a id="a-sweep-can-judge-one-pair-twice-or-send-one-verdict-key-twice"></a>

### A sweep can list one pair in two groups

- **Added:** 2026-11-30
- **Trigger to act:** a sweep report that a coding session acts on lists a pair twice, or
  the next change to `group`'s pairing rule.

On hono a copy pair also formed the star of a near-copy group (`group` keeps copy pairs out
of near-copy edges, but other edges join both members and the centre is then paired with the
other copy), so it is listed twice; the second was a cache hit, and since `sweep` keeps
judged pairs by label, both groups show `"cached": true`
([log](../experiments/logs/2026-11-30-sweep-step2-hono.md#metrics)). It costs no judge call,
only a repeated entry in the report.

Pairs of the same code in other places no longer share one cached answer: the verdict key
takes each unit's file, symbol and level beside its code (2026-12-11), after the trials of
2026-12-09 found reports re-run from the cache giving 22 of 211 pairs (TanStack Query) and 22
of 299 (redis-py) a sibling pair's text, and in redis-py a group's status
([redis-py trial](./records/2026/2026-12-09-redis-py-trial/README.md)). (This entry used to
cover that shared answer too; its old anchor is kept for the records that link to it.)
On hono a fresh sweep with the new key and a second read from the cache gave all 56
listed pairs the same verdict and text, and the trial's one affected pair, judged apart,
got two different verdicts
([record](./records/2026/2026-12-11-verdict-key-places.md#the-check-on-hono)).

That fix costs the sweep judge calls. `pipeline.sweep` runs `suppress` on each group after
the groups before it are judged, so a pair with the same code as one already judged used to
be a cache hit; now each is a call of its own, and a sweep reaches fewer groups within
`sweep_judge_budget`. How many calls it adds has not been counted: the trials' 22 pairs are
siblings inside one group, which were already separate calls, and hono made 88 calls both
before and after. The new calls are pairs that were cache hits across groups in a first
sweep; a repository with the same code in many groups (mirrored packages) could add many.
Counting the pairs marked `cached` in a first sweep from an empty store, under the old key,
would bound it.

A place does not always tell two units apart: file, symbol and level are the same for a
Python function defined in both arms of an `if` or `try`, a property's getter and setter
and their blocks, same-named methods of objects in an array or passed as arguments, a
TypeScript class's `get v` and `set v`, or one helper inside two `describe(...)` callbacks.
When two such units also have the same code, their pairs with a third unit still share one
cached answer, which names the right file and symbol but may quote the other unit's lines:
the fault of [A cached verdict's text quotes a unit's old line
numbers](#a-cached-verdicts-text-quotes-a-units-old-line-numbers). How often a build has
two units with one place has not been counted.

### The sweep's centre favours a function holding two copies

- **Added:** 2026-11-30
- **Trigger to act:** a sweep report shows a group with members left out of its pairs (a
  member in the centre's function), or one is audited as a missed copy.

`group` picks the centre by the highest summed cosine over every member, members of its own
function included. A function that holds two copies of one block scores twice and tends to
become the centre, and its second copy, in the centre's function, is never paired (pairs only
across functions, ADR-0015 decision 4). On hono, 5 of 56 near-copy groups had members no pair
covered ([log](../experiments/logs/2026-11-30-sweep-step2-hono.md#metrics)). Sum the cosine
over members of other functions only, or pick one member per function before the centre.
Either changes which unit plays `new`, so cached verdicts are judged again in the other
direction.

### Deliberate copies can drop a whole star group

- **Added:** 2026-11-30
- **Trigger to act:** a sweep with a `.toki/sweep.toml` drops a group whose members, other
  than the centre, are near-copies of one another on one side of an entry, or a group's rank
  after `deliberate` is questioned.

`deliberate` drops each member–centre pair an entry covers. When the centre is on one side of
an entry (a core adapter) and every other member on the other (the adapter packages), every
pair goes and the group is dropped, though the members may be near-copies of each other
that no entry covers. Re-centring the group on what is left needs the vectors in the stage.
Also, a group's `best_cosine` after `deliberate` is that of the pairs it kept, a lower bound on
the best among its remaining members, so it can rank lower than it should. On hono the entry
dropped 30 whole groups, none of them such a star
([log](../experiments/logs/2026-11-30-sweep-step2-hono.md#metrics)).

### A guardrail-dropped answer leaves a sweep group unjudged for good

- **Added:** 2026-11-30
- **Trigger to act:** a sweep report lists an `unjudged` group although `judged_groups`
  equals `queue` (judging reached every group).

When a stage 7 guardrail drops the judge's answer (missing or bad ranges), the pair has no
judgement, so its group is `unjudged`. The dropped answer is cached, so every rerun gets the
same and the group never leaves `unjudged`; the report cannot tell it from a group the budget
skipped, except by `judged_groups` and `skipped_groups`. On hono none happened in 99 pairs
([log](../experiments/logs/2026-11-30-sweep-step2-hono.md#metrics)), so it does not yet need
a status of its own. A `dropped` status, or not caching a dropped answer, would fix it.

### Sweep findings could name the shared helper and ask whether the intent matches

- **Added:** 2026-11-30
- **Trigger to act:** the sweep's report is read by a coding session that acts on it, or a
  judge prompt version after `p1` is planned.

In the audit of step 1's 64 delivered groups, the user's notes (8 on the trial repository, 2
on hono) asked that a finding suggest the shared abstraction or helper the copies should
become, and prompt a check that the copies' intent and logic really match before merging
them (the hono notes are in the
[audit entry](../experiments/logs/2026-11-30-sweep-step1-audit.md)'s `audit-hono.json`). `p1`'s
`proposed_change` sometimes names a helper, but not always, and nothing asks for the intent
check. A prompt version or a report field could carry both; the guide asks the reader to
check intent by hand for now.

### The sweep judges one call at a time, and its judging loop sits in `pipeline.py`

- **Added:** 2026-12-01
- **Trigger to act:** a sweep with a few hundred uncached pairs takes too long for its reader,
  or the judging loop gains another rule.

`pipeline.sweep` sends each uncached pair as its own blocking `judge((pair,), …)` call. Step
1's `experiments/sweep_judge.py` ran them through a thread pool. With 10–30 s per `claude -p`
call, 300 calls take hours; hono's 98 took 7 min 38 s. Running in parallel needs a lock on
`_CountingJudge`'s count and the store writes kept on one thread. The budget is already
reserved per group, so it stays exact. The loop is also about 40 lines of policy in the
composition root: the per-group budget, a per-pair `except Exception`, and rebuilding the pairs
`suppress` dropped. A `stages/judge_groups.py` filter would test it without the whole
`sweep()`. A judge stage mode that leaves a failed pair unjudged would keep the failure
handling in one place. Two smaller points from the same review: whether a unit is public is
settled two ways (`group`'s parent lookup, `merge_emit`'s own rule), and `source_roots` means
top-level roots for the check but roots at any depth for the sweep (ADR-0015).

### `sweep_judge.py` prints verdicts while hand reads must be blind

- **Added:** 2026-11-30
- **Trigger to act:** `sweep_judge.py` is run again with hand reads, or its judging is reused.

It prints each call's verdict to stdout, so whoever runs it sees verdicts before labelling
the blind sheets: 10 hono copy verdicts were seen that way in step 1
([rerun](../experiments/logs/2026-11-30-sweep-step1-hono-rerun.md#arms)). Print progress
counts only; the verdicts are in `calls.json`.

### Match abstractions by purpose, not by parts

- **Added:** 2026-11-29
- **Trigger to act:** the sweep's first experiment has measured matching by corresponding
  parts, and a pair of equivalent abstractions it missed is known, or its misses are to be
  measured.

A sweep can match two containers (classes, files, directories) when their functions pair off
one to one by cosine, as well as matching single units. Two abstractions that serve one
purpose but are built differently (two retry mechanisms, two caches) have no parts that pair
off, so neither search sees them: the spec's
[weak Type-4 risk](./specifications/toki-diff-driven-similar-function-detection.md#risks-and-open-questions)
at the size of a module. Deferred from the sweep's first round on 2026-11-29.

1. Build a set of known equivalent abstractions first; none exists.
2. Have a model write a short description of each module's purpose (what it is for, what it
   owns, its main operations) from its outline, cached by content hash so an unchanged module
   is not described again.
3. Embed and compare the descriptions, and judge the nearest pairs on both outlines, against
   a rule written first.

The description call is a new use of a model: it needs a port, and an ADR that says which
code may go to it (N5), before any build. Type and interface declarations are not units, so
two equivalent types stay unseen either way.

**Worth.** Large equivalent abstractions are where consolidation pays most, and no diff shows
them. Limits: this is the costliest layer (a model call per module, on top of the judge) and
the least measured (a description is a model's guess, so precision under N1 is unknown), so
it waits for the result of matching by parts.

## An `intentional` pair whose ranges miss a one-sided fix is dropped

- **Added:** 2026-12-12
- **Trigger to act:** the next change to the judge prompt or to stage 8's range checks, or a
  trial in which a known one-sided fix's `intentional` twin is not shown.

Since [ADR-0024](./decisions/0024-intentional-pair-without-ranges-passes-f1-on-its-units.md),
an `intentional` pair with no ranges is checked on the whole of both units and always passes
F1 on a unit from stage 1, but one whose ranges miss the changed lines is still dropped as
`outside_changed_lines` (`check_ranges` in `src/toki/stages/merge_emit.py`). In a one-sided
fix the new lines are exactly the part the twin lacks, so a judge that names only the shared
region, as a careful one would, loses the twin; a pair with ranges is treated more strictly
than one without. In the [p6 against p5 field
replay](../experiments/logs/2026-12-12-judge-prompt-p6-trial-replay.md), `p6` gave no ranges
for only 29 `intentional` verdicts, yet `outside_changed_lines` dropped 55 pairs, so at least
26 of those drops had ranges (of any verdict; how many were `intentional` twins of a fix is
not checked).

Options, each a change to which findings are emitted (N1), so a decision: apply the
whole-unit rule to every `intentional` pair on a modified unit, which shows every judged twin
of a changed function; or keep the ranges and ask the judge for the new lines the twin lacks.

First measure, from the replay's cached verdicts (no new judge call): how many dropped pairs
are `intentional` with ranges, and the findings per check before and after ADR-0024 and
after each option, which ADR-0024 accepted without a figure ([its
record](./records/2026/2026-12-12-intentional-pair-without-ranges.md#how-many-more-findings)
gives only an upper bound).

**Worth.** The twin of a one-sided fix is the finding toki exists for, and it is already
judged and paid for. Limits: more `intentional` findings to read, which wants the folding in
[A fix to one side of a mirrored pair prints many `intentional`
findings](#a-fix-to-one-side-of-a-mirrored-pair-prints-many-intentional-findings).

## A cached verdict's text quotes a unit's old line numbers

- **Added:** 2026-12-11
- **Trigger to act:** a finding or sweep pair served from the verdict cache quotes line
  numbers that no longer match its unit, or the next judge prompt version is planned.

The judge is shown each unit with its absolute file line numbers on every line, and every
prompt asks it to explain "naming the units and lines" (`src/toki/adapters/claude_judge.py`,
`_unit_block` and the `_PROMPTS` texts). The verdict key leaves line numbers out
(`verdict_key` in `src/toki/model/fingerprint.py`), so a verdict survives an edit above its
units, and stage 7 makes the cached ranges relative to each unit's first line
(`_to_cache` in `src/toki/stages/judge.py`). The reasoning and proposed change are cached as
written. Once either unit moves within its file, a cache hit shows correct ranges but text
naming the old lines: the same fault as the shared-answer bug that file, symbol and level
in the key fixed (2026-12-11), for lines instead of files. It was there before that fix,
which left it alone. A coding session reading such a finding looks at the wrong lines, or
has to work out that the lines moved.

Two fixes, each with a cost:

- **Number each unit from 1 in the prompt.** The judge's text and ranges are then relative
  by construction, and the key stays as it is. This changes the prompt, so it needs a new
  prompt version, and that misses the whole cache once. Phase 0's precision figures were
  measured on the current prompts, so a new prompt is a new experiment. The text would say
  "line 3 of the new unit", which a reader has to translate.
- **Put the units' line ranges in the key.** No prompt change, but every edit above a unit
  misses the cache and pays a judge call again. That is the cost ADR-0009 gave for not
  caching by unit id.

A third, cheaper option: cache each unit's first line with the verdict, and when either
unit has moved since, say so beside the cached text, with the offset.

**Worth.** Wrong line numbers in a finding's text mislead the session that acts on it,
though its ranges and verdict are right. It shows on a cache hit after a unit has moved
within its file, and when two units with the same code also share a place ([A sweep can
list one pair in two groups](#a-sweep-can-list-one-pair-in-two-groups)). How often either
happens has not been counted.

## Check latency: git, model load and batching

- **Added:** 2026-11-21
- **Priority:** High (ranked 2026-12-10: a check that runs out its budget fails open and reports nothing)
- **Trigger to act:** phase 1 sets the review stage's time budget (N2), or logged check
  latency approaches it.

Phase 0 favours simple code over speed. Known costs: one `git` subprocess per file (index
build) and about three per changed file (check), where `git cat-file --batch` and one
`git diff` pass would do; the embedding model and index load even when a diff has nothing
to embed (4.7 s of a 4.9 s check on hono, with UniXcoder; Qwen3-Embedding-0.6B, E4's
choice, is about 5× larger); each text is tokenised more than once;
alignment runs one unbatched forward pass per unit and repeats stage 3's pass for diff
units; every sqlite write commits on its own. Judge calls are sequential (see
[the pipeline reference](./reference/diff-check-pipeline.md), Known gaps).

Judging is where the time goes: phase 0's judged runs took a median of 89-131 s per case and
at most 934 s, almost all of it those calls (`src/toki/configs/v1.toml`, `time_budget_s`). Run them in
parallel first, before the costs above and before anything that adds judge calls. A whole
branch can already pass the budget: on 2026-12-07 `toki check` of toki's own Python-support
branch against `main` (eight commits, a 1.9 MB diff) ran out of its 1800 s while judging and
failed open, where the same check against the branch's own head took minutes.
On redis-py (2026-12-09, [redis-py trial](./records/2026/2026-12-09-redis-py-trial/README.md)), `toki check --commits` of `2669787b` (300 new lines in both
cluster clients, 48 units checked) made 327 judge calls and took 1445 s of the 1800 s;
across six replayed commits, 328 of 363 judged pairs came back `not_similar`.

### `toki sweep` and a reused `toki index` import torch to find the device

- **Added:** 2026-12-06
- **Trigger to act:** a reused `toki index` or a `toki sweep` of an indexed commit is found
  to spend its time starting up.

The build key holds the embedder's identity, which names the device
([ADR-0022](./decisions/0022-index-builds-on-demand-under-a-lock.md), decision 4), so finding
a build without loading the model still imports torch to see whether CUDA is there
(`hf_embedder.identity_of`), about 1 to 3 seconds. Caching the device per machine, or
reading it from a cheaper source, would save it.

### Cache or batch the module map's reads

- **Added:** 2026-11-27
- **Trigger to act:** logged latency of the `module_map` step shows on a large monorepo in
  phase 1 (it measured about 1 s per 100 packages).

With `module_map = "repository"` each check reads every package's `package.json` and
tsconfig files, then each entry file and barrel it reaches, one `git show` each, and parses
the latter (about 0.25 s for the map and 0.8 s for the surfaces on 100-package fixtures).
Batch the reads with `git cat-file --batch` (a `Repo` port change), or cache the map and its
surfaces by `(head, digest)`.

### Let the time budget interrupt a running stage

- **Added:** 2026-11-21
- **Trigger to act:** logged latency shows one stage alone exceeding the review stage's budget
  (N2).

The budget is checked before each stage and between judge calls, but a stage already running
(embedding a large diff, say) runs to the end.

## A small edit flags duplication that was already there

- **Added:** 2026-11-24
- **Priority:** High (ranked 2026-12-10: a precision miss whose trigger is met)
- **Trigger to act:** phase 1's audit finds a finding whose duplication predates the diff, or
  the first verdict is enabled for delivery (phase 3 planning).

A modified function is compared whole, and a match counts when one of its matched ranges
holds a changed line (F1, `merge_emit`'s `outside_changed_lines` check). When a function was
already a near-duplicate before the diff, the matched range covers most of it, so changing
one line inside it raises the old duplication as if the diff had introduced it. The design
leaves duplication outside the diff to the sweep, and an agent told to refactor here edits
far more than it changed. An `intentional` pair with no ranges is checked on the whole of
both units (since 2026-12-12), so for it any changed line counts. Found by reading the code,
not measured. Measure it on phase 1's
logs: for each finding on a modified unit, the share of the matched new-side range that is
changed lines. If low shares are common, the options are a minimum share in the F1 check, or
comparing the unit's base version too and dropping a pair that already matched there; either
changes which findings are emitted (N1), so it is a decision.

The share cannot be read from the logs as they are: outcome events hold neither ranges nor
changed lines, and the findings JSON holds ranges but not changed lines. Record the changed
lines before phase 1 starts. Comparing the base version looks the better option, since a
minimum share would also drop a finding whose one changed line completes a duplicate.

Trial data point (2026-11-28): the one finding that reached the invoking LLM paired two methods
that were both in the base; the diff added one call to each, 2 of the 9 matched lines
([record](./records/2026/2026-11-25-first-use-with-yotamake.md#what-the-trial-showed)). That
meets the trigger: this entry is ready to act on.

### Compare the base version by fingerprint first

- **Added:** 2026-11-26
- **Trigger to act:** the base-version comparison above is chosen.

When a modified unit's base version has the same normalised fingerprint as its partner, the
pair already matched before the diff, and no embedding or search of the base is needed to
drop it. Only edited near-duplicates need the base embedded and searched. Deslop's
`--diff --only-changed` keeps any cluster touching the diff, so it does not solve this
([the Deslop notes](./backlog/deslop-ideas.md)).

**Worth.** Low on its own: a cheap first step for exact cases inside a decision that is
already favoured. Do it with that decision, not before.

## The coding agent kept a real copy whose two sides had already drifted

- **Added:** 2026-12-09
- **Priority:** High (ranked 2026-12-10: drift is the failure toki exists to prevent)
- **Trigger to act:** part 1 is done; part 2's trigger: a second finding the coding agent
  answers `keep` and the user answers `right` with `extract` or `reuse`, or a measurement of
  drift on the four trials' twins is planned.

On branch `fix/gitrepo-hook-env` (PR #72), `toki check` paired `GitRepo._git`
(`src/toki/adapters/git_repo.py`) with `home._git_bytes` (`src/toki/adapters/home.py`):
`extract_shared`, confidence medium, proposing one git runner both call. The judge was
right. The coding agent (Claude, following the instruction text) recorded `keep`: the rule
that had drifted (which git variables to strip) was now shared, and what was left was "a
request wrapper", which the text lists as boilerplate to keep. The user asked whether their
purpose was the same (it was: run one git command, return its output or raise an error), then
answered `right`, `extract`, and the runner was extracted (`git_repo.run_git`).

The miss was the agent's, and the text led it there. The branch existed because the two
sides had drifted: a fix to the git environment (`3b90ee5`, 2026-11-27) reached one and not
the other, so the pair had already shown the failure that condition (1) asks the agent to
name. The text's keep rule let "the common part is boilerplate" outweigh that, and nothing in
it asks whether the two do the same job, or whether one side was ever changed without the
other.

The fix, in two parts:

1. **Done (2026-12-10): the instruction text.** Before the reuse and keep rules it now asks
   two questions: do the two pieces do the same job (not just look alike), and has one side
   ever been changed without the other (`git log -L` on each, and what the branch changes)?
   A change one side got and the other needed is condition (1)'s failure, seen, and common
   code that has drifted is not boilerplate. A history cut short (a moved file, a shallow
   clone) is reported as not verified. A repository gets the text at its next
   `toki setup`; this repository's `CLAUDE.md` section was replaced in the same branch.
   Left open from the review of PR #74: the text sends the agent to `toki status` for the
   base commit, because `toki check`'s text output names it only when it says `not checked`
   (`_check_text` in `src/toki/cli.py`; `--json` carries it). It is not always
   `git merge-base HEAD main`: a local main left behind loses to `origin/main`
   (`_nearer` in `src/toki/adapters/home.py`). Printing the base with the findings is a code
   change for its own branch. Watch, too, whether the
   question makes the agent recommend sharing for pairs the user then answers `wrong` or
   `--no-change` (`toki history`): almost any pair with history has a one-sided commit, and
   only "that the other needed too" filters them (N1).
2. **toki itself.** Give the finding the history as a fact, the way `proof:` gives a hash: a
   `drift:` line when a commit since the two units last matched changed one side's matched
   range and not the other's, read through the `Repo` port (`git log -L` over each range),
   with no judge call. It would serve [Say when a change did not reach an intentional
   twin](#say-when-a-change-did-not-reach-an-intentional-twin) as well, which needs the same
   fact about the diff. It adds git calls to a check (N2) and a line to the output ADR-0024
   describes, so it needs a decision; part 1 does not. `git log -L` alone would have missed
   PR #72's drift: replayed at its base (591e9da), the fix `3b90ee5` is in neither side's
   history, because a later commit moved `_git_bytes` into a new file and its line history
   starts there; in a shallow clone both sides list the same commits. The measurement on the
   twins should count such cut histories, and the line must not read "no drift" there.

The [trial repeat](../experiments/logs/2026-12-12-judge-prompt-p6-trial-repeat.md) (2026-12-12) read 259 changed verdicts against the code, and history
decided many of them: hono's sanitize fix that V2 got 395 days late, jwt and jwk's bearer
check and realm fixes made twice (`5463db27`, `30277aee`), one BOM fix in four `createResult`
copies (`64d4cd22`), redis-py's sync and asyncio recorders fixed in lockstep. The judge saw
none of it. A `drift:` line is the cheapest way to give a session that fact, and
[ADR-0025](./decisions/0025-families-are-facts-for-the-caller.md) used the same
fact across a family as its holes, until
[ADR-0026](./decisions/0026-the-caller-finds-families-in-the-findings.md) left families to
the calling agent.

**Worth.** One case, but a costly kind of miss: the one finding that named a drift already
paid for was answered keep, and only the user's question turned it. Part 2 is a new signal,
and it is worth measuring on the four trials' twins, which all drifted, before building.

## A fix to one side of a mirrored pair prints many `intentional` findings

- **Added:** 2026-12-09
- **Priority:** High (ranked 2026-12-10, for its part on a change that did not reach a twin)
- **Trigger to act:** phase 1 data shows sessions answering runs of `intentional` findings,
  or a user asks for less of them.

Every verdict but `not_similar` is printed
([ADR-0024](./decisions/0024-intentional-pair-without-ranges-passes-f1-on-its-units.md)), and the instruction
asks a session to decide and record each. On redis-py, which keeps hand-written sync and
asyncio twins, an asyncio-only fix (`30bd3cf6`) printed 14 findings, all `intentional`, and a
cluster change (`2669787b`) 8 of 9 ([redis-py trial](./records/2026/2026-12-09-redis-py-trial/README.md)). Each was right to say keep both, but each is a
finding to read and answer. Folding `intentional` findings into one line per new unit, or
listing them after the actionable ones, would cut the reading without hiding them; either
changes what ADR-0024 asks of the output.

On TanStack Query, which keeps one hand-written adapter per framework, it recurred: 28 of 28
findings on seven replayed commits were `intentional`, 11 of them from one react-query
devtools fix (`0992a9291`) and 7 each from two `useBaseQuery` fixes
([TanStack Query trial](./records/2026/2026-12-09-tanstack-query-trial/README.md)). Folding
them would also hide the one that mattered (below).

On toki's own code ([toki trial](./records/2026/2026-12-09-toki-trial/README.md)), adding the Python parser beside the TypeScript one (`a1bfea0`)
printed 6 findings, all `intentional`, one per parser method that mirrors its twin.

The [trial repeat](../experiments/logs/2026-12-12-judge-prompt-p6-trial-repeat.md) (2026-12-12) adds the shape behind these runs: one new unit paired
with each sibling in turn (preact's `useBaseQuery` came up as the `existing` candidate 8
times, Svelte's `createBaseQuery` 8, async RESP3 `read_response` 6). [ADR-0025](./decisions/0025-families-are-facts-for-the-caller.md)
answered this entry with one block per family; its method failed its measurement, and
[ADR-0026](./decisions/0026-the-caller-finds-families-in-the-findings.md) lets the calling
agent name the family these findings show instead, so the findings are still printed one
per member.

### Say when a change did not reach an intentional twin

- **Added:** 2026-12-09
- **Trigger to act:** met on 2026-12-09 (a second case, below); then the next change to
  the judge prompt or to how `intentional` findings are printed.

An `intentional` verdict says the two copies should stay separate; it says nothing of a
change made to one of them. On TanStack Query, `toki check --commits` of react-query's
`ed20b6d75` (2026-05-23) paired its `useBaseQuery` with preact-query's, and the judge's
proposed change named the two react changes preact lacked (`subscribed` in
`_optimisticResults`, `query` passed to `ensurePreventErrorBoundaryRetry`). preact-query got
them 89 and 147 days later (`491380289`, `2ce51902d`; [TanStack Query trial](./records/2026/2026-12-09-tanstack-query-trial/README.md)). The
instruction tells a session to treat the verdict and reasoning as hints and keep both by
default, so the sentence would most likely have gone unread. A finding whose new side
changed lines that its match does not have could say so on a line of its own ("not in the
twin: port it?"), or the judge could be asked for it; either changes the output ADR-0024
describes and the judge's answer schema.

The second case, on hono ([hono trial](./records/2026/2026-12-09-hono-trial/README.md)): `toki check --commits` of `38f756dd` (2025-10-05), which
sanitised non-ASCII header values in aws-lambda's V1 and ALB event processors
(`src/adapter/aws-lambda/handler.ts`), paired V1's loop with V2's. The judge's reasoning said
that V1 sanitised each value with `sanitizeHeaderValue` and V2 did not; its verdict was
`intentional`, and it proposed no change. V2 got the fix on 2026-11-04 (`8b7f9e97`),
395 days later, after non-ASCII headers were answered with 400.

## Small and low-confidence copy findings fill the caller's reading

- **Added:** 2026-12-12 (the trial repeat)
- **Trigger to act:** `p6` or a later prompt is put in a config, or phase 1 data shows
  sessions answering runs of low-confidence `extract_shared` findings `keep`.

Every verdict but `not_similar` is shown to the calling agent
([ADR-0024](./decisions/0024-intentional-pair-without-ranges-passes-f1-on-its-units.md),
decision 1). In the [trial repeat](../experiments/logs/2026-12-12-judge-prompt-p6-trial-repeat.md), 9 of committed `p6`'s 15 `extract_shared` findings
over the common jobs were low confidence, and reviewers read most of its flags on changed
items as guards, early returns and dev-only warnings of three to five lines, often ones it
called boilerplate itself (55% of its copy verdicts on those items). Two narrow cuts, each a
change to what ADR-0024 says is shown, so each needs a decision:

1. **Show low-confidence `extract_shared` as a count, not as findings.** It stays in the
   saved run and `--json`; the text says how many were left out.
2. **A higher statement floor for block-level pairs, unless a hash proof backs them.** The
   tiny guards are almost all sub-blocks; the real findings came from function pairs and
   proven copies.

Measure both on the held-out set (below, under verbatim copies) before shipping either:
precision before recall (N1), but a one-sided fix can sit in a short block.

## Verbatim copies judged `intentional`

- **Priority:** High
- **Added:** 2026-11-23 (updated 2026-12-12, after the trial repeat)
- **Trigger to act:** a held-out set of real copies that `p1` calls `intentional` exists whose
  reasoning no one has read (a fresh sweep run on another repository or a later commit, with
  hand labels made blind), or phase 1's audit finds verbatim duplicates logged as
  `intentional`. (The first judged fragment run, 2026-11-25, used `p1`:
  `experiments/logs/2026-11-25-fragment-judged.md`.)

On partial-v1, whose planted blocks are verbatim copies, the judge called the copied block
`intentional` (or `not_similar`) in 7 of 30 cases in E2, cosine 0.96 to 1.0. S18b's judge
check re-judged them: Sonnet 5.5 and Opus 5.5 both still call 3 of the 7 `intentional`
(p012, p045, p047), so it is the prompt, not the model
(`experiments/logs/2026-11-23-phase1-thresholds-and-judge.md`). Read the reasoning in
`runs/2026-11-23-phase1-thresholds-and-judge/pairs.json`, then tighten what prompt `p1`
says `intentional` means (a copy planted inside an unrelated function is not an intended
variant) and re-run the partial-clone set.

`p2` did that and failed its pre-registered rule (held-out copied blocks 15 to 20 of 20, but
wrong pairs 3 to 4 of 20): `experiments/logs/2026-11-24-judge-prompt-p2.md`. It is in no
config. The next attempt needs a fresh held-out set and, better, wrong pairs labelled by hand;
the sweep's step 1 judges real copies and near-copies, a source for both. The synthetic
inline set meant for it was dropped ([the record](./records/2026/2026-11-29-copy-judging.md)).

The sweep's step 1 met the trigger: on hono, `p1` called 5 of 11 exact copy groups (equal
normalised fingerprints) `intentional` on the first run, every one of them labelled worth
acting on by hand, and again 5 on the rerun
([first run](../experiments/logs/2026-11-29-sweep-step1.md#metrics),
[rerun](../experiments/logs/2026-11-30-sweep-step1-hono-rerun.md#metrics)). The hand-labelled
groups and decoys in the runs' outputs are real copies and real wrong pairs for the next
attempt's held-out set. On equal fingerprints a judge call is not needed at all ("Prove copies by normalised hash
before the judge").

`p3` was that attempt and failed its pre-registered rule
([its entry](../experiments/logs/2026-12-02-judge-prompt-p3.md#decision); [the
record](./records/2026/2026-12-02-judge-prompt-p3.md)). It asks `intentional` for a design
reason the code or its place shows and calls short boilerplate `not_similar`. On the
held-out copies `p1` was already at the ceiling (actionable 53 of 54 calls, 18 of 18 pairs,
both repositories summed; `p3` 52 and 18), because every copy whose `intentional` verdict
started the work had had its reasoning read and so went to the development part. On those
development copies `p3` moved the verdicts from `intentional` to `not_similar`, not to
actionable (hono 1 of 18 calls actionable, the private repository 0 of 9). It did flag
fewer held-out wrong pairs on both repositories and filed no boilerplate as `intentional` on
the private one. `p3` stays in `claude_judge.py` beside `p1` and `p2`, in no config.

A next attempt needs held-out copies that `p1` misses, labelled blind, and must show they
move to actionable, not merely out of `intentional`. It can reuse `experiments/prompt_set.py`
and `prompt_check.py --set`, and `p3`'s wording as a starting arm, leaving out
`--intentional` and checking the delivered count before spending calls (the
[experiments README](../experiments/README.md#judge-prompt) says why). Of the private repository's
hand read behind the set, a second reader agreed on 3 of the 4 audited groups; the fourth,
read as borderline, is the user's to settle. Those groups are in the development part only.

The real copied-fragment set `fragments-real-v1` (2026-12-02; typeorm, mikro-orm,
ionic-framework) was never judged: its search scoring failed first and statement windows were
removed ([the entry](../experiments/logs/2026-12-02-fragment-real-search.md#decision)). It
says nothing yet about `intentional`, but it is a source for the next attempt: 62 held-out
duplications labelled worth acting on blind, with the user's audit, and no reasoning read
([the set](../experiments/logs/2026-12-02-fragment-real-set.md#metrics)). v1's search hands
on the right pair for about 60% of them, so only those can reach the judge.

On redis-py (2026-12-09, `p5` under `v4`, not hand-labelled blind; [redis-py trial](./records/2026/2026-12-09-redis-py-trial/README.md)), the first sweep
held 88 exact sync/asyncio twin groups (cosine about 1.0), all but one with no `await` in
them: the judge flagged 12 and called 76 `intentional`. The split shows no rule a reader can
see: `parse_retry_on_error` and `parse_ssl_verify_flags` were flagged while
`ConnectionPool.from_url` and the module-level `__getattr__`, identical in the same two
modules (`redis/connection.py`, `redis/asyncio/connection.py`), were called `intentional`.
Mirror pairs inside one file, which are not twins, split the same way: `zrank`/`zrevrank`
(`redis/commands/core.py`) was flagged while `zrangebyscore`/`zrevrangebyscore` and the
time-series `incrby`/`decrby` were called `intentional`. Those reports are a source of
copies `p5` calls `intentional`, but their reasoning has now been read.

On TanStack Query (2026-12-09, the same terms; [TanStack Query trial](./records/2026/2026-12-09-tanstack-query-trial/README.md)), copies across
adapter packages were judged alike (27 of 28 groups `intentional`), but within lit-query
they were not: three identical `syncClient` methods were flagged `extract_shared`, while
eight copy groups in the same controllers were called `intentional`: six of whole methods
(`subscribe`, `onConnected`, `onQueryClientChanged` and constructors) and two of blocks
inside them, equal after normalisation (three have a best cosine under 1: 0.96 to 0.978).
All of those classes
extend one `BaseController` (`packages/lit-query/src/controllers/BaseController.ts`).

On hono 5.0.0 (2026-12-09, the same terms; [hono trial](./records/2026/2026-12-09-hono-trial/README.md)), the jwt and jwk middleware share five
identical blocks of token extraction (`src/middleware/jwt/jwt.ts` and
`src/middleware/jwk/jwk.ts`, lines 83-120): the judge flagged two copy groups and called
three `intentional`, one of them (`if@6`, lines 102-113) nested inside a flagged one
(`if@4`, lines 99-120).

`p6` is the next attempt (2026-12-12): drafted, in `claude_judge.py` and in no config. It
judges the same job as a black box, so a re-write in another style (an iterator for a
loop, a table for a switch) counts, and gives `intentional` only for a reason the code or
the paths show. It also takes up [Proven worth
copies still set aside as `intentional`](#proven-worth-copies-still-set-aside-as-intentional),
[Say when a change did not reach an intentional
twin](#say-when-a-change-did-not-reach-an-intentional-twin) and the wording half of [A cached
verdict's text quotes a unit's old line
numbers](#a-cached-verdicts-text-quotes-a-units-old-line-numbers). Its test against `p5`
is drafted but not committed: an entry is committed whole before its run, with the hashes
of the runner that counts it, and no runner yet asks a proven pair under a chosen prompt.
Left to do, as sessions: build that runner (proven pairs asked as stage 7 asks them, hidden
pairs and missing calls counted, Newcombe's interval), draw 30 held-out `reimpl-v2` cases and
build the two drift pairs as sets, commit the entry with their hashes; then run it; then
the user's decision on a config that names `p6`. The test reuses the hash-proof held-out
pairs, since no fresh blind set exists, and says what that costs. It also names, from PR
#79's review:

- the proof line's templates were tested only under `p1`'s text, so a proven pair asked under
  `p6` is a new combination;
- `toki check` prints every finding it does not hide, whatever its confidence (only the
  delivery rule reads it), so a copy `p6` keeps at low confidence as boilerplate is read by
  the session where `p5` hid it: the test needs a bar for that, or a config naming `p6`
  needs a decision on how low-confidence findings are shown (N1);
- `p6` was drafted with the four trials in view, and `reimpl-v2` is built from hono, one of
  them, so the drawn cases are checked for overlap with the trial's findings;
- `p6` is about 2.5 times `p1`'s length, so the run records tokens and seconds a call;
- the 2026-12-12 [field replay](../experiments/logs/2026-12-12-judge-prompt-p6-trial-replay.md) of the four trials ran an earlier draft and was read,
  so its pairs are development data. Two of its leads are for the test to count: about 11
  of the draft's "X lacks Y" claims were wrong, because the check sat outside the sub-block
  shown, and step 2's "the same file and the same symbol" is narrower than how TanStack Query
  and hono mirror their packages, so react and preact twins were flagged as shareable.

The committed `p6` has its first field data: the [trial
repeat](../experiments/logs/2026-12-12-judge-prompt-p6-trial-repeat.md) (2026-12-12, toki
0.5.0, the same four projects, so development data too; no rule). Over the jobs all sides
ran it gave 32 findings (the trials 48, the draft 29), 14 of them at low confidence; it
showed all three known one-sided fixes, though on TanStack's it named one of preact's two
missing changes. Of its copy verdicts on changed items read against the code, 55% were
boilerplate (the draft's new flags 57%, counted on another base), so no sign that the
committed boilerplate rule cut those flags. The draft's
other two leads carry over: 8 wrong "X lacks Y" claims, and mirrored trees split
inconsistently (9 redis-py sync/async groups of pure logic changed in lockstep kept
`intentional` while like twins were flagged). The test should count all three.

### Build the held-out labelled set before `p7`

- **Added:** 2026-12-12 (the trial repeat; updated 2026-12-14)
- **Trigger to act:** before the next prompt after `p7` is drafted, or before any prompt goes
  into a config.

`p7` was drafted and tested before this set was built (the user's choice, 2026-12-14). It
failed its own test ([the entry](../experiments/logs/2026-12-13-judge-prompt-p7.md)), so the
set is not needed for `p7`; it is still needed before any prompt goes into a config.

The four 2026-12-09 trial projects are now development data for `p6` twice over (the field
replay and the [trial repeat](../experiments/logs/2026-12-12-judge-prompt-p6-trial-repeat.md)), and two field runs gave leads but no decision. Freeze a
blind set from repositories no prompt was drafted on: about 100 to 150 pairs, real copies
and near-copies from a fresh sweep plus wrong pairs, labelled by hand by the decision rule
in the instruction text, before any prompt is run on it. Every prompt or delivery change
then passes through it under a rule written first. It also serves the parts below and the
entry on small and low-confidence findings.

### Ask the judge for facts, and derive the verdict in code

- **Added:** 2026-12-12 (the trial repeat)
- **Trigger to act:** the held-out set exists and the next prompt after `p7` is drafted.

Most of `p6`'s errors in the repeat were in choosing the label, not in what it saw: some
findings were labelled `extract_shared` while their proposed change said to leave the code;
tiny guards it called boilerplate were still tagged `extract_shared`. Ask instead for fields:
one rule or not; the failure if one side changed and not the other (a sentence, or "none");
whether the shared part is boilerplate; what differs. `merge_emit` derives the verdict: no
failure named means keep, the instruction's condition (1) in code. With ADR-0026 the judge's
part narrows to the screen (same job or not), which this schema makes explicit. A new
answer schema and prompt version, so an experiment.

### Scope "X lacks Y" claims to the code shown

- **Added:** 2026-12-12 (the trial repeat)
- **Trigger to act:** the next prompt revision.

About 8 of `p6`'s claims that one side lacks something were wrong in the repeat (hono's
jwt "lacks" both cookie branches, `jwt.ts:102-119`; TanStack's `removeQueries` "has no"
partial match, `createPersister.ts:476`; redis-py's async `run` "only checks channels",
`asyncio/client.py:1909-1913`): these were about code outside the unit the judge saw. One
prompt line ("say *not shown*, not *lacks*, for anything outside the code given"), and for a
sub-block the enclosing function's signature and guards in the request.

### Measure verdict noise before blaming the prompt

- **Added:** 2026-12-12 (the trial repeat)
- **Trigger to act:** before a prompt change is made to fix inconsistent verdicts.

Every pair has been judged once. In the repeat, two nested blocks of the same lines got
different verdicts: `redis-py-dg016`/`tg068` (`asyncio/connection.py` 2966-2975,
`extract_shared`) against `redis-py-tg070` (2967-2975, `intentional`), and `dg008` against
`dg013` in `maint_notifications.py`. Those are different requests, a line apart, so they show
instability, not strictly sampling noise; but the mirrored-tree inconsistency may be
sampling, not the prompt. Judge about 50 pairs three times each (about 150 calls) and count
how often the verdict changes: that bounds what any prompt can fix.

## The sweep report does not roll up related groups

- **Priority:** High (set by the user, 2026-12-01)
- **Added:** 2026-12-01
- **Trigger to act:** part 1 is done; part 2 has its own trigger, below.

`toki sweep` reports each confirmed group on its own
([ADR-0015](./decisions/0015-report-only-sweep-for-copies-and-near-copies.md)), so its reader
must read the whole report to see that several groups are one problem. A run on the trial
repository (2026-12-01; swept commit `4144465b`; config `v1-sweep-vault`, the values of
[`v1-sweep-hono`](../experiments/configs/v1-sweep-hono.toml) under its own version; 178 judge
calls, none failed; report SHA-256
`8f639dd03fad333d67e5c899dd5ccd7f4e60a33393e19c9e743f925942b0af88`, kept in the repository's data
directory and described here by counts only under
[ADR-0014](./decisions/0014-experiments-send-cleared-target-code-to-an-llm.md)) delivered
26 groups. Six of them were pieces of one duplication between the same two functions: the
whole function as a near-copy group, three copy groups of blocks inside it, and two
near-copy groups pairing those blocks crosswise (an outer block of one with an inner block
of the other). Four more shared members: two copy groups of blocks in one class and two
near-copy groups that pair that class's methods with a second class, both judged
`reuse_existing` with the same method to reuse. Five other groups each proposed a separate
private helper for one shape of code (check a failed response, parse its body, throw), in
three classes and two packages.

`group` did not fold the six because folding is narrower: a block copy group folds only
into a function *copy* group whose members hold all its blocks (`_folded`), and here the
whole-function pair is a near-copy; the near-copy block pairs join blocks at different
depths, which the masks do not cover.

1. **Done (2026-12-01):** the report's `roll_up`
   ([the sweep report](./reference/diff-check-pipeline.md#the-sweep-report)). Re-run on
   the run above from its verdict cache (0 judge calls), it gave 16 findings from 26
   groups as replayed. Built as planned below, except that its places are files, not
   classes ("one class holding four findings" is, as built, one file holding four):
   [roll-up places by class](#roll-up-places-by-class). The plan as written:
   **Roll up confirmed groups, with no model.** In the report, merge delivered groups that
   share a member or overlap in lines, and list together the merged findings that sit in one
   file or one class, ranked by how many they hold. A pure function over the groups already
   judged, beside `emit_groups` and `model/sweep.py`: no judge call, no new verdict, so
   precision (N1) is untouched. Replayed on the run above it gives 16 findings from 26
   groups: the six as one, the four as one, and one class holding four findings. It does
   not join the five helper groups, which share no member and sit in different files; that
   is part 2's work. Widening `group`'s folding instead, before the judge, would save the
   calls the six cost but changes what is judged, so it is not free under N1 and is not
   proposed here.

   The groups stay in the report as they are, and the roll-up is an added list that refers
   to them by `group_id`. That keeps the report "a ranked JSON report of groups" (ADR-0015,
   decision 1) and keeps a group as the finding counted towards decision 6's 100 audited
   findings. If roll-ups were to replace groups as the unit read or audited, that is an
   amendment to ADR-0015 first.
2. **Propose an abstraction across groups, with a model.** A call that reads a roll-up's
   groups and proposes the one abstraction they should become (a shared error helper, a
   hook, a client option), and where it lives. It needs a new prompt and output outside
   `p1`'s measured precision, so it is a logged experiment first, and it is where a model
   most easily overreaches: the run's helper groups span a client and a worker that throw
   different error types, and a shared helper needs a home both can import. If toki
   makes the call, it is a new use of a model beyond the judges ADR-0007 clears, so it needs
   a port and an ADR on which code may go to it (N5) before any build, as for
   [matching abstractions by purpose](#match-abstractions-by-purpose-not-by-parts); the
   coding session that reads the report doing it needs neither. **Trigger:** a coding
   session acting on a rolled-up report misses a cross-group fix a person then sees, or a
   judge prompt version after `p1` is planned.

Close to [Sweep findings could name the shared helper and ask whether the intent
matches](#sweep-findings-could-name-the-shared-helper-and-ask-whether-the-intent-matches),
which asks the same of one group; part 2 asks it of several. Part 1's merge on shared
members would also list once the pair that [a sweep can list in two
groups](#a-sweep-can-list-one-pair-in-two-groups).
It is not the design's container layer ([the sweep design](./backlog/sweep-design.md#layers)),
which matches classes and files by their parts before judging, to find duplication the pair
layers miss, and found nothing worth acting on in step 1; this regroups what the judge
already confirmed. Nor is it `consolidate_cluster` (spec, phase 4), a verdict for a diff
that joins a known group.

**Worth.** Part 1 cuts the run's 26 groups to 16 findings at no judge cost, and shows where
one change clears several of them. Part 2 would join what part 1 cannot (findings of one
shape in different places) and propose the change, but only one run on one repository
stands behind the need for it.

### Roll-up places by class

- **Added:** 2026-12-01
- **Trigger to act:** a sweep report's `roll_up` lists under one file findings in two or
  more classes that should be read apart.

The roll-up's `places` are files, which covers a class (it lies in one file) but lists two
classes of one file together. Per class needs each unit's enclosing class or object, which
the parser knows while it walks but does not keep. Its symbols cannot stand in: they join
classes, objects and enclosing functions with dots, and names hold dots of their own
(`this.on`, `[Symbol.iterator]`), so splitting a symbol splits or misnames classes. Record
it on `Unit` (the parser's scope without its functions, a block taking its function's),
which changes the store's unit schema: an index built before has none until rebuilt.

## Re-check p5 against p4

- **Added:** 2026-12-07
- **Trigger to act:** before `v3`, `v4`, or any config whose `prompt_version` is `p5`, becomes the
  config the commands run by default (`DEFAULT_CONFIG` in `cli.py`).

`p5` is `p4` with "pairs of TypeScript code units" read "pairs of code units", so that Python
pairs are not asked as TypeScript; `src/toki/configs/v3.toml` carries it. Its check against
`p4` on 27 hono pairs, 3 calls each, came out "differs"
([entry](../experiments/logs/2026-12-07-judge-prompt-p5.md)): the two prompts agree within
noise overall (actionable agreement gap 0.016) and their majorities differ by one pair either
way, but one pair labelled not worth, a 4-line loop in two copies of hono's Lambda adapter,
went from `intentional` on all 3 `p4` calls to actionable on all 3 `p5` calls. Three calls on
27 pairs cannot tell whether the one word or fresh-call noise did it. Re-run the check on more
labelled TypeScript pairs (the hash-proof fragments set, or more calls a pair), with its rule
stated before the run, so that a default `p5` traces to a check it passed. Until then
`toki setup` writes `extends = "v2"` in a Python repository too, unless it is given
`--config v5` (the install guide and the public site say so), `--config v4` or `--config v3`. This also
holds back the embedding instruction from TypeScript repositories: three of the four datasets
behind `v4`'s cut are hono, but TypeScript stays on `v2`, which has no instruction, so the
20–29% fewer pairs measured on hono reach it only once this check passes or a config of
`v2` plus the instruction is cut (PR 62 review).

## Prove copies by normalised hash before the judge

- **Added:** 2026-11-26
- **Trigger to act:** none left for this part: ADR-0017 was accepted and `src/toki/configs/v2.toml`
  made the default of the one-command check on 2026-12-04. Kept for the `###` parts below, each with
  its own trigger.

**Built, off by default (2026-12-03).** The first trigger (a next judge prompt attempt for
"Verbatim copies judged `intentional`", or a way to match code F4 leaves unindexed) was met
on 2026-12-03. The hash-proof effort measured before building, with each question, rule and
script hash committed before its run, and both runs passed:

- [Yield and cost](../experiments/logs/2026-12-03-fragment-hash-proof-yield.md): runs of 4
  statements at a floor of 30 named nodes reach 12 of the 14 worth copies F4 drops, at 0.242,
  0.063 and 0.089 hash pairs a patch on typeorm, mikro-orm and ionic-framework; whole-unit
  hashes reach at most 9 and fail.
- [The judge told the proof](../experiments/logs/2026-12-03-judge-prompt-hash-proof.md):
  `p1`'s system text with a proof line in the request, and `not_similar` ruled out for a
  verbatim copy, made 30 of 58 worth proven pairs actionable against `p1`'s 17 (95% interval
  of the difference 0.104 to 0.333), with 1 more of 39 not worth. With `not_similar` allowed
  for every pair (this entry's earlier proposal) the gain was inconclusive.

[ADR-0017](./decisions/0017-prove-copies-by-normalised-hash.md) (Accepted) records the
design, and the spec states it (F2, F4, F10, stages 2 to 8, the delivery rule, the finding
object, "Proven copy"): runs within units, a cap of one pair a bucket and 3 made for each diff function,
the proof told to the judge as `p4`, off until `src/toki/configs/v2.toml`. It is built (the
[hash-proof record](./records/2026/2026-12-03-hash-proof.md)): `src/toki/configs/v2.toml` turns it
on, and since 2026-12-04 it is the default config (ADR-0017 accepted). What the
build and the measurements leave open is in the `###` parts below.

The idea came from Deslop, which treats equal normalised hashes as proof of copying and hashes
every run of 2 to 8 sibling statements at every start
([the Deslop notes](./backlog/deslop-ideas.md)).

The trial's one known miss, [issue #25](https://github.com/redazzo/toki/issues/25), is a
one-line updater repeated across functions under the F4 floor in one file. A within-file form
of this idea, comparing the fingerprints of the changed file's statements, is one of its
options ([the entry](#a-statement-repeated-across-small-functions-goes-unseen)).

**Worth.** The best of the Deslop ideas: it aims at both High entries and at judge cost
(sequential judge calls are most of a check's time), it is deterministic, and it is pure
hashing in `model/` and `stages/`, within the boundaries. Limits: it proves copying, not that
a finding is wanted (the fragment run's judge called planted lines stray), and it covers only
verbatim and consistently renamed copies; edited copies still need the cosine path.

### Whole-unit hashes

- **Added:** 2026-12-03
- **Trigger to act:** hash proof by runs is built and phase-1 logs show proven copies whose
  runs miss them while their whole functions are equal (a function of 1 to 3 statements, or
  whose equal statements never line up in 4), or issue #25's within-file form is taken up.

ADR-0017 hashes runs, not whole units. The unit arm of the
[yield run](../experiments/logs/2026-12-03-fragment-hash-proof-yield.md) reached 9 of the 14
worth copies at 20 named nodes (7 at 30), one under the bar, and 52 of the 162 duplications
against the run arm's 112 at 30, at 0.132, 0.090 and 0.098 pairs a patch. A unit hash takes
in the signature, which `named_nodes` does not count (about a third of a function's tokens).

### Proven worth copies still set aside as `intentional`

- **Added:** 2026-12-03
- **Trigger to act:** a next judge prompt (after `p4`) is planned, or phase-1 logs under
  `src/toki/configs/v2.toml` show proven copies judged `intentional` that a reader would fix.

Under `p4`'s request (the judge test's `told_strict` arm), 28 of the 58 held-out proven pairs
labelled worth acting on are still not actionable
([the judge test](../experiments/logs/2026-12-03-judge-prompt-hash-proof.md)); half of the
worth copies stay `intentional` when told. Telling the proof mostly moved calls out of
`not_similar`, not out of `intentional`. The judge's reasons on the held-out part are unread;
a later prompt can start by reading them (blind to the arm), and must be measured on a fresh
held-out set, since this one has now steered `p4`.

### Narrower ranges for proven cosine pairs

- **Added:** 2026-12-04
- **Trigger to act:** phase-1 logs under `src/toki/configs/v2.toml` show a finding of a pair found by
  both cosine and hash whose ranges a reader finds too narrow, or the next change to stage 7's
  ranges.

When a cosine pair is also proven, the proof's runs replace the judge's ranges (ADR-0017,
decision 9): two near-identical long functions that share one equal run report only that
run's lines, not the whole match the judge would have given. PR #43's review raised it; the
ADR's rule stands until a finding shows it.

### Node counts are required by the store, not the model

- **Added:** 2026-12-03
- **Trigger to act:** a second producer of published units appears (another parser
  adapter, say), or the next change to `StatementNode`.

The store refuses to publish a statement without a node count (since schema 5), but
`StatementNode.nodes` stays `int | None` in `model/units.py`, because experiments and tests
build units without counts. A unit made outside the parser
fails at `publish_build`, not where it is built. Making the field `int` would move the
failure to construction, at the cost of editing those callers.

### The sweep's copy layer is not told its proof

- **Added:** 2026-12-03
- **Trigger to act:** `src/toki/configs/v2.toml` is adopted and a sweep is run under it, or a sweep
  audit finds copy groups judged `intentional` for their size.

`toki sweep` groups equal unit fingerprints over `sweep_copy_nodes` (`stages/group.py`)
and sends those pairs to the judge untold, under `p1`'s request. ADR-0017 left the sweep
unchanged (ADR-0015 waits for proof by normalised hash for a judge-free path). Telling the
copy layer's pairs their proof, as `p4` tells stage 7's, would reuse `proof_line`.
Before telling becomes the default, a told and an untold sweep of hono, compared with the
step 1 hand labels ([the rerun log](../experiments/logs/2026-11-30-sweep-step1-hono-rerun.md)),
would show whether telling confirms deliberate copies the untold judge sets aside: for a
verbatim proof, `intentional` is the told prompt's only way to set a copy aside.

### The sweep does not pair copied statement runs

- **Added:** 2026-12-06
- **Trigger to act:** a sweep audit finds copied statement runs inside units the sweep did not
  pair.

The sweep pairs whole units by fingerprint or cosine; it does not pair statement runs with
equal hashes the way stage 4's hash proof does. Runs copied inside larger, differing units are
diluted in the unit's vector and missed. Pairing them would bring a new kind of candidate into
the sweep's judge-call budget and add noise (67 of the 162 hash-equal duplications measured for
ADR-0017 were labelled not worth acting on), so it needs a decision of its own and a
measurement on a public repository.

### Left by the hash-proof build

- **Added:** 2026-11-29
- **Trigger to act:** the next change to `adapters/ts_parser.py`, or the floor runners
  (`experiments/floor_search.py`, `floor_judged.py`) are run again.

The hash-proof build (ADR-0017) made node counts required by the store (schema 5) and split
`prepare`'s normalise-and-fingerprint step from the F4 filter; its measurements cut runs
over sub-blocks, replaced `hash_match` v2 with `experiments/hash_proof.py`, committed their
pre-registration, and fixed `sweep_judge`'s `is_limit`. What it leaves:

- The parser's per-statement node count (`StatementNode.nodes`)
  walks the tree a second time and sorts every named node (`adapters/tree_sitter_common.py`
  `named_spans`, `UnitMaker.node_count`) on every production parse: hono's 289 files parse in 1.36 s
  against 1.23 s, about 10%, and the Python parser pays the same. Fold it into the token
  walk (`tree_sitter_common.tokens`), or push `reversed(children)` and drop the sort.
- Before reusing the floor runners (`experiments/floor_search.py`, `floor_judged.py`; left
  as their 2026-12-03 logs pin them, review of the small-functions effort):
  - `floor_judged.diff_items` repeats `floor_search.diff_side`'s per-function search and
    only checks they agree at run time; share one `search_function(h, f, blocks)`.
  - `floor_search.harness`/`open_target` restate `fragment_retrieval.open_harness`; give it
    a target and a hook for `make_base`.
  - The manifest skip list (`floor_search.CHANGEABLE`) duplicates
    `tests/test_fragment_cases.py`'s; move one `check_manifest` into `fragment_cases.py`,
    and from a v2 set on, record the builder and config apart from the frozen files' hashes.
  - Embed each target's chosen functions in one batch, not one call each (check that
    padding leaves the vectors unchanged); keep the units' code in `items.json` so
    `floor_judged --sheet` and its count run need no GPU collection.
  - Smaller: the plant `Case` built from raw in both runners (`fragment_retrieval` has it
    for cases with a control), the rate-and-Wilson block written three times, and the
    private `prompt_check._ask` now imported by two modules.
  - `floor_judged`'s resumable call loop (`UNFINISHED`, `is_limit`, `todo`, `run_calls`)
    copies `sweep_judge.py`'s (`Calls`, `run_layer`, `is_limit`), and `verdict` restates
    `prompt_check.majority`; call those instead (`experiments/hash_proof_judge.py` does).
  - Found in the PR #40 review: `floor_judged.draw` takes (c)'s pool from the items, so a
    newly admitted function with no pairs is never drawn; draw from floor4's `diff_side`
    `new` rows, as `held_out_patches` does for (b). `write_sheet` heads each pair with its
    item id (case, plant, control or diff side); head it with its number only and map back
    through `sheet.json`. `floor_judged`'s own `is_limit` treats any error text with
    "limit" in it as a usage limit, and the CLI adapter's errors quote the model's reply;
    `sweep_judge.is_limit` now matches only the CLI's own failures, so call it. The stops compare rounded figures with their bars
    (`floor_judged` `share`, `floor_search.stops`); compare raw counts and round for output.
  - For the next floor measurement: the diff-side bar was relative (new functions against
    longer ones, plus 1.0) while the index-side bar was absolute, although every pair a
    newly admitted function hands on is new cost.

## A glob that drops part of a package's source goes unreported

- **Added:** 2026-12-10
- **Trigger to act:** a glob of a shipped config is found dropping some of a repository's
  source while other files under its roots stay parseable, or the next change to
  `toki status`'s `source_roots` item.

Since v5 ([entry](../experiments/logs/2026-12-10-phase1-v5-globs.md)), `toki status` and `toki
check` name the globs when `exclude_globs` drops every file under the source roots that toki
parses (`commands._all_excluded`, `src/toki/commands.py`). A glob that drops only part of
them, as v4's `**/migrations/**/*.py` dropped `django/db/migrations/` while the rest of
`django/` stayed, is still silent: `_source_problem` returns at the first parseable file. The
`source_roots` item's `found` line could always give the parseable files under the roots each
glob drops, with a count each (`_excluding_globs` computes them), so a reader sees what is
left out. The decision would then read better from two sets, the files the parser reads under
the roots and those the globs keep, than from today's three passes (`_parseable` twice and
`_excluding_globs`), which run only when a problem is found (review of the v5 branch).

The trigger is met already, by a glob older than v5: on django at the tag G5 pins,
`**/test/**` drops `django/test/` (8 modules: `client.py`, `testcases.py`, `runner.py`, …),
which is framework source, and nothing says so, since the rest of `django/` stays parseable
(review of PR #75).

<a id="v3s-build-and-migrations-globs"></a>

## v5's build and migrations globs leave some layouts indexed

- **Added:** 2026-12-11
- **Trigger to act:** a Python repository is found with build output or numbered migrations
  that v5 indexes (one of the layouts below), or the next shipped config for Python.

v5 replaced v4's `**/build/**/*.py` and `**/migrations/**/*.py`, which dropped real source,
with narrower globs ([G5](../experiments/logs/2026-12-10-phase1-v5-globs.md);
`src/toki/configs/v5.toml`). Four of its five globs matched no file in G5's targets, so what
they cover rests on the layouts' documentation, and some layouts v4 dropped are indexed again
(review of PR #75): setuptools' `build/scripts-*/`, a PyInstaller `build/<name>/`, a CMake or
meson `build/` tree, where a repository commits one or leaves it un-ignored; numbered
migrations not directly in `migrations/` with a leading `0` (aerich's
`migrations/models/1_…_init.py`, `migrations/1_auto.py`, a Django app past `0999`). Alembic's
own default folder, `alembic/versions/`, was dropped by neither v4 nor v5. A copy of source in
a build tree pairs with the source. A later version could add `**/build/scripts-*/**/*.py`
(a subset of v4's glob) and `**/alembic/versions/**/*.py`, checked first on a repository that
has each layout on disk; v5 cannot change once used (N4).

## Add exclude globs on top of a shipped config

- **Added:** 2026-12-09
- **Trigger to act:** met on 2026-12-09 by three trials (below); next, a repository outside
  the trials whose `.toki/config.toml` takes a version of its own only to add a glob, or the
  next change to `OVERRIDABLE_KEYS`.

A repository's config that only `extends` a shipped config may not set `exclude_globs`
([configuration reference](./reference/configuration.md#the-repositorys-own-config)), and with
a version of its own the key replaces the shipped list rather than adding to it. So
excluding one more folder means a version of its own (its own index and verdict cache) and
`v4`'s 25 globs copied out by hand, which then no longer follow a later shipped change.
TanStack Query needed it for `examples/**`
([TanStack Query trial](./records/2026/2026-12-09-tanstack-query-trial/README.md)), and toki's own
code for `experiments/**`, 40 scripts `v4` indexes, including under this repository's own
`.toki/config.toml` ([toki trial](./records/2026/2026-12-09-toki-trial/README.md)), and hono
5.0.0 for `benchmarks/**`, `runtime-tests/**`, `perf-measures/**` and `build/**`
([hono trial](./records/2026/2026-12-09-hono-trial/README.md)). An
`extra_exclude_globs` key, or `exclude_globs` read as added to the shipped list, would need
its own config identity, since excluded files change the index.

## v4 keeps jscodeshift test fixtures

- **Added:** 2026-12-09
- **Trigger to act:** the next config version that changes `exclude_globs`, or a second
  repository whose sweep or checks are padded by fixture files.

jscodeshift, the usual runner for TypeScript codemods, keeps a transform's test cases as
`__testfixtures__/<name>.input.tsx` and `.output.tsx`: pairs of files that are copies by
design. No glob of `v1` to `v4` matches them (`**/fixtures/**` needs a directory named
`fixtures`). On TanStack Query, 22 of the sweep's 83 `intentional` groups were
query-codemods fixtures, about a fifth of its queue
([TanStack Query trial](./records/2026/2026-12-09-tanstack-query-trial/README.md)). Adding
`**/__testfixtures__/**` needs a new config version (N4); the one repository it was seen on
is a reason to add it, not a check that it drops nothing else.

`v5` (2026-12-10) changed `exclude_globs` without it: `v5` is for Python repositories, and a
TypeScript repository stays on `v2`, so the glob would reach none of the repositories that
keep such fixtures. It waits for a TypeScript config after `v2`.

## Shipped configs copy their predecessor whole

- **Added:** 2026-12-08
- **Trigger to act:** the next shipped config version (`v5`).

A shipped config cannot `extends` another (only a repository's `.toki/config.toml` can;
`adapters/files.py`), so `v4.toml` is a 153-line copy of `v3.toml` to change two keys, a
test pins the difference, and each version re-states the earlier one's citations. The list of
shipped versions is also written out in docs (`README.md`, `docs/guides/installing-toki.md`,
`docs/README.md`, `docs/reference/configuration.md`) and the configuration guide's example
names concrete versions, so each new version edits them all. Letting a shipped config extend
an earlier shipped one (safe under N4: a used version is never edited), and wording the docs
so they do not count versions, would end both; the first needs a decision on how a shipped
config's citations read when inherited (review of the v4 effort). The trigger was met on 2026-12-10: `v5.toml` is again a
copy, of `v4.toml`, to change two globs
([entry](../experiments/logs/2026-12-10-phase1-v5-globs.md)).

## A module map for Python

- **Added:** 2026-12-07
- **Trigger to act:** a config that a Python repository uses sets `module_map =
  "repository"`, or a Python repository's findings give scopes its maintainers say are wrong.

The module map reads workspace manifests for TypeScript only: `model/modules.py` knows
TypeScript's source suffixes, emitted files and `index.ts`, and `adapters/module_map.py`
reads `package.json` and `tsconfig.json`. On a Python repository it finds no manifest and
falls back to the F14 module (the folder below the source root), which is safe. A Python map
would read `pyproject.toml` packages and `__init__.py` files, and the re-exports
(`from .x import y`) that `PythonParser.exports` leaves out. `toki setup` also looks only for
the folders in `commands.SOURCE_FOLDERS`, so it proposes no source root for a flat layout
(`pkgname/` at the top); with none, every file counts and the module is the top folder.
redis-py is such a layout (`redis/`): `toki setup` wrote `source_roots = []` and `toki status`
then reported it as a problem, so a new user must know to fix it by hand ([redis-py trial](./records/2026/2026-12-09-redis-py-trial/README.md)). Proposing a
top-level folder that holds an `__init__.py` would close it.

## Source roots below the top directory

- **Added:** 2026-11-30
- **Trigger to act:** the product runs on a repository whose sources sit in nested `src`
  directories (phase 1 on the trial repository counts), or the fallback module map's modules
  look wrong on such a repository.

`Config.source_roots` (`["src"]` in `src/toki/configs/v1.toml`) is matched from the top of
the path: `module_of` (`model/units.py`) skips the longest leading root, which may have
several segments (`src/toki`, `packages/x/src`), but matches no root lower down. So one root
cannot name every `src` of a repository with `packages/x/src/…` or `app/src/…`: each must be
named in full, or the F14 fallback module map puts its files in the module of their top
directory (`experiments/common.under_roots` matches roots the same way). The trial
repository has no top-level `src`. The sweep's step 1 changed only `experiments/sweep.py`:
roots match at any depth, several roots, a `--root` option (D11 in its
[log](../experiments/logs/2026-11-30-sweep-step1-hono-rerun.md#question)). Doing the same in
the product changes which findings count as crossing a module (scope, delivery), so it needs
a config version and a check on hono, whose adapter packages it would also reach.

The trigger was met on 2026-12-09 ([TanStack Query trial](./records/2026/2026-12-09-tanstack-query-trial/README.md)).
TanStack Query keeps its code in `packages/<name>/src/`: `packages/*/src` cannot be written,
so its 28 roots were named one by one, and under the fallback map those roots put 228 files
of all 28 packages in one module, `""` (the files that sit directly in their `src`). `toki setup`'s
own proposal, `source_roots = ["packages"]`, gives the 28 packages as modules, which is
better. The workspace module map named them right; `toki status` says nothing of modules
under either.

On hono 5.0.0 ([hono trial](./records/2026/2026-12-09-hono-trial/README.md)), whose `pnpm-workspace.yaml` lists `.` and `adapters/*`, `toki setup`
proposed `source_roots = ["src"]`, leaving the nine adapter packages (`adapters/<name>/src`)
out of the sweep's scope. With `["src", "adapters"]` the fallback map named each adapter a
module, and the derived map gave the same 19 modules but for their names (`@hono/<name>`);
the root package claims none of `src`.

### One rule for top-anchored roots

- **Added:** 2026-12-07
- **Trigger to act:** the next change to `module_of` or to `experiments/common.under_roots`.

`experiments/common.under_roots` repeats `module_of`'s match of a root of several segments
from the top of the path, never the file name. A small pure helper in `model/` that both call
would make it one rule. It was left as two because the Python threshold check's
pre-registration froze the files `under_roots` picked
([entry](../experiments/logs/2026-12-07-phase1-python-thresholds.md)).

## Match line numbers in a file the branch also changed

- **Added:** 2026-12-07
- **Trigger to act:** the next change to `src/toki/instructions.md`, or a finding whose
  match lines point at the wrong code.

`src/toki/instructions.md` says a finding's match line numbers refer to the base commit. For
a match in a file the branch also changed, they appeared to follow the snapshot instead (seen
on finding `f-2611477d665f2681`, 2026-12-07). Not checked in toki's code: read how stage 8
writes a match's lines, then correct the instruction or the code.

A pair of two new units is another case (search scores diff units against each other;
[pipeline reference](./reference/diff-check-pipeline.md)): on TanStack Query,
`toki check --commits 1f8d134ea^..1f8d134ea` matched preact-query's new
`createSnapshotFactory.if@1` with react-query's, lines 91-107 of a function the base commit
does not have ([TanStack Query trial](./records/2026/2026-12-09-tanstack-query-trial/README.md)).

## F4 drops short re-implementations

- **Added:** 2026-11-22
- **Trigger to act:** short proven copies are judged differently, through
  ["Prove copies by normalised hash before the judge"](#prove-copies-by-normalised-hash-before-the-judge)
  (its step 4) or a judge prompt that stops calling a short copy too small to share. Then
  floor 4 is worth measuring again under that judge. (`p4`, built 2026-12-03 under ADR-0017,
  is such a judge for proven copies; it is used once `src/toki/configs/v2.toml` is adopted.)

Spec F4 drops functions under `min_statements` 5 on both sides, so a copy in a shorter
function is neither indexed nor checked. No experiment chose 5: S18b kept it in
`src/toki/configs/v1.toml` unmeasured (D43). Every E4 retrieval miss (reimpl-v1 `r039`; reimpl-v2
`r004`, `r039`, `r065`) was such a drop, in every arm. On `fragments-real-v1` (real copied
fragments from typeorm, mikro-orm and ionic-framework) 34 of the 50 copies search missed
were F4 drops (typeorm 13, ionic-framework 21;
[the fragment search](../experiments/logs/2026-12-02-fragment-real-search.md#metrics)).

A floor of 4 was measured on 2026-12-03 and not adopted; `min_statements` stays 5:

- **Search** ([the floor search](../experiments/logs/2026-12-03-phase1-floor-search.md#metrics)):
  floor 4 recovers 29 of the 34 drops, all 14 labelled worth acting on among them, and loses
  no case. On hono it loses no hit and finds reimpl-v2 `r004`; `r039` and `r065` are under 4
  statements, so still dropped. Its added pairs per control patch went over the bar on
  ionic-framework (1.472 against 1.0), which the user overrode to reach the judged run.
- **Judged under `p1`** ([the judged run](../experiments/logs/2026-12-03-phase1-floor-judged.md#metrics)):
  only 2 of those 14 worth copies get an actionable verdict; the other 12 are `intentional`
  on every call, the code too small to share. Harm is low: 1 of 70 held-out patches and 0 of
  21 newly admitted functions had an added pair judged actionable and labelled not worth.

The floor and `p1`'s "real and substantial" rule are two gates on one idea, that small code
is noise, so lowering the floor alone hands on copies the judge then sets aside. Neither run
measures floors below 4 or a node floor: the set holds no copy under 4 statements.

A real case on toki's own code ([toki trial](./records/2026/2026-12-09-toki-trial/README.md)): `48ad4a0` (2026-12-05) brought `_git_bytes` into
`adapters/review_home.py` (now `home.py`) as a 4-statement copy of `GitRepo._git` (7
statements), cosine 0.817. Under the floor it was not checked, and no run of 4 statements
could prove it; `toki check --commits` of that commit judged 12 other pairs. It was first
flagged when `c6eb9ae` grew both functions by hand, after a fix had already reached only one
of them (a git hook's `GIT_DIR` reached `GitRepo`; PR #72 closed the drift by running both
through `git_repo.run_git`).

On hono 5.0.0 ([hono trial](./records/2026/2026-12-09-hono-trial/README.md)) two of seven replayed commits judged nothing, one of them for the
floor: deno's WebSocket fix (`7e0555d1`) changed only functions under it. (The other,
lambda-edge's base64 fix, `6217f4b7`, had no pair over the cut.) A commit that was not
replayed, lambda-edge's one-day-late sync of aws-lambda's `isContentTypeBinary`
(`de310ac0`), is 2 statements, under the floor too. Adapter twins are often that small.

In the 2026-12-13 field re-run ([families
record](./records/2026/2026-12-13-families-as-facts.md)), a hono session fixing #5719
re-wrote compress's `selectEncoding` rule (`compress/index.ts` 31–36) nearly word for word
as 4 statements inside `serveStatic`, a rule whose two copies had already drifted
(`f0ed2465` gave compress case and wildcard handling, `d54720da` gave serve-static q-values
without them). toki checked 4 units and judged no pair; the session found the copy itself.

**Worth.** Once the judge's handling changes, floor 4 recovers most of these copies at low
harm; `experiments/floor_search.py` and `experiments/floor_judged.py` re-run the measurement.

### A node-count floor instead of a statement count

- **Added:** 2026-11-26
- **Trigger to act:** a set with copies under 4 statements exists
  (["Copies of fewer than 4 statements"](#copies-of-fewer-than-4-statements)).

Deslop floors by syntax-tree nodes (30 by default), which measures how much code a unit holds
rather than how many lines it spans: a dense 3-statement function passes, five trivial
assignments may not ([the Deslop notes](./backlog/deslop-ideas.md)).

Counted on `fragments-real-v1` on 2026-12-02, with no run: a node floor finds no more than
floor 4 at any N. At 20 and 30 nodes it indexes more functions than floor 4; at 40 and
50 it indexes fewer but recovers few drops and loses found cases. Functions indexed per repository (typeorm,
mikro-orm, ionic-framework): floor 5 1070, 1315, 1063; floor 4 1271, 1488, 1331; 20 nodes
1967, 2199, 1923 (+67–84% over floor 5); 30 nodes 1642, 1847, 1509; 40 nodes 1398, 1613,
1239; 50 nodes 1244, 1434, 1025. Of the 34 F4 drops it recovers 34, 25, 9 and 6 at 20, 30,
40 and 50 nodes (counted from which functions it admits; no search ran), and of the cases
found today it loses 0, 2, 8 and 13. What it might add,
dense functions under 4 statements, is what the set cannot show, as its harvest required 4
statements and 20 nodes.

[Issue #25](https://github.com/redazzo/toki/issues/25) is a real case: copies of one
statement in functions of 1 to 4 statements
([the entry](#a-statement-repeated-across-small-functions-goes-unseen)). Count its units'
nodes when this arm is built.

**Worth.** Moderate and cheap as one more arm in the floor runners, but only on a set with
shorter copies.

## A statement repeated across small functions goes unseen

- **Added:** 2026-11-29
- **Trigger to act:** a second miss of this shape in the trial or phase 1, or the spec's F4 is
  next revised.

[Issue #25](https://github.com/redazzo/toki/issues/25): a one-line state updater repeated
in several functions of one file went unseen; review agents found it. The existing copies sit
in functions under the F4 floor, so none was indexed. The new copies in a function under the
floor were not checked, and those in a function above it had nothing indexed to match. Spec
F4 filters such functions on both sides, so this is in-scope behaviour, and catching it is a
spec change (N1). Statement windows, since removed
([ADR-0016](./decisions/0016-no-statement-windows.md)), did not help: a function of five
statements or fewer had none. Options: (a) a within-file pass that compares the fingerprints of
normalised statements across each changed file (`model/fingerprint.py`), with no embedding, and
sends only repeats of some minimum size to the judge; it needs a spec change and likely an ADR;
(b) declare it out of scope and leave the case to review agents. Recommendation: (b) for now,
as it is one data point and (a) adds noise risk against N1; (a) once a second miss shows.
Option (a) is a within-file form of
["Prove copies by normalised hash before the judge"](#prove-copies-by-normalised-hash-before-the-judge),
and ["A node-count floor instead of a statement count"](#a-node-count-floor-instead-of-a-statement-count)
would change which of these units F4 keeps.

The 2026-11-29 recall probe planted this shape, four functions of three statements sharing one
update line, and stage 2 dropped all of them as F4 says
([record](./records/2026/2026-11-25-first-use-with-yotamake.md#what-the-trial-showed)). A
planted case confirms the cause but is not the second miss the trigger waits for.

Lowering the floor to 4 statements would not catch it either: its copies are one statement
in functions of 1 to 4 statements, and floor 4, measured on 2026-12-03 and not adopted
([the entry](#f4-drops-short-re-implementations)), admits only functions of 4 or more. The
route left is option (a), hash proof's within-file form.

### Copies of fewer than 4 statements

- **Added:** 2026-12-03
- **Trigger to act:** a second real miss of this shape (the entry's own trigger).

No set measures copies this short. `fragments-real-v1`'s harvest seeds every copy at 4
statements and 20 named nodes (`RUN` and `NODES` in `experiments/fragment_harvest.py`), so
floors below 4, a node floor and option (a) cannot be scored on it. A harvest at `RUN = 2`
or 3 on the same public targets would give a set to score them against, controls and blind
labels included as before.

## Copies nested in a closure

- **Added:** 2026-11-29 (updated 2026-12-09, once callbacks had sub-blocks)
- **Trigger to act:** phase 1 or a trial shows a copy nested in a callback that toki missed,
  or a config version after `v4` is planned.

An agent may copy a function's body into a local function or callback inside a new function.
Under the synthetic generator's first prompt, 71 of its 92 short-run answers copied at least
80% of the donor's tokens, and a hand-read sample of them did it this way or with a mid-run
edit (`experiments/logs/2026-11-29-fragment-inline-v1.md`). The parser held an anonymous
callback as one statement of the function around it, so no run or sub-block covered its own
statements.

Since 2026-12-09 the TypeScript parser emits an anonymous callback's statement body as a
sub-block (`callback@<n>`), and `Config.callback_blocks` keeps it in stage 2
([the pipeline reference](./reference/diff-check-pipeline.md#2-prepareunits-config---tupleunit-)). It is off in
every shipped config, so nothing toki reports has changed (its counts included; experiment
generators read units through `load_target_units`, which drops them too): turning it on embeds, searches and
judges every callback body of 3 or more statements, which no experiment has measured for
precision (N1) or for the cuts `v4` was tuned with. Python needs nothing: a nested `def` is a
unit, and a lambda holds no statements.

Left: a set of copies inside callbacks, and an arm with `callback_blocks` on against one
without, logged before any config turns it on. Worth measuring with it (from the PR #73
review):

- An arm that keeps callbacks' sub-blocks for hash proof only. The motivating copy, a
  function's body in a callback, pairs a function with a block, which only hash proof does
  (cosine search compares like levels), so such an arm may reach it without the block-to-block
  cosine pairs that risk precision.
- The parser builds every callback's sub-block even while the flag is off, and stage 2 drops
  it: the parse time and peak memory of an index build on a callback-heavy repository, with
  and without. If it shows, the parser could be told whether to emit them.
- A callback's code starts mid-line (`(x) => {` has no indentation of its own, unlike other
  sub-blocks), which may shift its embedding.
- Still not covered: a callback outside every function unit, such as a route handler
  `app.get('/x', async (c) => { … })` at module level or `export default () => { … }`, gives
  no unit at all. No set tests such copies yet. The real
copied-fragment set (`fragments-real-v1`, 2026-12-02) left them out by construction: its
harvest cut runs from functions' flat statements
([the harvest](../experiments/logs/2026-12-02-fragment-harvest.md#metrics)); a harvest over
callback sub-blocks could now find them.

### A run whose function is missing still pairs as its own function

- **Added:** 2026-12-10
- **Trigger to act:** before any config turns `callback_blocks` on (the entry's own trigger),
  or a change to which units `prepare` keeps.

ADR-0017, decision 1, says a run belongs to the function it sits in. When that function is
not at hand, `_hash_pairs` still falls back to the block itself, on both sides: a diff block
(`src/toki/stages/search.py:181`, `in_diff.get(function_of(u), u)`) and an indexed one
(`search.py:201`, `stored.get(fn, holders[uid])`). PR #73 found that this let two callbacks
of one function pair as two functions, and fixed it where it arose: `prepare` now keeps a
kept block's function, hash-only if need be. The fallback itself is still there. Any other
way a function goes missing reopens it, such as a store without the function or a future
filter that drops a function but not its blocks. Resolve the owner by the block's `parent` id
even when the function is absent, so that two blocks of one function never pair by hash, or
make a missing function an error. Left by the PR #73 review fixes (2026-12-10).

`v5` (2026-12-10) was cut for its globs alone and leaves `callback_blocks` off: turning it on
changes precision unmeasured, so it needs its own measurement first.

## v4's cut rests on retrieval for the case that sets it

- **Added:** 2026-12-08
- **Trigger to act:** the next judged run on `reimpl-v2` under `v4`, or phase 1's re-check
  of the cut.

`v4`'s `embedding_threshold` 0.70 was chosen to keep every cosine-route hit of four datasets
with a margin of at least 0.01; the lowest, reimpl-v2's `r046` at 0.714, sets it
([cut entry](../experiments/logs/2026-12-08-phase1-v4-cut.md)). The judged confirmation, a
30-case run of reimpl-v2, lost no hit at 0.70, but `r046` was not a judged hit there (its 3
pairs judged, none flagged), so the 0.014 margin was never read on a judged hit. The margin
is also only twice the build-to-build drift measured earlier (up to 0.007; "Two builds of
one commit and config give different scores"). The same holds beyond `r046`: the lowest judged
hit with no proof flag has its highest flag at 0.807 (`r088`), so no judged hit rested on a
pair between 0.65 and 0.80, and the replay at 0.70 had nothing to lose. "Replayed at 0.70
loses no hit" (in `v4.toml` and the configuration reference) is true, but it rests on
retrieval, not on a judged hit near the cut (PR 62 review). A judged run that holds `r046` or another hit below 0.80, or phase 1's
logs, would show whether 0.70 costs a hit.

A lead the other way, counted after the runs and so not evidence for a change: on six
replayed redis-py commits under `v4` ([redis-py trial](./records/2026/2026-12-09-redis-py-trial/README.md)), every result on the cosine route that the judge did
not call `not_similar` had a cosine of 0.751 or more (35 of 363 judged results were hits; 6
of the 35 had a hash proof, which skips the cut, one of them at 0.712; 563 calls made the
363 results, since the judged pairs of one hit merge into one finding). A cut of 0.75 would
have left 224 results in place of 363 and lost none of the hits; 0.80 would have lost 8 (7
`intentional`, 1 `extract_shared`).

TanStack Query points both ways ([TanStack Query trial](./records/2026/2026-12-09-tanstack-query-trial/README.md), counted after the runs too). On
seven replayed commits the lowest judged hit was 0.793, so 0.75 would have saved 6 of 48
judged results and lost none; 0.80 would have lost 5, all `intentional`. But the planted
renamed copy of `replaceEqualDeep` (47 lines, every name changed) scored 0.668, the first
judged hit below 0.70 seen: hash proof alone sent it to the judge, which called it
`reuse_existing`. A rename that also moved a statement would have had neither route.

On toki's own code both signals came from one repository ([toki trial](./records/2026/2026-12-09-toki-trial/README.md), counted after the runs). On
six replayed commits the lowest judged hit on the cosine route was 0.748, so 0.75 would have
saved 64 of 131 judged results and lost that one, an `intentional` pairing of the Python
parser's `_statements` with the TypeScript parser's `_FileParse.block` that the agent did not
count as a real copy. But the planted re-write of `model/sweep.py`'s `components`
(union-find redone as a depth-first search, every name changed) scored 0.659 and was never
judged: the first planted re-write missed in a trial. The planted renamed copy of
`hf_embedder.batches` scored 0.448 and reached the judge by hash proof alone.

On hono 5.0.0 ([hono trial](./records/2026/2026-12-09-hono-trial/README.md), counted after the runs), the lowest judged hit on the cosine route over
seven replayed commits was 0.783: 0.75 would have saved 35 of 97 judged results and lost
none, 0.80 would have lost one `intentional`. The planted re-write of `replaceGroupMarks`
scored 0.7004, 0.0004 over the cut; the renamed copy of `getPattern` scored 0.629 and
reached the judge by proof alone.

## The sweep's cut under the embedding instruction

- **Added:** 2026-12-08
- **Trigger to act:** met on 2026-12-09 (the first `toki sweep` under `v4`, below); next, a
  change to `sweep_near_cut` or `sweep_top_k`.

`sweep_near_cut` (0.85) and `sweep_top_k` (10) were chosen and read on plain vectors (the
sweep's step 1 and the grey-band readings of 29–30 Nov). `v4` puts an instruction in front of
every text, which moves every cosine, and carries both over, marked "carried over, not
checked under the instruction" in its file. Read the sweep's grey band again under `v4`
before trusting its near-copy groups.

The first sweeps under `v4` ran on redis-py on 2026-12-09 ([redis-py trial](./records/2026/2026-12-09-redis-py-trial/README.md)). Of the 67 near-copy groups
delivered, 7 were read by hand (not blind, not chosen at random): 6 real near-copies and one
pair of a function with a function nested in it (above, under the full-repo sweep). That
is not a reading of the grey band.

The second ran on TanStack Query the same day ([TanStack Query trial](./records/2026/2026-12-09-tanstack-query-trial/README.md)): of its 4 delivered near-copy
groups and 9 `intentional` ones read by hand, all were real near-copies, chosen, not sampled.
That is not a reading of the grey band either.

The third, on toki's own code ([toki trial](./records/2026/2026-12-09-toki-trial/README.md)), had 18 groups, all near-copies. Its one real drift, a
fix that reached `home._git_bytes` and not `GitRepo._git`, was grouped at a best cosine of
0.851, 0.001 over the near cut; the next lowest group judged a copy was 0.874 (the report
gives no cosine for the 9 groups judged not similar).

The fourth, on hono 5.0.0 ([hono trial](./records/2026/2026-12-09-hono-trial/README.md)), had 61 groups. Of its 27 near-copy groups judged a copy (4
delivered, 23 `intentional`), 11 were read by hand, chosen, not sampled: all real
near-copies. The lowest sat at 0.858.

Across the four ([comparison](./records/2026/2026-12-09-four-trial-comparison/README.md), counted after the runs): in each trial's full sweep the
lowest near-copy group judged a copy was 0.001 to 0.008 over the cut (redis-py 0.854,
TanStack Query 0.857, toki 0.851, hono 0.858), and 26 such groups lay between 0.85 and 0.87,
two of them delivered. The groups run right down to the cut, and the checks judged 26 hits
between 0.70 and 0.85 on the same embeddings: a lead that near-copies go on below 0.85, not
a reading of the grey band.

## A re-implementation set for Python

- **Added:** 2026-12-07
- **Trigger to act:** a threshold or the judge prompt is changed for Python, or a config
  carrying Python's settings is proposed as the default. Met on 2026-12-08 by `v4`, whose
  cut was moved to 0.70 with no Python re-implementation in its rule's datasets
  ([cut entry](../experiments/logs/2026-12-08-phase1-v4-cut.md)); left open.

The Python threshold check ran on planted copies only (`partial-toki-v1`, 100 cases, 30
judged; [entry](../experiments/logs/2026-12-07-phase1-python-thresholds.md)). Its cosine-route
hits all sat at 0.995 or above, so the cut was barely tested: re-written code, where the cut
matters, was not measured on Python. A set like `reimpl-v2` on a pinned Python target (toki,
or a cleared public repository) would measure recall on re-implementations, as E4 did on
TypeScript.

## Hash proof's node floor on Python

- **Added:** 2026-12-07
- **Trigger to act:** a Python repository other than toki itself is set up on `v3` or `v4`,
  or a proven Python pair is answered as wrong in toki's own checks (`toki history`).

`hash_min_nodes` 30 was set on TypeScript (the
[yield and cost entry](../experiments/logs/2026-12-03-fragment-hash-proof-yield.md)). On
toki's own Python code it leaves out 0.25 of the runs of 4 statements, against 0.44 of hono's
([entry](../experiments/logs/2026-12-07-phase1-python-thresholds.md)): Python's runs carry
more named nodes, so the same floor hashes more of its code, which makes more proven pairs and
more judge calls. On the planted set no flag was wrong, so nothing yet shows harm. A floor
search on Python, as the yield entry ran on TypeScript (floors 20, 30, 40 against worth copies
and control cost on real repositories), would set it; until then `v3` marks it "carried over
from TypeScript, not checked on Python". The entry's hash-route counts (59 hits) were taken
before Python's structure tokens (PR 57 review), which change which Python runs hash equal
but not node counts or vectors: re-count them with the floor search.

The trigger was met on 2026-12-09: redis-py was set up on `v4` for a trial ([redis-py trial](./records/2026/2026-12-09-redis-py-trial/README.md)). The trial
did not measure the floor. Of its six replayed checks' 35 findings, 6 carried a proof (2
judged actionable, 4 `intentional`; counted from the saved runs, which are kept outside the
repository), and none has an answer saying whether it was right.

## Two builds of one commit and config give different scores

- **Added:** 2026-11-29
- **Trigger to act:** a check's finding appears or goes between two builds of one base under
  one config version, an experiment compares built runs score by score against a margin
  under 0.01, or the phase 1 audit is about to compare report-only runs (settle it first:
  findings near 0.65 or 0.75 would come and go for no code reason).

Two builds of hono's pinned commit under `src/toki/configs/v1.toml` on one GPU in bf16 were not
bit-identical: about half the index vectors moved (cosine at least 0.9993), and best window
scores by up to 0.0067
([fragment rerun](../experiments/logs/2026-11-29-fragment-built-check-rerun.md#decision));
a cached index against a fresh one moved cosines by up to 0.0056
([judged check](../experiments/logs/2026-11-29-phase1-cached-judged-check.md)). No outcome or
finding moved, but a score within about 0.007 of a threshold can land on either side, and the
experiments' `NEAR` margin (5e-5) is far narrower. Whether the vector cache or GPU
nondeterminism moves the vectors is not separated. Either make build vectors deterministic
(fixed batches, deterministic kernels) or widen the margins that compare built runs.

## Point a finding at the abstraction that already exists

- **Added:** 2026-12-07 (updated 2026-12-12, after the trial repeat's read of `existing`)
- **Trigger to act:** a second finding whose decision turned on code neither unit shows (an
  existing helper that already does the shared job, or a callee whose default erases a
  difference), or the judge prompt is next revised.
- **Design:** [the abstractions design](./backlog/abstractions-design.md) (2026-12-12) covers
  this entry and [the family entry](#find-the-abstraction-a-family-of-copies-calls-for)
  together: one shared layer of facts about a pair's company, the other units that match
  its common part, then this entry's option (b) as its own use. So the design builds option
  (c) first, as the shared stage, and (b) after it, from the company; (b) searches on the
  match's vector only, since a run's tokens as a query is the fragment search ADR-0016
  removed. Option (a) stays a prompt arm of its own. The pair below is a negative for (b):
  its right decision was extract, not `using_build`. Option (b) is built, report-only and
  in the JSON only (the design's stage 2, 2026-12-12): a function pair's finding carries
  `existing`, the nearest indexed function near both sides that both may import. The hand
  read of real output it waited for came in the [trial
  repeat](../experiments/logs/2026-12-12-judge-prompt-p6-trial-repeat.md#metrics) (2026-12-12):
  of 119 non-null `existing`, 14 were helpers the new code could call, 58 third near-copies
  and 47 noise. 13 of the 14 were planted, and the other one the new unit already calls, so
  its unplanted positive is still to find. Before `toki check` prints it, two leads: leave
  out candidates the new unit already calls and those that call the new unit (the rule now
  drops only one both sides call); and `in_company` was true on 117 of 119, whatever the
  class, while importable `unknown` was wrong on a candidate in the same file and on two
  whose module other code already imports. Whether to print it is a session of its own.

On 2026-12-07 `toki check` found a proven copy, `f-b74ca9c0`: two experiment scripts
that find, build and load an index (see
["Experiments find, build and load an index by hand"](#experiments-find-build-and-load-an-index-by-hand)).
The judge proposed extracting a new helper, with one parameter for the difference it saw.
The decision needed two things the pair did not show. One was a callee's default
(`pipeline.build_key` without an identity uses the config's), which made the difference
smaller than it looked. The other was that `pipeline` already holds the same step for the
everyday commands (`using_build`, `_build_of`), and two more scripts are near relatives.
The judge sees only the two units, so it could see neither; the agent read them by hand.

Options, each to be measured against N1 (precision first) and N2 (the time budget):

- (a) **One hop of callees.** Give the judge the signatures and docstrings of the functions
  the pair's common run calls, so it can see when a default or a wrapper erases a
  difference. More text per pair; no extra judge calls.
- (b) **A third unit.** Search the index for a unit near the pair's common part (the matched
  run's tokens or vector). When one sits where both sides can import it, the finding names
  it, "both re-implement X", and the delivery rule can favour `reuse` over `extract`. One
  more search per finding, no judge call unless it finds one.
- (c) **The finding's other copies.** Report how many indexed units match the same run, as
  the sweep's groups do (ADR-0015), so "how many places do this" shows beside the pair.

Recommendation: (b) first. It answers the question the agent asked here ("is there already
a common abstraction?") from the index toki already has, and it adds nothing when there is
none. (a) changes what the judge reads, so it needs a prompt experiment. Both are spec
changes (what a finding carries).

**Worth.** It turns "extract a new helper" into "reuse the one that exists" where one
exists, which is the cheaper and safer change, and it is the evidence the coding session's
instruction asks for before a reuse. Limits: a third unit near a short run will often be
noise, so it needs a floor, and an abstraction that exists only as a pattern of calls (as
here, three `pipeline` calls in a row) is not a unit and stays unseen.

### Find an existing helper through calls and hashes, not nearness

- **Added:** 2026-12-12 (the trial repeat)
- **Trigger to act:** the next change to how `existing` is searched, or before it is printed.

A unit near both sides of a pair is most often a third near-copy (58 of 119 in the [trial
repeat](../experiments/logs/2026-12-12-judge-prompt-p6-trial-repeat.md)), since near-copies are what sit near both. The planted shape points elsewhere:
the match calls a helper H, and the new unit holds H's body inline. Two facts toki has find
that without a cut: the match's callees (`callees`) and statement-run hashes (ADR-0017): do
H's runs appear inside the new unit? A run needs four statements of 30 nodes or more (the
floor that left stage 3 *unseen*), so this finds only a helper long enough to have one; a
short helper needs the callees alone. Check it against
[ADR-0016](./decisions/0016-no-statement-windows.md) first: hashing a known callee's runs is
narrower than the fragment search it removed, but near it. A cheap filter meanwhile: keep a
candidate only if at least two other indexed units call it and it is smaller than the new
unit. A helper has callers; a near-copy usually has the new unit's own callers or none.

## Find the abstraction a family of copies calls for

- **Added:** 2026-12-12 (updated the same day, after the trial repeat)
- **Trigger to act:** the judge prompt is next revised, or a sweep's or a trial's reader
  finds another family of repeated code that one abstraction (a decorator, a base class, a
  generic) would replace.
- **Design:** [the abstractions design](./backlog/abstractions-design.md) (2026-12-12) covers
  this entry and [the entry above](#point-a-finding-at-the-abstraction-that-already-exists)
  together: (a) below is its shared first stage and (e) part of the shared layer; (b) and
  (c) are its stage 4, (d) its stage 5, and (f) starts in stage 1 (the company printed and
  explained) with the rest later. Its stage 3 scored (a), size and spread, on 2026-12-12:
  *unseen*, as three of the four families below have no company (no statement run shared
  between members), so stage 4 did not fire and the judge was not told the size
  ([its log](../experiments/logs/2026-12-12-abstractions-company-size.md)). Scoring (b) to
  (d), as the recommendation asks, waits for stage 4.
- **Revised (2026-12-12):** the design's Use B now finds families from mirrored paths and
  co-change and tells the calling agent, which decides on an abstraction; no judge names one
  ([ADR-0025](./decisions/0025-families-are-facts-for-the-caller.md), accepted 2026-12-13).
  So (d) is dropped, (e) becomes the first way to find a family beside mirrored paths, and
  (f) is the goal. Stage 4 was built, by [the design's build
  plan](./backlog/abstractions-design.md#build-plan-for-stages-4-and-5-2026-12-13), and
  measured on 2026-12-13: no arm passed its rule, and
  [ADR-0026](./decisions/0026-the-caller-finds-families-in-the-findings.md) removed the
  stage: the calling agent finds families in the findings, under the instruction's family
  rule. [The entry below](#families-computed-by-toki-if-agents-miss-the-ones-the-findings-show)
  says when to look again.

toki judges one pair at a time, so it cannot tell a three-line idiom written twice from a
pattern written seventy times. On 2026-12-12 the four
[2026-12-09 trials](./records/2026/2026-12-09-four-trial-comparison/README.md) were replayed
under a draft of the judge prompt `p6` (the text before PR #79's review), a [field
replay](../experiments/logs/2026-12-12-judge-prompt-p6-trial-replay.md) that was not pre-registered, so its figures are leads. Of the 138 copy verdicts
`p6` gave where `p5` gave none and that were read against the code, 78 were boilerplate. `p6` flags such a
copy at low confidence and leaves the decision to the agent. Most of the 78 are idioms that
no abstraction improves. But some belong to families that one abstraction would replace,
which the pair hides:

- **redis-py's observability recorder** (`4e683a67`): the same eight lines (resolve the
  collector, return when there is none, call it, swallow any error) appear 42 times in
  `redis/observability/recorder.py` and 32 times in `redis/asyncio/observability/recorder.py`.
  A decorator or a null-object collector would remove them.
- **TanStack Query's lit-query controllers** (`e5e5f4d8`): `controllers/BaseController.ts` is
  already an abstract base with template-method hooks. Yet each of seven subclasses repeats
  the same client-sync and subscription code. `useIsFetching.ts` and `useIsMutating.ts`
  differ in four lines (the filter type, the cache and the count method), which makes them
  one controller with two parameters. That code could move into the base.
- **redis-py's re-auth listeners** in `redis/event.py`: two listener classes repeat the
  same sync-or-async registration and the same "run every callback, raise the first error"
  loop. A base listener could hold them, with one hook naming the targets.
- **redis-py's `*scan_iter` methods** in `redis/commands/core.py`: four methods, each
  written once for sync and once for async, eight copies of one cursor loop. One generator
  per flavour would replace them.

Ideas, cheapest first:

- (a) **Show the family size toki already has.** A proven pair's `Proof.bucket` counts the
  other functions that share the hash, but neither the judge's request nor `toki check`'s
  output uses it. Print it ("1 of 41 functions with this shape") and tell the judge. For a
  cosine pair, count the neighbours over the cut. This is option (c) of
  [the entry above](#point-a-finding-at-the-abstraction-that-already-exists) for a family
  rather than a pair. No verdict changes.
- (b) **A family layer in the sweep.** Today's groups form above the near cut. A family of
  this kind often shares only a statement run, not the whole unit. A third layer could group
  units that share a normalised statement-run hash (`statement_runs`, `abstract_tokens` in
  `model/fingerprint.py`), ranked by size and spread across files, modules and classes,
  under a heading of its own. It asks a different question from "is this a copy". So it
  needs an ADR, like the sweep's report ([ADR-0015](./decisions/0015-report-only-sweep-for-copies-and-near-copies.md)),
  and it stays report-only (N1).
- (c) **Work out the abstraction from the code.** Line up a family's normalised tokens and
  compute the shared skeleton and its holes (anti-unification). This is pure code with no
  model call, so it fits `model/`. The kind of hole suggests the abstraction:
  - a callee or method name: a decorator, a higher-order function or a null object;
  - a type, a cache or a getter: a generic or a parameter;
  - methods of sibling classes that share a parent: pull the method up into the base;
  - a whole block at the same place in each member: a template method;
  - literals only: a table of data.
- (d) **Judge the family, not each pair.** Above some size, send the judge the family's
  centre, a few members and the skeleton from (c), and ask one question: is this one rule,
  and which abstraction fits, or does one already exist in part (as lit-query's base
  does)? One call per family instead of one per pair.
- (e) **Count the commits that changed members together**, through the `Repo` port. redis-py's
  `2669787b` added `_wait_for_running_refresh()` to four copies of one cluster retry step.
  Members edited together carry one rule. Members edited apart have drifted: the failure
  that the coding session's instruction asks the agent to find by hand with `git log -L`.
  In the [trial repeat](../experiments/logs/2026-12-12-judge-prompt-p6-trial-repeat.md#metrics)
  (2026-12-12), commits that changed both sides decided many of the reviewers' answers (hono's
  jwt and jwk fixes, redis-py's sync and async recorders); the judge, seeing no history,
  kept some of those pairs `intentional`.
- (f) **Tell the caller.** When a new unit joins a family, `toki check` says so, with the
  places, the holes and the commits that changed members together. The instruction text
  (`toki instructions`) then asks the agent to consider an abstraction for the family,
  while the pair rule stays as it is. A family-level answer in `toki answer` would change
  the answer schema, so it needs a decision of its own.

Recommendation: (a) first. It shows whether family size alone separates the recorder from an
idiom, and it costs nothing. The replay gives a starting set to score (b) to (d) on, in a
pre-registered experiment: as positives, the four families above; as negatives, toki's
per-grammar child loops in its two parsers (`tree_sitter_common.py` is already their shared
half), one-line flatten comprehensions and dev-only guards. (e) can go with any of them.

**Worth.** It turns the judge's weakest output, low-confidence boilerplate, into the case
where sharing pays most: a rule copied many times, where a missed edit is likeliest. Limits:
anti-unification over tokens finds shapes, not rules, so (c) needs (d) or (e) to tell a
real rule from an idiom. And a family the statement floor (F4) drops stays unseen, as in
[the entry on statements repeated across small functions](#a-statement-repeated-across-small-functions-goes-unseen).

## A pair's company cannot see most families of copies

- **Added:** 2026-12-12
- **Trigger to act:** stage 4 of the [abstractions design](./backlog/abstractions-design.md)
  is about to start, or a sweep's or a trial's reader finds another family whose members
  share no statement run.

Stage 3 of the abstractions design scored a pair's company, as `search` builds it from equal
statement-run hashes, on [the family entry](#find-the-abstraction-a-family-of-copies-calls-for)'s
four families, and three had none
([its log](../experiments/logs/2026-12-12-abstractions-company-size.md)). The recorder's
shared code is three statements a function, under a run's four (`RUN_LENGTH`), so it forms no
run at any floor (the shape of [the small-functions
entry](#a-statement-repeated-across-small-functions-goes-unseen)). The re-auth listeners and
the `scan_iter` loops form runs, but no other function shares them; why their repeated code
does not hash equal from one member to the next was not checked. A family layer, or telling
the judge a family's size, needs a signal not built on equal run hashes: the cosine hits a
`hits` company already holds (capped at `top_k - 1`), shorter runs counted for families
only, or the skeleton and holes of the family entry's (c). Check the cause on re-auth and
`scan_iter` first: it decides which of these could see them.

Stage 4 (2026-12-13, [its log](../experiments/logs/2026-12-13-abstractions-families.md))
tested path and history on the same four: mirrored paths find the recorder through its
async twin (1 of its 50 other copies); co-change at 1 shared commit finds the recorder, the
re-auth listeners and the `scan_iter` loops, at 2 (B6's value) none; nothing finds
lit-query's controllers. The cause on re-auth and `scan_iter` is still unchecked.

## Families computed by toki, if agents miss the ones the findings show

- **Added:** 2026-12-13
- **Trigger to act:** a trial's or a user's reading shows a session missing a family of
  copies that it could not have seen from `toki check`'s findings, more than once.

[ADR-0026](./decisions/0026-the-caller-finds-families-in-the-findings.md) leaves families
to the calling agent, which reads them from the findings, and removed the families stage
that ADR-0025 had built. That stage failed its measurement (stage 4 of the [abstractions
design](./backlog/abstractions-design.md#stage-4--run-families-as-facts),
[log](../experiments/logs/2026-12-13-abstractions-families.md)): mirrored paths were precise
where names matched but need roots written per repository; co-change proposed neighbours in
one file and callers with their callees. The [families
record](./records/2026/2026-12-13-families-as-facts.md) and the log keep what was learnt,
with the ways the log names to try (link only members that changed together *and* look
alike; mirror twins matched by content, not symbol). Any return to it is a new ADR, measured
on the same frozen sets before anything is shown.

## Trial the family rule on a family, and record family proposals

- **Added:** 2026-12-13
- **Trigger to act:** the next field trial, or a session that proposes an abstraction for a
  family.

The family rule ([ADR-0026](./decisions/0026-the-caller-finds-families-in-the-findings.md))
shipped without a trial of its own case: the three trials in the [families
record](./records/2026/2026-12-13-families-as-facts.md#the-trials-under-the-family-rule) each
gave one two-member finding or none. Re-running the redis-py #4739 session (13 findings, 7
families by the removed stage) under the new text would test it on a family of three or
more. And `toki answer` records one finding with `reuse|extract|keep`, so a family proposal
lives only in a session's report: `toki history` cannot count proposals, or the user's yes or
no to them, and the trigger of the entry above depends on someone reading reports. A way to
record a proposal (its members' finding ids, the decision, the user's answer) would make it
countable.

The [family rule trial](../experiments/logs/2026-12-13-abstractions-family-rule-trial.md)
(2026-12-13) ran one family, redis-py's five pubsub resubscription blocks, under a trial text
that allows extraction where one shared function is simpler, not under `main`'s: the session
proposed the maintainers' helper with all five members. Across its six cases the caller
matched the maintainers in four, deciding by drift. It had no arm under `main`'s text, so it
does not show what the trial text changes. Left: the same six cases (E1–E3 planted, as there)
under `main`'s text and the trial text, paired, before any change to the pair or family rule;
its run folder holds the trial text, the configs and the planted findings.

## Review of the remove-judge branch's duplicate check

- **Added:** 2026-12-14
- **Trigger to act:** each item's own, in
  [the review's file](./backlog/remove-judge-check-review.md).

The user's review of the 49 findings of `feat/remove-judge`'s check, one run only. Its items:
let the caller propose extracting a smaller part of a pair.

## Real consolidations toki misses

- **Added:** 2026-12-13 (updated 2026-12-14, after the `p7` test)
- **Trigger to act:** the next judge prompt version, or a change to stage 8's range check or
  to which units search queries; or a second trial that meets one of these misses.

In the [family rule trial](../experiments/logs/2026-12-13-abstractions-family-rule-trial.md),
toki showed the copies in one of four cases its maintainers later consolidated. In each, the
review edited one copy, and toki tied a finding to the changed lines while the copy was the
code around them:

- **The judge read the fix's drift as a different job** (redis-py, E2): `parse_client_list`
  and `parse_client_info`, cosine 0.71, judged `not_similar` because one splits on the first
  `=`, which is the very line the fix added. Under `p6` the judge is not told which lines
  changed. `p7` marks them (in either unit) and reads a difference only on them as a change
  that reached one copy. Its test against `p6` ([the
  entry](../experiments/logs/2026-12-13-judge-prompt-p7.md), 2026-12-14) failed: both arms
  caught E2 and the other three known one-sided fixes in 3 of 3 runs, so `p6`'s miss in the
  trial was one call, but `p7` made 26 false lacks to `p6`'s 8 (a blind second read: 15 to
  8), so it stays in no config ([Marked lines make the judge name fixes that were never
  missed](#marked-lines-make-the-judge-name-fixes-that-were-never-missed)). What remains: how
  often `p6` reads a fix's drift as a difference of job, measured over repeats (see [Measure
  verdict noise before blaming the prompt](#measure-verdict-noise-before-blaming-the-prompt)),
  before another prompt is written for it.
- **A right verdict dropped after judging** (redis-py, E3): `Result.from_resp3` ~
  `Result.__init__` (0.771) was judged `extract_shared`, medium, with the maintainers' later
  helper as its proposal, and dropped as `outside_changed_lines`: its matched lines, the
  Document step, held none of the fix's changed lines. This is [An `intentional` pair whose
  ranges miss a one-sided fix is dropped](#an-intentional-pair-whose-ranges-miss-a-one-sided-fix-is-dropped)
  for any verdict, and it pulls against [A small edit flags duplication that was already
  there](#a-small-edit-flags-duplication-that-was-already-there): E3's copy predates the
  diff, and the maintainers still shared it once one bug hit both. Showing such a pair as the
  twin of the changed code, rather than dropping it, changes which findings are emitted (N1):
  a decision.
- **Copied sub-blocks of a touched function not searched** (hono, E1): the fix added a
  one-statement guard at the top of `jsxAttr`, so no sub-block of it held a changed line and
  none was a query; `jsxAttr.if@1` ~ `JSXNode.toStringToBuffer.if@3` scores 0.984, while the
  two whole functions score 0.611, under the cut. Searching every sub-block of a touched
  function brings the most new pairs (N1); a start is a near-verbatim cut (0.95) for
  untouched blocks, or hash proof on them.

And most consolidations found for the trial merged helpers of one or two statements, below the
floors ([F4 drops short re-implementations](#f4-drops-short-re-implementations)). Each case is
in the log with its commits, so a later arm can replay them.

## Marked lines make the judge name fixes that were never missed

- **Added:** 2026-12-14
- **Trigger to act:** the next prompt or request change that tells the judge which lines
  changed, or that asks it for a change one copy lacks; or a session that answers a finding's
  "X lacks Y" as wrong in phase 1.

`p7` marked each unit's changed lines and told the judge that a difference only on them is a
change that reached one copy ([the
entry](../experiments/logs/2026-12-13-judge-prompt-p7.md)). On mirrored copies it then named
as missing what is different on purpose: redis-py's transactions, which by design do not wait
for a running refresh (`docs/clustering.rst:139` at `2669787b7`), and its pipelines, which
always do; TanStack Query's `subscribed`, an option only the react and preact adapters have;
and changes the other side has elsewhere (its key lookup, retry loop or class docstring).
Nearly every such claim hedges its remedy ("check whether ..., and port it only if so") while
stating the lack as fact. `p6` makes the same kind of claim, less often (8 against `p7`'s 26
on the same pairs). The judge sees two units, and nothing in them tells "not ported yet" from
"not meant to be here"; the docs, the history or the rest of the other side can. Options, each
an experiment: ask for a lack only as a question with the evidence that would settle it; give
the judge the other side's file, not just the unit; or leave the claim to the calling session,
which reads the repository ([Ask the judge for facts, and derive the verdict in
code](#ask-the-judge-for-facts-and-derive-the-verdict-in-code)). The claims about code
outside the unit are [Scope "X lacks Y" claims to the code
shown](#scope-x-lacks-y-claims-to-the-code-shown).

## A run does not save its dropped pairs or what it marked

- **Added:** 2026-12-14
- **Trigger to act:** the next experiment that scores stage 8's drops or a prompt's marked
  lines, or the first measurement [An `intentional` pair whose ranges miss a one-sided fix is
  dropped](#an-intentional-pair-whose-ranges-miss-a-one-sided-fix-is-dropped) asks for.

A run's saved `findings.json` holds every judged pair stage 8 kept, but not the ones it
dropped, nor each unit's `change` and marked lines as the judge saw them. The [p7
test](../experiments/logs/2026-12-13-judge-prompt-p7.md)'s scripts got them back the hard
way: `driver/run_p7.py` copied each home's sqlite `events` and `verdicts` tables,
`driver/score.py` rebuilt each dropped pair's verdict-cache key and parsed its units out of
the `dropped_by_guardrail` event's text, and both re-ran stage 1 to recover what was marked
(in the run folder `experiments/logs/runs/2026-12-13-judge-prompt-p7/`). That ties a driver
to the store's schema and to a label's wording, and a dropped proven pair would be keyed
without its proof and come back with no verdict, silently. Option: save each dropped pair in
`findings.json` with its judgement and the rule that dropped it, and give `new_unit` and
`match_unit` their `change` and marked lines; a field or two in the saved run, no ADR.

## `toki status` does not say when a repository's instruction section is out of date

- **Added:** 2026-12-13
- **Trigger to act:** the next release that changes `src/toki/instructions.md`.

`toki status` checks only that a repository has the instruction section (`has_instructions`),
not that it matches the installed toki's text. A repository set up before ADR-0026 keeps
"Do not widen it to other copies" until `toki setup` is run again. Until status compares the
two, a release that changes the text says in its notes to re-run `toki setup`.

## The judge prompts p1 to p5 still describe `consolidate_cluster`

- **Added:** 2026-12-13
- **Trigger to act:** the next judge prompt version, if it is written from p1 to p5's text
  rather than `p6`'s.

`src/toki/adapters/claude_judge.py` (lines 73, 128 and 194: `p1`, `p2`, `p3`, and `p4` and
`p5`, built from `p1`) lists `consolidate_cluster` "only when the request allows it". No
request allows it (`JUDGE_VERDICTS`), so no verdict changes, but since ADR-0025 (decision 2, kept by ADR-0026)
the verdict is reserved for no judge, and the line describes a phase that will not come.
`p6` already leaves it out. The shipped prompts are frozen (a test pins their SHA-256, and
the verdict cache is keyed by prompt version), so the line goes only in a new version.

## A check that runs out of GPU memory asks for a bug report

- **Added:** 2026-12-13
- **Trigger to act:** the next change to the check's failure messages, or a user who reports
  this as a bug.

Three `toki check` runs at once on a 4 GB GPU (about 1.2 GB per embedder) each failed open
with `toki check: failed while …` and `model.reason_of`'s "a bug in toki stopped it
(OutOfMemoryError: …); please report it" (`src/toki/model/errors.py`). It is a resource
limit, not a bug: the message could name it (out of GPU memory) and its fix (run one check
at a time). Seen in the 2026-12-13 field re-run (the [families
record](./records/2026/2026-12-13-families-as-facts.md)); one at a time, every run passed.

## A base with no indexable function is not checked at all

- **Added:** 2026-11-29
- **Trigger to act:** phase 1 data shows sessions in new repositories (docs or config only at
  the merge base) that add code, or a near-duplicate found later in such a session.

When no unit at the base passes the F4 filter, `toki check` reports `not checked` (nothing
to index): no build can exist, so the check does not run, and stage 4's search of the
diff's units against each other is skipped too. Two near-duplicate functions added in the first
session of a repository go unseen. A fix would publish an empty build for such a base, so the
check still compares the diff with itself. Under hash proof (`src/toki/configs/v2.toml`)
a base whose only kept units are hash-only has nothing to index either (`build_index` raises
`NothingToIndexError` when no unit has a vector), so its proven copies go unseen the same way.

## CI skips the tests that load a real model, and every install carries CUDA

- **Added:** 2026-12-05
- **Trigger to act:** a bug in a real-model path reaches `main` that a test marked `models`
  would have caught; or CI's install time, or the size of an install on a machine with no
  GPU, becomes a cost someone names.

torch and transformers are core dependencies since the
[stand-alone work](./records/2026/2026-12-05-toki-stand-alone.md), so every install and
every CI run carries them: about 3 GB downloaded and 5.5 GB on disk on Linux, of which the
CUDA libraries in torch's default build are about 3 GB. Two choices were left to the user.

- **The five tests marked `models` in CI.** Each skips unless its model's pinned weights
  are already in the Hugging Face cache (`need_weights` in `tests/conftest.py`), so CI,
  which has no weights, skips them as it did before; a developer's machine with the weights
  runs them (about 14 s). Running them in CI means downloading or caching about 2 GB of
  weights (an estimate). A third way is an opt-in environment variable. One side effect of
  the gate: a developer with torch but no weights no longer has them downloaded by a test.
- **A CPU-only torch index.** Naming PyTorch's CPU index for Linux in `pyproject.toml` would
  cut the install by roughly the CUDA libraries' size, and CI would gain most. A machine
  with a GPU would then embed on the CPU unless the user installs the CUDA build, and a
  `uv tool install` from git may not honour an index set in the project, so try it before
  choosing. The [install guide](./guides/installing-toki.md) and the README's Setup give
  the sizes and change with either choice.

## The index does not record the settings that shaped it

- **Added:** 2026-11-25
- **Trigger to act:** an index-shaping setting (`min_statements`, `min_block_statements`,
  `exclude_globs`, `representation`) is to be edited under an unchanged config version.

`find_build` (`pipeline.py`) picks a build by commit and build key (config version, embedder
identity and index format number), so an index-shaping setting edited under the same version
passes. A digest of the index-shaping settings in
`IndexInfo`, compared at load, covers it. A wider form
records a digest of the whole `Config` per version on first use and refuses a mismatch, as
`experiments/runner.claim_data_dir` does for experiments; it would also replace the verdict
cache's judge-identity key (`Config.verdict_cache_version`) with a refusal.

### A partly lost index file is not noticed

- **Trigger to act:** as above.

`FaissIndex.load` needs each level's `ids.json` but loads a level whose `.faiss` file is
missing as empty, and `_load_index` no longer probes any level (the window probe went with
[ADR-0016](./decisions/0016-no-statement-windows.md)). A lost `function.faiss` would look like
a codebase with no near-duplicates. A `count(level)` on the `VectorIndex` port, compared with
`IndexInfo`'s unit counts at load, would catch it.

## `toki check`: small gaps left from the review's move into the package

- **Added:** 2026-12-05
- **Trigger to act:** each part has its own.

[ADR-0019](./decisions/0019-toki-review-is-a-command-in-the-package.md) moved the review
into the package with its behaviour unchanged; the command-line redesign made it `toki check`
in `src/toki/commands.py`
([ADR-0021](./decisions/0021-command-line-for-everyday-use.md)). Three things were seen and
left, each a small change in behaviour or in the checks, so each is the user's choice.

### Run folders are not written with `files.write_json`

- **Trigger to act:** the next change to how a run folder is written, or a run's files are
  found readable by another user of the machine.

`adapters/home.write_json` writes a run folder's JSON files with `dumps_json` from
`adapters/files.py` (the same bytes as before the move) but not with that module's
`write_json`, which writes to a temporary file and renames it, leaving the file readable by
its owner only (mode 0600). Using it would make the writes atomic and the files private,
which suits runs that quote private code; it changes the files' mode, so the move left it
out.

### The `forbidden` import contract does not cover `commands.py`

- **Trigger to act:** the next change to the import-linter contracts (the
  [entry on `experiments/`](#type-check-tests-and-put-experiments-under-the-import-contracts)
  shares it), or I/O is found in `commands.py`.

The contract that bars I/O and ML modules names `model/`, `ports/` and `stages/`. That
`src/toki/commands.py` keeps its I/O in `adapters/home.py` and `adapters/files.py`, and
reaches a model only through `pipeline` (ADR-0021, decision 10), is checked by review alone
([architecture reference](./reference/architecture.md)). Adding `toki.commands` to the
contract needs a look at what it imports today.

### The source-root warning tests roots at any depth

- **Trigger to act:** a repository whose files lie under a source root below the top
  directory gets no warning though its fallback modules are wrong, or the next change to the
  warning.

`toki check` warns when no file of the snapshot is under a `source_roots` directory at any
depth, or none there is a file toki parses (`commands._source_warnings`; `toki status` makes
the same test). The warning tests with `under_root` (a root at any depth, the sweep's rule) while its
text states what `module_of` does (a root at the top only), so a file under
`packages/api/src/` gets no warning though its fallback module is all of `packages`. One
predicate in `model/` beside `module_of`, used by both, would stop the two drifting.
[Source roots below the top directory](#source-roots-below-the-top-directory) is the wider
question of what a source root means to the diff check.

## The site check passes a build that strict mode would fail

- **Added:** 2026-12-09
- **Trigger to act:** the next change to the `site` line in `scripts/check`, or a broken
  link or page missing from the nav found on the published site.

`scripts/check` builds the site with `mkdocs build --quiet` (`scripts/check:95`) and its
comment says strict mode fails a broken build. With `--quiet` it does not: a page with a
link to a file that does not exist built with exit 0, and the same build without `--quiet`
stopped with "Aborted with 2 warnings in strict mode!" and exit 1 (tried in a copy of
`site/`, 2026-12-09). `scripts/docs/lint-docs.mjs` does not read `site/`, so nothing checks
a site page's relative links before a merge; `.github/workflows/pages.yml` builds without
`--quiet`, so the deploy fails instead. Drop `--quiet` from the check, or keep the output
short another way, and see a broken link fail it.

### The white paper and the experiments report join the site after the build

- **Added:** 2026-12-09
- **Trigger to act:** a third file published this way, or a dead link to one of the two.

`.github/workflows/pages.yml` copies each file into `_site` after `mkdocs build`, so
`site/how-it-works.md` links to them by absolute URL, which no build checks, and the
preview lacks them. Each file is named in three places kept by hand (the workflow's trigger
path, its `cp` step, and [the public site's paragraph](./README.md#public-site)). A
symlink under `site/` to each record's HTML would let MkDocs publish the file and check a
relative link to it; the trigger paths would stay. Suggested by the review of the branch
that added the experiments report, where a symlinked file built in a scratch copy; not
tried in this repository's build or on GitHub Pages.

## `scripts/check` skips `format` for Markdown-only changes

- **Added:** 2026-11-27
- **Trigger to act:** next change to `scripts/check`, or CI fails `format` on a branch whose
  local `scripts/check` passed.

ruff formats Python code blocks in Markdown, and CI runs `scripts/check --all`. In
changed-files mode `format` runs only when a `.py`, `pyproject.toml` or `uv.lock` file
changed (`scripts/check:77`), so a docs-only branch with a Python block passes locally and
fails in CI (PR #23). Fix: run `format` when a `.md` file changed too.

## A copy edited between two runs counts twice in the tally

- **Added:** 2026-12-04
- **Trigger to act:** `toki history` lists as not yet read a finding whose
  copy a later run showed again under another id, or the next change to `tally`.

`tally` (`src/toki/commands.py`) counts a finding once per `finding_id`, and the id changes
with either unit's code, so a copy edited between two runs counts twice towards the findings
shown, and its older id stays not yet read
([the guide](./guides/checking-a-diff.md#record-and-count-the-answers) says so). Keying by
session and both units' file and symbol would count it once; that changes what
[the definition of done](./definition-of-done.md#3-it-proves-useful-on-real-work) counts, so
it is the user's choice.

## Small gaps left by the command-line redesign

- **Added:** 2026-12-06
- **Trigger to act:** each part has its own.

The redesign ([record](./records/2026/2026-12-06-cli-redesign/README.md)) left these, each a small
change in behaviour, so each is the user's choice.

### `toki check --commits` reads the config from the working tree

- **Trigger to act:** a repository changes `.toki/config.toml` between two commits and checks
  them with `--commits`, or the next change to how `cli.py` finds the config.

Without `--config`, every command reads the repository's `.toki/config.toml` from the
working tree (`cli._config_of`), so `toki check --commits A..B` runs under the config on
disk, not the one in commit B. Reading it from commit B would match what is checked.

### `toki status` and `toki setup` give their items as prose in `--json`

- **Trigger to act:** a script or harness reads `toki status --json` or `toki setup --json`
  and needs to tell problems apart.

Each item's text is written in `commands.py`, so the JSON document carries sentences, not
codes a script can match. A short code per item kind beside the text would serve both.

### A wrong `-C` exits 1, not 2

- **Trigger to act:** a script needs to tell a mistyped repository path from a failed run.

`-C` naming no git repository is found when git runs, so `index`, `sweep`, `history` and
`status` exit 1 (failed), where a bad command line is 2
([ADR-0021](./decisions/0021-command-line-for-everyday-use.md), decision 7).

### Adapter messages name command-line options to experiment callers

- **Trigger to act:** an experiment's error tells its reader to pass an option the runner
  does not take.

The messages rewritten for people name `--wait`, `--home` and other `toki` options; the
adapters raise them, so `experiments/` callers, which take none of those options, read the
same advice.

## The printed instruction text carries no version

- **Added:** 2026-12-05
- **Trigger to act:** the text `src/toki/instructions.md` holds changes after a repository
  has appended it.

`toki setup` (or `toki instructions >> CLAUDE.md`) leaves a copy in the repository, and
nothing in it shows which toki printed it, so a copy that has fallen behind the tool looks
current: the command-line redesign left the trial repository's copy naming a command that
is gone. `toki setup` replaces the section when run again, but nothing says when to run it. A marker
line in the text (a revision bumped when the text changes, or the version that printed it)
would show it; a `toki instructions --check FILE` could compare. Raised at the review of
pull request #48. The trigger was met on 2026-12-10, when the text gained the drift question
([entry](#the-coding-agent-kept-a-real-copy-whose-two-sides-had-already-drifted)): a
repository set up before then holds the older text and nothing shows it.

### A stale toki section under another heading is left in place

- **Added:** 2026-12-12
- **Trigger to act:** `toki setup` or `toki status` next changes, or another repository is
  found with two toki sections.

`toki setup` replaces only a section headed `## Duplicate check (toki)`
(`INSTRUCTIONS_HEADING` in `adapters/files.py`). The trial repository also held an older
copy under `### Duplicate check (toki)`, which named `toki review`, so its sessions read two
conflicting instructions; setup left it, and `toki status` said nothing. Setup, or status,
could look for the heading at any level and report (or offer to remove) a second one.

## The instruction text is kept in step with `toki check` by hand

- **Added:** 2026-12-05
- **Trigger to act:** the next change to what `toki check` prints (`failed`, `not checked`,
  the `proof:` line), to its options, or to `toki answer`'s forms; or a session is seen
  misreading the instruction.

`src/toki/instructions.md`, which `toki instructions` prints and `toki setup` adds, names
those words, options and forms ([pipeline reference](./reference/diff-check-pipeline.md),
the `toki instructions` paragraph). Nothing ties the text to the code but a test that bars a
few words; a test that reads the words from `cli.py` and `commands.py` and looks for each in
the text would. The text was rewritten in the command-line redesign without being tried on a
session (the
[first entry](#run-the-installed-toki-check-end-to-end-in-the-trial-repository)
has its first use).

## No rule says when the version changes

- **Added:** 2026-12-05
- **Trigger to act:** the first change in behaviour merged after `v0.1.0` is tagged, or
  someone needs to tell two installs of toki apart.

The package version is bumped by hand at each tagged release, and `toki --version` prints
it. CLAUDE.md's **Branching and releases** still has no line on when to bump it, so changes
merged after a release ship under its number until someone decides otherwise; the guides
say that between releases the commit is the version, and an installed tool does not record
its commit. The choice is the user's: bump on every merge that changes behaviour, bump only
at a tagged release, or derive the version from git. Whichever it is goes in CLAUDE.md and
in [Upgrading toki](./guides/upgrading-toki.md).

## A port wrapper in a stage module

- **Added:** 2026-11-25
- **Trigger to act:** a second wrapper over a port is written, or `VectorCache` next changes.

`VectorCache` implements the `Embedder` port over another but lives in `stages/embed.py`; it
imports only `model/` and `ports/`. Either list the pattern in CLAUDE.md (**Patterns**) or move
it to `adapters/`, which the Architecture's rule for port implementations fits.

## The callback-kind rule is applied in several places

- **Added:** 2026-12-10
- **Trigger to act:** a fourth place reads the parser's units and must drop what
  `Config.keeps_kind` rejects, a second kind becomes optional, or the parser is told what to
  emit (the closure entry's parse-cost item).

The parser always emits callbacks' sub-blocks, and each reader of its output drops them by
hand: `pipeline.parse_at` (`src/toki/pipeline.py:398`), `map_units` through its `keep`
predicate (`src/toki/stages/map_units.py:21`, which takes a predicate where other stages
take the `Config`, as **Patterns** asks), and the fragment generators through
`experiments/common.py:91` (`kinds_kept`). The PR #73 review found two places that had
forgotten (the counts and the generators). Two smaller points go with this. A unit's kind is
read back from its symbol (`block_kind`, `src/toki/model/units.py:304`), so a new producer
of block-level units with other symbols could be misread without an error; a `kind` field
on `Unit` set by the parser would make it exact, but changes the stored format. And a
`Parser` wrapper that drops what the config rejects, applied once in `pipeline.py` and once
in the experiments, would replace the separate filters. Left by the PR #73 review fixes
(2026-12-10), as small next to that change.

## Which models take an instruction is known in two places

- **Added:** 2026-12-08
- **Trigger to act:** a second model gets an instruction format, or the embedder readiness
  check next changes.

`Config.__post_init__` refuses `embedding_instruction` with `voyage-code-3`
(`src/toki/model/config.py:180`), while `hf_embedder.instruction_prefix`
(`src/toki/adapters/hf_embedder.py:133`) refuses it for the Hugging Face models with no
`instruction_format` (UniXcoder, gte-modernbert). And `pipeline._embedder_adapter`'s
readiness calls `instruction_prefix` only for that check (`src/toki/pipeline.py:971`). One
place that says which models take an instruction would keep the two in step. Left by the
change that built the instruction (review, 2026-12-08), since its plan put the Voyage refusal
in `Config` beside the alignment one.

## Embedding dtype and device in `Config`

- **Added:** 2026-11-22
- **Trigger to act:** phase 1 runs the check on more than one kind of machine (GPU and
  CPU). S18b looked at it when writing `src/toki/configs/v1.toml` and deferred it (D43): v1's comment
  names the caveat.

`adapters/hf_embedder.py` runs Qwen3-Embedding-0.6B (E4's choice) in bf16 on CUDA and fp32
on CPU, under one config version, so one `version` can give two sets of vectors (N4). The
vector cache and the index builds keep the two apart, since their keys hold the embedder's
identity, which names the dtype and device
([ADR-0022](./decisions/0022-index-builds-on-demand-under-a-lock.md), decisions 1 and 4): a
check on a CPU builds its own index rather than use one made on a GPU. But the findings
of one config version can still differ between the two machines. A dtype (or device) field
in `Config` would make that part of the version's values. It changes every config digest, so
old experiment data directories are refused or rebuilt.

## Experiment data directories keyed by every config field

- **Added:** 2026-11-24
- **Trigger to act:** a judge-only experiment (backend, model, prompt, effort) that has to
  re-index and re-embed the target although nothing upstream changed.

`experiments.runner.data_dir` hashes the whole config, so a change to a judge field gives a
new directory, with a new index and transform. The vector cache is inside the directory, so
the new one embeds everything again too. Keying the index and transform on the fields of
stages 1–6, and the verdict cache on the judge's, would let such arms share an index.
Adding a `Config` field has the same effect on every existing directory: the four `sweep_*`
fields (2026-11-30) changed every digest, so the next run of any experiment builds a new
directory and loses the old one's vectors and verdicts. Removing `windows_enabled` and
`window_threshold` (ADR-0016, 2026-12-03) did the same, and so did `embedding_instruction`
(2026-12-08).

## Experiments prune index builds without the repository lock

- **Added:** 2026-12-06
- **Trigger to act:** an experiment and a toki command use one data directory, or the next
  change to `pipeline.build_index`'s signature.

`pipeline.build_index` prunes old builds by default (`prune=True`). The commands prune only
under the data directory's lock and only when no other run holds it
([ADR-0022](./decisions/0022-index-builds-on-demand-under-a-lock.md), decision 8), but the
experiment runners call `build_index` with no lock, so they prune whatever else is using
the directory. Each experiment has a data directory of its own, so nothing is harmed today.
Making `prune=False` the default, or having `build_index` take the lock, would follow the
decision's letter.

## A helper for an experiment entry's bookkeeping

- **Added:** 2026-12-10
- **Trigger to act:** the next logged experiment, or a second entry found named against the
  rule, missing its index row, or with a hashed file changed after its run.

What makes two experiment runs comparable is the entry's bookkeeping, not shared run code:
the name (`YYYY-MM-DD-<experiment>-<slug>.md`, [the rule](../experiments/README.md#log)), a row in
`experiments/logs/README.md`, the pinned targets in the Dataset snapshot, and the SHA-256 of
every script and config the run reads, all written by hand. On the v5 glob check
(2026-12-10, `2026-12-10-phase1-v5-globs.md`,
[pull request #75](https://github.com/redazzo/toki/pull/75)) the entry first lacked its
`phase1-` prefix and its index row, which only the design review caught, and the rename
changed two hashed files, whose new hashes the entry then had to record. A small script in
`experiments/` could write the Dataset snapshot and Config tables from the targets and files
named, check the entry's name and index row, and say before Metrics are written whether any
hashed file has changed since. It runs nothing and touches no experiment's code, so no
earlier entry's hashes move. The name and index-row checks are checks of form, so they may
belong in `scripts/check` instead, where they cannot be forgotten: an inventory block
(`<!-- inventory: experiments/logs/*.md -->`) around the table in `experiments/logs/README.md`
might let the docs linter do the index-row check already (not tried). The helper would then
keep only the tables and the changed-hash warning.

**Worth.** It makes the part that must be the same every time mechanical. A shared framework
for running experiments was weighed instead (2026-12-10) and not proposed: the scripts differ
too much, refactoring them moves every hash past entries pin, and the real copies between
them have entries of their own with their own triggers
(["Experiments find, build and load an index by hand"](#experiments-find-build-and-load-an-index-by-hand),
and "Left by the hash-proof build"). Limit: it checks form, not whether a rule was written
before its run.

## Experiments find, build and load an index by hand

- **Added:** 2026-12-07
- **Trigger to act:** a third experiment script needs to find or build a commit's index and
  load it, or `experiments/sweep.py` next changes for its own reasons.

`experiments/sweep.py` (`main`, lines 539–550) and `experiments/instruction_check.py`
(`private_reading`, lines 429–439) run the same sequence of `pipeline` calls: look up the
build of a commit under its key, build it if there is none, load it, read its units
(`toki check` finding `f-b74ca9c0`, 2026-12-07, a proven copy). The one apparent difference,
`build_key(config)` against `build_key(config, embedder.identity)`, is none: without an
identity `build_key` uses `embedder_identity(config)`. What differs is only whether the
caller hands in an embedder or the default one is made when a build is needed.
`experiments/cached_judged_check.py` (line 233) builds the same way, and
`experiments/sweep_judge.py` (line 400) looks a build up but refuses to make one.

Add `loaded_build(repo, data, config, commit, embedder=None)` to `experiments/common.py`,
returning the build's info and units, and call it from both. Not `pipeline.using_build`: it
prunes old builds, which the experiments' data directories do not expect (see
["Experiments prune index builds without the repository lock"](#experiments-prune-index-builds-without-the-repository-lock)).
`sweep.py` is hashed in the sweep's log entries, so `experiments/README.md` records its hash
change, as it did for `runner.py`.

**Worth.** One place for the experiments' find-or-build-and-load, and the parameter makes
the embedder seam explicit. The rule that decides reuse (`build_key`, `find_build`) is
already shared, so the copies cannot drift into a wrong reuse: this is tidiness, which is why
it waits for a trigger.

## Score a merged finding by its group's best cosine

- **Added:** 2026-11-22
- **Trigger to act:** a finding dropped by the `embedding_score` delivery condition whose merge
  group held a pair above `embedding_threshold`, or the phase-1 config review.

Stage 8 gives a merged finding the scores of its widest pair (`merge_emit._best`), usually
the function-level one, so a group whose block pair scored 0.92 can carry the function
pair's 0.70. The delivery rule reads that cosine against `embedding_threshold`, so such a
finding can fail `embedding_score` although a pair in its group passed. The E4 runner works
around the same thing for its ranking (`FlagAllJudge.take`, `rank_cosine`). Recording the
group's best cosine on the `Finding` (a new field, so a findings-schema change) would fix
both, and would let the runner drop its workaround; using it for delivery changes
production behaviour (N1), so it is a decision, not a refactor.

## A precision ground truth for the re-implementation sets

- **Added:** 2026-11-22
- **Trigger to act:** the next experiment whose decision turns on precision against the 80%
  target (the phase-1 thresholds, S18). E1 (S16) did not: every judged arm was above
  the target, so it was left unbuilt (D31). E2 (S17) was a trigger and left it unbuilt too:
  its precision split turned on one to three flags, but arm (b) also lost hits and
  localisation, so a precision gain of a flag or two at lower recall would not have counted
  as an improvement (a judgement; E2 log, "Decision"). S18b's threshold did not turn on precision either
  (no cut below 0.65 drops a wrong flag), so phase 1's human-audited sample (N1) is now the
  trigger. S18b's judge check found both models keep flagging sibling pairs a reader would
  call duplicates (`jwt`/`jwk`, `stream`/`streamSSE`).

The re-implementation sets name only the seed as the original, so a flag on a real
duplicate of the seed's sibling counts as wrong, and precision is a lower bound (S13b
baseline). With 30-case samples and that bound, E4's precision split between arms was within
noise. Hand-label the wrong flags of each judged run, or extend the cases' ground truth to
list other true duplicates, so experiments can read precision against the target.

Precision also counts flags, not duplicates: when units nest, one duplicate gives several
right flags (E4, `r019` on reimpl-v2: three right flags in each arm for one planted function,
against `createCssContext` and two functions inside it), so an arm can gain precision by
repeating itself. All 3 of UniXcoder's extra right flags on reimpl-v2 were repeats of this
kind. Count the ground truth by distinct duplicate; how much that moves the baseline's
figures is unmeasured.

## A test set of same behaviour in different words

- **Added:** 2026-12-07
- **Trigger to act:** the next change to the embedding (model, instruction or
  representation) after config v4. Deferred on 2026-12-08 from the change that feeds the
  embedding instruction to the embedder (the earlier trigger), which ships without this set:
  its cut rests on the existing sets, as its entry says.

No dataset tests a re-implementation that keeps the behaviour but not the vocabulary, in
TypeScript or Python: the reimpl sets were written by a model that kept hono's names
([E1](../experiments/logs/2026-11-22-e1-representation.md), "Why original wins"), and the
partial sets are planted copies. The
[embedding instruction experiment](../experiments/logs/2026-12-07-e4-embedding-instruction.md)
asked whether an instruction moves the cosine toward behaviour, and these sets could
answer only through how many pairs a cut leaves. Build a set whose re-implementations
rename, restructure and use other library calls, and read recall in the `<0.6` band on it.

## Re-base suppression entries across config versions, and rethink drift

- **Added:** 2026-11-21
- **Trigger to act:** the first new config version after suppression entries exist, or
  phase 1 setting `drift_threshold` from logged data.

Suppression entries keep the vectors of the config version that wrote them, so after a new
version they can no longer be compared and stay suppressed for good. A script would re-embed
both units of each entry under the new version. Separately, entries are keyed by
normalised-code fingerprints (F10), so any material change already changes the key: drift
only catches renames or literal changes under the `original` representation, and is always 0
under `normalised`. F10's drift rule may need rewording. See
[the pipeline reference](./reference/diff-check-pipeline.md), stage 5.

## Nothing writes the suppression list

- **Added:** 2026-11-26
- **Trigger to act:** an audit of phase 1 logs shows `intentional` pairs raised again, or phase 3
  (delivery) is planned.

F10 keeps pairs judged `intentional`, and pairs reverted or failing tests twice, from being raised
again. `suppress` (`src/toki/stages/suppress.py`) reads the list and `Store.add_suppression`
can write it, but nothing in `src/` calls it, so an `intentional` verdict is remembered only
by the verdict cache, until either unit's code changes. A writer must store a proven pair's
entry keyed on the two units' location ids and without vectors (ADR-0017 decision 10;
`Pair.key`, `Suppression.new_location`), so one entry does not cover the whole bucket.

## Structural features are computed but unused

- **Added:** 2026-11-26
- **Trigger to act:** an experiment needs a signal beside the cosine, or `embed.py` next changes.

Spec stage 3 embeds units "plus cheap structural features". `structure`
(`src/toki/stages/embed.py:206`) computes them, but nothing in `src/` calls it.
Use them after an experiment shows they help, or remove them and reword the spec. Its nesting
depth counts braces, so on Python it measures nothing: an experiment that uses it on Python
needs a depth taken from the syntax tree.

## The 2026-11-24 whitepaper's headline figures are another arm's

- **Added:** 2026-11-26
- **Trigger to act:** the paper is shared or cited.

The [record](./records/2026/2026-11-24-yotadiff-whitepaper.md) gives v1 29/30 and 28/30 hits and
precision 0.861 and 0.816. Those are E4's whitened Qwen3 arm. v1's, replayed at the 0.65 cut
(`experiments/logs/2026-11-23-phase1-thresholds-and-judge.md`), are 28/30 and 27/30, 0.875 and
0.833. Records are not revised: decide whether a dated note is allowed.

## Alignment re-test

- **Added:** 2026-11-24
- **Trigger to act:** alignment is re-tested (phase 2, or any re-run of E2); a part below
  whose own trigger fires first stands alone.

What to settle before or during a re-test of stage 6.

### Ask the judge for ranges when alignment is on

- **Added:** 2026-11-23
- **Trigger to act:** alignment is re-tested (phase 2, or any re-run of E2), or the next
  judge prompt version.

With `alignment_enabled`, stage 7 tells the judge ranges are not needed and stage 6 supplies
them, and stage 8 checks and merges on stage 6's ranges. In E2
(`experiments/logs/2026-11-23-e2-alignment-value.md`) both cost the alignment arm hits
before its score was used. The prompt change made the judge answer `extract_shared` less and
`intentional` more on right pairs (107 pairs actionable only when ranges were asked for, 6
only when not; no change on wrong pairs): 4 of the 9 lost cases. And in the F9 merge, where
every pair has stage 6's ranges whatever its verdict, an `intentional` pair was the widest of
its group, so the finding was logged rather than flagged: the other 5 (the range checks lost
none). To test the score on its own: ask the judge for ranges in both arms, keep the judge's
ranges for stage 8's range checks and merge, and carry stage 6's score and ranges beside
them. Or find why naming ranges changes the verdict and fix the prompt, and settle whether a
non-actionable pair should win a merge at all.

### Alignment under an embedding instruction

- **Added:** 2026-12-08
- **Trigger to act:** alignment is re-tested under a config that carries
  `embedding_instruction` (such as `v4`).

`Config` refuses `alignment_enabled` with an instruction, and
`HuggingFaceEmbedder.embed_nodes` raises when one is set: its spans are offsets into the bare
text, and the instruction's tokens sit in front of them. Building it means offsetting the
spans past the instruction's tokens, or embedding the nodes without it and checking that the
token vectors still compare.

### Re-check E3's τ before alignment is re-tested

- **Added:** 2026-11-23
- **Trigger to act:** alignment is re-tested (phase 2, or any re-run of E2), or a later
  re-run of E3.

D36 chose τ 0.7 over 0.6 on locality, calling precision flat within noise over τ 0.5-0.7
(`experiments/logs/2026-11-22-e3-alignment-calibration.md`). The PR #12 review found that
true of mean P@R90 only. A quick bootstrap over cases from E3's `rows.json` (not the repo's
tool) put τ 0.6 ahead on mean AUC (+0.014 [+0.008, +0.020]), P@R80 (+0.012 [+0.002,
+0.021]) and P@R95 (+0.033 [+0.012, +0.069]), mostly on the two re-implementation sets;
the mean P@R90 gap of +0.004 averages +0.015 and +0.017 there against −0.018 on
partial-v1. τ 0.7 is also the last grid step before right pairs stop aligning: 4.5% of
right pairs on each re-implementation set score 0 at τ 0.7 (0.2-0.4% at 0.6, 17-22% at
0.8), and past 10% the R90 threshold falls to 0. The grid has no point between. Before the
re-test: add τ 0.65 and 0.75, report the unaligned share of right pairs beside P@R90, give
`align_bootstrap` a `--metric` option (AUC, another recall level, per dataset), and
bootstrap the locality figures from the per-pair spans `--rows` now writes, and test the
log's reading that the 8-14% whole share comes from short wrong units against the
per-pair statement-line counts it writes beside them.

### Refuse alignment under a representation other than `original`

- **Added:** 2026-11-23
- **Trigger to act:** alignment is turned on in a production config (`src/toki/configs/v1.toml`), or
  in any config whose representation is not `original`, or `Config` validation is next
  changed.

Stage 6's node vectors are of the original code, so a transform fitted under `both` (twice
as wide) fails at run time with a `StageError`, and one fitted under `normalised` (same
width, other code) is applied silently. `Config.__post_init__` refuses alignment with Voyage
but not these. `experiments/align_grid.py`'s pre-check refuses them for E3 only. Add
`alignment_enabled and representation is not original -> ConfigError` to `Config`, then let
`align_grid.check_arms` rely on it. In the same change, refuse a `nan` or infinite
`gap_open` or `gap_extend` (`math.isfinite`): `gap_open < 0` is false for both, so
`align_grid --gap-open nan` passes the pre-check and fails only after the slow shortlist.

### Stage 6: cache by code, and the self-alignment score

- **Added:** 2026-11-24
- **Trigger to act:** alignment is turned on in a config, or any change to stage 6.

Stage 6 caches node vectors and self-scores by `Unit.id`
(`src/toki/stages/align.py:65-76`), which is stable only within one revision: a head unit
and a base unit with the same id and different code would share vectors. Key the cache by
`(unit.id, unit.code)` or the fingerprint; `experiments/align_grid.align_by_case` can then
go. Separately, `_self_score` runs a full Smith-Waterman per unit, where with normalised rows
the score is `len(x) * (1 - tau)` except for all-zero rows; an O(1) form must handle those.

## A token-shingle score beside the cosine

- **Added:** 2026-11-26
- **Trigger to act:** judge calls per check or localisation becomes the limit in phase 1, or
  alignment is re-tested.

Deslop compares token 5-grams of normalised code with MinHash (Jaccard)
([the Deslop notes](./backlog/deslop-ideas.md)). E1 found normalised code cost embedding
recall, but a Jaccard score is a different signal: high for edited copies, low for
re-implementations. Two uses: a high-Jaccard pair is an edited copy and needs less of the
judge, and shared shingles say which statements match, which alignment was meant to do
(E2 left it off). Test as an extra score logged beside the cosine before any rule reads it.

**Worth.** Uncertain. It adds a signal and a threshold to tune, and nothing yet shows the
cosine plus the judge falls short where it would help. Worth an experiment only once one of
the triggers fires.

## Per-function coverage

- **Added:** 2026-11-24
- **Trigger to act:** the delivery rule or the judge needs to know whether a unit is tested,
  or the spec's F13 is planned.

F13 (per-function test coverage as a signal) was out of scope for phase 0. Nothing reads
coverage data today; it would enter through a new port and an adapter for the coverage
format.

## High-confidence verdicts are rare

- **Added:** 2026-11-24
- **Trigger to act:** phase 3 planning, when the delivery rule starts to need `high`
  confidence.

In phase 0's judged runs few actionable verdicts carried `high` confidence. The delivery
rule needs it from phase 3, so as the prompt stands most findings would not be delivered.
Measure the share on phase 1's logs and decide whether the prompt or the rule changes.

## Review the `public_api` rule against real proposals

- **Added:** 2026-11-21
- **Trigger to act:** phase 3 entry, or the first audit of proposed refactors.

Stage 8 reads "public API change" as adding, removing or re-signing an exported symbol. A
`reuse_existing` that keeps the new function as a thin wrapper still counts as removing the
export. Stage 8 also keeps only the widest pair's ranges when it merges (F9); a second,
separate matching region in the same function is lost.

## Choose the module map setting from phase 1

- **Added:** 2026-11-27
- **Trigger to act:** phase 1 report-only runs on a target with a workspace monorepo or an
  override file, or a config version is cut for phase 1 delivery.

The module map is built ([record](./records/2026/2026-11-27-module-map/README.md); how it
works: [pipeline reference](./reference/diff-check-pipeline.md#modules-derived-from-workspace-manifests))
but `src/toki/configs/v1.toml` keeps `module_map = "fallback"`: no evidence has chosen it. Run phase 1
with `module_map = "repository"`, count the findings whose `scope` differs from the outcome
event's `scope_fallback`, and have someone who knows the repository read a sample of each
kind. Every `forbidden` finding in the sample should be one a maintainer agrees should not be
acted on as written. Before reading the numbers, count the modules with no surface
(`entries` `None`) or a `partial` one: those fall to today's file-export rule, and shrink
what the comparison can show. Two questions from the PR #24 review to settle at the same
time: the map is read at `head`, so a diff that edits the override or a manifest changes
its own delivery (intended, or flag it in the output?); and a strict module forbids reuse of
every `dir:` file, which `depends_on` cannot name (keep, or give `unknown`?). Turn it on in
a new config version, with an experiment log entry, when the differences are right.

First use on a real monorepo, outside phase 1 (2026-12-09,
[TanStack Query trial](./records/2026/2026-12-09-tanstack-query-trial/README.md)): from
`pnpm-workspace.yaml` the map read 205 modules (28 packages, examples and integrations) in
0.61 s. 26 of the 28 packages got entry files, through a `@tanstack/custom-condition` export
leaf naming `src/index.ts`; angular-query-persist-client has only `build/` leaves, outside its
tsconfig's `outDir`, so its surface is `unread`, and query-codemods declares no entry. Its
`scope` was not compared with the fallback's, so the count this entry asks for is still to
make.

## Public surface gaps: imported names and path aliases

- **Added:** 2026-11-27
- **Trigger to act:** phase 1 shows many modules with a `partial` surface or none, so the
  map falls back to today's `public_api` rule too often to be worth turning on.

`resolve_public` follows `export ... from` with relative specifiers, and an imported name
exported again (`import { a } from "./x"; export { a }`), which the parser gives as one. A
bare specifier, a tsconfig `paths` alias, a wildcard `exports` leaf and an exported
namespace make the surface `partial`, and a unit it did not find gets today's file-export rule; members of an
anonymous `export default class` are left out, and a package whose `outDir` is set only in
a root tsconfig it does not extend gets no surface. A missed name never reads as "not
public" (the PR #24 review showed that was unsafe for the new unit of a `reuse_existing`),
so the cost is `public_api: true` on some module-internal reuses
([known gaps](./reference/diff-check-pipeline.md#known-gaps-and-concerns)). Following
`paths` aliases and workspace package names would shrink it.

## Nx project tags as a module map source

- **Added:** 2026-11-27
- **Trigger to act:** a target repository declares its boundaries in Nx `project.json`
  `tags` with constraints in a JSON ESLint config, and its maintainers will not write the
  same rules in `.toki/modules.toml`.

Only the override makes a dependency `forbidden` today. Nx tags with JSON ESLint constraints
are a declaration that could be read without running JavaScript
([design 2.2](./records/2026/2026-11-27-module-map/design.md)). JavaScript configs
(`eslint.config.js`, `.dependency-cruiser.js`, `nx.json` plugins) stay out (ADR-0012).

## Keep untouched nested units searchable when their enclosing unit changes

- **Added:** 2026-11-21
- **Trigger to act:** E2 or S18 shows a missed duplicate of an inner function or block
  whose enclosing unit the same diff changed, or recall work in phase 1.

`map_units._gone_or_changed` (`src/toki/stages/map_units.py:52`) excludes every base
unit nested in a changed unit, so a head unit cannot match its own base copy. An untouched
nested unit has no head copy among the diff units, so other new code cannot match it for
that check (a recall cost, accepted under N1). The more general fix: keep those units in
the index and, in `search`, drop a stored hit only when it lies inside the query's own
base location (same file, base lines mapped from the hunks `map_units` already reads).

## The experiment harness after the Python check

- **Added:** 2026-12-07
- **Trigger to act:** `experiments/partial_clones.py` next changes, a new TypeScript partial
  set, a retrieval run's recall@1 or MRR read under hash proof, or `align_grid` or
  `prompt_check` run under hash proof.

Three faults in the experiment harness. The
[Python threshold check](../experiments/logs/2026-12-07-phase1-python-thresholds.md) found the
indent one and left it alone, because its pre-registration froze its scripts by hash; the
review of the [instruction experiment](../experiments/logs/2026-12-07-e4-embedding-instruction.md)
found the rank one and the readers' one. (The threshold check's other fault, the flag-all judge failing on a proven
pair with no cosine, was fixed for the instruction experiment.)

- **The retrieval rank ignores proof.** `runner.CaseResult.rank` sorts flags by
  `rank_cosine` alone, and a proven flag whose units are hash-only has no cosine, so it ranks
  last (`rank_cosine` 0): recall@1 and MRR undercount the pairs hash proof is surest of. The
  instruction experiment ranks proven first, then by cosine (`instruction_check.top_right`).
  Ranking the runner the same way changes its recall@k and MRR under hash proof, so it needs
  its own decision. At least, write such a flag's `rank_cosine` as `null` and count those
  flags in the run's metrics, so a reader of recall@1 or MRR sees how many had no cosine.
- **Readers of captured pairs still need a cosine.** `runner.captured_run` now returns a
  proven pair with no cosine where it used to fail the case open, but `align_grid.select`
  and `prompt_check.held_out_rows` read `Scores.cosine`, which raises for such a pair. They
  run without hash proof today; before one runs under v2 or v3, read `embedding_cosine` and
  handle `None`, as `threshold_sweep` does.
- **Planted code takes the insertion line's indent.** `partial_clones.plant` indents the
  donor to the host's insertion line, so a TypeScript host whose first statement ends on a
  deeper line gets the planted code at that depth. It is harmless for TypeScript, and Python
  hosts avoid it (`whole_line`); fix it before a new TypeScript partial set.

## Languages other than TypeScript and Python

- **Added:** 2026-11-24 (updated 2026-12-07, after Python support)
- **Trigger to act:** a target repository is written in a third language.

TypeScript (`adapters/ts_parser.py`) and Python (`adapters/py_parser.py`) have parsers, on
the shared base `adapters/tree_sitter_common.py`, served together by
`adapters/multi_parser.py`; POJ-104 ran embedding-only (D7). A new language needs a `Parser`
adapter (units, sub-blocks, tokens, statement nodes), an entry in `multi_parser.LANGUAGES`,
exclude globs for its tests and generated files, and a check of the thresholds on its
grammar, as the [Python check](../experiments/logs/2026-12-07-phase1-python-thresholds.md)
did. The languages are also named outside that table, in the "toki reads TypeScript and
Python files" text of `commands._none_parseable`, which a third language must update too. The [adapter guide](./guides/adding-an-adapter.md) has the
steps.

JavaScript is the nearest: tree-sitter's TypeScript grammar parses most of it, but
`TypeScriptParser.supports` takes only `.ts`, `.mts`, `.cts` and `.tsx`. On TanStack Query,
query-codemods' 17 source files are `.cjs`, so toki saw only its test fixtures, and 6
`.vue` and `.svelte` components went unread too; `toki status` counted 307 of 627 files under
the source roots as parseable without naming the kinds it skipped
([TanStack Query trial](./records/2026/2026-12-09-tanstack-query-trial/README.md)). Not a
trigger by itself: the repository is written in TypeScript.

## Deslop as an adapter for copies and near-copies

- **Added:** 2026-11-26
- **Trigger to act:** "Prove copies by normalised hash before the judge" shows the
  deterministic path matters, or a phase 1 target needs a language beyond TypeScript.

Deslop (MIT, 11 languages including TypeScript) runs locally and has
`deslop --diff <file> --only-changed`: it analyses the whole tree and reports clusters that
touch the diff, close to toki's job for copies and near-copies. toki would keep the
embedding search and judge for re-implementations, which Deslop does not aim at. It needs a
port and an adapter around a Rust binary, and a new ADR. It runs with no network by default,
so N5 is not at issue. See [the Deslop notes](./backlog/deslop-ideas.md).

**Worth.** Low now. It duplicates what the hash entry would build inside toki,
adds a binary dependency with its own release cycle, and its output (clusters with their own
classes) would need mapping onto toki's pairs and verdicts. Its pull grows with languages:
one adapter would cover copies in 11 of them.

## A blind re-implementation tier the model does not recall

- **Added:** 2026-11-21
- **Trigger to act:** an experiment reads recall off `reimpl-v1` or `reimpl-v2` and the
  result decides a setting, or a third re-implementation version is planned.

The PR #6 review found that both tiers are less blind than intended (`experiments/README.md`,
"Known limits"): the describer writes "Hono" into about 43% of descriptions, and the
re-implementer imports names from the seed's own file, some unexported, so it draws on its
memory of hono. A v3 (v2's prompts are frozen) could tell the describer not to name the
codebase, drop or flag cases whose re-implementation imports from the seed's file, or use
a pinned target the model is less likely to know.

## A renamed-clone set for the representation choice

- **Added:** 2026-11-22
- **Trigger to act:** before the representation is revisited (E1 is re-run, or live findings
  in phase 1 or 2 show duplicates missed after a rename).

E1 (S16) chose the `original` representation over `normalised`, but none of its datasets
has the same logic written with other identifiers and literals, which normalisation is meant
to catch: partial-v1 plants verbatim copies, and the re-implementations keep the vocabulary
their task forces on them. A set that renames every identifier and changes literals in
copied units (Type-2 clones), with the same runner, would show what `original` gives up there
and whether `both` earns its place.

## `fragment_inline` before it is run again

- **Added:** 2026-11-29
- **Trigger to act:** someone runs `experiments/fragment_inline.py` again, or copies code
  out of it.

Review findings left alone because the script is hashed in the
`2026-11-29-fragment-inline-v2` log and no dataset was frozen
([the record](./records/2026/2026-11-29-copy-judging.md)):

- **Rules not keyed by version.** The run, whole-function and donor rules follow the current
  code whatever `--version` says, so v1's prompt now runs under v2's rules. Gate them on the
  version.
- **`--limit` with `--review`.** Review entries for donors outside the limit count as unknown,
  and the run raises after its calls (`generate`, the `unknown` check). Check against the
  whole pool. That combination was never run.
- **A second seeded split.** `parts` repeats `runner.sample`'s largest-remainder quotas; move
  them into `common` and call them from both. The freeze rule sits in the generator as an
  exception (`parts` raises under 120); parts should be a step after `generate` with sizes
  passed in, and `COUNT` should default to the pool's size.
- **The donor-name test reads tokens, not the tree.** `names_donor` (and its copy in
  `fragment_edits._renamed`) still counts a method key (`{ name() {} }`) or a second
  declarator (`const a = 1, name = 2`) as a call, and `mentions_donor` reads comments from the
  gaps between tokens. A syntax-tree walk would settle both, but it means a parser set-up
  outside the `Parser` port: a design decision.
- `reimplement --limit 0` means no limit, while `fragment_inline` refuses it.

## Older dataset builders split files with `str.splitlines`

- **Added:** 2026-12-03
- **Trigger to act:** one of these datasets is rebuilt or given a new version, or a target
  file holding a form feed, vertical tab, U+0085, U+2028 or U+2029.

`str.splitlines` also splits on those characters, while the parser's line numbers and
`git apply` count only newlines, so a file holding one takes the wrong lines after it.
`experiments/common.newline_lines` splits on newlines only, and `unified_patch` and
`fragment_cases.py` use it (the PR #39 review). These still index parser line numbers into
`splitlines(keepends=True)`: `experiments/partial_clones.py:101` (`plant`),
`experiments/fragment_inline.py:317` (`mentions_donor`) and `experiments/fragments.py:231`.
Their sets are frozen, so moving them over means a rebuild check against each manifest.

## Upgrade tree-sitter-typescript

- **Added:** 2026-11-21
- **Trigger to act:** a grammar release that parses newer generic call-signature syntax, or a
  finding whose unit bounds are wrong because of an error node.

tree-sitter-typescript 0.23.2 leaves error nodes in 8 of hono v4.13.19's 458 files. Units
next to an error node may get wrong line ranges.

### Phase 0 experiment scripts no longer find their judged stores

- **Added:** 2026-11-29
- **Trigger to act:** the next run of `threshold_sweep`, `e2_verdicts` or `judge_check`, or of
  any experiment that reads the phase 0 judged stores under `.cache/experiments/`.

Fields added to `Config` since phase 0 moved `runner.data_dir`'s hash, so these scripts look
for directories that do not exist and would start new, unjudged ones. Removing
`windows_enabled` and `window_threshold` (ADR-0016) moved it again for every config, so every
store made before that change is lost to `sweep_judge`, `judge_check`, `threshold_sweep`,
`e2_verdicts` and the runner the same way, and `runner.claim_data_dir` refuses an old
directory passed with `--data` ("holds a store made under another config"). A fix could have
`data_dir` and `claim_data_dir` ignore retired keys that held their defaults. Pointing one at an old
directory is no better: the store now refuses any schema but its own
([ADR-0022](./decisions/0022-index-builds-on-demand-under-a-lock.md), decision 11). `experiments/cached_judged_check.py`
pins the old directory names and reads a copy of each store
([log](../experiments/logs/2026-11-29-phase1-cached-judged-check.md)), which the store's
refusal of old schemas now stops too; the stores could be copied and migrated once, by a
script. Those stores key
their verdicts by the plain config version; the scripts read through
`experiments/common.stored_verdict`, which tries `Config.verdict_cache_version` (the
pipeline's key now) and then the plain version, and `e2_verdicts` and `judge_check` raise
when no captured pair has a verdict.

## Type-check `tests/` and put `experiments/` under the import contracts

- **Added:** 2026-11-24
- **Trigger to act:** the next change to `scripts/check`'s type-check, or a bug a type
  check of the tests would have caught.

`scripts/check` runs `mypy src experiments`; `mypy tests` reports 29 errors in 5 files
(2026-11-24), mostly missing annotations and implicit re-exports. The import-linter
contracts cover only the package, so `experiments/` is checked by review alone (ADR-0002
allows it to import anything). Smaller duplication found on the way: the scripted
`subprocess.run` CLI fake is copied in three test modules (a shared one in `tests/fakes/`
would do), and `experiments.llm.parse_api` repeats `claude_judge.response_data`.

## Cached vectors are never evicted

- **Added:** 2026-11-25
- **Trigger to act:** a data directory's store grows past what its owner accepts.

The vector cache (the `vectors` table of `store.sqlite`) keeps every piece it was ever given
([ADR-0022](./decisions/0022-index-builds-on-demand-under-a-lock.md), decision 1): about 4 MB for a fresh
hono under `src/toki/configs/v1.toml`, growing with changed code. An identity no longer used (another
model, revision, dtype or device) keeps its vectors too. Removed rows free space for reuse
inside the file but do not shrink it.

### Cached verdicts are never evicted

- **Added:** 2026-11-29
- **Trigger to act:** sweeps run on a schedule against one data directory, or a data
  directory's store grows past what its owner accepts. (The first trigger, the sweep's
  product path started, was met on 2026-11-30 and weighed: one sweep adds at most a few
  hundred rows, about what ten checks add, so it waits for repeated sweeps.)

The verdict cache (the `verdicts` table of `store.sqlite`) is keyed by (`Pair.verdict_key`,
`Config.verdict_cache_version`; what the key holds is in the [pipeline
reference](./reference/diff-check-pipeline.md), stage 5), so a stale verdict is never
served, but nothing deletes one either. Every change to what the key holds (an edit or
reformat of a judged unit, a move or rename, an upgrade that changes the key) and every
config version or judge change leaves the old row behind. A diff check judges a few dozen pairs, so growth is slow. A sweep judges up to
`sweep_judge_budget` pairs a run (300; 99 on hono) and leans on the cache to judge only
changed code, so each run on changed code orphans up to that many rows, and a change to its
rule for which unit plays `new` caches each pair again in the other direction. Lookups go through the primary key and stay fast; the cost is
disk. The way to drop rows now is to delete the data directory, which also loses the
suppression list and event log.

A last-used time on each row, set on a hit, would let `toki index` prune rows unused for
a set period or stored under a config version no longer in use. Pruning by the index's
current units is not possible: the key is a hash and cannot be traced back to its units.
The table's key columns are still named `pair_fingerprint` and `config_version`, though they
hold the verdict key and the cache version.

### Builds of unused config versions are never pruned

- **Added:** 2026-11-25
- **Trigger to act:** a data directory's size matters to its owner.

`old_builds` (`pipeline.py`) keeps the builds of 5 commits for each config version, including
versions no longer used. The way to drop them now is to delete the data directory, which also
loses its suppression list, verdict cache and event log.

## `Embedder.identity` leaves out the library and GPU

- **Added:** 2026-11-25
- **Trigger to act:** a data directory is moved between machines, or torch is upgraded under
  one.

The identity covers the model, revision, dtype, device, how a text is fed and pooled, and the
instruction a config puts in front of it, but not the torch, transformers or CUDA version or the GPU model. If one of those moves the
vectors, cached ones from before are reused beside new ones. How far they move is unmeasured.

### A model changed behind Voyage's name

- **Added:** 2026-11-25
- **Trigger to act:** Voyage changes `voyage-code-3`, or a data directory outlives one.

The API pins no revision, so `VoyageEmbedder.identity` is the model name and width, and
vectors from before a change would be reused. Pin a revision if Voyage offers one, or detect
the change.

## CLAUDE.md does not point at the definition of done

- **Added:** 2026-12-04
- **Trigger to act:** a branch merges work that earns a tick on
  [the definition of done](./definition-of-done.md) without ticking it, or the next edit to
  CLAUDE.md's project overview or **Docs** line.

The page asks for a tick in the same branch as the work that earns it, but only
`docs/README.md` links it, and a session starts from CLAUDE.md, not from the index. One entry
in CLAUDE.md's **Docs** line would cover it. CLAUDE.md counts as code, so that branch is not
docs-only. PR #43 merged hash proof without a tick (the page was not yet on `main`), and both
reviews of PR #42 asked for the pointer soon after it merged.

## Two of the spec's open questions now have answers

- **Added:** 2026-12-05
- **Trigger to act:** the next edit to the
  [spec](./specifications/toki-diff-driven-similar-function-detection.md)'s "Open
  questions", or a reader takes either question as still open.

The spec's open questions carry a short note where one has been answered ("Answered in phase
0", the module map's sources). Two more have answers the spec does not give: which language
toki covers (TypeScript and Python, [above](#languages-other-than-typescript-and-python)), and how findings
reach the agent (the text `toki check` prints, which a session runs because of the
instruction `toki setup` adds; the findings JSON is there for any other caller).
The stand-alone work reworded both questions to name no harness and left their answers out,
since the spec is the user's to change. Add an "Answered" note to each.

## Experiment runners' `--config` takes a path only and defaults to `v0`

- **Added:** 2026-12-05
- **Trigger to act:** a runner is run without `--config` and its result is read as the
  current configuration's, or the next new runner takes a `--config`.

`toki`'s commands take a shipped config's name (`--config v2`) and run under `v2` without
one. The experiment runners still take a file path only, and without one use the built-in
`Config("v0")`, the prototype (`config_arg` in `experiments/common.py`). They run from a
checkout, where the path `src/toki/configs/v2.toml` works, so the stand-alone work left them.
Taking a name through `files.read_config` is small; changing the default would change
what a bare run measures, so past logs' commands would no longer reproduce as written.

## `toki status` does not say when a repository's toki section is out of date

- **Added:** 2026-12-12
- **Trigger to act:** the instruction text (`src/toki/instructions.md`) next changes in a
  release, or a session in a set-up repository meets a line its section does not explain.

`toki setup` writes the instruction text into a repository's `CLAUDE.md` or `AGENTS.md`, and
only a later `toki setup` updates it. When the text changes (PR #82 added the `company:`
line), a repository set up before keeps the old words, and `toki status` does not compare the
section with the installed text, so nothing says to run `toki setup` again. Add a status
item that reads the section (`files.with_instructions` already finds it) and names the fix
when it differs. Found in PR #82's review.

## `toki` is taken on PyPI

- **Added:** 2026-12-05
- **Trigger to act:** someone wants to publish the package, or install it other than from
  source.

An unrelated project holds `toki` on PyPI.
[ADR-0018](./decisions/0018-rename-yotadiff-to-toki.md) kept the name because toki was private
and is installed from source, not published. Publishing needs another distribution name (the import package can
stay `toki`), which a new ADR would decide.

## Move the public site off Material for MkDocs before its end of life

- **Added:** 2026-12-06
- **Trigger to act:** a site build or deploy fails, or 2027-04-01 arrives, whichever is
  first (Material for MkDocs reaches end of life on 2027-05-05).

The public site (`mkdocs.yml`, `site/`) builds with Material for MkDocs, which every build
says reaches end of life on 2027-05-05, with security fixes until then. Zensical, from the
same team, is its successor and reads an existing `mkdocs.yml`. Swap the `docs` dependency
group in `pyproject.toml`, the build command in `scripts/check` and
`.github/workflows/pages.yml`, and check the eight pages still render, with
`site/assets/extra.css` (it overrides Material's colour variables and classes) and the
home page's cards (`attr_list`, `md_in_html`, `pymdownx.emoji`).

## Let a branch that changes only the site count as docs-only

- **Added:** 2026-12-06
- **Trigger to act:** the first branch that changes only `site/` pages.

`.claude/yotamake/project.conf` and CLAUDE.md's **Docs-only** line name `docs/` and root
Markdown only, so a site-only branch runs the code review. Add `site/` (and decide whether
`mkdocs.yml` counts) to both, together.
