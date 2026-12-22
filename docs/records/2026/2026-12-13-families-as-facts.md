---
kind: record
date: 2026-12-13
status: current
---

# Families of copies as facts in `toki check`: built, measured, removed; the family rule ships alone

**Date:** 2026-12-13 · **Status:** done (pull request #87, merged with a merge commit so
that `6aeef42` and `28fe6a7` stay in `main`'s history)
**Design:** [the abstractions design](../../backlog/abstractions-design.md), its build plan
for stages 4 and 5, reviewed in pull request #86 and approved on 2026-12-13. **Before it:**
[Abstractions stages 3 and 2](./2026-12-12-abstractions-stages-3-and-2.md).

toki judges one pair at a time, so a family of copies (sync and async twins, one adapter per
platform, framework mirrors) reaches the calling agent as unrelated pair findings, and the
instruction text forbids it to look past the pair.
[ADR-0025](../../decisions/0025-families-are-facts-for-the-caller.md) has toki state facts
about the family (its members by mirrored path and by co-change, the commits that changed
them, the holes) and lets the agent propose an abstraction with the user's yes. The user
asked for it to be built, measured, and then tried on hono, TanStack Query and redis-py
again. The work ran as one autopilot effort of eight sessions, overnight.

The stage failed its measurement, and after the overnight run the user decided, from
earlier sessions in which the calling model spotted likely abstractions in the report
itself, that toki should compute no families: [ADR-0026](../../decisions/0026-the-caller-finds-families-in-the-findings.md) supersedes ADR-0025, the stage was
removed, and the instruction text's family rule ships on its own ([Removed, and the family
rule](#removed-and-the-family-rule)). How it works now: the family rule in
`src/toki/instructions.md`. The measurement is in [its log
entry](../../../experiments/logs/2026-12-13-abstractions-families.md). This record holds
what was built, in what order, what was decided on the way, and what was removed.

## What was built

All on `feat/families-build`, merged through pull request #87.

| Step | What |
|---|---|
| S1 | ADR-0025's decision 1 and its N2 consequence reworded from "delivered" to "shown" findings (under `v5` none is delivered), then accepted (B1); the spec, the pipeline reference and two code comments keep `consolidate_cluster` reserved, given to no judge |
| S2 | The `Repo` port reads history: `line_history(rev, path, start, end)` (`LineCommit`s, newest first, through edits and renames), `is_shallow()` and `is_ancestor(ancestor, rev)`; `GitRepo` runs `git log -L`, one `git log --no-walk --name-status`, `rev-parse --is-shallow-repository` and `rev-list`; `FakeRepo` and the fixture's shallow `clone` |
| S3 | The shown rule as one function (`model.is_shown`, used by `commands._shown`); `model/families.py`, pure: `mirror_paths`, `is_bulk`, `history_was_read`, `cochange_files`, `shared_commits`, `families(...)` and the types `Family`, `FamilyMember`, `FamilyCommit`, `Link`, `LinkBasis`; `place_of` takes a `UnitRef` too |
| S4 | `stages/families.py`, `family_facts(...) -> FamilyFacts`: mirrored twins parsed at the base, co-change candidates nearest first and capped, members other than the findings' units read at the base, `budget_left` asked before each history; config `mirror_roots` (overridable) and `cochange_min_commits` 2, `cochange_bulk_files` 30, `cochange_max_candidates` 20; importability as `ModuleMap.importable`, shared with `existing_of` |
| S5 | `pipeline.check` runs the stage after stage 8 in a try of its own, within the time budget: an error or no time keeps the findings and logs a `FamiliesEvent`; `families` and `families_not_computed` in `findings.json` and `toki check --json`; links deduplicated. The text output is unchanged |
| S6 | Stage 4, measured by its pre-registered rule (B5), in two sessions so that the hand read was blind: `experiments/families_found.py`, `experiments/configs/abstractions-families.toml`, the entry and its run folder |
| S7 | Skipped: the family block in the text and the instruction's family rule wait for a measurement that passes |
| S8 | The field re-run of the three trials on the built tool, installed locally (results below) |

Tests: `tests/test_git_repo.py` (a range changed twice, a commit's files, a renamed file, a
`--depth 1` clone), `tests/test_ports.py` (`FakeRepo`'s line history and ancestry),
`tests/test_families.py` (mirror mapping with nested roots, co-change, bulk commits, holes
with the existed-then rule and branch commits, history not read, connected components,
link dedup, the JSON), `tests/test_families_stage.py` (a twin under the floor, a one-file
family, a bulk commit ignored, the candidate cap, a shallow repository, a spent budget), and
`tests/test_pipeline.py`, `tests/test_check.py`, `tests/test_store.py` (a failing or slow
stage keeps every finding; the findings document's keys; the event).

## What stage 4 found

No arm passed B5. Both signals together (M∪C) found 1 of the 4 known families (3 needed)
and 9 of the 18 the trial repeat's reviewers named (60% needed), counted against 7 of the 11
sibling units (a third allowed), and 9 of its 17 groups in the blind hand read were
unrelated (25% allowed). Mirrored paths alone found 1 and 4; co-change alone 0 and 6. Every
unrelated group came from co-change: runs of neighbouring functions in one long file that
share commits but no job, and a function with its callee. Mirrored paths are precise where
the twins share a symbol, but miss one-file families and twins named apart. So stage 5 did
not fire: families stay in the JSON, the text and the instruction text are unchanged, and
ADR-0025 asks for a new ADR on the method. The hand reader also noted real drift in
TanStack Query: preact's `useQueries` lacks the `observer.updateResult()` call after
subscribing that `useBaseQuery` has.

## The field re-run

With the built tool installed locally (it still reports 0.5.0), the 2026-12-12 sessions'
work was checked again, plain and with B5's mirror roots: the same findings as before
(hono one, TanStack Query none, redis-py one), with the family step taking 0.6 to 1.1 s.
redis-py's finding got one family, five bloom-filter `__init__`s linked by co-change, a real
family whose seven holes are per-module command-table edits, not drift. hono's known
mirrored `createResult` family was not found: its aws-lambda copy is a class method and its
lambda-edge copy a module function, so the symbols differ, and the co-change cap was spent
in the unit's own file.

Four new headless sessions then worked open issues in new worktrees, one at a time. hono
#5720 was fixed in documentation and gave toki nothing to check. hono #5719's fix re-wrote
compress's `selectEncoding` rule inside `serveStatic` in 4 statements, under the floors: toki
judged no pair, and the session found the copy and its earlier drift itself. TanStack Query
#12729 touched only units under the floors. redis-py #4739 gave 13 findings, all decided
`keep` with `git log -L` evidence and recorded with `toki answer --agent`, and 7 families:
every one of the 7 mirror links joined a real sync and async pair, while most of the 98
co-change links joined unrelated methods of one class (one family had 35 members). The
family step took 27.5 s of an 802 s first run, the rest mostly the judge's. The
session's own drift evidence (the cluster transaction path's callback tables and block-time
read) argues against a plain `keep` on two findings; the answers are the user's.

Three checks run at once failed open on GPU memory, with a message that calls it a bug.

## Removed, and the family rule

After the morning read, on the user's yes ([ADR-0026](../../decisions/0026-the-caller-finds-families-in-the-findings.md)):

- **The families stage is removed**, with what only it used: `model/families.py`,
  `stages/families.py`, the pipeline step, `families` and `families_not_computed` in the
  findings document and `--json`, `FamiliesEvent`, `LineCommit` and the `Repo` methods
  `line_history`, `is_shallow` and `is_ancestor`, the config keys `mirror_roots` and
  `cochange_*`, and their tests. Stage 4's runner, `experiments/families_found.py`, went
  with it; its code is in git history (the experiments README names the commit), and its
  log entry, config and run outputs stay.
- **Kept**: `model.is_shown` (the shown rule, used by `commands._shown`),
  `ModuleMap.importable` (used by `existing_of`), and `consolidate_cluster` reserved for no
  judge (ADR-0025's decision 2, restated in ADR-0026).
- **The family rule.** The instruction text's "Judge the pair in the finding. Do not widen it
  to other copies" became: decide each finding on its pair alone; then, under **Families**,
  the agent may propose one abstraction for a family the findings show only when, as for
  a pair, it names the forget-one failure and every member can import the shared code, with
  its members, `git log -L` on each and the members it did not read, siblings left out,
  keeping the copies the default, and no change without the user's yes (tightened in
  answer to #87's review). This repository's
  `CLAUDE.md` section carries the same text.

## The trials under the family rule

With the stage removed and the family rule in the instruction text, toki was installed from
this branch and `toki setup` refreshed each trial clone's section. One headless session per
project worked an open issue chosen to land on a known family, in a new worktree, one at a
time; the prompt did not mention families.

- **redis-py #4702** (asyncio `Lock.acquire` cancelled after its `SET` ran): the fix went in
  `redis/asyncio/lock.py` only, with four tests (the issue's proxy repro among them). One
  finding, async against sync `Lock.acquire`, decided `keep` with `git log -L` evidence on
  both sides (cluster-encoder changes reached each side at different times, both now
  covered) and recorded; the session named the family as just the sync and async pair and
  proposed no abstraction, and said why the sync side needs no change.
- **hono #5715** (the DOM renderer drops a string `formAction`): the fix was a few lines in
  the DOM's `formActionableElement`; toki checked it and found no pair, so the rule had
  nothing to act on.
- **TanStack Query #10145** (`HydrationBoundary` skips a query a parent `useQuery` left
  pending): the fix had to be made identically in react's and preact's `HydrationBoundary`,
  plus core `hydrate()`. One finding, the two boundaries with a proven verbatim run, decided
  `extract`, proposed as a follow-up and not done: the session named the forget-one failure
  (preact SSR would refetch; its new tests fail without the twin fix), checked the history
  (the one earlier change touched both), named where a shared helper could live
  (`query-core`, at the cost of a public export), and said the family has no third member.

The user answered both: redis-py's right / keep, TanStack Query's right / extract. In each
session the agent read the pair's family itself, kept the copies by default where sharing
could not work, and proposed sharing only with the failure named, as the rule asks. Each
finding was a two-member pair, and the sessions said so, so the trials show the rule does no
harm on a single pair; none tested a family of three or more, the case the rule is for (the
redis-py #4739 diff, with its 13 findings, would).

## Decisions taken along the way

The plan's decisions B1 to B8 were approved with it. Those taken overnight, as the
conservative option:

- **A third `Repo` method, `is_ancestor`.** The hole rule ("the member existed then") and
  branch commits need ancestry, which a history's parents alone cannot give.
- **History not read** is a shallow clone, an empty history, or one whose oldest commit
  renamed the unit's file, as the plan says; a unit born whole in its oldest commit has its
  history read. Git follows moves even with edits, so the case left open is small.
- **A bulk commit (over 30 files) makes no hole**, not only no co-change: a formatter or a
  release touching some members is no evidence of drift (N1).
- **Families are the links' connected components, one member a place**, so a unit at the
  head and its base copy are one member and a finding's two sides share one family.
- **Co-change candidates are the base's units of the seed's level, never dropped ones
  (tests, generated code), nearest first in the seed's own file**, then line order in the
  others, capped at 20. Line order alone would spend the cap at the top of a long file.
- **The stage takes `budget_left`, a callable**, asked before each history, so it reads no
  clock and the lowest-ranked findings lose their families first.
- **A failure of the stage logs a `FamiliesEvent`, not a `FailureEvent`**, since the check
  did not fail open; `families_not_computed` keeps the reason with the ids it covers.
- **Stage 4's hand read by a separate reader** shown only the pooled groups without arms;
  C1 and MC1 (one shared commit, reported only) were not read.
- **The field re-run's mirror roots appended to each clone's config for one run** and
  restored byte for byte; sessions one at a time; a second hono session when the first
  tested nothing.

## Changes from the plan

- S7 (the family block and the instruction's family rule) was skipped by the plan's own
  rule, since stage 4 failed B5. The family rule then shipped without the block, and the
  stage was removed (ADR-0026).
- S6 ran as two sessions to keep the hand read blind.
- In place of an ADR that revisits how families are found, ADR-0026 leaves them to the
  calling agent.

## What is left

- Families computed by toki again, if agents miss the ones the findings show — [backlog
  entry](../../backlog.md#families-computed-by-toki-if-agents-miss-the-ones-the-findings-show)
- The old judge prompts' `consolidate_cluster` line — [backlog
  entry](../../backlog.md#the-judge-prompts-p1-to-p5-still-describe-consolidate_cluster)
- The GPU-memory failure worded as a bug — done on 2026-12-20: the message now says the
  embedding model ran out of memory, and to run one check at a time
- Short re-writes under the floors, again seen in the field — [backlog
  entry](../../backlog.md#f4-drops-short-re-implementations)
- The user's answers to the redis-py session's 13 findings, and putting toki 0.5.0 back if
  this is not released (`uv tool install --force git+https://github.com/redazzo/toki@v0.5.0`).
