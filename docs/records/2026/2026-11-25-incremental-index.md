---
kind: record
date: 2026-11-25
status: current
---

# Incremental index: a vector cache and builds kept side by side

**Date:** 2026-11-25 · **Status:** merged into `main` (PR #18)
**Design:** [ADR-0009](../../decisions/0009-vector-cache-and-build-scoped-index.md).

Every `yotadiff index` embedded the whole repository again, left units of earlier builds in the
store, lost the previous index when it stopped part-way, and kept one base commit per data
directory. Re-indexing now reuses the vectors of unchanged code, publishes each build whole, and
keeps builds of several commits side by side.

How it works now: the pipeline reference
([stage 3](../../reference/diff-check-pipeline.md#3-embed-stagesembedpy),
[composition](../../reference/diff-check-pipeline.md#composition-pipelinepy-and-clipy),
[SQLite store](../../reference/diff-check-pipeline.md#the-sqlite-store)) and
[persisted state](../../reference/architecture.md#persisted-state).

## What was built

All on `feat/incremental-index`.

| Step | What |
|---|---|
| S0 | Timed the v1 build and modelled a text cache, before any code |
| S1 | `Embedder.identity`, `Store.put_vectors`/`get_vectors`, `VectorCache`, schema 3; hit and miss counts in the index summary |
| S2 | ADR-0009; builds with their own id, units and FAISS files, published in one transaction after `fsync`; schema 4 |
| S3 | `find_build` and `old_builds`; pruning under a lock; a check whose build is pruned fails open |
| S4 | Spec F2 reworded, backlog, this record |

Tests: `tests/test_embed.py` (the cache), `test_pipeline.py` (re-indexing, stopped builds,
selection, pruning), `test_store.py` (publication, removal, migrations), `test_faiss_index.py`
(files, sync, lock), `test_cli.py`, `test_voyage_embedder.py`.

## What was measured

Everything here is hono v4.13.19 (1061 units kept), `config/v1.toml`, one RTX 3050 laptop, bf16.
Nothing was measured on a CPU or on another repository.

- **Before (S0):** a build took 26.0 s, of which embedding 24.3 s. Of 1002 distinct texts, 48
  were not in the commit 20 back, and 179 not in the one 100 back.
- **S1:**

  | Index build | Time | Pieces embedded |
  |---|---|---|
  | Empty cache | 25.5 s | all 1002 |
  | Same commit again | 1.9 s | 0 |
  | With `HEAD~20` cached | 4.8 s | 48 |
  | With `HEAD~100` cached | 9.8 s | 179 |

- **S3, the real CLI, one data directory:** `HEAD~20` 25.2 s (992 embedded), `HEAD` 4.8 s (48),
  `HEAD` again 2.0 s (0; one build pruned, in 0.05 s). Both bases loaded with all their units
  (1047 and 1061). A planted schema-3 file and a stopped build's folder were removed.
- **Cached against fresh vectors (S1),** for the two cached builds (`HEAD~20` / `HEAD~100`):

  | | Functions (324) | Blocks (737) |
  |---|---|---|
  | Same top-10 set | 306 / 312 | 707 / 710 |
  | Same top-10 order | 237 / 257 | 614 / 631 |
  | Top-10 overlap | 0.994 / 0.996 | 0.996 / 0.996 |
  | Largest score difference | 0.0049 / 0.0038 | 0.0061 / 0.0065 |
  | (unit, hit) pairs at or over 0.65 that differ | 7 / 7 of about 1370 | 15 / 19 of about 3690 |

  Vector cosine was at least 0.9996, and two fresh builds were identical. Judged findings were
  not measured again, so the effect on findings is unknown. The comparison script was not kept.
  "Identical" holds between builds by the new code: a fresh build now embeds in other batches
  than phase 0's logged runs did, so it may differ from theirs by the same kind of noise.

Power-loss safety rests on `fsync` and SQLite's documented behaviour; it was not simulated.

## Decisions taken along the way

- **Reuse vectors, not the index.** A unit's id holds its line numbers, so patching in place
  would change most ids; parsing again is cheap (ADR-0009).
- **Dtype and device go in the cache key, not in `Config`,** so config digests stay as they were.
- **Batch noise is accepted** (the user's choice, on the figures above).
- **Cached vectors are not evicted.**
- **An older store loses its index and asks for a re-index.** Its units may include stale ones
  that no row marks. Verdicts, suppressions, transforms and events are kept.
- **Pruning counts commits, not builds:** the latest build of each of the 5 most recently built
  commits per config version. Counting builds would let five runs at one commit remove every
  other base.

Apart from batch noise, these follow the plan's recommendations, taken under autopilot without
asking; counting commits is how S3 read "the 5 most recently built".

## Changes from the plan

- **`fsync` before publishing** was added in S2, with the user's yes, so that a published record cannot outlive its files.
- **A lock and a durable removal** were added in S3, so pruning neither removes a build being
  written nor leaves a record without files.

## What is left

- Findings on cached vectors, and reruns against older logs: since measured
  ([judged check](../../../experiments/logs/2026-11-29-phase1-cached-judged-check.md),
  [fragment rerun](../../../experiments/logs/2026-11-29-fragment-built-check-rerun.md))
- A re-index of a base fails checks of it that are running:
  since met by `yotadiff index --if-missing`
  ([ADR-0013](../../decisions/0013-index-if-missing-reuses-a-published-build.md))
- A schema upgrade stops checks until a re-index:
  since a step of the [upgrade guide](../../guides/upgrading-yotadiff.md)
- Where `VectorCache` belongs:
  [backlog entry](../../backlog.md#a-port-wrapper-in-a-stage-module)
- Cached vectors and unused config versions' builds only grow:
  [backlog entry](../../backlog.md#cached-vectors-are-never-evicted)
- What the cache key leaves out:
  [backlog entry](../../backlog.md#embedderidentity-leaves-out-the-library-and-gpu)
- Dtype and device are not in `Config`:
  [backlog entry](../../backlog.md#embedding-dtype-and-device-in-config)
- Experiment arms cannot share an index:
  [backlog entry](../../backlog.md#experiment-data-directories-keyed-by-every-config-field)
