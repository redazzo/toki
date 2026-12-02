# Fragment detection: the built check's cost with window pairs capped per function

Does capping the window pairs `search_windows` adds at `top_k` per new function, best window
first, move the cost figures of
[2026-11-25-fragment-built-check](./2026-11-25-fragment-built-check.md)? On branch
`test/copied-fragments`, uncommitted, on top of `b59f5d9`. No judge calls.

## Question

The backlog entry "Window pairs: no cap per function" asked for the cap and for its result to be
checked against the logged search again. The cap (the effort's decision D7: at `top_k`, no new
`Config` field) can only remove added pairs, so the question is how many it removes on the
built check's 944 patches, and whether any case's outcome changes. No rule: this entry records
figures, it decides nothing beyond whether the cost numbers moved.

## Arms

`experiments/fragment_built_check.py`, unchanged (SHA-256
`e9609a918c23a5b62da7f8919640b4f4f859f29465770547b51b13da00f91caa`), run twice through a
throwaway driver kept outside the tree that only points `runner.data_dir` at a fresh scratch
directory (the script refuses to reuse the 2026-11-25 index directory, which was left as it
was):

- *Capped*: `stages/search.py` with the cap (SHA-256
  `53feea91010266b7128e014c54ce6389a5e64db578153dd5704bcc0ea54c94ee`).
- *Uncapped*: the same, with the script's `search_windows` swapped for the one in `b59f5d9`
  (SHA-256 `655fec24d91d9a1eba58b2506201ffab9aee2adedb277a12c4e225581ef208f8`).

Both on the 2026-11-25 machine (RTX 3050 Laptop, 4 GB), Qwen3-Embedding-0.6B in bf16,
torch 2.15.0, transformers 5.23.0, each with a new index build.

## Dataset snapshot

As the 2026-11-25 entry: hono `v4.13.19` (`676c8f80`), fragments-v1 (205) and fragments-v2
(267), their hashes checked by the script.

## Config

As the 2026-11-25 entry: `config/v1.toml` as a retrieval config with `windows_enabled = true`
and `window_threshold = 0.75`; `top_k` = 10, so the cap is 10 added pairs per new function.

## Metrics

**Capped against uncapped.** The two outputs are byte-identical (SHA-256
`b6f153997e6cfe47005256fb69f6965edbc5d332404080e023357c926f1ed754`):
[runs/2026-12-02-window-pair-cap/capped.json.gz](./runs/2026-12-02-window-pair-cap/capped.json.gz).
The cap removed no pair on any patch: no new function put forward more than 8 added pairs,
under the cap of 10.

**Against the 2026-11-25 run.** Agreement with the logged arm is unchanged: 205 of 205 and 267
of 267, the same outcomes, nothing unexplained, `differ` and `functions_only` empty. Index size
is unchanged (1061 units, 1687 windows, 6.59 MiB). The cost figures moved slightly:

| Patches | Real, 2026-11-25 | Real, now (median / p90 / max) | As S4d, 2026-11-25 | As S4d, now |
|---|---|---|---|---|
| fragments-v1 plant (205) | 1.010 | 1.000 (1 / 2 / 8) | 0.590 | 0.585 |
| fragments-v1 control (205) | 1.073 | 1.068 (1 / 3 / 6) | 0.615 | 0.610 |
| fragments-v2 plant (267) | 1.004 | 1.011 (1 / 2 / 4) | 1.004 | 1.011 |
| fragments-v2 control (267) | 1.502 | 1.502 (1 / 4 / 6) | 1.079 | 1.079 |

Five patches differ from the 2026-11-25 run, one pair each: three pairs gone (f177 and f194
plants, f195 control of fragments-v1, so `controls_that_differ` now lists f195) and two new
(f092-rename and f107-insert plants of fragments-v2). Since the uncapped arm gives the same
five, none is the cap's: they are drift between runs of the embedding (window cosines differ
in the fifth decimal, e.g. f107-insert's best right window 0.99757 then, 0.99760 now), which
moves a pair across the 0.75 threshold or the top-k edge.

## Decision

**The cap does not change the built check's figures.** On hono's fragment sets no function
reaches 10 added pairs, so the cap is inert there; the 2026-11-25 costs stand, within a drift
of one pair on five of 944 patches that has nothing to do with the cap. The cap matters where
a long new function meets many windows (the review probe of 40 pairs from one function), which
these sets do not hold. Its effect on the real fragments of
[fragments-real-v1](./2026-12-02-fragment-real-set.md), whose `new` patches add whole host
functions, is for that set's search scoring to measure with the cap in place.
