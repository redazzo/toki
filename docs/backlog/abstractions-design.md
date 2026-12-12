---
kind: reference
status: current
updated: 2026-12-13
---

# Abstractions — one layer of facts for two questions a pair cannot answer

**Date:** 2026-12-12 · **Status:** open; stage 1 built, stage 3 run (arm (i) unseen, so arm (ii)
not run), stage 2 built (report-only, in the JSON only; read in the trial repeat, its
unplanted positive still to find), stage 4 built and run (no arm passed its rule) and
then removed, stage 5 not run: since [ADR-0026](../decisions/0026-the-caller-finds-families-in-the-findings.md) (2026-12-13) toki computes no families,
and the calling agent finds them in the findings under the instruction's family rule. Use B (2.3) is revised
after the trial repeat: families are found from mirrored paths and co-change and told to the
calling agent, which decides on an abstraction; no judge names one
([ADR-0025](../decisions/0025-families-are-facts-for-the-caller.md), accepted 2026-12-13).
Stages 4 and 5 were planned by the [build plan](#build-plan-for-stages-4-and-5-2026-12-13),
reviewed in pull request #86 and approved on 2026-12-13; stage 4's measurement failed its
rule (B5) on 2026-12-13, so stage 5 did not fire, and ADR-0026 superseded ADR-0025.
**Symptom:** toki judges one pair at a time, so a finding cannot say that a helper already
does the shared job ([the entry on an abstraction that
exists](../backlog.md#point-a-finding-at-the-abstraction-that-already-exists)), nor that the
pair is two of seventy copies of one rule that a decorator, a base class or a generic would
replace ([the entry on a family of
copies](../backlog.md#find-the-abstraction-a-family-of-copies-calls-for)).

---

## 1. What the two entries share, and where they part

Both entries want a finding to see past its two units, and both wait for the same trigger,
the next judge prompt revision. They ask different questions:

| | An abstraction that exists | An abstraction a family calls for |
|---|---|---|
| Question | Is there already a unit that does this job? | Is this one rule written many times? |
| The abstraction | Exists, as a unit in the index | Mostly does not exist yet |
| Scale | One pair and one third unit | Tens of members |
| Wrong today | The judge says `extract_shared` where `reuse_existing` is right | Each pair is low-confidence boilerplate; the pattern is never seen |
| Pays when | A helper exists and both sides may import it | A rule is copied many times, where a missed edit is likeliest |

What they share is one set of facts about a pair's **company**: the other indexed units that
match the pair's common part. Both entries' cheapest option counts it (entry 1's option (c),
entry 2's option (a)); the entries say so. Before ADR-0025 the spec and the code named
where it would go: no judge could answer `consolidate_cluster` before phase 4, for want of
cluster data (`JUDGE_VERDICTS` in `src/toki/model/findings.py`), and the findings schema
held one match, a list of matches to be designed with phase 4. The company was to be that
cluster data. (This framing predates the revision of Use B in 2.3: under ADR-0025, accepted
on 2026-12-13, a family comes from mirrored paths and co-change, not the company, and
`consolidate_cluster` stays reserved, given to no judge.)

Most of it is already computed and thrown away:

- `search` (`src/toki/stages/search.py`, `_matches`) sees every function that shares a
  statement-run hash with a diff function, keeps the nearest as the pair's match, and keeps
  only the bucket's size as `Proof.bucket`. The finding's JSON carries it
  (`{"form": ..., "bucket": n}`); `toki check`'s text does not print it (`cli.py`,
  `_findings`), the judge is not told it (`claude_judge.py`, `proof_line`), and the
  instruction text does not mention it.
- `search` also has each new unit's `top_k` hits at or above `embedding_threshold` and keeps
  one pair per hit; how many hits there were is not kept.
- The sweep's copy layer groups whole units by fingerprint (`group.py`, `_copy_groups`) and
  `Store.runs_by_fingerprint` looks runs up by hash, but nothing groups units by a run they
  share, which is what a family of the recorder's kind has in common: eight lines, not a
  whole function.

Where they part is what is done with the company. The first question needs one more unit
and a check that both sides may import it; the second needs the family's shape, spread and
history. Neither mechanism delivers the other: a neighbour search will not find the
recorder's missing decorator, and anti-unification will not notice a helper that already
does the job. So: one shared layer, two separate uses, and a last step that joins them where a
partial abstraction exists (lit-query's base class holds some of the shared code and leaves
the rest in seven subclasses).

## 2. The design

Three rules hold throughout. **Report-only until measured** (N1): no verdict changes and
the judge reads nothing new until a pre-registered experiment says it helps, as the proof
line was chosen ([ADR-0017](../decisions/0017-prove-copies-by-normalised-hash.md)). **Facts
from what toki has** (N2): the layer reuses the lookups `search` already makes, adds at most
one batched index search per run, and makes no new kind of model call; anti-unification is pure
code. **Stages see only `model/` and `ports/`**: the one new fact that needs the repository's
history goes through the `Repo` port.

### 2.1 The shared layer: a pair's company

A `Company` beside `Proof` in `model/findings.py`, set by `search` and carried by `Pair` and
`Finding` in `toki check`. The sweep builds its pairs in `group` and never runs `search`, so
it gets no company here; the replaced plan's family layer (2.3) would have computed its
own, and the revision plans no family layer in the sweep (ADR-0025 covers `toki check`).

- **Members.** For a proven pair, the functions `Proof.bucket` counts: those, other than the
  new unit, whose runs share the hash the pair was taken from, the largest such bucket when
  equal runs merged (`_matches` in `search.py`). That is not always the bucket of the run the
  judge is told about (`_proof` tells the largest run), so the company names its own run and
  the two may differ. The members include the match and any other function of the same diff,
  as the count does, each marked, so the list and `proof.bucket` always agree. They are kept
  as `UnitRef`s, capped (say 8), with the count beyond the cap.
- **Members of a cosine pair.** The new unit's other hits at or above the cut, less the
  match. `search` cuts to `top_k` hits before the threshold (`_cosine_pairs`), and `top_k`
  is 10 in `Config` and every shipped config, so this count tops out at `top_k - 1`, 9
  (`top_k` in a rare case of two diff units: the findings schema), whatever the family's
  size; at the cap it reads "at least 9". A full count needs a range
  search per finding, past the one batched search per run the rules allow, so it is not built. Only a
  proven pair's company can show a family's size.
- **Spread.** Counts of distinct files and modules (`module_of`, F14) among the members, and
  whether they are methods of sibling classes. The last needs the enclosing class, which the
  parser knows and `Unit` does not carry (`symbol` is a path); it is a `Parser`-port fact,
  the sweep design's first source ([the sweep design](./sweep-design.md#what-is-pluggable-facts-not-algorithms)).
- **Co-change** (entry 2's (e)). How many commits changed two or more members together, and
  how many changed one alone, from the main branch's history. `Repo` has `diff`, `files_at`
  and `read_file` and no log; this adds one method and one git call per finding, so it waits
  for the first experiment to say it is worth the time (N2).

`toki check` prints the company under the finding ("1 of 74 functions with this run, in 2
files and 2 modules" for the recorder; "near 9 or more indexed units" for a cosine pair at
the cap); `toki answer` does not change. The instruction text (`src/toki/instructions.md`)
tells the agent what the line means: a large company says the pair is one of a family,
which the pair rule still judges.

### 2.2 Use A: the abstraction that exists

For a pair, the question is whether a third unit already does the common job and both sides
could call it. Three facts toki has:

1. **Near both.** A unit at or above the cut to the new unit *and* to the match: one of the
   new unit's hits that is also among the hits of one `VectorIndex.search` on the match's
   vector. A proven pair's bucket members are left out: each is one more copy of the run, not
   a helper that does the job, and they are Use B's family. The pair's common part is not searched as a query
   of its own: a run's tokens searched against whole units is the fragment search
   [ADR-0016](../decisions/0016-no-statement-windows.md) removed, so that needs a new ADR
   amending it, with a measurement at the cut, before anyone builds it.
2. **Importable from both.** Decided on the module map directly
   ([ADR-0012](../decisions/0012-module-map-from-repository-declarations.md)), not on the
   finding's `shared_home`, which `dependency_of` fills only for an `extract_shared` verdict
   on a cross-module pair. A candidate in module `m` passes when, for each side's module `s`,
   `m == s` or `ModuleMap.dependency(s, m)` is `allowed`; it fails when either is
   `forbidden`; otherwise it is `unknown` and the finding says so. Under the fallback map
   (F14; Python has no module map yet) every cross-module dependency is `unknown`, so only a
   candidate in the pair's own module can pass outright.
3. **Called by neither.** A unit both sides already call is not a missing abstraction. The
   two units' tokens (`Unit.tokens`) hold their callees' names, so this needs no new fact.

The finding carries `existing: UnitRef | None` and its importability; the text prints "near
both and importable from both: `<unit>`", or "near both, importability unknown: `<unit>`".
The judge is not told it in the first step. Telling it, or letting the delivery rule favour
`reuse_existing` when `existing` is set, changes what the judge reads or how a verdict is
used, so each is an experiment arm (stage 3 does not have the set for it; see stage 2).
Entry 1's option (a), one hop of callees in the judge's request, is a separate prompt arm
with no fact from this layer; it stays in the entry.

**The pair that started entry 1 is a negative, not the test.** `f-b74ca9c0`'s two
experiment scripts look like `pipeline.using_build`, but the backlog decided that pair as
extract: add `loaded_build` to `experiments/common.py`, not `using_build`, which prunes old
builds the experiments' data directories do not expect ("Experiments find, build and load an
index by hand"). `using_build`'s body is two locks, one `find_build` and `make()`, not the
three `pipeline` calls the scripts repeat, which are not a unit and stay unseen. Checked
against the rules above: both scripts are in `dir:experiments`, `pipeline.py` is in `dir:`,
and under the fallback map that dependency is `unknown`. So naming `using_build` here, with
any importability, counts as noise.

### 2.3 Use B: the abstraction a family calls for

**Revised (2026-12-12), decided in
[ADR-0025](../decisions/0025-families-are-facts-for-the-caller.md) (accepted 2026-12-13).** Stage 3 found that most
families have no company, and the [trial
repeat](../../experiments/logs/2026-12-12-judge-prompt-p6-trial-repeat.md) found them
instead in paths and history, and the pair judge least reliable on exactly the calls a
family needs. So toki finds families and states facts about them; the calling agent, with
the repository, its history and the task, decides whether an abstraction fits. In order of
cost:

1. **Mirrored paths.** One symbol at one relative path under mirror roots: the framework
   packages of a monorepo (`packages/<framework>-query/src/…`), a sync tree and its asyncio
   twin (`redis/…`, `redis/asyncio/…`), hono's `adapters/*`. Deterministic, with no model and
   no cut; the near cut's crowd around 0.85 does not matter to it. Which roots mirror each
   other is a per-layout fact: the module map's packages where there is one (ADR-0012; only
   TanStack's packages of the three examples), else a list in the repository's config, which
   a person writes or `toki setup` could propose from directories that share many relative
   paths. Roots may be nested (`redis/` and `redis/asyncio/`; Python has no module map yet,
   2.2) or sit inside one package (hono's `src/adapter/*`). A path match finds siblings too
   (hono's adapters, the routers), so it proposes members; it does not prove a family
   (step 4).
2. **Co-change.** Units whose lines the same commits changed at least twice: the families
   paths miss (jwt and jwk, four copies of one retry step, the V1, V2 and ALB processors in
   one file). It is read at the level of the unit (`git log -L` on each side's range), since
   a family can sit in one file, through the `Repo` port, and only for the units of
   delivered findings (N2): it widens a pair a check already found to its other members, and
   finds no family alone. A commit that touches very many files (a formatter, a release)
   does not count. A history cut short (a shallow clone, a moved file) reads "history not
   read". This is not stage 3's co-change arm, which scored a company's members and was not
   run.
3. **Holes, as facts.** A commit that changed some members and not others, named with the
   members it did not change (hono's aws-lambda V2, 395 days behind V1 and ALB; that V2
   needed the change is known only because the fix came later, so whether a member needed
   it is the agent's call), and whether each side can import from the other (the module
   map; redis-py's asyncio modules already import from the sync ones). The same `drift:` fact
   the backlog plans for a pair, across a family.
4. **One block for the caller.** A new unit that joins a family gets one finding with the
   family's count, places, holes and co-changing commits, ranked holes first, not one
   finding per member. The pair judge only screens (same job or not). toki cannot tell
   siblings that do one role in different ways (routers, adapters with different algorithms)
   from copies, so the block says its members are proposed by path or history, and the agent
   sets siblings aside: they are not a family to share. Stage 4 measures how many of the
   groups would be siblings. How the block is answered (an id of its own, or through its pair
   findings) is decided before it ships. The instruction text then lets the agent propose
   an abstraction for the family, with evidence and the user's yes, in place of "judge the
   pair, do not widen it" (ADR-0025, decision 3).

The plan this replaces, kept for its reasoning: a family from the company, a `FAMILIES`
layer in the sweep, skeleton and holes by anti-unification, and one judge call for the
family. Its steps 2 and 3 can still serve the block in step 4 (anti-unification shows what
varies); step 4, a judge that names the abstraction, is dropped. The plan was:

1. **Size and spread** are the company (2.1), from proven pairs only (a cosine pair's count
   is capped). The first experiment asks whether size alone, with spread reported beside
   it, separates the recorder (74
   functions, 2 files, 2 modules: `module_of` gives `observability` and `asyncio` under the
   trial's `source_roots = ["redis"]`) from an idiom written twice. A family can span
   modules, so a rule should not read many modules as "not a family".
2. **A family layer in the sweep.** A third `GroupLayer`, `FAMILIES`, groups functions that
   share a run hash across two or more of them, above a member count, under a heading of its
   own, ranked by size then spread, with each group's company (2.1) computed by the layer
   itself. The sweep's units come from `Store.get_units`, whose runs are left empty, and
   `runs_by_fingerprint` needs the fingerprints up front, so the layer needs a new `Store`
   read: the fingerprints of the build held by two or more functions, with their runs.
   `_copy_groups` does not carry over. The layer asks a different question from "is this a
   copy", so it is report-only, judged by no pair prompt, and needs
   [ADR-0015](../decisions/0015-report-only-sweep-for-copies-and-near-copies.md) amended.
3. **Skeleton and holes.** Anti-unification over the members' raw token texts across the
   shared run, as `Proof.differs` already compares them (`_run_tokens` in `search.py`). Not
   over `abstract_tokens`: a family shares one run hash, which is the hash of those abstract
   tokens, so over the run they are equal and hide every hole (the recorder's varying
   collector method is `IDn` in all 74). What kind of thing a hole is (a callee, a type, a
   getter) is a parser fact, a new `Parser`-port fact beside the class fact in 2.1;
   `TokenKind` tells only identifiers, literals, keywords and the rest apart. Pure code in
   `model/` once the facts are on the tokens. The holes suggest the abstraction, as a table,
   not a verdict: a
   callee or method name, a decorator or null object; a type, cache or getter, a generic or
   parameter; sibling classes' methods, a pull-up; a block at one place, a template method;
   literals only, a table of data.
4. **One call for the family.** Above some size, the judge sees the centre, a few members and
   the skeleton, and answers one question: one rule or not, which abstraction, and does one
   exist in part. This is the spec's phase 4 and the verdict it reserves,
   `consolidate_cluster`; a new prompt, a new experiment, and the finding schema's "list of
   matches".

### 2.4 What stays separate

| Part | Use A only | Use B only | Shared |
|---|---|---|---|
| Members, spread, co-change | | | yes (2.1) |
| Near-both search, importability check, `existing` | yes | | |
| One hop of callees in the request (entry 1 (a)) | yes, a prompt arm | | |
| Family layer in the sweep (the replaced plan; not planned under the revision) | | yes | |
| Skeleton by anti-unification, to show what varies in a block | | yes | |
| Mirrored paths, co-change and holes as facts for the caller (revised 2.3) | | yes | |
| ~~Judging the family under `consolidate_cluster`~~ (dropped by ADR-0025) | | | |
| Telling the pair judge | the `existing` unit, once a labelled set exists | the company's size (stage 3) | |

## 3. Stages

Each stage lands alone. The first changes no verdict and no prompt.

### Stage 1 — built: the company in the finding and the report

`Company` in `model/`; `search` fills members from the bucket and the hits; `merge_emit`
carries it into `Finding`; `toki check` prints it; the instruction text says what it means;
the spec's finding schema gains the field. The sweep, co-change and the class fact wait.
**Trigger:** either entry's trigger fires. About the size of one session.

Started on 2026-12-12 before either trigger fired, at the user's word, and merged in PR #82
([the record](../records/2026/2026-12-12-pair-company.md)). As built (the
[findings schema](../reference/diff-check-pipeline.md#findings-schema) owns the fields):
the company keeps every member, and the JSON lists the first 8 with how many more, so a pair
whose sides swap (two diff functions) can be seen from its new unit exactly
(`Company.reversed`, which needs the new unit's member, kept on the company). Its run is a
`MatchedRange`, both sides, so it turns with the pair. Spread counts the members alone, not
the new unit. A proven pair's members include the match, so its line prints only when there
are more, and says so: "the match and 72 other functions share the run at new lines 12-15,
73 functions in 2 files and 2 modules" (PR #82's review: "1 other function" for a lone match
read as a third copy). A cosine pair's leave the match out: "at least 9 other units near the
new one, …" at the cap. A company with nothing beyond the pair prints nothing. A member is marked `in_diff`, not as the match: the match is
the member at the finding's `match_unit`. Members' modules come from the F14 fallback
(`module_of`), since `search` does not see the module map (ADR-0012, decision 5); with
`module_map = "repository"` a finding's `company.modules` can disagree with its `scope`.
Counting spread in `merge_emit`, which holds the map, is the fix if stage 3 reads spread
under a repository map. A proven pair named the other way round has its bucket re-sorted
from its new unit; one merged into a cosine pair named the other way round is `reversed`
with the order kept, since `_merged` has no nearness key. The swapped bucket is still the one
found from the other unit, filtered by the overlap rule (PR #82's review): a diff function
nested in the old new unit stays out, and the largest bucket was chosen from the other side.
Taking the new unit's own lookup (`_matches` run for every diff function first) is the
exact form, if a reader of the company ever needs it.

### Stage 2 — built: `existing`

The near-both search and the importability check (2.2), report-only, in `search` and
`merge_emit`. **Trigger:** stage 1 has landed, and a finding is known whose right decision
was to reuse a helper that already existed, to replay as the positive (`f-b74ca9c0` is the
negative: 2.2). Its replay also starts the labelled set an arm telling the judge `existing`
needs.

**Planned (2026-12-12), ahead of its trigger at the user's word.** The positive is still to
find, so stage 2 is tested on fixtures and on `f-b74ca9c0`'s shape as the negative, and this
section will say so once it is built. The plan fills in what 2.2 leaves open:

- **`model/`.** `Existing` beside `Company` in `model/findings.py`: the candidate as a
  `UnitRef`, its scores to the new unit and to the match, and `importable` (`allowed` or
  `unknown`), which `search` leaves unset and `merge_emit` fills, and `in_company`. On a
  cosine pair the candidate is by construction one of the company's members (the new
  unit's other hits), so it is more likely a third near-copy than a helper; `in_company`
  lets a reader tell. `Pair.existing` and `Finding.existing` default to `None`; the JSON
  key follows `company`. Its scores have a
  direction, but it needs no `reversed`: it is computed after `_merged`, the last step
  that swaps a pair's sides, and `merge_emit` swaps none. A pure `callees(unit)` in
  `model/units.py` reads the callee names off `Unit.tokens`: an identifier token followed
  by the `(` token, last segment of a dotted name, less the unit's own name. A common name
  (`get`, `execute_command`) can match a candidate it does not mean, which only hides that
  candidate: it errs toward silence (N1).
- **`search`.** `_cosine_pairs` keeps each diff unit's hits, which today never leave it, so
  a proven pair with no cosine twin can see them too. Once the pairs are final (after
  `_merged`), one batched `VectorIndex.search` at the function level on the matches'
  vectors (`_vector_of`). The port takes one `exclude` set for every row, so the call
  excludes only `excluded`, asks for `top_k + 2` hits, and each row drops its own match and
  new unit afterwards; one pair's match stays a candidate for another. A candidate is an
  indexed function unit at or above `embedding_threshold` to both sides, not in a proven
  pair's bucket, and not called by both sides (2.2's point 3: one that only the match calls
  is the case where the new unit re-wrote a helper inline, so it stays). A function the
  diff adds is not a candidate: it is not indexed. The candidates, nearest the new unit
  first (ties by id), are kept on the pair, up to 3. A block pair gets none: its level's
  neighbour is a block, which nothing can call or import. Nor does a pair with a side that
  has no vector (a hash-only unit). The search runs before the judge, so it is one row per
  pair, not-similar pairs included, in one batched call per run: within N2 as 2's rules
  word it.
- **`merge_emit`.** Beside `dependency_of` in `_finding`, the check in 2.2's point 2 on
  each candidate's module from `ModuleMap.module_of` (its `dir:` spelling under the
  fallback, not the plain one `Company`'s members use). A `forbidden` candidate is
  dropped, and the finding's `existing` is the first one left, so an importable runner-up
  is not lost behind a forbidden first.
- **Output.** In the first step `existing` is in the JSON only: `toki check`'s text prints
  nothing for it and the instruction text does not mention it, until real output has been
  read by hand (it has no positive to test on, and a cosine pair's candidate is likely a
  near-copy). Printing it in 2.2's two forms, with a line in the instruction text, is the
  step after that read. The judge is told nothing and the delivery rule does not change.
- **Docs and tests.** The [pipeline reference](../reference/diff-check-pipeline.md) (the Pair
  row, stages 4 and 8, the findings schema and its JSON example, whose keys a test holds to
  `Finding.to_dict`'s order), the spec's finding schema, and whichever of
  `docs/guides/checking-a-diff.md` and `site/findings.md` describe the JSON's fields
  (stage 1 touched both, with `CLAUDE.md`'s toki section, which a JSON-only field leaves
  alone). Section 2's N2 rule (once "at most one index search per finding") is reworded to
  "one batched search per run". Tests for `Existing` and `callees`, each
  exclusion in `search`, the three importability cases, and the JSON.

Stage 1 came to about 530 lines in 18 files; this is likely near that, so two sessions:
first `Existing`, `callees`, `Pair.existing` and the search, with no change to `Finding` or
its JSON; then the importability check, `Finding.existing`, the JSON example and the docs,
so the test holding the example to `Finding.to_dict` passes after each.

**As built (2026-12-12), ahead of its trigger, as planned above.** Its positive is still to
find: it is tested on fixtures, and on `f-b74ca9c0`'s shape as a negative, which tests only
the cut (`test_search.py`). The search is one batched call per run, one row per function
pair with both vectors, not-similar pairs included, since it runs before the judge.
`Pair.existing` keeps up to 3
candidates, `()` when searched and none found and `None` when not searched; the finding
keeps the first one `merge_emit` (`existing_of`) does not drop, and the JSON writes `null`
in both cases, since a reader can tell an unsearched pair from its levels and its `null`
cosine (the [findings schema](../reference/diff-check-pipeline.md#findings-schema) owns the
fields). On a proven pair `in_company` is always false: its bucket members are left out.
Printing it, and the instruction text's line, wait for the hand read of real output.

**Read (2026-12-12).** The [trial
repeat](../../experiments/logs/2026-12-12-judge-prompt-p6-trial-repeat.md#metrics) read
all 119 non-null `existing` in its four projects' checks against the code: 14 helpers the
new code could call, 58 third near-copies, 47 noise. 13 of the 14 were planted (four plants
of its own, each found, and two of the trials'); the other, toki's `pipeline.run_check`, the
new unit already calls. So the unplanted positive is still to find. Two leads for printing
it: drop candidates the new unit already calls or that call it (point 3 of 2.2 drops only
one both sides call), and `in_company` (true on 117 of 119, whatever the class) and
importable `unknown` (wrong on a candidate in the same file and on two whose module other
code already imports) do not yet tell a reader what they should.

### Stage 3 — run: the first experiment

Pre-registered, as the [experiment guide](../guides/running-an-experiment.md) says, on the
replay's set: positives, the four families the family entry names; negatives, toki's
per-grammar child loops, one-line flatten comprehensions and dev-only guards. The set is
labelled for families only, so the experiment measures Use B: (i) size alone, with spread
reported, by a rule written first, on items with a proven run; (ii) the pair judge told the
company's size. Co-change joins as a third arm if (i) cannot separate the sets. Telling the judge `existing`
waits for a set labelled for Use A (stage 2). Scoring the family layer, the skeleton and
judging the family (the family entry's (b) to (d)) waits for stage 4. **Trigger:** stage 1
has landed.

**Pre-registration draft (2026-12-12), for review.** The experiment's log copies it before
any run, as the [experiment guide](../guides/running-an-experiment.md) says, under a new
experiment tag, `abstractions`, added to the list in `experiments/README.md`.

- *What a company can and cannot see.* A company exists only for a unit with a statement
  run: four statements or more (`RUN_LENGTH`) of 30 nodes or more (`hash_min_nodes`). The
  named negatives are mostly shorter (the child-loop findings are 3-4 line blocks with no
  proof; a one-line comprehension is one statement), so they have no run at any floor, and
  a rule that scored them 0 would separate the sets on having a run, not on the company.
  So arm (i) is scored only on items that have a run, and the negatives are widened to
  ones that do (below). An item with no run is reported, not scored; a family with no run
  is a miss for the company (the outcomes below keep it apart from a failure on size).
- *Set.* Positives: the four families above. Negatives: the named three, and every copy
  verdict the replay's review read as boilerplate (the 78, in the archive's review files),
  less any member of the four families. Both labels were fixed by the replay's review,
  before this experiment. Each item is pinned to its repository, commit and unit before
  any run. All four repositories (toki, hono, TanStack Query, redis-py) are public, so the
  items may be quoted and kept under `experiments/`
  ([ADR-0014](../decisions/0014-experiments-send-cleared-target-code-to-an-llm.md) binds
  non-public ones). The set is small (four families, three of them from redis-py; the
  number of scored negatives is known only once runs are counted), so its result is a
  lead, stated with its counts, not a measured rate.
- *Where the company comes from.* Most items are sweep groups, and the sweep never runs
  `search`, so the replay holds no `Proof` or `Company` for them. A runner computes each
  item's company as `search` would, from the trial homes' stores (through
  `Store.runs_by_fingerprint`), which hold runs only at their build's floor: the item's
  unit is its first member by path, then start line; a block item's runs are those of its
  enclosing function that overlap the block (a run belongs to its function: ADR-0017). The
  company is the largest bucket among those runs, as `_matches` keeps it, with its files and
  modules. For a group item, a bucket that holds no other member of its group is someone
  else's family: the item counts as having no run. No judge call.
- *Config and snapshot.* Arm (i) reads the stores as built, so its config is each trial
  home's own (`extends = "v4"`, its `source_roots`, floor 30), copied into
  `experiments/configs/abstractions-company.toml` with each home's build id and commit; it
  builds nothing. Arm (ii) has one config per arm.
- *Arm (i), the rule.* No threshold is fixed, since the four families were in view when
  one would be chosen and their sizes are not all known (sync and async `scan_iter` hash
  apart, as the hash keeps keywords; the re-auth family is two classes). It separates the
  sets when every family has a run and the smallest family's count beats the largest
  scored negative's by at least 2. Spread is reported, not used: a family can span
  modules. Four outcomes, in this order:
  - *Not measurable:* fewer than 3 negatives have a run. No decision; the set needs
    negatives that have a company.
  - *Unseen:* a family has no run. The company cannot see it, which co-change would not
    fix; recorded as a limit of the company, and stage 4 does not fire on this experiment.
  - *Separates:* fires stage 4's trigger.
  - *Overlaps:* every family has a run but the counts do not separate; co-change is run.
- *Arm (ii).* One proven pair per item, for the four families and at most 10 scored
  negatives drawn with `experiments/common.py`'s `SEED` (a family's first two members; a
  negative's finding or group pair): at most 84 calls. Each pair is judged under the
  shipped prompt, `p5`, and under `p5` plus one sentence giving the company's count, files
  and modules, three times each: 6 calls an item. Each arm has its own prompt version,
  and the runs go through `experiments/llm.py` (the experiments' one road to a model:
  ADR-0014) with no verdict cache, so neither an arm nor a repeat reads another's verdict.
  The negatives are scored ones, so each has a company to be told: the risk tested is
  boilerplate with a large company pushed to a copy verdict. Per item and arm, the majority
  verdict and confidence of its three repeats, and whether most of its reasonings say the
  pair is one of many copies of one rule (a hand read; not blind, as the told reasoning
  may quote the count). *Decision:* telling the size is worth a prompt revision when
  told, at least 3 of the 4 families are said to be one of many copies, and at least 2
  more families than untold; and no negative's majority verdict or confidence is higher
  told than untold.
- *Co-change, only on arm (i)'s "overlaps".* For each scored item, the share of commits on its
  repository's main branch touching any member that touch two or more, from `git log` in
  the runner. The same rule as arm (i): every family's share beats the largest negative's
  by at least 0.2.

**Arm (i) ran on 2026-12-12: unseen** ([its log
entry](../../experiments/logs/2026-12-12-abstractions-company-size.md)). Three of the four
families have no company: the recorder's shared code is three statements a function, under
a run's four, so it forms no run at any floor; the re-auth listeners and the `scan_iter`
loops form runs that no other function shares. Only lit-query has one (count 2), and 15 of
59 negatives read have one (counts 7, 2 and thirteen of 1). So the company, built from
statement runs, cannot see most families: co-change is not run, and stage 4 does not fire
on this experiment. Arm (ii) was not run: its decision needs 3 of the 4 families told their
company, and only one has a company to tell.

### Stage 4 — run: families as facts

ADR-0025 accepted first (done, 2026-12-13). Then mirrored paths and co-change (revised 2.3, steps 1 and 2),
measured before they are shown, in a pre-registered experiment with no model call: on the
four trial projects, how many of the families the repeat's reviewers named each finds, how
many sibling groups each wrongly proposes as a family, and how many unrelated groups
co-change makes from bulk commits.
**Trigger:** ADR-0025 is accepted (met 2026-12-13).

**Result (2026-12-13).** Built (the families stage, in `toki check`'s JSON) and measured by
B5 ([its log](../../experiments/logs/2026-12-13-abstractions-families.md)): no arm passes.
M∪C finds 1 of the 4 known families and 9 of the 18 named, counts against 7 of the 11
sibling units, and 9 of its 17 hand-read groups are unrelated; mirrored paths alone (M)
find 1 and 4 and co-change alone (C) 0 and 6. So stage 5 does not run. In place of a new
method, [ADR-0026](../decisions/0026-the-caller-finds-families-in-the-findings.md) removed the stage and ships the family rule alone: the calling agent
finds families in the findings. [The backlog
entry](../backlog.md#families-computed-by-toki-if-agents-miss-the-ones-the-findings-show)
says when to look again.

### Build plan for stages 4 and 5 (2026-12-13)

The user asked for stages 4 and 5 to be built before the hono, TanStack Query and redis-py
trials are run again. This plan is reviewed before any code (PR #86); the build runs as one
multi-session effort, and the trials follow it. Its decisions are labelled B1 to B8, not
D-numbers, which name phase 0 decisions.

**What the code holds today.** Nothing in `src/` reads history: the `Repo` port
(`ports/repo.py`) has `resolve`, `files_at`, `read_file` and `diff`, and `git log -L` and the
shallow-clone check appear only as advice in `instructions.md`. Under `v5` no finding is
delivered (`enabled_verdicts = []`), so "delivered findings" in ADR-0025 would never fire;
the check shows every finding but `not_similar` (ADR-0024), by a rule that lives in
`commands._shown`, on dicts, while `pipeline.check` holds every finding (564 of 639 pairs in
the 2026-12-09 trials were `not_similar`). The base index holds only the units `prepare`
kept, and `Store.get_units` reads by exact id, so a mirrored twin under the statement floor
is not in it. `v5` does not read the module map, and Python has none, so importability is
mostly `unknown` by default. Any exception inside `pipeline.check` sends the run to `failed`
and drops every finding.

**Design.** Pipes and filters with hexagonal edges, as the rest of the check:

- `Repo` gains two methods: a range's line history at a revision (each commit with its
  date, its parents and the files it touched, renames detected) and whether the clone is
  shallow. `GitRepo` implements them with `git log -L` and
  `git rev-parse --is-shallow-repository`; the fake and the port conformance test follow.
  The new unit's lines are read at the head (for uncommitted work, the snapshot commit),
  the match's at the base.
- The shown rule moves into `model/` (verdict not `not_similar`), used by `commands.py` and
  by the stage, so neither copies it and the stage reads no history for a `not_similar`
  pair.
- `model/families.py`, pure: the family, its members and holes; the mirror mapping (a
  path's part under one root of a group, matched to the same part under the group's other
  roots, nested roots allowed); co-change grouping; holes; "history not read". The rules:
  - *Co-change, per unit.* A candidate is a member when its own line history shares at least
    two commits with the unit's (B6), bulk commits left out. Candidates are first narrowed
    by file (units in files that two or more of the unit's commits touched, the unit's own
    file included, so one-file families such as V1, V2 and ALB are seen), then each kept
    candidate's line history is read: at most 20 candidates a unit, so at most 20 more
    `git log -L` calls a side.
  - *Hole.* A commit that changed some members and not others, named with the members it
    missed. A member counts as missing a commit only if it existed then: its oldest commit
    is that commit or an ancestor of it. A copy made after a fix is not a hole of the fix.
    Commits between the base and the head, the snapshot included, count: a change on this
    branch to one member that leaves its twins alone is a hole marked as this branch's (the
    case of [the many-`intentional`-findings
    entry](../backlog.md#a-fix-to-one-side-of-a-mirrored-pair-prints-many-intentional-findings)).
  - *History not read.* The clone is shallow, or the member's oldest commit is one in which
    git reports its file as renamed (the history before the move is not followed). A
    function born whole in that commit, in a file that was new or already there, has its
    history read: it was born there.
- `stages/families.py`, a new filter after `merge_emit`, for the units of both sides of each
  shown finding. Mirror twins: the twin path is read at the base through `Repo` and parsed
  through `Parser`, and matched by symbol, so a twin under the floor is still found.
  Importability from the module map, sharing the code `existing` uses in `merge_emit` (moved
  into `model/modules.py`, not copied). Findings are taken in their shown order, so when the
  budget runs out the lowest-ranked lose their families first.
- `pipeline.check` calls the stage in a try of its own, inside the time budget: on an error
  or a spent budget the check shows its findings, says that families were not computed and
  why, and logs an outcome event. `CheckResult` and `CheckOutcome` carry `families` into the
  run's `findings.json` and `--json`. The text output does not change until stage 5.
- Config: `mirror_roots`, groups of path prefixes, default empty, one of the keys a
  repository may set without a version of its own (it changes no index and no verdict).
  The co-change settings are `Config` fields, not overridable, with the values stage 4
  measures (B6). Configs `v0` to `v5` are unchanged.

The stage imports only `model/` and `ports/`, and makes no judge call (ADR-0025, decision
1). History is read only for the shown findings' units, with a candidate cap (N2); that is
wider than ADR-0025's "delivered", which is why session 1 rewords it. Nothing is shown before
stage 4 passes (N1).

**Sessions.** Each lists its tests and the docs it owns.

1. ADR-0025: decision 1 and its N2 consequence reworded, while it is still proposed, from
   "delivered findings" to "shown findings" (verdict not `not_similar`), then accepted. The
   spec's verdict table and phase 4 keep `consolidate_cluster` reserved, given to no judge.
   The family entry's "Stage 4 waits for the ADR" and the decisions index follow.
2. The two `Repo` methods. Tests: real git (a range changed twice, a commit's files, a
   renamed file, a `--depth 1` clone), the fake, the conformance test. Docs: the
   architecture reference's ports.
3. The shown rule into `model/`, and `model/families.py`. Tests: the mirror mapping (nested
   roots), co-change grouping, holes (a member born after the commit is not a hole; a branch
   commit is), history not read. Docs: `CLAUDE.md`'s **Shared code**, the pipeline
   reference's shared helpers.
4. `stages/families.py`, the config key and fields. Tests: the stage on fakes (a twin under
   the floor, a one-file family, a bulk commit left out, the candidate cap, a shallow repo).
   Docs: the configuration reference, `CLAUDE.md`'s **Modules**.
5. The pipeline wiring and `families` in the JSON. Tests: a failing or slow stage leaves the
   findings shown; configs `v0` to `v5` give the same findings as before. Docs: the pipeline
   reference, the check's output reference.
6. The measurement below, on the four pinned trial clones, its log, outputs and config.
7. Only if it passes: the family block and the instruction text, with their tests, the
   instruction text copied into `CLAUDE.md`'s toki section, the spec.
8. The trials again, with toki installed from the effort's branch: `toki check --json` on
   the three e2e trials' branches of 2026-12-12 (before and after), then one new coding
   session per project on a new open issue. The user's answers stay the user's.

**Decisions taken by the plan, for review.**

- *B1.* The user's "build it first" (2026-12-13) accepts ADR-0025, once session 1 has
  reworded "delivered" (above).
- *B2.* Family facts for every shown finding, both sides.
- *B3.* Mirror roots from the config list only in this effort. Deriving them from the
  module map's packages, as ADR-0025 also allows, and `toki setup` proposing them, go to
  the backlog.
- *B4.* A family block gets a `y-` id for reference only; answers stay on the pair findings
  (`toki answer f-…`), with the family named in the evidence, and `answers.json` and
  `toki history` do not change. So in this effort, and in the trials, family outcomes are
  counted by hand from the evidence; a field of the answer that records the `y-` id, so that
  `toki history` counts them as ADR-0025 says, is a backlog entry for after the trials.
- *B5.* Stage 4's decision rule, below.
- *B6.* Co-change: a member shares at least 2 commits with the unit; a commit touching more
  than 30 files does not count; at most 20 candidates a unit. Stage 4 measures these
  values, and reports 1 shared commit beside them without deciding on it, so the settings
  trace to that experiment.
- *B7.* The trials install the effort's branch as the local tool; 0.5.0 is put back if the
  branch is not merged.
- *B8.* In the text, a family block takes the place of its members' pair findings: a shown
  finding whose two units are both members of one family is listed in the block by its id,
  verdict and places, still answerable, not printed again in full (ADR-0025, decision 4:
  "not one finding per member"). A shown finding with only one unit in a family prints as
  today, with a line naming the family's id. `--json` keeps every finding and adds the
  families, each with its members' finding ids.

**Stage 4's pre-registration (B5).** Fixed here, before any run; the experiment's log copies
it, under the `abstractions` tag. All four repositories are public.

- *Positives.* Two sets, frozen into the run's folder before any run, each family with its
  members, the member that appears in a finding or group of the repeat, and how it was
  named (lockstep commits, or a late commit, which marks a family with a known hole):
  - *Known:* the four families of [the family
    entry](../backlog.md#find-the-abstraction-a-family-of-copies-calls-for), stage 3's
    positives: redis-py's recorder, its re-auth listeners and its `scan_iter` loops, and
    lit-query's controllers. A known family not found is a miss. These were named before
    the signals under test were in view; this also answers [the company
    entry](../backlog.md#a-pairs-company-cannot-see-most-families-of-copies), whose trigger
    this stage fires, by testing whether path or history sees the families a company
    cannot.
  - *Named:* the families the trial repeat's reviewers named, from its archive
    (`repeat/s3/review/`), the known four left out. About 18: hono 5 (`getHeaders` V1, V2
    and ALB; the BOM fix's four `createResult` copies; jwt and jwk; trailing-slash; the
    client array loop), TanStack Query 4 (react and preact `useBaseQuery`; the react and
    preact devtools; `HydrationBoundary`, `suspense`, `useMutationState`; the
    query-devtools panels), redis-py about 9 (sync and async cluster, connection, client
    and multidb; one-file families in `_parsers/commands.py`, `asyncio/sentinel.py` and
    `commands/metadata.py`; the cluster retry step; the serializer `pack`), toki none.
    These reviewers saw mirrored paths and lockstep commits, the two signals under test,
    so finding them shows that the code repeats what the reviewers saw, not more.
  - Both sets are small and lean on redis-py, so, as in stage 3, the result is a lead stated
    with its counts per project, not a measured rate.
- *Sibling set.* The units the trial repeat's read of `existing` called `noise (sibling)`:
  hono's routers, react against solid and svelte `useBaseQuery`, the RESP2 and RESP3
  parsers; frozen the same way.
- *Snapshot and config.* Each project's pinned clone at its swept commit (hono `f2d18687`,
  TanStack Query `e5e5f4d8`, redis-py `4e683a67`, toki `599fad4e`), the stage run from each
  listed unit, with no judge. Mirror roots, as a person following ADR-0025 would write
  them:
  - hono: the adapters, `adapters/{ant,aws-lambda,bun,cloudflare-workers,deno,lambda-edge,
    netlify,service-worker,vercel}/src`, one group; and the routers,
    `src/router/{linear,pattern,reg-exp,smart,trie}-router`, another, listed so that the
    sibling test can fail on the case the ADR names.
  - TanStack Query: `packages/{angular,preact,react,solid,svelte,vue}-query/src`;
    `packages/{angular,preact,react,solid,svelte,vue}-query-devtools/src`;
    `packages/{angular,preact,react,solid,svelte}-query-persist-client/src`; three groups.
    lit-query is in none: its controllers have no twin by path.
  - redis-py: `redis` and `redis/asyncio`. The RESP2 and RESP3 parsers are two files in one
    directory, so only co-change can pair them.
  - toki: none, so co-change only.

  Co-change at B6's values: 2 shared commits, 30 files, 20 candidates.
- *Arms.* M, mirrored paths alone; C, co-change alone; M∪C, both.
- *Found.* A family is found by an arm when, from its listed member, the arm proposes at
  least one other member of it.
- *Sibling count.* A sibling-set unit counts against an arm when the arm proposes a family
  for it that holds another sibling-set unit.
- *Hand read.* From the repeat's shown findings, 32 units drawn with seed 20261213, 8 a
  project (toki's, if fewer, made up from redis-py). Every group any arm proposes for them
  is pooled, duplicates merged, shuffled, and written without its arm; each is read against
  the code and sorted into *family* (one rule or behaviour kept in step by hand), *sibling*
  (one role done in different ways) or *unrelated* (no shared job). Only then is the arm
  map opened. If the arms propose fewer than 12 groups in all, 8 more units a project are
  drawn, up to 64; if still fewer than 12, the read is *not measurable* and stage 5 does not
  fire on it.
- *Decision.* Stage 5 fires for M∪C when all of these hold: it finds at least 3 of the 4
  known families and at least 60% of the named; it counts against at most a third of the
  sibling-set units; and of the groups it proposes in the hand read, sibling and unrelated
  together are at most 25%. If M∪C fails but one arm passes, stage 5 ships that arm alone. If
  no arm passes, stage 5 does not run, families stay in the JSON only, and the method is
  revisited in a new ADR, as ADR-0025's consequences say.
- *Reported, not deciding.* Per family and arm, the share of its members proposed (the
  recorder found through one twin is not one block for 74 functions). For each family named
  by a late commit, whether the arm's holes name that commit and the member it missed. The
  members whose history was not read. Seconds per unit on each clone, the cost N2 turns on.
  The same counts at 1 shared commit (B6).

### Stage 5 — not run: the family block and the instruction

Holes and the one block per family (revised 2.3, steps 3 and 4), and the instruction text's
family rule in place of the pair-only one. Report-only. The block's answer shape is
decided first (B4 above). The block takes the place of its members' pair findings in
`toki check`'s text (B8), families with a hole first, each with its count, places, mirrored
members, co-changing commits, holes and importability, and says its members are proposed by
path or history, not judged. **Trigger:** stage 4's measurement passes its rule (B5); it
did not on 2026-12-13. The instruction's family rule shipped without the block
(ADR-0026); the block does not. (This stage was "judging the family" under
`consolidate_cluster`, the spec's phase 4; ADR-0025 drops that.)

## 4. How to tell it worked

- **Use A.** On stage 2's positive the finding names the helper as `existing`, and on
  `f-b74ca9c0` it names none, or one counted as noise. On the replay's findings whose
  decision was `extract`, a hand read says how many had an existing helper that was the
  right answer and that the finding now names, and how many `existing` units are noise (a
  short run near many things). Noise above the positives means a floor on the run's size,
  not a looser cut.
- **Use B.** Stage 3's arm (i) did not separate the sets (unseen). Under the revision:
  stage 4 finds the families the trial repeat's reviewers named (react and preact twins,
  redis-py's sync and asyncio twins, hono's aws-lambda processors, the BOM fix's four
  `createResult` copies) and calls few sibling groups families; then the recorder's family
  is one block, not 74 pairs, and its holes are named.
- **Both.** The agent's recorded decisions (`toki history`): fewer `extract` answers where a
  hand read says reusing an existing helper was right, and family findings answered `keep`
  with the family named, not each pair alone.
