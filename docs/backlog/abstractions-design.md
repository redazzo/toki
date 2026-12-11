---
kind: reference
status: current
updated: 2026-12-12
---

# Abstractions — one layer of facts for two questions a pair cannot answer

**Date:** 2026-12-12 · **Status:** open; nothing built.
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
recorder's missing decorator, and anti-unification will not notice that `pipeline.using_build`
exists. So: one shared layer, two separate uses, and a last step that joins them where a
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
`Finding`:

- **Members.** For a proven pair, the other functions in the bucket of the told run: today's
  `Proof.bucket` as a list of `UnitRef`s, capped (say 8) with the count beyond the cap. For a
  cosine pair, the new unit's other hits at or above the cut, less the match. The cap keeps a
  finding small; the count carries the family's size.
- **Spread.** Counts of distinct files and modules (`module_of`, F14) among the members, and
  whether they are methods of sibling classes. The last needs the enclosing class, which the
  parser knows and `Unit` does not carry (`symbol` is a path); it is a `Parser`-port fact,
  the sweep design's first source ([the sweep design](./sweep-design.md#what-is-pluggable-facts-not-algorithms)).
- **Co-change** (entry 2's (e)). How many commits changed two or more members together, and
  how many changed one alone, from the main branch's history. `Repo` has `diff`, `files_at`
  and `read_file` and no log; this adds one method and one git call per finding, so it waits
  for the first experiment to say it is worth the time (N2).

`toki check` prints the company under the finding ("1 of 42 functions with this run, in 2
files"); the sweep's group report carries it per group; `toki answer` does not change. The
instruction text (`src/toki/instructions.md`) tells the agent what the line means: a large
company says the pair is one of a family, which the pair rule still judges.

### 2.2 Use A: the abstraction that exists

For a pair, the question is whether a third unit already does the common job and both sides
could call it. Three facts toki has:

1. **Near both.** A member of the company that is at or above the cut to the new unit *and*
   to the match (one `VectorIndex.search` on the match's vector, or none when the company
   came from a hash bucket, where every member is a copy of the run). The common part of a
   proven pair can also be searched as its own query, the told run's tokens embedded
   (`model/fingerprint.py`, `tokens_in` in `model/units.py`; one local embedder call), which finds a helper whose
   whole body is that run: the `using_build` case.
2. **Importable from both.** `merge_emit` already computes `shared_home`, the modules open
   to both sides (`dependency_of`, [ADR-0012](../decisions/0012-module-map-from-repository-declarations.md)).
   A near-both unit that lives in a `shared_home` module, or in one side's module that the
   other may depend on, is a candidate the finding can name as `existing`.
3. **Called by neither.** A unit both sides already call is not a missing abstraction. The
   two units' tokens (`Unit.tokens`) hold their callees' names, so this needs no new fact.

The finding carries `existing: UnitRef | None`; the text prints "near both and importable
from both: `pipeline.using_build`". The judge is not told it in the first step. Telling it,
or letting the delivery rule favour `reuse_existing` when `existing` is set, changes what
the judge reads or how a verdict is used, so each is an experiment arm (stage 3). Entry 1's
option (a), one hop of callees in the judge's request, is a separate prompt arm with no fact
from this layer; it stays in the entry.

### 2.3 Use B: the abstraction a family calls for

For a family, the question is whether its members are one rule, and what abstraction fits.
In order of cost:

1. **Size and spread** are the company (2.1). The first experiment asks whether they alone
   separate the recorder (74 members, 2 files, 1 module) from an idiom written twice.
2. **A family layer in the sweep.** A third `GroupLayer`, `FAMILIES`, groups units that share
   a run hash across two or more functions, above a member count, under a heading of its
   own, ranked by size then spread; `_copy_groups` is the pattern, keyed on `Unit.runs`
   rather than the whole fingerprint. It asks a different question from "is this a copy", so
   it is report-only, judged by no pair prompt, and needs
   [ADR-0015](../decisions/0015-report-only-sweep-for-copies-and-near-copies.md) amended.
3. **Skeleton and holes.** Anti-unification over the members' normalised tokens
   (`abstract_tokens`): the shared skeleton and, at each hole, the kind of token that varies.
   Pure code in `model/`. The holes suggest the abstraction, as a table, not a verdict: a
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
| Near-both search, `shared_home` check, `existing` | yes | | |
| One hop of callees in the request (entry 1 (a)) | yes, a prompt arm | | |
| Family layer in the sweep, skeleton and holes | | yes | |
| Judging the family under `consolidate_cluster` | | yes | asks "does one exist in part" (Use A's question) |
| Telling the pair judge | the `existing` unit | the company's size | one experiment, two arms |

## 3. Stages

Each stage lands alone. The first changes no verdict and no prompt.

### Stage 1 — open: the company in the finding and the report

`Company` in `model/`; `search` fills members from the bucket and the hits; `merge_emit`
carries it into `Finding`; `toki check` and the sweep report print it; the instruction text
says what it means; the spec's finding schema gains the field. Co-change and the class fact
wait. **Trigger:** either entry's trigger fires. About the size of one session.

### Stage 2 — open: `existing`

The near-both search and the `shared_home` check (2.2), report-only, in `search` and
`merge_emit`. **Trigger:** stage 1 has landed, and `f-b74ca9c0`'s pair is replayed to check
that it names `pipeline.using_build`.

### Stage 3 — open: the first experiment

Pre-registered, as the [experiment guide](../guides/running-an-experiment.md) says, on the
replay's set: positives, the four families the family entry names; negatives, toki's
per-grammar child loops, one-line flatten comprehensions and dev-only guards. Arms: (i) size
and spread alone, by a rule written first; (ii) the pair judge told the company's size;
(iii) the pair judge told `existing`. Co-change joins as a fourth arm if (i) cannot separate
the sets. **Trigger:** stages 1 and 2 have landed, and the judge prompt is next revised.

### Stage 4 — open: the family layer

An ADR amending ADR-0015, then the `FAMILIES` layer and the skeleton and holes (2.3, steps 2
and 3). **Trigger:** stage 3's arm (i) separates the sets, or a sweep's reader finds another
family.

### Stage 5 — open: judging the family

Phase 4 of the spec: the prompt, the schema's list of matches, `consolidate_cluster`
enabled. **Trigger:** stage 4 has run on a repository and the families it ranks first are
read by hand as real rules.

## 4. How to tell it worked

- **Use A.** On the pair of `f-b74ca9c0`, the finding names `pipeline.using_build` as
  `existing`; on the replay's findings whose decision was `extract`, a hand read says how
  many had an existing helper the finding now names, and how many `existing` units are
  noise (a short run near many things). Noise above the positives means a floor on the
  run's size, not a looser cut.
- **Use B.** Stage 3's arm (i): a rule on size and spread that puts the four families above
  every negative. Then the recorder's family is one line in a sweep report, not 74 pairs.
- **Both.** The agent's recorded decisions (`toki history`): fewer `extract` answers where a
  helper existed, and family findings answered `keep` with the family named, not each pair
  alone.
