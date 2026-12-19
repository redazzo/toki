---
kind: decision
date: 2026-12-16
status: superseded
---

# ADR-0029: An agent panel may audit precision in place of a person

- **Status:** Superseded by [ADR-0034](./0034-code-goes-only-where-the-person-running-it-names.md) (decision 2) and [ADR-0041](./0041-precision-audits-by-a-person-or-an-agent-panel.md) (decisions 1, 3
  and 4; 2026-12-20). Accepted (2026-12-16), on the user's decision that day, after the sweep
  usefulness experiment's 100 groups were judged by a panel of Claude Opus agents at their
  request.
- **Date:** 2026-12-16
- **Amends:** [ADR-0027](./0027-findings-are-facts-and-the-caller-decides.md), decision 12,
  which carries over [ADR-0015](./0015-report-only-sweep-for-copies-and-near-copies.md)'s
  decision 6 (ADR-0027 supersedes ADR-0015, so only ADR-0027 is amended): "until 100 sweep
  findings are audited (N1)" now counts an audit by an agent
  panel under decision 1 below. The spec's N1 says the same of its "human-audited sample"
  for both targets.

## Context

ADR-0027, decision 12, keeps the sweep report as leads "until 100 sweep findings are
audited (N1)". The spec's N1 sets two targets for the calling agent's decisions, each in a
"human-audited sample of 100 or more": at least 80% right while toki only reports, and at
least 90% before agents may act alone (phase 3). No person-audited sample of either kind
exists. The user's reviews so far have been short, by reading, and did not separate one
finding from another: in the caller rerun they called all 89 findings right.

In the [sweep usefulness experiment](../../experiments/logs/2026-12-15-phase1-sweep-usefulness.md)
(2026-12-15/16) the user asked for its 100 sampled groups to be judged by Claude Opus agents
rather than by themselves. The agents worked as a panel. Two judges each read every group's
code from the entry's definitions, working independently: neither saw the other's answers
and neither saw ground truth. A third judge settled the 18 groups where they differed. The
two agreed on the answer for 92 of 100 groups. The entry still had to say that no
person-audited precision claim followed. The user then decided that a panel like this one,
on a model at least as capable as Opus 5.5, counts as the audit.

## Decision

In the context of the precision audits that ADR-0027 and the spec's N1 require, facing
samples of 100 findings or decisions that no person has the time to audit, we decided for
**letting a panel of agents on Claude Opus 5.5 or a more capable model stand in for the
human audit, at every gate N1 names** (and against keeping a person's audit as the only
one, and against a single agent's judgement) to achieve precision figures that can be
measured and repeated, accepting that the figures are a model's reading of the code and not
a person's.

1. **A panel audit counts as the audit.** Wherever ADR-0027 or the spec's N1 asks for an
   audited or human-audited sample (decision 12's 100 sweep findings, N1's report-only
   target, and N1's phase 3 gate), and in the spec's standing audits (of the agent's
   decisions, and of applied refactors in phase 3), an audit by an agent panel counts, when
   all of these hold:
   - **The model:** every judge runs on Claude Opus 5.5, or a later model at least as
     capable; the user decides whether a later model is. The run records each judge's model
     id.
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
2. **Code goes only where it may.** A judge reads the code it audits, so a panel on a
   non-public repository sends that code to a model. That needs the repository to meet the
   conditions of ADR-0027, decision 21 (ADR-0014). Its outputs stay out of this tree
   (ADR-0014, decision 4).
3. **A person's audit still counts,** and so does a mixed audit. A result says which kind of
   audit it rests on.
4. **An audit does not change what a report is.** Decision 12 sets no pass mark for the
   sweep's audit: an audited report is still leads, which the caller decides one by one, as
   it decides the check's findings. An audit measures the report; it does not clear it.

### Alternatives considered

- **Keep the person's audit only.** No precision figure has come from it in the months that
  ADR-0015 and ADR-0027 have waited on it, and the user's own reviews have not separated
  right findings from wrong ones.
- **One agent's judgement.** It gives no measure of how far the reading can be trusted. Two
  blind judges give an agreement rate, and the adjudicator gives each disputed item a
  second reading of the code.
- **Three judges and a majority vote.** Not chosen. The user preferred two blind judges and
  an adjudicator, which is what the sweep experiment ran.

## Consequences

- **Positive:** the precision figures that N1 and decision 12 wait on can now be measured.
- **The sweep experiment's panel counts by the user's decision, as an exception.** It ran
  before this rule and misses two of decision 1's conditions: its judges ran on the Agent
  tool's `opus` model in a session on Claude Opus 5.5 (`claude-opus-5-5`), but no judge's
  model id was recorded one by one; and the adjudicator was given a clarification of worth
  that the two judges were not (its prompt is kept in the run folder's `review/`). The
  clarification bears on worth only, not on right, partly or wrong. The user decided
  (2026-12-17) that it counts all the same: it is the sweep report's audit under decision
  12, 62 of 100 groups right, with 92 of 100 agreed before adjudication. Later panels meet
  every condition.
- **Negative / accepted trade-offs:**
  - A panel's figure is a model's reading of the code. It may share the blind spots of the
    agent whose decisions it audits, which is the same model family. Agreement between the
    judges is not accuracy: no panel's answers have yet been compared with a person's
    (a backlog item).
  - Under N1's phase 3 gate, the panel's audit may let agents act without the user, with no
    person reading the sample. That is the gate a person's audit guarded, and the user chose
    to include it, after the PR review asked whether to leave it out (2026-12-17).
  - A panel costs model usage for each audit.
- **Invariants this protects:**
  - Every precision figure names the kind of audit behind it and its agreement rate.
  - Code reaches a model only on the terms of ADR-0014 and ADR-0027, decision 21.
  - toki itself still judges nothing and sends code to no model (ADR-0027, decision 20).
    The panel is a review outside the package, run by a session or an experiment.

## References

- [ADR-0027](./0027-findings-are-facts-and-the-caller-decides.md), decision 12, amended; and
  [ADR-0015](./0015-report-only-sweep-for-copies-and-near-copies.md), decision 6.
- The spec's N1:
  [toki-diff-driven-similar-function-detection.md](../specifications/toki-diff-driven-similar-function-detection.md).
- The [sweep usefulness experiment](../../experiments/logs/2026-12-15-phase1-sweep-usefulness.md),
  its panel prompt and answers in its run folder's `review/`.
- [ADR-0014](./0014-experiments-send-cleared-target-code-to-an-llm.md), on where private data may
  go.
