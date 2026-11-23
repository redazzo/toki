# Phase 1: starting embedding threshold and judge-model check

The two `config/v1.toml` settings that E1–E4 leave open (spec, "Evaluation and rollout":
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

- Threshold: no new run. The sweep reads E2's arm (a) judged runs
  (`runs/2026-11-22-e1-representation/original-none-judged-reimpl-v<N>.json`,
  `runs/2026-11-23-e2-alignment-value/original-none-partial-v1.json`; `version`
  `e1-original-none`, full config in each file's `config` key) and E2's `verdicts.json`
  (every pair search handed the judge, with its cosine). Output:
  [runs/2026-11-23-phase1-thresholds-and-judge/threshold-sweep.json](./runs/2026-11-23-phase1-thresholds-and-judge/threshold-sweep.json).
- Judge: `e1-original-none` with `judge_model` replaced per arm. The sample (`select`,
  `QUOTAS`, seed 20261121): `missed`, the best right pair of each case where the logged
  judge called no right pair actionable (11 cases; quota 15); 20 `wrong_flagged`, 13
  `right_flagged` and 12 `wrong_dismissed` pairs at random; 56 pairs, 112 calls, none
  failed. Output: `pairs.json` (each pair with every verdict, confidence and reasoning) and
  `summary.json` in the same folder.

## Metrics

**Threshold.** Hits of 30, flags and precision kept at each cut, and the share of judge
calls left (pairs at or above the cut):

| Cut | reimpl-v1 hits / prec / calls | reimpl-v2 | partial-v1 |
|-----|------|------|------|
| 0.0 | 28 / 0.879 / 100% | 27 / 0.838 / 100% | 23 / 0.960 / 100% |
| 0.4 | 28 / 0.879 / 97% | 27 / 0.838 / 98% | 23 / 0.960 / 100% |
| 0.45 | 28 / 0.879 / 94% | 27 / 0.838 / 92% | 23 / 0.960 / 99% |
| **0.5** | 28 / 0.879 / 85% | 27 / 0.838 / 86% | 23 / 0.960 / 93% |
| 0.55 | 28 / 0.879 / 74% | 27 / 0.838 / 69% | 22 / 0.958 / 81% |
| 0.6 | 28 / 0.879 / 59% | 27 / 0.838 / 49% | 22 / 0.958 / 70% |
| 0.7 | 28 / 0.875 / 36% | 26 / 0.848 / 20% | 21 / 0.955 / 41% |

`keeps_all` (lowest best-hit cosine): 0.768, 0.668 and 0.532 by set. Below 0.65 the cut
drops no wrong flag, so precision does not move.

**Judge.** Pairs called actionable (`reuse_existing` or `extract_shared`), per stratum:

| Stratum | Pairs | Logged (Sonnet) | Sonnet, fresh | Opus |
|---------|-------|-----------------|---------------|------|
| missed | 11 | 0 | 5 | 5 |
| wrong_flagged | 20 | 20 | 19 | 19 |
| right_flagged | 13 | 13 | 12 | 13 |
| wrong_dismissed | 12 | 0 | 0 | 0 |

Agreement on actionable or not: fresh Sonnet with logged 49/56, Opus with logged 50/56, Opus
with fresh Sonnet 49/56; same verdict 46, 45 and 46. Precision on the sample (not a run's
precision; the sample over-weights flagged wrong pairs by design): logged 13/33 = 0.39,
fresh Sonnet 17/36 = 0.47, Opus 18/37 = 0.49. Of the actionable verdicts, `high`
confidence: logged 6, Sonnet 5, Opus 7.

Missed cases: both models still call the copied block `intentional` in 3 of 7 partial-v1
cases (p012, p045, p047; cosine 0.96–0.99) and reimpl-v1 r100. Both turn r050 (cosine 0.999)
and p042 actionable; they split on r011, p021, p032 and p051. The 20 wrong flags both
models keep flagging include sibling pairs a reader would call duplicates (`jwt`/`jwk` in
p045 and p078, `stream`/`streamSSE` in p024): the precision lower bound, not a judge error.

## Decision

1. **`embedding_threshold = 0.5`.** By the rule: 0.55 loses a partial-v1 hit (its best right
   flag has cosine 0.532), so 0.5 is the highest round cut that keeps all 78 hits; it saves 7–15% of
   judge calls. The cut is tuned in-sample on 90 cases, with a margin of 0.03 on partial-v1,
   so phase 1 re-checks it on logged pairs.
2. **`judge_model = "claude-sonnet-5-5"` stays** (D5 confirmed). Opus differs from the
   logged verdicts by as much as a fresh Sonnet call does (one pair either way per stratum;
   precision on the sample one flag apart), so the rule's condition is not met. The bigger
   effect is call-to-call variance: a fresh call by either model turns 5 of 11 missed cases
   actionable, so a judged run's recall moves by a few cases from the judge alone.

**Follow-ups.** The judge calling a verbatim copied block `intentional` is a prompt
matter, not a model one: both models do it (backlog, "Verbatim copies judged
`intentional`"). Few actionable verdicts carry `high` confidence, which the delivery rule
needs once verdicts are enabled (phase 3); phase 1 reads it from logged findings.
