---
kind: decision
date: 2026-12-14
status: superseded
---

# ADR-0027: Findings are facts: the judge is removed, and the caller decides every finding

- **Status:** Superseded by [ADR-0034](./0034-code-goes-only-where-the-person-running-it-names.md) (decisions 13, 20 and 21),
  [ADR-0035](./0035-findings-are-facts-and-the-caller-decides-each-one.md) (decisions 1 to 7 and the amendment of 2026-12-18),
  [ADR-0037](./0037-a-report-only-sweep-lists-copy-groups-for-a-reader-to-decide.md) (decisions 8 to 12) and
  [ADR-0038](./0038-a-module-map-from-the-repositorys-declarations-gives-stage-8-facts.md) (decisions 14 to 19; 2026-12-20). Accepted (2026-12-14), on the user's decision that day to remove the judge
  from `toki check` and `toki sweep`, with the cut chosen from a measurement
  (decision 6). Written under autopilot before any code moved.
- **Date:** 2026-12-14
- **Supersedes:**
  [ADR-0024](./0024-intentional-pair-without-ranges-passes-f1-on-its-units.md): all four of
  its decisions are replaced by decisions 1 to 5 (there is no judge to filter, no delivery
  rule and no verdict). With it goes what it carried over from
  [ADR-0010](./0010-judge-filters-invoking-llm-decides.md).
  [ADR-0007](./0007-claude-judges-for-any-target.md) and
  [ADR-0020](./0020-judge-clearance-names-no-harness.md): the judges they clear are gone;
  ADR-0007's decision 1 is restated as decision 20, and the two conditions, as ADR-0020
  worded them, as decision 21, for the one route that still uses them.
  [ADR-0015](./0015-report-only-sweep-for-copies-and-near-copies.md): its decisions 1 to 4
  and 7 are replaced by decisions 8, 9, 10 and 13; its decisions 5 and 6 are restated
  unchanged as decisions 11 and 12.
  [ADR-0012](./0012-module-map-from-repository-declarations.md): its decision 5 is replaced
  by decision 18 (no scope, `public_api`, `dependency` field or delivery condition); its
  decisions 1 to 4 and 6, with its first amendment's details, are restated as decisions 14
  to 17 and 19. Superseding is needed because this would be its third amendment.
- **Amends:**
  [ADR-0017](./0017-prove-copies-by-normalised-hash.md): its decision 8 (what the judge is
  told) lapses, its decision 9 loses the delivery rule, its decision 11 loses the refusal of
  a prompt that does not tell the proof, and the judge-free path it rejected is taken
  (decision 7 here). Its decisions 1 to 7 and 10 stand.
  [ADR-0016](./0016-no-statement-windows.md): its decision 2 (the delivery rule's
  embedding condition) lapses with the delivery rule; `embedding_threshold` is search's cut.
  [ADR-0021](./0021-command-line-for-everyday-use.md): decision 7's sweep exit rule for
  failed judge calls lapses; decision 8's examples `judge_backend` and the judge-call budget
  name keys that are now ignored (decision 7 here); decision 10's second half, that the
  docs, `setup` and `status` say the judge sends code to Anthropic, lapses (decision 20).
- **Builds on:** [ADR-0001](./0001-pipes-and-filters-with-hexagonal-edges.md): the chain of
  filters loses stage 7, and the `Judge` port its decision 2 lists goes with the service it
  stood for; every service left stays behind a port, which is the rule that decision makes.
  [ADR-0005](./0005-voyage-embedder-for-public-targets.md): the Voyage embedder, for public
  targets only, becomes the one route by which toki's commands can send code off the
  machine. [ADR-0014](./0014-experiments-send-cleared-target-code-to-an-llm.md), decision 3:
  the conditions it reuses from ADR-0007 now stand in decision 21.
  [ADR-0026](./0026-the-caller-finds-families-in-the-findings.md): the caller finds families
  in the findings, and the `company:` line it keeps stays.

## Context

Since phase 0, an LLM judge (spec stage 7) read every pair that search found and gave a
verdict, a confidence, a proposed change, its reasoning and, with alignment off, the matched
ranges. Since [ADR-0010](./0010-judge-filters-invoking-llm-decides.md) its role in a
report-only run has been to filter: the calling agent, with the repository at hand, decides
each finding it is shown, and the user approves any change. Three things now argue against
keeping it.

- **Its opinions were the least reliable part of a finding.** The
  [p7 test](../../experiments/logs/2026-12-13-judge-prompt-p7.md) found `p7` making 26
  false claims that one unit lacks a change on the other (`p6` 8); a blind second read
  counted 15 to 8. In the
  [family rule trial](../../experiments/logs/2026-12-13-abstractions-family-rule-trial.md)
  the judge read a fix's drift as a different job (E2), and a right `extract_shared` was
  dropped by its own ranges as `outside_changed_lines` (E3). The instruction text already
  tells the caller that the verdict and reasoning are hints and the `scope` is unreliable.
- **Most of what it read it set aside.** In the
  [four-trial comparison](../records/2026/2026-12-09-four-trial-comparison/README.md), 564
  of 639 judged results were `not_similar`. Its calls were most of a check's time: one
  replayed check ran past the 1,800 s budget and failed open
  ([p6 replay](../../experiments/logs/2026-12-12-judge-prompt-p6-trial-replay.md)).
- **The caller already decides.** The instruction text has the caller answer, with evidence
  from the repository, whether a pair does one job and whether one side changed without the
  other (`git log -L`), and choose `reuse`, `extract` or `keep`; the judge saw only the two
  units.

On 2026-12-14 the user decided to remove the judge, from the check and the sweep both: a
finding states facts (a proof, or a cosine with the model that gave it, and where both sides
are), and the caller decides. A cosine finding's location is each unit's whole line range;
the configuration version stands in for the "prompt" behind a cosine, since it pins the
embedding instruction.

The user first asked for a higher cut, 0.75, measured before it was set. The
[measurement](../../experiments/logs/2026-12-14-phase1-v6-cut.md) read 296 saved check runs
of four public repositories (1,124 distinct pairs) with no model call: 0.75 would lose 7
real copies (5 not planted) and drop 41% of the pairs; any cut above 0.70 loses real copies
at once (re-written rules at 0.72 to 0.75); 0.70, the cut `v4` and `v5` carry, loses none.
917 of the 1,124 pairs were unlabelled pairs the judge called `not_similar`, and none of 10
sampled from them was a copy. The user chose 0.70.

The judge appears in many decisions. A decision whose only subject was the judge, the
verdict or the delivery rule lapses with them. Where an ADR's other decisions stand, that is
an amendment (ADR-0016, ADR-0017, ADR-0021). Where an ADR's subject was the judge, or a
decision of it gets a new rule in its place, or the change would be its third amendment, it
is superseded and what stands is restated here (ADR-0007, ADR-0012, ADR-0015, ADR-0020,
ADR-0024).

## Decision

In the context of `toki check` and `toki sweep`, facing a judge whose verdicts the caller
must check anyway and whose opinions proved the least reliable part of a finding, we decided
for **findings that state facts only, every pair over the cosine cut or proven by hash shown
to the caller, which decides each one with the repository at hand and the user's yes** (and
against keeping the judge as a hidden gate, raising the cut to 0.75, or replacing the judge
with another filter now) to achieve findings whose every field can be checked, at no model
call, accepting that the caller reads every pair the judge used to read, most of which are
not copies, and that no finding is ever acted on without a person.

### The finding and who decides

1. **No judge.** Neither command makes a model call other than the embedder's. Stage 7 goes,
   and with it the `Judge` port, its adapters and prompts, the verdict cache's use, the judge
   budgets, and every field the judge gave: verdict, confidence, proposed change, reasoning
   and its matched ranges. The check's chain is `map_units`, `prepare`, `embed`, `search`,
   `suppress`, `align` (off in every shipped config) and `merge_emit`.
2. **A finding states facts.** It has its id; its kind, `proof` or `cosine`; both units, each
   with file, symbol, level and lines; for a cosine finding the score
   (`scores.embedding_cosine`) and the embedding model; for a proven one the proof (its
   form, bucket and the lines of the proven runs). The report-only facts that no judge read
   stay: `company` and `existing`
   ([ADR-0026](./0026-the-caller-finds-families-in-the-findings.md)). The run names its base
   commit and configuration version once. A finding has no verdict, confidence, proposed
   change, reasoning, scope, `public_api`, `dependency` or delivery.
3. **Where a finding points.** A cosine finding's lines are each unit's whole range. A proven
   finding's are its proof's runs, as ADR-0017 decision 9 has them. F1 is unchanged in
   intent: on a `modified` unit a finding stands only where its lines touch a changed line
   (of either side, when both are in the diff). Stage 1 emits a `modified` unit only when
   it holds a changed line, so a cosine pair always passes, and no cosine pair is dropped as
   `outside_changed_lines`; a proven pair passes on its runs' lines. Overlapping pairs on one
   unit still merge into one finding (F9), a proven pair first, then the widest, then the
   highest cosine.
4. **Every finding is shown, and the caller decides it.** There is no shown rule and no
   delivery rule. The caller, the coding agent that ran the check, decides each finding with
   the repository at hand (`reuse`, `extract` or `keep`, by the evidence rules of the
   instruction text that `toki setup` writes) and changes nothing for a finding without the
   user's yes. `toki answer` records its decision and the user's answer, as before.
5. **No agent acts alone.** The delivery rule read the verdict and the judge's confidence,
   so it goes with them, and so does escalation by scope. Nothing in toki now marks a
   finding as safe to act on without a person. A phase in which agents act on findings by
   themselves (the spec's phase 3) needs a new rule, measured, and its own ADR.
6. **The cut is 0.70, and N1 rests on proofs and the caller.** `v6` keeps `v5`'s
   `embedding_threshold = 0.70`; it is a cut for search, and it is set where it loses no real
   copy on the saved runs, not to filter. The caller therefore reads every pair above 0.70:
   on the saved runs, the same pairs the judge read, nine in ten of them not copies. Precision
   before recall (N1) no longer rests on the cut or on a filter. It rests on two things: a
   proof is a fact (an equal normalised hash shows copying), and the caller decides each
   finding by the evidence rules, with the user's yes, so a pair that is not a copy costs
   reading, not a change. N1's targets are measured on the caller's decisions, not on the
   findings.
7. **Configuration `v6`, the default.** `v6` is `v5` without its judge keys, the default of
   `toki check`, `toki sweep` and `toki setup`. A judge key in any configuration, shipped or
   a repository's, is ignored with one warning naming it, so older configurations still load;
   their findings take the new form. A proven pair is shown without a judge, so the judge-free
   path that ADR-0017 rejected is the only path. Its reason for rejecting it, that a proof
   shows copying and not that the copy is worth acting on, still holds; whether it is worth
   acting on is now the caller's decision.

### The sweep (restates ADR-0015)

8. **A report-only sweep, ahead of phase order.** `toki sweep --rev <commit>` scans the
   built index of one commit for copy groups (equal fingerprints) and near-copy groups
   (mutual nearest neighbours above a high cut), and writes a ranked JSON report of every
   group left after deliberate copies and the suppression list. Each group is listed as the
   pairs of its centre (the member with the highest summed cosine) and each other member,
   with their cosines; a member in the centre's function is not paired with it, and the
   unit that plays `new` is picked the same way every run (unexported first, then the later
   id). It is a second chain of filters in `pipeline.py` beside the check, reusing the
   `suppress` stage and the existing ports. It has no container layer, no fact sources, no
   statement windows and no verdicts, and the check's findings are unchanged by it.
9. **A person or a coding session reads the report; the sweep writes nothing to the
   suppression list.** The reader decides what to do with each group, with the repository at
   hand, and edits nothing without the user's yes. F10's list stays the check's.
10. **N2 and N6, read for the sweep.** A sweep is not in the review stage, so the review
    stage's time budget does not apply, and it makes no model call, so it has no call budget
    and no failed calls to count. A setup error (no build for the commit, a malformed
    deliberate-copies file, a bad config) stops the sweep with a clear error and writes no
    report.
11. **Deliberate copies are declared in the target repository** (ADR-0015, decision 5,
    unchanged). `.toki/sweep.toml`, read at the commit through the `Repo` port by an
    adapter, holds entries of the form `[[deliberate]]` with `paths` (two or more path globs)
    and `reason`. A pair whose two units match two different globs of one entry is not
    reported, and a group left with fewer than two members is dropped. The report counts the
    pairs and groups each entry suppressed. The file applies to the sweep only; the check
    does not read it, and F10's suppression list stays separate.
12. **No precision claim** (ADR-0015, decision 6, unchanged). The report is a list of leads,
    not a measured result. Deliberate copies are left out of any future precision count and
    reported as counts. Nobody treats the output as more than leads until 100 sweep findings
    are audited (N1).
13. **No code leaves, and private output stays out of this tree.** A sweep sends no code to
    a model. A sweep report from a non-public repository is never written inside toki's
    working tree (ADR-0014, decision 4); a public target's may be.

### The module map (restates ADR-0012)

14. **A `ModuleMap` is a pure value in `model/`.** It names each module, the paths it owns,
    its entry files and the modules it may depend on, and answers which module a file is
    in and whether one module may depend on another: `allowed`, `forbidden` or `unknown`.
    `module_of` is the map the F14 fallback builds (each top-level source directory a
    module), so stage 8 asks one interface either way.
15. **It is derived from declarations, never from executed code.** An adapter reads the
    repository's manifests (JSON, JSONC, YAML, TOML) through the `Repo` port at the revision
    checked: workspace manifests give the modules, package manifests and tsconfig references
    the allowed edges, package entry points the entry files. A config written in JavaScript
    is not run; what it holds goes in the override file. No new port: the map is data passed
    to stage 8, built in `pipeline.py` from the `Repo` and `Parser` ports.
16. **An override file in the repository has the last word.** `.toki/modules.toml`, when
    present, adds modules, replaces derived ones of the same name (and wins a glob tie with
    a derived one), declares entry files and allowed dependencies, and can turn derivation
    off. It is reviewed with the code it describes.
17. **Only the override forbids.** A derived edge makes a dependency `allowed` and its
    absence leaves it `unknown`. A dependency is `forbidden` only when an override module
    lists `depends_on` and the target is not in it. `unknown` never counts as `forbidden`.
18. **Stage 8 uses the map for facts, and nothing earlier does.** The map says where each
    unit sits, which `company` counts in modules, and whether both sides may import the
    unit `existing` names (`allowed` or `unknown`; a `forbidden` one is not offered). It no
    longer gives a scope, a `public_api` flag, a `dependency` field or a delivery condition:
    their only reader was the delivery rule. Search, the index and the embedder do not see
    the map.
19. **It is opt-in by config version, and fails open.** A `Config` field picks `fallback` or
    `repository`. A derived file that cannot be read loses only the facts it gives; an
    override that cannot be read makes the check use the fallback. Both are logged (N6).
    The findings output names the map's source and a digest of the files it was built from.

### What leaves the machine (restates ADR-0007 and ADR-0020)

20. **toki's commands send no code to a model.** With the judges gone, no command sends
    code to Anthropic, and the start guide, `setup`, `status` and the instruction text stop
    saying that one does. A command sends code off the machine only through an embedder
    that does so, which today is the Voyage embedder, for public targets only (ADR-0005);
    with a local embedder, nothing leaves (N5). `adapters/claude_cli.py` leaves the package
    for `experiments/claude_cli.py`, beside its one caller, `experiments/llm.py`, so the
    package holds no code that sends code to a model. It stays the one module that runs the
    `claude` CLI (ADR-0007, decision 1), and the call stays blind (ADR-0014, decision 2).
21. **The two conditions stand for `experiments/llm.py`.** Where ADR-0014, decision 3 lets
    `experiments/llm.py` send code from a repository cleared under ADR-0007, the repository
    must meet both of these: a Claude coding agent works on it (Claude Code or another agent
    that sends the repository's code to Anthropic in order to work on it, inside a harness
    or not), and the terms of the account in use are accepted for that code (the
    subscription the `claude` CLI is logged in to, or the organisation that owns the API
    key). A change of account, terms or settings means the clearance is checked again. A
    run on a repository no such agent works on is outside it. Nothing can check either
    condition but the person who runs the script.

### Alternatives considered

- **Keep the judge as a hidden gate** (no verdict shown, only `not_similar` hidden). Keeps
  most of the cost and the time, and leaves the shown set to the opinion the caller was
  already told to distrust; a missed copy would be hidden from the one reader who could
  check it.
- **Raise the cut to 0.75.** Drops 41% of the pairs, but loses 7 real copies on the saved
  runs, among them re-written rules at 0.72 to 0.75; any cut above 0.70 loses copies.
- **Another filter in the judge's place now** (a top-N cap, an alignment score, a rule over
  cosine and size). None has been measured; it is follow-up work with its own experiment,
  if callers find too many findings under `v6`.
- **Keep the delivery rule on facts alone** (cosine, proof, scope). Without a verdict it
  cannot tell `reuse` from `keep`, so it would mark as actionable pairs that should be kept;
  no agent acts alone today, so it would guard nothing.
- **Keep a judge for the sweep only.** The sweep's groups are leads for a reader with the
  repository at hand, as the check's findings are; the same reasons apply, and a sweep of a
  large repository spent most of its time on judge calls.

## Consequences

- **Positive:** a finding's every field is a fact a reader can check. Neither command sends
  code to a model, so N5 holds without the judges' clearance, and N2 is eased: a check costs
  the embedder and the search. Pairs the judge called `not_similar`, and pairs its ranges
  dropped, are shown. About 1,250 lines of judge code, its prompts and its
  experiments go.
- **Negative / accepted trade-offs:** the caller reads every pair over 0.70, nine in ten of
  them not copies on the saved runs, and pays for it in reading time; a run with many
  findings costs the caller more than it did. Whole-unit ranges are coarser than the
  judge's ranges were for a partial match. Old runs, the verdict cache and the experiment
  logs keep the judge's history, but no new verdict is made, so judge experiments cannot be
  re-run on the package's `main` after the judge is deleted (a tag marks the last commit
  with it). N1's measured targets now apply to the caller's decisions, which no experiment
  has measured yet. The spec's phase 3 has no gate until a new rule is written.
- **Invariants this protects:** `toki check` and `toki sweep` make no model call but the
  embedder's; a finding holds no opinion; no finding is acted on without the user's yes; a
  judge key never changes a run, only warns; a cosine finding's lines are its units' whole
  ranges and a proven finding's are its proof's; only `experiments/claude_cli.py` runs the
  `claude` CLI, and nothing in the package does.

## References

- [v6's cut, measured on saved runs](../../experiments/logs/2026-12-14-phase1-v6-cut.md): the
  measurement behind decision 6.
- [The p7 test](../../experiments/logs/2026-12-13-judge-prompt-p7.md), the
  [family rule trial](../../experiments/logs/2026-12-13-abstractions-family-rule-trial.md)
  and the [four-trial comparison](../records/2026/2026-12-09-four-trial-comparison/README.md):
  what the judge cost and how it erred.
- [The spec](../specifications/toki-diff-driven-similar-function-detection.md): F1, F6, F7,
  F9 to F11, F14, N1 to N5, the finding object and the rollout.
- [The pipeline reference](../reference/diff-check-pipeline.md): the check and the sweep as
  built.

## Amendment, 2026-12-18

Agreed with the user that day, and its second point on 2026-12-19, after the review of PR #98.
No numbered decision is replaced.

- **Decision 2 gains a fact: where each side is in the base commit.** A finding also has
  `new_base` and `match_base`, each the file and lines its unit has in the run's base commit,
  with the symbol of the base unit there (another one when the unit was renamed or replaced
  that code), or `null` when every line of the unit is new. A unit the diff changed carries
  the lines of the tree that was checked, on the match side too, since the diff's units are
  searched against each other. The instruction text has the caller read each side's history
  at the base (`git log -L`), and nothing said which lines to give it.
- **Every other line number in a finding is the checked tree's.** An indexed unit's lines
  were the base commit's, so one finding mixed two systems, and nothing said which a line
  was in: a match the work did not touch, in a file it changed above the match, pointed at
  other code in the tree. Its lines, wherever they appear (the match, its side of the
  ranges, the company, `existing`), are moved to the tree; the base's are in `new_base` and
  `match_base` alone.
- **Nothing else changes.** Which pairs are found, their ids and cosines stay as they were.
  How the lines are worked out, and their limits, are in the
  [pipeline reference](../reference/diff-check-pipeline.md#findings-schema).
