---
kind: record
date: 2026-11-24
status: historical
---

# yotadiff: diff-driven similar-function detection for coding agents

**Date:** 2026-11-24 · **Status:** a whitepaper on the system as it stood at the end of
phase 0. Like every record it is not revised: how the system works now is in the
[architecture](../../reference/architecture.md) and
[diff-check pipeline](../../reference/diff-check-pipeline.md) references, and open work in
the [backlog](../../backlog.md). Sources: the
[spec](../../specifications/toki-diff-driven-similar-function-detection.md), the
[phase 0 record](./2026-11-21-phase-0-prototype-and-benchmark/README.md) and the experiment
logs under `experiments/logs/`. Later the same day, section 7 was added and the text was
revised to describe yotadiff on its own.

## Abstract

yotadiff catches a coding agent re-implementing code that already exists, as soon as the diff
is written, and says where the original lives. It maps the diff to functions and sub-blocks
with tree-sitter, embeds them, searches an index of the whole codebase for near neighbours,
and asks an LLM judge to classify each surviving pair into a fixed verdict. The findings are
returned as JSON, so the agent can reuse or consolidate before merge.

The prototype was benchmarked on hono v4.13.19, an open-source TypeScript web framework,
against a test the system exists to pass: a model re-implements functions it never saw, and
yotadiff must find the originals. The baseline judged recall was 29 of 30 and 28 of 30
sampled cases on two re-implementation sets. Four logged experiments then chose the phase-1
configuration: Qwen3-Embedding-0.6B on original code, no vector transform, alignment off, an
embedding cut of 0.65, and a Claude Sonnet 5.5 judge. That configuration was the only one
with precision of 80% or more on both sets (0.861 and 0.816).

The next step is a report-only rollout: findings are logged and audited by people, and none
is delivered to an agent until measured precision reaches 90%.

## 1. The problem

Coding agents re-implement logic that already exists, because they rarely see the whole
repository. Each copy is harmless on its own; together they erode design hygiene into
parallel helpers, near-duplicate algorithms and missed abstractions. Human review catches
some of this, but in an agent-driven workflow there may be no human in the normal path.

yotadiff's purpose is to catch each copy when it is cheapest to fix: in the diff, before
merge. It checks the diff against the whole codebase after the agent writes it, and returns
findings the agent can act on without human triage.

It is a standalone command. `yotadiff index` indexes a repository at a base commit, and
`yotadiff check` takes the base and head commits and returns the findings as JSON. Any review
step that runs after an agent writes code can call it; it was built for use in the Yotamake
harness's code-review stage.

Four choices frame the design:

| Question | Chosen | Rejected | Why |
| --- | --- | --- | --- |
| When to check | After the agent writes code, on the diff | A `find_similar` tool the agent calls before writing | Real code embeds better than intent, and agents do not reliably call a check-first tool |
| Who consumes findings | The coding agent | Human reviewers | The goal is to assist agents; people see only escalations |
| Unit of comparison | Functions and sub-blocks from the syntax tree | Lines | Lines are a formatting unit, not a semantic one |
| Precision or recall | Precision first | Recall first | A missed duplicate is cheap; a forced bad abstraction is expensive |

yotadiff does not try to prove semantic equivalence. True Type-4 clones (different code, same
behaviour) are best-effort, and duplication already present outside the diff is left to a
separate periodic sweep.

## 2. Design goals and constraints

An agent acts on every finding it receives, so a false positive costs more than a miss: it
can push the agent into a bad abstraction. Six non-functional requirements follow from that
and from running inside whatever review step calls it.

| ID | Requirement | What it means in practice |
| --- | --- | --- |
| N1 | Precision first | Findings must be at least 80% correct in a human-audited sample of 100 or more to stay in report-only, and 90% before any verdict is enabled for delivery |
| N2 | Time budget | The check finishes within the caller's time budget; costly alignment runs only on a shortlist |
| N3 | Explainable | Every finding carries matched line ranges and the judge's reasoning; ranges outside either unit drop the finding |
| N4 | Versioned configuration | Model, representation, transform, thresholds, alignment parameters and prompt version form one versioned `Config`; verdicts are cached by exact code and version, so a re-run is repeatable |
| N5 | Code stays in the approved environment | Source leaves the machine only through services cleared for it, each by an ADR |
| N6 | Fail open | If the check errors or runs out of time, it returns no findings and logs the failure, so the caller is never blocked |

Two rules decide what yotadiff hands on:

- **Delivery rule.** A finding is marked for delivery only if its verdict is enabled in the
  configuration, its scores clear the tuned thresholds, the judge's confidence is `high`, and
  its computed scope is same-module with no public-API change. A finding that fails only on
  scope is marked for escalation; the rest are logged.
- **Suppression list.** A pair judged `intentional` is never raised again. The list is keyed
  by a fingerprint of normalised code, so entries survive renames and moves. It can also hold
  pairs whose refactor was reverted or failed tests twice, but no command records those yet.

The main risk these guard against is premature abstraction: merging functions that look alike
but will change for different reasons.

## 3. The pipeline

yotadiff is a two-stage retrieval system: cheap embedding search finds candidates across the
whole codebase, then an LLM judge decides which ones matter. Eight stages carry a diff from
hunks to findings.

```
 diff ─► 1 Map units ─► 2 Filter, prepare ─► 3 Embed ─► 4 Search
          tree-sitter    drop trivial, tests,  Qwen3,     top 10 in FAISS;
          hunks to       generated, vendored   original   self-matches
          functions,                           code       excluded
          blocks                                              │
   ┌──────────────────────────────────────────────────────────┘
   └─► 5 Suppress, cache ─► 6 Align (off in v1) ─► 7 LLM judge ─► 8 Merge and emit ─► findings JSON
        drop suppressed      Smith-Waterman         verdict,        merge overlaps,
        pairs; reuse         rerank and line        confidence,     apply delivery rule
        cached verdicts      ranges                 ranges
```

The stages in detail:

1. **Map diff to units.** tree-sitter finds each new or modified function the diff touches,
   plus its sub-blocks (loops, conditional bodies), and records the changed lines. For a
   modified function, a match counts only if it overlaps those lines; older duplication is
   left to the sweep.
2. **Filter and prepare.** Units under five statements (three for sub-blocks), tests, type
   declarations, generated and vendored code are dropped from both the diff and the index. On
   hono this keeps 324 of 2,198 functions and 737 of 2,118 sub-blocks.
3. **Embed.** Each unit is embedded with a pretrained code model. A unit longer than the
   model's input is embedded block by block and averaged, never truncated.
4. **Search with exclusions.** The FAISS index of the base commit returns the top 10
   neighbours at the same level (function against function, block against block). Pre-change
   versions and units deleted or moved in the diff are excluded before ranking, so they
   cannot take up slots. New units are also compared with each other.
5. **Suppress and cache.** Pairs on the suppression list are dropped unless either unit has
   drifted materially. Pairs already judged under this configuration version reuse their
   cached verdict.
6. **Align (optional).** Smith-Waterman local alignment over per-statement vectors, scored as
   cosine minus an offset τ so weak matches score negative and the alignment stays local. It
   returns a 0–1 score and matched line ranges. E2 turned it off for phase 1.
7. **Judge.** An LLM classifies each pair into one of five verdicts, gives a confidence,
   proposes the change, and (with alignment off) returns the matched line ranges. Ranges
   outside either unit drop the pair.
8. **Merge and emit.** Overlapping findings on the same target merge into one for the widest
   region. Scope is computed from the module map, the delivery rule marks each finding to
   deliver, escalate or log, and each finding is written as JSON.

The judge proposes a change for each verdict. The configuration enables verdicts for delivery
one rollout phase at a time (section 8):

| Verdict | Meaning | Proposed change | Enabled from |
| --- | --- | --- | --- |
| `reuse_existing` | The new code duplicates an existing function | Call the existing function instead | Phase 3 |
| `extract_shared` | Both copies should move to a common helper | Extract the helper and call it from both | After the phase 3 gate |
| `consolidate_cluster` | The diff joins an existing group of near-duplicates | Consolidate the group | Phase 4 |
| `intentional` | Similar on purpose, for example because they will diverge | None; added to the suppression list | Always, not actionable |
| `not_similar` | A false positive | None; logged for threshold tuning | Always, not actionable |

Each finding names both units with file, symbol and lines, the matched ranges and where they
came from, the scores, the verdict and confidence, the proposed change, the computed scope and
the configuration version.

## 4. Architecture

yotadiff is pipes and filters with hexagonal edges
([ADR-0001](../../decisions/0001-pipes-and-filters-with-hexagonal-edges.md)): each stage is a
pure filter, and every external service reaches it through a port. That keeps stages testable
on in-memory fakes and keeps every route by which code can leave the machine inside one
layer. The layer diagram is in the
[architecture reference](../../reference/architecture.md#the-system-in-one-paragraph).

- **Pipes and filters.** Eight stage functions pass immutable `model/` values along a chain.
  A stage imports only `model/` and `ports/`, never another stage and never an adapter.
- **Ports and adapters.** Each port is a Python `Protocol`; each adapter implements one.
  Swapping UniXcoder for Qwen3, or the CLI judge for the API judge, is a new adapter and a
  config value, with no stage changed.
- **One composition root.** Only `pipeline.py` (called by `cli.py`) builds adapters. It also
  enforces the time budget and catches every typed stage error, so the caller is never
  blocked (N6).
- **Enforced, not advised.** import-linter contracts in `pyproject.toml` check the layers, and
  a `forbidden` contract bars network, file, database, model and parser packages from
  `model/`, `ports/` and `stages/`. `scripts/check` runs them in the pre-commit hook and in
  CI.
- **Experiments outside the package.** The experiment runners are a second composition root
  ([ADR-0002](../../decisions/0002-experiments-as-a-second-composition-root.md)). They may
  import any of yotadiff and do their own I/O; nothing in the package imports them back.

State lives in one data directory per repository, base commit and config version: the FAISS
index, and a SQLite store holding units, the fitted transform, the verdict cache, the
suppression list and structured outcome events.

## 5. Evaluation

On hono, the chosen configuration flagged the right original for 29 of 30 and 28 of 30
sampled re-implementations, at judged precision 0.861 and 0.816. Four experiments chose that
configuration, each with its rule written down before it ran and its result kept in an
append-only log.

### The re-implementation test

The main gate tests the exact failure yotadiff exists to catch. A model describes 120 existing
hono functions, spread across modules, sizes and kinds of logic, and a second, blind call
re-implements each from its description alone. The re-implementation is planted in the
repository as a diff, and yotadiff must flag the original. Two sets were built: `reimpl-v1`
and the harder `reimpl-v2`. Judged runs use stratified 30-case samples, because an unsampled
run makes 35 to 41 judge calls per case and would take 15 to 30 hours.

Three measures come from each run:

- **Recall:** the share of re-implementations flagged against the right original.
- **Precision:** the share of flags that point at the right original.
- **Localisation:** the share of the duplicated lines the matched ranges cover.

Two supporting benchmarks sit beside it: `partial-v1`, synthetic clones of a sub-block planted
inside unrelated code, and POJ-104, 12,000 C/C++ student programs scored by MAP@R as a sanity
check.

### The experiments

| Experiment | Question | Result | Decision |
| --- | --- | --- | --- |
| [Baseline](../../../experiments/logs/2026-11-21-baseline-reimpl-cli.md) | What does the v0 prototype (UniXcoder) reach? | Recall 29/30 and 28/30; precision 0.811 and 0.791 | None; the reference for later runs |
| [E4](../../../experiments/logs/2026-11-22-e4-embedding-model.md) | Which embedding model? | UniXcoder, Qwen3-Embedding-0.6B and gte-modernbert-base tie on retrieval and judged recall; only Qwen3 clears 80% precision on both sets | Qwen3-Embedding-0.6B |
| [E1](../../../experiments/logs/2026-11-22-e1-representation.md) | Original code, normalised code, or both; which vector transform? | `original` ties or beats the others; whitening hurt Qwen3 | Original code, no transform |
| [E3](../../../experiments/logs/2026-11-22-e3-alignment-calibration.md) | Alignment offset τ and gap penalties | Gap penalties change nothing; τ alone sets how local an alignment stays | τ 0.7, gaps 1.0 / 0.5, kept for a later re-test |
| [E2](../../../experiments/logs/2026-11-23-e2-alignment-value.md) | Does the Smith-Waterman rerank add value? | Fewer hits on every set, worse localisation, no precision gain | Alignment off for phase 1 |
| [Threshold sweep](../../../experiments/logs/2026-11-23-phase1-thresholds-and-judge.md) | Starting embedding cut; Sonnet 5.5 or Opus 5.5 as judge | Every hit survives up to 0.65, leaving 30–54% of judge calls; Opus about equal to Sonnet on 56 pairs | Cut 0.65; Sonnet 5.5 |

Two rules kept the choices honest. The simpler arm wins when the gap is under five points, and
margins inside the confidence interval are recorded as such. The Qwen3 precision lead over
UniXcoder, for example, is two wrong flags per set, well inside the 95% Wilson intervals
(0.71–0.94 and 0.67–0.91); it was chosen by the pre-registered rule, not as a measured gain.

E2, cases where the right original was flagged, of 30 sampled per set:

| Set | Without alignment (chosen) | With Smith-Waterman rerank |
| --- | --- | --- |
| `reimpl-v1` | 28 | 26 |
| `reimpl-v2` | 27 | 22 |
| `partial-v1` | 23 | 21 |

E2 is the result that most changed the design. The spec made alignment optional because it
promised better localisation of partial clones. On hono it lost hits on every set and covered
less of the duplicated code (about 0.67–0.77 of the lines on the match side, against 0.90–1.0
for the judge's own ranges). The losses traced to the judge's prompt and the merge step, not
to the alignment score, so it stays available for a phase-2 re-test on live pairs.

### What the numbers do and do not show

- **Recall is likely optimistic.** The describer named hono in about 43% of descriptions, and
  `reimpl-v1` turned out easy. A tier the model does not recall is in the
  [backlog](../../backlog.md#a-blind-re-implementation-tier-the-model-does-not-recall).
- **Precision is a lower bound.** All 16 wrong flags in the baseline pointed at a real
  existing unit, 10 of them siblings in the seed's own file. The one read by hand was a
  genuine duplicate.
- **Misses come from filtering, not search.** Every retrieval miss in E4 was a planted unit
  dropped by the five-statement floor before search ran; no case that reached search was
  missed at `top_k` 10.
- **Latency is dominated by the judge.** A judged case took a median of 89 to 131 seconds,
  nearly all of it sequential judge calls at about 4.5 seconds each. A one-function check
  without the judge took 4.9 seconds, 4.7 of them loading the model.

## 6. Configuration and data handling

Phase 1 runs [`config/v1.toml`](../../../src/toki/configs/v1.toml), and every setting in it cites the
experiment log that chose it or says that no experiment tested it.

| Setting | v1 value | Chosen by |
| --- | --- | --- |
| Embedding model | Qwen3-Embedding-0.6B | E4 |
| Code representation | Original code | E1 |
| Vector transform | None (L2 normalisation only) | E1 |
| Neighbours per unit (`top_k`) | 10 | Not tested below 10; E4's recall@5 tied across models |
| Embedding threshold | 0.65 | Threshold sweep, with stage 8 replayed at each cut |
| Alignment | Off (τ 0.7, gaps 1.0 / 0.5 kept for a re-test) | E2, E3 |
| Judge | Claude Sonnet 5.5 over the `claude` CLI, prompt `p1`, medium effort | Threshold sweep and judge check; ADR-0006 |
| Size floor | 5 statements per function, 3 per sub-block | Not tested; v0's values |
| Enabled verdicts | None: report-only | Spec, rollout phase 1 |
| Time budget | 1,800 s, interim | Judged cases took a median of 89–131 s and at most 934 s |

A config version keys the index, the fitted transform and the verdict cache. Changing any
value that affects output needs a new version and a new or rebuilt data directory, and a check
against an index of another commit or version fails open.

### Where code can leave the machine

Source code leaves the machine only through four routes, each cleared by an Architecture
Decision Record. The import-linter contracts make sure no stage or model module can open a
network, file or database connection on its own.

| Route | Sends | Cleared for | Decision |
| --- | --- | --- | --- |
| Judge over the `claude` CLI | Both units of a pair | Any repository the coding agent works on, under the account's accepted terms | [ADR-0007](../../decisions/0007-claude-judges-for-any-target.md) |
| Judge over the Anthropic API | Both units of a pair | The same | [ADR-0007](../../decisions/0007-claude-judges-for-any-target.md) |
| Experiment model calls | Public target code, to describe and re-implement it | Public targets only | [ADR-0003](../../decisions/0003-experiments-send-public-target-code-to-an-llm.md) |
| Voyage embedder | Unit code, to embed | Public targets only | [ADR-0005](../../decisions/0005-voyage-embedder-for-public-targets.md) |

The argument for clearing the judge (ADR-0007) is that yotadiff runs after a coding agent has
written the diff, and that agent has already sent the repository's code to Anthropic. The
judge sends a subset of the same code to the same provider under the same terms. Embedding
runs locally on downloaded model weights.

## 7. Related work

This section comes from a web search on 2026-11-24. Every figure in it is what each project
reports about itself: the tools were read about, not run.

Each part of yotadiff exists somewhere else. No tool the search found combines all of them: a
check scoped to the diff against an index of the whole codebase, sub-blocks as well as whole
functions, an LLM judge that returns a fixed verdict with a proposed change, and measured
precision on blind re-implementations.

| Tool | Checks the diff | Finds candidates by | Judges pairs | Output and consumer | Maturity |
| --- | --- | --- | --- | --- | --- |
| [CodeEcho](https://github.com/AanandRimal/CodeEcho) | Yes (`review --diff`), against the pre-change repository | CodeRankEmbed search, then a structural score on the syntax tree; Python functions only | Threshold; classes `likely_duplicate`, `similar_but_different`, `insufficient_evidence` | Report on the command line; MCP tools for Claude Code | Single-author prototype from 9–10 November 2026, no licence |
| [Deslop](https://deslop.live/docs/ai-integration/) | `--diff` limits the report to changed files; matching covers the whole tree | Normalised tree-sitter fingerprints and MinHash; embeddings optional and off by default; 11 languages | None; classes say how similar a pair is, from `identical` to `same_behavior` | JSON clusters; MCP `find-similar`, GitHub Action, pre-commit hook | MIT licence, active, 75 GitHub stars |
| Qodo, Codacy | Yes, as pull request reviewers | Not published | An LLM reviewer; no fixed duplication verdicts | Comments for human reviewers | Commercial |
| Search-first MCP servers ([mcp-codebase-search](https://github.com/teknologika/mcp-codebase-search/), CodeSeeker) | No; the agent asks before writing | Semantic search over code units | None | Search results | Small projects |

**CodeEcho** is the closest in idea: like yotadiff it checks a diff against an index of the
existing code and hands candidates to a coding agent. It is also the clearest contrast. Its
own test set reports precision 0.94 and recall 0.81 overall, but 0.00 recall on Type-4 clones,
the different-code, same-behaviour case that yotadiff's re-implementation test is built
around. An audit of its flags on real agent pull requests, done by a model, found precision
of 0.40. Its README also studies agent pull requests on three repositories and finds no
evidence that agents duplicate more often than people there.

**Deslop** is the most mature duplicate detector aimed at coding agents. It is strongest on
copies and near-copies, and treats behavioural matches as "a lead, not proof". Its published
accuracy (97.5% of 1,619 judged pairs, on 47 repositories) is scored on pairs taken from its
own reports.

**AI code reviewers.** Qodo says it has a review agent for duplicated logic, drawing on context
from the whole codebase, but its documentation gives no method or numbers for it. Codacy's AI
Reviewer also says it flags duplicated code. Both post comments for people to read, not
verdicts for an agent.

**Search-first MCP servers** give the agent a tool to look for existing code before writing.
This is the approach section 1 rejects: it works only when the agent remembers to call it.

**Research.** Retrieving candidates by embedding and confirming them with an LLM is an
established pattern in clone-detection research, for example
[HyClone](https://arxiv.org/pdf/2508.01357), which adds execution to confirm what an LLM
screens. The same work reports that an LLM judging clones on its own does poorly, and a
[survey](https://arxiv.org/pdf/2308.01191) found general text embeddings competitive with
code-specific models. None of this work is packaged as a check in a review or agent loop.

The search also confirms the problem. A
[summary of GitClear's data](https://www.refontelearning.com/blog/ai-generated-code-technical-debt)
reports more duplication as AI writes more of the code, and a
[SitePoint guide](https://www.sitepoint.com/review-ai-generated-pull-requests/) notes that a
reviewer scoped to one pull request cannot see code it duplicates elsewhere. yotadiff is built
to fill that gap.

## 8. Limitations and roadmap

yotadiff is a benchmarked prototype on one TypeScript repository, and nothing it finds is
delivered yet. These limits are known and each has a backlog entry:

- **Weak Type-4 detection.** The same algorithm in a different structure (iterative against
  recursive) is best-effort. Program-dependence graphs or behavioural comparison may help
  later.
- **High-confidence verdicts are rare.** From phase 3 the delivery rule needs `high`
  confidence, and few actionable verdicts carried it in phase 0. Phase 1's logs measure the
  share before the prompt or the rule changes
  ([backlog](../../backlog.md#high-confidence-verdicts-are-rare)).
- **Verbatim copies judged `intentional`.** On `partial-v1` the judge called a copied block
  `intentional` in 7 of 30 cases. Sonnet 5.5 and Opus 5.5 both still do so on 3, so the
  prompt needs tightening, not the model
  ([backlog](../../backlog.md#verbatim-copies-judged-intentional)).
- **The size floor drops short duplicates.** Every E4 retrieval miss was a re-implementation
  shorter than five statements
  ([backlog](../../backlog.md#f4-drops-short-re-implementations)).
- **Latency.** Judge calls run one after another, and the model loads even when a diff has
  nothing to embed. The 1,800-second budget is interim: no caller has set one yet
  ([backlog](../../backlog.md#check-latency-git-model-load-and-batching)).
- **Scope left out of phase 0.** Incremental index updates, the full-repo sweep, per-function
  coverage, a real module map, and languages other than TypeScript.

The rollout runs in four phases, each with a gate:

1. **Report-only (next).** Run `config/v1.toml` live; log findings; deliver none. Gate:
   precision of at least 80% on a human-audited sample of 100 or more, recall holding on the
   re-implementation set, thresholds set.
2. **Revisit alignment.** If live findings show duplicate fragments inside larger functions,
   re-run E2 and E3 on logged pairs and enable alignment if it helps. Skipping this phase
   does not block phase 3.
3. **Deliver, same module only.** Entry needs 90% precision, a module map, and per-function
   coverage data, so findings on untested code are not delivered. Start with
   `reuse_existing`; enable `extract_shared` after the gate, since its proposed change edits
   code outside the diff.
4. **Full-repo sweep.** Cluster the codebase periodically to surface existing duplication,
   and enable `consolidate_cluster`.

Success in live use is measured by recall on the regression set at every configuration
change, audited precision, the share of delivered findings agents apply and keep, and the
re-split rate: refactors whose merged function is split apart again or reverted within eight
weeks. That last measure is the direct check on premature abstraction.

## 9. Conclusion

Phase 1 runs seven of the eight stages. Smith-Waterman alignment (stage 6) is built but
switched off, because in E2 it found fewer duplicates and localised them worse, with no gain
in precision. The table gives each step in the final configuration (`config/v1.toml`) and the
reason for it.

| Step | In phase 1 | Setting | Why |
| --- | --- | --- | --- |
| 1. Map diff to units | Yes | tree-sitter; functions and sub-blocks; only matches that overlap changed lines | Lines are a formatting unit; functions and blocks carry meaning. Old duplication is left to the sweep |
| 2. Filter and prepare | Yes | Floor of 5 statements (3 per sub-block); tests, generated and vendored code excluded; **original code**, not normalised | E1: normalising identifiers lost retrieval recall, and combining both representations did not beat original. The floor is v0's value, not yet tested |
| 3. Embed | Yes | **Qwen3-Embedding-0.6B**, run locally; **no whitening**, L2 normalisation only | E4: the only model with precision of 80% or more on both sets (0.861, 0.816). E1: whitening hurt Qwen3's ranking. Running locally keeps code on the machine |
| 4. Search | Yes | Top 10 neighbours in FAISS; self-matches excluded before ranking; **cut at cosine 0.65** | The sweep: 0.65 is the highest cut that keeps every hit on all three sets, and it removes 46–70% of judge calls |
| 5. Suppress and cache | Yes | Suppression list by normalised-code fingerprint; verdicts cached by exact code and config version | Stops a pair being raised again, and makes re-runs repeatable when the judge accepts no temperature setting |
| 6. Smith-Waterman alignment | **No** | Off; τ 0.7 and gaps 1.0 / 0.5 kept from E3 for a later re-test | E2: fewer hits on every set (26/22/21 against 28/27/23 of 30), ranges covering about 0.67–0.77 of duplicated lines against 0.90–1.0 from the judge, and no precision gain beyond noise |
| 7. LLM judge | Yes | **Claude Sonnet 5.5** over the `claude` CLI, prompt `p1`; the judge also returns the matched line ranges | The judge check: Opus 5.5 was about equal on 56 pairs, so the cheaper model stays. ADR-0007 clears both judge backends |
| 8. Merge and emit | Yes, **report-only** | Merge to the widest region; scope from the module fallback; **no verdict enabled**, so nothing reaches the agent | Precision has to be shown on a human-audited sample of 100 or more before any finding is delivered: 80% to stay in phase 1, 90% to enter phase 3 |

The common thread is precision first and the simpler arm. Each choice either matched or beat
its alternative on the re-implementation test, and where results tied the cheaper or simpler
option was taken. Alignment is the clearest case: the spec expected it to help with partial
clones, the measurements said it did not, so it waits for logged live pairs in phase 2 rather
than adding cost and losing hits now. The resulting pipeline is embedding search followed by
an LLM judge, run report-only until people have checked its precision.
