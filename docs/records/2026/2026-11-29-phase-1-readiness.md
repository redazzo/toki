---
kind: record
date: 2026-11-29
status: current
---

# Phase 1 readiness: outcome labels, index reuse, review script, upgrades and cached vectors

**Date:** 2026-11-29 · **Status:** open, on `feat/phase1-readiness`
**Before it:** [First use with Yotamake](./2026-11-25-first-use-with-yotamake.md),
[Incremental index](./2026-11-25-incremental-index.md).

The first-use trial and the incremental index left backlog items that should land before
phase 1's report-only rollout: outcome events that blamed the guardrail for pairs the judge had
dismissed, a re-index that failed running checks of the same base open, rough edges in
`scripts/review.py`, no written upgrade step, and no measurement of judged findings on cached
vectors. This effort cleared them, in seven sessions on one branch, landing as one commit.

How it works now: the pipeline reference
([stage 8](../../reference/diff-check-pipeline.md#8-merge_emitpairs-store-config-module_map---tuplefinding-),
[composition and CLI](../../reference/diff-check-pipeline.md#composition-pipelinepy-and-clipy)),
[ADR-0013](../../decisions/0013-index-if-missing-reuses-a-published-build.md),
[Checking a diff](../../guides/checking-a-diff.md) and
[Upgrading yotadiff](../../guides/upgrading-toki.md). This record holds what was built, in
what order, and what was decided on the way.

## What was built

All on `feat/phase1-readiness`, under autopilot.

| Step | What |
|---|---|
| S1 | `merge_emit.check_ranges` lets every `not_similar` pair pass, so on a modified unit it is a `log` finding (event `logged`, `failed: verdict`) rather than a `dropped_by_guardrail` drop. In the trial 281 of 285 such drops were these pairs |
| S2 | [ADR-0013](../../decisions/0013-index-if-missing-reuses-a-published-build.md): the re-index race is fixed by opt-in reuse, amending ADR-0009; plain `index` still rebuilds |
| S3 | `yotadiff index --if-missing`: `pipeline.reusable_build` (the commit's build under the config version, unless it lacks wanted windows), looked up before any model loads; `IndexResult.reused`; the summary gains `build` and `reused`. `scripts/review.py` passes the flag, so a run builds its base only once |
| S4 | An empty base raises `NothingToIndexError`, and `yotadiff index` exits 3; `review.py` reports `not checked` (run status `not_checked`; renamed from "nothing to compare" in review, since stage 4 would have compared the diff with itself), falls back to `refs/remotes/origin/<main>` (`main_ref` in `run.json`), and resolves git paths without `--path-format=absolute` (git before 2.31). Data-directory hashes are unchanged on current git |
| S5 | The [upgrade guide](../../guides/upgrading-toki.md): copy the data directory, upgrade, plain `index` per base and config version, one check, query `failure` events; names what is not detected. No code change |
| S6 | `fragment_built_check` rerun on the vector cache ([log](../../../experiments/logs/2026-11-29-fragment-built-check-rerun.md)) |
| S7 | `experiments/cached_judged_check.py`: judged findings on a cached index against a fresh one ([log](../../../experiments/logs/2026-11-29-phase1-cached-judged-check.md)); `align_grid.captured_run` takes a data directory |

Tests: `tests/test_merge_emit.py` (modified `not_similar` pairs logged, with or without ranges
outside the changed lines), `test_pipeline.py` (`reusable_build`'s lookup rules, missing windows
rebuild, the reused result's summary), `test_cli.py` (the flag, the summary, exit 3; reuse
returns the same build, loads no model and prunes nothing; plain `index` rebuilds; a check
survives an `--if-missing` index of its base), `test_review.py` (one
index per base, empty base, origin-only clone, git paths), `test_cached_judged_check.py`.

## What was measured

- **S6, A7 on the vector cache: pass.** 472 of 472 cases agree, with every outcome of the
  2026-11-25 run. But two builds of one commit and config were not bit-identical: about half
  the index vectors moved (cosine at least 0.9993), and 164 of 438 best window scores moved by
  more than the experiments' 5e-5 `NEAR` margin, up to 0.0067. No score sat close enough to
  0.75 to cross it. Whether the cache or GPU nondeterminism moved them is not separated.
- **S7, judged findings on a cached index: pass.** With the commit 100 back seeded into the
  cache (823 of 1002 vectors reused), all 90 sampled cases gave the same findings as a fresh
  build, and both arms reproduce the 2026-11-23 rows at 0.65. Cached against fresh cosines
  moved by up to 0.0056. Two pairs needed a fresh verdict, both `not_similar`. ADR-0009's
  acceptance of batch noise extends to judged findings under v1.

## Decisions taken along the way

- **A dismissed pair on a modified unit is a `log` finding (D1),** as on added units, rather
  than dropped silently or given a new outcome name: `findings.json` grows, but a guardrail
  drop now always means the check removed a pair that claimed a similar region. Stores written
  before the change keep `dropped_by_guardrail` (`outside_changed_lines`) events for those
  pairs, so outcome counts across the change are not comparable. Events record the config
  version but not the code version, so only `logged_at` separates the two: the phase 1 audit
  starts from a fresh store or a noted cut-over time.
- **Opt-in reuse, not keeping each commit's previous build (D2),** recorded as ADR-0013.
- **No guard for two concurrent first `--if-missing` builds of one commit (D3);**
  `review.py`'s lock covers its own runs.
- **Exit code 3 for an empty base (D4),** reported by `review.py` as not checked, not as
  a failure.
- **Builds still record no yotadiff version (D5);** the upgrade guide re-indexes without
  `--if-missing` after an upgrade instead.
- **The cached judged check reuses logged verdicts (D6)** and judges afresh, through the CLI,
  only pairs newly over 0.65, on the sampled 30-case sets.
- **The S7 runner pins the phase 0 judged directories** and reads a copy of each store: fields
  added to `Config` since phase 0 moved the default directory hash, and opening an old store
  migrates it in place.

## What is left

- Concurrent first `--if-missing` builds — since fixed ([ADR-0022](../../decisions/0022-index-builds-on-demand-under-a-lock.md), decision 7: a lock per build key)
- Builds do not record the yotadiff that made them — since fixed ([ADR-0022](../../decisions/0022-index-builds-on-demand-under-a-lock.md), decision 4: an index format number in the build key)
- Build-to-build score drift is wider than `NEAR` — [backlog entry](../../backlog.md#two-builds-of-one-commit-and-config-give-different-scores)
- Phase 0 experiment scripts no longer find their judged stores — [backlog entry](../../backlog.md#phase-0-experiment-scripts-no-longer-find-their-judged-stores)
- `ensure_index` lacks the windows rule — since fixed ([Runner](../../../experiments/README.md#runner): it calls `pipeline.reusable_build`)
