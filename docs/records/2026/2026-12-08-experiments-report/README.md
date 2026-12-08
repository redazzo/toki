---
kind: record
date: 2026-12-08
status: current
---

# toki's experiments, 2026-11-21 to 2026-12-08: what was tried, what worked, and what it changed

**Date:** 2026-12-08 · **Status:** this report covers the 37 logged experiments that led to
toki's configurations v1 to v4. Like every record, it is never revised. The experiment logs are
the true record of what was measured. This report only summarises them, so if it ever disagrees
with a log entry, the log entry is right. For how toki works today, see the
[architecture](../../../reference/architecture.md) and
[diff-check pipeline](../../../reference/diff-check-pipeline.md) references. The
[white paper](../2026-12-05-toki-white-paper/README.md) describes the system as it was at v2.
The HTML and PDF in this folder are built from this file ([how](./BUILD.md)). Nobody edits them
by hand.

## Abstract

toki looks for code that copies, or re-writes, code that is already in a repository. It works in
two steps. First it finds pairs of code that might be copies, by comparing *embeddings*: a list of
numbers for each function that captures what the function means. Then an AI model, the *judge*,
reads each pair and decides which ones are worth acting on. Over eighteen days, 37 experiments
decided how each step should work. Before each experiment ran, it wrote down its question and the
rule for passing. Afterwards it recorded the result and the decision, whether the result was good
or bad.

The work falls into six threads:

1. choosing how to search (which embedding model, what text to embed, whether to re-align
   matches, and where to set the cut-off score);
2. choosing the judge (which model, and what prompt);
3. finding short copied fragments;
4. the *sweep*, which lists all the copies in a whole repository;
5. support for Python;
6. telling the embedding model what it is searching for.

Most of the gains came from cutting the number of pairs the judge has to read without losing real
copies. That number decides how long a check takes and how much it costs. One idea,
*statement windows* for finding fragments, worked in the lab but failed on real code, and was
removed. Another, a *container layer* in the sweep, was dropped after its first trial delivered
nothing worth acting on, and was never built. The idea that replaced statement windows, *hash
proof*, is the clearest single success. It finds short copies that were copied word for word by matching them
exactly. When the judge was told about the exact match, the share of these copies it acted on
nearly doubled.

All the evidence has the same limits. The test sets are small. Most of the work used one
TypeScript repository (hono). Settings were chosen on the same data they were tested on. The judge
can give a different answer if asked again. And there is no data yet from real use.

## 1. What toki does, in brief

When a coding agent finishes a change, toki takes the lines that changed and finds the functions
and smaller code blocks they belong to. It turns each one into an embedding and searches an index
of the whole repository for the closest matches. Every pair whose similarity score is above a
cut-off (the *cut*) goes to the judge. The judge gives each pair one verdict from a fixed list,
such as *reuse the existing code*, *extract a shared helper*, *intentional* or *not similar*. The
findings go back to the agent. toki also has a second mode, the *sweep*, which compares every unit
in a repository with every other unit, to list the copies that are already there. The
[white paper](../2026-12-05-toki-white-paper/README.md) explains both modes in full.

Two numbers matter most in the rest of this report:

- **Hits.** How many of the known copies in a test set toki finds. A setting that loses a hit is
  usually rejected. The project puts precision first (it would rather report fewer findings that
  are right), but it does not want to drop real copies without anyone noticing.
- **Judge load.** How many pairs the judge has to read. The judge is by far the slowest and most
  expensive step. So a setting that keeps every hit and cuts the number of pairs is a pure gain.

## 2. Terms used in this report

These terms come up throughout the report and are not explained where they appear. Terms that
the text explains where they first appear are not repeated here.

#### Code and search

- **Unit.** One piece of code that toki handles as a whole: a function, or a smaller block inside
  one, such as a loop or an `if` block.
- **Statement.** One instruction in the code, such as an assignment or a `return`. A **run of
  statements** is several statements in a row.
- **Index.** The stored embeddings of every unit in a repository. toki searches it for matches.
- **Similarity score.** A number that says how alike two embeddings are. The higher it is, the
  more alike the two pieces of code are; 1.0 is the most alike.
- **Cut.** The lowest similarity score a pair needs to be sent to the judge. Pairs that score
  below the cut are dropped. A higher cut sends fewer pairs to the judge, but it can drop real
  copies whose score is just under it.
- **Size limit.** The smallest function toki indexes: five statements. toki does not index
  shorter functions, so its search never finds copies of them.
- **Configuration.** One numbered set of all toki's settings, from v0 (the prototype) to v4.

#### Copies

- **Word-for-word copy.** Code that is the same token for token, apart from comments and layout.
- **Hash.** A short code worked out from a piece of text. Two texts get the same hash only when
  they are the same.
- **Hash proof.** When a run of four statements in new code has the same hash, after
  normalisation, as a run somewhere else, toki treats the pair as a **proven copy**, whatever its
  similarity score, and tells the judge so. Section 4.5 describes how it was found.
- **Group.** A set of units that the sweep reports together. A **copy group** holds exact copies
  of one another, a **near-copy group** units that are nearly the same.

#### The judge

- **Prompt.** The instructions the judge is given. Each version has a name, `p1` to `p5`.
- **Verdict.** The judge's answer for one pair, from a fixed list. *Reuse the existing code* and
  *extract a shared helper* are **actionable**: they ask for a change. *Intentional* (the code is
  alike on purpose) and *not similar* **set the pair aside**: they ask for no change.
- **Judge call.** One request to the judge about one pair.
- **Cache.** Saved results, such as verdicts already given, that toki reuses instead of working
  them out again.

#### Experiments and results

- **Baseline.** The current setting that a new option is compared against.
- **Held-out set.** Test cases kept apart, which were not used to choose any setting, so that a
  test on them is fair.
- **Case.** One test item: a piece of new code, and the known original code that it copies.
- **Flag.** A pair the judge gives an actionable verdict. In experiments that test only the
  search, with no judge, every pair that passes the cut counts as a flag.
- **Right flag.** A flag whose match is the known original for its case.
- **Hit.** A case where toki makes at least one right flag, that is, it finds the known copy.
- **Precision.** The share of flags that are right.
- **Worth acting on.** A label a person gives a copy when it should be shared or reused, rather
  than left as it is. It is the person's judgement, not the judge's.

## 3. How the experiments were run

**One rule for every experiment.** Each entry in [`experiments/logs/`](../../../../experiments/logs/README.md)
records:

- the question;
- the *arms*, meaning the options being compared;
- a snapshot of the data;
- the full configuration;
- the measurements for each arm;
- the decision and the reason for it.

The question and the pass rule are written down before anything runs. For the later experiments,
they were committed to `main` before the run started, so nobody could bend the rule to fit the
result. An entry is never edited afterwards. If a result was misread, a later entry says so.

**Test sets.** None of the sets below come from real agent sessions. Each one was built for a
purpose.

| Set | What it holds | Used for |
|---|---|---|
| POJ-104 | C and C++ programs that solve the same problems (a public benchmark) | comparing embedding models |
| `reimpl-v1`, `reimpl-v2` | about 117 hono functions, each re-written by an AI model from a description, without seeing the original; v2's descriptions say *what* the function does, not *how*, so v2 is harder | the main measurements of the diff check |
| `partial-v1` | 100 loop or `if` blocks from hono, placed inside other functions | copies of part of a function |
| `fragments-v1`, `fragments-v2` | 205 runs of copied statements placed into code, then edited versions of 60 of them | short copied fragments |
| `fragments-real-v1` | 185 cases (162 copied fragments and 23 edited copies), built from 249 real copied fragments collected from typeorm, mikro-orm and ionic-framework; each case labelled by hand as *worth acting on* or not | fragments in real code |
| `partial-toki-v1` | 100 blocks of toki's own Python code, placed the same way as in `partial-v1` | Python |

**Labels.** Some experiments need a person to judge whether a copy is worth acting on. One
labeller wrote these labels *blind*, that is, before seeing any score, and the maintainer checked
some of them. For the sweep, Claude labelled blind first. The maintainer then reviewed each label,
with Claude's reasoning in view.

**Private code.** Three experiments also ran on a private repository: sweep step 1, the test of
prompt `p3`, and a side reading in the embedding-instruction experiment, outside its rule. Under
[ADR-0014](../../../decisions/0014-experiments-send-cleared-target-code-to-an-llm.md), nothing from
that repository is stored here. Its log entries hold only counts and hashes, and so does this
report.

## 4. Results

### 4.1 Starting point: the prototype (v0)

The first baseline ran the prototype, v0, on 30 cases from each of the two re-implementation sets
[[S1]](#s1). It found most of the copies (29 of 30 on one set, 28 of 30 on the other), and 79% to
81% of what it flagged was right. The true precision may be higher than that. The sets name only
the original function as the right answer, and the one wrong flag that was read by hand turned out
to be a real copy of a nearby function.

The problem was cost. There was no similarity cut, so each check sent the judge an average of 37
pairs on one set and 33 on the other. A typical (median) check took 127 seconds on one set and 89
on the other, and the judge took nearly all of that time. The spec's time budget was 120 seconds.
So the next experiments had two jobs: choose the search well, and then cut the number of pairs it
passes on.

### 4.2 Choosing the search

**Which embedding model (E4).** Three models were compared on the re-implementation sets and on
POJ-104 [[S2]](#s2). They all found the same copies. But Qwen3-Embedding-0.6B was the only model
whose flags were at least 80% right on both sets (86% and 82%, against UniXcoder's 81% and 79%).
The difference was two flags on each set. That is small enough to be the judge's own randomness,
so the choice rests on the rule written beforehand, not on a proven gain. Two other facts pointed
the same way: Qwen3 did better on POJ-104, and it can read longer input, so fewer long functions
have to be split up.

**What to embed (E1).** One option was to *normalise* the code first: replace every name with a
placeholder, so that copies with renamed variables look the same [[S3]](#s3). This made results
worse. On the 84 cases of the harder set whose re-write has a new name, the right match came
first in 92% of cases when the original code was embedded, but in only 69% when the code was
normalised. When someone re-writes code
independently, what stays the same is mostly the words: domain terms and framework calls.
Normalising throws those words away. A second option, *whitening* the vectors (a statistical
adjustment to the numbers), did not gain enough to be worth the extra step. So v1 embeds the
original code, unchanged.

![](figures/fig-1.svg)

*Figure 1. What to embed. The share of cases where the right match came first, by what was
embedded, on the 84 cases of `reimpl-v2` whose re-write has a new name. Normalising the code
loses most of the signal [[S3]](#s3).*

**Re-aligning matches (E3, E2).** toki has an optional stage that lines up two matched functions
token by token, the way biologists line up DNA sequences. The aim is to score the pair more
precisely and to find exactly which lines match. E3 tuned this stage [[S4]](#s4). E2 then asked
whether it helps at all [[S5]](#s5). It did not. It gained no more than one flag in about 30, it
found fewer copies on every set, and its line ranges were worse than the ones the judge gives.
Alignment has been off in every configuration since then.

**Where to cut, and which judge model.** With the model chosen, one experiment set the similarity
cut [[S6]](#s6). 0.65 was the highest round number that kept all 78 hits in the sample. A cut of
0.70 would have lost one case, `r046`, whose right match scored 0.668. With the 0.65 cut, the judge
read only 30% to 54% of the pairs it used to read. The same experiment found that Opus, as a
judge, differed from Sonnet by no more than a second Sonnet call differed from the first. So
Sonnet stayed as the judge. The experiment also measured how much the judge's answers vary: asking
again turned 5 of 11 missed cases into hits. That one case, `r046`, and that variation come up
again and again in this report.

These four results make up **v1**, the configuration for phase 1.

### 4.3 Two checks that the setup is stable

If the index is built twice from the same commit on the GPU, the vectors are not exactly the same:
scores drift by up to 0.0067 [[S7]](#s7). A check of the judged findings showed that a cached
index and a freshly built one give the same findings on all 90 cases [[S8]](#s8). The practical
lesson: if a result depends on a pair that scores within about 0.007 of a cut, it is only safe by
that small margin. That is why later cuts leave a small margin above the lowest-scoring hit.

### 4.4 Choosing the judge's prompt

The judge's first prompt, `p1`, often called a block that was copied exactly *intentional*, which
means the judge sets the copy aside. Two attempts to fix this by rewording the prompt failed by
their own rules:

- **`p2`** made more of the right pairs actionable, but also more of the wrong ones [[S9]](#s9).
- **`p3`** could not show a gain, because on its separate test set, drawn from hono and the
  private repository, `p1` already scored the maximum, 18 of 18 [[S10]](#s10).

What did work was giving the judge a fact instead of new wording: the hash proof described in the
next section. That prompt became **`p4`**.

A later prompt, **`p5`**, is `p4` with no programming language named in it, so that it suits
Python. On hono's TypeScript pairs it agreed with `p4` overall. But for one pair labelled not
worth acting on, it changed the verdict from *set aside* on all three calls to *actionable* on all
three [[S11]](#s11). Nobody knows whether one changed word or the judge's own randomness caused
that. So `p5` ships only in v3 and v4, not in the default configuration.

### 4.5 Short copied fragments

This was the longest thread: seventeen experiments over ten days.

**The gap.** v1 embeds whole functions and code blocks. If five copied statements sit inside a
larger function, the rest of the function drowns them out. On fragments that were copied word for
word and placed into code, v1 found almost none of the runs of plain statements (2 of 49) and none
of the partial blocks (0 of 26) [[S12]](#s12).

**Statement windows: good in the lab.** Four options were compared on the placed-fragment sets.
Embedding overlapping *windows* (short runs of a few statements) did best on edited copies,
finding 83% on average [[S13]](#s13), [[S14]](#s14). An exact hash of each run of statements found
just as many word-for-word copies at almost no cost. But it lost about two-thirds of them once a
single statement was added or removed. Windows were built
([ADR-0008](../../../decisions/0008-statement-windows-for-fragments.md)), and the built version
matched the experiment on all 472 cases [[S15]](#s15).

**The judge rejected the placed copies.** When the judge saw the extra pairs that windows found,
it did not call any of the placed copies a duplicate with high confidence [[S16]](#s16). Its
reasons explained why. The placed statements had been dropped into unrelated functions, and often
used variables that did not exist there. The judge was right to call them stray code. The test
set did not look like real copying. Two attempts to have an AI model generate realistic placed
fragments fell short of the 120 cases needed: they kept 80, then 94 [[S17]](#s17).

**Real copies instead.** So 249 real copied fragments were collected from three public TypeScript
repositories. From them, a set of 185 cases (162 copied fragments and 23 edited copies) was built
and labelled by hand [[S18]](#s18), [[S19]](#s19). On these, windows found 60% of the
copies and v1 found 59%: one case more, at a cost of one to one and a half extra pairs per change
[[S20]](#s20). Windows were removed ([ADR-0016](../../../decisions/0016-no-statement-windows.md)).
The same run showed where the real misses were: 34 of the 50 misses were copies of functions with
fewer than five statements, and toki never indexes functions that small.

![](figures/fig-2.svg)

*Figure 2. Statement windows in the lab and on real code. On word-for-word fragments placed into
code, windows raised what toki found from 10 to 56 of 60. On real copied fragments, they raised it
from 75 to 76 of 126 [[S13]](#s13), [[S20]](#s20). The two sets are different, so compare the bars
only within each group.*

**Lowering the size limit.** Indexing functions of four statements found 29 of those 34 missed
copies [[S21]](#s21). But of the 14 newly found copies labelled worth acting on, the judge called
12 *intentional*, because it sees a short copy as too small to be worth sharing [[S22]](#s22).
Finding more short copies was no use while the judge set them aside, so the limit stayed at five
statements.

**Hash proof: the fix that held.** If two pieces of code contain a run of four statements that is
identical after normalisation (names replaced by placeholders, as in E1), they are a copy, whatever their embeddings
say. An early test had shown this could work, with no false matches in the control sets
[[S23]](#s23). On the real fragments, hashing runs of four statements that have at least 30 syntax
nodes (the parts a parser splits code into) found 12 of the 14 worth-acting-on copies that the
size limit misses. It cost at most a quarter of a judge call per change [[S24]](#s24). Then came
the deciding test. The judge was told that the hash had proved a copy, and was not allowed to
answer *not similar* for a word-for-word copy. With that, the worth-acting-on copies it called
actionable rose from 17 of 58 to 30 of 58. Only one more copy labelled not worth acting on was made
actionable [[S25]](#s25). This became `p4`, and with hash proof turned on, it became configuration
**v2** ([ADR-0017](../../../decisions/0017-prove-copies-by-normalised-hash.md)).

Half of the proven copies that are worth acting on are still set aside as *intentional*. Telling
the judge helps, but it does not make the judge accept every proven copy.

![](figures/fig-3.svg)

*Figure 3. Telling the judge what the hash proved. The same 97 proven copies from
`fragments-real-v1`, judged by `p1`, and by `p1` told about the proof and not allowed to answer
"not similar" for a word-for-word copy. The second became `p4` [[S25]](#s25).*

### 4.6 The sweep

The sweep compares a whole repository with itself. Its first design had three layers:

- exact copies;
- near-copies;
- *containers*: larger units whose blocks are copied elsewhere.

Step 1 ran this design on hono and on the private repository [[S26]](#s26), [[S27]](#s27). It
stayed within its budget of judge calls, but it failed its pass rule. The container layer
delivered 2 containers, neither worth acting on, and found 0 copied blocks through them. Taking
both repositories together, and after the maintainer's check, 57% of the copy groups and 76% of the
near-copy groups were worth acting on. The bar was 80% [[S28]](#s28).

The maintainer's check showed why. Most of the groups that failed were hono's deprecated adapters,
which were copied on purpose. Leaving those out, 20 of 20 copy groups and 22 of 24 near-copy
groups were worth acting on. So the sweep was built without containers, as a report-only list of
leads. A repository can list its deliberate copies in a file
([ADR-0015](../../../decisions/0015-report-only-sweep-for-copies-and-near-copies.md)). The first
run of the built sweep on hono used 98 of its 300 judge calls. It reported 11 of the 14 groups that
step 1 had labelled worth acting on, and there is a stated reason for each of the 3 it missed
[[S29]](#s29). Run again from its cache, it made no judge calls and gave the same groups
[[S30]](#s30).

![](figures/fig-4.svg)

*Figure 4. The sweep's precision after the maintainer's check, with hono and the private
repository taken together: once with every group, and once with hono's deliberate copies left out
[[S28]](#s28). The dashed line is step 1's bar.*

### 4.7 Python

Adding Python raised one question: do settings tuned on TypeScript still hold? On toki's own code,
the judge's flags were right 29 times out of 29, and the minimum sizes in statements worked about
as well as on TypeScript [[S31]](#s31). Two things could not be settled:

- The 0.65 cut was hardly tested, because every hit found by similarity scored 0.995 or more.
- The minimum of 30 syntax nodes behaves differently on Python, where fewer runs fall below it.

Of the 17 hits found by hash, 16 scored below the cut, and would have been lost without hash
proof. On Python, as on TypeScript, a block placed inside a larger function is found by its hash,
not by its embedding. These settings, together with Python's exclude patterns and `p5`, became
configuration **v3**.

### 4.8 Telling the embedding model its task

The last thread went back to the search. Qwen3's embeddings measure how alike code *looks*. Going
through one real check by hand found a pair that scored 0.94 but clearly did different things.
The model accepts an instruction that names its task. So an experiment compared the instruction
"Given a piece of code, retrieve code that implements the same behaviour" against the plain
embedding [[S32]](#s32). It tested only the search, and made no judge calls. A side reading on the
private repository, outside the rule, decided nothing.

By its rule, the instruction won. At the highest cut that still kept every hit, it left 24% and
31% fewer pairs on the two re-implementation sets, and 46% fewer on the Python set, without losing
any hit. Looked at more closely, the TypeScript and Python results are different:

- **On TypeScript, the gain rests on one case.** At the same cut, both versions leave about the
  same number of pairs. The instruction raises `r046`, the case that set v1's cut, from 0.668 to
  0.714, so the cut can go higher. Without that case, the saving is 10% to 13%.
- **On Python, the gain is solid**: 18% to 31% fewer pairs at every cut tried.
- On every set, a measure of how well right pairs rank above the others (AUC) rose slightly.
  One measure went the other way: on `reimpl-v2`, among its harder cases (the log's `<0.6`
  band), the first pair was the right one for 40 of 49 cases, down from 43.

![](figures/fig-5.svg)

*Figure 5. Pairs left for the judge at each cut, plain embedding against the instructed one, drawn
from the experiment's saved results [[S32]](#s32). The dots mark, for each arm, the cut that keeps
every hit (0.66 and 0.71); that is the comparison the rule made. On the TypeScript sets the two
lines almost overlap, and the saving comes from the cut moving to the right. On Python, the
instructed line is lower at every cut.*

A follow-up run through the built product gave exactly the same scores as the experiment, and set
the cut at 0.70, a margin of 0.014 above `r046` [[S33]](#s33). One run with the judge, on 30
cases, lost no hit and used 35% fewer judge calls than v3. This is configuration **v4**, which the
guides recommend for Python repositories. It is not the default.

## 5. How the configuration grew

*Table 1. Each shipped configuration, what it changed, and the experiments behind the change.*

| Config | What changed | Why | Evidence |
|---|---|---|---|
| v0 | the prototype: UniXcoder, no similarity cut, alignment off, prompt `p1` | starting point | [S1](#s1) |
| v1 | Qwen3-Embedding-0.6B; the original code, unchanged; alignment left off; cut 0.65; Sonnet kept as the judge | at least 80% of flags right on both sets; the words carry the signal; alignment added nothing; the highest cut that keeps every hit | [S2](#s2)–[S6](#s6) |
| v2 | hash proof on (runs of 4 statements, at least 30 nodes); prompt `p4` tells the judge about the proof | finds short word-for-word copies that the size limit misses; the judge acts on more of them | [S24](#s24), [S25](#s25) |
| v3 | Python's exclude patterns; prompt `p5`, which names no language | Python support; checked on toki's own code | [S11](#s11), [S31](#s31) |
| v4 | the embedding instruction; cut 0.70 | fewer pairs for the judge, no hit lost; solid on Python | [S32](#s32), [S33](#s33) |

v2 is the default that the commands run. v1 is kept as the phase-1 baseline. v3 and v4 are
used only if a repository chooses them.

**The overall gain has not been measured as one number.** Each experiment compared its arms with
the baseline of its day, on the sets that existed then. The pieces all point the same way: the
0.65 cut left 30% to 54% of v0's judge load, and v4 removes roughly another 29% to 35% on the sets
it was measured on. But no run has compared v0 to v4 side by side on the same sets. So the
combined gain is an estimate, not a measurement.

## 6. What did not work, and what it taught

The failures shaped toki as much as the successes did, and each one is logged with its numbers.

- **A test set has to look like the real thing.** Statement windows passed every test on placed
  fragments and failed on real ones. The placed copies were put in without regard to what the
  code meant, so the judge rejected them for reasons that would never apply to a real copy. The
  project switched to real copies, collected and labelled by hand.
- **Finding a copy is not enough if the judge sets it aside.** Lowering the size limit found most
  of the missing short copies, and the judge called nearly all of them *intentional*. The search
  and the judge have to be improved together.
- **Rewording the prompt rarely helps; giving facts does.** Two prompt rewrites failed, and a
  third changed one verdict it should not have. Telling the judge what an exact hash proved was
  the only prompt change that passed.
- **Do not build a layer that the evidence does not support.** The sweep's container layer was
  dropped after its trial delivered nothing worth acting on.
- **Several settings depend on a single case.** v1's cut and v4's cut both rest on `r046`. When one
  case sets a threshold, the threshold is fragile: a new test set may move it.
- **Each departure from a rule is recorded in its log entry.** When the search with a
  four-statement limit failed its cost bar, the maintainer chose to go on to the test with the
  judge anyway, and the log entry records that the rule was overridden. The test with the judge
  then failed by its own rule. E2's rule set no margin for a gain, and the margin it was read
  with was chosen after the run. The sweep's step 2 went ahead after step 1 failed, as a new
  decision rather than the rule's outcome.

## 7. Limits

- **Few repositories.** The diff check was tuned on hono, hash proof on three more public
  TypeScript repositories, Python on toki itself, and the sweep on hono and one private
  repository. Prompt `p3` was also tested on hono and that private repository.
- **Artificial changes.** Apart from the collected real fragments, every test set was made by
  placing or re-writing code. None of it is what agents really write in a session.
- **Tuned on the test data.** Both cuts, 0.65 and 0.70, were chosen on the same cases they were
  measured on.
- **Small samples.** Most sets hold about 100 cases, and the judged samples 30 to 60 pairs.
  Several results turn on one or two flags.
- **A judge that varies.** Asking the judge again can change a verdict, and most judged results
  rest on a single answer from the judge. The verdict cache means a rerun gives the same answers,
  but it does not make the first answer right.
- **One labeller, partly checked.** No set of labels has been read by two people independently.
- **No data from real use.** The phase-1 rollout, where toki reports on real work and people
  answer each finding, has not happened yet. `toki answer` and `toki history` are built to collect
  that data.

## 8. Further work

The backlog has the details. These are the steps that would most strengthen the evidence.

- **A held-out test set**: code with the same behaviour written in different words, in TypeScript
  or Python, that no configuration has been tuned on. It would test the instruction's gain fairly,
  and check the cuts honestly on data they were not chosen on.
- **A replay of v1 to v4 on the same fixed sets.** Testing the search alone runs on the local
  embedding model in minutes and needs no API calls. It would turn this report's estimate of the
  overall gain into a measurement.
- **The phase-1 trial.** Real findings and real answers are the only way to measure precision on
  the code agents really write.
- **The judge and short copies.** Half of the proven copies that are worth acting on are still
  called *intentional*. Any further gain on short copies has to come through the judge.

## References

**toki's own sources** (in this repository)[^name]

- <a id="s1"></a>[S1] Baseline on the re-implementation sets: [2026-11-21-baseline-reimpl-cli.md](../../../../experiments/logs/2026-11-21-baseline-reimpl-cli.md); POJ-104 baseline: [2026-11-21-baseline-poj104-unixcoder.md](../../../../experiments/logs/2026-11-21-baseline-poj104-unixcoder.md)
- <a id="s2"></a>[S2] E4, the embedding model: [2026-11-22-e4-embedding-model.md](../../../../experiments/logs/2026-11-22-e4-embedding-model.md)
- <a id="s3"></a>[S3] E1, what to embed: [2026-11-22-e1-representation.md](../../../../experiments/logs/2026-11-22-e1-representation.md)
- <a id="s4"></a>[S4] E3, tuning alignment: [2026-11-22-e3-alignment-calibration.md](../../../../experiments/logs/2026-11-22-e3-alignment-calibration.md)
- <a id="s5"></a>[S5] E2, whether alignment helps: [2026-11-23-e2-alignment-value.md](../../../../experiments/logs/2026-11-23-e2-alignment-value.md)
- <a id="s6"></a>[S6] The search cut and the judge model: [2026-11-23-phase1-thresholds-and-judge.md](../../../../experiments/logs/2026-11-23-phase1-thresholds-and-judge.md)
- <a id="s7"></a>[S7] The built window check, rerun on the vector cache: [2026-11-29-fragment-built-check-rerun.md](../../../../experiments/logs/2026-11-29-fragment-built-check-rerun.md)
- <a id="s8"></a>[S8] The cached index's judged findings: [2026-11-29-phase1-cached-judged-check.md](../../../../experiments/logs/2026-11-29-phase1-cached-judged-check.md)
- <a id="s9"></a>[S9] Prompt `p2`: [2026-11-24-judge-prompt-p2.md](../../../../experiments/logs/2026-11-24-judge-prompt-p2.md)
- <a id="s10"></a>[S10] Prompt `p3`: [2026-12-02-judge-prompt-p3.md](../../../../experiments/logs/2026-12-02-judge-prompt-p3.md)
- <a id="s11"></a>[S11] Prompt `p5`: [2026-12-07-judge-prompt-p5.md](../../../../experiments/logs/2026-12-07-judge-prompt-p5.md)
- <a id="s12"></a>[S12] Fragment search baseline: [2026-11-24-fragment-retrieval-baseline.md](../../../../experiments/logs/2026-11-24-fragment-retrieval-baseline.md)
- <a id="s13"></a>[S13] Fragment options on word-for-word copies: [2026-11-24-fragment-options.md](../../../../experiments/logs/2026-11-24-fragment-options.md)
- <a id="s14"></a>[S14] Fragment options on edited copies: [2026-11-24-fragment-edits.md](../../../../experiments/logs/2026-11-24-fragment-edits.md)
- <a id="s15"></a>[S15] The built window check: [2026-11-25-fragment-built-check.md](../../../../experiments/logs/2026-11-25-fragment-built-check.md); the limit on window pairs: [2026-12-02-window-pair-cap.md](../../../../experiments/logs/2026-12-02-window-pair-cap.md)
- <a id="s16"></a>[S16] Windows with the judge: [2026-11-25-fragment-judged.md](../../../../experiments/logs/2026-11-25-fragment-judged.md)
- <a id="s17"></a>[S17] Generated placed-fragment sets: [2026-11-29-fragment-inline-v1.md](../../../../experiments/logs/2026-11-29-fragment-inline-v1.md), [2026-11-29-fragment-inline-v2.md](../../../../experiments/logs/2026-11-29-fragment-inline-v2.md)
- <a id="s18"></a>[S18] Collecting the fragments: [2026-12-02-fragment-harvest.md](../../../../experiments/logs/2026-12-02-fragment-harvest.md)
- <a id="s19"></a>[S19] The real fragment set: [2026-12-02-fragment-real-set.md](../../../../experiments/logs/2026-12-02-fragment-real-set.md)
- <a id="s20"></a>[S20] Windows on real fragments: [2026-12-02-fragment-real-search.md](../../../../experiments/logs/2026-12-02-fragment-real-search.md)
- <a id="s21"></a>[S21] Four-statement limit, search: [2026-12-03-phase1-floor-search.md](../../../../experiments/logs/2026-12-03-phase1-floor-search.md)
- <a id="s22"></a>[S22] Four-statement limit, with the judge: [2026-12-03-phase1-floor-judged.md](../../../../experiments/logs/2026-12-03-phase1-floor-judged.md)
- <a id="s23"></a>[S23] Whether hash matching could work: [2026-11-29-fragment-hash-match.md](../../../../experiments/logs/2026-11-29-fragment-hash-match.md)
- <a id="s24"></a>[S24] What hash proof finds, and its cost: [2026-12-03-fragment-hash-proof-yield.md](../../../../experiments/logs/2026-12-03-fragment-hash-proof-yield.md)
- <a id="s25"></a>[S25] The judge told about the proof: [2026-12-03-judge-prompt-hash-proof.md](../../../../experiments/logs/2026-12-03-judge-prompt-hash-proof.md)
- <a id="s26"></a>[S26] Sweep step 1, hono: [2026-11-29-sweep-step1.md](../../../../experiments/logs/2026-11-29-sweep-step1.md), [2026-11-30-sweep-step1-hono-rerun.md](../../../../experiments/logs/2026-11-30-sweep-step1-hono-rerun.md)
- <a id="s27"></a>[S27] Sweep step 1, the private repository: [2026-11-30-sweep-step1-private.md](../../../../experiments/logs/2026-11-30-sweep-step1-private.md)
- <a id="s28"></a>[S28] Sweep step 1, the maintainer's check: [2026-11-30-sweep-step1-audit.md](../../../../experiments/logs/2026-11-30-sweep-step1-audit.md)
- <a id="s29"></a>[S29] The built sweep on hono: [2026-11-30-sweep-step2-hono.md](../../../../experiments/logs/2026-11-30-sweep-step2-hono.md)
- <a id="s30"></a>[S30] That sweep, run again from its cache: [2026-11-30-sweep-step2-hono-cached.md](../../../../experiments/logs/2026-11-30-sweep-step2-hono-cached.md)
- <a id="s31"></a>[S31] Python settings: [2026-12-07-phase1-python-thresholds.md](../../../../experiments/logs/2026-12-07-phase1-python-thresholds.md)
- <a id="s32"></a>[S32] The embedding instruction: [2026-12-07-e4-embedding-instruction.md](../../../../experiments/logs/2026-12-07-e4-embedding-instruction.md)
- <a id="s33"></a>[S33] v4's cut: [2026-12-08-phase1-v4-cut.md](../../../../experiments/logs/2026-12-08-phase1-v4-cut.md)

[^name]: Log entries dated before 2026-12-05 call the tool yotadiff. yotadiff and toki are the
    same tool, renamed on that date.
