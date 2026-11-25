---
kind: record
date: 2026-11-25
status: historical
---

# yotadiff: Catching Re-implemented Code in Agent-Written Diffs

**Date:** 2026-11-25 · **Status:** a whitepaper on the evaluation and its results, as the system
stood at `cd20400`. Like every record it is not revised: how the system works now is in the
[architecture](../../reference/architecture.md) and
[diff-check pipeline](../../reference/diff-check-pipeline.md) references.

## Abstract

Coding agents re-implement logic that already exists, because they rarely see the whole
repository. yotadiff checks an agent's diff against an index of the codebase and reports where
the original lives, so the copy can be removed before merge. It maps the diff to functions and
sub-blocks, retrieves near neighbours by embedding, and has an LLM judge classify each pair into
a fixed verdict.

We evaluated it on one TypeScript repository, hono v4.13.19. A model re-implemented existing
functions from descriptions, and yotadiff had to find the originals. Replaying the logged
judgements at the chosen threshold, it flagged the right original in 28 of 30 and 27 of 30
sampled cases, with precision 0.875 and 0.833 against a ground truth that omits some real
duplicates. The threshold was tuned on these same cases.

Three improvements failed the tests set for them: local sequence alignment, a revised judge
prompt and statement-window retrieval. None is enabled. yotadiff has not been tested in live
use, on private code or in another language. The next step is a report-only rollout, where
people audit findings before any reaches an agent.

## 1. The problem

An agent working from a partial view of a repository writes a helper that already exists under
another name. Each copy is harmless alone. Together they leave parallel helpers, near-duplicate
algorithms and missed abstractions. A reviewer looking at one pull request cannot see code it
duplicates elsewhere.

The duplicate is cheapest to fix in the diff, before merge. yotadiff runs there, after the agent
writes code, and returns JSON findings. `yotadiff index` indexes a base commit; `yotadiff check`
compares a diff with it. Four choices shape the design:

| Question | Choice | Reason |
| --- | --- | --- |
| When to check | On the written diff, not before writing | Real code embeds better than intent, and agents do not reliably call a search-first tool |
| Who acts | The coding agent | People should see only escalations |
| What to compare | Functions and sub-blocks, not lines | Lines are a formatting unit, not a semantic one |
| Which error to prefer | A miss over a false alarm | A missed duplicate is cheap; a forced bad abstraction is expensive |

The last choice drives most of the others. The main risk is premature abstraction: merging
functions that look alike but will change for different reasons. An agent acts on every finding
it receives, so a false positive can cause exactly that.

yotadiff does not prove semantic equivalence. Detection of Type-4 clones (same behaviour,
different code) is best-effort. Duplication already present outside the diff is out of scope for
a check.

## 2. The pipeline

```
 diff ─► 1 Map units ──► 2 Filter, prepare ──► 3 Embed ─────────► 4 Search
         functions and    drop trivial, tests,  Qwen3, local,      top 10, cosine 0.65;
         sub-blocks       generated, vendored   original code      no self-matches
                                                                       │
   ┌───────────────────────────────────────────────────────────────────┘
   └───► 5 Suppress, cache ─► 6 Align (off) ─► 7 LLM judge ─────► 8 Merge, emit ─► JSON
         drop settled pairs,  Smith-Waterman   verdict, confidence,  one finding
         reuse verdicts                        matched ranges        per region
```

Search covers the whole index; the judge reads only the pairs search puts forward. Pre-change
versions, deleted and moved functions are excluded before ranking, so they cannot crowd out real
candidates. In a modified function, a match counts only if it overlaps the changed lines.

With alignment off, the judge supplies the matched line ranges, and a finding with ranges
outside either unit is dropped. Its verdicts are:

| Verdict | Meaning | Enabled for delivery |
| --- | --- | --- |
| `reuse_existing` | Call the existing function instead | Phase 3 |
| `extract_shared` | Move both copies to a common helper | After the phase 3 gate |
| `consolidate_cluster` | Join an existing group of near-duplicates | Phase 4; not yet offered to the judge |
| `intentional` | Similar on purpose; meant for the suppression list, which no command writes yet | Not actionable |
| `not_similar` | False positive; log | Not actionable |

A finding is delivered only when its verdict is enabled, its scores clear the thresholds, judge
confidence is high, and the change stays in one module without altering a public API. Scope is
computed, not judged. One that fails only on scope is escalated to a person. Today no verdict is
enabled.

## 3. Architecture and code egress

Each stage is a filter that passes immutable values to the next. Every external service sits
behind a port, implemented by an adapter, and one composition root wires them together.
Replacing an embedding model or judge means a new adapter and a configuration value, with no
stage changed.

Import contracts in the project's check script bar most network, process, file, database and
model packages from stages, ports and the data model. They do not catch `open()`, `pathlib` or
`os`, which are left to review. This keeps the routes by which source code can leave the machine
inside the adapter layer.

The chosen configuration embeds locally and judges remotely, so **both units of each judged pair
go to Anthropic**. The project clears this only where the coding agent already works on that
repository and the account's data-use terms are accepted for its code. An optional Voyage
embedder is cleared for public code only.

Three properties matter to a caller:

- **Fail open.** An error or timeout gives no findings, exit code 0 and a logged failure. A
  check never blocks review, but a misconfigured one is silently empty unless those events are
  watched.
- **Versioned configuration.** Model, representation, thresholds and prompt form one versioned
  object. Verdicts are cached by exact code and version, because the judge's answers vary
  between calls.
- **Incremental indexing.** Vectors of unchanged code are reused. On hono, an empty-cache build
  took 25.5 s, and re-indexing with a commit 20 back cached took 4.8 s. Cached and fresh vectors
  differ slightly; the effect on judged findings is not yet measured.

## 4. Evaluation method

**Task.** The main test reproduces the failure yotadiff exists to catch. From 120 selected hono
functions, one model call describes a function and a second call, without its source,
re-implements it from the description. The result is planted in another file as a diff; the
original stays in place. yotadiff must flag that original.

**Datasets.** Two re-implementation sets hold 118 and 117 cases: `reimpl-v1`, and `reimpl-v2`,
the harder one. `partial-v1` plants 100 verbatim copies of sub-blocks inside unrelated
functions. Judged runs use 30 sampled cases per set, the same ones each time, because a judged
case needs about 35 model calls before thresholding.

**Measures.**

- **Recall:** share of cases where the right original is flagged.
- **Precision:** share of flags pointing at the right original.
- **Localisation:** share of duplicated lines the matched ranges cover.

**Discipline.** Decision rules were written before each run and logs are append-only, so every
production setting cites the experiment that chose it or says none did. Two rules needed
interpretation after the run. E2 read a one-flag precision gain as noise; E3 found its locality
limit excluded every useful setting and followed the rule's intent. Both are recorded in the
logs.

## 5. Results

The chosen configuration is Qwen3-Embedding-0.6B on original code, no vector transform, a 0.65
cosine cut, no alignment and Claude Sonnet 5.5 as judge:

| Set | Hits | Recall (95% Wilson) | Right flags / flags | Precision (95% Wilson) |
| --- | --- | --- | --- | --- |
| `reimpl-v1` | 28 of 30 | 0.933 (0.79–0.98) | 28 / 32 | 0.875 (0.72–0.95) |
| `reimpl-v2` | 27 of 30 | 0.900 (0.74–0.97) | 30 / 36 | 0.833 (0.68–0.92) |
| `partial-v1` | 23 of 30 | 0.767 (0.59–0.88) | 24 / 25 | 0.960 (0.80–0.99) |

These figures replay stages 7 and 8 on verdicts logged without a cut; no fresh judged run was
made at 0.65.

**Embedding model.** Three models tied on overall retrieval recall (0.992 and 0.974 on the two
re-implementation sets). Judged recall tied for UniXcoder and Qwen3, the two taken to a judged
run. Only Qwen3 reached 80% precision on both sets, as the rule required: 0.861 and 0.816,
against 0.811 and 0.791. That lead is two wrong flags per set, well inside the intervals.

**Representation.** Replacing identifiers with placeholders cut recall@1 without a transform
from 0.975 to 0.847 and from 0.932 to 0.735. Identifiers and literals carry much of the signal
here. No dataset tests renamed clones, where normalisation could help.

**Threshold.**

Judge calls left (%), by embedding cosine cut, 30 sampled cases per set:

| Set | 0.50 | 0.55 | 0.60 | **0.65** | 0.70 | 0.75 |
| --- | --- | --- | --- | --- | --- | --- |
| `reimpl-v1` | 85 | 74 | 59 | **47** | 36 | 26 |
| `reimpl-v2` | 86 | 69 | 49 | **30** | 20 | 14 |
| `partial-v1` | 93 | 81 | 70 | **54** | 41 | 31 |

The rule was the highest 0.05-step cut that keeps every hit on all three sets. The margin is
thin: the hit lost at 0.70 scores 0.668.

**Judge.** On 56 pairs, Opus 5.5 differed from the logged verdicts about as much as a fresh
Sonnet 5.5 call did, so the cheaper model stayed.

**Latency.** Before the cut, a judged case took a median of 89 to 131 s across runs and at most
934 s, almost all in sequential judge calls. The interim budget is 1,800 s. Latency at the 0.65
cut has not been measured.

## 6. What did not work

### Smith-Waterman alignment

Local alignment over statement vectors was expected to localise partial clones better. With it
on, every set lost hits and coverage:

| Set | Hits of 30, off | Hits of 30, on | Match-side coverage, off | Match-side coverage, on |
| --- | --- | --- | --- | --- |
| `reimpl-v1` | 28 | 26 | 0.902 | 0.672 |
| `reimpl-v2` | 27 | 22 | 0.919 | 0.694 |
| `partial-v1` | 23 | 21 | 1.000 | 0.773 |

This is not a clean test of the alignment score. Turning alignment on also stopped asking the
judge for ranges, and made merging use the alignment's ranges. The nine lost cases trace to
those two changes (four and five cases). A fair re-test would keep the judge's ranges in both
arms.

### A stricter judge prompt

The judge sometimes calls a verbatim planted copy `intentional`. Prompt `p2` raised held-out
right pairs judged actionable from 15 to 20 of 20, but wrong pairs also rose, from 3 to 4 of 20.
The rule allowed no increase, so `p2` is in no configuration.

### Statement windows

A copied run of statements may be neither a function nor a sub-block. The search finds 2 of 49
such runs and 0 of 26 partial blocks. Five-statement windows helped retrieval greatly: on
synthetically edited copies, mean survival across five edit kinds rose from 17% to 83%.

The judge then dismissed most of them. Of 60 planted fragments, none was judged a duplicate at
high confidence, against a required 30, and 7 were judged actionable at any confidence. False
reports stayed within their limit (1.8% of patches).

The test set may be at fault. Fragments were copied into functions chosen without regard to
meaning, and many refer to variables that do not exist there. The run cannot say how windows
perform on realistic fragments, so they stay off.

## 7. Threats to validity

- **One repository, one language.** Every retrieval and judged result is on hono. A C/C++
  benchmark (POJ-104) served only to check embedding models.
- **Recall is likely optimistic.** The task is not fully blind: 100 of 235 descriptions name
  hono, which the model knows. Some re-implementations also import the original's siblings.
- **Precision may be understated.** Ground truth lists only the planted original. In the
  baseline, 10 of 16 wrong flags were siblings in the original's own file; the one read by hand
  was a real duplicate. No hand-labelled ground truth exists.
- **Tuned in-sample.** The 0.65 cut was chosen on the same 90 cases that report its result.
  Pairs below it are never judged, so its cost in recall will not show up in live logs unless
  sampled.
- **Small samples, noisy judge.** Thirty cases give wide intervals. Fresh calls by either of two
  models turned 5 of 11 previously missed cases actionable, so recall can move by a few cases
  from the judge alone.
- **Untested floors.** Functions under five statements are dropped. All retrieval misses in the
  model comparison came from filtering before search.
- **No evidence yet of agent benefit.** Nothing here measures whether agents act well on
  findings, or whether the resulting refactors last.

## 8. Related work

This comparison rests on a limited web search and reading of public pages on 24 and 25 November
2026; no tool below was run. Figures are each project's own and are not comparable with ours.

**Diff-based tools.** [CodeEcho](https://github.com/AanandRimal/CodeEcho) is the closest we
found. It reviews a git diff by dense retrieval followed by a structural syntax-tree check, for
Python functions. At its default setting it reports precision 0.94 and recall 0.81 on a 143-case
test split, with zero recall on Type-4 clones. A non-blind AI audit of 40 findings gave
precision 0.40. It also found no evidence that agent pull requests duplicate more than human
ones on three repositories, which cautions against assuming how common the problem is.

**Search-first tools.** [Deslop](https://deslop.live/docs/ai-integration/) offers agents a
`find-similar` tool for use before writing. That moment is earlier and cheaper than a diff
check, but depends on the agent making the call.

**Clone-detection research.**

- [HyClone](https://arxiv.org/abs/2508.01357) (Liang et al., 2025) screens Python pairs with an
  LLM and validates by execution. It reports that applying LLMs directly is suboptimal. yotadiff
  executes nothing, so its judge shares that exposure.
- [Dou et al.](https://arxiv.org/abs/2308.01191) (2023) evaluate LLMs on clone detection and
  find vector embeddings, especially from text encoders, effective.
- [HOLMES](https://arxiv.org/abs/2011.11228) (Mehrotra et al., 2020) models functional
  similarity with program dependency graphs and geometric neural networks, a possible route to
  better Type-4 recall.
- [Pinku et al.](https://arxiv.org/abs/2412.14739) (ICSME 2024) examine how deep clone detectors
  generalise across datasets, the concern raised by our single-repository result.

Retrieval followed by LLM confirmation is not new. The combination here is diff-scoped checking
against a whole-codebase index, sub-blocks as well as functions, fixed verdicts for an agent,
and a re-implementation benchmark. We found no other tool that combines them.

## 9. Rollout and conclusion

The rollout delivers nothing to agents until people have confirmed precision:

1. **Report-only (next).** Findings are logged. The gate is at least 80% judged correct in a
   human audit of 100 or more, with regression recall holding.
2. **Revisit alignment.** Re-test on logged live pairs if they show partial overlaps. This phase
   is optional.
3. **Deliver, same module only.** Needs 90% audited precision, per-function test coverage data
   and a module map or its fallback. It starts with `reuse_existing`.
4. **Full-repository sweep.** Cluster existing duplication and enable consolidation.

Delivery requires high judge confidence, which few actionable verdicts carried: 6 of 33 in one
logged, non-representative sample. That rule may prove too strict. In live use the most telling
measure will be the re-split rate: refactors later separated or reverted within eight weeks.

On one repository, embedding search plus an LLM judge usually finds a re-implemented function,
and the candidates that failed their tests were left off. The results justify a report-only
trial. They do not yet justify letting an agent act.

**Evidence.** Figures come from the append-only logs in the project's `experiments/logs/`
directory, dated 2026-11-21 to 2026-11-25, and from the incremental-index record of 2026-11-25.
Configuration: `config/v1.toml`.
