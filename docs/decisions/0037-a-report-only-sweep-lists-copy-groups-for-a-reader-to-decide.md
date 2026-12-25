---
kind: decision
date: 2026-12-20
status: current
---

# ADR-0037: A report-only `toki sweep` lists a commit's copy and near-copy groups as leads, and its reader decides each one

- **Status:** Superseded in part by [ADR-0044](./0044-the-driving-model-decides-and-acts-on-findings-without-asking.md)
  (decision 4, and the invariant on acting without the user; 2026-12-26); its other
  decisions in force. Accepted (2026-12-20), on the user's approval of the rationalisation plan
  that day and of its decision D2 (tuned values move out of ADRs). Written under autopilot;
  the user reads the text in the effort's report, and the merge answer is the acceptance.
- **Date:** 2026-12-20
- **Supersedes:**
  [ADR-0027](./0027-findings-are-facts-and-the-caller-decides.md), decisions 8 to 12, which
  restated [ADR-0015](./0015-report-only-sweep-for-copies-and-near-copies.md). Decision 12's
  clause "nobody treats the output as more than leads until 100 sweep findings are audited"
  is dropped: that audit ran (ADR-0041, decision 6) and an audited report is still leads
  (ADR-0041, decision 4), so the clause read as a gate that no longer existed. Decision 10's
  "no build for the commit" as a setup error is narrowed: the sweep makes a missing build
  ([ADR-0040](./0040-index-builds-the-vector-cache-and-the-embedder-identity.md), decision
  8), and only a build that cannot be found or made stops it. The sweep's high cut, top-k
  and copy-group floor are named as settings; their values are the configuration
  reference's. Decision 13 went to ADR-0034.
  The decision map below says where each went.
- **Builds on:** [ADR-0033](./0033-chains-of-filters-with-ports-and-two-composition-roots.md),
  decisions 1 and 3 (the sweep's chain of filters; `sweep_file.py` an adapter module with no
  port); [ADR-0034](./0034-code-goes-only-where-the-person-running-it-names.md), decisions 2
  and 8 (no model call but the embedder's; no non-public sweep report in toki's tree);
  [ADR-0035](./0035-findings-are-facts-and-the-caller-decides-each-one.md), decisions 4 and
  8 (the caller decides with the user's yes; no agent acts alone);
  [ADR-0041](./0041-precision-audits-by-a-person-or-an-agent-panel.md), decisions 1, 4 and 6
  (an audit measures the sweep's report and does not clear it);
  [ADR-0040](./0040-index-builds-the-vector-cache-and-the-embedder-identity.md), decisions 8
  and 9 (a command finds or makes the build it needs; a failed build stops a sweep).

## Context

The diff check sees only duplication a diff touches; the spec's F11 asks for a sweep of the
whole repository, which its phase 4 schedules after phase 3. ADR-0015 (2026-11-30) built a
report-only sweep ahead of that order, after step 1's audit found copies worth acting on that
no diff would show ([step 1 record](../records/2026/2026-11-29-sweep-step1.md)). ADR-0027
(2026-12-14) removed the judge from the sweep as from the check, and restated ADR-0015's
decisions as its decisions 8 to 13, beside the finding, the module map and egress, in one
316-line file.

Two things in that restatement need settling:

- **A gate that no longer gates.** ADR-0027, decision 12, kept ADR-0015's "nobody treats the
  output as more than leads until 100 sweep findings are audited". The
  [sweep usefulness experiment](../../experiments/logs/2026-12-15-phase1-sweep-usefulness.md)
  audited 100 groups with an agent panel (62 right), which the user ruled counts
  (ADR-0041, decision 6), and ADR-0029, decision 4, then said the report is still leads.
  Read together, decision 12 promised a change the audit did not bring.
- **Tuned values and stale wording.** The grouping's cut and sizes are config settings with
  values chosen in step 1, and decision 10's "no build for the commit" predates ADR-0022
  (now ADR-0040, decision 8), under which `toki sweep` makes the commit's build when none is
  published.

On 2026-12-20 the user approved restating the ADRs in force one per subject (D0), with tuned
values owned by the docs that own them (D2). This ADR restates the sweep.

## Decision

In the context of duplication already in a repository, which the diff check never shows,
facing a sweep whose decisions were restated inside the ADR on findings, with an audit gate
that had run and changed nothing, we decided for **a report-only sweep of one commit that
lists copy and near-copy groups with no verdict, leaves out declared deliberate copies,
writes to nothing but its report, and whose reader decides each group with the user's yes**
(and against waiting for the spec's phase 4, a sweep judge, or letting an audit turn the
report into more than leads) to achieve leads a person or a coding session can act on
today, accepting a second entry point and report schema, and a reader who reads groups that
are not worth changing.

1. **A report-only sweep, ahead of phase order.** `toki sweep` reads the build of one commit
   (`HEAD` by default), making it first when none is published (ADR-0040, decision 8), and
   reports its copy groups (units with equal fingerprints) and near-copy groups (units that
   are each other's nearest neighbours at or above a high cut, joined into connected groups),
   ranked. It is the second chain of filters in `pipeline.py`, beside the check (ADR-0033,
   decision 1): `group`, `deliberate`, the check's `suppress` per group, and `emit_groups`,
   over the existing ports. It has no container layer, no fact sources, no statement windows
   and no verdict, and it changes nothing the check reports. The spec's phase 4 is where the
   spec puts it; this sweep runs before it, report-only.
2. **What a group is, and how it is listed.** A unit is in scope when it is a function or
   block the check's noise filter keeps and lies under a source root. A group spans two or
   more functions. Each group is listed as pairs of its centre (the member with the highest
   summed cosine to the others) and each other member, with their cosine; no pair joins two
   units of one function. The unit that plays `new` in a pair is picked the same way on
   every run (the unexported one, else the later id), so two runs list the same pairs. The
   [pipeline reference](../reference/diff-check-pipeline.md#the-sweeps-groupunits-vectors-config---groups-scope)
   owns the grouping's detail: folding, masking and ranking.
3. **The cut and sizes are settings.** The near-copy cut (`sweep_near_cut`), the number of
   neighbours searched (`sweep_top_k`) and a copy group's size floor (`sweep_copy_nodes`)
   are config settings the sweep alone reads. The
   [configuration reference](../reference/configuration.md) owns their values and links the
   experiment that chose each; a new value is a new config version (N4), not a new ADR.
4. **The reader decides each group; the sweep writes only its report.** A person or a coding
   session reads the report and decides what to do with each group, with the repository at
   hand, as the caller decides the check's findings (ADR-0035, decision 4), and changes
   nothing without the user's yes. Nothing in it lets an agent act alone (ADR-0035,
   decision 8). The sweep writes nothing to the suppression list (F10), which stays the
   check's, and nothing else in the repository.
5. **Deliberate copies are declared in the target repository.** `.toki/sweep.toml`, read at
   the swept commit through the `Repo` port by an adapter module (ADR-0033, decision 3),
   holds `[[deliberate]]` entries, each with `paths` (two or more path globs) and a `reason`.
   A pair whose two units' files match two different globs of one entry is not reported, and
   a group left with no pair is dropped. The report counts the pairs and groups each entry
   left out. The file applies to the sweep only: the check never reads it, and it is kept
   apart from the suppression list. A malformed file stops the sweep (decision 6): a
   half-read file would report copies someone declared deliberate.
6. **N2 and N6, read for the sweep.** A sweep is not in the review stage, so the review
   stage's time budget does not apply, and it calls no model, so it has no call budget and
   no failed calls to count. It does not fail open: a setup error (a build of the commit that
   cannot be found or made, a malformed deliberate-copies file, a bad config, a unit the
   grouping cannot use) stops it with a clear error and writes no report.
7. **The report is leads, and carries no precision claim.** The report states facts: the
   commit, the config's version, the embedding model, the units in scope, and each group's
   members, pairs and cosines. It may carry reading aids computed with no model that refer to
   groups only by id; the [sweep report schema](../reference/diff-check-pipeline.md#the-sweep-report)
   owns its form. It claims no precision. An audit of the sweep's report measures it, by a
   person or a panel (ADR-0041, decision 1), and does not make it more than leads (ADR-0041,
   decision 4). Deliberate copies are left out of any precision count and reported as
   counts.

### Alternatives considered

- **Leave decisions 8 to 12 in ADR-0027.** ADR-0027's other decisions have gone to ADR-0034,
  ADR-0035 and [ADR-0038](./0038-a-module-map-from-the-repositorys-declarations-gives-stage-8-facts.md), so the sweep would be the last subject in a file about findings,
  still carrying the audit gate that had run.
- **Keep the audit clause, reworded as met.** It would say an audit had changed what the
  report is, which ADR-0041, decision 4, says no audit does.
- **Wait for phase 4.** As ADR-0015 found: the check's phases measure diff findings, not
  existing duplication, and waiting keeps the copies a sweep finds unseen for no gain in
  evidence.
- **Keep the cut and sizes in the ADR.** A measured better cut would then need an ADR,
  though the configuration reference and the step 1 log already trace them.

## Consequences

- **Positive:** one file says what the sweep is. Its settings can be re-tuned with a config
  version and an experiment, not an ADR. No clause promises a change an audit cannot bring.
- **Negative / accepted trade-offs:** a second entry point and a second report schema, built
  before the phases the spec puts first. The reader reads every group, many not worth
  changing (the panel found 62 of 100 right). A repository's deliberate copies that it has
  not declared are reported. A reader looking for the cut's value follows a link.
- **Invariants this protects:** the sweep writes nothing to the suppression list or the
  repository and changes nothing the check reports; no stage reads `.toki/sweep.toml`, an
  adapter does; no sweep pair joins two units of one function; a sweep calls no model but
  the embedder; a sweep that cannot set up writes no report; nothing in a sweep report lets
  an agent act without the user.

## Decision map

Every decision of the ADR this supersedes in part, and where it is now.

| Old decision | Now |
|---|---|
| ADR-0027 d8 (report-only sweep of one commit's build, copy and near-copy groups, ranked) | d1; building a missing build is ADR-0040 d8's |
| ADR-0027 d8 (centre and star pairs; no pair in one function; `new` picked the same every run) | d2 |
| ADR-0027 d8 (a second chain in `pipeline.py`, reusing `suppress` and the ports) | d1; the chain's shape is ADR-0033 d1 |
| ADR-0027 d8 (no container layer, fact sources, windows or verdicts; the check unchanged) | d1 |
| ADR-0027 d8, the high cut (and, as built, top-k and the copy floor) | d3; values moved to the [configuration reference](../reference/configuration.md) |
| ADR-0027 d9 (a person or session reads the report; nothing written to the suppression list) | d4 |
| ADR-0027 d10 (no review-stage budget, no call budget; a setup error stops it with no report) | d6; a missing build is made first (ADR-0040 d8), and only one that cannot be found or made stops the sweep |
| ADR-0027 d11 (`.toki/sweep.toml`, `[[deliberate]]`, counts; the sweep only) | d5 |
| ADR-0027 d12 (the report is leads; no precision claim; deliberate copies out of precision counts) | d7 |
| ADR-0027 d12 (nobody treats the output as more than leads until 100 sweep findings are audited) | lapsed: the audit ran (ADR-0041 d6) and an audit does not clear a report (ADR-0041 d4), cited in d7 |
| ADR-0027 d13 (no code to a model; a non-public sweep report not in toki's tree) | ADR-0034 d2 and d8 (mapped there) |
| ADR-0027 Supersedes line, ADR-0015 d1–d7 | through ADR-0027 d8–d13 above; ADR-0015 d7's judge clearance lapsed with the judge in ADR-0027 |

## References

- [Pipeline reference](../reference/diff-check-pipeline.md): the sweep's filters
  ([`group`](../reference/diff-check-pipeline.md#the-sweeps-groupunits-vectors-config---groups-scope),
  [`deliberate`](../reference/diff-check-pipeline.md#the-sweeps-deliberategroups-entries),
  [`emit_groups`](../reference/diff-check-pipeline.md#the-sweeps-emit_groupsgroups-store-config---tuplecandidategroup-)),
  the [sweep file](../reference/diff-check-pipeline.md#the-sweep-file) and the
  [sweep report](../reference/diff-check-pipeline.md#the-sweep-report).
- [Configuration reference](../reference/configuration.md): the `sweep_*` settings and the
  logs that chose them.
- [Running a sweep](../guides/running-a-sweep.md).
- [ADR-0015](./0015-report-only-sweep-for-copies-and-near-copies.md): the evidence and
  alternatives behind the sweep, with step 1's
  [log](../../experiments/logs/2026-11-29-sweep-step1.md) and
  [audit](../../experiments/logs/2026-11-30-sweep-step1-audit.md).
- The [sweep usefulness experiment](../../experiments/logs/2026-12-15-phase1-sweep-usefulness.md)
  and its [record](../records/2026/2026-12-15-sweep-usefulness.md): the panel audit of 100
  groups.
- [Spec](../specifications/toki-diff-driven-similar-function-detection.md): F10, F11, N1, N2,
  N6 and phase 4.
