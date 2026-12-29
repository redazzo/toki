---
kind: reference
status: current
updated: 2026-12-28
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

- **Added:** 2026-12-05 (updated 2026-12-18, after the first session under `v0.6.1`)
- **Priority:** High
- **Trigger to act:** the next session in the trial repository (yotate-video-vault) that
  writes new code and so runs `toki check`.

Where it stands on 2026-12-18. That repository runs `v0.6.1` with a `.toki/config.toml` that
extends `v6`, and the current instruction text is committed there. The first session under
the judge-free release ran `toki check` on four branches on 2026-12-16
([record](./records/2026/2026-12-16-first-use-without-the-judge.md)): the embedder ran, no
run failed open, the runs landed under toki's home, the session decided all 35 findings
(all `keep`) with `toki answer`, and `toki history` counts them.

On 2026-12-18 the user answered 11 of the 35, chosen and not sampled: the two proven copies and
the nine findings with an `existing` pointer. Three are right (both proven copies and one of
the nine cosine findings) and eight wrong, all `keep`, as the agent had decided. They agreed
with a recommendation shown beside each finding, so the answers are not blind, and 3 of 11 is
no precision figure. The other 24, all cosine findings, are unread and can stay so. What the
`existing` read showed is in
[its entry](#point-a-finding-at-the-abstraction-that-already-exists).

What is left: a session that writes new code. Three of the four branches took duplication
out, so they did not test whether the check finds a copy. From the release after 0.8.0 the
decision rules come from the tool after the findings and the section is short
([ADR-0042](./decisions/0042-the-decision-rules-come-from-the-tool-and-the-section-says-when-to-check.md)):
before that session, upgrade toki there and run `toki setup` (each step the user's to
approve), so that it is also the first use of the printed rules on real work.

(The v2 runs before were judged; their counts are not comparable with runs under `v6`, where
every pair over the cut is shown.) Copy counts only into this repository
([ADR-0034](./decisions/0034-code-goes-only-where-the-person-running-it-names.md), decisions 8 and 9). Each step
that changes that repository is the user's to approve.

A hono coding session was planned beside this one; the [trial
repeat](../experiments/logs/2026-12-12-judge-prompt-p6-trial-repeat.md) of 2026-12-12 (the
four 2026-12-09 trials re-run under v0.5.0 and the committed `p6`, with four planted
`existing` positives) replaced it. This session still stands: the repeat re-ran saved
commits, while this is a coding session on new work, following the current text.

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

<a id="two-fresh-sweeps-of-one-commit-report-different-groups"></a>
<a id="the-default-judge-budget-barely-reaches-near-copies-on-a-large-repository"></a>
<a id="a-guardrail-dropped-answer-leaves-a-sweep-group-unjudged-for-good"></a>
<a id="sweep-findings-could-name-the-shared-helper-and-ask-whether-the-intent-matches"></a>
<a id="the-sweep-judges-one-call-at-a-time-and-its-judging-loop-sits-in-pipelinepy"></a>

## The full-repo sweep

- **Added:** 2026-11-24
- **Priority:** High (ranked 2026-12-10, re-ranked 2026-12-11 and 2026-12-14, for its part
  on sweep output that is wrong: *The sweep can pair a function with a function nested in
  it*; and on 2026-12-18 for *The sweep's order buries the copies that mattered*)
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
repository). The design had groups come from judged pairs within a judge-call budget;
since [ADR-0027](./decisions/0027-findings-are-facts-and-the-caller-decides.md) nothing judges a group, and the sweep reports every
group left after deliberate copies and the suppression list, for its reader to decide ([ADR-0044](./decisions/0044-the-driving-model-decides-and-acts-on-findings-without-asking.md), decision 7).
Language and platform knowledge comes in as pluggable facts.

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
layer and a multi-match findings schema stay open (`consolidate_cluster`, a verdict, went
with the judge), and the sub-entries below are what step 2 left. The parts about judging
groups (two fresh sweeps disagreeing, the judge budget, a dropped answer leaving a group
unjudged, naming a helper in the judge's proposal, judging one call at a time) were closed by
[ADR-0027](./decisions/0027-findings-are-facts-and-the-caller-decides.md). Rolling up a report's related groups is its own entry,
[The sweep report does not roll up related groups](#the-sweep-report-does-not-roll-up-related-groups).

The first sweeps with no judge ran on 2026-12-15 ([the sweep usefulness
experiment](../experiments/logs/2026-12-15-phase1-sweep-usefulness.md), `v0.6.1`,
eight commits of hono, redis-py and toki, twice each). Two fresh sweeps of a commit gave
byte-identical reports. A redis-py commit listed 398 to 834 groups (hono 56, toki 18), in 49
to 127 s with the index build. Six of eight known targets were listed (E2 missed by the floor,
E3 by the cut), but three at ranks 251 to 459 (K1 at 51). 62 of 100 sampled groups were real copies by a
model's reading (copies 17 of 17, near-copies 45 of 83), not a person's. A caller given the
report matched the maintainers on 2 of 4 extract cases, as did one without it, and kept both
mirrors in both arms: a sound list, not shown useful to a caller. Its parts below carry the
counts.

### The sweep can pair a function with a function nested in it

- **Added:** 2026-12-09
- **Trigger to act:** met on 2026-12-09 (a second such pair, below); next, the next change
  to `group`'s pairing rule.

`group` pairs only units in different functions (`src/toki/stages/group.py`, module
docstring), and a nested function is a function of its own (`function_of`). So an outer
function can pair with a closure inside it, whose text it contains: on redis-py,
`BackgroundScheduler._execute_recurring_coro` (`redis/background.py:296-355`) with its
`on_complete` (lines 311-336) ([redis-py trial](./records/2026/2026-12-09-redis-py-trial/README.md)). It was 1 pair in 1454. Never
pairing two units of one file where one's lines contain the other's would fix it.

TanStack Query's sweep had no such pair among 211, but two groups list a block
and a block nested in it as separate members: `g-near_copies-f2d21dd16623cebf`'s 10 blocks
are three loops of `createPersister.ts` and blocks inside them, and
`g-near_copies-714c16f77627f306` holds `matchQuery.if@1` and its own `if@2`
([TanStack Query trial](./records/2026/2026-12-09-tanstack-query-trial/README.md)). Not a
second pair, so the trigger is not met; the same containment rule would apply to members.

The trigger was met on 2026-12-09 on hono 5.0.0 ([hono trial](./records/2026/2026-12-09-hono-trial/README.md)): the group
`g-near_copies-01ccef1e8cfaee6f` paired jwk's factory `jwk` (`src/middleware/jwk/jwk.ts:49-174`)
with the handler it returns, `jwk.jwk` (lines 78-173), at 0.929. The judge then called
that pair `not_similar`; since [ADR-0027](./decisions/0027-findings-are-facts-and-the-caller-decides.md) nothing judges a group, so such a pair is
reported to the reader as it stands.

In the [sweep usefulness experiment](../experiments/logs/2026-12-15-phase1-sweep-usefulness.md#question-3-precision-x3)
(2026-12-15, no judge), 5 of the 28 sampled groups judged wrong paired a function with one
nested in it, all on hono at `fa2c74fe` (`bearerAuth`, `ipRestriction` and `basicAuth` with
the handler each returns, `createPool` with `run`, and one in `newCssClassNameObject`), and
one group judged partly held such a pair: 6 of hono's 34 sampled near-copy groups. 7 more
wrong groups paired a caller with a callee it holds only as a call (`getSignedCookie` with
`parseSigned`, `search` with `_cosine_pairs`), which the containment rule would not catch: a
call is not nested text.

<a id="a-sweep-can-judge-one-pair-twice-or-send-one-verdict-key-twice"></a>

### A sweep can list one pair in two groups

- **Added:** 2026-11-30
- **Trigger to act:** a sweep report that a coding session acts on lists a pair twice, or
  the next change to `group`'s pairing rule.

On hono a copy pair also formed the star of a near-copy group (`group` keeps copy pairs out
of near-copy edges, but other edges join both members and the centre is then paired with the
other copy), so it is listed twice
([log](../experiments/logs/2026-11-30-sweep-step2-hono.md#metrics)). It costs a repeated
entry in the report, which its reader decides twice. (This entry also covered a shared
cached answer for pairs of the same code in other places; the verdict cache went with the
judge, [ADR-0027](./decisions/0027-findings-are-facts-and-the-caller-decides.md). Its old anchor is kept for the records that link to it.)

### The sweep's centre favours a function holding two copies

- **Added:** 2026-11-30
- **Trigger to act:** a sweep report shows a group with members left out of its pairs (a
  member in the centre's function), or one is audited as a missed copy.

`group` picks the centre by the highest summed cosine over every member, members of its own
function included. A function that holds two copies of one block scores twice and tends to
become the centre, and its second copy, in the centre's function, is never paired (pairs only
across functions, ADR-0037, decision 2). On hono, 5 of 56 near-copy groups had members no pair
covered ([log](../experiments/logs/2026-11-30-sweep-step2-hono.md#metrics)). Sum the cosine
over members of other functions only, or pick one member per function before the centre.
Either changes which unit plays `new` in the report.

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

### The sweep's order buries the copies that mattered

- **Added:** 2026-12-16
- **Priority:** High (raised 2026-12-18, by the user's decision: drift is what a real session
  acted on; that the order buries it rests on the experiment and one group of that session)
- **Trigger to act:** next in line, by the same decision. First measure what reading each
  side's history costs on a sweep of hundreds of groups, and write the rule that scores the
  ranks; build only after both.

A sweep lists its groups as `group` queues them: copies by size, then near-copies by best
cosine (`src/toki/stages/group.py`). On redis-py nothing else orders them, and the
[sweep usefulness experiment](../experiments/logs/2026-12-15-phase1-sweep-usefulness.md#question-2-recall-x2)
found three of its four listed targets late: E4 at rank 302 of 461, K2 at 459 of 758, L1 (the
RESP2 parser that lacks RESP3's race guard) at 251 of 834; K1 came at 51 of 770. Of the groups
before each, 27 to 324 joined the sync and async stacks. No caller given the report named E4's
copies. A lead, not a measured gain: order by something that says a pair matters (a drift
between the two sides, a one-sided change in history, or a mirror family folded into one
entry), and score the targets' ranks again.

The [first use without the judge](./records/2026/2026-12-16-first-use-without-the-judge.md) points at
drift as what is worth acting on: the sweep led to three fixes there, each of a copy whose
other side had got a change it needed. It is weaker evidence that the order buries them: of
93 groups, the first fix had places 2, 3 and 5 (and was already in a judged report that the
session read), the second 9 and 36, and only the third, at 52, sat deep. One session on one
repository. An order by drift needs each side's history, which the sweep does not read
today. Part 2 of [the kept copy that had already
drifted](#the-coding-agent-kept-a-real-copy-whose-two-sides-had-already-drifted) owns that
fact: how it would be read (`git log -L` through the `Repo` port), where that fails (a moved
file, a shallow clone) and the decision it needs. Settle it there, once for both.

### `toki answer` cannot record an answer on a sweep group

- **Added:** 2026-12-16
- **Trigger to act:** a person or session that reads a sweep report wants to record what they
  decided, or the next sweep experiment that asks for a person's answers.

A sweep group has an id (`g-<layer>-<16 hex>`, logged as a `delivered` event by
`src/toki/stages/emit_groups.py`), but the sweep saves no run folder or `answers.json`, and
`toki answer` searches only saved check runs (`src/toki/commands.py`). So `toki history`
never counts what a sweep's reader decided. The
[sweep usefulness experiment](../experiments/logs/2026-12-15-phase1-sweep-usefulness.md)
kept its 100 answers in a table in its run folder instead, and in the
[first use without the judge](./records/2026/2026-12-16-first-use-without-the-judge.md) the user's yes
to two groups was recorded nowhere. Saving a sweep as a run, with its
groups as answerable findings, is the change; it touches the saved-run format that
`toki history` reads.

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
3. Embed and compare the descriptions, and report the nearest pairs with both outlines,
   scored against a rule written first.

The description call is a new use of a model: it needs a port, and an ADR that says which
code may go to it (N5), before any build. Type and interface declarations are not units, so
two equivalent types stay unseen either way.

**Worth.** Large equivalent abstractions are where consolidation pays most, and no diff shows
them. Limits: this is the costliest layer (a model call per module, where toki now makes
none, [ADR-0034](./decisions/0034-code-goes-only-where-the-person-running-it-names.md), decision 2) and the least measured (a description is a model's guess, so precision under N1 is unknown), so
it waits for the result of matching by parts.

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
units; every sqlite write commits on its own.

Until [ADR-0027](./decisions/0027-findings-are-facts-and-the-caller-decides.md), judge calls took almost all of a check's time (phase 0's judged runs:
a median of 89-131 s per case, at most 934 s; redis-py's `2669787b`, 327 calls in 1445 s of
the 1800 s). With the judge gone, these costs are what is left, and no judge-free check has
been timed yet (below).

### Time a judge-free check, and re-derive `time_budget_s`

- **Added:** 2026-12-14
- **Trigger to act:** the trial of factual findings (the last session of the effort that
  removed the judge), or the first timed check under `v6`.

`v6` keeps `time_budget_s` at 1,800 s, a figure set to cover judge calls
([configuration reference](./reference/configuration.md#versions)). A check now makes no
model call but the embedder's, so the budget is far above what it needs, and a check that
hangs takes half an hour to fail open. Time judge-free checks on the trial repositories
(first build and reuse, small and large diffs) and set the budget from them, in a new config
version with a log entry (N4).

The [trial of factual findings](../experiments/logs/2026-12-14-phase1-facts-caller-trial.md#metrics) timed six checks on hono and redis-py, each
building its index in a fresh home: 33 to 107 s. Reused indexes and large diffs are still
untimed, and the budget is still 1,800 s.

### `toki sweep` and a reused `toki index` import torch to find the device

- **Added:** 2026-12-06
- **Trigger to act:** a reused `toki index` or a `toki sweep` of an indexed commit is found
  to spend its time starting up.

The build key holds the embedder's identity, which names the device
([ADR-0040](./decisions/0040-index-builds-the-vector-cache-and-the-embedder-identity.md), decision 1), so finding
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

The budget is checked before each stage, but a stage already running (embedding a large
diff, say) runs to the end.

## A small edit flags duplication that was already there

- **Added:** 2026-11-24
- **Priority:** High (ranked 2026-12-10: a precision miss whose trigger is met)
- **Trigger to act:** phase 1's audit or a trial finds a finding whose duplication predates
  the diff, or a rule for agents acting alone is planned (met 2026-12-26:
  [ADR-0044](./decisions/0044-the-driving-model-decides-and-acts-on-findings-without-asking.md)).

A modified function is compared whole. Under [ADR-0035](./decisions/0035-findings-are-facts-and-the-caller-decides-each-one.md) (decision 3) a cosine finding's
lines are both units whole, so any changed line in the unit counts (F1), and only a proven or
aligned pair is still held to its ranges. When a function was already a near-duplicate before
the diff, changing one line inside it raises the old duplication as if the diff had
introduced it. The design leaves duplication outside the diff to the sweep, and an agent told
to refactor here edits far more than it changed. Found by reading the code, not measured.
It pulls against a case the maintainers fixed: in the family rule trial, redis-py's E3 copy
predated the diff, and the maintainers still shared it once one bug hit both
([Real consolidations toki misses](#real-consolidations-toki-misses)). Measure it on phase 1's
logs: for each finding on a modified unit, the share of the new unit that is changed
lines. If low shares are common, the options are a minimum share in the F1 check, or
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
the judge said `extract_shared`, confidence medium, proposing one git runner both call,
and it was right. The coding agent (Claude, following the instruction text) recorded `keep`: the rule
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
   (`toki check` now prints the base on its `compared with` line, so the text no longer
   sends the agent to `toki status` for it.) Watch whether the
   question makes the agent recommend sharing for pairs the user then answers `wrong` or
   `--no-change` (`toki history`): almost any pair with history has a one-sided commit, and
   only "that the other needed too" filters them (N1).
2. **toki itself.** Give the finding the history as a fact, the way `proof:` gives a hash: a
   `drift:` line when a commit since the two units last matched changed one side's matched
   range and not the other's, read through the `Repo` port (`git log -L` over each range),
   with no model call. It would serve [Say when a change did not reach its
   twin](#say-when-a-change-did-not-reach-its-twin) as well, which needs the same fact about
   the diff. It adds git calls to a check (N2) and a line to the output, a new fact the findings schema may add ([ADR-0035](./decisions/0035-findings-are-facts-and-the-caller-decides-each-one.md), decision 2),
   so it needs a decision; part 1 does not. `git log -L` alone would have missed
   PR #72's drift: replayed at its base (591e9da), the fix `3b90ee5` is in neither side's
   history, because a later commit moved `_git_bytes` into a new file and its line history
   starts there; in a shallow clone both sides list the same commits. The measurement on the
   twins should count such cut histories, and the line must not read "no drift" there.

The [trial repeat](../experiments/logs/2026-12-12-judge-prompt-p6-trial-repeat.md) (2026-12-12) read 259 changed verdicts against the code, and history
decided many of them: hono's sanitize fix that V2 got 395 days late, jwt and jwk's bearer
check and realm fixes made twice (`5463db27`, `30277aee`), one BOM fix in four `createResult`
copies (`64d4cd22`), redis-py's sync and asyncio recorders fixed in lockstep. The judge saw
none of it, and the calling agent sees it only if it runs `git log -L`. A `drift:` line is the cheapest way to give a session that fact, and
[ADR-0025](./decisions/0025-families-are-facts-for-the-caller.md) used the same
fact across a family as its holes, until
[ADR-0026](./decisions/0026-the-caller-finds-families-in-the-findings.md) left families to
the calling agent.

**Worth.** One case, but a costly kind of miss: the one finding that named a drift already
paid for was answered keep, and only the user's question turned it. Part 2 is a new signal,
and it is worth measuring on the four trials' twins, which all drifted, before building.

<a id="a-fix-to-one-side-of-a-mirrored-pair-prints-many-intentional-findings"></a>

## A fix to one side of a mirrored pair prints a finding per twin

- **Added:** 2026-12-09 (updated 2026-12-14, after the judge's removal)
- **Priority:** High (ranked 2026-12-10, for its part on a change that did not reach a twin)
- **Trigger to act:** phase 1 data or a trial shows sessions answering runs of sibling
  findings, or a user asks for fewer of them.

Every finding is printed ([ADR-0044](./decisions/0044-the-driving-model-decides-and-acts-on-findings-without-asking.md), decision 1), and the instruction asks a session to
decide and record each. On redis-py, which keeps hand-written sync and asyncio twins, an
asyncio-only fix (`30bd3cf6`) printed 14 findings under the judge, all `intentional`, and a
cluster change (`2669787b`) 8 of 9 ([redis-py trial](./records/2026/2026-12-09-redis-py-trial/README.md)).
Each was right to say keep both, but each is a finding to read and answer. With no judge,
the pairs it called `not_similar` are printed too, so such runs grow. Folding a new unit's
findings against one mirrored tree into one line, or listing them after the others, would
cut the reading without hiding them; either changes what ADR-0044, decision 1, asks of the output.

On TanStack Query, which keeps one hand-written adapter per framework, it recurred: 28 of 28
findings on seven replayed commits were `intentional`, 11 of them from one react-query
devtools fix (`0992a9291`) and 7 each from two `useBaseQuery` fixes
([TanStack Query trial](./records/2026/2026-12-09-tanstack-query-trial/README.md)). Folding
them would also hide the one that mattered (below). On toki's own code
([toki trial](./records/2026/2026-12-09-toki-trial/README.md)), adding the Python parser
beside the TypeScript one (`a1bfea0`) printed 6 findings, one per parser method that mirrors
its twin.

The [trial repeat](../experiments/logs/2026-12-12-judge-prompt-p6-trial-repeat.md) (2026-12-12) adds the shape behind these runs: one new unit paired
with each sibling in turn (preact's `useBaseQuery` came up as the `existing` candidate 8
times, Svelte's `createBaseQuery` 8, async RESP3 `read_response` 6). [ADR-0025](./decisions/0025-families-are-facts-for-the-caller.md)
answered this entry with one block per family; its method failed its measurement, and
[ADR-0044](./decisions/0044-the-driving-model-decides-and-acts-on-findings-without-asking.md) (decision 2) lets the calling
agent name the family these findings show instead, so the findings are still printed one
per member.

<a id="say-when-a-change-did-not-reach-an-intentional-twin"></a>

### Say when a change did not reach its twin

- **Added:** 2026-12-09
- **Trigger to act:** met on 2026-12-09 (a second case, below); then the next change to how
  findings are printed, or a trial in which a session keeps both sides of a pair whose new
  side has a change the twin lacks.

A finding says two pieces look alike or are a proven copy; it says nothing of a change made
to one of them. On TanStack Query, `toki check --commits` of react-query's `ed20b6d75`
(2026-05-23) paired its `useBaseQuery` with preact-query's, and the judge of the time named
the two react changes preact lacked (`subscribed` in `_optimisticResults`, `query` passed to
`ensurePreventErrorBoundaryRetry`) in a proposed change most likely left unread. preact-query
got them 89 and 147 days later (`491380289`, `2ce51902d`; [TanStack Query trial](./records/2026/2026-12-09-tanstack-query-trial/README.md)).
The second case, on hono ([hono trial](./records/2026/2026-12-09-hono-trial/README.md)):
`toki check --commits` of `38f756dd` (2025-10-05), which sanitised non-ASCII header values in
aws-lambda's V1 and ALB event processors (`src/adapter/aws-lambda/handler.ts`), paired V1's
loop with V2's; V2 got the fix 395 days later (`8b7f9e97`), after non-ASCII headers were
answered with 400.

With no judge, the fact has to come from code: a finding whose new side changed lines that
its match does not have could say so on a line of its own ("not in the twin: port it?"),
read from the diff and the two units, beside the `drift:` line of [the drift
entry](#the-coding-agent-kept-a-real-copy-whose-two-sides-had-already-drifted). It changes the
output ADR-0035 describes, so it needs a decision. The `p7` test showed the risk: a judge told
which lines changed named many differences that were on purpose as missing
([the entry](../experiments/logs/2026-12-13-judge-prompt-p7.md)), so the line should state
the lines, not that they are missing.

<a id="small-and-low-confidence-copy-findings-fill-the-callers-reading"></a>
<a id="v4s-cut-rests-on-retrieval-for-the-case-that-sets-it"></a>

## More findings to read under `v6`

- **Added:** 2026-12-12 (the trial repeat; reworked 2026-12-14, after the judge's removal)
- **Trigger to act:** callers report too many findings under `v6`, or phase 1 data or a
  trial shows sessions answering runs of short findings `keep`.

With no judge, every pair over the cut is shown ([ADR-0044](./decisions/0044-the-driving-model-decides-and-acts-on-findings-without-asking.md), decision 1;
[ADR-0035](./decisions/0035-findings-are-facts-and-the-caller-decides-each-one.md), decision 10). At
`v6`'s 0.70, callers see every pair the judge used to read, most of which it called
`not_similar` (564 of 639 in the four trials), and cuts above 0.70 lose real copies at once:
re-written rules sat at 0.72-0.75 in the
[measurement on saved runs](../experiments/logs/2026-12-14-phase1-v6-cut.md). So a cosine
cut is the wrong tool to cut the reading. (That measurement also replaces *v4's cut rests on
retrieval for the case that sets it*: `v6`'s 0.70 is counted in real copies lost on saved
runs, with no judge call.) Other filters, each a change to what is shown
(N1), so each a decision measured first:

1. **A higher statement floor for block-level pairs, unless a hash proof backs them.** In the
   trial repeat most of the judge's flags on changed items were guards, early returns and
   dev-only warnings of three to five lines, almost all sub-blocks; the real findings came
   from function pairs and proven copies.
2. **Fold sibling findings** ([the mirrored-pair
   entry](#a-fix-to-one-side-of-a-mirrored-pair-prints-a-finding-per-twin)).
3. **A second score beside the cosine** ([the shingle
   entry](#a-token-shingle-score-beside-the-cosine)).

Measure on the caller's answers ([the entry on measuring
them](#nothing-measures-the-callers-decisions)): precision before recall (N1), but a
one-sided fix can sit in a short block.

First field count, the [trial of factual findings](../experiments/logs/2026-12-14-phase1-facts-caller-trial.md#metrics): six sessions were shown 4,
1, 15, 20, 11 and 38 findings (89; the judged tool showed at most 4 a session on the same
cases), kept 83 of them, and cost about 40% more than the judged trial's; K2's 38 held 16
two-line disconnect-and-re-raise blocks.

Second count, the [caller rerun](../experiments/logs/2026-12-14-phase1-caller-rerun.md#metrics)
(`v0.6.1`, two runs): the same 89 findings a run, kept 79 and 83; the user called all 89 of
run 1 right, the 16 guards included, so "right" did not separate the findings worth reading
here. Sessions with toki cost 61% more than sessions without it and took 2.5 times as long.

<a id="verbatim-copies-judged-intentional"></a>
<a id="build-the-held-out-labelled-set-before-p7"></a>
<a id="ask-the-judge-for-facts-and-derive-the-verdict-in-code"></a>
<a id="scope-x-lacks-y-claims-to-the-code-shown"></a>
<a id="measure-verdict-noise-before-blaming-the-prompt"></a>

## Nothing measures the caller's decisions

- **Priority:** High
- **Added:** 2026-12-14
- **Trigger to act:** the trial of factual findings (the last session of the effort that
  removed the judge), or the first audit of answered findings.

Under [ADR-0044](./decisions/0044-the-driving-model-decides-and-acts-on-findings-without-asking.md) (decision 8) N1's targets, precision first, apply to what the calling
agent decides about each finding, not to a judge's verdict, and nothing measures those
decisions yet. `toki history` counts only a person's answers
([below](#toki-history-does-not-count-what-the-coding-agents-decided-or-changed)), and no set of findings with known answers exists to score a session against.
The [trial of factual findings](../experiments/logs/2026-12-14-phase1-facts-caller-trial.md) scored six sessions against what hono's and redis-py's
maintainers later did (6 of 6, against 4 of 6 with judged findings): a field check on six
cases, one run each, not a labelled set. The
[caller rerun](../experiments/logs/2026-12-14-phase1-caller-rerun.md#decision) ran the same
cases twice with toki `v0.6.1` and twice without toki: toki gained one case (E2) and lost
one (K1, a part of a mirror extracted under ADR-0028), and the user's review of 89 findings
called every one right, so it labels copies, not decisions. The
[working check of the printed rules](../experiments/logs/2026-12-20-phase1-rules-working-check.md)
ran the same six cases once more under the short section and the rules printed by toki
(2026-12-20): every finding got a decision, and the copies' decisions matched the
maintainers' on E2, E3, E4 and K2. Still six cases, chosen and scored by toki's developers.
The judge's held-out sets were for verdicts; what carries over is their raw material, real
copies and wrong pairs labelled blind:

- the sweep's step 1 hand labels on hono and the trial repository (the
  [rerun log](../experiments/logs/2026-11-30-sweep-step1-hono-rerun.md#metrics));
- `fragments-real-v1`, 62 held-out duplications labelled worth acting on blind, with the
  user's audit ([the set](../experiments/logs/2026-12-02-fragment-real-set.md#metrics));
- the family rule trial's six cases with the maintainers' later changes
  ([log](../experiments/logs/2026-12-13-abstractions-family-rule-trial.md)).

Freeze a set from repositories no decision rule was drafted on, labelled by the decision
rules (`src/toki/deciding.md`) before any session reads them, and score each change to the
rules, the section or what a finding shows against it, under a rule written first. The four
2026-12-09 trial projects are development data. (This entry replaces *Verbatim copies judged
`intentional`* and its parts, which were about the judge's prompt.)

<a id="a-session-can-leave-its-findings-out-of-the-report"></a>
<a id="phase-3-has-no-gate-since-the-delivery-rule-went"></a>
<a id="high-confidence-verdicts-are-rare"></a>
<a id="review-the-public_api-rule-against-real-proposals"></a>

## `toki history` does not count what the coding agents decided or changed

- **Priority:** High
- **Added:** 2026-12-26
- **Trigger to act:** before the first audit of agents' decisions, or the first change made
  for a finding that is reverted.

Since [ADR-0044](./decisions/0044-the-driving-model-decides-and-acts-on-findings-without-asking.md)
coding agents act on findings without the user's yes, and the user is not asked to answer
them. `toki history` still counts only a person's answers, so under normal use its `answered`,
`real copies` and `led to an approved change` stay near nothing, while the agents' decisions
(`llm` in `answers.json`) are saved and counted nowhere. Whether the agent made the change is
not saved at all: `toki answer --agent` takes only `--decision` and `--evidence`. Count the
decisions by kind, let `--agent` take `--changed`, and list the `reuse` and `extract` decisions
for an audit to sample. (This entry replaces *A session can leave its findings out of the
report*, since a report no longer lists every finding, and *Phase 3 has no gate since the
delivery rule went*, which ADR-0044 settled.)

## No agent panel's answers have been checked against a person's

- **Priority:** Medium
- **Added:** 2026-12-17
- **Trigger to act:** before a second panel audit is counted, or before any figure from one
  is used to judge N1's 90% goal.

[ADR-0041](./decisions/0041-precision-audits-by-a-person-or-an-agent-panel.md) (decision 1) lets an agent panel audit
precision in place of a person. Its one panel so far, the
[sweep usefulness experiment](../experiments/logs/2026-12-15-phase1-sweep-usefulness.md#question-3-precision-x3)'s,
had two blind judges agree on 92 of 100 groups, but both run the same model on the same
prompt: their agreement is not accuracy, and no panel answer has been compared with a
person's. Have the user label about 20 of those 100 groups blind to the panel (the 8 where
the judges' answers differed and a dozen they agreed on), by the entry's definitions, and
record how many match the panel's final answers, with the agreed and disputed groups counted
apart. Write the match test before the labels (raised in the review of PR #94).

## Separate toki's decision rules from its findings in a caller trial

- **Added:** 2026-12-15 (updated 2026-12-20)
- **Trigger to act:** the next caller trial with a no-toki arm, or a change to the
  decision rules argued from the caller rerun.

The [caller rerun](../experiments/logs/2026-12-14-phase1-caller-rerun.md#decision)'s arm A
had toki's findings and its instruction text (the history check, the pair and family rules),
arm N neither, so A against N measures them together; its two differences (E2 gained, K1
lost) could come from either. Since 2026-12-20 the rules come only with a check that shows a
finding
([ADR-0042](./decisions/0042-the-decision-rules-come-from-the-tool-and-the-section-says-when-to-check.md)),
so the shipped set-up can no longer give the rules without the findings: an arm that
separates them gives the session the rules (`toki instructions --decide`) in its
instruction file, and no `toki check`. Where the copies sit in the fix's own
diff (E4, K1, K2), N found or kept them unaided, so the cases that would show the findings'
worth are ones whose copies lie outside the fix's diff and file.

## Only Claude sessions have followed toki's section and printed rules

- **Added:** 2026-12-20
- **Trigger to act:** the first repository whose coding sessions run an agent other than
  Claude (one that reads `AGENTS.md`), or a report of one misreading the section or the
  rules.

`toki setup` writes its section into `AGENTS.md` as well as `CLAUDE.md`, and the decision
rules reach any agent that reads `toki check`'s text
([ADR-0042](./decisions/0042-the-decision-rules-come-from-the-tool-and-the-section-says-when-to-check.md)).
But every trial and check so far ran Claude: the
[working check of the printed rules](../experiments/logs/2026-12-20-phase1-rules-working-check.md)
stood in for an `AGENTS.md` reader with two Claude sessions given the section and no skill.
Whether another agent runs the check unprompted, waits for a background check, and decides
and lists every finding is unknown. A check like that one, on the same six public cases
with the other agent's own command line, would show it.

## Whether sessions open the `toki` skill, and sweep better with it, is not measured

- **Added:** 2026-12-27
- **Trigger to act:** a session asked for a sweep in a repository that has the skill does not
  open it, or skips one of its steps; or the skill's text is next reworded.

[ADR-0045](./decisions/0045-setup-may-write-a-second-skill-for-the-rest-of-toki.md) added a
skill for the commands other than the check. One agent told to follow it swept `experiments/` of
this repository and found a real drifted copy, 12th of 17 groups; its notes reworded the
sweep's steps. That shows the steps can be followed, not that a session opens the skill by
itself, and no trial has compared sessions with and without it. A check like the
[working check of the printed rules](../experiments/logs/2026-12-20-phase1-rules-working-check.md)
would show it: headless sessions in clones of public repositories, asked in plain words to
find copied code, some with the skill and some without, counting which ran `toki sweep`, read
past the first groups and decided them by the printed rules. It should also ask for a plain
code change, to see that `toki-check` is still the skill opened before the commit.

## `toki sweep` looks at nothing when the config names no source folder

- **Added:** 2026-12-27
- **Trigger to act:** a sweep of a repository with a flat layout, or a change to what a sweep
  has in scope.

`toki setup` writes `source_roots = []` where it finds none of the usual source folders. A
check then covers every file, and `toki status` names no problem, but a sweep has nothing in
scope (`in_scope` in `stages/group.py`): it exits 0 with `no group of copies to look at` as
its first line, and only stderr says that no function or block was swept. Either no folder
named means every file, as for a check, or the first line says that nothing was swept, as
when the commit holds no code. The `toki` skill warns of it. Found in PR #110's review.

## `instruction_check.py` ends in a traceback where `v4_cut.py` says what is wrong

- **Added:** 2026-12-27
- **Trigger to act:** either script is changed or run again.

`main` in `experiments/instruction_check.py` and in `experiments/v4_cut.py` each list the
errors that end a run in one line instead of a traceback. Commit ec96589 added `KeyError` to
`v4_cut.py` only, so `instruction_check.py score`, given a capture file whose `dataset` has no
`name`, prints a traceback. Name the errors once in `instruction_check.py`, `KeyError`
included, and use that in both: `v4_cut.py` imports from it already. Found by a sweep of
`experiments/` made to try the `toki` skill.
`experiments/cpu_cut.py` (2026-12-27) has a third copy of the list, with every error
`v4_cut.py` names; it should use the shared one too.

## `toki setup` offers no skill when the section is in `AGENTS.md`

- **Added:** 2026-12-20
- **Trigger to act:** a user of a repository whose section is in `AGENTS.md` (with
  `CLAUDE.md` importing it, say) asks for the skill, or reports Claude sessions there that
  skip the check.

[ADR-0045](./decisions/0045-setup-may-write-a-second-skill-for-the-rest-of-toki.md),
decision 4, offers the skills only when the instruction file is `CLAUDE.md`. A repository
that keeps the section in `AGENTS.md` and has `CLAUDE.md` hold `@AGENTS.md` runs Claude
Code sessions that could use the skill, but `toki setup` offers none and has no option to
ask for it. PR #101's review found this; the section alone still tells those sessions to
run the check, and since 2026-12-20 the summary `toki setup` prints says the skill was not
offered and why. A fix would be an option that asks for the skill whatever the instruction
file, which changes that decision and so needs an ADR.

## The sweep report does not roll up related groups

- **Priority:** High (set by the user, 2026-12-01)
- **Added:** 2026-12-01
- **Trigger to act:** part 1 is done; part 2 has its own trigger, below.

`toki sweep` reports each confirmed group on its own
([ADR-0037](./decisions/0037-a-report-only-sweep-lists-copy-groups-for-a-reader-to-decide.md)), so its reader
must read the whole report to see that several groups are one problem. A run on the trial
repository (2026-12-01; swept commit `4144465b`; config `v1-sweep-vault`, the values of
[`v1-sweep-hono`](../experiments/configs/v1-sweep-hono.toml) under its own version; 178 judge
calls, none failed; report SHA-256
`8f639dd03fad333d67e5c899dd5ccd7f4e60a33393e19c9e743f925942b0af88`, kept in the repository's data
directory and described here by counts only under
[ADR-0034](./decisions/0034-code-goes-only-where-the-person-running-it-names.md), decision 9) delivered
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
   to them by `group_id`. That keeps the report a ranked report of groups (ADR-0037,
   decision 2) and keeps a group as the item an audit of the report counts (ADR-0041,
   decision 1). If roll-ups were to replace groups as the unit read or audited, that is an
   new ADR first.
2. **Propose an abstraction across groups, with a model.** A call that reads a roll-up's
   groups and proposes the one abstraction they should become (a shared error helper, a
   hook, a client option), and where it lives. It needs a new prompt and output outside
   `p1`'s measured precision, so it is a logged experiment first, and it is where a model
   most easily overreaches: the run's helper groups span a client and a worker that throw
   different error types, and a shared helper needs a home both can import. If toki
   makes the call, it is a new use of a model, where toki now makes none (ADR-0034, decision 2), so it needs
   a port and an ADR on which code may go to it (N5) before any build, as for
   [matching abstractions by purpose](#match-abstractions-by-purpose-not-by-parts); the
   coding session that reads the report doing it needs neither. **Trigger:** a coding
   session acting on a rolled-up report misses a cross-group fix a person then sees.

Part 1's merge on shared members would also list once the pair that [a sweep can list in
two groups](#a-sweep-can-list-one-pair-in-two-groups). It is not the design's container
layer ([the sweep design](./backlog/sweep-design.md#layers)), which matches classes and files
by their parts, to find duplication the pair layers miss, and found nothing worth acting on
in step 1; this regroups the groups the sweep reports. Since [ADR-0027](./decisions/0027-findings-are-facts-and-the-caller-decides.md) the
roll-up runs over every group's members, not only the groups a judge confirmed.

**Worth.** Part 1 cuts the run's 26 groups to 16 findings at no model cost, and shows where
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

<a id="prove-copies-by-normalised-hash-before-the-judge"></a>
<a id="proven-worth-copies-still-set-aside-as-intentional"></a>
<a id="the-sweeps-copy-layer-is-not-told-its-proof"></a>

## Prove copies by normalised hash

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

Since [ADR-0027](./decisions/0027-findings-are-facts-and-the-caller-decides.md) no judge is told the proof: a proof is printed as a fact, and the
caller decides. That closed the parts on proven copies the judge still set aside as
`intentional` and on telling the sweep's copy layer its proof.

[ADR-0017](./decisions/0017-prove-copies-by-normalised-hash.md) (superseded by
ADR-0036, which restates it without the judge) records the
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

**Worth.** The best of the Deslop ideas: it is deterministic, and it is pure hashing in
`model/` and `stages/`, within the boundaries. Limits: it proves copying, not that a finding
is wanted, and it covers only verbatim and consistently renamed copies; edited copies still
need the cosine path.

### Whole-unit hashes

- **Added:** 2026-12-03
- **Trigger to act:** hash proof by runs is built and phase-1 logs show proven copies whose
  runs miss them while their whole functions are equal (a function of 1 to 3 statements, or
  whose equal statements never line up in 4), or issue #25's within-file form is taken up.

ADR-0036 (decision 3) hashes runs, not whole units. The unit arm of the
[yield run](../experiments/logs/2026-12-03-fragment-hash-proof-yield.md) reached 9 of the 14
worth copies at 20 named nodes (7 at 30), one under the bar, and 52 of the 162 duplications
against the run arm's 112 at 30, at 0.132, 0.090 and 0.098 pairs a patch. A unit hash takes
in the signature, which `named_nodes` does not count (about a third of a function's tokens).

### Narrower ranges for proven cosine pairs

- **Added:** 2026-12-04
- **Trigger to act:** a finding of a pair found by both cosine and hash whose ranges a reader
  finds too narrow, or the next change to stage 8's ranges.

When a cosine pair is also proven, the proof's runs give its lines (ADR-0036, decision 7;
[ADR-0035](./decisions/0035-findings-are-facts-and-the-caller-decides-each-one.md), decision 3): two near-identical long functions that share one equal run
report only that run's lines, not both units whole, as the same pair would without the
proof. PR #43's review raised it; the rule stands until a finding shows it.

### Node counts are required by the store, not the model

- **Added:** 2026-12-03
- **Trigger to act:** a second producer of published units appears (another parser
  adapter, say), or the next change to `StatementNode`.

The store refuses to publish a statement without a node count (since schema 5), but
`StatementNode.nodes` stays `int | None` in `model/units.py`, because experiments and tests
build units without counts. A unit made outside the parser
fails at `publish_build`, not where it is built. Making the field `int` would move the
failure to construction, at the cost of editing those callers.

### The sweep does not pair copied statement runs

- **Added:** 2026-12-06
- **Trigger to act:** a sweep audit finds copied statement runs inside units the sweep did not
  pair.

The sweep pairs whole units by fingerprint or cosine; it does not pair statement runs with
equal hashes the way stage 4's hash proof does. Runs copied inside larger, differing units are
diluted in the unit's vector and missed. Pairing them would bring a new kind of candidate
into the report and add noise (67 of the 162 hash-equal duplications measured for
ADR-0017 were labelled not worth acting on), so it needs a decision of its own and a
measurement on a public repository.

### Left by the hash-proof build

- **Added:** 2026-11-29
- **Trigger to act:** the next change to `adapters/ts_parser.py`, or the floor runner
  (`experiments/floor_search.py`) is run again.

The hash-proof build (ADR-0017) made node counts required by the store (schema 5) and split
`prepare`'s normalise-and-fingerprint step from the F4 filter; its measurements cut runs
over sub-blocks, replaced `hash_match` v2 with `experiments/hash_proof.py` and committed their
pre-registration. What it leaves:

- The parser's per-statement node count (`StatementNode.nodes`)
  walks the tree a second time and sorts every named node (`adapters/tree_sitter_common.py`
  `named_spans`, `UnitMaker.node_count`) on every production parse: hono's 289 files parse in 1.36 s
  against 1.23 s, about 10%, and the Python parser pays the same. Fold it into the token
  walk (`tree_sitter_common.tokens`), or push `reversed(children)` and drop the sort.
- Before reusing `experiments/floor_search.py` (left as its 2026-12-03 log pins it; its
  judged partner `floor_judged.py` was removed with the judge, at tag `judge-final`):
  - `floor_search.harness`/`open_target` restate `fragment_retrieval.open_harness`; give it
    a target and a hook for `make_base`.
  - The manifest skip list (`floor_search.CHANGEABLE`) duplicates
    `tests/test_fragment_cases.py`'s; move one `check_manifest` into `fragment_cases.py`,
    and from a v2 set on, record the builder and config apart from the frozen files' hashes.
  - Embed each target's chosen functions in one batch, not one call each (check that
    padding leaves the vectors unchanged).
  - The stops compare rounded figures with their bars (`floor_search.stops`); compare raw
    counts and round for output.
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
excluding one more folder means a version of its own (its own index) and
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

`v5` (2026-12-10) changed `exclude_globs` without it, and `v6` (2026-12-14), the first
default for TypeScript after `v2`, kept `v5`'s globs, since it was cut only to drop the
judge's keys. The next config version that changes `exclude_globs` can add it.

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
redis-py is such a layout (`redis/`): `toki setup` wrote `source_roots = []`, which
`toki status` reports as "none named, so a file's module is its whole top-level directory"
(no longer as a problem, as it did then), so a new user must know to fix it by hand ([redis-py trial](./records/2026/2026-12-09-redis-py-trial/README.md)). Proposing a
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
the product changes which modules a finding's `company:` counts and which `existing`
candidates both sides may import, so it needs a config version and a check on hono, whose
adapter packages it would also reach.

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

On this repository (2026-12-14), `toki setup`'s dry run proposed `source_roots = ["src"]`,
where `.toki/config.toml` names `src/toki` so that toki's packages are modules; setup kept
the existing file, so nothing changed, but its proposal for a repository with one package
under `src` gives that package as the only module.

### One rule for top-anchored roots

- **Added:** 2026-12-07
- **Trigger to act:** the next change to `module_of` or to `experiments/common.under_roots`.

`experiments/common.under_roots` repeats `module_of`'s match of a root of several segments
from the top of the path, never the file name. A small pure helper in `model/` that both call
would make it one rule. It was left as two because the Python threshold check's
pre-registration froze the files `under_roots` picked
([entry](../experiments/logs/2026-12-07-phase1-python-thresholds.md)).

## F4 drops short re-implementations

- **Added:** 2026-11-22
- **Trigger to act:** the caller's decisions are measured
  ([Nothing measures the caller's decisions](#nothing-measures-the-callers-decisions)), so
  that floor 4's added pairs can be weighed against the copies it recovers, or a trial meets
  another short copy toki did not check.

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

The floor and `p1`'s "real and substantial" rule were two gates on one idea, that small code
is noise. Since [ADR-0027](./decisions/0027-findings-are-facts-and-the-caller-decides.md) the floor is the only one: lowering it hands every added pair
to the caller, the 12 worth copies and the noise alike. Neither run measures floors below 4
or a node floor: the set holds no copy under 4 statements.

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

**Worth.** Floor 4 recovers most of these copies, at the cost of more pairs for the caller
to read; `experiments/floor_search.py` re-runs the search measurement (the judged one,
`floor_judged.py`, is at tag `judge-final`).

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
reports only repeats of some minimum size; it needs a spec change and likely an ADR;
(b) declare it out of scope and leave the case to review agents. Recommendation: (b) for now,
as it is one data point and (a) adds noise risk against N1; (a) once a second miss shows.
Option (a) is a within-file form of
["Prove copies by normalised hash"](#prove-copies-by-normalised-hash),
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
reports every callback body of 3 or more statements, which no experiment has measured for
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

ADR-0036, decision 3, says a run belongs to the function it sits in. When that function is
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

Under `v6` with no judge ([sweep usefulness
experiment](../experiments/logs/2026-12-15-phase1-sweep-usefulness.md#question-2-recall-x2),
2026-12-15), L2's pair (`GitRepo._git` ~ `home._git_bytes`) sat at 0.851 again, listed in
both runs, and last of toki's 18 groups. E3 (`Result.__init__` ~ `Result.from_resp3`, 0.771
in the checks) was missed by the cut: the one miss the cut caused among eight targets.

## A cut for a hosted embedding model

- **Added:** 2026-12-19
- **Trigger to act:** someone wants a hosted model as a shipped default, or reports
  precision trouble with one.

Any OpenAI-compatible embedding API can now embed
([ADR-0034](./decisions/0034-code-goes-only-where-the-person-running-it-names.md), decision 3; the
[configuration reference](./reference/configuration.md#hosted-embedders) lists preferred
code models), but no cut has been measured for any hosted model: v6's 0.70 was chosen for
Qwen3-Embedding-0.6B run locally, and a repository that names a hosted model carries it over
unchecked or sets its own. A shipped config that uses a hosted model needs its own experiment
for the model and its cut (ADR-0035, decision 10), as V4C and the v6 cut did for the local
models. The [smoke run](../experiments/logs/2026-12-19-baseline-openrouter-smoke.md) built
an index through OpenRouter with Codestral Embed for about $0.002 on pypa/build, so a cut
experiment on hono's datasets would cost little; weigh the host drift below (under
"`Embedder.identity` leaves out the library and GPU") when reading its margins.

## A re-implementation set for Python

- **Added:** 2026-12-07
- **Trigger to act:** a threshold is changed for Python, or a config carrying Python's
  settings is proposed as the default. Met on 2026-12-08 by `v4`, whose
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
- **Trigger to act:** a Python repository other than toki itself is set up on `v3` to `v6`,
  or a proven Python pair is answered as wrong in toki's own checks (`toki history`).

`hash_min_nodes` 30 was set on TypeScript (the
[yield and cost entry](../experiments/logs/2026-12-03-fragment-hash-proof-yield.md)). On
toki's own Python code it leaves out 0.25 of the runs of 4 statements, against 0.44 of hono's
([entry](../experiments/logs/2026-12-07-phase1-python-thresholds.md)): Python's runs carry
more named nodes, so the same floor hashes more of its code, which makes more proven pairs
for the caller to read. On the planted set no flag was wrong, so nothing yet shows harm. A floor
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

- **Added:** 2026-12-07 (updated 2026-12-18, after a second read of `existing`)
- **Trigger to act:** a second finding whose decision turned on code neither unit shows (an
  existing helper that already does the shared job, or a callee whose default erases a
  difference).
- **Design:** [the abstractions design](./backlog/abstractions-design.md) (2026-12-12) covers
  this entry and [the family entry](#find-the-abstraction-a-family-of-copies-calls-for)
  together: one shared layer of facts about a pair's company, the other units that match
  its common part, then this entry's option (b) as its own use. So the design builds option
  (c) first, as the shared stage, and (b) after it, from the company; (b) searches on the
  match's vector only, since a run's tokens as a query is the fragment search ADR-0016
  removed. Option (a), a prompt arm, went with the judge ([ADR-0027](./decisions/0027-findings-are-facts-and-the-caller-decides.md)): the calling
  agent reads the callees itself. The pair below is a negative for (b):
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
- **Keep it or remove it (2026-12-18).** A second read, of the
  [first use without the judge](./records/2026/2026-12-16-first-use-without-the-judge.md), found
  no helper either: of 9 `existing` on 35 findings, 2 were third near-copies and 7 noise. Each
  named a unit that another finding of the same new function already gave as its match, and
  `in_company` was true on all 9. So over both reads 128 pointers gave one helper that was not
  planted, and the new code already called it. The nine are few and from three new functions,
  but they point the same way. Recommendation: do not print it, and decide whether to remove
  it, in a session of its own. Removing it changes what a finding's JSON carries, so it needs
  the user's yes and a look at who reads the field.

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
  the pair's common run calls. Dropped with the judge: the calling agent reads them.
- (b) **A third unit.** Search the index for a unit near the pair's common part (the matched
  run's tokens or vector). When one sits where both sides can import it, the finding names
  it, "both re-implement X", which points the caller at `reuse` over `extract`. One more
  search per finding.
- (c) **The finding's other copies.** Report how many indexed units match the same run, as
  the sweep's groups do (ADR-0037), so "how many places do this" shows beside the pair.

Recommendation: (b) first. It answers the question the agent asked here ("is there already
a common abstraction?") from the index toki already has, and it adds nothing when there is
none. It is a spec change (what a finding carries).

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
that without a cut: the match's callees (`callees`) and statement-run hashes (ADR-0036): do
H's runs appear inside the new unit? A run needs four statements of 30 nodes or more (the
floor that left stage 3 *unseen*), so this finds only a helper long enough to have one; a
short helper needs the callees alone. Check it against
[ADR-0036](./decisions/0036-copies-are-proven-by-normalised-hash-and-search-has-no-statement-windows.md) (decision 1) first: hashing a known callee's runs is
narrower than the fragment search it removed, but near it. A cheap filter meanwhile: keep a
candidate only if at least two other indexed units call it and it is smaller than the new
unit. A helper has callers; a near-copy usually has the new unit's own callers or none.

## Find the abstraction a family of copies calls for

- **Added:** 2026-12-12 (updated the same day, after the trial repeat)
- **Trigger to act:** a sweep's or a trial's reader finds another family of repeated code
  that one abstraction (a decorator, a base class, a generic) would replace.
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

toki reports one pair at a time, so it cannot tell a three-line idiom written twice from a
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
  other functions that share the hash. Print it ("1 of 41 functions with this shape"); the
  `company:` line now does, for a proven run. For a
  cosine pair, count the neighbours over the cut. This is option (c) of
  [the entry above](#point-a-finding-at-the-abstraction-that-already-exists) for a family
  rather than a pair.
- (b) **A family layer in the sweep.** Today's groups form above the near cut. A family of
  this kind often shares only a statement run, not the whole unit. A third layer could group
  units that share a normalised statement-run hash (`statement_runs`, `abstract_tokens` in
  `model/fingerprint.py`), ranked by size and spread across files, modules and classes,
  under a heading of its own. It asks a different question from "is this a copy". So it
  needs an ADR, like the sweep's report ([ADR-0037](./decisions/0037-a-report-only-sweep-lists-copy-groups-for-a-reader-to-decide.md)),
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

**Worth.** It turns pairs that read as boilerplate one at a time into the case where
sharing pays most: a rule copied many times, where a missed edit is likeliest. Limits:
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
does not hash equal from one member to the next was not checked. A family layer needs a
signal not built on equal run hashes: the cosine hits a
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

[ADR-0044](./decisions/0044-the-driving-model-decides-and-acts-on-findings-without-asking.md) (decision 2) and
[ADR-0035](./decisions/0035-findings-are-facts-and-the-caller-decides-each-one.md) (decision 7) leave families
to the calling agent, which reads them from the findings; ADR-0026 removed the families stage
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
lives only in a session's report: `toki history` cannot count proposals, or whether they were
made, and the trigger of the entry above depends on someone reading reports. A way to
record a proposal (its members' finding ids, the decision, the user's answer) would make it
countable.

The [family rule trial](../experiments/logs/2026-12-13-abstractions-family-rule-trial.md)
(2026-12-13) ran one family, redis-py's five pubsub resubscription blocks, under a trial text
that allows extraction where one shared function is simpler, not under `main`'s: the session
proposed the maintainers' helper with all five members. Across its six cases the caller
matched the maintainers in four, deciding by drift. It had no arm under `main`'s text, so it
does not show what the trial text changes. Left: the same six cases (E1–E3 planted, as there)
under `main`'s text and the trial text, paired; its run folder holds the trial text, the
configs and the planted findings. Since
[ADR-0028](./decisions/0028-the-caller-may-propose-a-shared-part-of-a-pair.md) (2026-12-14)
`main`'s text allows the shared part of a pair under the pair's two conditions, so the pair
of arms is now the text before ADR-0028 against `main`'s, and the trial text a third arm if
its looser condition is still in question.

The [caller rerun](../experiments/logs/2026-12-14-phase1-caller-rerun.md#question-2-abstractions)
(2026-12-14) ran `main`'s text (`v0.6.1`) on the six cases, two runs, against no toki, and
set it beside the facts-caller trial's run of the text before ADR-0028 instead of running
that text again. On E4's family every session, with toki or without, proposed the
maintainers' five-member helper. Its 14 proposals were read from the reports by hand, as
before. Left: the text before ADR-0028 on `v0.6.1`'s build (arm O) on E3, where both runs
kept a pair the earlier run reused and neither report says why; and a way to record a
proposal.

## Review of the remove-judge branch's duplicate check

- **Added:** 2026-12-14
- **Trigger to act:** each item's own, in
  [the review's file](./backlog/remove-judge-check-review.md).

The user's review of the 49 findings of `feat/remove-judge`'s check, one run only. Its items:
let the caller propose extracting a smaller part of a pair (ADR-0028; the caller rerun found
it harmful on a mirror on the stricter reading of one session; by that entry's rule a new ADR
narrows it, written when the user decides).

<a id="an-intentional-pair-whose-ranges-miss-a-one-sided-fix-is-dropped"></a>

## Real consolidations toki misses

- **Added:** 2026-12-13 (updated 2026-12-14, after the `p7` test and the judge's removal)
- **Trigger to act:** a change to which units search queries, or a second trial that meets
  one of these misses.

In the [family rule trial](../experiments/logs/2026-12-13-abstractions-family-rule-trial.md),
toki showed the copies in one of four cases its maintainers later consolidated. In each, the
review edited one copy, and toki tied a finding to the changed lines while the copy was the
code around them. Two of the three misses went with the judge
([ADR-0027](./decisions/0027-findings-are-facts-and-the-caller-decides.md)): redis-py's E2 (`parse_client_list` ~ `parse_client_info`, cosine 0.71,
judged `not_similar` on the very line the fix added) is over `v6`'s 0.70 cut and so shown,
and E3 (`Result.from_resp3` ~ `Result.__init__`, 0.771, dropped as `outside_changed_lines`
after judging) is a cosine pair whose lines are both units whole, so it is no longer dropped
(which closed *An `intentional` pair whose ranges miss a one-sided fix is dropped*).
Whether a session then decides them as the maintainers did is the trial of factual
findings' question. The third stands:

- **Copied sub-blocks of a touched function not searched** (hono, E1): the fix added a
  one-statement guard at the top of `jsxAttr`, so no sub-block of it held a changed line and
  none was a query; `jsxAttr.if@1` ~ `JSXNode.toStringToBuffer.if@3` scores 0.984, while the
  two whole functions score 0.611, under the cut. Searching every sub-block of a touched
  function brings the most new pairs (N1); a start is a near-verbatim cut (0.95) for
  untouched blocks, or hash proof on them.

And most consolidations found for the trial merged helpers of one or two statements, below the
floors ([F4 drops short re-implementations](#f4-drops-short-re-implementations)). Each case is
in the log with its commits, so a later arm can replay them.

A sweep misses E2 at its parent for the same reason: `parse_client_list` has four statements
there, so no unit on that side is in scope (the
[sweep usefulness experiment](../experiments/logs/2026-12-15-phase1-sweep-usefulness.md#question-2-recall-x2),
2026-12-15).

<a id="a-run-does-not-save-its-dropped-pairs-or-what-it-marked"></a>

## A run does not save its dropped pairs

- **Added:** 2026-12-14
- **Trigger to act:** the next experiment that scores stage 8's drops, or a measurement of
  `v6` on new runs with whole-unit ranges.

A run's saved `findings.json` holds every finding stage 8 kept, but not the pairs it dropped
(a proven or aligned pair off the changed lines, an aligned pair with no range) or the
suppression stage's drops, which only the store's `events` table names. The
[p7 test](../experiments/logs/2026-12-13-judge-prompt-p7.md)'s scripts got them back the hard
way, from each home's sqlite tables and the drop events' text (in the run folder
`experiments/logs/runs/2026-12-13-judge-prompt-p7/`), which ties a script to the store's
schema and to a label's wording. And `v6`'s cut was measured without them: the judged runs'
drops after judging are in no saved run with a cosine
([the measurement](../experiments/logs/2026-12-14-phase1-v6-cut.md)). Option: save each
dropped pair in `findings.json` with its cosine and the rule that dropped it; a field or two
in the saved run, no ADR.

## `toki status` does not say when a repository's toki section or skill is out of date

- **Added:** 2026-12-12 (two entries merged, and the skill added, 2026-12-20)
- **Trigger to act:** a release that changes `src/toki/instructions.md`,
  `src/toki/skill.md` or `src/toki/toki_skill.md`, or a session in a set-up repository meets a line its section does not
  explain.

`toki setup` writes the section into a repository's `CLAUDE.md` or `AGENTS.md`, and with
`CLAUDE.md` the skills `toki-check` and `toki` in `.claude/skills/`; only a later `toki setup`
updates them. `toki status` reads neither, so a repository whose copy differs from the
installed toki's text is not told to run `toki setup` again (PR #82 added the `company:`
line to the then long section; a repository set up before kept the old words). Since
[ADR-0042](./decisions/0042-the-decision-rules-come-from-the-tool-and-the-section-says-when-to-check.md)
the decision rules come from the installed toki with each check, so a stale copy is a short
one, and the release after 0.8.0 is the first whose section and skill a repository set up
before lacks: a repository with the old long section reads the rules twice until then. Add a
status item that reads the section (`files.with_instructions` already finds it) and the
skills, and names the fix when either differs. Until then, a release that changes either text
says in its notes to re-run `toki setup`. Found in PR #82's review.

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

torch and transformers were core dependencies from the
[stand-alone work](./records/2026/2026-12-05-toki-stand-alone.md), so every install and
every CI run carried them: about 3 GB downloaded and 5.5 GB on disk on Linux, of which the
CUDA libraries in torch's default build are about 3 GB. Since 2026-12-27 they are the
`local` extra, and the install script gives an installed tool only what its machine needs
([Install toki as a tool](./guides/installing-toki.md#1-install-the-tool)). A checkout and
CI still carry the default build through `uv sync`, so both choices below stay open for
them, and only for them.

- **The five tests marked `models` in CI.** Each skips unless its model's pinned weights
  are already in the Hugging Face cache (`need_weights` in `tests/conftest.py`), so CI,
  which has no weights, skips them as it did before; a developer's machine with the weights
  runs them (about 14 s). Running them in CI means downloading or caching about 2 GB of
  weights (an estimate). A third way is an opt-in environment variable. One side effect of
  the gate: a developer with torch but no weights no longer has them downloaded by a test.
- **The CPU-only torch in CI.** `pyproject.toml` now names PyTorch's CPU index for torch
  alone, behind the `local-cpu` extra, and a `uv tool install` from git honours it (run
  2026-12-27: `torch 2.16.0+cpu`, about 1.1 GB). CI could take that extra in place of the
  `models` group and save roughly the CUDA libraries' size; the two extras conflict, so
  the `dev` group would have to stop including `models`.

The install script chooses the CPU build where it finds no NVIDIA card. On 4 CPU cores with no GPU the first index under `v6` (Qwen3-Embedding-0.6B)
took about 14 minutes on hono and had not finished toki after 69 minutes; UniXcoder and
gte-modernbert indexed either in 2 to 5 minutes (under v6's cut they gave 20 and 22 findings
on a hono change where Qwen gave 6). Those times are of a whole first `toki check`
(model load and the check included) on a shared machine; the index alone, timed by the CPU
model cut's runner, took 6.3 and 8.9 minutes for hono under `v6`'s model. The install guide
and the site quote the 14 minutes, as a rough figure for a first check. A cut for each has since been measured: "A config for
machines with no GPU", below.

## A config for machines with no GPU

- **Added:** 2026-12-27 (rewritten 2026-12-28, when the config shipped: what is still open)
- **Trigger to act:** a person on a machine with no GPU reports too many findings, or a
  missed copy, under `v6-cpu`; or the next experiment on embedding models.

`v6-cpu` (gte-modernbert-base at 0.75) is the default where toki is installed with torch's
CPU-only build
([ADR-0048](./decisions/0048-a-machine-with-no-gpu-runs-a-smaller-model-under-a-config-of-its-own.md);
the [CPU model cut](../experiments/logs/2026-12-27-phase1-cpu-model-cut.md) and its
[real changes](../experiments/logs/2026-12-28-phase1-cpu-model-real-changes.md)). Open:

- **Noise on toki's own Python.** At 0.75 it showed 2.6 times `v6`'s findings on toki's real
  changes and 1.85 times its pairs on the planted Python set, and fewer than `v6` on hono,
  TanStack Query and redis-py. Why toki differs is not known.
- **A cut of 0.77** kept all 39 labelled copies on the 24 real changes with fewer findings
  than `v6`, but was read off those checks. It needs changes it was not chosen on.
- **A trial with a caller.** No caller has decided findings under this model, and copies
  only it finds are not counted: the labels are of pairs `v6`'s embedding showed.
- **macOS and a checkout run `v6`**: the default follows torch's `+cpu` build, which only
  the Linux install has. A Mac with no usable GPU gets the slow first index.
- **A per-machine choice outside the committed file.** The committed config is one model
  for every machine: set up on a laptop, a team's GPUs and CI run the smaller model; set up
  on a GPU, a CPU-only teammate runs `v6`. A choice kept per machine (in toki's home, say)
  would end both, and needs a new ADR on top of ADR-0039's decision 6.
- **A repository whose config extends `v6`** stays on `v6` on a CPU-only machine, and
  `toki status` does not say that `v6-cpu` exists. Nor does it say why a machine got
  `v6-cpu`.
- **The other keys** (`top_k`, the floors, `hash_max_pairs`, `drift_threshold`,
  `time_budget_s`, and the sweep's `sweep_near_cut` and `sweep_top_k`) are `v6`'s, not measured
  under this model. `toki sweep` there groups near copies at 0.85, a cut read on Qwen3 vectors
  only: where 0.75 here leaves about what 0.70 leaves there, 0.85 may be the looser cut (N1). One config per kind of machine also bears on "Embedding
  dtype and device in `Config`".

## A plain `uv sync` left torch unable to load

- **Added:** 2026-12-27
- **Trigger to act:** it happens in a second fresh checkout; or the `dev` and `models`
  groups or the `local` extra in `pyproject.toml` are next changed.

On 2026-12-27, in a fresh checkout on Linux x86_64 with no GPU, `uv sync` (the setup the
README and `CLAUDE.md`'s Worktree setup give) finished without error but installed none of
`nvidia-cuda-runtime`, `nvidia-cufile`, `nvidia-cufft`, `nvidia-cuda-cupti`, `nvidia-curand`
or `nvidia-nvtx`, and `import torch` failed on `libcudart`. `uv.lock` gives torch's
`cuda-toolkit` dependency a marker on the `local` extra, which the `dev` group reaches
through the `models` group; that may be why, but it was not looked into.
`uv pip install "cuda-toolkit[cudart,cufft,cufile,cupti,curand,nvtx]==13.2.2"` made it load
(`torch 2.16.0+cu132`, running on the CPU). Seen once; not tried in a second fresh checkout.

## `toki setup` does not ask for a hosted service

- **Added:** 2026-12-27
- **Trigger to act:** a person who installed for hosted models reports that filling in the
  config by hand was the hard part; or a caller needs to set a repository up for a hosted
  model with no person there.

`toki setup` writes the keys that name a hosted service as comments in every config it
makes, for a person to fill in, and on a toki installed for hosted models
([ADR-0047](./decisions/0047-an-install-carries-only-what-its-machine-needs-chosen-by-an-install-script.md))
its closing checks report the problem until they do. It does not ask for the address, the
model and the key variable, and has no options for them. That would change what `setup`
writes
([ADR-0039](./decisions/0039-the-command-line-and-the-files-it-reads-and-writes-in-a-repository.md),
decision 8), so it needs an ADR first.

## The install script is not run on macOS

- **Added:** 2026-12-27
- **Trigger to act:** the first install on macOS; or a report that one went wrong.

`install.sh` was run for real on Linux on 2026-12-27, on a machine with no NVIDIA card and
on one with a card: a hosted-only install (about 130 MB), a local CPU install
(`torch 2.16.0+cpu`, about 1.1 GB), and re-runs that keep or change an answer. On the
machine with the card, with no answer given, it found the card and installed torch's
default build (`torch 2.16.0+cu132`, about 5.7 GB), and the installed toki made an index of
this repository and checked a branch on the card in under a minute. Its tests cover each
choice by `--dry-run`, and the question on a terminal. Not run: macOS, where the script
takes the `local` extra, since torch has one build there.

## The index does not record the settings that shaped it

- **Added:** 2026-11-25
- **Trigger to act:** an index-shaping setting (`min_statements`, `min_block_statements`,
  `exclude_globs`, `representation`) is to be edited under an unchanged config version.

`find_build` (`pipeline.py`) picks a build by commit and build key (config version, embedder
identity and index format number), so an index-shaping setting edited under the same version
passes. A digest of the index-shaping settings in
`IndexInfo`, compared at load, covers it. A wider form
records a digest of the whole `Config` per version on first use and refuses a mismatch, as
`experiments/runner.claim_data_dir` does for experiments.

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
left, each a small change in behaviour or in the checks, so each is the user's choice. (The
third, run folders not written with `files.write_json`, was done before 2026-12-20:
`home.write_json` now calls it.)

### The `forbidden` import contract does not cover `commands.py`

- **Trigger to act:** the next change to the import-linter contracts (the
  [entry on `experiments/`](#type-check-tests-and-put-experiments-under-the-import-contracts)
  shares it), or I/O is found in `commands.py`.

The contract that bars I/O and ML modules names `model/`, `ports/` and `stages/`. That
`src/toki/commands.py` keeps its I/O in `adapters/home.py` and `adapters/files.py`, and
reaches a model only through `pipeline` (ADR-0034, decision 2), is checked by review alone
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

### Adapter messages name command-line options to experiment callers

- **Trigger to act:** an experiment's error tells its reader to pass an option the runner
  does not take.

The messages rewritten for people name `--home` and other `toki` options; the adapters
raise them, so `experiments/` callers, which take none of those options, read the same
advice. The lock's `--wait` is no longer among them (2026-12-20): its error names the kind
of its fix (`TokiError.fix`), and `commands.said` adds the option for a command that takes
it; so are the rebuild of a damaged index (`REBUILD`) and where to raise the time budget
(`MORE_TIME`). The rest could go the same way.

## Saved runs are never pruned

- **Added:** 2026-12-20
- **Trigger to act:** a user asks how to free the space saved runs take, or a home's
  `runs/` folder is found holding thousands of runs.

Each `toki check` saves a folder in the repository's folder in the home: its findings,
answers, `run.json` and `snapshot.patch`, the patch of the work it checked, untracked files
included (`adapters/home.py`). Nothing deletes one, by design: `toki history` counts every
saved run, and the
[architecture reference](./reference/architecture.md#persisted-state) lists runs as
permanent. Indexes are pruned; runs are not. The guides and the site say so and say to
delete old run folders by hand
([what a run saves](./guides/checking-a-diff.md#what-a-run-saves)). A `toki prune --runs
--before DATE`, or a count and size on `toki status`'s `home:` line, would make it a
command. Left as it is on 2026-12-20 (the least-surprise effort, D10).

## A deleted repository's folder stays in the home

- **Added:** 2026-12-27
- **Trigger to act:** someone reports disk space under `~/.local/share/toki`, or toki is run in
  throwaway clones often.

The home has one folder for each repository, named from the path of its `.git` (`repo_key` in
`src/toki/adapters/home.py`). Pruning works inside one repository's folder, so when the
repository is deleted its indexes and saved runs stay. A saved run
names the repository's path (`repo` in `run.json`), but a folder with only an index does not.
Record the path in the folder, then have `toki status` name those whose repository is gone.
CLAUDE.md's **Worktree setup** avoids it for the
evaluator's clones with `TOKI_HOME`.

## An answer cannot undo `--planted`

- **Added:** 2026-12-20
- **Trigger to act:** a user marks a finding `--planted` by mistake and asks how to take it
  back.

`toki answer FINDING right --planted` records that the copy was planted as a test, and
`toki history` then leaves the finding, and a branch that showed only such findings, out of
its counts. No later answer clears it: there is no `--no-planted`, and an answer that leaves
`--planted` out keeps what the earlier one gave. The fix today is to edit the run's
`answers.json` by hand, as the [checking guide](./guides/checking-a-diff.md#record-and-count-the-answers)
and the site say. A `--no-planted` beside `--planted`, as `--no-change` sits beside
`--changed`, would close it. Left as it is on 2026-12-20 (D10).

## `toki sweep` says nothing of uncommitted work

- **Added:** 2026-12-20
- **Trigger to act:** a user is surprised that a sweep missed uncommitted code.

`toki sweep` reports one commit, `HEAD` by default. On a branch with uncommitted changes the
work outside the commit is not in the report, and no line says so: the help ("across one
commit's code") and the outcome line ("… in <commit>") name the commit, so nothing it says
is wrong, but someone who has just seen `toki check` find a copy in that work may expect the
sweep to (seen in the least-surprise effort's walk-through,
[record](./records/2026/2026-12-20-toki-least-surprise/README.md)). The guides and the site
now say a sweep reads only its commit, and so does `toki sweep --help` (since 2026-12-21). A
line when the working tree differs from the commit
swept ("uncommitted work is not swept; commit it, or run `toki check`") needs a git status
call in the sweep's path and a test.

## Command-line conventions kept as they are

- **Added:** 2026-12-20
- **Trigger to act:** each part has its own.

The least-surprise effort (2026-12-20, D10;
[record](./records/2026/2026-12-20-toki-least-surprise/README.md)) left these as they are,
each a convention of the command line or the output rather than a wrong statement, with the
help or the docs saying so.

### Options argparse takes that toki does not mean

- **Trigger to act:** a user is caught by one of them, or the next change to `cli._parse`.

A long option may be shortened to any start no other option shares (`--js` for `--json`);
`--version` is taken only before the command (`toki --version`; `toki status --version` is
refused); and `toki sweep --out -` writes a file named `-`, not to stdout (`--json` puts the
report there). The [site's command page](../site/commands.md) says each. `allow_abbrev=False`
on the parsers, `--version` on each subparser and `-` for stdout would end them.

### A relative path is read from where toki runs, not from `-C`

- **Trigger to act:** a user's `--config`, `--out` or `--home` with `-C` names the wrong
  file.

`-C PATH` names the repository; a relative `--config`, `--out` or `--home` is still read
from the current directory, as `-C`'s help says. Reading them from `-C`'s directory, as
`git -C` does, would change where an existing command line reads and writes.

### `toki check` and `toki history` print warnings in their own text

- **Trigger to act:** a caller that reads stdout is confused by a warning line, or a
  command's output streams next change.

`toki check: warning: …` and `toki history`'s warnings are lines of the command's text on
stdout, where `index` and `sweep` warn on stderr. A coding session that reads stdout sees
them with the findings, which is why they are there; the
[pipeline reference](./reference/diff-check-pipeline.md#composition-pipelinepy-and-clipy)
says so.

### `toki status` and `toki setup` exit 2 beside a `status` of `problems` or `ok`

- **Trigger to act:** a script reads `toki status --json` or `toki setup --json` and is
  misled by the exit code or the `status`.

Both report a bad config or home with the rest of their output and exit 2, while their
`--json` `status` says `problems` (or, for `setup`, `ok` when it wrote what it was allowed
to). Each `--help` says so in its exit-code line, and the site's command page under "Exit
codes". A `status` of `bad_config` would match the exit code but drop the rest of the
report from a caller that reads only `status`.

## The section and skill a repository holds carry no version

- **Added:** 2026-12-05 (updated 2026-12-27)
- **Trigger to act:** the text `src/toki/instructions.md`, `src/toki/skill.md` or
  `src/toki/toki_skill.md` holds changes after a repository has taken it.

`toki setup` (or `toki instructions >> CLAUDE.md`) leaves a copy of the section in the
repository, and with `CLAUDE.md` two skills, and nothing in any of them shows which toki wrote it,
so a copy that has fallen behind the tool looks current: the command-line redesign left the
trial repository's copy naming a command that is gone. `toki setup` replaces them when run
again, but nothing says when to run it. A marker line in each text (a revision bumped when
the text changes, or the version that wrote it) would show it; a `toki instructions --check
FILE` could compare. Raised at the review of pull request #48. Since 2026-12-20 the decision
rules, the part that changed most, are no longer copied: `toki check` prints them from the
installed toki
([ADR-0042](./decisions/0042-the-decision-rules-come-from-the-tool-and-the-section-says-when-to-check.md)),
so the copies left are the short section and the skills. The status item that would compare
them is [its own entry](#toki-status-does-not-say-when-a-repositorys-toki-section-or-skill-is-out-of-date).

### A stale toki section under another heading is left in place

- **Added:** 2026-12-12
- **Trigger to act:** `toki setup` or `toki status` next changes, or another repository is
  found with two toki sections.

`toki setup` replaces only a section headed `## Duplicate check (toki)`
(`INSTRUCTIONS_HEADING` in `adapters/files.py`). The trial repository also held an older
copy under `### Duplicate check (toki)`, which named `toki review`, so its sessions read two
conflicting instructions; setup left it, and `toki status` said nothing. Setup, or status,
could look for the heading at any level and report (or offer to remove) a second one.

## The decision rules are kept in step with `toki check` by hand

- **Added:** 2026-12-05 (updated 2026-12-20)
- **Trigger to act:** the next change to what `toki check` prints (`failed`, `not checked`,
  the `proof:` line, the `base` places), to its options, or to `toki answer`'s forms; or a
  session is seen misreading the rules.

The decision rules, `src/toki/deciding.md`, which `toki check` prints after its findings,
name those lines, options and forms, and the section, `src/toki/instructions.md`, names
`failed`, `not checked`, `--main` and `toki instructions --decide`
([pipeline reference](./reference/diff-check-pipeline.md), the `toki instructions`
paragraph). Since 2026-12-20 the rules ship with the toki that prints the findings
([ADR-0042](./decisions/0042-the-decision-rules-come-from-the-tool-and-the-section-says-when-to-check.md)),
so a repository's copy can no longer fall behind the output; but within one release the
words are still kept in step by hand. Nothing ties the texts to the code but a test of
phrases and a test that bars a few words; a test that reads the words from `cli.py` and
`commands.py` and looks for each in the texts would. The rules were tried on eight headless
sessions on public cases
([working check](../experiments/logs/2026-12-20-phase1-rules-working-check.md)), not yet on
real work (the
[first entry](#run-the-installed-toki-check-end-to-end-in-the-trial-repository)).

## No rule says when the version changes

- **Added:** 2026-12-05
- **Trigger to act:** the first change in behaviour merged after `v0.1.0` is tagged, or
  someone needs to tell two installs of toki apart.

The package version is bumped by hand at each tagged release, and `toki --version` prints
it. CLAUDE.md's **Branching and releases** still has no line on when to bump it, so changes
merged after a release ship under its number until someone decides otherwise; the guides
say that between releases the commit is the version. `toki --version` prints only the
version; the commit an installed tool came from is recorded in each saved run's `run.json`
(`toki_build`), which [Upgrading toki](./guides/upgrading-toki.md) points to. The choice is the user's: bump on every merge that changes behaviour, bump only
at a tagged release, or derive the version from git. Whichever it is goes in CLAUDE.md and
in [Upgrading toki](./guides/upgrading-toki.md).

### The release notes ADR-0039 names have no home

- **Added:** 2026-12-20
- **Trigger to act:** before `v1.0.0` is tagged, or the first release after it.

[ADR-0039](./decisions/0039-the-command-line-and-the-files-it-reads-and-writes-in-a-repository.md),
decision 11, keeps no compatibility before 1.0 and says that from 1.0 the release notes say
what breaks. toki has no changelog: a release is a tag and a version bump, and
[Upgrading toki](./guides/upgrading-toki.md) says what changed across past redesigns. Decide
where the notes live (a `CHANGELOG.md`, the GitHub release's text, or the upgrading guide)
and which doc owns them, and add it to the "Owns" table in [docs/README.md](./README.md).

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

`Config.__post_init__` refuses `embedding_instruction` with a hosted model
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
([ADR-0040](./decisions/0040-index-builds-the-vector-cache-and-the-embedder-identity.md), decisions 1 and 7): a
check on a CPU builds its own index rather than use one made on a GPU. But the findings
of one config version can still differ between the two machines. A dtype (or device) field
in `Config` would make that part of the version's values. It changes every config digest, so
old experiment data directories are refused or rebuilt.

<a id="trial-sessions-may-fetch-and-run-packages"></a>

## Trial drivers run the `claude` CLI outside `claude_cli.py`

- **Added:** 2026-12-15 (updated 2026-12-20, after a fourth use)
- **Trigger to act:** the next trial that copies a caller trial's driver, before its
  pre-registration.

The caller trials' drivers (`driver/run-session.sh` in the
[facts-caller trial's](../experiments/logs/runs/2026-12-14-phase1-facts-caller-trial/) and
the [caller rerun's](../experiments/logs/runs/2026-12-14-phase1-caller-rerun/) run folders)
run headless `claude -p` coding sessions on public clones. ADR-0034, decision 6, says no file
in `experiments/` but `llm.py` sends code to a model and none runs the `claude` CLI;
CLAUDE.md says only `experiments/claude_cli.py` runs it. The sessions are coding agents on
public targets, not blind calls, but no ADR names this route: supersede ADR-0034, decision 6, in a new ADR to
allow caller-trial drivers on public targets, or route them through `claude_cli.py`.

The review of the rerun's driver (frozen by its `head.sha256`, so not changed) also found, for
the next copy: one case table (case, repo, fix, parent, subject) instead of three
(`make-clones.sh`, `run-session.sh`, `plant-check.sh`); a fixed, written-down `PATH` per arm
instead of dropping every directory that holds a `toki` (which also drops `claude` and `uv`);
no network for the session (a sandbox) in place of a prefix allow-list, which denied the
multi-line `toki answer` scripts above and so hit only the arms with toki; `plant-check.sh`
clearing only `runs/` between cuts, not the whole home and its index; and `toki-planted`
firing on `check` anywhere among the leading arguments, not only the first (`toki -C . check`
would bypass it; neither Ap session did).

The [sweep usefulness experiment's](../experiments/logs/runs/2026-12-15-phase1-sweep-usefulness/)
`driver/run-x4.sh`, a copy of the rerun's, adds one more: its allow-list did not disallow the
`Agent` tool, so three of its twelve sessions started subagents, and the twelve cost $35.91
against an estimate of $6–10 (those three $24.26). Give the session's tools outright
(`--tools Read,Glob,Grep,Bash`): `--allowedTools` only pre-approves, so a deny list breaks
again with the next tool. Its review also found: keep every assistant message, not the CLI's
`result` alone (`--output-format stream-json --verbose`), since N-K2's `result` held only a
closing note and its report was recovered from the transcript by hand; and record each
ground-truth side's toki symbol, so recall matches the unit and not any one-line overlap
(L1's first hit was a 4-line `except` block; the functions came at rank 662).

The [working check of the printed rules](../experiments/logs/runs/2026-12-20-phase1-rules-working-check/)
(2026-12-20) is the fourth driver to run `claude -p` outside `claude_cli.py`, on the user's
subscription, with this entry left open by the user's choice. It fixed the one case table,
the tools given outright (`--tools Read,Glob,Grep,Bash,Skill`), the `stream-json`
transcript, a fixed `PATH`, and a fresh home per session; and it allowed `Bash` whole with a
deny list of package runners, fetchers and `git commit`/`push`, so every multi-line `toki
answer` ran (the rerun's prefix allow-list denied them in 7 of 12 sessions, and one
finding went unanswered). Two new ones for the next copy: a deny list by prefix denies a
compound command whole, so no session could run the tests (a sandbox with no network would
let them); and a background `toki check`'s output reaches the session in a notification
that the `stream-json` transcript does not hold, so a collector must read the background
task's output file, as that check's `driver/collect.sh` does.

## Experiment data directories keyed by every config field

- **Added:** 2026-11-24
- **Trigger to act:** an experiment has to re-index and re-embed its target although no
  setting that shapes the index changed.

`experiments.runner.data_dir` hashes the whole config, so a change to any field gives a new
directory, with a new index and transform. The vector cache is inside the directory, so the
new one embeds everything again too. Keying the index and transform on the fields of stages
1–6 would let arms that differ only downstream share an index. Adding or removing a `Config`
field has the same effect on every existing directory: the four `sweep_*` fields
(2026-11-30) changed every digest, and so did removing `windows_enabled` and
`window_threshold` (ADR-0016, 2026-12-03), adding `embedding_instruction` (2026-12-08) and
removing the judge's fields ([ADR-0027](./decisions/0027-findings-are-facts-and-the-caller-decides.md), 2026-12-14).

## Experiments prune index builds without the repository lock

- **Added:** 2026-12-06
- **Trigger to act:** an experiment and a toki command use one data directory, or the next
  change to `pipeline.build_index`'s signature.

`pipeline.build_index` prunes old builds by default (`prune=True`). The commands prune only
under the data directory's lock and only when no other run holds it
([ADR-0040](./decisions/0040-index-builds-the-vector-cache-and-the-embedder-identity.md), decision 11), but the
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

A second case (2026-12-27, the
[CPU model cut](../experiments/logs/2026-12-27-phase1-cpu-model-cut.md),
[pull request #117](https://github.com/redazzo/toki/pull/117)): the entry's head was hashed
before the runs but not committed, and a backlog entry's name in it was then corrected, so
the hash matched no committed text until the review asked for the hashed text to be kept
beside it. The helper could commit, or at least save, the head when it hashes it.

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

- **Added:** 2026-11-22 (updated 2026-12-14, after the judge's removal)
- **Trigger to act:** a caller or a trial reads a merged finding's cosine as lower than a
  pair in its group, or the next change to the findings schema.

Stage 8 gives a merged finding the scores of its widest pair (`merge_emit._best`), usually
the function-level one, so a group whose block pair scored 0.92 can carry the function
pair's 0.70. With no judge, the cosine is one of the two facts a finding gives ([ADR-0035](./decisions/0035-findings-are-facts-and-the-caller-decides-each-one.md),
decision 2), so printing the lower one understates how alike the code is. The E4 runner
ranks by each finding's own cosine (`rank_cosine`) and meets the same thing. Recording the
group's best cosine on the `Finding` (a new field, so a findings-schema change) would fix
both. Stage 8 also keeps only the widest pair's ranges when it merges (F9), so a second,
separate matching region in the same function is lost.

## A precision ground truth for the re-implementation sets

- **Added:** 2026-11-22
- **Trigger to act:** the next experiment whose decision turns on precision against the 80%
  target (the phase-1 thresholds, S18). E1 (S16) did not: every judged arm was above
  the target, so it was left unbuilt (D31). E2 (S17) was a trigger and left it unbuilt too:
  its precision split turned on one to three flags, but arm (b) also lost hits and
  localisation, so a precision gain of a flag or two at lower recall would not have counted
  as an improvement (a judgement; E2 log, "Decision"). S18b's threshold did not turn on precision either
  (no cut below 0.65 drops a wrong flag), so phase 1's audited sample (N1; a person's or an
  agent panel's, or both, ADR-0041) is now the trigger. S18b's judge check found both models keep flagging sibling pairs a reader would
  call duplicates (`jwt`/`jwk`, `stream`/`streamSSE`).

The re-implementation sets name only the seed as the original, so a flag on a real
duplicate of the seed's sibling counts as wrong, and precision is a lower bound (S13b
baseline). With 30-case samples and that bound, E4's precision split between arms was within
noise. Hand-label the wrong flags of each run, or extend the cases' ground truth to
list other true duplicates, so experiments can read precision against the target. (Since
[ADR-0027](./decisions/0027-findings-are-facts-and-the-caller-decides.md) the runner flags every finding, so its precision is that of the search and
the proofs; N1's targets for the caller's decisions are [another
entry](#nothing-measures-the-callers-decisions).)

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
- **Trigger to act:** an audit of phase 1 logs or a trial shows a pair the user decided to
  keep raised again run after run, or agents acting alone is planned (met 2026-12-26:
  [ADR-0044](./decisions/0044-the-driving-model-decides-and-acts-on-findings-without-asking.md)).

F10 keeps pairs a person decided to keep, and pairs reverted or failing tests twice, from
being raised again. `suppress` (`src/toki/stages/suppress.py`) reads the list and
`Store.add_suppression` can write it, but nothing in `src/` calls it. Until [ADR-0027](./decisions/0027-findings-are-facts-and-the-caller-decides.md)
the verdict cache stood in for it (an `intentional` verdict was remembered until either
unit's code changed); now nothing does, so a pair answered `keep` is shown again on every
check that touches it. `toki answer` records the answer but writes no entry. A writer must
store a proven pair's entry keyed on the two units' location ids and without vectors
(ADR-0036, decision 10; `Pair.key`, `Suppression.new_location`), so one entry does not cover
the whole bucket.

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
width, other code) is applied silently. `Config.__post_init__` refuses alignment with a hosted model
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
- **Trigger to act:** the number of findings a caller reads, or localisation, becomes the
  limit in phase 1 or a trial, or alignment is re-tested.

Deslop compares token 5-grams of normalised code with MinHash (Jaccard)
([the Deslop notes](./backlog/deslop-ideas.md)). E1 found normalised code cost embedding
recall, but a Jaccard score is a different signal: high for edited copies, low for
re-implementations. Two uses: a high-Jaccard pair is an edited copy, a fact a finding could
state beside its cosine, and shared shingles say which statements match, which alignment was meant to do
(E2 left it off). Test as an extra score logged beside the cosine before any rule reads it.

**Worth.** Uncertain. It adds a signal and a threshold to tune, and nothing yet shows the
cosine plus hash proof falls short where it would help. Worth an experiment only once one of
the triggers fires.

## Per-function coverage

- **Added:** 2026-11-24
- **Trigger to act:** a finding needs to say whether a unit is tested, or the spec's F13 is
  planned.

F13 (per-function test coverage as a signal) was out of scope for phase 0. Nothing reads
coverage data today; it would enter through a new port and an adapter for the coverage
format.

## Choose the module map setting from phase 1

- **Added:** 2026-11-27
- **Trigger to act:** phase 1 report-only runs, or a trial, on a target with a workspace
  monorepo or an override file.

The module map is built ([record](./records/2026/2026-11-27-module-map/README.md); how it
works: [pipeline reference](./reference/diff-check-pipeline.md#modules-derived-from-workspace-manifests))
but every shipped config keeps `module_map = "fallback"`: no evidence has chosen it. Under
[ADR-0038](./decisions/0038-a-module-map-from-the-repositorys-declarations-gives-stage-8-facts.md) (decision 5) the map gives facts only: where each unit sits, which a
finding's `company:` counts in modules, and whether both sides may import the unit
`existing` names. Run with `module_map = "repository"`, count the findings whose company
modules or `existing` differ from the fallback's, and have someone who knows the repository
read a sample of each kind. Two questions from the PR #24 review to settle at the same time:
the map is read at `head`, so a diff that edits the override or a manifest changes its own
facts (intended, or flag it in the output?); and a strict module forbids reuse of every
`dir:` file, which `depends_on` cannot name (keep, or give `unknown`?). Turn it on in a new
config version, with an experiment log entry, when the differences are right.

First use on a real monorepo, outside phase 1 (2026-12-09,
[TanStack Query trial](./records/2026/2026-12-09-tanstack-query-trial/README.md)): from
`pnpm-workspace.yaml` the map read 205 modules (28 packages, examples and integrations) in
0.61 s. 26 of the 28 packages got entry files, through a `@tanstack/custom-condition` export
leaf naming `src/index.ts`; angular-query-persist-client has only `build/` leaves, outside its
tsconfig's `outDir`, so its surface is `unread`, and query-codemods declares no entry.

<a id="public-surface-gaps-imported-names-and-path-aliases"></a>

## The module map's public surface feeds only its digest

- **Added:** 2026-12-14
- **Trigger to act:** the next change to the module map.

Since [ADR-0027](./decisions/0027-findings-are-facts-and-the-caller-decides.md) removed `public_api` and `dependency` ([ADR-0038](./decisions/0038-a-module-map-from-the-repositorys-declarations-gives-stage-8-facts.md), decision 5, keeps the map to facts), nothing reads the
public surface the map builds (`pipeline.with_public_surfaces`, `resolve_public`,
`FileExports`, `Parser.exports`, `ModuleMap.is_public`, `open_to_both`, `is_strict`) but the
map's digest ([known gaps](./reference/diff-check-pipeline.md#known-gaps-and-concerns)). It
still costs a check its reads: each entry file and barrel, one `git show` each, and a parse
(about 0.8 s on 100-package fixtures). Remove it, with the parser's `exports` and its tests,
or keep it for a fact a finding will give (whether `existing` is exported, say). Its known
gaps (a bare specifier, a tsconfig `paths` alias, a wildcard `exports` leaf and an exported
namespace make a surface `partial`) matter only if it is kept. (This entry replaces *Public
surface gaps: imported names and path aliases*.)

## Nx project tags as a module map source

- **Added:** 2026-11-27
- **Trigger to act:** a target repository declares its boundaries in Nx `project.json`
  `tags` with constraints in a JSON ESLint config, and its maintainers will not write the
  same rules in `.toki/modules.toml`.

Only the override makes a dependency `forbidden` today. Nx tags with JSON ESLint constraints
are a declaration that could be read without running JavaScript
([design 2.2](./records/2026/2026-11-27-module-map/design.md)). JavaScript configs
(`eslint.config.js`, `.dependency-cruiser.js`, `nx.json` plugins) stay out (ADR-0038, decision 2).

## Keep untouched nested units searchable when their enclosing unit changes

- **Added:** 2026-11-21
- **Trigger to act:** E2 or S18 shows a missed duplicate of an inner function or block
  whose enclosing unit the same diff changed, or recall work in phase 1.

`map_units._gone_or_changed` (`src/toki/stages/map_units.py`) excludes every base
unit nested in a changed unit, so a head unit cannot match its own base copy. An untouched
nested unit has no head copy among the diff units, so other new code cannot match it for
that check (a recall cost, accepted under N1). The more general fix: keep those units in
the index and, in `search`, drop a stored hit only when it lies inside the query's own
base location (`Unit.base_place`).

## The experiment harness after the Python check

- **Added:** 2026-12-07
- **Trigger to act:** `experiments/partial_clones.py` next changes, a new TypeScript partial
  set, a retrieval run's recall@1 or MRR read under hash proof, or `align_grid` run under
  hash proof.

Three faults in the experiment harness. The
[Python threshold check](../experiments/logs/2026-12-07-phase1-python-thresholds.md) found the
indent one and left it alone, because its pre-registration froze its scripts by hash; the
review of the [instruction experiment](../experiments/logs/2026-12-07-e4-embedding-instruction.md)
found the rank one and the readers' one.

- **The retrieval rank ignores proof.** `runner.CaseResult.rank` sorts flags by
  `rank_cosine` alone, and a proven flag whose units are hash-only has no cosine, so it ranks
  last (`rank_cosine` 0): recall@1 and MRR undercount the pairs hash proof is surest of. The
  instruction experiment ranks proven first, then by cosine (`instruction_check.top_right`).
  Ranking the runner the same way changes its recall@k and MRR under hash proof, so it needs
  its own decision. At least, write such a flag's `rank_cosine` as `null` and count those
  flags in the run's metrics, so a reader of recall@1 or MRR sees how many had no cosine.
- **Readers of captured pairs still need a cosine.** `align_grid.captured_run` returns a
  proven pair with no cosine, but `align_grid.select` reads `Scores.cosine`, which raises
  for such a pair. It runs without hash proof today; before it runs under v2 or later, read
  `embedding_cosine` and handle `None`.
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
- **Trigger to act:** a phase 1 target needs a language beyond TypeScript and Python.

Deslop (MIT, 11 languages including TypeScript) runs locally and has
`deslop --diff <file> --only-changed`: it analyses the whole tree and reports clusters that
touch the diff, close to toki's job for copies and near-copies. toki would keep the
embedding search for re-implementations, which Deslop does not aim at. It needs a
port and an adapter around a Rust binary, and a new ADR. It runs with no network by default,
so N5 is not at issue. See [the Deslop notes](./backlog/deslop-ideas.md).

**Worth.** Low now. It duplicates what the hash entry would build inside toki,
adds a binary dependency with its own release cycle, and its output (clusters with their own
classes) would need mapping onto toki's pairs. Its pull grows with languages:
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

<a id="re-check-p5-against-p4"></a>
<a id="the-judge-prompts-p1-to-p5-still-describe-consolidate_cluster"></a>
<a id="phase-0-experiment-scripts-no-longer-find-their-judged-stores"></a>
<a id="sweep_judgepy-prints-verdicts-while-hand-reads-must-be-blind"></a>
<a id="a-cached-verdicts-text-quotes-a-units-old-line-numbers"></a>
<a id="marked-lines-make-the-judge-name-fixes-that-were-never-missed"></a>
<a id="ask-the-judge-for-ranges-when-alignment-is-on"></a>

## Experiment scripts keep judge-era names

- **Added:** 2026-12-14
- **Trigger to act:** `experiments/sweep.py` or `experiments/instruction_check.py` next
  changes, with a new log entry.

`experiments/sweep.py`'s `judged_pairs` and `instruction_check`'s "the sweep's rule would
judge" keep the names they had while a judge read the pairs, though nothing judges them now
([ADR-0027](./decisions/0027-findings-are-facts-and-the-caller-decides.md)). Logged entries cite those names and pin the scripts by hash, so rename them
only with a new entry that records the hash change (`experiments/README.md`). The entries on
the judge's prompts, its cache and its scripts (re-checking `p5` against `p4`, `consolidate_cluster`
in `p1` to `p5`, a cached verdict quoting old lines, marked lines in `p7`, ranges asked of the
judge under alignment, `sweep_judge.py`'s printed verdicts, the phase 0 judged stores) were
closed by ADR-0027; the code is at tag `judge-final`.

## Type-check `tests/` and put `experiments/` under the import contracts

- **Added:** 2026-11-24
- **Trigger to act:** the next change to `scripts/check`'s type-check, or a bug a type
  check of the tests would have caught.

`scripts/check` runs `mypy src experiments`; `mypy tests` reports 29 errors in 5 files
(2026-11-24), mostly missing annotations and implicit re-exports. The import-linter
contracts cover only the package, so `experiments/` is checked by review alone (ADR-0033, decision 5,
allows it to import anything). Smaller duplication found on the way: the scripted
`subprocess.run` CLI fake is copied in three test modules (a shared one in `tests/fakes/`
would do).

## Cached vectors are never evicted

- **Added:** 2026-11-25
- **Trigger to act:** a data directory's store grows past what its owner accepts.

The vector cache (the `vectors` table of `store.sqlite`) keeps every piece it was ever given
([ADR-0040](./decisions/0040-index-builds-the-vector-cache-and-the-embedder-identity.md), decision 4): about 4 MB for a fresh
hono under `src/toki/configs/v1.toml`, growing with changed code. An identity no longer used (another
model, revision, dtype or device) keeps its vectors too. Removed rows free space for reuse
inside the file but do not shrink it.

<a id="cached-verdicts-are-never-evicted"></a>

### The store's `verdicts` table is unused

- **Added:** 2026-12-14
- **Trigger to act:** the next `SCHEMA_VERSION` bump of the sqlite store.

The verdict cache went with the judge ([ADR-0027](./decisions/0027-findings-are-facts-and-the-caller-decides.md)): nothing has read or written the
`verdicts` table of `store.sqlite` since the sweep stopped judging, and the `Store` port no
longer has its methods. The table was left in place, with no `SCHEMA_VERSION` bump, so that
existing homes keep their indexes rather than re-embedding; old rows stay on disk. Drop it
with the next schema change, which rebuilds homes anyway. (This entry replaces *Cached
verdicts are never evicted*.)

### The store's refusal does not say that deleting it loses the suppression list

- **Added:** 2026-12-20
- **Trigger to act:** the next `SCHEMA_VERSION` bump of the sqlite store, when people first
  meet the refusal.

A store of another schema is refused with a message that says what deleting it loses
([ADR-0040](./decisions/0040-index-builds-the-vector-cache-and-the-embedder-identity.md),
decision 12): `sqlite_store._refusal` says it loses "what it saved, the code it embedded and
the records of its indexes and runs" (reworded 2026-12-20), but does not name the
`suppressions` table, the suppression list, which nothing writes yet. Name it in
the message (a change in what a person reads, so the user's choice), and in its test.

### Builds of unused config versions are never pruned

- **Added:** 2026-11-25
- **Trigger to act:** a data directory's size matters to its owner.

`old_builds` (`pipeline.py`) keeps the builds of 5 commits for each config version, including
versions no longer used. The way to drop them now is to delete the data directory, which also
loses its suppression list and event log.

## `Embedder.identity` leaves out the library and GPU

- **Added:** 2026-11-25
- **Trigger to act:** a data directory is moved between machines, or torch is upgraded under
  one.

The identity covers the model, revision, dtype, device, how a text is fed and pooled, and the
instruction a config puts in front of it, but not the torch, transformers or CUDA version or the GPU model. If one of those moves the
vectors, cached ones from before are reused beside new ones. How far they move is unmeasured.

### A model changed behind a hosted service's name

- **Added:** 2026-11-25
- **Trigger to act:** a hosted service (OpenRouter, any other a config names) changes
  a model under the same name, or a data directory outlives one.

An API pins no revision, so `OpenAICompatibleEmbedder.identity` is the service's label, the
model name and the token limit, and vectors from before a change would be reused. Pin
a revision where a service offers one, or detect the change.

### Host drift on OpenRouter

- **Added:** 2026-12-19
- **Trigger to act:** a hosted open-weight model is used for a repository's index, or
  findings flip between runs under one.

OpenRouter serves one model from several hosts, and toki sends no `provider` object
([ADR-0034](./decisions/0034-code-goes-only-where-the-person-running-it-names.md), decision 3, and [ADR-0040](./decisions/0040-index-builds-the-vector-cache-and-the-embedder-identity.md), decision 1), so one build
or check may mix hosts, and an index built on one may be searched with vectors from another.
The [smoke run](../experiments/logs/2026-12-19-baseline-openrouter-smoke.md) sent 20 texts
to each of `qwen/qwen3-embedding-8b`'s three hosts: the two bf16 hosts agreed to 3e-4 cosine,
the third differed from both by up to 0.010 (mean about 0.996), the size of the margin v4's
cut rested on (0.014). One model, 20 texts, one day. Two ways out: log the reply's `provider`
field with each build, so drift can at least be seen; or let a config pin a provider (and put
it in the identity). Either sends or keys something the adapter does not send or the identity does not name, so it
needs a new ADR first.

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

## `toki` is taken on PyPI

- **Added:** 2026-12-05
- **Trigger to act:** someone wants to publish the package, or install it other than from
  source.

An unrelated project holds `toki` on PyPI.
[ADR-0039](./decisions/0039-the-command-line-and-the-files-it-reads-and-writes-in-a-repository.md) (decision 10) keeps the name because toki
is installed from source, not published. Publishing needs another distribution name (the import package can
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

## Tests that still spell out the repository and options `CliRepo` gives

- **Added:** 2026-12-23
- **Trigger to act:** the options every everyday command takes change (`-C`, `--home`,
  `--config`), or the next edit to the `setup` fixture in `tests/test_cli.py`.

`tests/fixtures/cli_repo.py` (`CliRepo`) holds the repository, home and config file that five
test modules built by hand. `tests/test_cli.py:39` still builds its own as a dict, about 65
uses of which would change. Nine calls in `tests/test_check.py` and `tests/test_status.py`
spell out `-C` and `--home` because they leave out `--config`, which a `CliRepo` made with a
config always passes: a per-call choice in `CliRepo.args` would cover them.
`tests/test_messages.py`, `tests/test_repo_config.py` and `tests/test_sweep_pipeline.py` spell
them out too, some on repositories that `CliRepo` would not suit.

## `test_cli.py`'s help test leaves out `status` and `setup`

- **Added:** 2026-12-27
- **Trigger to act:** a command is added, or a command's help or exit codes change.

`test_help_lists_exit_codes_and_examples_and_no_adr` in `tests/test_cli.py` has its own list of
commands, without `status` and `setup`, so nothing checks that their help ends with examples and
exit codes. It also runs `--help` by hand, as `_help` in `tests/test_messages.py` does, but
asserts the exit code too. Move `_help` (with that assert) and `_COMMANDS` to `tests/fixtures/`,
use both in the two files, and fix what the two new cases show.
