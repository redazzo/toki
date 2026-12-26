---
kind: decision
date: 2026-12-20
status: current
---

# ADR-0035: Findings are facts, toki computes no families, and the calling agent decides each finding with the user's yes

- **Status:** Superseded in part by [ADR-0042](./0042-the-decision-rules-come-from-the-tool-and-the-section-says-when-to-check.md) (decision 6; 2026-12-20)
  and [ADR-0044](./0044-the-driving-model-decides-and-acts-on-findings-without-asking.md)
  (decisions 4, 5, 8 and 9, and the invariants on the user's yes; 2026-12-26);
  decisions 1 to 3, 7, 10 and 11 in force. Accepted (2026-12-20), on the user's approval of
  the rationalisation plan
  that day and of its decision D2 (tuned values and instruction wording move out of ADRs).
  Written under autopilot; the user reads the text in the effort's report, and the merge
  answer is the acceptance.
- **Date:** 2026-12-20
- **Supersedes:**
  [ADR-0026](./0026-the-caller-finds-families-in-the-findings.md), whole, with its
  amendment of 2026-12-14: its decision 2 (no judge proposes an abstraction) lapses with
  the judge.
  [ADR-0028](./0028-the-caller-may-propose-a-shared-part-of-a-pair.md), whole.
  [ADR-0027](./0027-findings-are-facts-and-the-caller-decides.md), decisions 1 to 7 and its
  amendment of 2026-12-18: decision 6's value of the cut moves to the configuration
  reference, and which config is the default (decision 7) with it. Its decisions 8 to 12
  went to [ADR-0037](./0037-a-report-only-sweep-lists-copy-groups-for-a-reader-to-decide.md)
  (the sweep), 14 to 19 to
  [ADR-0038](./0038-a-module-map-from-the-repositorys-declarations-gives-stage-8-facts.md)
  (the module map), and 13, 20 and 21 to ADR-0034.
  The decision map below says where each went.
- **Builds on:** [ADR-0033](./0033-chains-of-filters-with-ports-and-two-composition-roots.md)
  (the check's chain of filters, with no judge stage) and
  [ADR-0034](./0034-code-goes-only-where-the-person-running-it-names.md), decision 2 (no
  toki command makes a model call other than the embedder's).

## Context

What a finding is, and who decides it, was spread over three ADRs. ADR-0027 (2026-12-14)
removed the LLM judge: a finding states facts, and the calling agent decides every one.
ADR-0026 (2026-12-13) had toki compute no families of copies and let the agent propose one
abstraction for a family, and ADR-0028 (2026-12-14) replaced the last clause of its rule to
let the agent propose a part both sides of a pair share. Three things in them no longer
hold together:

- **Judge residue.** ADR-0026, decision 2, still says "the pair judge screens pairs" and
  keeps the spec's `consolidate_cluster` verdict reserved; ADR-0027 removed the judge a day
  later.
- **Values and wording frozen as decisions.** ADR-0027, decision 6, fixes the cut at 0.70,
  so a config with another cut, chosen by a measurement, would go against an accepted ADR.
  ADR-0026, decision 3, and ADR-0028 restate the instruction text's rules clause by clause,
  so rewording that text, which `src/toki/instructions.md` owns, needed a new ADR (ADR-0028
  is a whole ADR for one clause).
- **The precision chain is stated nowhere whole.** ADR-0027 says nine in ten shown findings
  are not copies, so precision before recall (the spec's N1) rests on the caller's
  decisions; ADR-0029 lets a panel of agents audit those decisions; and ADR-0029's
  consequences say that audit may let agents act without the user, while ADR-0027,
  decision 5, says no agent acts alone and phase 3 needs its own ADR.

On 2026-12-20 the user approved restating the ADRs in force one per subject, with tuned
values and instruction wording owned by the docs that already own them (D2). This ADR
restates the finding and who decides it; [ADR-0041](./0041-precision-audits-by-a-person-or-an-agent-panel.md)
restates the audits.

## Decision

In the context of `toki check`'s findings and the coding agent that reads them, facing three
ADRs that restated a judge already removed, froze a tuned cut and the instruction's wording,
and read against each other on whether an audit lets an agent act alone, we decided for
**one statement: a finding holds facts only, toki computes no families, the calling agent
decides each finding, and may propose a shared part or a family's abstraction, under two
conditions, and nothing changes without the user's yes** (and against amending each old ADR
in place) to achieve one file a reader can check against the code and the instruction text,
accepting that the cut's value and the instruction's wording are now found in the docs that
own them, not here.

### The finding

1. **toki judges nothing.** No stage or command classifies a pair. There is no judge stage,
   no `Judge` port, no judge prompt, and no verdict, confidence, proposed change,
   reasoning, scope, `public_api`, `dependency` or delivery in a finding. The only model
   toki calls is the embedder (ADR-0034, decision 2).
2. **A finding states facts.** Each finding has its id; its kind, `proof` or `cosine`; both
   units, each with file, symbol, lines and level; where each unit is in the run's base
   commit (file, lines and the base unit's symbol, or none when every line of the unit is
   new); the ranges it points at; for a cosine finding the cosine and the embedding model
   that gave it; for a proven one the proof (its form and bucket); and the report-only
   facts `company` (other code that matches what the pair shares) and `existing` (a unit
   that may already do the pair's job). The run names its base commit and its config's
   version and overrides once, not in each finding. The
   [findings schema](../reference/diff-check-pipeline.md#findings-schema) owns the keys and
   their form. A new fact may be added there; a field that holds an opinion needs a new ADR.
3. **Where a finding points.** A cosine finding's range is each unit's whole lines when
   alignment is off, as in every shipped config. A proven finding's ranges are its proof's
   equal runs ([ADR-0036](./0036-copies-are-proven-by-normalised-hash-and-search-has-no-statement-windows.md)). On a `modified` unit a finding stands only where its lines touch a
   changed line (F1), and pairs that overlap on one unit merge into one finding (F9): a
   proven pair first, then the widest, then the highest cosine. Every line number in a
   finding is the checked tree's, but for the base places of decision 2, which are the base
   commit's, so the caller can run `git log -L` on each side there. How they are worked out,
   and their limits, the findings schema owns.

### Who decides

4. **Every finding is shown, and the caller decides each one with the user's yes.** There is
   no shown rule and no delivery rule; a proven pair is shown like any other, since a proof
   shows copying, not that sharing is right. The caller, the coding agent that ran the
   check, decides each finding on its pair, with the repository at hand: `reuse` (call the
   existing code), `extract` (move one implementation where both can use it) or `keep`
   (keep both). Keep is the default. It may recommend `reuse` or `extract` only when both
   of two conditions hold, with evidence (file and line): (1) the two pieces implement the
   same rule or behaviour, so changing one and forgetting the other would make the program
   wrong or inconsistent, and the caller names that failure; and (2) both sides can import
   the shared code. Saving lines or tidiness is not enough. It reports every finding with
   its decision and evidence, asks the user, and changes nothing for a finding without the
   user's yes. `toki answer` records the caller's decision and the user's answer.
5. **The caller may propose a shared part, or one abstraction for a family.** When the two
   pieces of a finding do different jobs but a part of each (a step, a loop, a run of
   statements) does the same one, the caller may recommend extracting that part, when
   decision 4's two conditions hold for the part; a common part that is boilerplate that
   has never drifted stays. After deciding each finding on its pair, the caller may propose
   one abstraction for a family of copies the findings point at, looking for its other
   members in the repository, when the two conditions hold for every member; it lists the
   members, says from each one's history whether one was changed without the others, and
   says which it did not read. Members that do one job in different ways are siblings, not
   copies, and are left out. Keeping the copies is the default, and the caller makes no
   change for a part or a family without the user's yes.
6. **The wording is the instruction text's.** `src/toki/instructions.md`, which `toki setup`
   writes into a repository, owns how decisions 4 and 5 are put to the caller: the
   questions it answers, the history it reads, how it records each answer. It may be
   reworded without a new ADR while it keeps these rules: keep is the default; `reuse`,
   `extract`, a shared part and a family each need the two conditions with evidence; each
   finding is decided on its pair; nothing changes without the user's yes. Dropping or
   loosening one of them needs a new ADR.
7. **toki computes no families.** `toki check` reports pair findings. It reads no line
   history for families and prints or saves no family facts; `company` counts other code
   that matches one pair, and says nothing of which members are copies. Families are found
   by the caller (decision 5).
8. **No agent acts alone.** Nothing in toki marks a finding as safe to act on without a
   person. A phase in which agents act on findings by themselves (the spec's phase 3) needs
   a new rule, measured, in its own ADR. Meeting N1's phase 3 target in an audit is
   necessary for it and not enough (ADR-0041, decision 5).

### Precision and the cut

9. **Precision rests on proofs and the caller's decisions.** The chain is: a proof is a fact
   (an equal normalised hash shows copying); a cosine finding says only that two pieces
   look alike, and most are not copies; the caller decides each finding by decision 4's
   conditions, and the user says yes before any change, so a pair that is not a copy costs
   reading, not a change. N1's targets are measured on the caller's decisions, not on the
   findings, by an audit of a sample (ADR-0041), which may be read by agents of the same
   model family as the caller. The user chose this chain.
10. **The cut is a setting, set to lose no real copy.** `embedding_threshold` is search's
    cut, not a filter: every pair at or above it is a finding. Its value is chosen by a
    measurement of the real copies a cut would lose on saved runs, and set where it loses
    none. The [configuration reference](../reference/configuration.md#versions) owns the
    value of each shipped config and links the experiment that chose it; a new value is a
    new config version (N4) with its own log, not a new ADR. A cut that loses known real
    copies to show fewer findings is a filter, and needs a new ADR.
11. **Judge keys are ignored, with a warning.** Shipped configs from `v6` on set no judge
    key. A judge key (`JUDGE_KEYS` in `model/config.py`) in any config, shipped or a
    repository's, is ignored, and the command names it once in a warning, so an older
    config still loads and its findings take the form of decision 2. Which shipped config
    is every command's default the configuration reference owns.

### Alternatives considered

- **Amend ADR-0026, ADR-0027 and ADR-0028 in place.** ADR-0026 would need its second
  amendment for the judge residue, ADR-0027 a third change, and the cut and wording would
  stay frozen; the reader would still read three files.
- **Keep the cut's value in the ADR.** A measured better cut would then need an ADR, though
  the configuration reference and the experiment log already trace it (CLAUDE.md,
  Conventions: a production setting traces back to the experiment that chose it).
- **Keep the instruction's clauses in the ADR.** Each rewording of the text the caller
  reads, however small, would supersede an ADR; ADR-0028 was one.

## Consequences

- **Positive:** one file says what a finding is and who decides it, with no judge in it. A
  better cut, or a clearer instruction, ships with a config version or a text change and
  its evidence, not an ADR. The precision chain is stated once.
- **Negative / accepted trade-offs:** the caller reads every pair over the cut, most of
  which are not copies, and pays for it in reading time. A reader looking for the cut's
  value or the instruction's words follows a link. The rules decision 6 keeps are checked
  by review of `src/toki/instructions.md`, not by a test. N1's targets rest on audits of
  the caller's decisions, which may be a model's reading of a model's decisions (ADR-0041).
  The family rule and the shared-part rule shipped before trials of their own (backlog
  entries); how agents use them is read from their reports and recorded answers, and
  `toki answer` records one finding at a time, so a family proposal is not counted.
- **Invariants this protects:** a finding holds no opinion; toki computes no families; no
  finding, part or family leads to a change without the user's yes; nothing in toki lets
  an agent act alone; a judge key never changes a run, only warns; a cosine finding's
  range is its units' whole lines with alignment off, and a proven finding's its proof's
  runs.

## Decision map

Every decision of the ADRs this supersedes, and where it is now.

| Old decision | Now |
|---|---|
| ADR-0027 d1 (no judge; the judge's port, prompts, cache use, budgets and fields go) | d1 |
| ADR-0027 d1 (neither command makes a model call other than the embedder's) | ADR-0034 d2 |
| ADR-0027 d1 (the check's chain of stages) | ADR-0033 d1 |
| ADR-0027 d2 (a finding states facts; the run names base and config once; the fields it has not) | d2 and d1 |
| ADR-0027 d3 (a cosine finding's whole ranges; a proven one's runs; F1; merging, F9) | d3; the proof's runs with ADR-0036 |
| ADR-0027 d4 (every finding shown; the caller decides with the user's yes; `toki answer`) | d4 |
| ADR-0027 d5 (no agent acts alone; phase 3 needs a new rule and its own ADR) | d8 |
| ADR-0027 d6 (the cut is 0.70, set to lose no real copy) | d10; the value moved to the [configuration reference](../reference/configuration.md#versions), with its experiment log |
| ADR-0027 d6 (N1 rests on proofs and the caller; targets measured on decisions) | d9 |
| ADR-0027 d7 (`v6` is `v5` without judge keys, the default of `check`, `sweep` and `setup`) | d11; which config is the default moved to the configuration reference |
| ADR-0027 d7 (a judge key is ignored with one warning) | d11 |
| ADR-0027 d7 (a proven pair is shown with no judge; the judge-free path ADR-0017 rejected) | d4; the proof itself with ADR-0036 |
| ADR-0027 Supersedes line, ADR-0024 d1–d4 (with what it carried from ADR-0010) | through ADR-0027 d1 to d5 above; the judge's filtering and the delivery rule lapsed with the judge in ADR-0027 |
| ADR-0027 amendment 2026-12-18 (each side's place in the base commit) | d2 |
| ADR-0027 amendment 2026-12-18 (every other line number is the checked tree's) | d3 |
| ADR-0027 amendment 2026-12-18 (how the lines are worked out, and their limits) | moved to the [findings schema](../reference/diff-check-pipeline.md#findings-schema) |
| ADR-0027 invariants (a finding holds no opinion; no finding acted on without the user's yes; a judge key only warns; a finding's lines) | this ADR's invariants; the rest went to ADR-0034 (mapped there) |
| ADR-0026 d1 (toki computes no families; the families stage is removed) | d7; the removal is done, not restated |
| ADR-0026 d2 (no judge proposes an abstraction; the pair judge screens pairs; `consolidate_cluster` stays reserved) | lapsed: there is no judge (d1); no abstraction comes from toki (d7) |
| ADR-0026 d3 (the caller may propose one abstraction for a family, under the pair's conditions, with the user's yes) | d5; its wording is the instruction text's (d6) |
| ADR-0026 d3, last clause (the caller proposes no smaller part of a pair) | lapsed: replaced by ADR-0028, now d5 |
| ADR-0026 amendment 2026-12-14 (ADR-0028 replaces the last clause) | d5 |
| ADR-0026 invariants (no family fact or abstraction from a judge; no change for a family without the user's yes; each pair decided by the pair rules) | d1, d5 and d7 |
| ADR-0028 d1 (a shared part may be proposed, under the two conditions) | d5 |
| ADR-0028 d2 (keep stays the default; boilerplate stays; record the part as `extract` with its lines in the evidence) | d4 and d5; how it is recorded is the instruction text's (d6) |
| ADR-0028 d3 (each finding decided on its pair; the caller asks and changes nothing without the user's yes) | d4 and d5 |
| ADR-0028 Amends line on ADR-0026 d3 | d5 |
| ADR-0028 invariants (no change without the user's yes; the two conditions decide every extraction) | d4 and d5 |

## References

- [Findings schema](../reference/diff-check-pipeline.md#findings-schema): the keys of a
  finding and of the findings document.
- [Configuration reference](../reference/configuration.md#versions): each shipped config's
  cut, its default, and the
  [measurement](../../experiments/logs/2026-12-14-phase1-v6-cut.md) behind the current cut.
- `src/toki/instructions.md`: the instruction text the caller reads.
- [Spec](../specifications/toki-diff-driven-similar-function-detection.md): F1, F9, N1,
  "Who decides", and the phases.
- [ADR-0041](./0041-precision-audits-by-a-person-or-an-agent-panel.md): how the caller's
  decisions are audited.
- The [families record](../records/2026/2026-12-13-families-as-facts.md), the
  [family rule trial](../../experiments/logs/2026-12-13-abstractions-family-rule-trial.md)
  and the [v6 cut](../../experiments/logs/2026-12-14-phase1-v6-cut.md): the evidence behind
  ADR-0026, ADR-0028 and ADR-0027's decision 6.
