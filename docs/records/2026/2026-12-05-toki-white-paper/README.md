---
kind: record
date: 2026-12-05
status: current
---

# toki: finding copies and near-copies in code that coding agents write

**Date:** 2026-12-05 · **Status:** a white paper on toki 0.2.0, running its v2 configuration. Like every record it is not revised. How the system
works now is in the [architecture](../../../reference/architecture.md) and
[diff-check pipeline](../../../reference/diff-check-pipeline.md) references. The HTML and PDF
in this folder are built from this file ([how](./BUILD.md)) and never edited by hand.

## Abstract

Coding agents often re-implement code that already exists, because they see a few files of a
repository, not all of it. The copies pile up and drift apart. toki is a tool that finds them.
It works in two ways. The *diff check* compares the functions an agent has just written or
changed with an index of the whole codebase, at a time when the copy is cheap to undo. The
*sliding sweep* compares every function and code block of the codebase with every other of
its kind, to list the copies already there. In signal-processing terms, the diff check is a
cross-correlation and the sweep an autocorrelation: the sweep forms a self-similarity matrix
of the codebase, masks the trivial matches, and reads copies off as peaks. Both paths send
their candidate pairs to an LLM judge, which gives each pair one of a fixed set of verdicts.
A third mechanism, *hash proof*, proves a short copy by an equal hash of four normalised
statements and tells the judge so. This paper describes the present system, places it among
clone detectors and code-review tools, and reports its use on one private TypeScript
repository. The evidence is thin: a handful of repositories, all TypeScript; settings each
chosen by one experiment; no measured recall for the sweep. toki is report-only today:
nothing it finds is handed to an agent to act on by itself.

## 1. The problem

A coding agent writes code from what is in its context window: the task, the files it has
opened, and what it has searched for. It rarely sees the whole repository. When the task
needs a helper, the cheapest path is to write one. If an equal helper already exists three
directories away, the agent has written a copy.

Recent studies measure this. Ma and colleagues built RepoReuse, a multi-turn benchmark, and
audited 3,000 agent turns: by the fifth turn, agents had left duplicated logic in 50.8% of
task chains, while pass rates barely moved [[1]](#r1). Tests do not catch a copy that works.
Huang and colleagues compared pull requests written by LLM agents with human ones: the agents'
were more redundant, since they often missed chances to reuse code, yet reviewers reacted to
them more neutrally or positively [[2]](#r2). Review does not reliably catch a copy either.

Industry figures point the same way, with caveats. GitClear, a vendor of code analytics,
reports "4x more code cloning" and a rise in copied and pasted lines from 8.3% to
12.3% of changes between 2021 and 2024, while lines moved in refactoring fell from 25% to
under 10% [[3]](#r3); its report a year earlier made the same point on 2020–2023 data
[[4]](#r4). These are a vendor's claims about its own customers' data. Google's
DORA survey for 2024 measures something else: it reports higher individual productivity
with AI adoption, but also estimates that each 25% rise in adoption goes with 1.5% lower
delivery throughput and 7.2% lower delivery stability, which its authors call contrary to
their expectations [[5]](#r5). DORA does not measure duplication, so it neither confirms nor
refutes GitClear; it shows that "more code, faster" and "better delivery" are not the same.

Copies cost more than their lines. Two copies of one rule drift: a fix lands in one and not
the other, and the codebase now holds two rules that differ by accident. A near-copy, the
same logic with renamed variables or one extra branch, is harder still to spot by eye.

So there are two needs. New code should be checked against the codebase when it is written,
while undoing a copy costs one edit. And the copies already in a codebase should be listed,
so that a person or a session can decide which to merge. toki serves both.

## 2. Design principles

toki is a Python tool that a coding session, or a harness that drives coding agents, runs
in any repository [[S1]](#s1). Eleven principles shape it, in five groups. They were drawn
from the design, the decisions and the results so far, rather than written up front
[[S25]](#s25). A principle is a broad approach; the spec's requirements (N1 to N6) and the
decisions are how it plays out in one place, and they are named below where they do.

*Overarching.* This applies to everything below.

- **Simplicity.** Prefer the simplest thing that does the job, in what is built, how it is
  structured and how it is used. A mechanism that does not earn its place is left out, as
  alignment is (Section 6.1), and the check builds what it needs the first time it runs
  (Section 6.3).

*Method.* How toki is built, what gets into it, and when it is trusted.

- **Evidence over assumption.** Choices are made by measurement, with the rule set before
  the run. Every setting in the v2 configuration cites the logged experiment that chose it, or
  says that no experiment tested it [[S4]](#s4) (Section 7).
- **Earn trust before autonomy.** The tool advises until its precision is measured. toki is
  report-only, and no verdict is enabled for an agent to act on by itself until a
  human-audited sample shows the precision the spec asks for (N1) [[S1]](#s1).

*Aim.* What the tool is for, and which trade-off it takes.

- **Precision before recall (N1).** A wrong finding costs more than a missed one. A missed
  copy is cheap; a forced bad abstraction, merging two functions that will change for
  different reasons, is expensive. So toki keeps its cuts high and asks an LLM judge about
  every pair before reporting it.
- **Correct at the cheapest point.** Catch a problem when undoing it costs least. The diff
  check runs when a copy is written, while undoing it costs one edit, and does not blame a
  change for a copy that was already there; the sweep lists the copies already in a codebase
  as a separate job.

*Structure.* How the solution divides the job.

- **Separate fact from judgement.** Prove, compute or declare what can be known; judge only
  what cannot. An equal hash proves a copy, and the judge is told (Section 6.2); scope comes
  from a module map, not from the judge [[S1]](#s1); a repository declares its deliberate
  copies (Section 5.2). A proof of copying is not a proof of worth, so the judge still decides
  whether a copy is worth acting on [[S6]](#s6).
- **Judgement where the context is.** A decision belongs to whoever can see enough to make
  it. The judge sees two pieces of code and nothing else, so it filters. The agent in the
  session sees the repository, so a report goes to that agent, which says what it would do
  and why. The user bears the result, so the agent changes nothing without the user's yes
  [[S7]](#s7).
- **Cheapest means first.** Spend the costly resource last, and bound it. Embeddings and
  hashes find the candidates; the model call, the costly step, comes last, bounded by the
  cuts, a cap on hash pairs, the sweep's judge-call budget and a verdict cache.

*Qualities.* Properties the finished solution must have.

- **Repeatable and traceable.** The same input gives the same answer, and every answer can
  be traced to its cause. Configurations are versioned (N4), a repository's own overrides
  are recorded with each run (Section 6.3), experiment logs are append-only, and the verdict cache keys each verdict on both units' code, the
  configuration version and the judge, so a rerun gives the same answer even though the
  judge's own answers vary (Section 6.1).
- **Never in the way.** The tool's failure or slowness must not cost its caller. The diff
  check runs inside the caller's review stage, after the agent writes code and before merge,
  and finishes within that stage's time budget (N2; 1,800 seconds in v2),
  which starts once the base commit's index is found or built [[S9]](#s9). If it errors or
  runs out of time, it returns no findings, logs the failure, and the review stage goes on
  (N6): toki never blocks a merge. Nothing waits on a sweep, so it has a
  judge-call budget instead, and keeps what it has judged when it fails (Section 4.7).
- **No new exposure (N5).** Using the tool sends the code to no one who does not already
  have it. Every network, model, database or file call sits in an adapter,
  and import contracts check this. The judges are cleared for any repository that a Claude
  coding agent already works on, under the account's accepted terms, since the judge sends
  code that agent has already sent [[S8]](#s8). The one hosted embedding service is used on
  public code only.

Two terms recur. A *finding* is one reported pair, with its locations, scores, verdict and
proposed change. The *delivery rule* says which findings an agent may act on by itself: an
enabled actionable verdict, high confidence, scores above the cuts (or a proof), a change
inside one module that touches no public API, and no dependency that the module map forbids
[[S1]](#s1). In v2 the list of enabled verdicts
is empty, so no finding passes the rule. Every finding except a `not_similar` one is shown to the
session for the user to decide on [[S7]](#s7), and none is acted on by an agent alone.

## 3. Two views of one operation: the diff check and the sweep

toki compares *units*. A unit is either a function with a body and a name (a declaration, a
method, or an arrow function assigned to a name) or a *sub-block*: a loop, an `if` with its
body, an `else` body, a `try`, `catch` or `finally` body, or a `case` of a switch, inside a
function [[S2]](#s2). Functions and sub-blocks are the two *levels*. A tree-sitter parser
finds them. Each unit is embedded as a vector, so that two units can be compared by the
cosine of their vectors.

The two paths do the same comparison on different inputs (Figure 1). The **diff check**
takes the units a diff adds or changes and compares each with every indexed unit of its
level, and with the diff's other units. It is like a cross-correlation: one signal, the new
code, slid against another, the codebase, looking for where they match. The **sweep**
compares every unit in scope with every other unit of its level: functions with functions,
sub-blocks with sub-blocks. That is an autocorrelation: the codebase against itself. Its
result is a self-similarity matrix, and copies show up as peaks.

![Two panels read top to bottom. Left, the diff check: diff units and the index both feed a comparison step, which gives candidate pairs (cross-correlation). Right, the sweep: in-scope units feed the same comparison step against themselves, which gives candidate groups (autocorrelation).](./figures/fig-1-two-paths.svg)

*Figure 1. Two paths, one operation. The diff check compares new code with the codebase; the
sweep turns the same comparison on the codebase itself. Schematic.*

Autocorrelation always has a peak at zero lag: every signal matches itself perfectly. The
useful structure is in the other peaks. The sweep has the same problem, and solves it the
same way: it masks the trivial peaks before it looks for real ones. A unit matches itself;
two sub-blocks of one function share its names and context; and a code block copied many
times would crowd every slot in a unit's list of near neighbours with exact copies. Section 4 shows
how each is masked.

The repository calls it "the sweep" [[S5]](#s5). "Sliding sweep" is
this paper's label for it, chosen for the correlation picture. Section 4.9 says where that
picture stops being accurate.

## 4. The sliding sweep, in detail

### 4.1 Scope

The sweep reads one commit's index build, the same build the diff check uses, and builds it
first if there is none [[S9]](#s9). A unit is in
scope when it passes the same noise filter as the diff check (at least 5 statements for a
function, 3 for a sub-block, and a path that matches none of the excluded globs, such as
tests, type declarations, generated and vendored code), and lies under a source root, `src`
by default, at any depth [[S2]](#s2).

### 4.2 The self-similarity matrix

Picture a square matrix with the in-scope units of one level on both axes, sorted so that
the units of each function sit together (Figure 2). Each cell holds how alike its two units
are. Three kinds of cell are masked before anything is read off. The diagonal is a unit
against itself. The square around the diagonal for each function holds two units of one
function, which share a context and say nothing about duplication. And, as Section 4.4
explains, a unit's own copies are masked when its near neighbours are sought. What is left
is mostly unremarkable, with a few peaks. toki looks for two kinds.

![A schematic grid with twelve sub-blocks on each axis, grouped into five functions A to E. The diagonal is masked dark grey; the cells inside each function's square are masked with grey hatching. One symmetric pair of cells is solid accent colour: an exact peak, a copy. Another symmetric pair is a lighter accent with a thick accent border: a soft peak, a near-copy.](./figures/fig-2-self-similarity-matrix.svg)

*Figure 2. The self-similarity matrix of one level. With the diagonal and the same-function
cells masked, a copy stands out as an exact peak and a near-copy as a soft one. Schematic: no
measured values.*

### 4.3 Exact peaks: copy groups

An exact peak is two units with equal *fingerprints*. A unit's fingerprint is a SHA-256 hash
of its normalised tokens: each identifier replaced by a placeholder numbered by first use
within the unit, each literal by its type, comments and layout dropped [[S2]](#s2). So two
units that differ only in names, literal values, formatting and comments share a fingerprint,
while a change to the logic, or to which names are the same, changes it.

A *copy group* is every in-scope unit of one level with one fingerprint, provided that each
has at least 20 named syntax nodes and the group spans two or more
functions. The node floor keeps out short idioms that are equal by accident. A sub-block
group whose members all sit inside the members of one function group is folded into that
group: two copied functions contain copied blocks, and listing those again says nothing new
[[S5]](#s5).

### 4.4 Soft peaks: near-copy groups

A soft peak is two units whose vectors are close but not equal. The vectors come from the
same embedding model as the diff check's (Section 6), on the original code, and are scaled
to unit length, so an inner product is a cosine. For each level the sweep computes every
inner product by brute force, 1,024 rows at a time. A pair joins a *near-copy group* when
each unit is in the other's 10 nearest neighbours and their cosine is at least 0.85
[[S2]](#s2).

Before the nearest neighbours are taken, the masks apply: units of the same function, a
unit's own copy-group mates, and, for sub-blocks, blocks whose functions share a function copy
group with the unit's function. The copy-group mask matters. Without it, a block copied ten
times would fill its own top-10 list with exact copies, and a near variant, the eleventh
nearest, would never surface. With it, near variants show up behind the exact copies, which
are already reported as a copy group.

### 4.5 From peaks to groups

Mutual pairs join into connected components: if `p` pairs with `q` and `q` with `r`, all
three form one group (Figure 3). Each group, copy or near-copy, then gets a *centre*: the
member with the highest summed cosine to the others, ties broken by id. The centre is paired
with each member outside its own function, and those pairs are what the judge sees. So a
group of `m` members costs at most `m − 1` judge calls, not one per edge, and no judged pair
joins two units of one function. In each pair, the side the judge treats as new is fixed (the
unit that is not exported, else the later id), so a rerun asks the same questions and the
verdict cache answers them.

![Three panels read left to right. First, units joined by mutual top-k pairs at the cut, with a one-way neighbour dropped. Second, the pairs form one connected group. Third, the centre is paired with each member outside its function; a member in the centre's own function gets no pair.](./figures/fig-3-peaks-to-groups.svg)

*Figure 3. From peaks to groups. Mutual pairs join into a group, and only the centre's pairs
to members in other functions go to the judge. Schematic.*

Groups are queued for judging: copy groups first, largest first by named nodes, then
near-copy groups by their best cosine.

### 4.6 Cost

An all-pairs comparison costs O(n²) per level. The sweep pays it in arithmetic, not in model
calls. On hono, a public TypeScript web framework, 311 functions and 713 sub-blocks were in
scope [[S20]](#s20); on the private repository of Section 8, 644 and 994 [[S17]](#s17). That
is about 0.6 million and 1.4 million inner products, by this paper's arithmetic, a few dense
matrix products on vectors of 1,024 dimensions. The cost that matters is the judge, one model
call per pair, and three things bound it. The mutual top-10 rule gives each unit at most ten
edges. The 0.85 cut keeps only close pairs. And the judge-call budget, 300 calls by default, caps
the run. On hono the sweep made 98 judge calls for 67 groups and
took 7 minutes 38 seconds, under v1 with five more directories excluded (Section 5.3) [[S20]](#s20).

The sweep's four settings (the node floor, the neighbour count, the cut and the budget) are
toki's defaults, not part of the v2 configuration, so v2 runs them as they are [[S3]](#s3). They were taken from one logged experiment step
on two repositories, which failed its rule; Section 7 says what that means.

### 4.7 Report-only, without a time budget or fail-open

The sweep writes a ranked JSON report and nothing else. It adds nothing to the suppression
list and changes no code [[S5]](#s5). It also sets aside two of the diff check's
requirements, N2 and N6,
for reasons that hold for an offline scan. The review stage's time budget does not apply,
because nothing waits on a sweep; a sweep of a real repository takes many minutes, mostly in
sequential judge calls, and a 120-second cut would end it early, and on a larger repository so might 1,800
seconds. It does
not fail open, because failing open means returning nothing, which would throw away every
judged pair of a long run. Instead a failed judge call leaves its pair unjudged and is counted;
three failures in a row stop the judging, and the report keeps everything judged so far. A
setup error, such as a malformed deliberate-copies file, stops the sweep before any judge
call, with a message that names the fix and no report.

### 4.8 What the sweep does not use

The sweep does not use hash proof (Section 6.2). Its copy layer finds whole units with equal
fingerprints. Its pairs reach the judge without a proof line, and under v2's prompt they are
asked exactly as a pair without a proof is asked by the diff check [[S6]](#s6).

### 4.9 Where the analogy breaks

A true autocorrelation shifts a signal against itself over every offset. The sweep does not.
It compares fixed syntactic units: whole functions and whole sub-blocks, as the parser cuts
them. A stretch of statements copied into two otherwise different functions, and not aligned
with a sub-block boundary, is diluted: each function's vector also carries everything around
the stretch, and neither fingerprint matches. Sub-blocks recover the case where the copy is a
whole loop or branch (the worked example in Section 5.3 is one), not the general case.
Hash proof's runs of four statements slide over a function one statement at a time, which is
much closer to a literal convolution; but they belong to the diff check, and the sweep does
not use them [[S6]](#s6).

## 5. Judging and reporting groups

### 5.1 The chain

After grouping, four more filters run (Figure 4) [[S2]](#s2).

![Five steps read top to bottom: group, deliberate, suppress, judge within 300 calls, emit. Emit gives each group one of four statuses: delivered (accent), intentional, unjudged, left out.](./figures/fig-4-sweep-chain.svg)

*Figure 4. The sweep chain. A judge-call budget bounds the cost, each group ends in one of
four statuses, and nothing is written back.*

- **Deliberate.** Some code is kept in two places on purpose: a deprecated module beside its
  successor, or a package that must not depend on another. The target repository can declare
  such places in a file of its own, as entries of two or more path globs with a reason. A pair
  whose two files match two different globs of one entry is left out, and the report counts
  what each entry left out [[S5]](#s5).
- **Suppress.** Pairs on toki's suppression list are dropped, and verdicts already in the
  verdict cache are attached, so a rerun pays only for new pairs. The sweep writes its new
  verdicts to the cache and nothing to the suppression list [[S2]](#s2). (No part of toki
  writes the suppression list yet [[S23]](#s23).)
- **Judge.** The judge is Claude Sonnet, in a blind call: an empty directory, no tools,
  no settings [[S4]](#s4), [[S10]](#s10). It answers with a *verdict*,
  one of `reuse_existing` (the new code should call the existing code), `extract_shared` (both
  should call a new shared helper), `intentional` (alike on purpose) or `not_similar`, with a
  confidence, reasoning, a proposed change and the matched lines. Groups are judged whole, in
  queue order. A group whose uncached pairs do not fit in what is left of the 300-call budget
  is skipped, and the sweep goes on to later groups that do fit.
- **Emit.** Each group gets one status. *Delivered*: a pair was judged `reuse_existing` or
  `extract_shared`. *Unjudged*: no pair was confirmed and some pair has no verdict (the budget,
  or a failed call). *Left out*: every pair was judged `not_similar`; such groups are counted,
  not listed. *Intentional*: everything else, that is every pair judged, none confirmed, and at
  least one `intentional`. The intentional groups are listed, not dropped, because the judge is
  known to call some real copies `intentional` [[S5]](#s5).

A *roll-up* closes the report. It merges delivered groups whose confirmed code nests in one
file (a whole function and the blocks inside it are likely one problem) and lists the files
that hold several findings. It uses no model and makes no new verdict [[S2]](#s2).

### 5.2 Why the deliberate-copies file exists

hono shows why. Its deprecated core adapters copy their successor packages on purpose until
the next major version removes them, and the two cannot share code. In the first trial of the
sweep's copy and near-copy layers, 20 of hono's 24 delivered copy groups were read, a seeded
sample, and all 15 of its delivered near-copy groups. Of those, 15 copy groups and 5 near-copy
groups paired those adapters with their successors, and the audit read all of them as not
worth acting on [[S19]](#s19), [[S18]](#s18). One declaration, "the core adapters copy the adapter
packages", now covers them: on the product sweep's hono run, that entry left out 46 pairs and
30 whole groups [[S20]](#s20). On the private repository of Section 8, by contrast, the
audit read every delivered copy group as worth acting on [[S18]](#s18).

### 5.3 A worked example on hono

The hono report below comes from toki's v1 configuration with five more excluded
directories (docs, examples, scripts, benchmarks, temporary files) [[S20]](#s20). The
sweep's mechanism is the same under v2: the same embedding model, the same sweep settings,
and a prompt that asks an unproven pair what v1's prompt asked it. One thing has changed since:
the run predates the copy-group mask of Section 4.4. Neither group below depends on it. A copy
group is unaffected, and the mask can only free slots in a top-10 list, so a pair that was
mutual stays mutual (its group could gain members). Verdicts are the judge's at the time of
the run; the judge's answers vary from call to call.

The run judged 67 groups in 98 calls. Regenerated from its verdict cache under the current
reporting rule, it delivered 12 groups, listed 29 as intentional and left out 26 [[S21]](#s21).
Two of the delivered groups follow.

**A copy group.** The JWT and JWK middleware (`src/middleware/jwt/jwt.ts` and
`src/middleware/jwk/jwk.ts`) each read a token from a cookie, plain or signed, with or without
prefix options, in an identical 22-line `else if (options.cookie)` branch. Its first lines:

```ts
} else if (options.cookie) {
  if (typeof options.cookie == 'string') {
    token = getCookie(ctx, options.cookie)
  } else if (options.cookie.secret) {
    if (options.cookie.prefixOptions) {
      token = await getSignedCookie(
```

The two branches are sub-blocks of 110 named nodes with equal fingerprints, in two different
functions, so they form a copy group of two. The whole middleware functions differ, so only
the block level finds the copy. The judge answered `extract_shared` at medium confidence: "The
two blocks are line-for-line identical. … This is the same logic in the jwt and jwk
middlewares, and it would change for the same reasons", and proposed a shared helper such as
`getTokenFromCookie(ctx, options.cookie)` [[S21]](#s21).

**A near-copy group.** In `src/jsx/utils.ts`, `isValidAttributeName` and
`isValidStylePropertyName` each scan a name for allowed characters, fall back to a regular
expression on the first other character, and cache a valid name. Their loops are the same but
for the regular expression, the cache, and two characters, `.` and `:`, that attribute names
also allow:

```ts
for (let i = 0; i < len; i++) {
  const c = name.charCodeAt(i)
  if (
    !(
      (c >= 0x61 && c <= 0x7a) || // a-z
      (c >= 0x41 && c <= 0x5a) || // A-Z
      (c >= 0x30 && c <= 0x39) || // 0-9
      c === 0x2d || // -
      c === 0x5f // _
```

The fingerprints differ, so there is no exact peak. The two loop sub-blocks are in each other's
ten nearest neighbours at cosine 0.939, a soft peak. The judge answered `extract_shared` at low
confidence, proposed a shared validator factory, and added a caution: "The loops are small,
though, and are hot-path code that may be deliberately inlined for performance" and so
"Benchmark first" [[S21]](#s21). When the sweep's first trial was audited, its reader labelled
this pair worth acting on [[S18]](#s18). The low confidence alone would keep it from an agent
under the delivery rule, which is the intended split: the judge filters, and a person decides.

## 6. The diff check, with hash proof

### 6.1 The stages under v2

The diff check is a chain of eight filters, each a module, with every external service
behind a port [[S2]](#s2). Every setting in the v2 configuration cites the logged experiment
that chose it, or says that no experiment tested it [[S4]](#s4). Table 1 reads the file setting by setting.

*Table 1. The diff check's settings in v2, and where each comes from.*

| Stage | Setting in v2 | Source |
|---|---|---|
| 1. Map units | tree-sitter TypeScript parser: functions and sub-blocks the diff adds or changes; pre-change versions excluded | Spec F1, F3 |
| 2. Prepare | at least 5 statements (function) or 3 (sub-block); tests, declarations, generated and vendored files excluded; original code, not normalised | Floors untested (v0 values); representation from E1 [[S12]](#s12) |
| 2. Prepare | hash proof on: runs of 4 statements of at least 30 named nodes | S1 [[S15]](#s15) |
| 3. Embed | `Qwen/Qwen3-Embedding-0.6B`; no transform beyond unit length | E4 [[S11]](#s11); E1 [[S12]](#s12) |
| 4. Search | top 10 per unit, cosine at least 0.65; at most 3 hash pairs per diff function | Top 10 untested below 10; threshold S18b [[S14]](#s14); cap S1 [[S15]](#s15) |
| 5. Suppress | suppression list and verdict cache; drift past 0.1 cosine distance re-raises a pair | Drift untested (v0 value) |
| 6. Align | off: Smith-Waterman reranking gave fewer hits, worse localisation and no precision gain | E2 [[S13]](#s13) |
| 7. Judge | Claude Sonnet 5.5 at medium effort; a prompt that tells the judge of a proof (Section 6.2) | Model S18b [[S14]](#s14); prompt S2 [[S16]](#s16) |
| 8. Merge and emit | overlapping findings merged to the widest; no verdict enabled for an agent to act on (report-only) | Spec, rollout phase 1 |
| Pipeline | time budget 1,800 s, interim | S18b [[S14]](#s14) |

The verdict cache keys on both units' exact code, in order, plus the configuration version
and the judge's identity, so a rerun of unchanged code costs no call, and a changed judge
setting never reuses another judge's verdict [[S2]](#s2). The suppression list keys on both
units' fingerprints, so an entry survives a move or a rename [[S2]](#s2).

### 6.2 Hash proof

Cosine search misses short copies. The noise filter never indexes a function under five
statements, and the judge tends to call a short copy it does see `intentional`, as too small
to share [[S6]](#s6). Hash proof addresses both (Figure 5).

![Read top to bottom. A run of four statements slides one statement at a time over function A (seven statements) and function B (eight). A's run 3 and B's run 2 have equal hashes, in the accent colour. This proves a copy, verbatim or renamed, whatever the cosine, and the judge is told the proof.](./figures/fig-5-hash-proof.svg)

*Figure 5. Hash proof. Equal hashes of a four-statement run prove two functions a copy
whatever their cosine, and the judge is told so; it still decides whether the copy is worth
acting on. Schematic.*

A *run* is four consecutive statements of a function or a sub-block, taken at every start
position (stride 1). A run whose statements hold at least 30 named syntax nodes is normalised,
as for the fingerprint but numbering identifiers within the run, and hashed. A *proof* is two
runs with equal hashes. It is *verbatim* when the runs' tokens are also equal as written, and
*renamed* otherwise. A proof pairs the two functions that hold the runs, whatever their
cosine, and it reaches functions under the five-statement floor: such a function is kept in
the index as a *hash-only* unit, stored whole but with no vector [[S6]](#s6).

Three rules bound the cost. From each set of functions sharing a hash, one is chosen: an
indexed function before another function of the same diff, so that the original is named
rather than a second new copy; then the one in the same module, and so on. Each diff function
gets at most three hash pairs, largest run first. And a changed function whose earlier version
already had the same match is not paired again, since that copy was already there.

A proof shows copying, not worth. So a proven pair still goes to the judge, which is told:
under v2's prompt, its request carries one line naming the equal region and saying that size
alone is no reason to answer `intentional`; for a verbatim proof, `not_similar` is not
allowed. For a pair without a proof, the prompt's text is byte for byte that of the earlier
one [[S6]](#s6). Hash proof is a part of the diff check only. It is separate from the sweep,
which neither builds nor reads runs.

### 6.3 In a coding session

The diff check is meant to run inside a coding session's own review, once the agent's work
is what it means to commit and before it proposes the commit [[S9]](#s9). It checks all the
work on the branch, committed or not, against the point where the branch left the main
branch. To leave the repository as it was, it records the work as a commit that no branch
points at. It builds the base commit's index the first time that index is needed, and a
sweep of the same commit reuses it.

The findings go back to the agent as advice, not instructions. The agent decides each one
with evidence from the repository: reuse the existing code, extract a shared one, or keep
both, which is the default. It reports its decision and changes nothing without the user's
yes [[S7]](#s7). The agent's decision and the user's answer (whether the finding is a real
copy, and whether it led to a change) are saved with the run, outside the repository, and
can be counted without code to give figures like those of Section 8. A repository may
adjust a few settings that cannot make a stored index or verdict wrong, such as its source
folders or the time budget; each run records them.

## 7. Evaluation

toki's settings were chosen by logged experiments, each with a question, a rule set before the
run, a frozen configuration and a decision. Table 2 lists those behind v2 and the sweep. One
of them failed its rule: the sweep's step 1 asked for a pooled precision of 0.8 on each
layer, and got 0.57 for copy groups and 0.76 for near-copy groups. The sweep was then built
by a separate decision, outside that rule, as a report-only list of leads, with a way to
declare deliberate copies [[S5]](#s5), [[S18]](#s18). Its four settings are step 1's fixed
values; of them, only the 0.85 cut was checked afterwards, by the sample below it. All
targets are TypeScript, except POJ-104, a set of C and C++ programs used only to compare
embedding models and transforms.

*Table 2. The measurements behind v2 and the sweep. "Worth" means labelled worth acting on;
who labelled each row is said below the table.*

| Question | Data | Result | Source |
|---|---|---|---|
| Which embedding model | hono re-implementation sets; POJ-104 | Qwen3-0.6B the only model at 80% precision on both hono sets (0.861, 0.816); judged recall tied | E4 [[S11]](#s11) |
| Original or normalised code | the same sets | Normalising lost retrieval recall; original kept, no transform | E1 [[S12]](#s12) |
| Does alignment help | the same sets | No precision gain beyond one flag in about 30; fewer hits | E2 [[S13]](#s13) |
| Search cut | 90 judged cases | 0.65, the highest round cut keeping every hit; tuned in-sample | S18b [[S14]](#s14) |
| Hash proof's yield and cost | real copied fragments from typeorm, mikro-orm, ionic-framework | Runs at 30 nodes reach 12 of the 14 worth copies the floor drops, at 0.242, 0.063 and 0.089 extra pairs per patch | S1 [[S15]](#s15) |
| Does telling the judge the proof help | 97 proven held-out duplications | 30 of 58 worth pairs judged actionable against 17 untold (95% interval of the gain 0.104 to 0.333); 1 more of 39 not worth | S2 [[S16]](#s16) |
| Sweep precision | every delivered copy and near-copy group on hono and the private repository, except hono's copy groups: a seeded 20 of 24 | Pooled 20 of 35 copy groups and 22 of 29 near-copy groups worth; with hono's deliberate copies left out, 20 of 20 and 22 of 24 | Step 1 audit [[S18]](#s18) |
| Sweep loss below the cut | 50 sampled pairs between cosine 0.65 and 0.85 per repository | 3 of 50 worth on hono, 1 of 50 on the private repository | Step 1 [[S19]](#s19), [[S17]](#s17) |

The sweep's figures come from step 1, which ran under v1 with the experiment scripts that the
product sweep's grouping was later ported from, at the same sweep settings; the judge's
prompt for an unproven pair is the same under v2. The hash-proof judge test proved pairs at a
floor of 20 nodes; on the slice that reaches v2's floor of 30, the gain was 26 of 47 against
16 [[S16]](#s16).

The labels come from different readers. The hash-proof rows use labels written blind, before
any score or verdict, by one labeller; the user then read every held-out case labelled not
worth and a seeded 10 of those labelled worth, and their call replaced the label
[[S26]](#s26), [[S16]](#s16). The sweep-precision row uses Claude's blind hand reads, which the user then
agreed or disagreed with, seeing Claude's label and reason, so that audit was not blind; the
user changed 5 of 64 labels [[S18]](#s18). The below-cut samples are Claude's blind hand reads
alone, with no audit by the user [[S19]](#s19), [[S17]](#s17).

Where the evidence is thin:

- **Few repositories, all TypeScript.** The diff check was tuned on hono, the hash proof on
  three more public repositories, the sweep on hono and one private repository.
- **One experiment step per setting.** Each setting was chosen by one step, usually on one
  set, and the search cut was tuned in-sample with a margin of 0.018.
- **Few readers.** Each label comes from one reader, Claude or one labeller, with at most a
  partial audit by the user, and the sweep's audit saw Claude's labels.
- **No measured recall for the sweep.** The only estimate of what it misses is the 50-pair
  sample below the 0.85 cut, which suggests that about 60 worth pairs are lost on hono, at
  most about 160, and about 70 on the private repository, at most about 350 [[S19]](#s19),
  [[S17]](#s17).
- **No precision claim.** The spec asks for 80% on a human-audited sample of 100 or more
  findings before trusting report-only output [[S1]](#s1). The sweep's audited samples are 20
  to 35 groups each, and the decision that built it says so: its report is a list of leads
  [[S5]](#s5).
- **Nothing delivered yet.** No verdict is enabled, so no agent has acted on a finding
  by itself, and the loop the spec describes for that case is unmeasured.
- **A noisy judge.** The judge sends no sampling settings, and a fresh call turned 5 of 11
  missed cases actionable in one check [[S14]](#s14). The verdict cache makes reruns
  repeatable; it does not make the first answer right.

## 8. In use: a private TypeScript repository

<!-- PENDING: the trial counts from the user. -->

This section reports toki on one private TypeScript repository, used by one person,
report-only. It shows that the system runs end to end on private code it was not tuned on.
It is not a general precision or recall figure. Only counts, rates, timings and verdict
tallies are given; the repository's code, names and findings stay outside this paper
[[S10]](#s10). The figures are from the trial record [[S22]](#s22).

## 9. Related work

toki has not been benchmarked against any of the systems below. This section compares
designs, not measured results. Where vendors' documentation is cited, its statements are
claims.

**Self-comparison.** Comparing a body of code with itself is old. Church and Helfman's Dotplot
drew a text or program against itself, so that repeated material shows up as diagonals and
squares, at the scale of millions of lines [[6]](#r6). Baker's `dup` found exact and
*parameterized* matches, copies whose identifiers are systematically renamed, over lines and
tokens of large systems [[7]](#r7). Schleimer, Wilkerson and Aiken's winnowing hashes every
k-gram and keeps the minimum hash of each sliding window as a fingerprint, guaranteeing that
any match above a length is found; it underlies the MOSS plagiarism service [[8]](#r8). toki's
sweep inherits the self-comparison; hash proof inherits the rest. Its runs are k-grams of
statements rather than tokens, its normalisation numbers identifiers as parameterized matching
does, and its proof is an equal hash. What toki adds is around the comparison, not in it:
masking of trivial matches including a unit's own copies, mutual nearest neighbours instead
of a single threshold, connected groups with a centre, copies a repository declares
deliberate, an LLM's judgement of whether a copy is worth acting on, and a budget for that
judgement. Winnowing is stronger where toki is weakest: it finds a copied stretch at any
offset, inside any function.

**Clone detectors.** Research detectors are mature and scale far beyond toki's trials.
CCFinder normalises a token stream and compares it [[9]](#r9); NiCad pretty-prints and
normalises code, then compares lines with a difference threshold to catch near-miss clones
[[10]](#r10); Deckard clusters vectors of syntax-tree node counts with locality-sensitive
hashing [[11]](#r11); SourcererCC indexes code blocks' tokens and scales to 250 million lines
on a workstation [[12]](#r12); Siamese combines several code representations into a search
engine with incremental indexing [[13]](#r13); CCAligner finds clones with large gaps
[[14]](#r14). Murakami and colleagues applied Smith-Waterman alignment to hashed statements to
find gapped clones [[15]](#r15), the same algorithm as toki's alignment stage, which v2 leaves
off (Section 6.1). These tools are measured on BigCloneBench, about six million validated
clone pairs in its first release [[16]](#r16); toki has not run it. toki shares their units (functions and blocks)
and their normalisation. It differs in its goal: a small number of judged pairs, each with a
verdict tied to an action, rather than every clone pair. The clone detectors are stronger in
scale, speed, language coverage and measured recall.

**Detection at change time.** iClones detects clones incrementally across versions, reusing
the previous version's analysis [[17]](#r17). Barbour, Yuan and Zou proposed just-in-time clone
detection for large systems [[18]](#r18). SourcererCC-I is an IDE plug-in that finds a method's
clones while the developer works [[19]](#r19). AntiCopyPaster watches pasted code in the IDE
and suggests Extract Method when a classifier deems it worthwhile, at an F-score of 0.82 on 13
Apache projects [[20]](#r20). A 2025 study of code review found that clones often appear early
in a review and survive it [[21]](#r21). toki shares the moment: it checks a change, not the
repository. It differs in its reader, a coding agent rather than a developer at an IDE; in its
output, JSON verdicts with proposed changes; and in working within a review stage's time budget
and failing open. AntiCopyPaster's classifier for whether to extract is the closest analogue
to toki's judge, and it was trained and measured on far more data.

**Commercial tools.** SonarQube's documentation defines a duplicated block as at least 100
successive duplicated tokens over at least 10 lines for most languages, or 10 successive
statements for Java, ignoring indentation and string literals [[22]](#r22). PMD's CPD is
token-based, with a minimum token count and options to ignore identifiers, and now uses
Karp-Rabin matching [[23]](#r23). jscpd's documentation describes a Rabin-Karp rolling hash
with defaults of 50 tokens and 5 lines [[24]](#r24). These tools report exact and near-exact
copies quickly and in many languages; toki's copy layer is closest to them. Among AI review
tools, Qodo's documentation lists a "Duplicated Logic Agent" that "flags repeated code across a
repository" [[25]](#r25). Greptile's documentation describes a graph of the whole repository
used to reference similar patterns, without an explicit claim to flag duplication
[[26]](#r26). CodeRabbit's documentation describes code-graph analysis and an opt-in feature
that simplifies a pull request's changed files; we found no claim that it detects duplicates
across a codebase [[27]](#r27). How any of these decides what to report is not documented
in enough detail to compare with toki's mechanism.

**Embeddings and LLM judges.** Pretrained code models such as CodeBERT [[28]](#r28) and
UniXcoder [[29]](#r29) embed code for search, and CodeXGLUE's POJ-104 task measures how well an
embedding retrieves programs that solve the same problem [[30]](#r30). LLMs have been tested as
clone detectors directly: Zhang and Saber found GPT-4 ahead of GPT-3.5 on BigCloneBench and
GPTCloneBench but both weak on semantic clones [[31]](#r31); HyClone screens pairs with an LLM,
then executes them on generated inputs [[32]](#r32); and Zhu and colleagues found, for most models, over
90% of LLM clone judgements unchanged across five submissions [[33]](#r33). Retrieve-then-judge is a
known shape: Venuta and colleagues benchmark first-stage recall for large-scale code-to-code
search before reranking [[34]](#r34), and VulCoCo retrieves functions like known vulnerable
ones by embedding and has an LLM validate each [[35]](#r35). SSCD replaces pairwise neural
comparison with a nearest-neighbour search over BERT embeddings, and locates clones in
BigCloneBench's 320 million lines in under three hours [[36]](#r36). toki follows the
retrieve-then-judge shape at a far smaller scale. It adds a
proof told to the judge, a fixed verdict set tied to actions, a delivery rule, a verdict cache
and a suppression list. It lacks execution-based checks, which HyClone has, and a study of its
own judge's stability.

**Novelty.** We found no published system that combines a masked self-similarity sweep of a
codebase, mutual-nearest-neighbour groups with a judged centre, repository-declared deliberate
copies and a judge-call budget. We searched the web for the sources above and for
combinations of their terms (self-similarity, mutual nearest neighbours, clone detection, LLM
judge, coding agents, code reuse, validation budget), and checked each source cited here against its abstract, its publisher's record or
its documentation. That search was not systematic, and the absence of a match is not proof.

## 10. Limits

- **TypeScript only.** Only a TypeScript parser exists. Another language needs a parser
  adapter, its own noise filter and a fresh check of the cuts, which were set on TypeScript
  [[S23]](#s23).
- **Fixed units.** As Section 4.9 says, a stretch copied inside two otherwise different
  functions, and not aligned with a sub-block, is diluted in the sweep. Hash proof finds it in
  the diff check only, and only when it holds four statements and 30 named nodes.
- **Copies too short for a run.** A function of fewer than four statements has no run, so a
  one-line rule repeated across small functions is still missed [[S6]](#s6), [[S24]](#s24).
- **The judge sets copies aside.** Told the proof, the judge still called half the worth
  copies not actionable in its test [[S16]](#s16), and on hono it called at least two groups that
  the step 1 audit had labelled worth acting on `intentional` [[S21]](#s21).
- **The sweep's copies are not told their proof.** Its exact copy groups reach the judge as
  plain pairs [[S23]](#s23).
- **Nothing writes the suppression list.** An `intentional` verdict is remembered only by the
  verdict cache, until either unit changes [[S23]](#s23).
- **Thin evidence.** See Section 7: few repositories, one experiment step per setting, no
  measured recall for the sweep, audited samples far below the spec's 100.

## References

**Published work**

1. <a id="r1"></a>D. Ma, S. Wang, X. Huang, Z. Wang, Y. Wang, L. Si, X. Wei, W. Zhang. "Do Coding Agents Reuse Existing Code or Reinvent the Wheel?" arXiv:2609.35357, 2026. <https://arxiv.org/abs/2609.35357>
2. <a id="r2"></a>H. Huang, P. Jaisri, S. Shimizu, L. Chen, S. Nakashima, G. Rodríguez-Pérez. "More Code, Less Reuse: Investigating Code Quality and Reviewer Sentiment towards AI-generated Pull Requests." arXiv:2601.21276, 2026. <https://arxiv.org/abs/2601.21276>
3. <a id="r3"></a>GitClear. "AI Copilot Code Quality: 2025 Look Back at 12 Months of Data." Vendor report, 2025. <https://www.gitclear.com/ai_assistant_code_quality_2025_research>
4. <a id="r4"></a>GitClear. "Coding on Copilot: 2023 Data Suggests Downward Pressure on Code Quality (incl 2024 projections)." Vendor report, 2024. <https://www.gitclear.com/coding_on_copilot_data_shows_ais_downward_pressure_on_code_quality>
5. <a id="r5"></a>Google DORA. "Accelerate State of DevOps Report 2024." 2024, pp. 39–40. <https://dora.dev/research/2024/dora-report/>
6. <a id="r6"></a>K. W. Church, J. I. Helfman. "Dotplot: a program for exploring self-similarity in millions of lines of text and code." Journal of Computational and Graphical Statistics 2, 1993, pp. 153–174. doi:10.1080/10618600.1993.10474605
7. <a id="r7"></a>B. S. Baker. "On finding duplication and near-duplication in large software systems." Proc. WCRE 1995, pp. 86–95. doi:10.1109/WCRE.1995.514697
8. <a id="r8"></a>S. Schleimer, D. S. Wilkerson, A. Aiken. "Winnowing: local algorithms for document fingerprinting." Proc. ACM SIGMOD 2003, pp. 76–85. doi:10.1145/872757.872770
9. <a id="r9"></a>T. Kamiya, S. Kusumoto, K. Inoue. "CCFinder: A Multilinguistic Token-Based Code Clone Detection System for Large Scale Source Code." IEEE TSE 28, 2002, pp. 654–670. doi:10.1109/TSE.2002.1019480
10. <a id="r10"></a>C. K. Roy, J. R. Cordy. "NICAD: Accurate Detection of Near-Miss Intentional Clones Using Flexible Pretty-Printing and Code Normalization." Proc. ICPC 2008, pp. 172–181. doi:10.1109/ICPC.2008.41
11. <a id="r11"></a>L. Jiang, G. Misherghi, Z. Su, S. Glondu. "DECKARD: Scalable and Accurate Tree-Based Detection of Code Clones." Proc. ICSE 2007, pp. 96–105. doi:10.1109/ICSE.2007.30
12. <a id="r12"></a>H. Sajnani, V. Saini, J. Svajlenko, C. K. Roy, C. V. Lopes. "SourcererCC: Scaling Code Clone Detection to Big-Code." Proc. ICSE 2016, pp. 1157–1168. doi:10.1145/2884781.2884877
13. <a id="r13"></a>C. Ragkhitwetsagul, J. Krinke. "Siamese: scalable and incremental code clone search via multiple code representations." Empirical Software Engineering 24, 2019, pp. 2236–2284. doi:10.1007/s10664-019-09697-7
14. <a id="r14"></a>P. Wang, J. Svajlenko, Y. Wu, Y. Xu, C. K. Roy. "CCAligner: A Token Based Large-Gap Clone Detector." Proc. ICSE 2018, pp. 1066–1077. doi:10.1145/3180155.3180179
15. <a id="r15"></a>H. Murakami, K. Hotta, Y. Higo, H. Igaki, S. Kusumoto. "Gapped code clone detection with lightweight source code analysis." Proc. ICPC 2013, pp. 93–102. doi:10.1109/ICPC.2013.6613837
16. <a id="r16"></a>J. Svajlenko, J. F. Islam, I. Keivanloo, C. K. Roy, M. M. Mia. "Towards a Big Data Curated Benchmark of Inter-project Code Clones." Proc. ICSME 2014, pp. 476–480. doi:10.1109/ICSME.2014.77
17. <a id="r17"></a>N. Göde, R. Koschke. "Incremental Clone Detection." Proc. CSMR 2009, pp. 219–228. doi:10.1109/CSMR.2009.20
18. <a id="r18"></a>L. Barbour, H. Yuan, Y. Zou. "A Technique for Just-in-Time Clone Detection in Large Scale Systems." Proc. ICPC 2010, pp. 76–79. doi:10.1109/ICPC.2010.13
19. <a id="r19"></a>V. Saini, H. Sajnani, J. Kim, C. Lopes. "SourcererCC and SourcererCC-I: Tools to Detect Clones in Batch mode and During Software Development." Proc. ICSE 2016 Companion, pp. 597–600. doi:10.1145/2889160.2889165
20. <a id="r20"></a>E. A. AlOmar, A. Ivanov, Z. Kurbatova, Y. Golubev, M. W. Mkaouer, A. Ouni, T. Bryksin, L. Nguyen, A. Kini, A. Thakur. "AntiCopyPaster: Extracting Code Duplicates As Soon As They Are Introduced in the IDE." Proc. ASE 2022. doi:10.1145/3551349.3559537
21. <a id="r21"></a>I. Uchoa, D. Sousa, M. Paixao, P. Maia, A. Uchôa, C. Ragkhitwetsagul. "An Exploratory Study on the Lifecycle of Code Clones During Code Review." Proc. SBES 2025.
22. <a id="r22"></a>SonarSource. "Metrics definition" (Duplications), SonarQube Server documentation. <https://docs.sonarsource.com/sonarqube-server/latest/user-guide/code-metrics/metrics-definition/>
23. <a id="r23"></a>PMD. "Finding duplicated code with CPD." PMD documentation. <https://pmd.github.io/pmd/pmd_userdocs_cpd.html>
24. <a id="r24"></a>jscpd. Package README, version 5.4.3. <https://www.npmjs.com/package/jscpd>
25. <a id="r25"></a>Qodo. "Qodo platform architecture." Qodo documentation. <https://docs.qodo.ai/core-concepts/qodo-platform-architecture>
26. <a id="r26"></a>Greptile. "Key features" and "Graph-based codebase context." Greptile documentation. <https://www.greptile.com/docs/code-review/key-features>
27. <a id="r27"></a>CodeRabbit. "Code review overview" and "Simplify." CodeRabbit documentation. <https://docs.coderabbit.ai/guides/code-review-overview>
28. <a id="r28"></a>Z. Feng, D. Guo, D. Tang, N. Duan, X. Feng, M. Gong, L. Shou, B. Qin, T. Liu, D. Jiang, M. Zhou. "CodeBERT: A Pre-Trained Model for Programming and Natural Languages." Findings of EMNLP 2020, pp. 1536–1547. doi:10.18653/v1/2020.findings-emnlp.139
29. <a id="r29"></a>D. Guo, S. Lu, N. Duan, Y. Wang, M. Zhou, J. Yin. "UniXcoder: Unified Cross-Modal Pre-training for Code Representation." Proc. ACL 2022, pp. 7212–7225. doi:10.18653/v1/2022.acl-long.499
30. <a id="r30"></a>S. Lu, D. Guo, et al. "CodeXGLUE: A Machine Learning Benchmark Dataset for Code Understanding and Generation." NeurIPS 2021 Datasets and Benchmarks; arXiv:2102.04664. <https://arxiv.org/abs/2102.04664>
31. <a id="r31"></a>Z. Zhang, T. Saber. "Assessing the Code Clone Detection Capability of Large Language Models." Proc. ICCQ 2024, pp. 75–83. doi:10.1109/ICCQ60895.2024.10576803
32. <a id="r32"></a>Y. Liang, R. Ying, T. Taniguchi, G. Lyu, Z. Cui. "HyClone: Bridging LLM Understanding and Dynamic Execution for Semantic Code Clone Detection." arXiv:2508.01357, 2025. <https://arxiv.org/abs/2508.01357>
33. <a id="r33"></a>W. Zhu, N. Yoshida, E. Choi, Y. Matsubara, H. Takada. "An Empirical Study of LLM-Based Code Clone Detection." arXiv:2511.01176, 2025. <https://arxiv.org/abs/2511.01176>
34. <a id="r34"></a>L. Venuta, F. Tosoni, P. Ferragina. "Recall Before Rerank: Benchmarking Deep Learning Models for Large-Scale Code-to-Code Retrieval." arXiv:2606.27401, 2026. <https://arxiv.org/abs/2606.27401>
35. <a id="r35"></a>T. Bui, Y. N. Tun, T. P. Nguyen, Y. Su, F. Thung, Y. Li, H. W. Ang, Y. Yin, F. Liauw, L. K. Shar, E. L. Ouh, T. Zhang, D. Lo. "VulCoCo: A Simple Yet Effective Method for Detecting Vulnerable Code Clones." arXiv:2507.16661, 2025. <https://arxiv.org/abs/2507.16661>
36. <a id="r36"></a>M. Chochlov, G. A. Ahmed, J. V. Patten, G. Lu, W. Hou, D. Gregg, J. Buckley. "Using a Nearest-Neighbour, BERT-Based Approach for Scalable Clone Detection." Proc. ICSME 2022; arXiv:2309.02182. <https://arxiv.org/abs/2309.02182>

**toki's own sources** (in this repository)[^name]

- <a id="s1"></a>[S1] The specification: [toki-diff-driven-similar-function-detection.md](../../../specifications/toki-diff-driven-similar-function-detection.md)
- <a id="s2"></a>[S2] The pipeline reference: [diff-check-pipeline.md](../../../reference/diff-check-pipeline.md)
- <a id="s3"></a>[S3] The configuration reference: [configuration.md](../../../reference/configuration.md)
- <a id="s4"></a>[S4] The v2 configuration: [src/toki/configs/v2.toml](../../../../src/toki/configs/v2.toml)
- <a id="s5"></a>[S5] ADR-0015, the report-only sweep: [0015-report-only-sweep-for-copies-and-near-copies.md](../../../decisions/0015-report-only-sweep-for-copies-and-near-copies.md)
- <a id="s6"></a>[S6] ADR-0017, hash proof: [0017-prove-copies-by-normalised-hash.md](../../../decisions/0017-prove-copies-by-normalised-hash.md)
- <a id="s7"></a>[S7] ADR-0010, the judge filters and the invoking LLM decides: [0010-judge-filters-invoking-llm-decides.md](../../../decisions/0010-judge-filters-invoking-llm-decides.md)
- <a id="s8"></a>[S8] ADR-0007 and ADR-0020, the judges' clearance: [0007-claude-judges-for-any-target.md](../../../decisions/0007-claude-judges-for-any-target.md), [0020-judge-clearance-names-no-harness.md](../../../decisions/0020-judge-clearance-names-no-harness.md)
- <a id="s9"></a>[S9] ADR-0021 and ADR-0022, the check in a repository and index builds on demand: [0021-command-line-for-everyday-use.md](../../../decisions/0021-command-line-for-everyday-use.md), [0022-index-builds-on-demand-under-a-lock.md](../../../decisions/0022-index-builds-on-demand-under-a-lock.md)
- <a id="s10"></a>[S10] ADR-0014, no private data in this repository: [0014-experiments-send-cleared-target-code-to-an-llm.md](../../../decisions/0014-experiments-send-cleared-target-code-to-an-llm.md)
- <a id="s11"></a>[S11] E4, the embedding model: [2026-11-22-e4-embedding-model.md](../../../../experiments/logs/2026-11-22-e4-embedding-model.md)
- <a id="s12"></a>[S12] E1, the representation: [2026-11-22-e1-representation.md](../../../../experiments/logs/2026-11-22-e1-representation.md)
- <a id="s13"></a>[S13] E2, the value of alignment: [2026-11-23-e2-alignment-value.md](../../../../experiments/logs/2026-11-23-e2-alignment-value.md)
- <a id="s14"></a>[S14] S18b, the search cut and the judge model: [2026-11-23-phase1-thresholds-and-judge.md](../../../../experiments/logs/2026-11-23-phase1-thresholds-and-judge.md)
- <a id="s15"></a>[S15] S1, hash proof's yield and cost: [2026-12-03-fragment-hash-proof-yield.md](../../../../experiments/logs/2026-12-03-fragment-hash-proof-yield.md)
- <a id="s16"></a>[S16] S2, the judge told the proof: [2026-12-03-judge-prompt-hash-proof.md](../../../../experiments/logs/2026-12-03-judge-prompt-hash-proof.md)
- <a id="s17"></a>[S17] Sweep step 1, the private repository: [2026-11-30-sweep-step1-private.md](../../../../experiments/logs/2026-11-30-sweep-step1-private.md)
- <a id="s18"></a>[S18] Sweep step 1, the audit: [2026-11-30-sweep-step1-audit.md](../../../../experiments/logs/2026-11-30-sweep-step1-audit.md)
- <a id="s19"></a>[S19] Sweep step 1, hono: [2026-11-30-sweep-step1-hono-rerun.md](../../../../experiments/logs/2026-11-30-sweep-step1-hono-rerun.md)
- <a id="s20"></a>[S20] The product sweep on hono: [2026-11-30-sweep-step2-hono.md](../../../../experiments/logs/2026-11-30-sweep-step2-hono.md)
- <a id="s21"></a>[S21] That sweep regenerated from its verdict cache, with its report: [2026-11-30-sweep-step2-hono-cached.md](../../../../experiments/logs/2026-11-30-sweep-step2-hono-cached.md)
- <a id="s22"></a>[S22] The v2 trial on a private repository: PENDING
- <a id="s23"></a>[S23] The backlog: [backlog.md](../../../backlog.md)
- <a id="s24"></a>[S24] The first-use trial: [2026-11-25-first-use-with-yotamake.md](../2026-11-25-first-use-with-yotamake.md)
- <a id="s25"></a>[S25] The design principles: [principles.md](../../../principles.md)
- <a id="s26"></a>[S26] The real-fragment set and its labels: [2026-12-02-fragment-real-set.md](../../../../experiments/logs/2026-12-02-fragment-real-set.md)

[^name]: Sources dated before 2026-12-05 call the tool yotadiff, and their titles are cited as
    written. yotadiff and toki are the same tool, renamed on that date.
