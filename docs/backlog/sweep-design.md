---
kind: reference
status: current
updated: 2026-12-20
---

# The full-repo sweep — how to find duplication that is already there, and at what size

**Status:** open; step 1, the experiment, is done and failed its rule (section 3); a smaller
step 2, a report-only sweep of copies and near-copies, is built
([ADR-0015](../decisions/0015-report-only-sweep-for-copies-and-near-copies.md);
[record](../records/2026/2026-11-30-sweep-step2.md)) and has run once on hono. This design
was written for a sweep whose groups a judge read; since [ADR-0027](../decisions/0027-findings-are-facts-and-the-caller-decides.md) (decisions 8 to 13)
nothing judges a group, and the sweep reports every group left after deliberate copies and
the suppression list. Its judge parts below are history.
**Symptom:** toki checks a diff. Duplication already in a repository, and equivalent
abstractions larger than one function, stay unseen (spec F11).

---

## 1. What the investigation found

Everything measured here comes from one read-only pass over the first-use trial's index
(config `v1`, 673 functions and 1,022 blocks; no model and no judge call), made with throwaway
scripts that were not kept. It is one private repository and no experiment log, so no setting
may cite these figures: step 1 measures them again. Files and functions of that repository
are described, not named.

*Stage* on this page always means a pipeline stage; the build is in *steps* (section 3).

### A sweep is not a check with a bigger diff

| Measure | Functions | Blocks |
|---|---|---|
| Pairs the check's rule would judge (top 10, cosine at least 0.65) | 1,962 | 2,195 |
| Pairs at cosine at least 0.85 | 81 | 159 |
| Groups with equal normalised fingerprints | 8 (16 units) | 61 (205 units, 455 pairs) |
| Largest group when units are linked by cosine at least 0.75 | 199 units | 157 units |

- **Judging every pair is waste.** About 4,150 pairs at the trial's 4.5 s a judge call is some
  5 hours, and the trial's judge called 325 of 330 pairs in this cosine range `not_similar`
  ([first-use record](../records/2026/2026-11-25-first-use-with-yotamake.md)).
- **Cosine alone cannot make a group.** Linking neighbours at 0.75 chains 199 functions into
  one group. At 0.85 the largest group has 7 functions.
- **Some copies need no judge to be found.** Units already carry a normalised fingerprint
  (`model/fingerprint.py`). The groups were not read; many block groups will be short idioms.
- **The index holds code that is not the product:** 15 functions under `docs/` and `tmp/`. A
  sweep needs a scope.

### Files that match function for function

Each pair of files with at least three functions had its functions paired off one to one,
best cosine first, counting a match at 0.6 or more (matching is one to one, so with the cut of
four matches below, a file needs four functions in effect). Each match is too weak to judge alone.
How often chance gives four such matches is not known: a random pair of functions reaches 0.6
2.2% of the time, but the matching takes the best of every cross pair of two files (two files
of 10 functions give 100 pairs, about 2.2 at 0.6 by chance), and functions in one repository
are not independent (see the shared-vocabulary row below, and the roles fact in section 2).
Step 1 measures a baseline for this statistic, on shuffled or random file pairs.

- 18 of 3,741 file pairs had at least four matches covering at least 60% of the smaller file.
- 16 of the 18 hold no function pair at 0.85 or more, the proposed near-copy cut. They are
  candidates, not findings: the check's own rule judges at 0.65, so a pair search at that rule
  would likely judge some of them, and most turn out not to be duplication (below).
- One file is in 6 of the 18 pairs and another in 5.

The 18 pairs by kind, from reading the code:

| Kind | Pairs | What it is | How it was told |
|---|---|---|---|
| Parallel family | 3 | Three sibling handler files, one per entity, with the same steps | One pair read in full; two by names and cosines of 0.73 to 0.88 |
| Twin wrappers | 1 | Two wrappers of one outside service, in the client and in a worker | Read in full |
| Mirror | 4 | The client's call and the server's handler for one operation | Two read in part; two by names |
| Caller and callee | 4 | One file imports the other | An import check; one read in full |
| Shared vocabulary | 6 | The same domain words or the same role (all handlers look alike) | One read in part; the rest by names |

So about 4 of 18 are a duplicated abstraction, and three of those four hold no pair above the
proposed cut. That is four cases on one repository. What the reading showed:

- **The family shares steps, not a shape.** The same "parse the body or answer 400" block is in
  four handlers, and "check the row exists and is the user's, or answer 404" repeats. Each
  handler also has much logic of its own, so one generic handler would be premature. The thing
  to extract is a block.
- **The twins are equal in role, not clearly worth merging.** One uses the user's sign-in and
  throws; the other uses an API key and returns result values.
- **A mirror has nothing to merge.** It is a contract with two sides.
- **No container-level consolidation was seen.** What matching containers showed is where to
  look for blocks worth extracting, not two containers worth merging.
- **Two signals stayed unproven.** A crude check for string literals shared by matched
  functions found nothing useful. Whether matched names differ by one consistent swap (one
  entity's name for another's) was not tested.

## 2. The design

Agreed with the user on 2026-11-29: the first step is an experiment; matching containers by
their parts is its headline, over the copy and near-copy layers; matching by purpose
[waits](../backlog.md#match-abstractions-by-purpose-not-by-parts); the facts below are what
is pluggable; and the first source of platform facts is a declared file that a model drafts.
Settled for step 2 by
[ADR-0015](../decisions/0015-report-only-sweep-for-copies-and-near-copies.md) (2026-11-30):
the output is a ranked, report-only list of groups for a person or a session, and writes
nothing to the suppression list (the spec's open question on who consumes sweep findings);
statement windows stay out of the first version.

### Layers

1. **Copies.** Group units with equal fingerprints, with no model. The fingerprint abstracts
   identifiers and literals, so members of a group can still call different functions, and a
   group is judged like any candidate group (below), not by one call. (Since ADR-0027 no
   group is judged; see [Prove copies by normalised hash](../backlog.md#prove-copies-by-normalised-hash),
   which this layer inherits.)
2. **Near-copies.** Pairs in each other's top 10 above a high cut, about 0.85.
3. **Containers.** Classes, files and directories whose parts pair off. This is stage 6's
   alignment one level up, and it repeats: five of the 18 pairs lie between one client package
   and one worker.
4. **The grey band is sampled, not swept.** A random sample between 0.65 and the cut measures
   what the cut misses.

### Rules that hold across the layers

- **Groups come from judged pairs.** A group is units linked by pairs the judge confirmed, so
  it cannot chain. Inside a candidate group each member is judged against the most central
  one: n − 1 calls.
- **Large findings are reported first, and small ones fold into them.** Two matching files are
  one finding that holds their function pairs; two matching functions hold their block pairs.
- **Containers say where to look, blocks say what to extract.** Inside two files that match,
  the cut for block pairs drops.
- **A file that matches many others is one group,** reported once.
- **The sweep runs to a judge-call budget and can resume.** The queue is ordered by evidence
  and by size; the report says how far down it got. The verdict cache means a later sweep
  judges only pairs whose code changed, provided the choice of `new` (next rule) is stable.
- **Unit pairs keep prompt `p1`.** The system picks which unit plays `new` (the one that is not
  exported, say), so phase 0's precision figures still apply. The pick must be deterministic:
  the verdict cache is keyed in `new`, `match` order (`Pair.verdict_key`; what it holds is in
  the [pipeline reference](../reference/diff-check-pipeline.md), stage 5), so a verdict cached
  by a check is reused only when the sweep picks the same direction.
- **Containers get their own verdicts and prompt.** The kinds in the table above call for
  different actions, and the pair verdicts fit none of them. The judge sees outlines
  (signatures without bodies) and the table of matched parts. A new prompt is a new experiment.

### What is pluggable: facts, not algorithms

About half of the 18 calls above needed knowledge of the language or the platform. The core
stays generic and takes a small fixed set of facts. Each is optional: with none, the sweep runs
on files and cosines and leaves more to the judge, as the module map falls back
([ADR-0038](../decisions/0038-a-module-map-from-the-repositorys-declarations-gives-stage-8-facts.md), decision 6).

| Fact | What it settles |
|---|---|
| Containers: what groups units | What can be matched by its parts |
| Links: which container depends on or calls which | Caller and callee; a mirror across a boundary |
| Roles: handler, component, hook, data access | Likeness a whole role shares, to be discounted |
| Resources: the table, endpoint or queue a unit touches | Twin wrappers |
| Outlines: signatures without bodies | What the judge reads |

Sources, in the order to build them:

1. **The language, behind the `Parser` port,** which already answers per language. Imports,
   containers and outlines go there; so would type declarations as units.
2. **The platform, as declarations in the target repository** beside `.toki/modules.toml`:
   a glob names a role, a pattern captures a resource, a line says one package mirrors
   another. Versioned, reviewable, deterministic.
3. **A model drafts those declarations once,** for the owner to approve, so that framework
   knowledge is data and not an adapter per framework. If toki makes that call, it is a new
   use of a model and needs a port and an ADR that says which code may go to it (N5) first;
   the owner's own coding agent drafting the file needs neither. An adapter in code comes only when
   declarations cannot say something.

The kinds, the judge, the evidence checks and the delivery rule are not pluggable: precision
(N1) rests on them. Roles may need no source at all: the dense groups in the vector space are
probably the roles, so the likeness a role shares might be learned from the index. Unproven;
one arm of the experiment.

## 3. Steps

### Step 1 — done, failed by its rule: the experiment

A logged experiment under `experiments/`, its rule written first, on the trial repository and
one public one. It measures the figures in section 1 again, with the chance baseline, judges
the copy and near-copy layers and a grey-band sample, and judges container candidates. The
container prompt and its verdicts are new, so they are written and fixed before the run, as
the rule is. Each fact is computed crudely and scored on the precision it adds; only a fact
that earns it goes on to step 3.

Gates before the private half of the run:

- **An ADR.** In `experiments/` only `llm.py` sends code to a model, and only public code;
  a private target "needs a new decision first"
  ([ADR-0003](../decisions/0003-experiments-send-public-target-code-to-an-llm.md)).
  [ADR-0014](../decisions/0014-experiments-send-cleared-target-code-to-an-llm.md), accepted
  2026-11-30, is that decision, and supersedes ADR-0003; [ADR-0034](../decisions/0034-code-goes-only-where-the-person-running-it-names.md) superseded it on
  2026-12-20.
- **A log that quotes no private code.** The log is committed and append-only, so it records
  the private dataset snapshot by commit and counts, never by code. The first-use record kept
  its runs outside the repository for the same reason. The public half can be logged in full.

What it also yields: judged pairs from real code for phase 1's audit (N1's gate needs 100
audited findings; the trial gave one), and equal blocks that sit in different functions, a
candidate for the realistic copied-fragment set the two High entries wait on.

**Result (2026-11-30).** Run on hono at `676c8f8` and on the trial repository at a pinned
commit, under one rule ([Question and public half](../../experiments/logs/2026-11-29-sweep-step1.md),
[hono again with roots at any depth](../../experiments/logs/2026-11-30-sweep-step1-hono-rerun.md),
[private half and the Decision](../../experiments/logs/2026-11-30-sweep-step1-private.md),
counts only). Step 1 **fails**, so step 2 is not triggered:

- **Budget:** held (203 and 255 judge calls of 600).
- **Containers:** file matching beats the chance baseline on both repositories, but the
  container prompt `c1` delivered 2 file pairs, neither worth acting on by hand read, and 0
  block findings came through a container (the headline needed 3).
- **Copies and near-copies:** on the trial repository alone they clear 0.8. Pooled with
  hono they do not, because most of hono's delivered copies pair its deprecated core
  adapters with their successor packages, and the hand reads labelled those not worth acting
  on. After the user's [audit](../../experiments/logs/2026-11-30-sweep-step1-audit.md) of all
  64 delivered groups: pooled, copies 20 of 35 and near-copies 22 of 29 (still failing); with
  the deliberate adapter copies left out, 20 of 20 and 22 of 24; the trial repository alone,
  15 of 15 and 13 of 14.
- **Grey band:** 3 of 50 and 1 of 50 worth acting on, so the 0.85 near-copy cut stands.
- **Facts:** no crude fact arm (links, roles, dense regions) earned its place, so step 3 has
  no trigger.

Equal blocks in different functions: 18 on the trial repository, 14 on hono.

### Step 2 — built: a report-only sweep of copies and near-copies

Step 1 did not pass its rule, and the user's audit left it failing, so step 2 as first
designed is not triggered; the container layer has no support and is not built. On
2026-11-30 the user asked instead for a smaller step 2, outside step 1's rule: copies and
near-copies only, report-only, with deliberate copies declared, on the audited figures with
those copies left out. [ADR-0015](../decisions/0015-report-only-sweep-for-copies-and-near-copies.md)
is that decision: a `toki sweep` command, its own judge-call budget, a deliberate-copies
file in the target repository, no pair inside one function, and no precision claim until
100 findings are audited ([ADR-0037](../decisions/0037-a-report-only-sweep-lists-copy-groups-for-a-reader-to-decide.md)
now holds it, without the judge and the precision clause). It is built as `toki sweep`
([guide](../guides/running-a-sweep.md); [record](../records/2026/2026-11-30-sweep-step2.md))
and ran once on hono
([log](../../experiments/logs/2026-11-30-sweep-step2-hono.md)).

Still as designed, and not part of this step: a findings schema that lists several matches
and `consolidate_cluster` (the spec's phase 4). A record of known groups would also let the
check tell old duplication from new
([backlog](../backlog.md#a-small-edit-flags-duplication-that-was-already-there)).

### Step 3 — open: the fact sources

Triggered by a fact earning its place in step 1; none did. Each new port method or declared file needs
an ADR. No plugin mechanism before a second language or platform exists.

## 4. How to tell it worked

Step 1's rule is its own to write. It should fix, before the run: the precision of delivered
groups on a sample read by hand, per layer; the headline, how many block findings worth
extracting are reached through a container match that the copy and near-copy layers miss;
what the grey-band sample says the cut loses; and that the run stayed inside its judge-call
budget.
