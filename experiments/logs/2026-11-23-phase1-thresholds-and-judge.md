# Phase 1: starting embedding threshold and judge-model check

The `config/v1.toml` settings that E1–E4 leave open (spec, "Evaluation and rollout":
phase 0 sets "starting thresholds"; D5: check the judge model on a sample). Run on
2026-11-23 from branch `feat/phase1-config`, on top of `a164286` (main after PR #14). Same
machine as E1–E4 (RTX 3050 Laptop, 4 GB): Qwen3-Embedding-0.6B on the GPU in bf16; the judge
through the `claude` CLI.

## Question

1. **`embedding_threshold`.** Stage 4 drops candidates below it before the judge, and the
   delivery rule reads it as the embedding score. Rule, written before the sweep: **the
   highest round cut (to 0.05) that keeps every hit of the judged runs on all three sets.**
   Precision is not the criterion: phase 1 is report-only and the judge sets precision; the
   cut saves judge calls and latency.
2. **`judge_model`** (D5: Claude Sonnet 5.5, "check precision against Opus 5.5 on a sample").
   Rule: **move to Opus 5.5 only if it flags more right pairs or fewer wrong ones on the
   sample by more than a fresh Sonnet call moves from Sonnet's logged verdicts;** otherwise
   keep Sonnet (cheaper, faster, and the model phase 0 measured).
3. **`time_budget_s`** (interim, D41): long enough that a judged check does not fail open
   in the report-only phase; phase 1 sets N2.

## Arms

- Threshold: one arm, `experiments/configs/e1-original-none.toml` (E1's choice, D32; E2's
  arm (a)), swept over cuts 0.0–0.7 (`experiments/threshold_sweep.py`).
- Judge: `claude-sonnet-5-5` and `claude-opus-5-5`, each judging the same pairs afresh with
  `e1-original-none`'s prompt (`p1`), effort (`medium`) and verdict set, through
  `ClaudeCliJudge` (`experiments/judge_check.py`). The logged verdicts are Sonnet's from the
  judged runs. Re-judging with Sonnet measures how far a fresh call moves from them.

## Dataset snapshot

As E1–E3: hono `v4.13.19` (`676c8f80fcafc49e6e74c847a8f0d9c44cc7faee`);
`experiments/datasets/reimpl-v1/dataset.json` (118 cases), `reimpl-v2` (117), `partial-v1`
(100), each on `--sample 30 --seed 20261121`. The re-implementation sets are not fully
blind, and a wrong flag may be a real duplicate the ground truth does not list (backlog, "A
precision ground truth…"), so precision here is a lower bound.

## Config

- Threshold: no new judge calls. A retrieval run of `e1-original-none` (full config in
  each judged run's `config` key) lists every pair search handed the judge in the sampled
  cases; each pair gets its cached verdict from that config's judged store, and stages 7
  and 8 are replayed on the pairs at or above each cut (range checks, F9 merge). At cut 0
  the replay gives each judged run's own hits and flags
  (`runs/2026-11-22-e1-representation/original-none-judged-reimpl-v<N>.json`,
  `runs/2026-11-23-e2-alignment-value/original-none-partial-v1.json`: 28/33, 27/37,
  23/25), which the script checks. Output:
  [runs/2026-11-23-phase1-thresholds-and-judge/threshold-sweep.json](./runs/2026-11-23-phase1-thresholds-and-judge/threshold-sweep.json).
- Judge: `e1-original-none` with `judge_model` replaced per arm. The sample (`select`,
  `QUOTAS`, seed 20261121): `missed`, the best right pair of each case where the logged
  judge called no right pair actionable (11 cases; quota 15); 20 `wrong_flagged`, 13
  `right_flagged` and 12 `wrong_dismissed` pairs at random; 56 pairs, 112 calls, none
  failed. Output: `pairs.json` (each pair with every verdict, confidence and reasoning) and
  `summary.json` in the same folder.

## Metrics

**Threshold.** Hits of 30, actionable flags kept and their precision at each cut, and the
share of judge calls left (pairs at or above the cut):

| Cut | reimpl-v1 hits / flags / prec / calls | reimpl-v2 | partial-v1 |
|-----|------|------|------|
| 0.0 | 28 / 33 / 0.879 / 100% | 27 / 37 / 0.838 / 100% | 23 / 25 / 0.960 / 100% |
| 0.5 | 28 / 33 / 0.879 / 85% | 27 / 37 / 0.838 / 86% | 23 / 25 / 0.960 / 93% |
| 0.55 | 28 / 33 / 0.879 / 74% | 27 / 37 / 0.838 / 69% | 23 / 25 / 0.960 / 81% |
| 0.6 | 28 / 33 / 0.879 / 59% | 27 / 37 / 0.838 / 49% | 23 / 25 / 0.960 / 70% |
| **0.65** | 28 / 32 / 0.875 / 47% | 27 / 36 / 0.833 / 30% | 23 / 25 / 0.960 / 54% |
| 0.7 | 28 / 32 / 0.875 / 36% | 26 / 33 / 0.848 / 20% | 23 / 24 / 0.958 / 41% |
| 0.75 | 28 / 31 / 0.903 / 26% | 26 / 33 / 0.818 / 14% | 23 / 24 / 0.958 / 31% |

`keeps_all`: 0.75, 0.65 and 0.75 by set (the grid stops at 0.75). Up to 0.6 no flag is
dropped; at 0.65 one right flag on each re-implementation set goes (its case keeps another),
so precision moves by one flag at most below 0.7.

A first version of the sweep read each cut off the judged runs' findings and set the
threshold at 0.5: partial-v1 case `p010` seemed lost at 0.55, its right finding carrying
cosine 0.532. That was F9: the merged finding takes its widest pair's scores, here the
function-level pair, while the same case has right, actionable block pairs at cosine up to
0.998 that still merge into a right finding once the function pair is cut (PR #15 review).
Replaying stage 8 also covers the opposite case, where cutting the widest pair leaves an
`intentional` pair widest and loses a hit; at 0.65 that happens on no case.

**Time budget.** Per-case `latency_s.total` in the ten judged 30-case runs under `runs/`
(the S13b baseline, E4's and E1's judged Qwen3 runs, E2's four arms): medians 89–131 s per
run, p90 265–288 s on the `e1-original-none` runs, maximum 934 s (E2 arm (a),
partial-v1); 14–16 of 30 cases per run took over 120 s, v0's budget.

**Judge.** Pairs called actionable (`reuse_existing` or `extract_shared`), per stratum:

| Stratum | Pairs | Logged (Sonnet) | Sonnet, fresh | Opus |
|---------|-------|-----------------|---------------|------|
| missed | 11 | 0 | 5 | 5 |
| wrong_flagged | 20 | 20 | 19 | 19 |
| right_flagged | 13 | 13 | 12 | 13 |
| wrong_dismissed | 12 | 0 | 0 | 0 |

Fresh answers were not put through stage 7's range check (`check_ranges`), and `pairs.json`
does not record their ranges, so a fresh actionable verdict is one the pipeline would flag
only if its ranges fit its units; every logged actionable verdict on these sets has ranges.

Agreement on actionable or not: fresh Sonnet with logged 49/56, Opus with logged 50/56, Opus
with fresh Sonnet 49/56; same verdict 46, 45 and 46. Precision on the sample (not a run's
precision; the sample over-weights flagged wrong pairs by design): logged 13/33 = 0.39,
fresh Sonnet 17/36 = 0.47, Opus 18/37 = 0.49. Of the actionable verdicts, `high`
confidence: logged 6, Sonnet 5, Opus 7.

Missed cases: both models still call the copied block `intentional` in 3 of 7 partial-v1
cases (p012, p045, p047; cosine 0.96–0.99) and reimpl-v1 r100. Both turn r050 (cosine 0.999),
r099 (0.856) and p042 actionable; they split on r011, p021, p032 and p051. The 20 wrong flags both
models keep flagging include sibling pairs a reader would call duplicates (`jwt`/`jwk` in
p045 and p078, `stream`/`streamSSE` in p024): the precision lower bound, not a judge error.

## Decision

1. **`embedding_threshold = 0.65`.** By the rule: 0.7 loses a reimpl-v2 hit (`r046`, whose
   best right actionable pair has cosine 0.668), so 0.65 is the highest round cut that
   keeps all 78 hits; it leaves 30–54% of judge calls by set. The cut is tuned in-sample on
   90 cases against one judge sample, with a margin of 0.018 on reimpl-v2 (0.6 would give
   0.068). Pairs below it are never judged, so phase 1's logs cannot show what it costs in
   recall: phase 1 re-checks it by judging a sample of pairs below the cut.
2. **`judge_model = "claude-sonnet-5-5"` stays** (D5 confirmed). Opus differs from the
   logged verdicts by as much as a fresh Sonnet call does (one pair either way per stratum;
   precision on the sample one flag apart), so the rule's condition is not met. The bigger
   effect is call-to-call variance: a fresh call by either model turns 5 of 11 missed cases
   actionable, so a judged run's recall moves by a few cases from the judge alone, and
   "keeps every hit" in decision 1 is relative to one judge sample. With 56 pairs and one
   call per model the check rules out only a large Opus advantage: no evidence to switch.
3. **`time_budget_s = 1800`**, interim (D41): about twice the slowest logged case (934 s),
   so no judged case would have failed open; 120 s would have failed about half.

**Follow-ups.** The judge calling a verbatim copied block `intentional` is a prompt
matter, not a model one: both models do it (backlog, "Verbatim copies judged
`intentional`"). Few actionable verdicts carry `high` confidence, which the delivery rule
needs once verdicts are enabled (phase 3); phase 1 reads it from logged findings.
