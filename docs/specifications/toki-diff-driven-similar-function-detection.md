# toki: Diff-Driven Similar-Function Detection — Specification & Solution

Nov 20, 2026 · @Gerhard Kessell-Haak

This spec was written for the Yotamake harness, where toki began, and carried that name in its title and file name until 2026-12-05. toki is now a tool of its own: the spec names no particular harness, and what it once asked of Yotamake it asks of whatever calls toki (see Purpose, and "Loop" in Findings and agent loop).

## Purpose

After a coding agent writes code, toki compares the diff against the whole codebase. It finds functions and algorithm fragments that duplicate existing code, and feeds structured findings back to the agent so it can reuse or consolidate before merge.

Coding agents tend to re-implement logic that already exists, because they rarely see the whole repository. Over time this erodes design hygiene: parallel helpers, near-duplicate algorithms and missed abstractions. This component closes that loop automatically at its caller's review stage, with no human triage in the normal path.

The *caller* is whatever runs toki: a harness that drives coding agents, or a single coding session. Its *review stage* is the point in its workflow, after the agent has written the code and before merge, where it runs the diff check. toki supplies the check and the findings; the caller owns the review stage, its time budget, the loop and the round limit (see "Loop" in Findings and agent loop).

## Scope and key decisions

The system runs after the agent writes code, on the diff, against the full codebase. It favours precision over recall, because a forced bad abstraction costs more than a missed duplicate. A finding states facts only; the calling agent decides what to do with each one, and does it, without asking the user ([ADR-0044](../decisions/0044-the-driving-model-decides-and-acts-on-findings-without-asking.md)).

| Decision | Chosen | Rejected | Reason |
| --- | --- | --- | --- |
| When to check | After the agent writes code, on the diff | Pre-write `find_similar` tool | Real code embeds better than intent; agents don't reliably call a check-first tool |
| Consumer | Coding agents, which decide each finding and act on it | Human reviewers | Goal is to assist agents; no person need review the findings (ADR-0044) |
| Unit of comparison | Functions and sub-blocks (AST) | Lines of code | Lines are a formatting unit, not a semantic one |
| Precision vs recall | Precision first | Recall first | A missed duplicate is cheap; a forced bad abstraction is expensive |
| Role of alignment | Optional second-stage reranker and localiser, enabled by experiment | Primary detector | Alignment wins on partial clones and explainability, not on raw algorithmic equivalence |

**Goals**

- Detect when a diff duplicates existing functions or algorithm fragments anywhere in the indexed repo (F4 sets what is indexed).
- Return findings that state facts an agent can check: where both units are, and a proof of copying or a cosine with the model that gave it.
- Let agents refactor safely, verified by tests, within defined scope limits.

**Non-goals**

- Proving semantic equivalence. True Type-4 detection (different code, same behaviour) is best-effort only.
- Detecting duplication outside the diff on every run. A separate periodic sweep covers that.
- Replacing human review of cross-module or public-API changes.

## Requirements

**Functional**

| ID | Requirement |
| --- | --- |
| F1 | Map every diff hunk to the new or modified functions it touches, and to sub-blocks (loops, conditional bodies) inside them. For a modified function, report a match only if its matched range overlaps the changed lines (a pair found by its embedding score has each unit's whole range, so it always does, N3); duplication that was already there is left to the periodic sweep (F11). |
| F2 | Maintain an index of the whole codebase at function and block level, brought up to date on each merge: every file is parsed again, and the vectors of unchanged code are reused. When hash proof is on, the index also holds the normalised hash of every statement run (see Findings, "Proven copy") that reaches the hash node floor, and keeps the functions under F4's floor that hold such a run as hash-only units, stored whole but with no vector ([ADR-0036](../decisions/0036-copies-are-proven-by-normalised-hash-and-search-has-no-statement-windows.md)). |
| F3 | Exclude the pre-change versions of modified functions from the candidate set, and functions deleted or moved in the same diff, so nothing matches itself. Apply the exclusion before ranking, so excluded functions do not take up top-k slots. Also compare new units within the diff against each other. |
| F4 | Filter noise: trivial functions (getters, setters, under about 5 statements), tests, generated and vendored code. Apply the filter to both diff units and the index, and set a minimum size for sub-blocks. The statement floor applies to the cosine path: when hash proof is on, a function under it that holds a statement run of at least the hash node floor (`hash_min_nodes`, whose value the [configuration reference](../reference/configuration.md#fields) gives) is kept as a hash-only unit, which only a hash can pair. |
| F5 | Choose the code representation for embedding and for alignment by measured, logged experiment (see Experiments): original code, normalised code (identifiers to placeholders, literals abstracted to their type), or both with combined scores. Pretrained models use identifier names as signal, so normalisation may help or hurt; the choice is not assumed. |
| F6 | Retrieve top-k nearest neighbours at both levels. Optionally rerank with local sequence alignment that returns matched line ranges. Alignment is optional: when it is disabled, a pair's ranges are its units' whole ranges (a proven pair's are its proof's), and the pipeline, guardrails and findings work unchanged. |
| F7 | Removed (2026-12-14): no LLM judge classifies pairs; the calling agent decides each finding ([ADR-0027](../decisions/0027-findings-are-facts-and-the-caller-decides.md)). |
| F8 | Emit findings as structured JSON that an agent can act on. |
| F9 | Merge overlapping findings: when a function and its sub-blocks match the same target, emit one finding for the widest matched region. |
| F10 | Keep a suppression list of pairs that must not be raised again: pairs a person decided to keep, and pairs whose refactor was reverted or failed tests twice. Key each entry by a fingerprint of both units' normalised code (identifiers and literals abstracted), so entries survive moves and renames. Also store both units' embeddings. A suppressed pair is raised again only when either unit's embedding drifts from its stored version past a configured threshold, i.e. it has changed materially. A proven pair's entry stores no embeddings: it is raised again when the hash no longer proves it, which is checked on every run. It is keyed by the fingerprint as any entry is, so it too survives moves and renames, except when the pair's two fingerprints are equal (two whole copies): then it is keyed on both units' location ids, since a key on that one fingerprint would cover every whole copy of the code, and it does not survive a move or rename. |
| F11 | Run a periodic full-repo sweep (clustering) to surface duplication already present. |
| F12 | Log every finding and its outcome: accepted, reverted, tests failed, suppressed, dropped by a guardrail (naming which one), or unresolved at the round limit. |
| F13 | Map tests to the functions they exercise (per-function coverage), so the Tests guardrail can check that every function a refactor touches is covered. Until coverage data exists, the agent looks for the tests itself, and says when none covers a function it changed (ADR-0044, decision 3). |
| F14 | Maintain a module map, so the facts a finding gives about where its units sit (the modules its company spans, whether both sides may import an existing unit) are computed, never judged. Until a module map exists, treat each top-level source directory as a module. |

**Non-functional**

| ID | Requirement |
| --- | --- |
| N1 | Precision first. A finding is a fact (a proof of copying, or a cosine at or above the cut), and the calling agent decides each one by evidence from the repository and acts on its decision without asking the user (ADR-0044, decision 1); the cut is set to lose no real copy, not to filter ([ADR-0035](../decisions/0035-findings-are-facts-and-the-caller-decides-each-one.md), decision 10). The targets apply to the agent's decisions: at least 80% of its `reuse` and `extract` decisions right in an audited sample of 100 or more, and at least 90% as the goal. They measure the agent's decisions after the fact and are no condition of acting on them (ADR-0044, decision 8). An audit is a person's, an agent panel's (two blind judges and an adjudicator, on the most capable generally available model when it runs), or both ([ADR-0041](../decisions/0041-precision-audits-by-a-person-or-an-agent-panel.md), decisions 1 and 2); a panel's audit needs no person to read the sample, and lists the high-risk items it judged right for a person to read (ADR-0041, decision 2). Both are provisional targets. |
| N2 | Diff check completes within the time budget of the caller's review stage. Alignment runs only on the shortlist, as it costs O(n×m) per pair. |
| N3 | Every finding is explainable by its facts: both units' locations, and its proof or its cosine and embedding model. Its matched ranges come from alignment when it is enabled, from the proof for a proven pair, and otherwise are each unit's whole range. |
| N4 | Versioned configuration: embedding model and any task instruction put in front of each text it embeds, code representation, vector post-processing (the mean-centring or whitening transform), thresholds, alignment match offset and gap penalties. The post-processing transform is fitted once per configuration version and refitted only in a new version, since refitting moves every vector and threshold. The configuration version is named once per run, and pins the embedding instruction behind every cosine. |
| N5 | No source code leaves the machine except to a service the person running toki has named, and toki says where before it sends any; with the shipped settings nothing leaves ([ADR-0034](../decisions/0034-code-goes-only-where-the-person-running-it-names.md), decisions 1, 4 and 5). The diff check and the sweep send no code to an LLM (ADR-0034, decision 2). |
| N6 | Fail open: if the check errors or exceeds its time budget, the caller's review stage proceeds and the failure is logged. |

## Solution architecture

A retrieval pipeline: cheap embedding search and an exact hash of statement runs find candidates across the codebase, optional alignment localises them, and the calling agent decides which matter. Stage 7, an LLM judge, was removed on 2026-12-14 ([ADR-0027](../decisions/0027-findings-are-facts-and-the-caller-decides.md)); the stages keep their numbers.

*[Diagram: diff-check pipeline, agent loop — see the original doc. The diagram shows 7 stages, predates the suppression-check and merge stages, and still shows the judge.]*

Every finding returns to the calling agent, which decides each one and acts on it (see Findings); the calling harness or session repeats the loop until the diff is clean or its round limit is reached.

1. **Map diff to units.** Use tree-sitter to find each new or modified function touched by the diff, plus sub-blocks inside it (loops, conditional bodies). Record the changed line ranges, and identify functions deleted or moved by the diff.
2. **Filter and prepare.** Drop trivial functions, tests and generated code. Produce the code representation chosen by experiment (F5): original, normalised, or both. When hash proof is on, normalise and hash before filtering: every statement run is hashed, and a function under F4's floor with a run that reaches the hash node floor is kept as a hash-only unit, which stage 3 does not embed.
3. **Embed.** Embed each unit with a pretrained code model (e.g. UniXcoder), plus cheap structural features (nesting depth, loop count, calls made). Units longer than the model's input limit are embedded block by block, never truncated; the function-level vector is the mean of its block vectors. Apply the versioned mean-centring or whitening transform (N4) to counter cosine inflation.
4. **Nearest-neighbour search with exclusions.** Search the codebase index (FAISS, or sqlite-vec for small repos), updated on each merge, for top-k candidates at function and block level. Pre-change versions of modified functions, and functions deleted or moved in the diff, are filtered out before ranking. Use filtered search, or fetch more than k and drop excluded entries. Also search the diff's own new units against each other. When hash proof is on, also look up each diff run that reaches the hash node floor: a run whose normalised hash equals an indexed run's, or another diff function's, pairs the two functions it sits in whatever their cosine (a proven pair). The exclusions above apply to its unit and its function, and two diff functions in the same file whose lines overlap never pair. Runs pair across levels (a sub-block's run with a function's); the pair is always function to function, and equal runs between the same two functions make one pair. Per diff function, take one function from each bucket (the functions whose runs share a hash): an indexed function before another diff function, so the existing original is named rather than a second new copy; then the one in the same module, then the one sharing the most directories, then by path; then make at most 3 hash pairs for that function, largest run first (a function can also be the match of other diff functions' pairs, so it can be in more than 3; so hash findings stay bounded by 3 times the number of diff functions). A modified function whose base version already had the same hash match is not paired by hash (F1). A hash pair and a cosine pair of the same two units are one pair, proven.
5. **Suppression check.** Drop pairs on the suppression list (F10; a proven pair of two whole copies matches only an entry for its own two locations).
6. **Alignment rerank (optional).** Smith-Waterman local alignment over the two sequences of node vectors. The match score is cosine similarity minus a calibrated offset τ, so weakly similar pairs score negative and the alignment stays local; without the offset, cosine is positive for almost every pair and the alignment spans both units end to end. τ and the gap penalties are set by experiment E3, on whitened vectors. The raw score is normalised to 0–1 by dividing by the shorter unit's self-alignment score. Returns the normalised score and matched line ranges. Runs on the shortlist only, and not on a proven pair, whose ranges are the proof's.
7. **LLM judge.** Removed ([ADR-0035](../decisions/0035-findings-are-facts-and-the-caller-decides-each-one.md), decision 1). No model classifies a pair; the calling agent decides each finding.
8. **Merge and emit.** Drop matches in modified functions whose matched range does not overlap the changed lines (F1; a pair found by its embedding score has its units' whole ranges, so only a proven pair can be dropped). Merge overlapping findings into one per widest region (F9); when several pairs could stand for the region, a proven pair comes first, then the widest, then the highest embedding score. Add the facts the module map gives (F14), and write the findings as JSON.

## Findings and agent loop

Each finding is one JSON object.

**Proven copy.** A pair whose code an equal hash proves copied, found when hash proof is on ([ADR-0036](../decisions/0036-copies-are-proven-by-normalised-hash-and-search-has-no-statement-windows.md)). A *statement run* is `RUN_LENGTH` consecutive statements, at stride 1, of a function's or a sub-block's own statements; its size is the named nodes of those statements, and the hash node floor is `hash_min_nodes` (their values, and the experiments that chose them, are in the [pipeline reference](../reference/diff-check-pipeline.md) and the [configuration reference](../reference/configuration.md#fields); ADR-0036, decision 12). A run's hash is the fingerprint of its normalised tokens (identifiers numbered by first use within the run, literals by type, comments and layout dropped). Two runs of at least the floor with the same hash prove their two functions a copy. The proof is `verbatim` when the runs' token texts are also equal, else `renamed`. A proof shows copying, not that the copy is worth acting on, so the calling agent still decides it. Avoid "exact match", which does not say which of the two is meant.

**Who decides.** Every finding is shown to the calling agent ([ADR-0044](../decisions/0044-the-driving-model-decides-and-acts-on-findings-without-asking.md), decision 1), which decides each one with the repository at hand: reuse the existing code, extract one implementation both can use, or keep both. Whether to make the change, and whether to ask anyone first, is its own judgement; the user's instructions and the repository's own rules on changes still hold (ADR-0044, decision 3). There is no verdict, delivery rule or escalation: until 2026-12-14 an LLM judge classified each pair, and a delivery rule over its verdict, its confidence and the computed scope marked what an agent might act on alone; both were removed, since the agent already checked every verdict against the repository ([ADR-0027](../decisions/0027-findings-are-facts-and-the-caller-decides.md)). Until 2026-12-26 every change waited for the user's yes; ADR-0044 dropped it.

toki computes no family of copies. The calling agent, reading the findings, may make one abstraction for a family of copies they point at, with evidence (ADR-0044, decision 2; ADR-0035, decision 7).

Illustrative schema (field names to be confirmed in build):

```json
{
  "finding_id": "f-0123456789abcdef",
  "kind": "cosine",
  "new_unit": {"file": "src/import/rows.ts", "symbol": "parseRows", "lines": [40, 72], "level": "function"},
  "match_unit": {"file": "src/import/csv.ts", "symbol": "readTable", "lines": [12, 58], "level": "function"},
  "new_base": {"file": "src/import/rows.ts", "lines": [31, 60], "symbol": "parseRows"},
  "match_base": {"file": "src/import/csv.ts", "lines": [12, 58], "symbol": "readTable"},
  "matched_ranges": [{"new": [40, 72], "match": [12, 58]}],
  "scores": {"embedding_cosine": 0.91, "alignment": null},
  "embedding_model": "Qwen/Qwen3-Embedding-0.6B",
  "proof": null,
  "company": {"basis": "hits", "count": 1, "at_least": false, "files": 1, "modules": 1, "run": null, "members": [...], "more": 0},
  "existing": null
}
```

`kind` is `cosine` for a pair found by its embedding score and `proof` for a proven copy. The run that holds the findings names its base commit and configuration version once. `new_base` and `match_base` say where each unit is in that base commit, and the symbol of the base unit there (`null` when every line of it is new); every other line number in a finding is the checked tree's. When alignment is disabled, `scores.alignment` is `null` and a cosine finding's `matched_ranges` are its two units' whole ranges. `proof` is `null` for a pair found by its embedding score alone. For a proven copy it is `{"form": "verbatim", "bucket": 3}` or with `"renamed"`, where `bucket` is the number of functions, other than the diff function, whose runs share the hash the pair was taken from (the largest such bucket when equal runs merged); its `matched_ranges` are the equal runs' lines, one range a stretch (a stretch whose new-side lines lie inside another kept range's is left out, the stretch holding the largest run always kept), and `scores.embedding_cosine` is `null` when either unit is hash-only. `company` is the pair's company, a fact for the reader: the other units that match what the pair shares. For a proven copy (`"basis": "run"`) its members are the functions `bucket` counts and `run` the run they share; for a pair found by its embedding score (`"basis": "hits"`) they are the diff unit's other search hits at or above the threshold, and since search keeps only the top k, `at_least` marks a count that filled it. `files` and `modules` count where the members are, and `members` lists at most eight. `existing`, a fact too, is a unit near both sides that both may import, which may already do the pair's common job, with its scores and whether the module map allows the import (`allowed` or `unknown`); `null` when there is none. The [pipeline reference](../reference/diff-check-pipeline.md#findings-schema) owns the fields. A finding has no verdict, confidence, proposed change, reasoning or scope. The schema holds one match; toki reports no family of matches (ADR-0035, decision 7).

**Loop (run by the calling harness or session)**

The calling harness or session owns the loop and its round limit. This component supplies the diff check and the findings at each round.

1. Agent writes code; the caller runs the diff check.
2. Every finding goes to the agent, which decides each one, with the rules in the Guardrails section.
3. The agent makes the changes its decisions call for; tests run.
4. Check re-runs on the new diff.
5. Stop when the agent has decided every finding and no change is left to make, or after N rounds (start with N = 2). Remaining findings are logged with the outcome `unresolved`.

## Guardrails

**Before acting.** The agent chooses `reuse` or `extract` only on evidence, and keep is the default (see Findings, "Who decides"). It needs no one's yes (ADR-0044).

**After acting.** A refactor is kept only when all of these hold; otherwise it is reverted and logged with the guardrail that failed.

- **Tests pass.** The full relevant test suite passes. Its tests should cover every function the refactor touches (F13); where none covers one, the refactor may stay, and the agent says so in its report (ADR-0044, decision 3).
- **Small diff.** The refactor diff stays under a size limit, once one is set.

**Always.**

- **No loops.** Suppressed pairs are never re-raised (F10). A pair whose refactor is reverted or fails tests twice is added to the suppression list automatically.
- **Round limit.** At most N refactor rounds per diff, enforced by the calling harness or session.

The main risk these guard against is premature abstraction: merging functions that look alike but will change for different reasons.

## Evaluation and rollout

First build a rough end-to-end prototype of every stage, including alignment, and benchmark it offline. Then roll out in phases, live, in report-only mode first, using the configuration the measurements support. Agents were to act only once findings proved precise; since 2026-12-26 they act on their own decisions in every phase ([ADR-0044](../decisions/0044-the-driving-model-decides-and-acts-on-findings-without-asking.md)), and the audits measure those decisions after the fact.

**Phase 0: prototype and benchmark (offline)**

Build all eight stages quickly, without production hardening, and run the experiments below. The results set the phase 1 configuration: code representation (F5), embedding model, whether alignment is enabled, τ and the gap penalties, and starting thresholds.

**Main gate: the re-implementation test.** Re-implementing logic the agent never saw is the problem this component exists to solve, so this test is the primary pass/fail gate. Have an agent re-implement at least 100 existing functions from the target repo without seeing them. Spread them across modules, sizes and kinds of logic. Then measure:

- recall: the share of re-implementations the pipeline flags against the right original;
- precision: the share of flags that point at the right original;
- localisation: whether the matched ranges cover the duplicated logic.

With 100 or more functions, a recall estimate is accurate to about ±10 points. Keep the seeded functions as a fixed regression set and re-run them whenever the configuration changes.

**Supporting benchmarks.** POJ-104 (whole-program student solutions in C/C++, useful as a sanity check but unlike the target codebase) and a synthetic partial-clone set (known clones embedded inside unrelated code).

**Experiments**

Every experiment is measured and logged. Each one records:

- the question and the arms compared;
- the dataset and its snapshot (commit, seed set version);
- the full configuration (versioned as in N4);
- the metrics above, per arm;
- the decision taken and why.

Logs are append-only and kept with the config history, so any production setting can be traced to the experiment that chose it.

| Experiment | Arms | Decides |
| --- | --- | --- |
| E1: code representation | Original code; normalised code; both with combined scores. Run for embedding and for alignment separately. | F5, stage 2 |
| E2: alignment value | (a) pooled embedding + cosine; (b) adds Smith-Waterman rerank | Whether stage 6 is enabled at phase 1 |
| E3: alignment calibration | Grid over τ and gap penalties, after whitening | τ, gap penalties, alignment threshold |
| E4: embedding model | UniXcoder and other candidate code embedding models, zero-shot; long units embedded block by block (stage 3) | Embedding model |

Decision rules, written down before running:

- E1: pick the arm with the highest recall on the re-implementation test at the precision target (N1). Prefer the simpler arm if the gap is under 5 points.
- E2: enable alignment if (b) improves precision or localisation on the re-implementation test or the partial-clone set. Otherwise leave it disabled and re-test in phase 2 against logged live pairs.
- E3: choose settings that keep alignments local (matched ranges well short of the whole unit on non-clones) and maximise precision.
- E4: pick the best recall at the precision target, subject to approval (N5).

**Live rollout**

1. **Report-only.** Run the configuration chosen in phase 0. Findings are logged, and toki changes nothing; the agent that reads them may act (ADR-0044).
   - Gate: the agent's decisions meet the 80% target (N1) on an audited sample (a person's or an agent panel's, or both, ADR-0041); recall on the re-implementation set holds up; thresholds set.
2. **Revisit alignment.** If alignment is disabled and live findings show partial overlaps (duplicate fragments inside larger functions), re-run E2 and E3 on logged pairs and enable it if it helps.
   - Gate: alignment improves precision or localisation on logged pairs. Skipping this phase does not block phase 3.
3. **Agent acts, with every guardrail.** Agents already act on their decisions, reuse and extract both, in any module (ADR-0044); this phase no longer has entry conditions. What it adds is what the guardrails still lack: coverage data (F13), a refactor size limit and an enforced round limit. Audit a sample of applied refactors weekly during this phase (a person's or an agent panel's audit, ADR-0041).
   - Gate: low revert rate, few test failures from refactors, few re-splits (see Success measures).
4. **Full-repo sweep.** Schedule periodic clustering to surface existing duplication. The clusters carry no verdict: its reader decides each group and acts on it as the check's findings are decided (ADR-0044, decision 7).

**Success measures (live)**

- Recall on the re-implementation regression set, re-run on every configuration change.
- Share of actionable findings that agents apply and keep (not reverted).
- Test-failure rate of refactors.
- Re-split rate: share of applied refactors whose merged function is later split apart again, or reverted, within 8 weeks. This is the direct measure of premature abstraction; passing tests and a kept change do not rule it out.
- Share of findings an audit finds are not a copy or re-write (false positives). A person's `not-copy` answers add to it, but no one is asked for them (ADR-0044, decision 4).
- Decision accuracy: a person or an agent panel (ADR-0041) audits a random sample of the agent's `reuse`, `extract` and `keep` decisions each month (weekly during phase 3).
- Trend in duplicate clusters found by the full-repo sweep.

## Glossary

The words toki uses with a person: in its output, its help, the texts it ships and the docs a
newcomer reads first (`README.md`, the public site, the user guides). The rest of this spec,
the reference docs, the ADRs and the code keep the developers' words, given after each entry
where they differ (unit, sub-block, base, embedder).

- **Main branch:** the branch your work is compared with. _Avoid:_ base branch.
- **The commit your work is compared with:** where your branch left the main branch (git's
  merge base); `toki check` names it on its `compared with` line. Developers' word: base.
  _Avoid:_ base commit, merge base.
- **Index:** toki's record of every function and block of one commit, made once for that
  commit and kept in the home; making one takes minutes. _Avoid:_ build, base index.
- **Home:** the folder, outside the repository, where toki keeps indexes and saved runs.
  _Avoid:_ data home, home directory, data folder.
- **Saved run:** what one `toki check` saved in the home. _Avoid:_ run, for an index or a
  sweep.
- **Finding:** a pair `toki check` shows: new code, and the code it resembles.
- **Function or block:** what toki compares: a named function, or a loop or conditional body
  inside one. Developers' words: unit, sub-block. _Avoid:_ piece, code unit.
- **Shipped config:** a config that comes with toki, such as `v6`. _Avoid:_ preset.
- **The section:** the `## Duplicate check (toki)` text in `CLAUDE.md` or `AGENTS.md` that
  makes a repository's coding sessions run `toki check`. _Avoid:_ the instructions, agent
  instructions.
- **The rules:** what `toki check` prints after its findings: how to decide and record each
  one. _Avoid:_ decision protocol.
- **Embedding model:** the model that turns code into vectors. Developers' word: embedder.
- **Cut:** the cosine a pair must reach to be shown (`embedding_threshold`). _Avoid:_
  cutoff, threshold; "cut" for making a config.
- **Proven copy:** a pair whose statements are equal once names and values are set aside.
  _Avoid:_ proven duplicate.
- **Branch:** what `toki history` counts, one per branch its saved runs checked. _Avoid:_
  session, which is a coding session.

## Risks and open questions

| Risk | Mitigation |
| --- | --- |
| Premature abstraction: agents merge code that will diverge | The agent's evidence rules (same job, a change one side needed; keep both by default), tests after each change, audits of its decisions against N1's targets, re-split rate tracking |
| Weak Type-4 detection: same algorithm, different structure (iterative vs recursive) | Accepted as a limit; consider PDG/GNN or behavioural (I/O) comparison later |
| Node-level embeddings are poorly calibrated: raw cosine high for most pairs | Whiten vectors; subtract a calibrated offset τ in the alignment score (E3); calibrate thresholds on logged data |
| Independent re-implementations look structurally different from the original, so recall on the core use case may be low | Re-implementation test (100+ functions) is the main gate and a standing regression set |
| Zero-shot embedding quality is lower than published fine-tuned results | Compare models zero-shot on the target repo (E4); consider fine-tuning only if no candidate meets the gate |
| Self-matches flood results | Exclude pre-change, deleted and moved versions before ranking (F3, stage 4) |
| Edits to old functions surface old duplication | Report only matches that overlap changed lines (F1); a cosine match counts its whole units, so it is reported on any edit to the function, and the agent judges whether the likeness predates the diff |
| Duplication outside the diff stays invisible | Periodic full-repo sweep (F11) |
| Cost and latency of alignment | Run only on the top-k shortlist |

**Open questions**

- Which language(s) must toki cover? This decides the tree-sitter grammars and embedding model.
- How does the calling harness or session pass findings to the agent (MCP tool, CLI, file)?
- Which embedding model is approved for this code?
- What time budget per diff does a caller's review stage give the check?
- Which commit does the index reflect when a diff is checked (branch base or current main), and who consumes sweep findings (F11)?
- How are per-node vectors for alignment derived from the embedding model (e.g. pooled token embeddings per AST node)? Answered in phase 0.
- What drift threshold counts as "changed materially" for suppression (F10)? Set from logged data in phase 1.
- Where does per-function coverage data (F13) and the module map (F14) come from in the target repo? The module map: from the repository's workspace manifests and an override file ([ADR-0038](../decisions/0038-a-module-map-from-the-repositorys-declarations-gives-stage-8-facts.md)); coverage is still open.

**Background research**

The field is code clone detection (Types 1–4). Relevant prior work:

- AST path embeddings: [code2vec](https://arxiv.org/abs/1803.09473) (Alon et al., POPL 2019).
- PDG + graph neural network for functional similarity: [HOLMES](https://arxiv.org/abs/2011.11228) (Mehrotra et al., arXiv 2020).
- Lexical + dependence embeddings: [GraphCode2Vec](https://www.arxiv.org/pdf/2112.01218) (Ma et al., arXiv 2021).
- Semantic graphs for Type-4 clones: [SEED](https://www.arxiv.org/pdf/2109.12079).
- Multi-graph (AST, CFG, DFG): [MAGNET](https://arxiv.org/html/2510.24241v1) (2025).
- Generalisation check on ASTNN, GMN, CodeBERT: [Pinku et al.](https://arxiv.org/html/2412.14739v1) (ICSME 2024).
- Smith-Waterman on tokens and bytecode: [gapped clones](https://ieeexplore.ieee.org/document/6613837) (2013), [Yu et al.](https://doaj.org/article/2d0e5922688f4ac3b9965333ffae2f9e) (IEEE Access 2019), [Nichols et al.](https://hardekbc.github.io/files/nichols19syntax.pdf) (2019, configurable feature similarity). The first two links were not verifiable by automated fetch; check by hand.

Gap: no work found that aligns learned per-node embeddings with cosine-scored Smith-Waterman. Based on a limited search; not proof that none exists. Optimal transport over node embeddings is a possible alternative to Smith-Waterman for stage 6; it is not part of the current design.
