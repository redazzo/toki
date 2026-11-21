# Baseline: UniXcoder on POJ-104 (embedding only)

A `baseline` entry: this run decides nothing. It records the embedding model's score on
POJ-104 (D7) so that E4 can cite it. The run was made in session S14, on 2026-11-21, with the
code later committed as `a94c138`.

## Question

What MAP@R does the v0 embedding model reach on POJ-104's test split, on raw vectors and
after the v0 transform? No decision rule: E4 compares embedding models and cites this run as
UniXcoder's score.

## Arms

One arm, `v0`: `microsoft/unixcoder-base`, each program embedded whole (a long one split and
averaged, as stage 3 does), scored on raw vectors and after `whiten` to 256 dimensions,
fitted on the same programs.

## Dataset snapshot

CodeXGLUE POJ-104 `programs.tar.gz`, SHA-256
`c0b8ef3ee9c9159c882dc9337cb46da0e612a28e24852a83f8a1cd68c838f390`. Test split: problems
81–104, all 500 programs of each (12,000 programs, `per_class` null). No target repository
or seeds.

## Config

The built-in `v0` config (no `--config` file), `version` `v0`. The full block is the
`config` key of [runs/2026-11-21-baseline-poj104-unixcoder/v0.json](./runs/2026-11-21-baseline-poj104-unixcoder/v0.json).
Only `representation` (forced to `original`), `embedding_model`, `transform` and
`whiten_dims` affect this run.

## Metrics

| Arm | Programs | MAP@R raw | MAP@R whitened (256) | Embed time |
|-----|----------|-----------|----------------------|------------|
| v0  | 12,000   | 0.326     | 0.229                | 269 s      |

Whitening lowered MAP@R by about 0.10 on this set.

## Decision

None (baseline). The drop under whitening is an input for E4 and for the choice of
`transform`. It does not change `v0` by itself.
