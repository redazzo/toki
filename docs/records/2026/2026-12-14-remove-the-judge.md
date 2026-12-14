---
kind: record
date: 2026-12-14
status: current
---

# The judge removed: findings state facts, and the caller decides

**Date:** 2026-12-14 · **Status:** done on the branch `feat/remove-judge` (sessions S1 to
S10 and the close-out), awaiting the user's review, commit and merge; the version bump (D10)
and pushing the tag `judge-final` come with the merge.
**Design:** [ADR-0027](../../decisions/0027-findings-are-facts-and-the-caller-decides.md).
**Before it:** [Families of copies as facts](./2026-12-13-families-as-facts.md).

The `p7` test (pull request #89) showed the LLM judge's opinions (its verdict, its scope, its
"X lacks Y" claims) to be the least reliable part of a finding, while the calling agent
already decided each finding by reading the repository. The user decided to remove the
judge: a finding says only how the pair was found (a proof, or a cosine with the embedding
model) and where each side is, and the caller decides. The work ran as one autopilot effort.

How it works now: [ADR-0027](../../decisions/0027-findings-are-facts-and-the-caller-decides.md)
for the design, the [pipeline reference](../../reference/diff-check-pipeline.md) for the
check and the sweep, the [configuration reference](../../reference/configuration.md#versions)
for `v6`, and `src/toki/instructions.md` for what a coding session is told. This record
holds what was built, in what order, and what was decided on the way.

## What was built

All on `feat/remove-judge`, cut from `main` at `fe4644e`; nothing is committed yet, so no
step has a commit of its own.

| Step | What |
|---|---|
| S1 | The cut measured on 296 saved check runs (1,124 distinct pairs), with no judge or model call: real copies lost per cut 0.70 none, 0.71 two, 0.75 seven, 0.80 seventeen ([entry](../../../experiments/logs/2026-12-14-phase1-v6-cut.md)). |
| S2 | ADR-0027 (21 decisions); ADR-0007, 0012, 0015, 0020 and 0024 superseded, ADR-0016, 0017 and 0021 amended; the spec's requirements, stages, findings example, phases and measures rewritten for factual findings. |
| S3 | Tag `judge-final` on `fe4644e` (local; pushed only at integration, with the user's yes); eight judge-only experiment runners and their tests deleted; `experiments/README.md` says how to re-run the entries that judged. |
| S4 | `src/toki/configs/v6.toml`, `v5` without the judge's keys and with its 0.70 cut, the default of `check`, `sweep` and `setup`; this repository's `.toki/config.toml` extends it. |
| S5 | The check path without the judge: `Finding` holds facts only (`kind`, both units, ranges, scores, `embedding_model`, proof, company, `existing`); a cosine finding's lines are both units whole; no delivery rule or scope; no verdict cache in `suppress`; the text output's `compared with` line and `proof` or `cosine <score> (<model>)` per finding. |
| S6 | `toki sweep` without the judge: every group left after deliberate copies and the suppression list is reported with its pairs' cosines, no verdict, budget or failed calls. |
| S7 | The judge stage, the `Judge` port, both judge adapters, the API key lookup, the verdict types and the judge's `Config` fields deleted; a judge key in any config is ignored with one warning; `toki status` and `toki setup` lose their judge lines; `anthropic` moves to the dev group, barred from the package by an import contract; `claude_cli.py` moves to `experiments/`. |
| S8 | The instruction text for factual findings (decision rules kept; no verdict, scope or "where it may run"); this repository's `CLAUDE.md` section rewritten by `toki setup`; the guides, `README.md`, the definition of done and the principles. |
| S9 | The public site's pages; the backlog: 21 entries and 4 parts closed or replaced, the rest reworded; this record. |
| S10 | The trial of factual findings: the family rule trial's six cases rerun on the built tool under `v6` and the shipped instruction text (criterion A12; [entry](../../../experiments/logs/2026-12-14-phase1-facts-caller-trial.md)). |
| Close-out | The docs ledger worked through: reference docs re-read against the final code, old names grepped out of the live docs, the backlog's new entries (trial allow-lists among them), this record finished. |

Tests: the pipeline, CLI, config, sweep and status tests were changed with each step
(`tests/test_pipeline.py`, `tests/test_cli.py`, `tests/test_repo_config.py`,
`tests/test_sweep_pipeline.py`, `tests/test_status.py` among them);
`test_instructions_prints_the_shipped_text` in `tests/test_cli.py` bars judge, verdict, scope and
Anthropic from the instruction text. `scripts/check` passed after every session.

## What the trial found

S10 reran the [family rule trial](../../../experiments/logs/2026-12-13-abstractions-family-rule-trial.md)'s
six cases (E1 to E4, K1, K2, on hono and redis-py) with one `claude -p` session each, the
same model and method, on the built tool with no judge; E1 ran on a planted finding, since
search scope still misses it, as before.

- **Decisions.** The caller matched the maintainers' later change in **6 of 6** cases,
  against the judged trial's 4 of 6, none worse: so A12 holds. K1's gain comes from the
  instruction's rule against extracting a smaller part of a pair, E3's from toki now showing
  the copies (with the judge gone, toki showed them in 3 of the 4 extract cases, against 1).
  A paired run would separate the text's effect from the format's.
- **Reading load.** The cost moved to reading: **89 findings** shown over the six sessions
  (4 to 38 a session; the judged trial showed at most 4 each), 83 of them kept, and sessions
  about 40% dearer. $6.05 in all, against $6.06.
- **Time.** Checks took 33 to 107 s, each building its index in a fresh home, far under
  `v6`'s 1,800 s budget, which stays until reused indexes and large diffs are timed.
- **Outside the scoring.** In the planted E1 session, `npx tsc` fetched and ran an unrelated
  npm package named `tsc`: the trial's allow-list permits `npx`
  ([backlog](../../backlog.md#trial-sessions-may-fetch-and-run-packages)).

## Decisions taken along the way

- **Remove the judge from both commands** (D0, D1). Keeping it as a hidden gate was the
  alternative; the user chose removal, for `toki check` and `toki sweep` alike.
- **The cut stays 0.70** (D11, the user's; it replaced D2's 0.75 and D7's rule). S1 found
  that 0.75 loses seven real copies, not the one an earlier record counted, and that 0.71
  barely filters (callers see about 91% of what the judge read). So `v6` keeps `v5`'s cut,
  losing no copy, and N1 rests on proofs and the caller's decisions (ADR-0027, decision 6).
- **A cosine finding points at both units whole** (D3), so no cosine pair is dropped as
  outside the changed lines; a proof keeps its run's lines.
- **Tag, then delete the judge's experiment code** (D4): logs stay, and the tag
  `judge-final` holds the code that re-runs them.
- **Old configs' judge keys are ignored with a warning** (D5), so repositories set up under
  `v2` to `v5` keep working.
- **The finding names the model and the config version, not a prompt** (D6): the config
  version pins the embedding instruction.
- **`claude_cli.py` leaves the package** (D8, assumed): it moved to `experiments/`, so the
  package holds no code that sends code to a model (ADR-0027, decision 20).
- **The store's `verdicts` table stays, unused** (D9, assumed), with no schema bump, so homes
  keep their indexes; it goes with the next schema change.
- **ADR-0012 was superseded, not amended** (S2): a third amendment would have forced it. ADR-0001
  was left as it is: dropping the `Judge` port changes none of its decisions.
- **Backlog entries made moot were deleted, their anchors kept** (S9): each closed entry's
  old anchor sits on the entry that replaced it, or on the nearest one, which names what was
  closed, so records and logs that link to it still land.

## Changes from the plan

- S5 and S7 ran over the session size (about 22 and 45 files) and were not split: the
  planned splits would have left failing tests between halves.
- S4 left the full ignore of judge keys (A6) for S7, since the judge still read them until
  the stage was deleted.
- The plan named one branch per session; under autopilot every session ran on
  `feat/remove-judge`, uncommitted, to land as one change.

## What is left

- The user's review, commit and merge; the version bump (D10: 0.6.0 recommended) and pushing
  the tag `judge-final` with it. The public site still names release 0.5.0 until the bump.
- The definition of done's sections 2 and 3 (D12) are for the user to settle.
- Measuring the caller's decisions —
  [backlog entry](../../backlog.md#nothing-measures-the-callers-decisions)
- More findings to read under `v6` —
  [backlog entry](../../backlog.md#more-findings-to-read-under-v6)
- Timing a judge-free check and re-deriving `time_budget_s` —
  [backlog entry](../../backlog.md#time-a-judge-free-check-and-re-derive-time_budget_s)
- A gate for phase 3 —
  [backlog entry](../../backlog.md#phase-3-has-no-gate-since-the-delivery-rule-went)
- The unused public surface and `verdicts` table —
  [public surface](../../backlog.md#the-module-maps-public-surface-feeds-only-its-digest),
  [table](../../backlog.md#the-stores-verdicts-table-is-unused)
- Dropped pairs in saved runs —
  [backlog entry](../../backlog.md#a-run-does-not-save-its-dropped-pairs)
- Trial allow-lists that let a session fetch and run packages —
  [backlog entry](../../backlog.md#trial-sessions-may-fetch-and-run-packages)
