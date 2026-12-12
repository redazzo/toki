# toki: Diff-Driven Similar-Function Detection — Specification & Solution

Nov 20, 2026 · @Gerhard Kessell-Haak

This spec was written for the Yotamake harness, where toki began, and carried that name in its title and file name until 2026-12-05. toki is now a tool of its own: the spec names no particular harness, and what it once asked of Yotamake it asks of whatever calls toki (see Purpose, and "Loop" in Findings and agent loop).

## Purpose

After a coding agent writes code, toki compares the diff against the whole codebase. It finds functions and algorithm fragments that duplicate existing code, and feeds structured findings back to the agent so it can reuse or consolidate before merge.

Coding agents tend to re-implement logic that already exists, because they rarely see the whole repository. Over time this erodes design hygiene: parallel helpers, near-duplicate algorithms and missed abstractions. This component closes that loop automatically at its caller's review stage, with no human triage in the normal path.

The *caller* is whatever runs toki: a harness that drives coding agents, or a single coding session. Its *review stage* is the point in its workflow, after the agent has written the code and before merge, where it runs the diff check. toki supplies the check and the findings; the caller owns the review stage, its time budget, the loop and the round limit (see "Loop" in Findings and agent loop).

## Scope and key decisions

The system runs after the agent writes code, on the diff, against the full codebase. It favours precision over recall, because agents act on every finding passed to them.

| Decision | Chosen | Rejected | Reason |
| --- | --- | --- | --- |
| When to check | After the agent writes code, on the diff | Pre-write `find_similar` tool | Real code embeds better than intent; agents don't reliably call a check-first tool |
| Consumer | Coding agents (automated loop) | Human reviewers | Goal is to assist agents; humans see only escalations |
| Unit of comparison | Functions and sub-blocks (AST) | Lines of code | Lines are a formatting unit, not a semantic one |
| Precision vs recall | Precision first | Recall first | A missed duplicate is cheap; a forced bad abstraction is expensive |
| Role of alignment | Optional second-stage reranker and localiser, enabled by experiment | Primary detector | Alignment wins on partial clones and explainability, not on raw algorithmic equivalence |

**Goals**

- Detect when a diff duplicates existing functions or algorithm fragments anywhere in the indexed repo (F4 sets what is indexed).
- Return machine-actionable findings with locations, a verdict and a proposed abstraction.
- Let agents refactor safely, verified by tests, within defined scope limits.

**Non-goals**

- Proving semantic equivalence. True Type-4 detection (different code, same behaviour) is best-effort only.
- Detecting duplication outside the diff on every run. A separate periodic sweep covers that.
- Replacing human review of cross-module or public-API changes.

## Requirements

**Functional**

| ID | Requirement |
| --- | --- |
| F1 | Map every diff hunk to the new or modified functions it touches, and to sub-blocks (loops, conditional bodies) inside them. For a modified function, report a match only if its matched range overlaps the changed lines (an `intentional` match with no range counts the whole of both units, N3); duplication that was already there is left to the periodic sweep (F11). |
| F2 | Maintain an index of the whole codebase at function and block level, brought up to date on each merge: every file is parsed again, and the vectors of unchanged code are reused. When hash proof is on, the index also holds the normalised hash of every statement run (see Findings, "Proven copy") that reaches the hash node floor, and keeps the functions under F4's floor that hold such a run as hash-only units, stored whole but with no vector ([ADR-0017](../decisions/0017-prove-copies-by-normalised-hash.md)). |
| F3 | Exclude the pre-change versions of modified functions from the candidate set, and functions deleted or moved in the same diff, so nothing matches itself. Apply the exclusion before ranking, so excluded functions do not take up top-k slots. Also compare new units within the diff against each other. |
| F4 | Filter noise: trivial functions (getters, setters, under about 5 statements), tests, generated and vendored code. Apply the filter to both diff units and the index, and set a minimum size for sub-blocks. The statement floor applies to the cosine path: when hash proof is on, a function under it that holds a statement run of at least the hash node floor (30 named nodes) is kept as a hash-only unit, which only a hash can pair. |
| F5 | Choose the code representation for embedding and for alignment by measured, logged experiment (see Experiments): original code, normalised code (identifiers to placeholders, literals abstracted to their type), or both with combined scores. Pretrained models use identifier names as signal, so normalisation may help or hurt; the choice is not assumed. |
| F6 | Retrieve top-k nearest neighbours at both levels. Optionally rerank with local sequence alignment that returns matched line ranges. Alignment is optional: when it is disabled, the judge returns the matched ranges and the pipeline, guardrails and findings work unchanged. |
| F7 | Classify each surviving pair with an LLM judge into a fixed verdict set. |
| F8 | Emit findings as structured JSON that an agent can act on. |
| F9 | Merge overlapping findings: when a function and its sub-blocks match the same target, emit one finding for the widest matched region. |
| F10 | Keep a suppression list of pairs that must not be raised again: pairs judged `intentional`, and pairs whose refactor was reverted or failed tests twice. Key each entry by a fingerprint of both units' normalised code (identifiers and literals abstracted), so entries survive moves and renames. Also store both units' embeddings. A suppressed pair is raised again only when either unit's embedding drifts from its stored version past a configured threshold, i.e. it has changed materially. A proven pair's entry stores no embeddings: it is raised again when the hash no longer proves it, which is checked on every run. It is keyed by the fingerprint as any entry is, so it too survives moves and renames, except when the pair's two fingerprints are equal (two whole copies): then it is keyed on both units' location ids, since a key on that one fingerprint would cover every whole copy of the code, and it does not survive a move or rename. |
| F11 | Run a periodic full-repo sweep (clustering) to surface duplication already present. |
| F12 | Log every finding and its outcome: accepted, reverted, tests failed, suppressed, escalated, dropped by a guardrail (naming which one), or unresolved at the round limit. |
| F13 | Map tests to the functions they exercise (per-function coverage), so the Tests guardrail can check that every function a refactor touches is covered. Until coverage data exists, treat all findings as report-only. |
| F14 | Maintain a module map and the public/private (export) status of each function, so scope is computed rather than judged. Until a module map exists, treat each top-level source directory as a module. |

**Non-functional**

| ID | Requirement |
| --- | --- |
| N1 | Precision first. Report-only findings: at least 80% judged correct in a human-audited sample of 100 or more. Before agents may act (phase 3): at least 90%. Both are provisional targets, confirmed during the report-only phase. |
| N2 | Diff check completes within the time budget of the caller's review stage. Alignment runs only on the shortlist, as it costs O(n×m) per pair. |
| N3 | Every finding is explainable: matched line ranges plus the judge's reasoning. Ranges come from alignment when it is enabled, otherwise from the judge; judge-supplied ranges are checked to lie within both units, and the finding is dropped if they do not. An `intentional` finding may have no ranges when the judge supplies them; it then rests on the reasoning alone, and on a modified unit F1 counts the whole of both units as its range ([ADR-0024](../decisions/0024-intentional-pair-without-ranges-passes-f1-on-its-units.md)). |
| N4 | Versioned configuration: embedding model and any task instruction put in front of each text it embeds, code representation, vector post-processing (the mean-centring or whitening transform), thresholds, alignment match offset and gap penalties, prompt version. The post-processing transform is fitted once per configuration version and refitted only in a new version, since refitting moves every vector and threshold. The judge sends no sampling parameters (the API rejected `temperature` for the judge's model as of version 2026-10-21), and its output can differ between calls; repeatability comes from caching verdicts by an ordered key of both units' exact code and places (file, symbol and level; new unit first), configuration version and the judge's identity (prompt version, backend, model, effort, and whether alignment or the judge supplies the matched ranges), so a judge setting changed without a new version is not served verdicts another judge gave. Unlike the order-free pair fingerprint of F10, the key depends on direction and layout, since a verdict's proposed change names which unit to change and its matched ranges count lines. |
| N5 | No source code leaves the approved environment unless the chosen embedding and LLM services are cleared for it. |
| N6 | Fail open: if the check errors or exceeds its time budget, the caller's review stage proceeds and the failure is logged. |

## Solution architecture

A two-stage retrieval pipeline: cheap embedding search finds candidates across the codebase, then optional alignment and an LLM judge decide which matter.

*[Diagram: diff-check pipeline, agent loop — see the original doc. The diagram shows 7 stages and predates the suppression-check and merge stages.]*

Only findings that pass the delivery rule (see Findings) return to the agent to act on; the calling harness or session repeats the loop until the diff is clean or its round limit is reached.

1. **Map diff to units.** Use tree-sitter to find each new or modified function touched by the diff, plus sub-blocks inside it (loops, conditional bodies). Record the changed line ranges, and identify functions deleted or moved by the diff.
2. **Filter and prepare.** Drop trivial functions, tests and generated code. Produce the code representation chosen by experiment (F5): original, normalised, or both. When hash proof is on, normalise and hash before filtering: every statement run is hashed, and a function under F4's floor with a run that reaches the hash node floor is kept as a hash-only unit, which stage 3 does not embed.
3. **Embed.** Embed each unit with a pretrained code model (e.g. UniXcoder), plus cheap structural features (nesting depth, loop count, calls made). Units longer than the model's input limit are embedded block by block, never truncated; the function-level vector is the mean of its block vectors. Apply the versioned mean-centring or whitening transform (N4) to counter cosine inflation.
4. **Nearest-neighbour search with exclusions.** Search the codebase index (FAISS, or sqlite-vec for small repos), updated on each merge, for top-k candidates at function and block level. Pre-change versions of modified functions, and functions deleted or moved in the diff, are filtered out before ranking. Use filtered search, or fetch more than k and drop excluded entries. Also search the diff's own new units against each other. When hash proof is on, also look up each diff run that reaches the hash node floor: a run whose normalised hash equals an indexed run's, or another diff function's, pairs the two functions it sits in whatever their cosine (a proven pair). The exclusions above apply to its unit and its function, and two diff functions in the same file whose lines overlap never pair. Runs pair across levels (a sub-block's run with a function's); the pair is always function to function, and equal runs between the same two functions make one pair. Per diff function, take one function from each bucket (the functions whose runs share a hash): an indexed function before another diff function, so the existing original is named rather than a second new copy; then the one in the same module, then the one sharing the most directories, then by path; then make at most 3 hash pairs for that function, largest run first (a function can also be the match of other diff functions' pairs, so it can be in more than 3; judge calls stay bounded by 3 times the number of diff functions). A modified function whose base version already had the same hash match is not paired by hash (F1). A hash pair and a cosine pair of the same two units are one pair, proven.
5. **Suppression and cache check.** Drop pairs on the suppression list (F10; a proven pair of two whole copies matches only an entry for its own two locations). Reuse cached verdicts for pairs already judged under the current configuration version and judge (N4).
6. **Alignment rerank (optional).** Smith-Waterman local alignment over the two sequences of node vectors. The match score is cosine similarity minus a calibrated offset τ, so weakly similar pairs score negative and the alignment stays local; without the offset, cosine is positive for almost every pair and the alignment spans both units end to end. τ and the gap penalties are set by experiment E3, on whitened vectors. The raw score is normalised to 0–1 by dividing by the shorter unit's self-alignment score. Returns the normalised score and matched line ranges. Runs on the shortlist only, and not on a proven pair, whose ranges are the proof's.
7. **LLM judge.** Classify each pair into a fixed verdict and propose the change (see Findings). When alignment is disabled, the judge also returns the matched line ranges, except for a proven pair: its request states the proof and asks for no ranges (see Findings, "Telling the judge the proof").
8. **Merge and emit.** Drop matches in modified functions whose matched range does not overlap the changed lines (F1; an `intentional` match with no range counts the whole of both units, N3). Merge overlapping findings into one per widest region (F9); when several pairs could stand for the region, a proven pair comes first, then the widest, then the highest embedding score. Compute scope from the module map (F14), apply the delivery rule, and write the findings as JSON.

## Findings and agent loop

Each finding is one JSON object.

**Proven copy.** A pair whose code an equal hash proves copied, found when hash proof is on ([ADR-0017](../decisions/0017-prove-copies-by-normalised-hash.md)). A *statement run* is 4 consecutive statements, at stride 1, of a function's or a sub-block's own statements; its size is the named nodes of those statements, and the hash node floor is 30. A run's hash is the fingerprint of its normalised tokens (identifiers numbered by first use within the run, literals by type, comments and layout dropped). Two runs of at least the floor with the same hash prove their two functions a copy. The proof is `verbatim` when the runs' token texts are also equal, else `renamed`. A proof shows copying, not that the copy is worth acting on, so a proven pair is still judged. Avoid "exact match", which does not say which of the two is meant.

**Delivery rule.** A finding reaches the agent to act on only when all of these hold:

- its verdict is actionable and enabled in the current rollout phase;
- it is above the tuned embedding score, and above the tuned alignment score when alignment is enabled (thresholds are tuned separately for each configuration); a proven pair meets this condition by its proof, whatever its scores;
- judge confidence is `high`;
- scope is `same_module` and no public API changes, as computed by the system from the module map and export status (F14), not by the judge or the agent;
- acting needs no dependency the module map forbids (the `dependency` condition: only a module rule written by hand forbids one; [ADR-0012](../decisions/0012-module-map-from-repository-declarations.md)).

Findings that fail only the scope condition are escalated to a human by the system. All other findings are logged, including a cross-module finding that would break a dependency rule. This is the only place the rule is defined; the Guardrails section refers to it. The rule governs what an agent may act on by itself. A report-only run may show the invoking LLM every finding except `not_similar`; it reports what it would do and changes nothing for a finding without the user's yes ([ADR-0024](../decisions/0024-intentional-pair-without-ranges-passes-f1-on-its-units.md)).

| Verdict | Meaning | Agent action | Enabled from |
| --- | --- | --- | --- |
| `reuse_existing` | New code duplicates an existing function | Replace new code with a call to the existing one | Phase 3 |
| `extract_shared` | Both copies should move to a common helper | Extract helper, update both functions to call it | After the phase 3 gate |
| `consolidate_cluster` | Diff joins an existing group of near-duplicates | None from the judge: reserved | Never (reserved; ADR-0025) |
| `intentional` | Similar on purpose (e.g. will diverge) | None; add to suppression list | Always (not actionable) |
| `not_similar` | False positive | None; log for threshold tuning | Always (not actionable) |

No judge's verdict set includes `consolidate_cluster`: the verdict stays reserved, and no prompt asks a judge which abstraction a group calls for. Instead, `toki check` tells the calling agent the family a shown finding belongs to as facts (members by mirrored path and by co-change, the holes, importability; for now in its JSON only, [the pipeline reference](../reference/diff-check-pipeline.md#the-findings-document)), and the agent may propose an abstraction for it, with evidence and the user's yes ([ADR-0025](../decisions/0025-families-are-facts-for-the-caller.md)).

**Telling the judge the proof.** The judge's system text is the same for every pair. A proven pair's request differs from a cosine pair's in three ways: it says matched ranges are not needed, it puts one proof line between that line and the two units, and for a `verbatim` proof it leaves `not_similar` out of the allowed verdicts and the answer schema. The request is these paragraphs, separated by blank lines: `Allowed verdicts: ` and the allowed verdicts, sorted and joined by `, `; `Matched ranges: not needed; return an empty list.`; the proof line; the new unit; the match unit. The proof line names one region: the stretch that holds the pair's largest run (most named nodes, then the first). A stretch is equal runs between the same two functions at one line offset, each overlapping a run already in it on both sides; it runs from the first's start line to the last's end line on each side. Two equal runs with other code between them are two stretches, so the region never covers lines no equal run holds. Its form is `verbatim` only when every run of the stretch is verbatim. In the templates, `{new}` and `{match}` are those file lines on each side as `a-b`, and `{differs}` lists the identifier and literal tokens that differ across those runs, in order, each pair once, as `` `x` -> `y` `` (new, then match) joined by `, `: at most 12 pairs, each token cut to 40 characters (37 and `...`), then `, and N more` when there are more. The `verbatim` line; for a verbatim proof, one space and the strict sentence follow it on the same line:

> Proven copy: lines {new} of the new unit and lines {match} of the match unit are identical token for token (comments and layout aside); an equal hash of their tokens shows it. This is a fact about the code, not a similarity score. Whether the copy is worth acting on is still yours to decide, but its size is no reason to answer intentional: a short copy, or one that a helper would shorten by only a few lines, is still a copy. Answer intentional only for a design reason, as that verdict's definition describes.

> Because the lines are identical, not_similar is not allowed for this pair.

The `renamed` line, with all four verdicts allowed:

> Proven copy: lines {new} of the new unit and lines {match} of the match unit are identical after identifiers and literals are abstracted; an equal hash of their normalised tokens shows it. They have the same statements in the same order, and differ only in these identifiers and literals (new -> match): {differs}. Whether the code does the same thing with those names and values is yours to judge. Whether the copy is worth acting on is still yours to decide, but its size is no reason to answer intentional: a short copy, or one that a helper would shorten by only a few lines, is still a copy. Answer intentional only for a design reason, as that verdict's definition describes.

These are the templates of the paired judge test that chose them ([log](../../experiments/logs/2026-12-03-judge-prompt-hash-proof.md), arm `told_strict`), as the constants `TOLD_VERBATIM`, `TOLD_RENAMED` and `STRICT_VERBATIM` of `experiments/hash_proof_judge.py` (frozen at SHA-256 `a33b4cf16ceb70fe7c7efd766e5fac8040744b49b35ebfec8055378c0af4a378`, the file at commit `4275e70`; the rename to toki has since changed its imports, not its constants). Their UTF-8 text hashes, which the prompt version that sends them must match, are `1a9635cc861431f2443efa27f1bb4df7cc76a22899247122b5933ff112eccba3`, `6bce82283b7b2ae6e5ea838bdd2633e1ae8c0e326575383c5c9716597ebcbd5f` and `0fb547a7d4dce599d8825c0190d5804d4a152ee271863449373f69425e4f6328` ([ADR-0017](../decisions/0017-prove-copies-by-normalised-hash.md)). The quotes above add only the quote marks; the strict sentence's constant includes its leading space.

Illustrative schema (field names to be confirmed in build):

```json
{
  "finding_id": "f-20261120-0042",
  "new_unit": {"file": "src/import/rows.ts", "symbol": "parseRows", "lines": [40, 72], "level": "function"},
  "match_unit": {"file": "src/import/csv.ts", "symbol": "readTable", "lines": [12, 58], "level": "function"},
  "matched_ranges": [{"new": [44, 61], "match": [18, 35]}],
  "matched_ranges_source": "alignment",
  "scores": {"embedding_cosine": 0.91, "alignment": 0.78},
  "proof": null,
  "company": {"basis": "hits", "count": 1, "at_least": false, "files": 1, "modules": 1, "run": null, "members": [...], "more": 0},
  "existing": null,
  "verdict": "extract_shared",
  "confidence": "medium",
  "proposed_change": "Partial duplicate: the field-splitting loop (rows.ts 44–61, csv.ts 18–35) matches; the rest of each function differs. Extract the loop into a helper and call it from both.",
  "scope": "same_module",
  "config_version": "v1"
}
```

When alignment is disabled, `scores.alignment` is `null` and `matched_ranges_source` is `"judge"`. `proof` is `null` for a pair found by its embedding score alone. For a proven copy it is `{"form": "verbatim", "bucket": 3}` or with `"renamed"`, where `bucket` is the number of functions, other than the diff function, whose runs share the hash the pair was taken from (the largest such bucket when equal runs merged); its `matched_ranges` are the equal runs' lines, one range a stretch (a stretch whose new-side lines lie inside another kept range's is left out, the told region always kept), `matched_ranges_source` is `"proof"`, and `scores.embedding_cosine` is `null` when either unit is hash-only. `company` is the pair's company, report-only (no verdict, prompt or delivery condition reads it): the other units that match what the pair shares. For a proven copy (`"basis": "run"`) its members are the functions `bucket` counts and `run` the run they share; for a pair found by its embedding score (`"basis": "hits"`) they are the diff unit's other search hits at or above the threshold, and since search keeps only the top k, `at_least` marks a count that filled it. `files` and `modules` count where the members are, and `members` lists at most eight. `existing`, report-only too, is a unit near both sides that both may import, which may already do the pair's common job, with its scores and whether the module map allows the import (`allowed` or `unknown`); `null` when there is none. The [pipeline reference](../reference/diff-check-pipeline.md#findings-schema) owns the fields. This example is a partial match at `medium` confidence, so under the delivery rule it is report-only. The schema holds one match; a family's members are reported beside the findings, not as a finding with several matches (ADR-0025).

**Loop (run by the calling harness or session)**

The calling harness or session owns the loop and its round limit. This component supplies the diff check and the findings at each round.

1. Agent writes code; the caller runs the diff check.
2. Findings that pass the delivery rule go to the agent, with the rules in the Guardrails section.
3. Agent refactors; tests run.
4. Check re-runs on the new diff.
5. Stop when there are no actionable findings, or after N rounds (start with N = 2). Remaining findings are logged with the outcome `unresolved`.

## Guardrails

**Before acting.** The agent acts by itself only on findings that pass the delivery rule (see Findings).

**After acting.** A refactor is kept only when all of these hold; otherwise it is reverted and logged with the guardrail that failed.

- **Tests pass.** The full relevant test suite passes, and those tests cover every function the refactor touches (F13). Findings on uncovered code are report-only and never reach the agent to act on.
- **Small diff.** The refactor diff stays under a size limit (set during report-only phase).

**Always.**

- **No loops.** Suppressed pairs are never re-raised (F10). A pair whose refactor is reverted or fails tests twice is added to the suppression list automatically.
- **Round limit.** At most N refactor rounds per diff, enforced by the calling harness or session.

The main risk these guard against is premature abstraction: merging functions that look alike but will change for different reasons.

## Evaluation and rollout

First build a rough end-to-end prototype of every stage, including alignment, and benchmark it offline. Then roll out in phases, live, in report-only mode first, using the configuration the measurements support. Agents act only once findings prove precise.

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

1. **Report-only.** Run the configuration chosen in phase 0. Findings are logged; nothing is acted on.
   - Gate: precision meets the report-only target (N1) on a human-audited sample; recall on the re-implementation set holds up; thresholds set.
2. **Revisit alignment.** If alignment is disabled and live findings show partial overlaps (duplicate fragments inside larger functions), re-run E2 and E3 on logged pairs and enable it if it helps.
   - Gate: alignment improves precision or localisation on logged pairs. Skipping this phase does not block phase 3.
3. **Agent acts, same module only.** Entry requires precision at the phase 3 target (N1), coverage data (F13) and a module map or its fallback (F14). Enable the agent loop with all guardrails. Start with `reuse_existing` only; `extract_shared` edits code outside the diff, so enable it after this gate. Audit a sample of applied refactors weekly during this phase.
   - Gate: low revert rate, few test failures from refactors, few re-splits (see Success measures).
4. **Full-repo sweep.** Schedule periodic clustering to surface existing duplication. The clusters do not enable `consolidate_cluster`, which no judge gives: a family-level change is proposed by the calling agent from `toki check`'s family facts, with the user's yes ([ADR-0025](../decisions/0025-families-are-facts-for-the-caller.md)).

**Success measures (live)**

- Recall on the re-implementation regression set, re-run on every configuration change.
- Share of actionable findings that agents apply and keep (not reverted).
- Test-failure rate of refactors.
- Re-split rate: share of applied refactors whose merged function is later split apart again, or reverted, within 8 weeks. This is the direct measure of premature abstraction; passing tests and a kept change do not rule it out.
- Share of findings judged `not_similar` (false-positive proxy).
- Judge accuracy: a human audits a random sample of actionable and `intentional` verdicts each month (weekly during phase 3).
- Trend in duplicate clusters found by the full-repo sweep.

## Risks and open questions

| Risk | Mitigation |
| --- | --- |
| Premature abstraction: agents merge code that will diverge | Delivery rule, LLM judge with `intentional` verdict, scope limits, report-only start, 90% precision before acting, re-split rate tracking |
| Weak Type-4 detection: same algorithm, different structure (iterative vs recursive) | Accepted as a limit; consider PDG/GNN or behavioural (I/O) comparison later |
| Node-level embeddings are poorly calibrated: raw cosine high for most pairs | Whiten vectors; subtract a calibrated offset τ in the alignment score (E3); calibrate thresholds on logged data |
| Independent re-implementations look structurally different from the original, so recall on the core use case may be low | Re-implementation test (100+ functions) is the main gate and a standing regression set |
| Zero-shot embedding quality is lower than published fine-tuned results | Compare models zero-shot on the target repo (E4); consider fine-tuning only if no candidate meets the gate |
| Self-matches flood results | Exclude pre-change, deleted and moved versions before ranking (F3, stage 4) |
| Edits to old functions surface old duplication | Report only matches that overlap changed lines (F1; for an `intentional` match with no range, the whole of both units counts, N3) |
| Duplication outside the diff stays invisible | Periodic full-repo sweep (F11) |
| Cost and latency of alignment | Run only on the top-k shortlist |

**Open questions**

- Which language(s) must toki cover? This decides the tree-sitter grammars and embedding model.
- How does the calling harness or session pass findings to the agent (MCP tool, CLI, file)?
- Which embedding model and LLM are approved for this code?
- What time budget per diff does a caller's review stage give the check?
- Which commit does the index reflect when a diff is checked (branch base or current main), and who consumes sweep findings (F11)?
- How are per-node vectors for alignment derived from the embedding model (e.g. pooled token embeddings per AST node)? Answered in phase 0.
- What drift threshold counts as "changed materially" for suppression (F10)? Set from logged data in phase 1.
- Where does per-function coverage data (F13) and the module map (F14) come from in the target repo? The module map: from the repository's workspace manifests and an override file ([ADR-0012](../decisions/0012-module-map-from-repository-declarations.md)); coverage is still open.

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
