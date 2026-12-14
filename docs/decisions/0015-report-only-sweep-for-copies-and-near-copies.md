---
kind: decision
date: 2026-11-30
status: superseded
---

# ADR-0015: A report-only `toki sweep` lists copies and near-copies across a repository, ahead of phase 4

- **Status:** Superseded by [ADR-0027](./0027-findings-are-facts-and-the-caller-decides.md) (2026-12-14). Accepted (2026-12-01)
- **Date:** 2026-11-30
- **Work record:** [the sweep, step 1](../records/2026/2026-11-29-sweep-step1.md) (the
  evidence this rests on)
- **Builds on:** [ADR-0001](./0001-pipes-and-filters-with-hexagonal-edges.md): the sweep is
  a second chain of filters in `pipeline.py`, and its file reads stay in adapters.
  [ADR-0007](./0007-claude-judges-for-any-target.md): the judges' clearance, which decision 7
  extends to sweep pairs. [ADR-0010](./0010-judge-filters-invoking-llm-decides.md): the
  judge filters and the reader decides, with the user's yes.
  [ADR-0012](./0012-module-map-from-repository-declarations.md): a file the target
  repository declares, read through the `Repo` port at the commit.
  [ADR-0014](./0014-experiments-send-cleared-target-code-to-an-llm.md), decision 4: no data
  from a non-public repository in toki's working tree.

## Context

The diff check sees only duplication that a diff touches. Spec F11 asks for a full-repo
sweep, and the spec's phase 4 schedules it after the phase 3 gate, with `consolidate_cluster`
and a findings schema that lists several matches. Phases 1 to 3 have not run.

Step 1 of [the sweep design](../backlog/sweep-design.md) was a logged experiment on hono and
on the first-use trial repository. It failed its rule: the container layer found nothing
worth acting on, and the copy and near-copy layers failed pooled with hono. The user then
audited all 64 delivered unit-layer groups
([audit entry](../../experiments/logs/2026-11-30-sweep-step1-audit.md)). Pooled, copies are
20 of 35 and near-copies 22 of 29, so step 1 still fails. Most of the misses are hono's
deprecated core adapters, which copy their successor packages on purpose until the next
major version removes them. With those deliberate copies left out, copies are 20 of 20
(Wilson 0.84–1.00) and near-copies 22 of 24 (0.74–0.98). These samples are far short of N1's
100 audited findings. On 2026-11-30 the user asked for a smaller step 2 outside step 1's
rule: copies and near-copies only, report-only, with a way to declare deliberate copies,
and no container layer.

Building it raises questions the spec and the existing ADRs do not settle:

- **Phase order and verdicts.** Phase 4 comes after the phase 3 gate. Before phase 4 the
  verdict set excludes `consolidate_cluster`.
- **Who reads sweep findings.** The spec leaves this open. Its verdict table says
  `intentional` adds the pair to the suppression list, which a sweep would fill with every
  deliberate copy in the repository.
- **N2 and N6.** The check's time budget (`time_budget_s`, 120 s) and its budgeted judge
  would end a sweep early: step 1 took 203 and 255 judge calls, about 15 to 20 minutes per
  repository. Fail-open returns no findings on error, which would throw away a long sweep's
  judged pairs.
- **Copies under `p1`.** In phase 0, `p1` called 5 of 11 exact copy groups `intentional`
  ([backlog](../backlog.md#verbatim-copies-judged-intentional)).
- **Deliberate copies.** The suppression list (F10) is per pair, keyed by both fingerprints,
  with vectors and drift. It cannot say "everything under these two paths".
- **One function, two members.** A group is a connected component, so the unit at its centre
  and another member can sit in one function. In step 1, 9 of 97 hono near-copy pairs did
  ([log](../../experiments/logs/2026-11-29-sweep-step1.md#metrics)).
- **Clearance.** ADR-0007's reason is that the judge sends code the coding agent has already
  sent. A sweep sends any pair in the repository, not a diff's.

## Decision

In the context of finding duplication already in a repository, facing a spec that places the
sweep after phase 3 and a step 1 that passed only with deliberate copies left out, we decided
for **a report-only `toki sweep` of the copy and near-copy layers, now, with its own call
budget, a declared deliberate-copies file, and no precision claim** (and against waiting for
phase 4, building the container layer, or writing sweep verdicts to the suppression list) to
achieve a list of leads a person or a coding session can act on today, accepting a second
entry point and a report schema of its own before phases 1 to 3 have measured anything.

1. **A report-only sweep, ahead of phase order.** `toki sweep --rev <commit>` scans the
   built index of one commit for copy groups (equal fingerprints) and near-copy groups
   (mutual nearest neighbours above a high cut), judges them, and writes a ranked JSON
   report of groups. It is a second chain of filters in `pipeline.py` beside the check,
   reusing the `suppress` and `judge` stages and the existing ports, plus one port method
   that lists a build's unit ids. It has no container layer, no fact sources and no
   statement windows. The verdict set is unchanged: no `consolidate_cluster`, which still
   waits for phase 4. The check's findings JSON, verdicts and delivery are unchanged.
2. **A person or a coding session reads the report; the sweep writes nothing to the
   suppression list.** The reader decides what to do with each group, with the repository
   at hand, and edits nothing without the user's yes (ADR-0010). A sweep verdict of
   `intentional` does not add the pair to the suppression list, despite the spec's verdict
   table: F10's list stays the check's, written by what writes it today. Groups judged only
   `not_similar` are left out of the report.
3. **N2 and N6, read for the sweep.** A sweep is not in the review stage, so the review
   stage's time budget does not apply. It has its own budget of judge calls,
   `sweep_judge_budget`, 300 by default (step 1's 150 per layer, over two layers). It
   judges whole groups in queue order and skips a group that would pass the budget, which
   stays unjudged, then goes on to the groups after it that fit. A judge call that fails
   leaves its pair unjudged; failed calls are counted and reported, and after three failed
   calls in a row the sweep stops judging, leaving the groups not yet judged unjudged. It
   keeps every pair it judged, and says how many groups it judged, skipped for the budget
   and how many calls failed; when it made calls and every one failed, it still writes its
   report but exits 1. A setup error (no build for
   the commit, a malformed deliberate-copies file, a bad config) stops the sweep with a
   clear error and writes no report. The check's N2 and N6 are unchanged.
4. **Copies are judged under `p1` like near-copies; no pair joins two units of one
   function.** Each group is judged as pairs of its centre (the member with the highest
   summed cosine) and each other member, skipping a member in the centre's function. The
   unit that plays `new` is picked the same way every run (unexported first, then the later
   id), so the verdict cache answers a second run. A group is delivered when any of its
   pairs is judged `reuse_existing` or `extract_shared`. A group with no such pair and at
   least one pair judged `intentional`, copy or near-copy, is listed in a section of its own,
   not dropped, because `p1` is known to call real copies `intentional`. There is no judge-free path for copies yet.
5. **Deliberate copies are declared in the target repository.** `.toki/sweep.toml`, read
   at the commit through the `Repo` port by an adapter, as ADR-0012's override is, holds
   entries of the form `[[deliberate]]` with `paths` (two or more path globs) and `reason`.
   A pair whose two units match two different globs of one entry is not judged or reported,
   and a group left with fewer than two members is dropped. The report counts the pairs and
   groups each entry suppressed. The file applies to the sweep only; the check does not
   read it, and F10's suppression list stays separate.
6. **No precision claim.** The report is a list of leads on step 1's small audited samples,
   not a measured result. Deliberate copies are left out of any future precision count and
   reported as counts. Nobody treats the output as more than leads until 100 sweep findings
   are audited (N1).
7. **ADR-0007 covers sweep pairs, and private output stays out of this tree.** Both judges
   are cleared for a sweep of any repository the harness's coding agent works on, under the
   account's accepted terms, as for the check: the agent may already read and send any file
   in that repository, so a pair from anywhere in it adds no new recipient. A sweep report
   from a non-public repository is never written inside toki's working tree
   (ADR-0014, decision 4); a public target's, such as hono's, may be.

### Alternatives considered

- **Wait for phase 4.** The check's phases measure diff findings, not existing duplication,
  and step 1 already found copies worth acting on that no diff will show. Waiting keeps them
  unseen for no gain in evidence about the sweep.
- **Build the container layer too.** Step 1 gave it no support: 2 delivered file pairs,
  neither worth acting on, and no block finding reached through a container.
- **Write `intentional` sweep verdicts to the suppression list.** Fills the check's list
  with every deliberate copy a repository holds, on verdicts `p1` gets wrong for copies, and
  F10's entries cannot express a path-level declaration anyway.
- **Use the review stage's time budget and fail-open.** Ends every sweep of a real
  repository early and discards its judged pairs; nothing waits on a sweep.
- **Report copies without judging them.** Step 1's copies include deliberate ones and pairs
  that call different functions, since the fingerprint abstracts identifiers. A judge-free
  path waits for [proof by normalised hash](../backlog.md#prove-copies-by-normalised-hash-before-the-judge).
- **Mark deliberate copies per pair in the suppression list.** Needs one entry per pair,
  each tied to vectors that drift, where hono's case is one declaration: "the core adapters
  copy the adapter packages".

## Consequences

- **Positive:** existing copies and near-copies can be listed for any built commit with one
  command. Deliberate copies are declared once, in a file reviewed with the code, and stop
  showing up. A sweep never touches the check's output, settings or suppression list.
- **Negative / accepted trade-offs:** a second entry point and a second report schema, built
  before the phases the spec puts first. The report's precision is unknown beyond step 1's
  samples. A sweep of a private repository sends any pair in it to Anthropic, on ADR-0007's
  reasoning. Deliberate copies a repository has not declared are reported, and `p1` may call
  them anything.
- **Invariants this protects:** the sweep writes nothing to the suppression list and does
  not change the check's findings, verdict set or config. No stage reads
  `.toki/sweep.toml`; an adapter does. A sweep judge call never pairs two units of one
  function. A sweep stays within `sweep_judge_budget` judge calls. No sweep output from a
  non-public repository is written in toki's working tree.

## References

- [The sweep design](../backlog/sweep-design.md), section 3, step 2.
- Step 1's entries: [Question and public half](../../experiments/logs/2026-11-29-sweep-step1.md),
  [hono rerun](../../experiments/logs/2026-11-30-sweep-step1-hono-rerun.md),
  [private half and Decision](../../experiments/logs/2026-11-30-sweep-step1-private.md),
  [the user's audit](../../experiments/logs/2026-11-30-sweep-step1-audit.md).
- [The spec](../specifications/toki-diff-driven-similar-function-detection.md): F10,
  F11, N1, N2, N5, N6, phase 4 and the verdict table.
- The algorithms the sweep ports, not imports: `experiments/sweep.py` and
  `experiments/sweep_judge.py`.

## Amendment, 2026-12-05

[ADR-0018](./0018-rename-yotadiff-to-toki.md) renamed the project from yotadiff to toki and
replaced the name in this ADR in place, `.yotadiff/sweep.toml` becoming `.toki/sweep.toml`,
as a one-off exception to "never edited". What each decision says is unchanged.

## Amendment, 2026-12-05 (clearance)

[ADR-0020](./0020-judge-clearance-names-no-harness.md) rewords ADR-0007's first condition
so that it names no harness. Where this ADR says "the harness's coding agent", read "a
Claude coding agent", whatever runs toki. A run by hand on a repository no such agent works
on is outside the clearance.
