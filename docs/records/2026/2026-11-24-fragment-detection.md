---
kind: record
date: 2026-11-24
status: current
---

# Copied fragments: statement windows

**Date:** 2026-11-24 to 2026-11-25 · **Status:** merged into `main` (PR #17)
**Design:** [ADR-0008](../../decisions/0008-statement-windows-for-fragments.md).

Copied runs of statements, and copies of part of a block, that are no unit were nearly always missed (2 of
49 and 0 of 26; pasted bodies and copies split over new functions were mostly found). The
work measured that, compared ways to find them, built the one that did best on edited copies, and
tested whether the judge confirms what it finds. It did not, so windows ship switched off.

How it works now: the [diff-check pipeline](../../reference/diff-check-pipeline.md), the
[configuration](../../reference/configuration.md) and the
[experiment harness](../../../experiments/README.md).

## What was built

| Step | Commit | What |
|---|---|---|
| S1–S2b | `7a3c086` | `fragments-v1` (205 cases) and the retrieval baseline; Gate 1: go on |
| S3 | `7a3c086` | Judge prompt `p2`; failed its rule, in no config |
| S4–S4b | `7a3c086` | Comparison of options on verbatim copies; Gate 2's rule named diff-side windows |
| S4c–S4d | `006be3c` | `fragments-v2` (267 edited copies); the rule named windows on both sides at 0.75 |
| S5 | `5a9e799` | ADR-0008 and the spec change |
| S6–S7a | `7b8ff19` | Window level, index build, store migration, window search, delivery rule, `scores.window` |
| S7b–S7c | `7b8ff19` | The built search against the logged arm: 472 of 472 cases agree |
| S8–S8b | this commit | The judged run: fails its rule (0 of 60 plants at high confidence) |

Tests: `tests/test_windows.py`, `test_search.py`, `test_pipeline.py`, `test_store.py` and one module per
experiment script. Logs: `experiments/logs/2026-11-24-fragment-*.md` and `2026-11-25-fragment-*.md`.

## Decisions taken along the way

- **Windows put forward function pairs, not merged regions.** Suppression needs a vector for both
  units of a pair, and a region has none (ADR-0008).
- **Windows on both sides at 0.75**, chosen by the user after the edited-copy comparison: 83% on
  average against 64% for diff-side windows and 53% for exact matching, each within the same cost ceiling (mean added pairs at most 0.5 as S4d
  counted).
- **`scores.window` is written only when there is a score** (the user's choice), so a check with windows
  off gives the same findings as before.
- **The judged sample** was set after the pair counts and before any call: every right pair of the plants,
  then the three sets, within a 600-call cap (the user's choice).

## Changes from the plan

- Gate 2 paused the work: its rule named diff-side windows, and the user asked for edited copies first.
- The cost of windows is higher than S4d counted (1.073 against 0.615 added pairs a control patch), since
  S4d left out function pairs v1 had a block pair of.
- A judged run was to end in a config version with windows on. It failed, so there is none.

## What is left

- Whether windows help on fragments that make sense in their host:
  since settled: on real fragments they do not, and they were removed
  ([the record](./2026-12-02-real-copied-fragments.md))
- What the index does not check about its own settings:
  [backlog entry](../../backlog.md#the-index-does-not-record-the-settings-that-shaped-it)
