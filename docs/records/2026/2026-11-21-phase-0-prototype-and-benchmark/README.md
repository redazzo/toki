---
kind: record
date: 2026-11-21
status: historical
---

# Phase 0: prototype and benchmark

**Date:** 2026-11-21 to 2026-11-23 · **Status:** merged into `main` (PRs #4 to #6 and #8 to #15)
**Design:** the [spec](../../../specifications/Yotamake-Diff-Driven-Similar-Function-Detection.md),
"Evaluation and rollout", phase 0. **Decisions:** [D0–D48](./decisions.md).

Phase 0 of the spec asked for a rough version of all eight stages, the re-implementation
test and its supporting benchmarks, experiments E1–E4, and a versioned phase-1 configuration
that traces back to them. None of it existed: the repository held ADR-0001 and an empty
scaffold. The target was an open-source TypeScript repository (D0): hono v4.13.19, pinned by
commit (D1).

How it works now: the [architecture](../../../reference/architecture.md), the
[diff-check pipeline](../../../reference/diff-check-pipeline.md), the
[configuration](../../../reference/configuration.md) and the
[experiment harness](../../../../experiments/README.md). This record holds what was built, in
what order, and what was decided on the way.

## What was built

The work ran as numbered sessions (S1–S19) from a git-ignored working folder. Part A (S1–S11)
and S12/S14 ran on autopilot, each part landing as one pull request (D11, D12); from S13 each
session was its own branch and pull request.

| Session | Branch | Merge | What |
|---|---|---|---|
| S1–S11 | `feat/phase-0-pipeline` | PR #4, `ff33038` | The data model, six ports and their fakes, the I/O boundary contract; the eight stages; the git, TypeScript parser, UniXcoder, FAISS, SQLite and Claude API judge adapters; `pipeline.py` (index build, check, time budget, fail open) and `cli.py` |
| S12, S14 | `feat/phase-0-experiments` | PR #5, `9e7c2b1` | The experiment harness: target fetcher, 120-function seed list, runner and its scoring, log format; the partial-clone set `partial-v1`; the POJ-104 MAP@R check |
| S13 | `feat/reimplementation-set` | PR #6, `35574c4` | Blind re-implementation sets `reimpl-v1` and `reimpl-v2` through `experiments/llm.py`; ADR-0003 |
| S13b | `feat/cli-judge` | PR #8, `d9a5faa` | The CLI judge (`judge_backend = "cli"`) and the sampled re-implementation baseline; ADR-0004 |
| S15 | `feat/e4-embedding-model` | PR #9, `161b915` | The Hugging Face embedder (UniXcoder, Qwen3-Embedding-0.6B, gte-modernbert-base) and the Voyage embedder; the runner's retrieval-only mode; ADR-0005 |
| S15b | `feat/e4-runs` | PR #10, `ca9e028` | E4 run and decided |
| S16 | `feat/e1-representation` | PR #11, `0260b09` | `Representation.BOTH` as a mean of two cosines; E1 run and decided |
| S17 | `feat/e3-alignment-calibration` | PR #12, `2b89ef0`; follow-up PR #14, `a164286` | The offline alignment grid and bootstrap; E3 run and decided |
| S18 | `feat/e2-alignment-value` | PR #13, `4d737c7` | The judged alignment comparison; E2 run and decided |
| S18b | `feat/phase1-config` | PR #15, `db0b386` | The threshold sweep and judge-model check; `config/v1.toml`; ADR-0006 |
| S19 | `docs/phase-0-close-out` | this record's PR | Close-out: this record and the decision list, the architecture reference, the guides, backlog entries, spec N4 |

Tests: one test module per stage, adapter and experiment script under `tests/`, on the port
fakes in `tests/fakes/` and a throwaway git repository (`tests/fixtures/`); end-to-end runs of
the pipeline and the CLI (`tests/test_pipeline.py`, `tests/test_cli.py`); tests that load a
model are marked `models`, and the one that calls the paid API is marked `live`.

Measured on hono along the way: the F4 filter keeps 324 of 2198 functions and 737 of 2118
sub-blocks; an index build takes about 18 s with UniXcoder; a check of a one-function diff
took 4.9 s, 4.7 s of it loading the model.

## The experiments and the phase-1 configuration

Each experiment has an append-only entry under `experiments/logs/`, and each setting in
`config/v1.toml` cites the entry that chose it.

| Experiment | Question | Result | Decision |
|---|---|---|---|
| Baselines | v0 on the re-implementation sets, sampled (D19); POJ-104 with UniXcoder | Judged recall 29/30 and 28/30, precision 0.811 and 0.791; MAP@R 0.326, 0.229 whitened | None (baselines) |
| E4 | Embedding model | Retrieval tied (every miss was stage 2); judged recall tied; Qwen3 the only arm with precision ≥ 80% on both sets (0.861, 0.816), within noise | Qwen3-Embedding-0.6B (D27); Voyage skipped (D26) |
| E1 | Code representation and transform | `original` ties or beats `normalised` and `both`; whitening hurt Qwen3 | `original`, no transform (D32) |
| E3 | Alignment τ and gaps | Gap penalties change nothing; τ alone sets locality; whitening within noise | No transform, τ 0.7, gaps 1.0/0.5 (D36, superseding D35) |
| E2 | Does alignment add value? | Alignment on hit fewer cases on every set (26/22/21 against 28/27/23 of 30), localised worse, gained no precision | Alignment off for phase 1 (D39) |
| Thresholds, judge model | Starting `embedding_threshold`; Sonnet 5.5 against Opus 5.5 | Every hit survives to 0.65, which leaves 30–54% of judge calls; Opus about equal to Sonnet on 56 pairs | `embedding_threshold = 0.65` (D44); Sonnet kept; CLI judge (ADR-0006) |

The phase-1 configuration is `config/v1.toml`: Qwen3-Embedding-0.6B, original code, no
transform, `top_k` 10, `embedding_threshold` 0.65, alignment off, the CLI judge with Sonnet
5.5 and prompt `p1`, nothing delivered (report-only), and an interim time budget of 1800 s.

## Decisions taken along the way

The full list, with the question and the answer, is [D0–D48](./decisions.md). The ones that
shaped the system:

- **The experiment harness is a second composition root outside the package** (ADR-0002). It
  may import any of `yotadiff` and do its own I/O; nothing in the package imports it.
- **Model calls run on the subscription through the `claude` CLI** (D14, D18). One module,
  `adapters/claude_cli.py`, runs the CLI (ADR-0004, then ADR-0006). ADR-0006 clears the CLI
  judge for any target; the API judge on a private repository still needs its own decision.
- **Judged runs use stratified 30-case samples** (D19, D21): v0 made 35 to 41 judge calls
  per case, so judging every case of both sets would take 15–30 hours.
- **Spend judged runs only on arms that survive a retrieval screen** (D21, D29).
- **The simpler arm wins within five points** (the E1 rule, D32), and margins within noise
  are recorded as such (D27, D36).
- **CodeSage and Jina replaced by Qwen3-Embedding-0.6B and gte-modernbert-base** (D25): their
  remote code does not load under transformers 5.

## Changes from the plan

- The spec's N4 says the judge runs at temperature 0. The API rejects sampling parameters,
  so the judge sends none and repeatability rests on the verdict cache. N4 was amended at
  close-out (D46).
- E1's alignment arms were dropped (D34): stage 6 embeds original code.
- E3 was re-run after the PR #12 review counted span over statement lines. τ 0.6 was no
  longer local, so τ 0.7 replaced it (D36). No setting met the 5% whole-pair limit.
- The first threshold sweep read cuts off merged findings, so F9's merge made one hit look
  lost at 0.55 and set the cut at 0.5. **A cut sweep must replay stage 8** (stages 7–8 from
  cached verdicts at each cut), since F9 decides which pair's scores a finding carries. The
  replayed sweep gave 0.65 (D44).
- The CLI judge was cleared first for public targets only (ADR-0004), then for any target
  (ADR-0006, D42).
- The re-implementation sets turned out less blind than intended: the describer names hono
  in about 43% of descriptions, and v1 was too easy (D17, backlog "A blind re-implementation
  tier the model does not recall").

## What is left

Every open item is in [backlog.md](../../../backlog.md). Phase 1 is the report-only rollout
the spec describes; these entries fire on its first steps:

- the judge prompt calls verbatim copies `intentional` —
  [backlog](../../../backlog.md#verbatim-copies-judged-intentional);
- a precision ground truth, now phase 1's human-audited sample —
  [backlog](../../../backlog.md#a-precision-ground-truth-for-the-re-implementation-sets);
- the time budget (N2) and check latency —
  [backlog](../../../backlog.md#check-latency-git-model-load-and-batching);
- the API judge default on private repositories —
  [backlog](../../../backlog.md#the-api-judge-is-the-config-default-but-not-cleared-for-private-repositories);
- the scope phase 0 left out: incremental index updates, the full-repo sweep, per-function
  coverage, a real module map, other languages — one backlog entry each.
