---
kind: record
date: 2026-12-05
status: current
---

# toki: finding copies and near-copies in code that coding agents write

**Date:** 2026-12-18 · **Status:** a white paper on toki 0.6.1 and its default configuration,
v6. How the system works in detail is in the [architecture](../../../reference/architecture.md)
and [diff-check pipeline](../../../reference/diff-check-pipeline.md) references. The HTML and
PDF in this folder are built from this file ([how](./BUILD.md)) and never edited by hand.

## Abstract

Coding agents frequently re-implement code that already exists, because they typically see
only a few files of a repository. Over time the resulting copies accumulate and drift apart.
toki detects them, and it operates in two modes. The *diff check* compares the functions that
an agent has just written or changed with an index of the whole codebase, while the copy is
still cheap to undo. The *sweep* compares every function and code block in the codebase with
every other unit of its kind, in order to list the copies already present. In
signal-processing terms, the diff check is a cross-correlation and the sweep an
autocorrelation. The sweep constructs a self-similarity matrix of the codebase, masks the
trivial matches, such as each unit against itself, and reads the copies off as peaks.

Pairs are found in two ways: by the cosine of two units' embeddings, and by *hash proof*,
which pairs two functions when four consecutive statements in each hash to the same value
after normalisation. toki judges nothing. A finding states facts: how the pair was found,
where each side lies, and what other code shares the match. The coding agent that ran the
check decides each finding with the repository at hand, and changes nothing without the
user's approval. toki parses TypeScript and Python, makes no model call other than the
embedder's, and, with its default local embedder, sends no code off the machine.

This paper describes the system, situates it among clone detectors and code-review tools, and
reports what has been measured and observed in use. In each of the five repositories on which
toki was tried, it paired a copy that had *drifted*, one in which a fix had reached one side
and not the other, with its twin; the three fixes that a sweep led to in real use all
concerned such copies. Once the index is built, a check takes seconds. With its findings,
agents matched the consolidations that maintainers later made in 4 of 8 sessions, against 2
of 8 without them.

These results carry costs and limits, which Section 9 discusses. In one session the agent
shared code that the repository deliberately keeps mirrored. Most cosine findings are not
copies, a session with toki cost 61% more and took 2.5 times as long, and a sweep's ordering
can place the drifted copies hundreds of positions down. The evidence is limited: a handful of
repositories, single runs, and no audited sample of the agent's decisions. The clearest next
step is to state the drift itself as a fact.

## 1. The problem

A coding agent writes code from the contents of its context window, which holds the task, the
files it has opened and the results of its searches, but rarely the whole repository. When a
task requires a helper, writing one is the cheapest course of action. If an equivalent helper
already exists three directories away, the agent has thereby written a copy.

Recent studies have measured how often this occurs. Ma and colleagues constructed RepoReuse, a
multi-turn benchmark, and audited 3,000 agent turns. By the fifth turn, agents had left
duplicated logic in 50.8% of task chains, while pass rates barely changed [[1]](#r1): a copy
that works passes the tests. Huang and colleagues compared pull requests written by LLM agents
with those written by people, and found the agents' pull requests to be more redundant, often
because opportunities to reuse code were missed. Reviewers nonetheless responded to them more
neutrally or positively [[2]](#r2). Review, therefore, does not reliably catch a copy either.

Industry figures point in the same direction, although they warrant more caution. GitClear, a
code-analytics vendor, reports "4x more code cloning" and a rise in copied and pasted lines
from 8.3% to 12.3% of changes between 2021 and 2024, while lines moved in refactoring fell
from 25% to under 10% [[3]](#r3). Its report of the previous year made the same point on data
from 2020 to 2023 [[4]](#r4). Both are a vendor's claims about its own customers' data.

Google's DORA survey for 2024 measures something different. It reports higher individual
productivity with AI adoption, but also estimates that each 25% increase in adoption is
associated with 1.5% lower delivery throughput and 7.2% lower delivery stability, a result
that its authors report as contrary to their expectations [[5]](#r5). DORA does not measure
duplication, and so neither confirms nor refutes GitClear. It does, however, show that writing
more code faster is not the same as delivering better.

The cost of a copy extends beyond its lines. Two copies of one rule drift apart when a fix is
applied to one and not the other, leaving the codebase with two rules that differ by accident.
A near-copy, with the same logic under renamed variables or with one additional branch, is
harder still to detect by eye. Not every copy is a problem: a framework may deliberately keep
one adapter per platform, and a short guard repeated in two places may never change. The
copies worth finding are those whose sides must change together, and those that have already
drifted demonstrate as much.

Two capabilities are therefore required. New code should be checked against the codebase as it
is written, while undoing a copy still takes a single edit. The copies already present in a
codebase should be listed, so that a person or a coding session can decide which to merge.
toki is designed for both.

## 2. Design principles

toki is a Python tool that a coding session, or a harness that drives coding agents, runs in
any repository [[S1]](#s1). Eleven principles, arranged in five groups, shape its design. They
were derived from the design, the decisions and the results, rather than written in advance
[[S24]](#s24). The specification's requirements (N1 to N6) and the design decisions apply these
principles to particular cases, and are cited below where relevant.

*Overarching.* This principle governs all the others.

- **Simplicity.** Prefer the simplest solution that does the job, in what is built, in how it
  is structured and in how it is used. Alignment, for example, is disabled because it yielded
  no gain in precision and fewer hits (Table 2); the check builds what it needs the first time
  it runs (Section 5.1); and a finding carries only facts, so that it contains no opinion that
  would itself require checking.

*Method.* How toki is built, what enters it, and when it is trusted.

- **Evidence over assumption.** Choices are made by measurement, and the decision rule is fixed
  before the run. Every setting in the v6 configuration cites the logged experiment that
  selected it, or states that no experiment tested it [[S4]](#s4) (Section 6).
- **Earn trust before autonomy.** The tool offers advice until its precision has been measured.
  toki is therefore report-only: nothing in it marks a finding as safe for an agent to act on
  unaided. The specification's precision targets apply to the agent's decisions on findings,
  and are measured on an audited sample of 100 or more (N1) [[S1]](#s1).

*Aim.* What the tool is for, and which trade-off it makes.

- **Precision before recall (N1).** A wrong finding costs more than a missed one. Missing a
  copy is cheap, whereas a forced bad abstraction, such as merging two functions that will
  change for different reasons, is expensive. toki places the precision at the point where a
  finding is acted on. A proof is a fact, and every finding is passed to an agent that decides
  it on evidence from the repository and changes nothing without the user's approval. A pair
  that is not a copy therefore costs reading, not a wrong change, and the cosine cut is set to
  lose no real copy rather than to filter [[S5]](#s5).
- **Correct at the cheapest point.** A problem should be caught where undoing it costs least.
  The diff check runs when a copy is written, while undoing it still takes one edit, and it
  does not attribute to a change a copy that was already present. Listing the copies already in
  a codebase is a separate task, which the sweep performs.

*Structure.* How the solution divides the task.

- **Separate fact from judgement.** Prove, compute or declare what can be known, and judge only
  what cannot. An equal hash proves a copy (Section 4.3), a cosine states how alike an
  embedding model finds two pieces of code, and a repository declares its own deliberate copies
  (Section 5.2.5). Whether a copy is *worth acting on* (whether a reviewer would consolidate it)
  is a judgement, which toki leaves to the agent [[S5]](#s5).
- **Judgement where the context is.** A decision belongs to whoever can see enough to make it.
  The agent in the session can read the repository and its history, so the findings are passed
  to that agent, which states what it would do and why. The user lives with the outcome, so the
  agent changes nothing without the user's approval [[S5]](#s5).
- **Cheapest means first.** The costly resource is spent last, and it is bounded. Hashes and
  embeddings are cheap, and they find the candidates. The costly resource is the reader's
  attention, which is bounded by the cut, the neighbour count, a cap on hash pairs, the merging
  of overlapping pairs into one finding, and, in the sweep, mutual nearest neighbours at a high
  cut.

*Qualities.* Properties that the finished solution must have.

- **Repeatable and traceable.** The same input yields the same answer, and every answer can be
  traced to its cause. Configurations are versioned (N4), a repository's own overrides are
  recorded with each run (Section 5.1), and experiment logs are append-only. A finding's id is
  a hash of both sides' places and code, so that the same pair receives the same id on every
  run, and two sweeps of one commit produce byte-identical reports [[S18]](#s18).
- **Never in the way.** The tool's failure or slowness must not cost its caller. The diff check
  runs inside the caller's review stage, after the agent writes code and before merge, and
  finishes within that stage's time budget (N2; 1,800 seconds in v6), which starts once the
  base commit's index is found or built [[S9]](#s9). If it fails or runs out of time, it
  returns no findings and reports as much, and the review stage proceeds (N6). toki therefore
  never blocks a merge.
- **No new exposure (N5).** toki sends the code to no party that does not already hold it.
  Every network, model, database or file call resides in an adapter, and import contracts
  verify this. The commands make no model call other than the embedder's. The default embedder
  runs on the local machine, so nothing leaves it; the one hosted embedding service is used
  only on public code [[S5]](#s5), [[S8]](#s8).

A *finding* is one reported pair. It comprises its id; how it was found, either a *proof* or a
*cosine* together with the embedding model that produced it; each side's file, symbol and
lines; and the facts surrounding the pair (Section 4.4). It contains no verdict, confidence or
proposed change. Every finding is passed to the agent that ran the check, which decides it
[[S5]](#s5).

## 3. Units

toki compares *units*. A unit is either a function with a body and a name (a declaration, a
method, or an arrow function assigned to a name) or a *sub-block* within a function: a loop, an
`if` with its body, an `else` body, a `try`, `catch`, `except` or `finally` body, a Python
`with` statement, or a `case` of a switch or `match` [[S2]](#s2). Functions and sub-blocks are
the two *levels*. They are found by tree-sitter parsers, one for TypeScript and one for Python,
served as a single parser, so that a repository may contain both languages (Figure 1).

Each unit is embedded as a vector, so that two units can be compared by the cosine of their
vectors. The vectors are computed on the original code by the same embedding model in the diff
check and the sweep (Table 1), behind a fixed instruction that asks the model for code with the
same behaviour, and are scaled to unit length so that an inner product is a cosine (Figure 2).

Both of toki's modes, the diff check and the sweep (Section 5), retain only the units that pass
a noise filter. The filter requires at least 5 statements for a function or 3 for a sub-block,
and a path that matches none of the excluded globs, such as those for tests, type declarations
and stubs, migrations, and generated, vendored and built code [[S2]](#s2). The sole exception
is hash proof's *hash-only* units in the diff check's index: functions below the
five-statement floor, retained without a vector (Section 4.3).

![A nine-line TypeScript function, totalInStock, with its five statement nodes numbered. The whole function is a function unit, kept. Its for loop is a sub-block of three statements, kept. Its if body is a sub-block of two statements, dropped by the noise filter.](./figures/fig-1-units.svg)

*Figure 1. Units. A function yields a function unit, and a sub-block for each loop, `if` body
and similar construct within it. The noise filter retains a function of at least 5 statements
and a sub-block of at least 3. The statement counts are those that toki's parser reports.*

Each unit also has a *fingerprint*, a SHA-256 hash of its normalised tokens, in which each
identifier is replaced by a placeholder numbered by its first occurrence within the unit, each
literal is replaced by its type, and comments and layout are removed [[S2]](#s2). Two units
that differ only in names, literal values, formatting and comments therefore share a
fingerprint, whereas a change to the logic, or to the positions at which the same identifier
recurs, yields a different one (Figure 2).

![Read top to bottom. The unit from Figure 1 becomes two things. Left, the embedding model reads its original code behind an instruction and gives 1,024 numbers scaled to unit length: a direction, compared with other units by the cosine. Right, its tokens are normalised, names numbered and literals replaced by their type, and hashed with SHA-256 into its fingerprint.](./figures/fig-2-vector-and-fingerprint.svg)

*Figure 2. A unit's vector and fingerprint. The vector, computed from the original code, is
compared by cosine with other units' vectors; the fingerprint, computed from the normalised
tokens, matches only a copy. The values shown are those of this unit.*

## 4. Mechanisms

Four mechanisms identify the candidate pairs and establish what is known about them.
Similarity search and self-similarity find pairs among the units of Section 3, hash proof
proves short copies, and the finding gathers the facts that surround each pair. Section 5
assembles these mechanisms into toki's two modes: the *diff check*, which compares the units
that a diff adds or changes with the indexed codebase, and the *sweep*, which compares every
unit of a repository with every other. The sweep considers only units *in scope*, namely those
that lie under a source root and pass the noise filter (Section 5.2.1).

### 4.1 Similarity search

Similarity search takes a unit's vector, retrieves its nearest neighbours of the same level by
cosine, and retains those at or above a threshold, the *cut*. Each retained neighbour forms a
candidate pair. Table 1 gives the diff check's neighbour count and cut, and Section 4.2.3
describes the sweep's stricter, mutual variant.

The cosine can reflect what code does rather than how it is written. In Figure 3, A and B
compute the same total and share no line: A accumulates a running total in a loop, whereas B
uses other names, an early return, and a chain of `filter`, `map` and `reduce`. Their cosine
is 0.751, above the diff check's cut of 0.70, so they form a candidate pair, even though their
fingerprints differ and no hash proof could pair them (Section 4.3). D is written in the same
manner as A, as a loop with an `if`, but collects the names of the items out of stock; at
0.530 it falls below the cut. An unrelated function scores 0.135. This is a single measured
example rather than a benchmark (the measurements are reported in Section 6). At 0.751, A and
B would not reach the sweep's stricter cut of 0.85.

![Top, two functions that give the total value of the items in stock: A with a for loop and an if, B with filter, map and reduce and other names. Bottom left, the units' vectors as arrows at their true angles from A: B at cosine 0.751 inside the cone of the 0.70 cut; D, the same loop shape as A doing another job, at 0.530 outside; an unrelated function C at 0.135. Bottom right, D's code.](./figures/fig-3-similarity-search.svg)

*Figure 3. Similarity search compares what code does. A and B, written differently to perform
the same task, form a candidate pair; D, written like A to perform another task, remains below
the cut. Cosines were measured with toki's embedding model, Qwen3-Embedding-0.6B, and v6's
instruction, on these four functions.*

### 4.2 Self-similarity

Self-similarity compares every unit of one level with every other, and the sweep is built upon
it (Section 5.2). It is analogous to an autocorrelation of the codebase (Section 5). An
autocorrelation always exhibits a peak at zero lag, since every signal matches itself
perfectly, and the informative structure lies in the remaining peaks. The sweep faces the same
problem and resolves it in the same way, by masking the trivial peaks before searching for
genuine ones. Three kinds of trivial peak arise here:

- a unit matching itself;
- two sub-blocks of one function, which share its names and context;
- a block copied many times, whose exact copies would occupy every slot in a unit's list of
  near neighbours.

#### 4.2.1 The self-similarity matrix

Consider a square matrix with the in-scope units of one level on both axes, ordered so that the
units of each function are adjacent (Figure 4), and with each cell holding the similarity of
its two units. Three kinds of cell are masked before any value is read. The diagonal holds each
unit against itself. Each function's square around the diagonal holds pairs of units from that
one function, which share a context and carry no information about duplication. A unit's own
copies are also masked when its near neighbours are sought, as Section 4.2.3 explains. The
remainder of the matrix is largely unremarkable apart from a few peaks, of which toki seeks two
kinds.

![A schematic grid with twelve sub-blocks on each axis, grouped into five functions A to E. The diagonal is masked dark grey; the cells inside each function's square are masked with grey hatching. One symmetric pair of cells is solid accent colour: an exact peak, a copy. Another symmetric pair is a lighter accent with a thick accent border: a soft peak, a near-copy.](./figures/fig-4-self-similarity-matrix.svg)

*Figure 4. The self-similarity matrix of one level. Once the diagonal and the same-function
cells are masked, a copy stands out as an exact peak and a near-copy as a soft one. Schematic:
no measured values.*

#### 4.2.2 Exact peaks: copy groups

An exact peak consists of two units with equal fingerprints (Section 3).

A *copy group* comprises every in-scope unit of one level with a given fingerprint, provided
that each has at least 20 named syntax nodes and that the group spans two or more functions.
The node floor excludes short idioms that are equal by coincidence. When every member of a
sub-block group lies inside a member of a single function group, the sub-block group is folded
into that function group: two copied functions necessarily contain copied blocks, and listing
those blocks separately would merely repeat the function group [[S2]](#s2).

#### 4.2.3 Soft peaks: near-copy groups

A soft peak consists of two units whose vectors are close without being equal. For each level,
the sweep computes every inner product by brute force, 1,024 rows at a time, and a pair joins a
*near-copy group* when each unit is among the other's 10 nearest neighbours and their cosine is
at least 0.85 [[S2]](#s2).

The masks are applied before the nearest neighbours are taken: units of the same function, a
unit's own copy-group mates, and, for sub-blocks, blocks whose functions share a function copy
group with the unit's function. The copy-group mask is essential. Without it, a block copied
ten times would fill its own top-10 list with exact copies, and a near variant, the eleventh
nearest, would never surface. With the mask, near variants appear behind the exact copies,
which are already reported as a copy group.

#### 4.2.4 From peaks to groups

Mutual pairs are joined into connected components, so that if `p` pairs with `q` and `q` with
`r`, all three form one group (Figure 5). Each group, whether copy or near-copy, is then
assigned a *centre*: the member with the highest summed cosine to the others, with ties broken
by id. The centre is paired with each member outside its own function, and these pairs, each
with its cosine, are what the report lists. A group of `m` members therefore lists at most
`m − 1` pairs rather than one per edge, and no listed pair joins two units of the same
function. One side of each pair is designated the new one by a fixed rule (the unit that is
not exported, otherwise the later id), so that a rerun lists the same pairs in the same
orientation.

![Three panels read left to right. First, units joined by mutual top-k pairs at the cut, with a one-way neighbour dropped. Second, the pairs form one connected group. Third, the centre is paired with each member outside its function; a member in the centre's own function gets no pair.](./figures/fig-5-peaks-to-groups.svg)

*Figure 5. From peaks to groups. Mutual pairs are joined into a group, and only the centre's
pairs to members in other functions are listed. Schematic.*

#### 4.2.5 Limits of the analogy

A true autocorrelation shifts a signal against itself over every offset, whereas the sweep
compares fixed syntactic units, namely whole functions and whole sub-blocks as the parser
delimits them. A stretch of statements copied into two otherwise different functions, and not
aligned with a sub-block boundary, is diluted in each function's vector, which also encodes
everything surrounding the stretch, and neither fingerprint matches. Sub-blocks recover the
case in which the copy is a whole loop or branch (the worked example in Section 5.3 is one
such case), but not the general case. Hash proof's runs of four statements, which slide over a
function one statement at a time, approximate a true sliding correlation far more closely, but
they belong to the diff check, and the sweep does not use them [[S6]](#s6).

### 4.3 Hash proof

Hash proof reaches two kinds of short copy that cosine search misses: functions under five
statements, which the noise filter never indexes, and short stretches copied into a longer
function, which are diluted in its vector. It pairs two functions irrespective of their
cosine, and its finding states that the copy is proven (Figure 6).

![Read top to bottom. A run of four statements slides one statement at a time over function A (seven statements) and function B (eight). A's run 3 and B's run 2 have equal hashes, in the accent colour. This proves a copy, verbatim or renamed, whatever the cosine, and the finding shows the caller the proof.](./figures/fig-6-hash-proof.svg)

*Figure 6. Hash proof. Equal hashes of a four-statement run prove two functions to be a copy,
irrespective of their cosine. The finding names the proof; whether the copy is worth sharing
is the caller's decision. Schematic.*

A *run* is four consecutive statements of a function or a sub-block, taken at every start
position (stride 1). Each run whose statements contain at least 30 named syntax nodes is
normalised as for the fingerprint, except that identifiers are numbered within the run, and is
then hashed. Two runs with equal hashes constitute a *proof*, which is *verbatim* when the
runs' tokens are also equal as written and *renamed* otherwise. A proof pairs the two functions
that contain the runs, irrespective of their cosine, and it reaches functions under the
five-statement floor, each of which is retained in the index as a *hash-only* unit, stored
whole but without a vector [[S6]](#s6). A proven finding points at the proven runs rather than
at the whole functions, and lists the names and literals that differ between them.

Three rules bound the number of proven pairs. First, from each set of functions sharing a
hash, one is chosen: an indexed function takes precedence over another function of the same
diff, so that the original is named rather than a second new copy, followed by the one in the
same module, then the one sharing the most directories, then by path. Second, each diff
function receives at most three hash pairs, largest run first. Third, a changed function whose
earlier version already had the same match is not paired again, since that copy was already
present.

A proof establishes that code was copied, not that sharing it is appropriate: a copy may be
deliberate, or two pieces may be bound to change for different reasons. The finding states the
proof, and the caller decides. Hash proof belongs to the diff check alone; the sweep does not
read runs.

### 4.4 What a finding says

Each finding of the diff check consists of facts that the reader can verify [[S2]](#s2),
[[S5]](#s5):

- **How it was found.** Either `proof`, with its form (verbatim or renamed) and the lines of
  the proven runs on each side, or `cosine`, with the score and the embedding model that
  produced it. The run states its base commit and configuration version once, and the
  configuration pins the embedding instruction, so that every cosine can be traced to its
  source.
- **Where each side is.** File, symbol, level and lines. A cosine finding points at both units
  in full; a proven one points at its runs.
- **Company.** The extent to which other code shares the match. For a proven pair, these are
  the functions that share the proven run; for a cosine pair, the new unit's other neighbours
  above the cut. A large company indicates that the pair belongs to a family.
- **Existing.** For a function pair, an indexed function that both sides resemble, that the two
  do not both already call, and that both sides may import: a candidate for a helper that
  already performs the common task. It appears in the JSON output only, and has not yet earned
  a place in the text: in two manual reads, of 119 and of 9 pointers, it named one helper that
  had not been planted for the test, and the new code already called that one. Most pointers
  were a third near-copy or noise [[S23]](#s23).

A finding's id is a hash of both sides' files, symbols, levels and fingerprints, so that the
same pair receives the same id on every run, and a new one when either side's code changes.
Pairs that point at one target (a function and its own sub-blocks matching one function) are
merged into a single finding, the proven pair first, then the widest. On a changed unit, a
finding stands only where its lines touch a changed line, so that a change is not blamed for a
copy elsewhere in the function. A match's lines are those of the base commit, except where the
match is itself a unit of the diff, since the diff's units are also searched against each
other: such a match carries the working tree's lines, and the text output does not indicate
which case applies [[S23]](#s23).

A finding does not state whether either side has changed without the other. That fact, the
drift, was the most frequent deciding factor in whether a copy was worth fixing (Sections 6
and 7), and at present the agent reads it from each side's history itself.

Before the findings are emitted, pairs on toki's *suppression list* are dropped. The list is
keyed on both units' fingerprints, so that an entry survives a move or a rename, and a pair
whose vectors have drifted by more than 0.1 in cosine distance is raised again [[S2]](#s2).
No part of toki writes the list yet [[S23]](#s23).

toki computes no families of copies. When several findings, or a large company, point at one
function written once per framework, per client or per adapter, the agent identifies the
family's other members and may propose a single abstraction for it, with evidence and the
user's approval [[S7]](#s7).

## 5. Modes: the diff check and the sweep

toki operates in two modes, the diff check and the sweep, each of which is assembled from the
mechanisms of Section 4.

The two modes perform the same comparison on different inputs (Figure 7). The **diff check**
takes the units that a diff adds or changes and compares each with every indexed unit of its
level, and with the diff's other units. It resembles a cross-correlation, in which one signal
(the new code) is slid against another (the codebase) to locate where the two match. The
**sweep** compares every unit in scope with every other unit of its level, functions with
functions and sub-blocks with sub-blocks. It is therefore an autocorrelation of the codebase
against itself, whose result is a self-similarity matrix in which copies appear as peaks.

![Two panels read top to bottom. Left, the diff check: diff units and the index both feed a comparison step, which gives candidate pairs (cross-correlation). Right, the sweep: in-scope units feed the same comparison step against themselves, which gives candidate groups (autocorrelation).](./figures/fig-7-two-paths.svg)

*Figure 7. Two modes, one operation. The diff check compares new code with the codebase; the
sweep applies the same comparison to the codebase itself. Schematic.*

Section 4.2.5 sets out where the correlation analogy ceases to be accurate.

### 5.1 The diff check

The diff check is a chain of seven filters, each implemented as one module, and every external
service sits behind a port [[S2]](#s2), [[S22]](#s22). Every setting in the v6 configuration
either cites the logged experiment that chose it or records that no experiment tested it
[[S4]](#s4); Table 1 examines the file setting by setting.

*Table 1. The diff check's settings in v6, and the source of each.*

| Stage | Setting in v6 | Source |
|---|---|---|
| Map units | tree-sitter parsers for TypeScript and Python: functions and sub-blocks the diff adds or changes; pre-change versions excluded | Spec F1, F3 |
| Prepare | at least 5 statements (function) or 3 (sub-block); tests, declarations and stubs, migrations, generated, vendored and built files excluded; original code, not normalised | Floors untested on TypeScript; they cut a similar share of Python [[S26]](#s26); representation E1 [[S12]](#s12) |
| Prepare | hash proof: runs of 4 statements of at least 30 named nodes | S1, on TypeScript [[S15]](#s15); carried over to Python |
| Embed | `Qwen/Qwen3-Embedding-0.6B`, behind the instruction "Given a piece of code, retrieve code that implements the same behaviour"; no transform beyond unit length | E4 [[S11]](#s11); instruction EI [[S16]](#s16); E1 [[S12]](#s12) |
| Search | top 10 per unit, cosine at least 0.70; at most 3 hash pairs per diff function | Top 10 untested below 10; cut V6C [[S14]](#s14); cap S1 [[S15]](#s15) |
| Suppress | suppression list; drift past 0.1 cosine distance re-raises a pair | Drift untested |
| Align | off: Smith-Waterman reranking gave fewer hits, worse localisation and no precision gain | E2 [[S13]](#s13) |
| Merge and emit | overlapping findings merged, proven first, then the widest; every finding shown, facts only | Spec F9; ADR-0027 [[S5]](#s5) |
| Pipeline | time budget 1,800 s; fails open | Interim; not re-derived for a check without model calls [[S23]](#s23) |

**Running it.** `toki setup` writes a repository's `.toki/config.toml` (its source folders,
and any of the few settings that a repository may change, each of which is recorded with every
run) and a section of the repository's agent instructions that directs its coding sessions to
run the check [[S9]](#s9). The check is intended to run within a coding session's own review,
once the agent considers its work ready and before it proposes a commit. `toki check` checks
all the work on the branch, whether committed, uncommitted or untracked, against the point at
which the branch left the main branch. To do so, it captures the work as a commit to which no
branch points, so that no branch or file is altered. The base commit's index is built when it
is first needed, under a lock, and a sweep of the same commit reuses it. With the index built,
a check took 5 to 11 seconds in the session of Section 7; building the index from a fresh home
took 33 to 107 seconds in total on hono and redis-py [[S20]](#s20), [[S21]](#s21).

**The output.** The check prints its findings either as text or as a single JSON document. Its
first lines name the commit with which the work was compared and the configuration. Each
finding then gives its id; `proof`, or `cosine` with the score and the model; the files, lines
and functions of the new and matching sides; the lines that matched; the proof's line, where
there is one; and the company. The command always exits with status 0, except on a malformed
command line.

**Who decides.** The agent decides each finding with evidence drawn from the repository: reuse
the existing code, extract one implementation that both sides can use, or keep both, which is
the default. The instruction text written by `toki setup` sets out the rules [[S7]](#s7).
Before choosing, the agent answers two questions with evidence: whether the two pieces perform
the same job rather than merely appearing alike, and whether one side has ever been changed
without the other, which it reads from each side's `git log -L`. It recommends reuse or
extraction only when both of the following hold: changing one piece and omitting the other
would make the program wrong, and the agent names that failure; and both sides can import the
shared code. When two pieces perform different jobs but share one step, it may propose
extracting that step under the same two conditions [[S7]](#s7). A saving in lines or an
improvement in tidiness is not sufficient, and boilerplate that has never drifted is retained.
The agent records each decision and its evidence with `toki answer`, lists every finding in its
report, and asks the user whether each is a real copy; it changes nothing without the user's
approval, and it records the user's answer. The decisions and answers are saved with the run,
outside the repository, and `toki history` counts them without reading any code.

### 5.2 The sweep

#### 5.2.1 Scope

The sweep reads the index build of one commit, the same build that the diff check uses, and
builds it first if none exists [[S9]](#s9). A unit is in scope when it lies under a source
root, `src` by default, at any depth, and passes the noise filter of Section 3. A repository
may name several source roots.

#### 5.2.2 The chain

After grouping (Section 4.2), three further filters run (Figure 8) [[S2]](#s2).

![Four steps read top to bottom: group, deliberate, suppress, emit. The result, in the accent colour, is a ranked report of every group left, each with its centre's pairs and their cosines, and a roll-up by file.](./figures/fig-8-sweep-chain.svg)

*Figure 8. The sweep chain. No step calls a model other than the embedder, every remaining
group is listed, and nothing is written back.*

- **Deliberate.** Some code is kept in two places intentionally, such as a deprecated module
  beside its successor, or a package that must not depend on another. The target repository
  can declare such places in a file of its own, `.toki/sweep.toml`, in entries that each give
  two or more path globs and a reason. A pair whose two files match two different globs of
  one entry is excluded, and the report counts what each entry excluded [[S5]](#s5).
- **Suppress.** The suppression list operates as described in Section 4.4. The sweep writes
  nothing to it.
- **Emit.** Every remaining group is listed in queue order: copy groups first, the largest by
  named nodes first, followed by near-copy groups in order of their best cosine. Each group
  gives its members and its centre's pairs with their cosines.

The report concludes with a *roll-up*, which merges groups whose code is nested within one
file (a whole function and the blocks inside it are likely to constitute one problem) and
lists the files that hold several groups [[S2]](#s2).

#### 5.2.3 Cost

An all-pairs comparison costs O(n²) per level, a cost that the sweep pays in arithmetic. On
hono, a public TypeScript web framework, 311 functions and 713 sub-blocks were in scope at
v4.13.19, amounting to about 0.6 million inner products, or a few dense matrix products on
vectors of 1,024 dimensions. The sweep of that commit, index build included, took 34 seconds
on one GPU (Section 5.3). On redis-py, a Python client library, between 683 and 1,276
functions and between 1,100 and 2,258 sub-blocks were in scope at the commits measured, and a
sweep took 49 to 127 seconds, index build included [[S18]](#s18). The reader's time is the
greater cost. On redis-py a sweep lists 398 to 834 groups, which the roll-up folds into 160 to
270 places [[S18]](#s18).

The sweep's three settings (the node floor of 20, the neighbour count of 10 and the cut of
0.85) are toki's defaults and do not form part of the v6 configuration [[S3]](#s3). They were
taken from a single logged experiment step on two repositories, before the embedding
instruction was introduced, and Section 6 reports what has been measured since.

#### 5.2.4 Report-only, without a time budget or fail-open

The sweep writes a ranked JSON report and a text summary, and nothing else. It adds nothing to
the suppression list and changes no code [[S5]](#s5). It also sets aside two of the diff
check's requirements, N2 and N6, for reasons that hold for an offline scan. The review stage's
time budget does not apply, because nothing waits on a sweep; and since the sweep makes no
model call, it has no call budget either. Nor does it fail open: a setup error, such as a
malformed deliberate-copies file or a commit with no build, halts the sweep with a message that
names the remedy, and no report is written. The report is a list of leads, not a measured
result [[S5]](#s5).

#### 5.2.5 Why the deliberate-copies file exists

The case for the file arises from hono. Its deprecated core adapters, under `src/adapter/`,
copy their successor packages, under `adapters/`, by design until the next major version
removes them, and the two cannot share code. An audit of an early sweep of hono labelled none
of the groups that paired the two as worth acting on [[S27]](#s27). Under v6, at v4.13.19,
they account for 27 of the sweep's 91 groups. A single declaration, "the core adapters copy
the adapter packages", covers them: on the sweep of Section 5.3 it excluded 38 pairs and 25
whole groups, leaving 66.

#### 5.2.6 What the sweep does not use

The sweep does not use hash proof (Section 4.3). Its copy layer finds whole units with equal
fingerprints, which are proven copies by the same normalisation, but it does not slide runs
over functions; a short stretch copied into two different functions is therefore found only by
the diff check.

### 5.3 A worked example on hono

The report below is taken from a sweep of hono v4.13.19 (`676c8f80`) under v6, with the single
deliberate entry of Section 5.2.5 committed on top as `.toki/sweep.toml`. It lists 66 groups,
11 copy groups and 55 near-copy groups, which the roll-up folds into 39 places. The sweep was
run for this paper with toki 0.6.1 and is not logged as an experiment: the commit, the
configuration and the entry suffice to repeat it, and the figures for hono in Sections 5.2.3
and 5.2.5 derive from it and from the same sweep without the entry. The sweep makes no
judgement, so the two groups below are what a reader would see, and their interpretation rests
with the reader.

**A copy group.** The group at the top of the report pairs the JWT and JWK middleware
(`src/middleware/jwt/jwt.ts` and `src/middleware/jwk/jwk.ts`). Each reads a token from a
cookie, plain or signed, with or without prefix options, in an identical 22-line
`else if (options.cookie)` branch, at lines 99 to 120 in both files, which begins:

```ts
} else if (options.cookie) {
  if (typeof options.cookie == 'string') {
    token = getCookie(ctx, options.cookie)
  } else if (options.cookie.secret) {
    if (options.cookie.prefixOptions) {
      token = await getSignedCookie(
```

The two branches are sub-blocks of 110 named nodes with equal fingerprints in two different
functions, so they form a copy group of two, ranked first as the largest. Only the block level
identifies them as copies, because the middleware functions as a whole differ. The same two
functions also form four further copy groups of smaller blocks, at ranks 2, 3, 4 and 6, and a
near-copy group of the whole functions at cosine 0.932, at rank 32. The report thus reveals a
family of copies between two files, although no single line of it states as much. Whether to
share the cookie-reading code is a decision for a reader with the repository at hand, and the
files' history is where that reader would look. The history shows both kinds of change. Some
changes were made to both sides in one commit: a realm for the `WWW-Authenticate` header
(`30277aee`, August 2026) and a fix to the bearer check (`5463db27`). One reached a side late:
a custom header name was added to JWT on 17 June 2025 (`9e42fd1c`) and to JWK 50 days later
(`820d59cb`). The two files must change together, and on at least one occasion they did not,
which argues for a single helper for the parts they share. The report shows none of this; a
reader finds it with `git log` on the two files.

**A near-copy group.** In `src/jsx/utils.ts`, `isValidAttributeName` and
`isValidStylePropertyName` each scan a name for permitted characters, fall back to a regular
expression on the first other character, and cache a valid name. Their loops differ only in
the regular expression, the cache, and two characters, `.` and `:`, which attribute names also
permit:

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

The fingerprints differ, so there is no exact peak, but the two loop sub-blocks lie within each
other's ten nearest neighbours at cosine 0.930, which forms a soft peak. Their `if` bodies join
the same group, at rank 33. A reader might share a validator here, or might keep two small
loops on a hot path inlined by design. toki presents the pair and its cosine, and leaves that
choice to the reader.

The report also exhibits a known weakness: the group at rank 32 pairs each middleware's inner
handler with the function that returns it. Pairs of a function with a function nested within
it are among the sweep's wrong groups (Section 6).

## 6. Evaluation

The settings of toki were chosen by logged experiments. Each experiment recorded a question, a
decision rule fixed before the run, a frozen configuration and a decision. Table 2 lists the
experiments behind v6 and the sweep, the trials of what an agent does with the findings, and
the quantities counted in use; Figures 9 to 14 present them graphically.
The targets are TypeScript and Python repositories, with the exception of POJ-104, a set of C
and C++ programs that was used only to compare embedding models and transforms.

*Table 2. The measurements behind v6 and the sweep, and the quantities counted in use. "Worth"
means labelled worth acting on: a reviewer would consolidate the copy. The text below the table
states who labelled each row.*

| Question | Data | Result | Source |
|---|---|---|---|
| Which embedding model | hono re-implementation sets; POJ-104 | Qwen3-0.6B led on POJ-104 (MAP@R 0.974 against UniXcoder's 0.326) and tied on hono's recall (29 of 30, 28 of 30) | E4 [[S11]](#s11) |
| Original or normalised code | the same sets | Normalising lost retrieval recall; original kept, no transform | E1 [[S12]](#s12) |
| Does alignment help | the same sets | No precision gain beyond one flag in about 30; fewer hits | E2 [[S13]](#s13) |
| Hash proof's yield and cost | real copied fragments from typeorm, mikro-orm, ionic-framework | Runs at 30 nodes reach 12 of the 14 worth copies the floor drops, at 0.242, 0.063 and 0.089 extra pairs per patch | S1 [[S15]](#s15) |
| Does an embedding instruction help | hono re-implementation sets; a Python set from toki | At the cut that keeps every hit, 24% and 31% fewer pairs on hono's sets and 46% on the Python set, no hit lost | EI [[S16]](#s16) |
| Floors and globs on Python | toki's own code | The statement floors cut a similar share as on hono; no Python glob drops a source file | Py [[S26]](#s26) |
| Search cut | 296 saved check runs on four public repositories, 1,124 distinct pairs | Real copies lost: 0.70 none, 0.71 two, 0.75 seven; 0.70 chosen | V6C [[S14]](#s14) |
| Sweep recall | eight commits of hono, redis-py and toki whose later history consolidated or fixed a copy | 6 of 8 targets listed, in both of two runs: 4 of the 6 copies later consolidated or fixed, and both mirrors kept on purpose; one missed by the statement floor, one by the cut | X2 [[S18]](#s18) |
| Sweep precision | 100 groups, a seeded sample stratified by repository and layer | 62 right, 10 partly right, 28 wrong; every one of the 17 copy groups right, 45 of 83 near-copy groups | X3 [[S18]](#s18) |
| Agent decisions on findings | six cases from hono and redis-py history: four the maintainers later consolidated, two mirrors they keep; the instruction text before the shared-part rule | The agent matched the maintainers in 6 of 6 | Trial [[S20]](#s20) |
| Is the check useful to an agent | the same six cases under the current text, with toki and without, two runs each | With toki, 4 of 8 consolidations matched against 2 of 8 without; mirrors kept in 2 of 4 against 4 of 4, one wrongly shared and one more offered | Rerun [[S19]](#s19) |
| Is the sweep useful to an agent | six of the eight commits, one session with the report and one without | Each arm matched the same 2 of 4 consolidations and kept both mirrors | X4 [[S18]](#s18) |
| Does `existing` name a helper | 128 pointers read by hand: saved runs on four public repositories, and the private session of Section 7 | One helper that was not planted, which the new code already called; the rest third near-copies or noise | [[S23]](#s23) |
| The agent's decisions in use | the 35 findings of Section 7's session; the user answered 11, chosen, not sampled | All 35 decided `keep`; the user's 11 answers agreed: 3 real copies, both proven ones among them, kept, and 8 not copies | [[S21]](#s21), [[S23]](#s23) |

![Three panels read top to bottom. a, the embedding model: Qwen3-0.6B scores MAP@R 0.974 on POJ-104 against UniXcoder's 0.326, and finds 29 of 30 hits on hono against 28. b, the embedding instruction: at the cut that keeps every hit, it leaves 24%, 31% and 46% fewer pairs on three sets, with no hit lost. c, hash proof: runs at 30 nodes add 0.242, 0.063 and 0.089 pairs per patch on three repositories, and reach 12 of the 14 worth copies the statement floor drops.](./figures/fig-9-pipeline-choices.svg)

*Figure 9. The choices behind the pipeline: the embedding model (E4), the embedding
instruction (EI) and hash proof (S1), from Table 2's rows.*

The search cut was set by what it loses. Every saved pair lies at or above 0.70, so a cut at
0.70 loses none of them by construction; the measurement shows that any higher cut loses real
copies at once (Figure 10): a planted re-write at 0.7004, a real copy at 0.7085, and
re-written rules and a second planted re-write from 0.719 to 0.748 [[S14]](#s14). Copies below
0.70 do exist, a planted re-write at 0.659 and a copied block whose functions score 0.611, and
only a proof can find them (Figure 11). The price of the cut is reading: of the 1,124 pairs,
917, about four in five, carry no label from a person or a session and are counted as not
copies, a sample of 10 of them contained no copy, and at 0.70 the agent reads all of them
(Section 9).

![Two bar charts over the search cuts 0.70 to 0.80, on 1,124 distinct pairs. Top, the pairs each cut drops, from none at 0.70 and 103 (9%) at 0.71 to 787 (70%) at 0.80. Bottom, the real copies each cut loses, planted ones shown apart: none at 0.70, 2 at 0.71, 7 at 0.75 and 17 at 0.80. The chosen cut, 0.70, is marked; past 0.75 the losses are a floor.](./figures/fig-10-search-cut.svg)

*Figure 10. What each search cut drops and loses (V6C). Every saved pair is at or over 0.70,
so 0.70 loses none by construction; each higher cut loses real copies at once.*

![A dot plot of twelve labelled copies by cosine, from 0.60 to 0.80, with the cut at 0.70. Two lie under the cut: a copied block at 0.611 and a planted re-write at 0.659. Ten lie over it, from a planted re-write at 0.7004 and a real copy at 0.7085 up to hono's createResult pairs at 0.783. Filled dots are real copies, open dots planted ones.](./figures/fig-11-copies-by-cosine.svg)

*Figure 11. Labelled copies by their cosine (V6C). A cut at 0.75 would lose every copy from
0.7004 to 0.7478; under 0.70 only a proof finds a copy.*

One pattern recurs across every repository on which toki was tried: the copies that mattered
had drifted. Each of the four public repositories contained a fix that had reached one copy
late or not at all, and toki paired each such copy with its twin: a parser in redis-py, ports
in TanStack Query, a git helper in toki and an AWS Lambda adapter in hono, whose V2 event
processor received a header fix 395 days after the V1 and ALB processors [[S17]](#s17). In the
private repository of Section 7, each of the three fixes to which the sweep led was a copy
whose other side had received a change it needed [[S21]](#s21). Drift is what distinguishes a
copy worth fixing from a copy worth keeping, and no finding states it. On toki's own code the
agent once kept a pair of git helpers as boilerplate although the pair had already drifted; a
question from the user reversed the decision, and the instructions now require a reading of
history before every decision [[S23]](#s23).

On the diff check, the agent matched more of the maintainers' consolidations with toki's
findings than without them. In the rerun, sessions with toki matched 4 of 8 consolidations
against 2 of 8 without: both sessions with toki extracted a line tokenizer, as the maintainers
later did, and no session without toki brought the two together. In the six-case trial the
agent matched the maintainers in 6 of 6 cases; toki showed 89 findings over six sessions, 1 to
38 per session, and the agent kept 83 [[S20]](#s20). The cost lies in the agent's reading:
sessions with toki cost 61% more and took 2.5 times as long. One case was lost: a sync and
async pair that the repository deliberately keeps mirrored was shared by one session, so that
the mirrors were kept in 2 of 4 runs with toki against 4 of 4 without [[S19]](#s19)
(Figure 12; Section 9).

![Squares, one per case and run, filled where the agent's decision matched what the maintainers later did. Trial: with toki, 6 of 6. Rerun: consolidations matched 4 of 8 with toki and 2 of 8 without; mirrors kept 2 of 4 with toki and 4 of 4 without. X4: consolidations matched 2 of 4 in each arm, and mirrors kept 2 of 2 in each.](./figures/fig-12-agent-decisions.svg)

*Figure 12. The agent's decisions against the maintainers' (Trial, Rerun, X4). Each square is
one case in one run; accent squares are sessions with toki's findings or the sweep's report.*

On the sweep, the listing is sound. Every one of the 17 copy groups in the sample of 100 was
right, 62 of the 100 groups were right and 10 partly right, and six of the eight recall
targets were listed in both runs [[S18]](#s18) (Figure 13). Of the 28 wrong groups, 5 pair a
nested function with the function that encloses it and 7 a caller with its callee; the
remainder are siblings, opposite operations (encode and decode, save and load) or shared
skeletons [[S18]](#s18). The weakness lies in the order of the report (Section 9). Of the
redis-py copies that the sweep listed and that were later consolidated or fixed, the RESP2
parser first appeared at rank 251 and the subscription code at rank 302, in a group pairing
the sync and async functions that contain the blocks, behind groups that mostly pair the
library's sync and async stacks; no session given the report named the copies at rank 302
[[S18]](#s18). In the usefulness test (X4), the arms with and without the report matched the
same 2 of 4 consolidations.

![Two panels. a, precision: 100 sampled groups in five strata, each bar split into right, partly right and wrong. Every copy group is right, 7 of 7 on hono and 10 of 10 on redis-py; near-copy groups are right 15 of 34 on hono, 22 of 31 on redis-py and 8 of 18 on toki. b, recall: for eight commits, the rank of the first group holding the target among all the groups listed. Six are listed, from rank 12 of 56 to rank 459 of 758; E2 is missed by the statement floor and E3 by the cut and top-k.](./figures/fig-13-sweep-precision-recall.svg)

*Figure 13. The sweep's precision (X3) and recall (X2). Every copy group was right, and six of
the eight targets were listed; in redis-py's long reports, three of the four listed came past
rank 250.*

The labels were written by different readers. The labels of the hash-proof row were written
blind by one labeller and audited in part by the maintainer [[S15]](#s15). In the measurement
of the cut, a pair is a real copy by the user's answer where one exists, otherwise by an
earlier reading by hand, and otherwise by the agent's decision to reuse or extract
[[S14]](#s14). The trials scored the agent against what the maintainers later did, as read from
the repositories' history [[S19]](#s19), [[S20]](#s20). The `existing` pointers were read by
hand against the code, and the answers in the last row are the user's [[S23]](#s23). The
sweep's 100 groups were judged by a panel of Claude Opus agents: two judges, each blind to the
other and to the ground truth, agreed on the answer for 92 of the 100, and a third settled the
18 groups on which they differed, either on the answer or on whether the group was worth
acting on. The rules under which a panel counts as an audit were written after this panel
ran, and it counts by the user's exception [[S25]](#s25).

The evidence has limits, which Section 9 discusses in full:

- **Few repositories.** The settings were chosen on hono, three further TypeScript
  repositories, toki's own code, and saved runs of hono, redis-py, TanStack Query and toki.
  The agent and the sweep were tried on hono, redis-py and toki, and used in one session on
  one private repository.
- **One step or one run per question.** Each setting was chosen by one step, and the trials
  ran each case once or twice, so each difference between arms is a lead rather than
  evidence.
- **The agent's decisions are not yet measured.** N1's targets apply to the agent's `reuse`
  and `extract` decisions on an audited sample of 100 or more, and no such sample has yet
  been audited; neither the user's answers to the rerun's 89 findings nor the 11 answers of
  Section 7 provide one [[S19]](#s19).
- **The panel has not been checked against a person** [[S23]](#s23).
- **Scores move between builds,** by up to about 0.007 in cosine [[S23]](#s23).
- **Not all on the current build.** The four public trials that found the drifted twins ran
  an earlier build; the current sweep, re-run on two of the twins, listed both [[S17]](#s17),
  [[S18]](#s18). The six-case trial ran the instruction text before the shared-part rule
  [[S20]](#s20).
- **The model may know the answer:** in two cases it named the maintainers' later helper
  word for word [[S18]](#s18).
- **The sweep's cut was set before the instruction:** one target sat at 0.851, 0.001 above the
  cut, and one was missed below it at 0.771 [[S18]](#s18).
- **No agent acts alone,** so the loop that the spec describes for that phase has not been
  measured.

## 7. In use: a private repository

toki was used, in report-only mode, in one ordinary coding session on a private TypeScript
repository belonging to one person [[S21]](#s21). This was a use rather than an experiment: no
rule was written in advance, there was a single session, and nothing was run without toki for
comparison. The paper reports only counts and descriptions; the repository's code, names and
findings remain outside it [[S10]](#s10).

**The sweep.** At the user's request the main branch was swept, and the configuration was then
extended to cover all the source: five source roots, which placed 698 of 711 functions in
scope. The sweep listed 93 groups, 19 copy groups and 74 near-copy groups (Figure 14). The
session read the groups it judged plausible, examined the history of some, and proposed four
fixes, all of which the user accepted. Three came from the sweep, and each was a copy that had
drifted, one side having received a change that the other needed:

- a request timeout written out in six methods of one client class and missing from a
  seventh, so that a hung save left a control disabled (groups at ranks 2, 3 and 5);
- an evaluation tool's own copy of a model client, lacking the later handling of network
  failures, so that a dropped connection counted as a failed task (ranks 9 and 36);
- two job error handlers, one of which did not report that content was blocked, so that the
  user saw a generic failure (rank 52).

The first of the three also appeared in an earlier sweep report that the session read
alongside this one, so it is not attributable to this sweep alone. The fourth fix, a timer
bug, was noticed by the session while reading code near a group. The third drift appeared only
at rank 52, and the session judged many groups by their names alone, so further drift may
remain among the rest (Section 9).

**The check.** The session ran `toki check` on each of the four fix branches before
committing. With the index built, each run took 5 to 11 seconds, and none failed. The runs
showed 6 to 12 findings each, 35 in all, two of them proven copies, and the agent decided all
35 `keep`, with evidence: most were a caller and its callee, the two ends of one request, or a
component and its parent. Three of the four branches removed duplication rather than adding
code, so the session says little about whether the check catches a copy in new code. Contrary
to its instructions, the agent neither listed the findings in its report nor asked the user
about each; the report stated only that the checks had found no copies worth merging
(Section 9).

**The answers.** Two days later the user asked to see 11 of the 35 findings: the two proven
copies and the nine findings with an `existing` pointer, chosen rather than sampled and
answered beside the agent's decision. The user agreed with `keep` on every one: three were
real copies, both proven ones among them, and eight were not. None of the nine `existing`
pointers named a helper: two named a third near-copy and seven were noise, and each named code
that another finding for the same new function already showed [[S23]](#s23). In 7 of the 35
findings, both proven copies among them, the match was itself new code, so its lines were
those of the working tree rather than of the base commit (Section 4.4).

![Two panels. a, the sweep's 93 groups in report order, with the ranks of the groups behind each of its three fixes: a request timeout at ranks 2, 3 and 5, where a hung save leaves a control disabled; an evaluation model client at ranks 9 and 36, where a dropped connection counts as a failed task; and two job error handlers at rank 52, where the user sees a generic failure. b, the check's 35 findings as squares, all decided keep: 3 real copies, both proven ones among them, 8 not copies, and 24 not answered by the user.](./figures/fig-14-in-use.svg)

*Figure 14. In use on a private repository: the ranks of the sweep's three fixes, and the
check's 35 findings with the user's 11 answers.*

**What the session shows.** The sweep found what the user acted upon, and each of its three
fixes was a drifted copy. The check cost little time, and its findings were right to keep
wherever a person read them; it found no copy worth sharing in code that was mostly removing
copies. The weak point was the report: a session that decides every finding alone and lists
none leaves the user nothing to answer (Section 9).

## 8. Related work

toki has not been benchmarked against any of the systems below. This section therefore
compares their designs, not measured results. Where vendors' documentation is cited, its
statements are treated as claims.

**Self-comparison.** The comparison of a body of code with itself is a long-established idea.
Church and Helfman's Dotplot plotted a text or program against itself, so that repeated
material appears as diagonals and squares, at the scale of millions of lines [[6]](#r6).
Baker's `dup` found exact and *parameterized* matches, that is, copies whose identifiers are
systematically renamed, over the lines and tokens of large systems [[7]](#r7). Schleimer,
Wilkerson and Aiken's winnowing hashes every k-gram and retains the minimum hash of each
sliding window as a fingerprint, which guarantees that any match above a chosen length is
found; it underlies the MOSS plagiarism service [[8]](#r8).

toki's sweep inherits the self-comparison, and hash proof inherits the hashed k-grams and the
matching of renamed copies. Hash proof's runs are k-grams of statements rather than of tokens,
its normalisation numbers identifiers as parameterized matching does, and its proof is an
equal hash. toki adopts the comparison as it stands and adds steps around it: the masking of
trivial matches, including a unit's own copies; mutual nearest neighbours in place of a single
threshold; connected groups with a centre; and copies that a repository declares deliberate.
Winnowing is stronger where toki is weakest, since it finds a copied stretch at any offset,
inside any function.

**Clone detectors.** Research clone detectors are mature and scale far beyond toki's trials.
CCFinder normalises a token stream and compares it [[9]](#r9). NiCad pretty-prints and
normalises code, then compares lines under a difference threshold in order to catch near-miss
clones [[10]](#r10). Deckard clusters vectors of syntax-tree node counts with locality-sensitive
hashing [[11]](#r11), and SourcererCC indexes the tokens of code blocks and scales to 250
million lines on a workstation [[12]](#r12). Siamese combines several code representations in
a search engine with incremental indexing [[13]](#r13), and CCAligner finds clones with large
gaps [[14]](#r14). Murakami and colleagues found gapped clones by applying Smith-Waterman
alignment to hashed statements [[15]](#r15); toki's alignment stage uses the same algorithm,
and v6 leaves it off (Section 5.1).

These tools are measured on BigCloneBench, which held about six million validated clone pairs
in its first release [[16]](#r16); toki has not been run on it. toki shares their units
(functions and blocks) and their normalisation, but its goal differs: it aims at a small
number of pairs, each handed to an agent that decides it with the repository at hand, rather
than at every clone pair. The clone detectors are stronger in scale, speed, language coverage
and measured recall.

**Detection at change time.** iClones detects clones incrementally across versions, reusing
the analysis of the previous version [[17]](#r17). Barbour, Yuan and Zou proposed just-in-time
clone detection for large systems [[18]](#r18). SourcererCC-I is an IDE plug-in that finds a
method's clones while the developer works [[19]](#r19). AntiCopyPaster monitors pasted code in
the IDE and suggests Extract Method when a classifier deems it worthwhile, reaching an F-score
of 0.82 on 13 Apache projects [[20]](#r20). A 2025 study of code review found that clones often
appear early in a review and survive it [[21]](#r21).

Like these tools, toki's diff check examines a change rather than the whole repository. Its
reader, however, is a coding agent rather than a developer at an IDE; it operates within a
review stage's time budget and fails open; and the decision whether to extract is the
agent's, made under written rules and with the repository's history. AntiCopyPaster's
classifier performs that task with a trained model, and was measured on far more data.

**Commercial tools.** SonarQube's documentation defines a duplicated block as at least 100
successive duplicated tokens over at least 10 lines for most languages, or 10 successive
statements for Java, ignoring indentation and string literals [[22]](#r22). PMD's CPD is
token-based, with a minimum token count and options to ignore identifiers, and now uses
Karp-Rabin matching [[23]](#r23). jscpd's documentation describes a Rabin-Karp rolling hash
with defaults of 50 tokens and 5 lines [[24]](#r24). These tools report exact and near-exact
copies quickly and in many languages, and toki's copy layer is the part of toki closest to
them.

Among AI review tools, Qodo's documentation lists a "Duplicated Logic Agent" that "flags
repeated code across a repository" [[25]](#r25). Greptile's documentation describes a graph of
the whole repository that is used to reference similar patterns, without an explicit claim to
flag duplication [[26]](#r26). CodeRabbit's documentation describes code-graph analysis and an
opt-in feature that simplifies a pull request's changed files; no claim that it detects
duplicates across a codebase was found [[27]](#r27). How any of these tools decides what to
report is not documented in sufficient detail to permit a comparison with toki's mechanism.

**Embeddings and LLM judges.** Pretrained code models such as CodeBERT [[28]](#r28) and
UniXcoder [[29]](#r29) embed code for search, and CodeXGLUE's POJ-104 task measures how well an
embedding retrieves programs that solve the same problem [[30]](#r30). LLMs have also been
tested directly as clone detectors. Zhang and Saber found GPT-4 ahead of GPT-3.5 on
BigCloneBench and GPTCloneBench, but both weak on semantic clones [[31]](#r31). HyClone screens
pairs with an LLM and then executes them on generated inputs [[32]](#r32). Zhu and colleagues
found that, for most models, over 90% of LLM clone judgements were unchanged across five
submissions [[33]](#r33).

Retrieve-then-judge is an established design. Venuta and colleagues benchmark first-stage
recall for large-scale code-to-code search before reranking [[34]](#r34), and VulCoCo retrieves
functions similar to known vulnerable ones by embedding and has an LLM validate each
[[35]](#r35). SSCD replaces pairwise neural comparison with a nearest-neighbour search over
BERT embeddings, and locates clones in BigCloneBench's 320 million lines in under three hours
[[36]](#r36). toki retrieves in the same way at a far smaller scale, but places no model
between retrieval and the reader. Its findings carry a proof where one exists, and the
judgement is made by the coding agent already in the session, which can read the repository's
history as a pairwise judge cannot. It lacks the execution-based checks that HyClone has.

**Novelty.** No published system was found that combines a masked self-similarity sweep of a
codebase, mutual-nearest-neighbour groups with a centre, repository-declared deliberate
copies, and findings of facts only, decided by the coding agent that wrote the code. The web
was searched for the sources above and for combinations of their terms (self-similarity,
mutual nearest neighbours, clone detection, LLM judge, coding agents, code reuse), and each
source cited here was checked against its abstract, its publisher's record or its
documentation. That search was not systematic, and the absence of a match is not proof of
novelty.

## 9. Limits

This section sets out in full the limitations that Sections 1 to 7 state briefly. They concern
the reach of the mechanisms, the volume and cost of reading, the ranking of the sweep's
report, the evidence and its sample sizes, and the agent's decisions, including the session in
use of Section 7.

**The reach of the mechanisms.**

- **Two languages.** toki parses TypeScript and Python. The addition of a language requires a
  parser adapter, a noise filter of its own and a fresh check of the cuts [[S23]](#s23).
- **No drift in a finding.** A finding states that two pieces look alike or form a proven
  copy; it does not state whether one side has changed without the other. The agent must read
  the history of each side itself, and a history cut short, by a moved file or a shallow
  clone, shows nothing either way [[S7]](#s7), [[S23]](#s23).
- **Fixed units.** As Section 4.2.5 explains, a stretch copied inside two otherwise different
  functions is diluted in the sweep unless it coincides with a sub-block. Hash proof finds
  such a stretch only in the diff check, and only when it holds four statements and 30 named
  nodes.
- **Copies too short, too far apart, or left untouched.** A function of fewer than four
  statements has no run, so a one-line rule repeated across small functions is missed, as are
  most of the one- and two-statement helpers that maintainers were observed to merge. A
  re-written copy below 0.70 cosine is missed by search. A diff check searches only the units
  that a diff touches, so a copied block inside a changed function is not searched when the
  change lies outside it: in one hono case the two blocks scored 0.984 and their whole
  functions 0.611 [[S14]](#s14), [[S23]](#s23).
- **Nested functions in the sweep.** A function and a function nested within it can form a
  group [[S23]](#s23).
- **Match lines.** A match that is itself new code carries the working tree's lines, and the
  text output does not indicate this, so an agent that reads the base commit's history at
  those lines reads the wrong code [[S23]](#s23).
- **A kept pair recurs.** Nothing writes the suppression list, so a pair that the agent and
  the user decided to keep is shown again on every check that touches it [[S23]](#s23).

**The volume and cost of reading.**

- **Much to read.** Every pair above the cut is shown, and on the saved runs about four in
  five were not copies. A session reads 1 to 38 findings, and a sweep of a large repository
  lists hundreds of groups [[S14]](#s14), [[S18]](#s18), [[S20]](#s20). Of the 1,124 distinct
  pairs on which the cut was measured, 917 carry no label from a person or a session and are
  counted as not copies; a sample of 10 of them contained no copy, and at 0.70 the agent reads
  all of them [[S14]](#s14).
- **The cost of the agent's reading.** In the rerun, sessions with toki cost 61% more and took
  2.5 times as long as sessions without it [[S19]](#s19). The cost lies in the agent's reading
  of the findings rather than in the check itself, which took 5 to 11 seconds per run once the
  index was built [[S21]](#s21).

**The ranking of the sweep's report.**

- **The sweep's order buries what matters.** Groups are ranked by size and cosine, not by
  drift, so the copies that had drifted, which are those worth fixing, can lie hundreds of
  positions down [[S18]](#s18), [[S21]](#s21). On redis-py the RESP2 parser first appeared at
  rank 251 and the subscription code at rank 302, behind groups that mostly pair the library's
  sync and async stacks, and no session given the report named the copies at rank 302
  [[S18]](#s18). In the session of Section 7 the third drifted copy appeared only at rank 52
  [[S21]](#s21).
- **Groups judged by name.** In the same session the agent judged many groups by their names
  alone, so further drift may remain among the groups it did not read [[S21]](#s21).
- **No measured gain from the report.** In the usefulness test (X4), the arms with and without
  the sweep's report matched the same 2 of 4 consolidations and both kept the mirrors
  [[S18]](#s18). The test could have shown a difference of one case at most.

**The evidence and its sample sizes.**

- **Few repositories.** The model, representation and alignment were chosen on hono, hash
  proof on three further TypeScript repositories, the Python settings on toki's own code, and
  the cut on saved runs of hono, redis-py, TanStack Query and toki. The agent and the sweep
  were tried on hono, redis-py and toki, and used in one session on one private repository.
- **One step or one run per question.** Each setting was chosen by one step, usually on one
  set. The trials ran each case once or twice, so each difference between arms is a lead
  rather than evidence.
- **The panel has not been checked against a person.** The sweep's two judges run one model
  on one prompt, so their agreement on 92 of 100 groups is not a measure of accuracy, and no
  panel answer has been compared with a person's [[S23]](#s23).
- **Scores move between builds.** Two builds of one commit under one configuration moved
  cosines by up to about 0.007, so a pair that close to a cut can fall on either side of it
  [[S23]](#s23).
- **Not all on the current build.** The four public trials that found the drifted twins ran an
  earlier build; of those twins, the current sweep was re-run on two, redis-py's parser and
  toki's git helper, and listed both [[S17]](#s17), [[S18]](#s18). The six-case trial ran the
  instruction text that preceded the shared-part rule; the rerun used the current text
  [[S19]](#s19), [[S20]](#s20).
- **The model may know the answer.** The trials scored the agent against public commits that
  its model may have seen; in two cases it named the maintainers' later helper word for word
  [[S18]](#s18).
- **The sweep's cut was set before the instruction.** One target lay at 0.851, 0.001 above the
  cut, and one was missed below it at 0.771 [[S18]](#s18).

**The agent's decisions and the session in use.**

- **The agent's decisions are not yet measured.** N1's targets apply to the agent's `reuse`
  and `extract` decisions on an audited sample of 100 or more, and no such sample has yet been
  audited. The user's answers in the rerun called all 89 findings right and accepted every
  proposal, so they do not distinguish one finding from another [[S19]](#s19). The 11 answers
  of Section 7 were given beside the agent's decision, so they are not blind, and 11 answers
  do not constitute a sample.
- **A deliberate mirror shared.** In the rerun, one session with toki shared a sync and async
  pair that the repository deliberately keeps mirrored, and another offered to share it, so
  that the mirrors were kept in 2 of 4 runs with toki against 4 of 4 without [[S19]](#s19).
  Across the rerun, toki therefore gained one case, the line tokenizer, and lost one.
- **No agent acts alone.** No rule allows an agent to act on a finding by itself, so the loop
  that the specification describes for that phase has not been measured.
- **An agent that skips the instructions.** In the session of Section 7 the agent decided
  every finding but, contrary to its instructions, listed none for the user and asked about
  none; its report stated only that the checks had found no copies worth merging. It also read
  no history after its checks began [[S21]](#s21). The user had asked not to be asked to
  validate anything overnight, which explains why the agent did not stop, but not why it
  omitted the list.
- **The scope of the session in use.** The session of Section 7 was a single use on one
  private repository rather than an experiment: no rule was written in advance, and nothing
  was run without toki for comparison. Three of its four fix branches removed duplication
  rather than adding code, so the check found no copy worth sharing and the session says
  little about whether the check catches a copy in new code. The first of the sweep's three
  fixes had also appeared in an earlier sweep report, so it is not attributable to this sweep
  alone [[S21]](#s21).

## 10. Further work

**Give the drift as a fact.** The fact that most often decided whether a copy was worth fixing
is the one that toki does not state: that a change reached one side and not the other. A
`drift:` line on a finding, read from each side's history through the repository port with no
model call, would give the agent that fact as `proof:` gives a hash, and would state when a
history is cut short rather than report no drift. The same fact would order the sweep,
placing first the groups whose sides have drifted, where at present they come late
[[S18]](#s18), [[S21]](#s21). A third use concerns a change that does not reach its twin: a
finding whose new side changed lines that its match lacks could name those lines. On TanStack
Query and hono such changes reached the twin 89, 147 and 395 days later [[S23]](#s23). Each
use changes what a finding or a report states, so each requires a decision of its own and a
prior measurement, on the drifted twins of the four public trials, counting the histories
that are cut short.

**Measure the agent's decisions.** N1's targets apply to them, and an agent panel may now
audit a sample of 100 [[S25]](#s25). Before a panel's figure is counted, the panel should be
checked against a person on about 20 groups, including those on which its judges disagreed.
The decisions should also be scored on a frozen set, drawn from repositories on which no
instruction text was written and labelled before any session reads it. That would provide the
first figure for how often the agent is right to reuse or extract, and how often it shares
what a repository deliberately keeps mirrored.

**Reduce the reading without losing copies.** Every cut above 0.70 loses real copies
[[S14]](#s14), so a filter must be of another kind: a higher statement floor for sub-block
pairs that no proof supports, since in the trials the real findings came from function pairs
and proofs while short guards accounted for much of the remainder; the folding of findings
against one mirrored tree into a single entry; or a second score beside the cosine. Each
changes what is shown and requires its own measurement on the agent's answers [[S23]](#s23).

**Close the gaps that a reader meets.** These are: the recording of an answer on a sweep
group, which `toki answer` cannot yet do; the writing of the suppression list from a `keep`
that the user confirmed, so that a kept pair no longer recurs; the marking of a match whose
lines are the working tree's; and a decision on whether to keep `existing`, which has not yet
found a helper of which the agent was not already aware [[S23]](#s23).

**Reach more copies.** Pairing copied statement runs in the sweep, as hash proof does in the
diff check, would reach the stretches that Section 4.2.5 describes the sweep as diluting, but
it would add noise: of the 162 hash-equal duplications measured for hash proof, 67 were
labelled not worth acting on [[S6]](#s6). Searching the untouched blocks of a touched function
would reach cases such as hono's 0.984 pair, at the cost of many new pairs. Both await
evidence that readers miss these copies [[S23]](#s23).

## 11. Conclusions

toki finds copies by two inexpensive means, an embedding cosine and a hash proof, and leaves
the decision to the coding agent that wrote the code, which can read the repository and its
history, and to the user, whose approval precedes any change. Its findings are facts, its
sweep is report-only, and with its local embedder no code leaves the machine.

The evidence supports the following conclusions:

- **toki finds the copies that matter.** In every repository on which it was tried, it paired
  a drifted copy with its twin, and the three fixes to which a sweep led in real use all
  concerned drifted copies. Any cut above its 0.70 would lose real copies, and the sweep
  listed 4 of 6 copies that maintainers later consolidated or fixed, with every sampled copy
  group right.
- **The check is fast.** Once the index is built, a check takes seconds.
- **The agent's decisions with toki match the maintainers' more often.** Under the current
  instructions, sessions with toki matched the maintainers' consolidations in 4 of 8 runs
  against 2 of 8 without, and the user agreed with every decision that they answered.
- **The sweep's list is sound.** Copy groups were right, and near-copy groups about half
  right.

These results are subject to the limits set out in Section 9. Most cosine findings are not
copies, and reading them made sessions with toki costlier and slower; sessions with toki kept
the repository's deliberate mirrors less often than sessions without; and the sweep's ranking
placed the drifted copies late. Six cases chosen by toki's developers and eleven answers given
beside the decision do not constitute an audited sample, and part of the evidence comes from
earlier builds. The evidence does not yet establish that an agent writes less duplicated code
with toki than without it, or that toki's precision meets the specification's targets.

The common thread is drift. It is what made a copy worth fixing in every case observed, it is
what the agent most needs in order to decide well, and it is the one fact that a finding does
not state. Stating it, in the check's findings and in the sweep's order, is the next step.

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
- <a id="s4"></a>[S4] The v6 configuration: [src/toki/configs/v6.toml](../../../../src/toki/configs/v6.toml)
- <a id="s5"></a>[S5] ADR-0027, findings are facts and the caller decides; the sweep: [0027-findings-are-facts-and-the-caller-decides.md](../../../decisions/0027-findings-are-facts-and-the-caller-decides.md)
- <a id="s6"></a>[S6] ADR-0017, hash proof: [0017-prove-copies-by-normalised-hash.md](../../../decisions/0017-prove-copies-by-normalised-hash.md)
- <a id="s7"></a>[S7] ADR-0026 and ADR-0028, families and shared parts, and the instruction text: [0026-the-caller-finds-families-in-the-findings.md](../../../decisions/0026-the-caller-finds-families-in-the-findings.md), [0028-the-caller-may-propose-a-shared-part-of-a-pair.md](../../../decisions/0028-the-caller-may-propose-a-shared-part-of-a-pair.md), [src/toki/instructions.md](../../../../src/toki/instructions.md)
- <a id="s8"></a>[S8] ADR-0005, the hosted embedder for public code: [0005-voyage-embedder-for-public-targets.md](../../../decisions/0005-voyage-embedder-for-public-targets.md)
- <a id="s9"></a>[S9] ADR-0021 and ADR-0022, the check in a repository and index builds on demand: [0021-command-line-for-everyday-use.md](../../../decisions/0021-command-line-for-everyday-use.md), [0022-index-builds-on-demand-under-a-lock.md](../../../decisions/0022-index-builds-on-demand-under-a-lock.md)
- <a id="s10"></a>[S10] ADR-0014, no private data in this repository: [0014-experiments-send-cleared-target-code-to-an-llm.md](../../../decisions/0014-experiments-send-cleared-target-code-to-an-llm.md)
- <a id="s11"></a>[S11] E4, the embedding model: [2026-11-22-e4-embedding-model.md](../../../../experiments/logs/2026-11-22-e4-embedding-model.md)
- <a id="s12"></a>[S12] E1, the representation: [2026-11-22-e1-representation.md](../../../../experiments/logs/2026-11-22-e1-representation.md)
- <a id="s13"></a>[S13] E2, the value of alignment: [2026-11-23-e2-alignment-value.md](../../../../experiments/logs/2026-11-23-e2-alignment-value.md)
- <a id="s14"></a>[S14] V6C, the search cut on saved runs: [2026-12-14-phase1-v6-cut.md](../../../../experiments/logs/2026-12-14-phase1-v6-cut.md)
- <a id="s15"></a>[S15] S1, hash proof's yield and cost: [2026-12-03-fragment-hash-proof-yield.md](../../../../experiments/logs/2026-12-03-fragment-hash-proof-yield.md); its labels: [2026-12-02-fragment-real-set.md](../../../../experiments/logs/2026-12-02-fragment-real-set.md)
- <a id="s16"></a>[S16] EI, the embedding instruction: [2026-12-07-e4-embedding-instruction.md](../../../../experiments/logs/2026-12-07-e4-embedding-instruction.md)
- <a id="s17"></a>[S17] The four trials compared (hono, redis-py, TanStack Query, toki): [the comparison](../2026-12-09-four-trial-comparison/README.md)
- <a id="s18"></a>[S18] The sweep's volume, recall, precision and usefulness (X1 to X4): [2026-12-15-phase1-sweep-usefulness.md](../../../../experiments/logs/2026-12-15-phase1-sweep-usefulness.md)
- <a id="s19"></a>[S19] The caller rerun, with toki and without: [2026-12-14-phase1-caller-rerun.md](../../../../experiments/logs/2026-12-14-phase1-caller-rerun.md)
- <a id="s20"></a>[S20] The six-case trial of the agent's decisions: [2026-12-14-phase1-facts-caller-trial.md](../../../../experiments/logs/2026-12-14-phase1-facts-caller-trial.md)
- <a id="s21"></a>[S21] The session on a private repository: [2026-12-16-first-use-without-the-judge.md](../2026-12-16-first-use-without-the-judge.md)
- <a id="s22"></a>[S22] The architecture reference: [architecture.md](../../../reference/architecture.md)
- <a id="s23"></a>[S23] The backlog: [backlog.md](../../../backlog.md)
- <a id="s24"></a>[S24] The design principles: [principles.md](../../../principles.md)
- <a id="s25"></a>[S25] ADR-0029, an agent panel may audit precision: [0029-an-agent-panel-may-audit-precision.md](../../../decisions/0029-an-agent-panel-may-audit-precision.md)
- <a id="s26"></a>[S26] Py, the floors and globs on Python: [2026-12-07-phase1-python-thresholds.md](../../../../experiments/logs/2026-12-07-phase1-python-thresholds.md)
- <a id="s27"></a>[S27] The sweep's first audit, on hono: [2026-11-30-sweep-step1-hono-rerun.md](../../../../experiments/logs/2026-11-30-sweep-step1-hono-rerun.md), [2026-11-30-sweep-step1-audit.md](../../../../experiments/logs/2026-11-30-sweep-step1-audit.md)

[^name]: Sources dated before 2026-12-05 call the tool yotadiff, and their titles are cited as
    written. yotadiff and toki are the same tool, renamed on that date.
