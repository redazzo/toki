---
kind: decision
date: 2026-12-20
status: current
---

# ADR-0041: Precision is audited by a person, an agent panel or both, and an audit never lets an agent act without the user

- **Status:** Superseded in part by [ADR-0044](./0044-the-driving-model-decides-and-acts-on-findings-without-asking.md)
  (decision 5, and the invariant on acting without the user; 2026-12-26); decisions 1 to 4 and 6 in force. Accepted (2026-12-20), on the user's approval of the rationalisation plan
  that day and of its decision D5 (the panel's model is the most capable generally
  available one when the audit runs, recorded by id). Written under autopilot; the user
  reads the text in the effort's report, and the merge answer is the acceptance. Decisions
  2 and 5 revised before merge on the user's ruling in the pull request's review
  (2026-12-20): a panel's audit is sufficient, with no person reading the sample, and the
  high-risk items it judges right are reported for a person to read.
- **Date:** 2026-12-20
- **Supersedes:**
  [ADR-0029](./0029-an-agent-panel-may-audit-precision.md), decisions 1, 3 and 4, its
  Amends line and the rulings in its consequences. Its decision 1's model floor ("Opus 5.5
  or a later model at least as capable; the user decides whether a later model is") is
  replaced by decision 2 here. Its consequence that a panel's audit "may let agents act
  without the user" under N1's phase 3 gate is narrowed by decision 5: a panel's audit,
  with no person reading the sample, meets phase 3's audit condition, and phase 3's other
  conditions still apply. Its decision 2 went to ADR-0034.
  The decision map below says where each went.
- **Builds on:** [ADR-0035](./0035-findings-are-facts-and-the-caller-decides-each-one.md)
  (the caller decides each finding; no agent acts alone; precision rests on the caller's
  decisions) and
  [ADR-0034](./0034-code-goes-only-where-the-person-running-it-names.md), decisions 7 and 8
  (a panel on a non-public repository sends its code only where the person running it
  answers for, and its outputs stay out of toki's tree).

## Context

The spec's N1 sets two targets for the calling agent's decisions, each in an audited sample
of 100 or more: one while toki only reports, a higher one before agents may act alone
(phase 3). Its monitoring asks for standing audits of the agent's decisions, and of applied
refactors in phase 3. The sweep's report waited on an audit of 100 of its findings.

ADR-0029 (2026-12-16) let a panel of agents stand in for a person at every one of these, on
the user's decision after the
[sweep usefulness experiment](../../experiments/logs/2026-12-15-phase1-sweep-usefulness.md),
whose 100 groups two blind Claude Opus judges and an adjudicator read: 92 of 100 agreed
before adjudication, 62 of 100 right. Two things in it now need restating:

- **It reads against ADR-0027.** ADR-0027, decision 5, says no agent acts alone, and that
  phase 3 needs a new rule in its own ADR. ADR-0029's consequences say that under N1's
  phase 3 gate a panel's audit "may let agents act without the user, with no person reading
  the sample". The spec's phase 3 entry needs both an audit and a new ADR, so read together
  the two ADRs did not say which governs.
- **Its model floor needs a ruling per model.** "Opus 5.5 or a later model at least as
  capable; the user decides whether a later model is" asks the user to rule on each new
  model before a panel may run on it.

On 2026-12-20 the user approved restating the ADRs in force one per subject, with the
model floor reworded (D5). An audit measures decisions; whether an agent may act on its own
is a decision for a person, under its own ADR. This ADR says so.

## Decision

In the context of the audits of precision that the spec's N1 and monitoring ask for, facing
an ADR that let a panel's audit open phase 3 by itself and asked the user to rule on each
new model, we decided for **audits by a person, an agent panel or both, under a panel's
written rules on the most capable generally available model, that measure decisions and
never on their own let an agent act without the user** (and against keeping a person's
audit as the only one, and against letting an audit open phase 3) to achieve precision
figures that can be measured and repeated, accepting that a panel's figure is a model's
reading of the code.

1. **An audit by a person, an agent panel, or both, counts.** Wherever an audited sample is
   asked for (N1's report-only target, N1's phase 3 target, the spec's standing audits of
   the agent's decisions and of applied refactors, and the audit that measures the sweep's
   report), an audit by a person counts, an audit by an agent panel under decision 2
   counts, and so does a mixed one. Every result names the kind of audit it rests on and,
   for a panel, its agreement rate.
2. **A panel's rules.**
   - **The model:** every judge runs on the most capable generally available model when the
     audit runs. The run records each judge's model id. No ruling per model is needed.
   - **Two blind judges:** at least two judges each judge every item on their own. No judge
     sees another's answers, the ground truth, or any later history of the code; nor, where
     they can be hidden, toki's scores or how it found the item (a cosine, a proof, a sweep
     group's layer).
   - **An adjudicator:** a third judge, on the same model terms, reads the code again and
     settles every item where the two differ. It may side with either judge or with
     neither.
   - **Definitions first:** the judges' prompts, the adjudicator's included, and the answer
     scale are written, and kept with the run, before any judge starts. The adjudicator
     judges by the same definitions as the two judges.
   - **What is reported:** the agreement rate between the two judges, the adjudicated
     items, and each judge's answers, beside the final figure.
   - **High-risk items judged right are listed for a person:** the report lists every item
     the panel finally judged right that is high risk, for a person to read. The panel's
     written definitions say what counts as high risk; at the least, every `extract`
     decision, since an extraction edits code outside the diff. A person's reading of them
     is a spot-check of the panel where an error costs most; the figure stands on the
     panel's answers.
3. **A panel is a review outside the package.** It is run by a coding session or an
   experiment, not by toki, which judges nothing and calls no model but the embedder
   (ADR-0035, decision 1; ADR-0034, decision 2). Where its code may go and where its
   outputs live is ADR-0034's (decisions 7 and 8).
4. **An audit measures; it does not clear.** No pass mark turns an audited report into
   something more than leads: the sweep's report, audited, is still leads that its reader
   decides one by one, as the caller decides the check's findings (ADR-0035, decision 4).
5. **A panel's audit is sufficient for phase 3's audit, and the audit is one condition of
   several.** Meeting N1's phase 3 target in a panel's audit under decision 2 meets phase
   3's audit condition, with no person reading the sample; a person's or a mixed audit
   meets it too. The audit is one of phase 3's entry conditions: it does not by itself let
   any agent act on a finding without the user. That needs a rule, measured, in its own
   ADR, which the user accepts (ADR-0035, decision 8). Until it is accepted, every change
   for a finding waits for the user's yes, whatever an audit found.
6. **The sweep usefulness experiment's panel counts, as the user ruled.** It ran before
   ADR-0029's rules and misses two of them: no judge's model id was recorded one by one
   (the session ran on Claude Opus 5.5, `claude-opus-5-5`, through the Agent tool's `opus`
   model), and the adjudicator had a clarification of worth that the two judges did not.
   The user decided on 2026-12-17 that it counts all the same: it is the audit of the
   sweep's report, 62 of 100 groups right, with 92 of 100 agreed before adjudication. Later
   panels meet every rule of decision 2.

### Alternatives considered

- **Keep a person's audit as the only one.** No precision figure came from one in the
  months the gates waited on it, and the user's own reviews did not separate right findings
  from wrong ones.
- **One agent's judgement.** It gives no measure of how far the reading can be trusted;
  two blind judges give an agreement rate, and the adjudicator a second reading of each
  disputed item.
- **Three judges and a majority vote.** The user preferred two blind judges and an
  adjudicator, which is what the sweep experiment ran.
- **Let a panel's audit open phase 3 on its own (ADR-0029's consequence).** It would let
  agents act without the user accepting the rule they act under; and it read against
  ADR-0027, decision 5, which this ADR's decision 5 and ADR-0035 settle.
- **Ask for a person's audit, or a person's reading of the sample, before phase 3.** The
  user ruled that a panel's audit is sufficient; a person reads only the high-risk items
  the panel judged right (decision 2).
- **Keep the floor at Opus 5.5 with a ruling per later model.** Every new model would wait
  on the user before a panel could run on it, for a question the recorded model id already
  answers.

## Consequences

- **Positive:** the precision figures N1 asks for can be measured, by a person or a panel,
  and the result says which. Phase 3's entry is no longer read two ways. A panel can run on
  a new model without a ruling.
- **Negative / accepted trade-offs:**
  - A panel's figure is a model's reading of the code, and may share the blind spots of the
    caller whose decisions it audits, which may be the same model family. Agreement between
    the judges is not accuracy: no panel's answers have yet been compared with a person's
    (a backlog item).
  - "The most capable generally available model" is judged when the audit runs, by whoever
    runs it; the recorded model id lets a reader disagree later.
  - Phase 3 needs more than an audit: a rule, measured, its own ADR and the user's
    acceptance.
  - No person need read a phase 3 sample: a person reads only the high-risk items the
    panel judged right, so an error the panel makes on a low-risk item goes unseen.
  - A panel costs model usage for each audit.
- **Invariants this protects:** every precision figure names the kind of audit behind it
  and, for a panel, its agreement rate and its judges' model ids; every high-risk item a
  panel judged right is listed for a person; no audit, of any kind,
  lets an agent act on a finding without the user; toki itself judges nothing.

## Decision map

Every decision of the ADR this supersedes, and where it is now.

| Old decision | Now |
|---|---|
| ADR-0029 d1 (a panel audit counts wherever an audited sample is asked for) | d1 |
| ADR-0029 d1, the model (Opus 5.5 or later; the user rules on a later model) | d2, reworded: the most capable generally available model when the audit runs, recorded by id |
| ADR-0029 d1, two blind judges, the adjudicator, definitions first, what is reported | d2 |
| ADR-0029 d2 (a panel on a non-public repository; its outputs out of toki's tree) | ADR-0034 d7 and d8 (mapped there) |
| ADR-0029 d3 (a person's audit counts, and a mixed one; a result names its kind) | d1 |
| ADR-0029 d4 (an audit does not change what a report is; no pass mark for the sweep) | d4 |
| ADR-0029 Amends line (ADR-0027 d12's 100 audited sweep findings count a panel's audit) | d1; ADR-0027 d12 itself goes to [ADR-0037](./0037-a-report-only-sweep-lists-copy-groups-for-a-reader-to-decide.md) |
| ADR-0029 consequence: the sweep experiment's panel counts by the user's ruling | d6 |
| ADR-0029 consequence: under N1's phase 3 gate a panel's audit may let agents act without the user | d5, narrowed: a panel's audit is sufficient for phase 3's audit, with no person reading the sample, and phase 3's other conditions (its own ADR among them) still apply; d2 adds the list of high-risk items judged right |
| ADR-0029 invariants (every figure names its audit and agreement rate; code reaches a model only on ADR-0014's and ADR-0027 d21's terms; toki judges nothing) | this ADR's invariants and d3; where code goes is ADR-0034's |

## References

- [Spec](../specifications/toki-diff-driven-similar-function-detection.md): N1, the
  phases and their gates, and monitoring.
- [ADR-0035](./0035-findings-are-facts-and-the-caller-decides-each-one.md): who decides a
  finding, and why no agent acts alone.
- [ADR-0034](./0034-code-goes-only-where-the-person-running-it-names.md): where a panel's
  code and outputs may go.
- The [sweep usefulness experiment](../../experiments/logs/2026-12-15-phase1-sweep-usefulness.md):
  the panel of decision 6, its prompts and answers in its run folder's `review/`.
