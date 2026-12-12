---
kind: reference
status: current
updated: 2026-12-12
---

# Abstractions — one layer of facts for two questions a pair cannot answer

**Date:** 2026-12-12 · **Status:** open; stage 1 built, stages 2 and 3 planned, the rest not.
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
entry 2's option (a)); the entries say so. The spec already names where it goes: "before
phase 4 there is no cluster data, so the judge may not answer `consolidate_cluster`"
(`JUDGE_VERDICTS` in `src/toki/model/findings.py`), and "the schema holds one match;
`consolidate_cluster` will need a list of matches, to be designed with phase 4" (the spec,
"Findings and agent loop"). The company is that cluster data.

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
one index search per finding, and makes no new kind of model call; anti-unification is pure
code. **Stages see only `model/` and `ports/`**: the one new fact that needs the repository's
history goes through the `Repo` port.

### 2.1 The shared layer: a pair's company

A `Company` beside `Proof` in `model/findings.py`, set by `search` and carried by `Pair` and
`Finding` in `toki check`. The sweep builds its pairs in `group` and never runs `search`, so
it gets no company here; its family layer (2.3) computes its own.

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
  search per finding, past the one extra search the rules allow, so it is not built. Only a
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

For a family, the question is whether its members are one rule, and what abstraction fits.
In order of cost:

1. **Size and spread** are the company (2.1), from proven pairs only (a cosine pair's count
   is capped). The first experiment asks whether they alone separate the recorder (74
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
| Family layer in the sweep, skeleton and holes | | yes | |
| Judging the family under `consolidate_cluster` | | yes | asks "does one exist in part" (Use A's question) |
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

### Stage 2 — open: `existing`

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
  `unknown`), which `search` leaves unset and `merge_emit` fills. `Pair.existing` and
  `Finding.existing` default to `None`; the JSON key follows `company`. Near both and
  importable from both are symmetric, so a pair whose sides swap needs no `reversed`. A
  pure `callees(unit)` in `model/units.py` reads the callee names off `Unit.tokens`: an
  identifier token followed by the `(` token, last segment of a dotted name, less the
  unit's own name.
- **`search`.** `_cosine_pairs` keeps each diff unit's hits, which today never leave it, so
  a proven pair with no cosine twin can see them too. Once the pairs are final (after
  `_merged`), one batched `VectorIndex.search` at the function level on the matches'
  vectors (`_vector_of`), excluding the match, the new unit and `excluded`. A candidate is
  an indexed function unit, not a diff unit, at or above `embedding_threshold` to both
  sides, not in a proven pair's bucket, and whose name neither side's `callees` holds. The
  one nearest the new unit wins, ties by id. A block pair gets none: its level's neighbour
  is a block, which nothing can call or import. Nor does a pair with a side that has no
  vector (a hash-only unit). The search runs before the judge, so it is one row per pair,
  not-similar pairs included, in one batched call per run: within N2, though not "one per
  finding" as 2's rules word it.
- **`merge_emit`.** Beside `dependency_of` in `_finding`, the check in 2.2's point 2 on the
  candidate's module from `ModuleMap.module_of` (its `dir:` spelling under the fallback,
  not the plain one `Company`'s members use). A `forbidden` candidate is dropped, not
  printed.
- **Output.** `toki check` prints `existing:` after `company:`, in 2.2's two forms; the
  instruction text says it is a hint for `reuse`, which the same two questions decide. The
  judge is told nothing and the delivery rule does not change.
- **Docs and tests.** The [pipeline reference](../reference/diff-check-pipeline.md) (the Pair
  row, stages 4 and 8, the findings schema and its JSON example, whose keys a test holds to
  `Finding.to_dict`'s order); tests for `Existing` and `callees`, each exclusion in
  `search`, the three importability cases, and the printed line.

About 400 changed lines in 12 files, so it runs as two sessions: the model and the search,
then the importability check, the output and the docs.

### Stage 3 — open: the first experiment

Pre-registered, as the [experiment guide](../guides/running-an-experiment.md) says, on the
replay's set: positives, the four families the family entry names; negatives, toki's
per-grammar child loops, one-line flatten comprehensions and dev-only guards. The set is
labelled for families only, so the experiment measures Use B: (i) size and spread alone, by
a rule written first, from proven pairs; (ii) the pair judge told the company's size.
Co-change joins as a third arm if (i) cannot separate the sets. Telling the judge `existing`
waits for a set labelled for Use A (stage 2). Scoring the family layer, the skeleton and
judging the family (the family entry's (b) to (d)) waits for stage 4. **Trigger:** stage 1
has landed.

**Pre-registration draft (2026-12-12), for review.** The experiment's log copies it before
any run, as the [experiment guide](../guides/running-an-experiment.md) says, under a new
experiment tag, `abstractions`.

- *Set.* The four families above and the three kinds of negative, each pinned to its
  repository, commit and unit before any run. All four repositories (toki, hono,
  TanStack Query, redis-py) are public, so the items may be quoted and kept under
  `experiments/` ([ADR-0014](../decisions/0014-experiments-send-cleared-target-code-to-an-llm.md)
  binds non-public ones). For a sweep group, the unit is its first member in path order.
- *Where the company comes from.* Most items are sweep groups, and the sweep never runs
  `search`, so the replay holds no `Proof` or `Company` for them. A runner computes each
  item's company as `search` would: the unit's statement runs at the floor, the largest
  set of other functions sharing one run's hash (from the trial homes' stores, through
  `Store.runs_by_fingerprint`), and their files and modules. No judge call.
- *Arm (i), the rule.* An item is a family when its company count (functions other than
  the item's unit that share the run) is **4 or more**, at the shipped floor
  (`hash_min_nodes = 30`, config v5). An item with no run at the floor counts 0. Spread is
  reported, not used: a family can span modules.
- *Arm (i), the decision.* It separates the sets when all four families count 4 or more,
  every negative counts under 4, and the lowest family beats the highest negative by at
  least 2. **A guard:** the negatives are short (the child-loop findings have no proof:
  3-4 line blocks), so at the floor they may all count 0 and the rule would separate on
  having a run at all, not on the company. If no negative has a run at the floor, the
  rule is read again at `hash_min_nodes = 10`, with the same threshold and margin, and that
  reading decides. Separating fires stage 4's trigger; failing brings in co-change.
- *Arm (ii).* One pair per item (a family's first two members; a negative's finding or
  group pair), judged under `p6` and under `p6` plus one sentence giving the company's
  count, files and modules, three times each: about 60 judge calls. The variant prompt
  lives in the experiment; no shipped prompt changes. Measured per arm: copy verdicts,
  confidence, and a hand read of each reasoning, blind to the arm, against one question:
  does it say the pair is one of many copies of one rule? *Decision:* telling the size is
  worth a prompt revision when, told it, at least 3 of the 4 families are named as a family
  in most repeats, and no negative's verdict or confidence rises in most repeats.
- *Co-change, only if arm (i) fails.* Commits on the main branch that touch two or more
  members against those that touch one, from `git log` in the runner; its rule is written
  before it runs.

### Stage 4 — open: the family layer

An ADR amending ADR-0015, then the `FAMILIES` layer and the skeleton and holes (2.3, steps 2
and 3). **Trigger:** stage 3's arm (i) separates the sets, or a sweep's reader finds another
family.

### Stage 5 — open: judging the family

Phase 4 of the spec: the prompt, the schema's list of matches, `consolidate_cluster`
enabled. **Trigger:** stage 4 has run on a repository and the families it ranks first are
read by hand as real rules.

## 4. How to tell it worked

- **Use A.** On stage 2's positive the finding names the helper as `existing`, and on
  `f-b74ca9c0` it names none, or one counted as noise. On the replay's findings whose
  decision was `extract`, a hand read says how many had an existing helper that was the
  right answer and that the finding now names, and how many `existing` units are noise (a
  short run near many things). Noise above the positives means a floor on the run's size,
  not a looser cut.
- **Use B.** Stage 3's arm (i): a rule on size and spread that puts the four families above
  every negative. Then the recorder's family is one line in a sweep report, not 74 pairs.
- **Both.** The agent's recorded decisions (`toki history`): fewer `extract` answers where a
  hand read says reusing an existing helper was right, and family findings answered `keep`
  with the family named, not each pair alone.
