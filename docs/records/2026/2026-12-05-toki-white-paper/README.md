---
kind: record
date: 2026-12-05
status: current
---

# toki: finding copies and near-copies in code that coding agents write

**Date:** 2026-12-05 · **Status:** a white paper on toki 0.2.0, running its v2 configuration; a
draft until Section 7 has its trial figures. Once final, like every record, it is not revised.
How the system works now is in the [architecture](../../../reference/architecture.md) and
[diff-check pipeline](../../../reference/diff-check-pipeline.md) references. The HTML and PDF in
this folder are built from this file ([how](./BUILD.md)) and never edited by hand.

## Abstract

Coding agents often re-implement code that already exists, because they usually see only a few
files of a repository. Over time the copies accumulate and drift apart. toki is a tool for
finding them, and it runs in two modes. The *diff check* compares the functions an agent has
just written or changed with an index of the whole codebase, while the copy is still cheap to
undo. The *sweep* compares every function and code block in the codebase with every other of its
kind, to list the copies that are already there. In signal-processing terms the diff check is a
cross-correlation and the sweep an autocorrelation. The sweep builds a self-similarity matrix of
the codebase, masks the trivial matches, such as each unit against itself, and reads the copies
off as peaks. Both modes pass their candidate pairs to an LLM judge, which classifies each pair
into one of a fixed set of verdicts. The diff check also uses *hash proof* to catch short
copies: when four consecutive statements in two functions hash to the same value after
normalisation, the pair is a proven copy, and the judge is told so. This paper describes the
system as it stands, places it among clone detectors and code-review tools, and reports on its
use in one private TypeScript repository. The evidence is thin: it comes from a handful of
repositories, all of them TypeScript, with each setting chosen by a single experiment and no
measured recall for the sweep. toki is report-only for now: it hands no finding to an agent to
act on alone.

## 1. The problem

A coding agent writes code from what is in its context window, which holds the task, the
files it has opened and the results of its searches, and rarely the whole repository. When a
task needs a helper, writing one is the cheapest path, and if an equivalent helper already
exists three directories away, the agent has just written a copy.

Recent studies have measured how often this happens. Ma and colleagues built RepoReuse, a
multi-turn benchmark, and audited 3,000 agent turns. By the fifth turn, agents had left
duplicated logic in 50.8% of task chains, while pass rates barely moved [[1]](#r1); a copy that
works passes the tests. Huang and colleagues compared pull requests written by LLM agents with
those written by people, and found the agents' pull requests more redundant, often because they
missed chances to reuse code. Reviewers nonetheless reacted to them more neutrally or positively
[[2]](#r2), so review does not reliably catch a copy either.

Industry figures point the same way, though they deserve more caution. GitClear, a
code-analytics vendor, reports "4x more code cloning" and a rise in copied and pasted lines
from 8.3% to 12.3% of changes between 2021 and 2024, while lines moved in refactoring fell
from 25% to under 10% [[3]](#r3). Its report a year earlier made the same point on data from
2020 to 2023 [[4]](#r4). Both are a vendor's claims about its own customers' data. Google's
DORA survey for 2024 measures something different. It reports higher individual
productivity with AI adoption, but also estimates that each 25% rise in adoption goes with
1.5% lower delivery throughput and 7.2% lower delivery stability, a result its authors say
ran contrary to their expectations [[5]](#r5). DORA does not measure duplication, so it
neither confirms nor refutes GitClear, but it does show that writing more code faster is not
the same as delivering better.

The cost of a copy goes beyond its lines. Two copies of one rule drift apart when a fix lands
in one and not the other, leaving the codebase with two rules that differ by accident. A
near-copy, with the same logic under renamed variables or with one extra branch, is even
harder to spot by eye.

Two things are needed. New code should be checked against the codebase as it is
written, while undoing a copy still takes a single edit, and the copies already in a
codebase should be listed so that a person or a coding session can decide which to merge.
toki is built for both.

## 2. Design principles

toki is a Python tool that a coding session, or a harness that drives coding agents, runs in
any repository [[S1]](#s1). Eleven principles, in five groups, shape it. They were drawn from
the design, the decisions and the results so far, not written up front [[S25]](#s25). The
spec's requirements (N1 to N6) and the design decisions apply these principles to particular
cases, and are cited below where they apply.

*Overarching.* This principle applies to all the others.

- **Simplicity.** Prefer the simplest thing that does the job, in what is built, in how it is
  structured and in how it is used. Alignment, for example, is switched off because it gave no
  precision gain and fewer hits (Table 1), and the check builds what it needs the first time it
  runs (Section 5.1).

*Method.* How toki is built, what gets into it, and when it is trusted.

- **Evidence over assumption.** Choices are made by measurement, and the decision rule is fixed
  before the run. Every setting in the v2 configuration cites the logged experiment that chose
  it, or says that no experiment tested it [[S4]](#s4) (Section 6).
- **Earn trust before autonomy.** The tool gives advice until its precision has been measured.
  toki is therefore report-only, and no verdict will be enabled for an agent to act on by itself
  until a human-audited sample shows the precision that the spec asks for (N1) [[S1]](#s1).

*Aim.* What the tool is for, and which trade-off it takes.

- **Precision before recall (N1).** A wrong finding costs more than a missed one. Missing a copy
  is cheap, whereas a forced bad abstraction, such as merging two functions that will change for
  different reasons, is expensive. toki therefore keeps its similarity thresholds (the *cuts*)
  high and asks an LLM judge about every pair before reporting it.
- **Correct at the cheapest point.** Catch a problem when undoing it costs least. The diff check
  runs when a copy is written, while undoing it still takes one edit, and it does not blame a
  change for a copy that was already there. Listing the copies already in a codebase is a
  separate job, which the sweep does.

*Structure.* How the solution divides the job.

- **Separate fact from judgement.** Prove, compute or declare what can be known, and judge only
  what cannot. An equal hash proves a copy, and the judge is told about the proof
  (Section 4.3). Scope comes from a module map rather than from the judge [[S1]](#s1), and a
  repository declares its own deliberate copies (Section 5.2.5). Proof that code was copied says
  nothing about whether the copy is *worth acting on* (whether a reviewer would consolidate
  it), so the judge still decides that [[S6]](#s6).
- **Judgement where the context is.** A decision belongs to whoever can see enough to make it.
  The judge sees two pieces of code and nothing else, so its job is to filter. The agent in
  the session can see the repository, so the report goes to that agent, which says what it
  would do and why. The user lives with the outcome, so the agent changes nothing without the
  user's approval [[S7]](#s7).
- **Cheapest means first.** Spend the costly resource last, and put a bound on it. Embeddings
  and hashes find the candidates, and the model call, which is the costly step, comes at the
  end, bounded by the cuts, a cap on hash pairs, the sweep's judge-call budget and a verdict
  cache.

*Qualities.* Properties the finished solution must have.

- **Repeatable and traceable.** The same input gives the same answer, and every answer can be
  traced to its cause. Configurations are versioned (N4), a repository's own overrides are
  recorded with each run (Section 5.1), and experiment logs are append-only. The verdict cache
  keys each verdict on both units' code, the configuration version and the judge, so a rerun
  gives the same answer even though the judge's own answers vary (Section 4.4).
- **Never in the way.** The tool's failure or slowness must not cost its caller. The diff check
  runs inside the caller's review stage, after the agent writes code and before merge, and
  finishes within that stage's time budget (N2; 1,800 seconds in v2), which starts once the
  base commit's index is found or built [[S9]](#s9). If it errors or runs out of time, it
  returns no findings and logs the failure, and the review stage goes on (N6), so toki never
  blocks a merge. No caller waits on a sweep, which has a judge-call budget instead and, if it
  fails, keeps what it has already judged (Section 5.2.4).
- **No new exposure (N5).** toki sends the code to no one who does not already have it. Every
  network, model, database or file call sits in an adapter, and import contracts check this.
  The judges are cleared for any repository that a Claude coding agent already works on, under
  the accepted terms of the account the judge runs on, because the judge sends only code the agent
  has already sent [[S8]](#s8). The one hosted embedding service is used only on public code.

A *finding* is one reported pair, with its locations, scores, verdict and proposed change. The
*delivery rule* says which findings an agent may act on by itself: an enabled actionable
verdict, high confidence, scores above the cuts (or a proof), a change inside one module that
touches no public API, and no dependency that the module map forbids [[S1]](#s1). In v2 the
list of enabled verdicts is empty, so no finding passes the rule. Every finding other than a
`not_similar` one is shown to the session for the user to decide on [[S7]](#s7), and no agent
acts on any of them alone.

## 3. Units

toki compares *units*. A unit is either a function with a body and a name (a declaration, a
method, or an arrow function assigned to a name) or a *sub-block* inside a function: a loop, an
`if` with its body, an `else` body, a `try`, `catch` or `finally` body, or a `case` of a switch
[[S2]](#s2). Functions and sub-blocks are the two *levels*, and a tree-sitter parser finds
them (Figure 1). Each unit is embedded as a vector, so that two units can be compared by the
cosine of their vectors. The vectors are computed on the original code by the same embedding
model in the diff check and the sweep (Table 1), and scaled to unit length so that an inner
product is a cosine (Figure 2).

Both of toki's modes, the diff check and the sweep (Section 5), keep only the units
that pass a noise filter, which asks for at least 5 statements for a function or 3 for a
sub-block, and a path that matches none of the excluded globs, such as those for tests, type
declarations, and generated and vendored code [[S2]](#s2). The one exception is hash proof's
*hash-only* units in the diff check's index: functions under the five-statement floor, kept
without a vector (Section 4.3).

![A nine-line TypeScript function, totalInStock, with its five statement nodes numbered. The whole function is a function unit, kept. Its for loop is a sub-block of three statements, kept. Its if body is a sub-block of two statements, dropped by the noise filter.](./figures/fig-1-units.svg)

*Figure 1. Units. One function gives a function unit, and a sub-block for each loop, `if` body
and the like inside it. The noise filter keeps a function of at least 5 statements and a
sub-block of at least 3. The statement counts are those toki's parser gives.*

Each unit also has a *fingerprint*, a SHA-256 hash of its normalised tokens, in which each
identifier is replaced by a placeholder numbered by its first use within the unit, each literal
is replaced by its type, and comments and layout are dropped [[S2]](#s2). Two units that differ
only in names, literal values, formatting and comments therefore share a fingerprint, while a
change to the logic, or to where the same identifier recurs, gives a different one (Figure 2).

![Read top to bottom. The unit from Figure 1 becomes two things. Left, the embedding model reads its original code and gives 1,024 numbers scaled to unit length: a direction, compared with other units by the cosine. Right, its tokens are normalised, names numbered and literals replaced by their type, and hashed with SHA-256 into its fingerprint.](./figures/fig-2-vector-and-fingerprint.svg)

*Figure 2. A unit's vector and fingerprint. The vector, from the original code, is compared by
cosine with other units' vectors; the fingerprint, from the normalised tokens, matches only a
copy. The values shown are this unit's.*

## 4. Mechanisms

Four mechanisms find and sort the candidate pairs. Similarity search and self-similarity find
them among the units of Section 3, hash proof proves short copies, and the judge classifies
each pair. Section 5 assembles them into toki's two modes: the *diff check*, which compares the
units a diff adds or changes with the indexed codebase, and the *sweep*, which compares every
unit of a repository with every other. The sweep looks only at units *in
scope*, those under a source root that pass the noise filter (Section 5.2.1).

### 4.1 Similarity search

Similarity search takes a unit's vector, finds its nearest neighbours of the same level by
cosine, and keeps those at or above a threshold, the *cut*. Each neighbour kept makes a
candidate pair. Table 1 gives the diff check's neighbour count and cut, and Section 4.2.3 the
sweep's stricter, mutual version.

The cosine can follow what code does rather than how it is written. In Figure 3, A and B compute the
same total and share no line: A keeps a running total in a loop, and B has other names, an
early return, and a chain of `filter`, `map` and `reduce`. Their cosine is 0.822, above the diff
check's cut of 0.65, so they make a candidate pair, although their fingerprints differ and no
hash proof could pair them (Section 4.3). D is written like A, a loop with an `if`, but collects
the names of items out of stock, and at 0.616 it falls just under the cut. An unrelated
function is at 0.290. This is one measured example, not a benchmark (Section 6 has the
measurements). At 0.822, A and B would also miss the sweep's stricter cut of 0.85.

![Top, two functions that give the total value of the items in stock: A with a for loop and an if, B with filter, map and reduce and other names. Bottom left, the units' vectors as arrows at their true angles from A: B at cosine 0.822 inside the cone of the 0.65 cut; D, the same loop shape as A doing another job, at 0.616 just outside; an unrelated function C at 0.290. Bottom right, D's code.](./figures/fig-3-similarity-search.svg)

*Figure 3. Similarity search compares what code does. A and B, written differently to do one
job, make a candidate pair; D, written like A to do another, stays under the cut. Cosines
measured with toki's embedding model, Qwen3-Embedding-0.6B, on these four functions.*

### 4.2 Self-similarity

Self-similarity compares every unit of one level with every other, and the sweep is built on it
(Section 5.2). It works like an autocorrelation of the codebase (Section 5), and an
autocorrelation always has a peak at zero lag, since every signal matches itself perfectly; the
useful structure lies in the other peaks. The sweep has the same problem and
solves it the same way, by masking the trivial peaks before it looks for real ones. Here there
are three kinds of trivial peak:

- a unit matching itself;
- two sub-blocks of one function, which share its names and context;
- a block copied many times, whose exact copies would fill every slot in a unit's list of
  near neighbours.

#### 4.2.1 The self-similarity matrix

Picture a square matrix with the in-scope units of one level on both axes, sorted so that the
units of each function sit together (Figure 4), and with each cell holding how alike its two
units are. Three kinds of cell are masked before anything is read off. The diagonal holds each
unit against itself. Each function's square around the diagonal holds pairs of units from that
one function, which share a context and say nothing about duplication. A unit's own copies are
also masked when its near neighbours are sought, as Section 4.2.3 explains. What remains is
mostly unremarkable apart from a few peaks, of which toki looks for two kinds.

![A schematic grid with twelve sub-blocks on each axis, grouped into five functions A to E. The diagonal is masked dark grey; the cells inside each function's square are masked with grey hatching. One symmetric pair of cells is solid accent colour: an exact peak, a copy. Another symmetric pair is a lighter accent with a thick accent border: a soft peak, a near-copy.](./figures/fig-4-self-similarity-matrix.svg)

*Figure 4. The self-similarity matrix of one level. With the diagonal and the same-function
cells masked, a copy stands out as an exact peak and a near-copy as a soft one. Schematic: no
measured values.*

#### 4.2.2 Exact peaks: copy groups

An exact peak is two units with equal fingerprints (Section 3).

A *copy group* is every in-scope unit of one level with one fingerprint, provided that each
has at least 20 named syntax nodes and the group spans two or more functions. The node floor
keeps out short idioms that are equal by accident. When every member of a sub-block group sits
inside a member of one function group, the sub-block group is folded into that function group,
since two copied functions contain copied blocks, and listing those separately would only
repeat the function group [[S5]](#s5).

#### 4.2.3 Soft peaks: near-copy groups

A soft peak is two units whose vectors are close without being equal. For each level the sweep
computes every inner product by brute force, 1,024 rows at a time, and a pair joins a
*near-copy group* when each unit is among the other's 10 nearest neighbours and their cosine is
at least 0.85 [[S2]](#s2).

Before the nearest neighbours are taken, the masks apply: units of the same function, a unit's
own copy-group mates, and, for sub-blocks, blocks whose functions share a function copy group
with the unit's function. The copy-group mask matters because, without it, a block copied ten
times would fill its own top-10 list with exact copies, and a near variant, the eleventh
nearest, would never surface. With the mask, near variants show up behind the exact copies,
which are already reported as a copy group.

#### 4.2.4 From peaks to groups

Mutual pairs join into connected components, so that if `p` pairs with `q` and `q` with `r`,
all three form one group (Figure 5). Each group, copy or near-copy, then gets a *centre*, the
member with the highest summed cosine to the others, with ties broken by id. The centre is
paired with each member outside its own function, and those pairs are what the judge sees. A
group of `m` members therefore costs at most `m − 1` judge calls rather than one per edge, and
no judged pair joins two units of one function. The judge's verdicts treat one side of a
pair as new code (`reuse_existing` replaces it with a call to the other), so the sweep picks
that side by a fixed rule: the unit that is not exported, else the later id. A rerun therefore
asks the same questions, and the verdict cache answers them.

![Three panels read left to right. First, units joined by mutual top-k pairs at the cut, with a one-way neighbour dropped. Second, the pairs form one connected group. Third, the centre is paired with each member outside its function; a member in the centre's own function gets no pair.](./figures/fig-5-peaks-to-groups.svg)

*Figure 5. From peaks to groups. Mutual pairs join into a group, and only the centre's pairs
to members in other functions go to the judge. Schematic.*

#### 4.2.5 Limits of the analogy

A true autocorrelation shifts a signal against itself over every offset, whereas the sweep
compares fixed syntactic units, whole functions and whole sub-blocks as the parser cuts them. A
stretch of statements copied into two otherwise different functions, and not aligned with a
sub-block boundary, is diluted in each function's vector, which also carries everything around
the stretch, and neither fingerprint matches. Sub-blocks recover the case where the copy is a
whole loop or branch (the worked example in Section 5.3 is one), but not the general case. Hash
proof's runs of four statements, which slide over a function one statement at a time, come much
closer to a true sliding correlation, but they belong to the diff check and the sweep does not use
them [[S6]](#s6).

### 4.3 Hash proof

Cosine search misses short copies. The noise filter never indexes a function under five
statements, and when the judge does see a short copy it tends to call it `intentional`, as too
small to share [[S6]](#s6). Hash proof addresses both problems: it reaches functions below the
floor, and it tells the judge that the copy is proven (Figure 6).

![Read top to bottom. A run of four statements slides one statement at a time over function A (seven statements) and function B (eight). A's run 3 and B's run 2 have equal hashes, in the accent colour. This proves a copy, verbatim or renamed, whatever the cosine, and the judge is told the proof.](./figures/fig-6-hash-proof.svg)

*Figure 6. Hash proof. Equal hashes of a four-statement run prove two functions a copy
whatever their cosine, and the judge is told so; it still decides whether the copy is worth
acting on. Schematic.*

A *run* is four consecutive statements of a function or a sub-block, taken at every start
position (stride 1). Each run whose statements hold at least 30 named syntax nodes is
normalised as for the fingerprint, except that identifiers are numbered within the run, and is
then hashed. Two runs with equal hashes make a *proof*, which is *verbatim* when the runs'
tokens are also equal as written and *renamed* otherwise. A proof pairs the two functions that
hold the runs, whatever their cosine, and it reaches functions under the five-statement floor,
each of which is kept in the index as a *hash-only* unit, stored whole but with no vector
[[S6]](#s6).

Three rules bound the cost. From each set of functions sharing a hash, one is chosen. An indexed
function comes before another function of the same diff, so that the original is named rather
than a second new copy, then the one in the same module, then the one sharing the most
directories, then by path. Each diff function gets at most three hash pairs, largest run first.
Finally, a changed function whose earlier version already had the same match is not paired
again, since that copy was already there.

A proof shows that code was copied but not whether the copy is worth acting on, so a proven
pair still goes to the judge, which is told of the proof. Under v2's prompt, the request
carries one line that names the equal region and says that size alone is no reason to answer
`intentional`, and for a verbatim proof `not_similar` is not allowed. For a pair without a
proof, the prompt's text is byte for byte that of v1's prompt [[S6]](#s6). Hash proof is
part of the diff check alone, separate from the sweep, which neither builds nor reads runs.

### 4.4 The judge

The judge is Claude Sonnet, run in a blind call from an empty directory with no tools and no
settings [[S4]](#s4), [[S10]](#s10). It answers with a *verdict*, one of `reuse_existing` (the
new code should call the existing code), `extract_shared` (both should call a new shared
helper), `intentional` (alike on purpose) or `not_similar`, together with a confidence, its
reasoning, a proposed change and the matched lines.

Before a pair reaches the judge, toki checks two stores. Pairs on toki's suppression list are
dropped, and verdicts already in the verdict cache are attached, so a rerun pays only for new
pairs. The verdict cache is keyed on both units' exact code, in order, together with the
configuration version and the judge's identity, so a rerun of unchanged code costs no call, and
a changed judge setting never reuses another judge's verdict [[S2]](#s2). The suppression list
is keyed on both units' fingerprints, so an entry survives a move or a rename [[S2]](#s2), but
no part of toki writes it yet [[S23]](#s23).

## 5. Modes: the diff check and the sweep

The diff check and the sweep are toki's two modes, and each is built from the mechanisms of
Section 4.

The two modes do the same comparison on different inputs (Figure 7). The **diff check** takes
the units a diff adds or changes and compares each with every indexed unit of its level, and
with the diff's other units. It works like a cross-correlation, in which one signal (the new
code) is slid against another (the codebase) to find where they match. The **sweep** compares
every unit in scope with every other unit of its level, functions with functions and sub-blocks
with sub-blocks. That makes it an autocorrelation of the codebase against itself, whose result
is a self-similarity matrix in which copies show up as peaks.

![Two panels read top to bottom. Left, the diff check: diff units and the index both feed a comparison step, which gives candidate pairs (cross-correlation). Right, the sweep: in-scope units feed the same comparison step against themselves, which gives candidate groups (autocorrelation).](./figures/fig-7-two-paths.svg)

*Figure 7. Two modes, one operation. The diff check compares new code with the codebase; the
sweep turns the same comparison on the codebase itself. Schematic.*

Section 4.2.5 says where the correlation picture stops being accurate.

### 5.1 The diff check

The diff check is a chain of eight filters, each one a module, and every external service sits
behind a port [[S2]](#s2). Every setting in the v2 configuration cites the logged experiment
that chose it or says that no experiment tested it [[S4]](#s4), and Table 1 goes through the
file setting by setting.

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
| 7. Judge | Claude Sonnet 5.5 at medium effort; a prompt that tells the judge of a proof (Section 4.3) | Model S18b [[S14]](#s14); prompt S2 [[S16]](#s16) |
| 8. Merge and emit | overlapping findings merged to the widest; no verdict enabled for an agent to act on (report-only) | Spec, rollout phase 1 |
| Pipeline | time budget 1,800 s, interim | S18b [[S14]](#s14) |

The diff check is meant to run inside a coding session's own review, once the agent considers
its work ready and before it proposes a commit [[S9]](#s9). It checks all the work on the
branch, committed or not, against the point where the branch left the main branch. To do so it
snapshots the work as a commit that no branch points at, so no branch or file changes.
The base commit's index is built the first time it is needed, and a sweep of the same commit
reuses it.

The findings go back to the agent as advice, and the agent decides each one with evidence from
the repository: reuse the existing code, extract a shared helper, or keep both, which is the
default. It reports its decision and changes nothing without the user's yes [[S7]](#s7). The
agent's decision and the user's answer (whether the finding is a real copy, and whether it led
to a change) are saved with the run, outside the repository, and can be counted without reading
any code to give figures like those of Section 7. A repository may adjust a few settings that do
not invalidate a stored index or cached verdict, such as its source folders or the time budget,
and each run records them.

### 5.2 The sweep

#### 5.2.1 Scope

The sweep reads one commit's index build, the same build the diff check uses, and builds it
first if there is none [[S9]](#s9). A unit is in scope when it lies under a source root, `src`
by default, at any depth, and passes the noise filter of Section 3.

#### 5.2.2 The chain

After grouping (Section 4.2), four more filters run (Figure 8) [[S2]](#s2).

![Five steps read top to bottom: group, deliberate, suppress, judge within 300 calls, emit. Emit gives each group one of four statuses: delivered (accent), intentional, unjudged, left out.](./figures/fig-8-sweep-chain.svg)

*Figure 8. The sweep chain. A judge-call budget bounds the cost, each group ends in one of
four statuses, and nothing is written back.*

- **Deliberate.** Some code is kept in two places on purpose, such as a deprecated module
  beside its successor, or a package that must not depend on another. The target repository
  can declare such places in a file of its own, in entries that each give two or more path
  globs and a reason. A pair whose two files match two different globs of one entry is left
  out, and the report counts what each entry left out [[S5]](#s5).
- **Suppress.** The suppression list and the verdict cache work as in Section 4.4. The sweep
  writes its new verdicts to the cache and nothing to the suppression list [[S2]](#s2).
- **Judge.** Groups are queued for judging with copy groups first, the largest by named nodes
  first, followed by near-copy groups in order of their best cosine. The judge of Section 4.4
  takes them whole, in queue order, and a group whose uncached pairs do not fit in what is left
  of the 300-call budget is skipped in favour of later groups that do fit.
- **Emit.** Each group gets one status. *Delivered*: a pair was judged `reuse_existing` or
  `extract_shared`. *Unjudged*: no pair was confirmed and some pair has no verdict (the budget,
  or a failed call). *Left out*: every pair was judged `not_similar`. These groups are counted
  but not listed. *Intentional*: every other case, in which every pair was judged, none was
  confirmed, and at least one was `intentional`. The intentional groups are listed rather than
  dropped, because the judge is known to call some real copies `intentional` [[S5]](#s5).

The report ends with a *roll-up*, which merges delivered groups whose confirmed code nests in
one file (a whole function and the blocks inside it are likely one problem) and lists the
files that hold several findings. The roll-up uses no model and makes no new verdict
[[S2]](#s2).

#### 5.2.3 Cost

An all-pairs comparison costs O(n²) per level, which the sweep pays in arithmetic rather than
in model calls. On hono, a public TypeScript web framework, 311 functions and 713 sub-blocks
were in scope [[S20]](#s20), and on the private repository of Section 7 there were 644 and 994
[[S17]](#s17). By our arithmetic that comes to about 0.6 million and 1.4 million inner
products, a few dense matrix products on vectors of 1,024 dimensions. The cost that matters is
the judge, at one model call per pair, and it has three bounds: the mutual top-10 rule gives
each unit at most ten edges, the 0.85 cut keeps only close pairs, and the judge-call budget,
300 calls by default, caps the run. On hono the sweep made 98 judge calls for 67 groups and
took 7 minutes 38 seconds, under v1 with five more directories excluded (Section 5.3)
[[S20]](#s20).

The sweep's four settings (the node floor, the neighbour count, the cut and the budget) are
toki's defaults and not part of the v2 configuration, so v2 runs them unchanged [[S3]](#s3).
They were taken from a single logged experiment step on two repositories, a step that missed
its pass criterion, and Section 6 says what that means.

#### 5.2.4 Report-only, without a time budget or fail-open

The sweep writes a ranked JSON report and nothing else, adding nothing to the suppression list
and changing no code [[S5]](#s5). It also sets aside two of the diff check's requirements, N2
and N6, for reasons that hold for an offline scan. The review stage's time budget does not
apply, because nothing waits on a sweep. A sweep of a real repository takes many minutes, mostly
in sequential judge calls. The 120-second budget that `Config` defaults to would end it early,
and on a larger repository so might v2's 1,800 seconds. Nor does the sweep fail open, because
failing open means returning nothing, which would throw away every judged pair of a long run.
Instead, a failed judge call leaves its pair unjudged and is counted, three failures in a row
stop the judging, and the report keeps everything judged so far. A setup error, such as a
malformed deliberate-copies file, stops the sweep before any judge call, with no report and a
message that names the fix.

#### 5.2.5 Why the deliberate-copies file exists

The case for the file comes from hono, whose deprecated core adapters copy their successor
packages on purpose until the next major version removes them, and the two cannot share code.
In the first trial of the sweep's copy and near-copy layers, the audit read a seeded sample of
20 of hono's 24 delivered copy groups, and all 15 of its delivered near-copy groups. Of those,
15 copy groups and 5 near-copy groups paired the adapters with their successors, and the audit
labelled none of them worth acting on [[S19]](#s19), [[S18]](#s18). One declaration, "the core
adapters copy the adapter packages", now covers them, and on the product sweep's hono run that
entry left out 46 pairs and 30 whole groups [[S20]](#s20). On the private repository of
Section 7, by contrast, the audit labelled every delivered copy group worth acting on
[[S18]](#s18).

#### 5.2.6 What the sweep does not use

The sweep does not use hash proof (Section 4.3). Its copy layer finds whole units with equal
fingerprints, and its pairs reach the judge without a proof line. Under v2's prompt they are
put to the judge exactly as the diff check puts a pair that has no proof [[S6]](#s6).

### 5.3 A worked example on hono

The hono report below was produced under toki's v1 configuration, with five more directories
excluded (docs, examples, scripts, benchmarks, temporary files) [[S20]](#s20). The sweep works
the same way under v2: the embedding model and sweep settings are the same, and v2's prompt
asks an unproven pair exactly what v1's did. Only one thing in the grouping has changed since
the run: the copy-group mask of Section 4.2.3. Neither group below depends on it. The mask
never changes a copy group, and it can only free slots in a top-10 list, so a pair that was
mutual stays mutual, though its group could gain members. The verdicts are the judge's at the
time of the run, and the judge's answers vary from call to call.

The run judged 67 groups in 98 calls. Regenerated from its verdict cache under the current
reporting rule, it delivered 12 groups, two of which are shown below, listed 29 as intentional
and left out 26 [[S21]](#s21).

**A copy group.** The JWT and JWK middleware (`src/middleware/jwt/jwt.ts` and
`src/middleware/jwk/jwk.ts`) each read a token from a cookie, plain or signed, with or without
prefix options, in an identical 22-line `else if (options.cookie)` branch, which begins:

```ts
} else if (options.cookie) {
  if (typeof options.cookie == 'string') {
    token = getCookie(ctx, options.cookie)
  } else if (options.cookie.secret) {
    if (options.cookie.prefixOptions) {
      token = await getSignedCookie(
```

The two branches are sub-blocks of 110 named nodes with equal fingerprints in two different
functions, so they form a copy group of two. Only the block level finds the copy, because the
middleware functions as a whole differ. The judge answered `extract_shared` at medium
confidence, saying "The two blocks are line-for-line identical. … This is the same logic in
the jwt and jwk middlewares, and it would change for the same reasons", and proposed a shared
helper such as `getTokenFromCookie(ctx, options.cookie)` [[S21]](#s21).

**A near-copy group.** In `src/jsx/utils.ts`, `isValidAttributeName` and
`isValidStylePropertyName` each scan a name for allowed characters, fall back to a regular
expression on the first other character, and cache a valid name. Their loops differ only in
the regular expression, the cache, and two characters, `.` and `:`, that attribute names also
allow:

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

The fingerprints differ, so there is no exact peak, but the two loop sub-blocks are in each
other's ten nearest neighbours at cosine 0.939, which makes a soft peak. The judge answered
`extract_shared` at low confidence, proposed a shared validator factory, and added the caution
that "The loops are small, though, and are hot-path code that may be deliberately inlined for
performance" and so "Benchmark first" [[S21]](#s21). toki's maintainer, who audited the sweep's
first trial, labelled this pair worth acting on [[S18]](#s18). Under the delivery rule, the low
confidence alone would keep it from an agent. That is the intended split, in which the judge
filters and a person decides.

## 6. Evaluation

toki's settings were chosen by logged experiments. Each experiment recorded a question, a
decision rule fixed before the run, a frozen configuration and a decision. Table 2 lists the
experiments behind v2 and the sweep. One of them, the sweep's step 1, had a pass criterion and
missed it: it asked for a pooled precision of 0.8 on each layer, and got 0.57 for copy groups
and 0.76 for near-copy groups. The sweep was built anyway, in a separate decision, as a
report-only list of leads with a way to declare deliberate copies [[S5]](#s5), [[S18]](#s18).
The sweep's four settings are the values step 1 fixed, and only one of them, the 0.85 cut, was
checked afterwards, by the sample taken below it. Every target is TypeScript except POJ-104, a
set of C and C++ programs used only to compare embedding models and transforms.

*Table 2. The measurements behind v2 and the sweep. "Worth" means labelled *worth acting on*:
a reviewer would consolidate the copy. The text below the table says who labelled each row.*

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

The sweep's figures come from step 1. It ran under v1, at the same sweep settings, with the
experiment scripts from which the product sweep's grouping was later ported, and the judge's
prompt for an unproven pair is the same under v2. The hash-proof judge test proved pairs at a
floor of 20 nodes. On the slice that reaches v2's floor of 30, the gain was 26 of 47 against
16 [[S16]](#s16).

Different readers wrote the labels. For the hash-proof rows, one labeller wrote them blind,
before seeing any score or verdict. The maintainer then audited every held-out case labelled not
worth and a seeded 10 of those labelled worth, taking a second, independent reader's
recommendations, and the maintainer's call replaced the label [[S26]](#s26), [[S16]](#s16). For
the sweep-precision row, Claude read and labelled each group blind. The maintainer then agreed
or disagreed with each label while seeing Claude's label and reason, so that audit was not
blind, and changed 5 of 64 labels [[S18]](#s18). The below-cut samples carry Claude's blind
labels alone, which the maintainer did not audit [[S19]](#s19), [[S17]](#s17).

Where the evidence is thin:

- **Few repositories, all TypeScript.** The diff check was tuned on hono, the hash proof on
  three more public repositories, and the sweep on hono and one private repository.
- **One experiment step per setting.** Each setting was chosen by one step, usually on one
  set, and the search cut was tuned in-sample, only 0.018 below the lowest hit's cosine.
- **Few readers.** Each label comes from one reader, either Claude or one labeller. The
  maintainer audited at most part of them, and in the sweep's audit saw Claude's labels.
- **No measured recall for the sweep.** The only estimate of what it misses is the 50-pair
  sample below the 0.85 cut. Scaled up to all the pairs in that band, it suggests that hono
  loses about 60 pairs worth acting on (at most about 160, the top of a 95% interval), and the
  private repository about 70 (at most about 350)
  [[S19]](#s19), [[S17]](#s17).
- **No precision claim.** The spec asks for 80% on a human-audited sample of 100 or more
  findings before report-only output is trusted [[S1]](#s1). The sweep's audited samples hold
  20 to 35 groups each, and the decision that built the sweep says as much when it calls its
  report a list of leads [[S5]](#s5).
- **Nothing delivered yet.** No verdict is enabled, so no agent has acted on a finding by
  itself, and the loop the spec describes for that case has not been measured.
- **A noisy judge.** The judge sends no sampling settings, and in one check a fresh call
  turned 5 of 11 missed cases actionable [[S14]](#s14). The verdict cache makes reruns
  repeatable, but it does not make the first answer right.

## 7. In use: a private TypeScript repository

<!-- PENDING: the trial counts from the user. -->

toki was run report-only on one private TypeScript repository, used by one person. The trial is
meant to show that the system runs end to end on private code it was not tuned on, but its
counts will not be a general precision or recall figure. The paper reports only counts, rates,
timings and verdict tallies, and the repository's code, names and findings stay outside it
[[S10]](#s10). The figures are from the trial record [[S22]](#s22).

## 8. Related work

toki has not been benchmarked against any of the systems below. This section compares their
designs, not measured results. Where vendors' documentation is cited, its statements are
claims.

**Self-comparison.** Comparing a body of code with itself is an old idea. Church and Helfman's
Dotplot drew a text or program against itself, so that repeated material shows up as diagonals
and squares, at the scale of millions of lines [[6]](#r6). Baker's `dup` found exact and
*parameterized* matches, copies whose identifiers are systematically renamed, over lines and
tokens of large systems [[7]](#r7). Schleimer, Wilkerson and Aiken's winnowing hashes every
k-gram and keeps the minimum hash of each sliding window as a fingerprint, which guarantees that
any match above a chosen length is found. It underlies the MOSS plagiarism service [[8]](#r8).
toki's sweep inherits the self-comparison, and hash proof inherits the hashed k-grams and the
renamed matching. Hash proof's runs are k-grams of statements rather than of tokens, its
normalisation numbers identifiers as parameterized matching does, and its proof is an equal
hash. toki takes the comparison as it is and adds steps around it: masking of trivial matches
including a unit's own copies, mutual nearest neighbours instead of a single threshold,
connected groups with a centre, copies a repository declares deliberate, an LLM's judgement of
whether a copy is worth acting on, and a budget for that judgement. Winnowing is stronger where
toki is weakest, because it finds a copied stretch at any offset, inside any function.

**Clone detectors.** Research detectors are mature and scale far beyond toki's trials.
CCFinder normalises a token stream and compares it [[9]](#r9). NiCad pretty-prints and
normalises code, then compares lines with a difference threshold to catch near-miss clones
[[10]](#r10). Deckard clusters vectors of syntax-tree node counts with locality-sensitive
hashing [[11]](#r11), and SourcererCC indexes code blocks' tokens and scales to 250 million
lines on a workstation [[12]](#r12). Siamese combines several code representations into a
search engine with incremental indexing [[13]](#r13), and CCAligner finds clones with large
gaps [[14]](#r14). Murakami and colleagues found gapped clones by applying Smith-Waterman
alignment to hashed statements [[15]](#r15). toki's alignment stage uses the same algorithm,
and v2 leaves it off (Section 5.1). These tools are measured on BigCloneBench, which held
about six million validated clone pairs in its first release [[16]](#r16), and toki has not
run it. toki shares their units (functions and blocks) and their normalisation, but its goal
differs. It aims at a small number of judged pairs, each with a verdict tied to an action,
rather than at every clone pair. The clone detectors are stronger in scale, speed, language
coverage and measured recall.

**Detection at change time.** iClones detects clones incrementally across versions, reusing the
previous version's analysis [[17]](#r17). Barbour, Yuan and Zou proposed just-in-time clone
detection for large systems [[18]](#r18). SourcererCC-I is an IDE plug-in that finds a method's
clones while the developer works [[19]](#r19). AntiCopyPaster watches pasted code in the IDE and
suggests Extract Method when a classifier deems it worthwhile, reaching an F-score of 0.82 on 13
Apache projects [[20]](#r20). A 2025 study of code review found that clones often appear early
in a review and survive it [[21]](#r21). Like these tools, toki's diff check checks a change
rather than the whole repository. Its reader is a coding agent rather than a developer at an
IDE, its output is JSON verdicts with proposed changes, and it works within a review stage's
time budget and fails open. AntiCopyPaster's classifier for whether to extract is the closest
analogue to toki's judge, and it was trained and measured on far more data.

**Commercial tools.** SonarQube's documentation defines a duplicated block as at least 100
successive duplicated tokens over at least 10 lines for most languages, or 10 successive
statements for Java, ignoring indentation and string literals [[22]](#r22). PMD's CPD is
token-based, with a minimum token count and options to ignore identifiers, and now uses
Karp-Rabin matching [[23]](#r23). jscpd's documentation describes a Rabin-Karp rolling hash
with defaults of 50 tokens and 5 lines [[24]](#r24). These tools report exact and near-exact
copies quickly and in many languages, and toki's copy layer is the part of toki closest to
them. Among AI review tools, Qodo's documentation lists a "Duplicated Logic Agent" that "flags
repeated code across a repository" [[25]](#r25). Greptile's documentation describes a graph
of the whole repository used to reference similar patterns, without an explicit claim to flag
duplication [[26]](#r26). CodeRabbit's documentation describes code-graph analysis and an
opt-in feature that simplifies a pull request's changed files; we found no claim that it
detects duplicates across a codebase [[27]](#r27). How any of these decides what to report is
not documented in enough detail to compare with toki's mechanism.

**Embeddings and LLM judges.** Pretrained code models such as CodeBERT [[28]](#r28) and
UniXcoder [[29]](#r29) embed code for search, and CodeXGLUE's POJ-104 task measures how well
an embedding retrieves programs that solve the same problem [[30]](#r30). LLMs have also been
tested directly as clone detectors. Zhang and Saber found GPT-4 ahead of GPT-3.5 on
BigCloneBench and GPTCloneBench, but both weak on semantic clones [[31]](#r31). HyClone
screens pairs with an LLM, then executes them on generated inputs [[32]](#r32). Zhu and
colleagues found, for most models, over 90% of LLM clone judgements unchanged across five
submissions [[33]](#r33). Retrieve-then-judge is an established design. Venuta and colleagues
benchmark first-stage recall for large-scale code-to-code search before reranking
[[34]](#r34), and VulCoCo retrieves functions like known vulnerable ones by embedding and has
an LLM validate each [[35]](#r35). SSCD replaces pairwise neural comparison with a
nearest-neighbour search over BERT embeddings, and locates clones in BigCloneBench's 320
million lines in under three hours [[36]](#r36). toki uses the same design at
a far smaller scale, and adds a proof told to the judge, a fixed verdict set tied to actions,
a delivery rule, a verdict cache and a suppression list. It lacks execution-based checks,
which HyClone has, and a study of its own judge's stability.

**Novelty.** We found no published system that combines a masked self-similarity sweep of a
codebase, mutual-nearest-neighbour groups with a judged centre, repository-declared deliberate
copies and a judge-call budget. We searched the web for the sources above and for
combinations of their terms (self-similarity, mutual nearest neighbours, clone detection, LLM
judge, coding agents, code reuse, validation budget), and checked each source cited here
against its abstract, its publisher's record or its documentation. That search was not
systematic, and the absence of a match is not proof.

## 9. Limits

- **TypeScript only.** toki has a parser for TypeScript alone. Adding a language takes a
  parser adapter, its own noise filter and a fresh check of the cuts, which were set on
  TypeScript [[S23]](#s23).
- **Fixed units.** As Section 4.2.5 says, a stretch copied inside two otherwise different
  functions is diluted in the sweep unless it lines up with a sub-block. Hash proof finds
  such a stretch only in the diff check, and only when it holds four statements and 30 named
  nodes.
- **Copies too short for a run.** A function of fewer than four statements has no run, so a
  one-line rule repeated across small functions is still missed [[S6]](#s6), [[S24]](#s24).
- **The judge dismisses real copies.** In its test the judge called half of the copies labelled
  worth acting on not actionable, even when told the proof [[S16]](#s16). On hono it called
  `intentional` at least two groups that the step 1 audit had labelled worth acting on
  [[S21]](#s21).
- **The sweep's copy groups reach the judge without their proof.** They go as plain pairs,
  with no proof line [[S23]](#s23).
- **Nothing writes the suppression list.** Only the verdict cache remembers an `intentional`
  verdict, and only until either unit changes [[S23]](#s23).
- **Thin evidence.** See Section 6: few repositories, one experiment step per setting, no
  measured recall for the sweep, audited samples far below the spec's 100.

## 10. Further work

The most immediate improvement is to tell the sweep's judge about the proof it already has. Its
copy groups are built from equal fingerprints, so every pair in them is proven, yet the pairs
reach the judge without a proof line (Section 5.2.6) [[S23]](#s23). Telling the judge, as the
diff check does, would add no stage, port or pair, and it aims at the failure hash proof was
built for: in the sweep's first trial on hono, the judge called `intentional` 5 exact copy
groups that were labelled worth acting on by hand [[S19]](#s19), [[S23]](#s23). Since ADR-0017
left the sweep as it was, the change would be recorded as an amendment to it [[S6]](#s6).
Because no pairs are added, any extra noise would come from the judge confirming copies it would
otherwise set aside. In the diff check the told prompt confirmed one more of 39 copies not worth
acting on [[S16]](#s16), but a whole repository's copies may include more deliberate ones, and
for a verbatim proof the prompt leaves `intentional` as the only way to set a copy aside. A told
and an untold sweep of hono, compared with the hand labels, would settle this before the change
became the default [[S23]](#s23).

A larger step would pair copied statement runs in the sweep, as hash proof does in the diff
check, and so reach the stretches that Section 4.2.5 says the sweep dilutes. It would bring a
new kind of candidate into competition for the judge-call budget, and it would add noise: of
the 162 hash-equal duplications measured for hash proof, 67 were labelled not worth acting
on [[S6]](#s6). It would need a decision of its own and a measurement on a public
repository, and can wait until an audit shows the sweep missing copied runs [[S23]](#s23).

Skipping the judge for proven copies is not proposed. ADR-0015 left room for a judge-free
path once hash proof existed [[S5]](#s5), but, as Section 4.3 says, a proof does not show
that a copy is worth acting on. Under precision before recall (N1), the
judge keeps filtering.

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
