# E4: embedding model

Experiment E4 of the spec ("Evaluation and rollout"): which code embedding model stage 3
uses. The runs were made on 2026-11-22 with the code of commit `161b915` (main after PR #9),
on one machine (RTX 3050 Laptop, 4 GB): local models on the GPU, Qwen3 in bf16.

## Question

Which embedding model gives the best recall on the re-implementation test at the precision
target (80%, D10)? The rule, from the spec, written before the run: **pick the best recall at
the precision target, subject to approval (N5).** All three arms run locally, so N5 holds
for each.

Method (D21): first every arm with no judge (`runner --retrieval`) on all cases of three
datasets, plus POJ-104 MAP@R. Then a judged run of the best arm that is not the baseline,
against the S13b baseline.

## Arms

| Arm | Model | Pooling | `max_tokens` | Config |
|-----|-------|---------|--------------|--------|
| `unixcoder` | `microsoft/unixcoder-base` (v0's) | mean | 1020 | `experiments/configs/v0-cli.toml` |
| `qwen3` | `Qwen/Qwen3-Embedding-0.6B` | last token | 2047 | `experiments/configs/e4-qwen3.toml` |
| `gte` | `Alibaba-NLP/gte-modernbert-base` | CLS | 2046 | `experiments/configs/e4-gte.toml` |

The configs differ only in `embedding_model`; everything else is v0-cli (whitening to 256,
`top_k` 10 at both levels, alignment off, judge `claude-sonnet-5-5` through the CLI). Each
arm runs at its own `max_tokens` (table). No arm gets a retrieval prompt or instruction
prefix. Revisions are pinned in
`adapters/hf_embedder.py` (`MODELS`).

Not run: **voyage-code-3** (D8). The user skipped it (D26): about 9M tokens, most of them
POJ-104, and no key set. Its adapter and `e4-voyage.toml` are ready; the backlog has
"Run the Voyage arm of E4". The models first planned beside UniXcoder, CodeSage-base-v2 and
jina-embeddings-v2-base-code, do not load under transformers 5 and were replaced by Qwen3
and gte (D25).

## Dataset snapshot

hono `v4.13.19` (`676c8f80fcafc49e6e74c847a8f0d9c44cc7faee`).

- `experiments/datasets/reimpl-v1/dataset.json` (118 cases) and `reimpl-v2` (117 cases),
  from `seeds-v1.json`; `experiments/datasets/partial-v1/dataset.json` (100 cases).
- Judged runs: 30 cases of each re-implementation set, `--sample 30 --seed 20261121`, the
  same case ids as the S13b baseline.
- POJ-104: CodeXGLUE `programs.tar.gz`, SHA-256
  `c0b8ef3ee9c9159c882dc9337cb46da0e612a28e24852a83f8a1cd68c838f390`, test split
  (problems 81–104, 12,000 programs).

## Config

Each run's full config is the `config` key of its output in
[runs/2026-11-22-e4-embedding-model/](./runs/2026-11-22-e4-embedding-model/):
`<arm>-<dataset>.json` for retrieval runs (config from `runner.retrieval_config`: `version`
`v0-cli-retrieval`, `e4-qwen3-retrieval`, `e4-gte-retrieval`),
`qwen3-judged-<dataset>.json`
for the judged runs (`version` `e4-qwen3`), and `<arm>-poj104.json`. UniXcoder's judged runs are
[the S13b baseline's](./runs/2026-11-21-baseline-reimpl-cli/) (`v0-cli`, code `ab3f14a`),
and its POJ-104 score is [the S14 baseline's](./2026-11-21-baseline-poj104-unixcoder.md)
(`v0`: the same model, transform and dimensions).

The judged arms ran on different judge code, not only a different embedder: between
`ab3f14a` and `161b915`, `6471376` (PR #8 review fixes) made the CLI judge retry a transient
failure up to twice and treat an answer from a model other than the configured one as an
error. The embedder side matches: for all 60 sampled cases the baseline's per-case counts
(units checked, pairs searched, pairs kept, judge calls) equal those of the
`unixcoder-reimpl-*.json` retrieval runs, and the cosines of the 78 flags they share are
identical.

## Metrics

**Retrieval only**, all cases. Recall, rank and MRR measure what search hands the judge
(`experiments/README.md`, "Retrieval only"); precision and coverage mean nothing here (the
flag-all judge matches both whole units) and are left out.

| Set | Arm | Recall | Recall@1 | Recall@5 | MRR |
|-----|-----|--------|----------|----------|-----|
| reimpl-v1 | unixcoder | 0.992 | 0.958 | 0.992 | 0.975 |
| reimpl-v1 | qwen3     | 0.992 | 0.958 | 0.992 | 0.975 |
| reimpl-v1 | gte       | 0.992 | 0.949 | 0.992 | 0.970 |
| reimpl-v2 | unixcoder | 0.974 | 0.923 | 0.974 | 0.947 |
| reimpl-v2 | qwen3     | 0.974 | 0.906 | 0.974 | 0.939 |
| reimpl-v2 | gte       | 0.974 | 0.872 | 0.974 | 0.920 |
| partial-v1 | all three | 1.000 | 1.000 | 1.000 | 1.000 |

Recall@1 by similarity band, reimpl-v2: `<0.6` (49 cases) unixcoder 0.857, qwen3 0.816,
gte 0.755; `0.6-0.9` (56) 0.964, 0.964, 0.946; `>=0.9` (12) 1.0 for all. On reimpl-v1 only
the `<0.6` band differs (31 cases: 0.903, 0.903, 0.871).

**Every miss is the same in all three arms** (v1 `r039`; v2 `r004`, `r039`, `r065`), and in
each `units_checked` is 0: stage 2 (`prepare`, the F4 filter) dropped the planted unit
before search; the output does not say which rule. No arm
missed a case that reached search, so at `top_k` 10 recall cannot tell them apart.

**POJ-104 MAP@R** (12,000 programs):

| Arm | MAP@R raw | MAP@R whitened (256) | Embed time |
|-----|-----------|----------------------|------------|
| unixcoder (S14) | 0.326 | 0.229 | 269 s |
| qwen3 | 0.974 | 0.402 | 373 s |
| gte   | 0.809 | 0.306 | 352 s |

POJ-104 is public and older than both newer models, so their scores may be inflated by
training on it. Whitening fitted on these programs
lowers every model's MAP@R, by 0.10 to 0.57.

**Judged**, 30-case samples (no case failed open). Some judge calls gave no judged pair,
and a dropped pair can hide a right flag: qwen3 v1 30 (1,104 calls, 1,074 pairs judged), v2
40 (982 calls, 942 pairs); unixcoder 33 and 45 ([baseline](./2026-11-21-baseline-reimpl-cli.md),
"Judge calls that gave no judged pair").

| Set | Arm | Hits | Recall | Flags | Right | Precision (95% Wilson) | Match cov. | New cov. | Judge calls | Check latency median |
|-----|-----|------|--------|-------|-------|------------------------|------------|----------|-------------|----------------------|
| v1 | unixcoder | 29 | 0.967 | 37 | 30 | 0.811 (0.66–0.91) | 0.932 | 0.861 | 1,120 | 127 s |
| v1 | qwen3     | 29 | 0.967 | 36 | 31 | 0.861 (0.71–0.94) | 0.920 | 0.849 | 1,104 | 131 s |
| v2 | unixcoder | 28 | 0.933 | 43 | 34 | 0.791 (0.65–0.89) | 0.857 | 0.824 | 983 | 89 s |
| v2 | qwen3     | 28 | 0.933 | 38 | 31 | 0.816 (0.67–0.91) | 0.912 | 0.870 | 982 | 90 s |

The misses are the same in both arms (v1 `r100`; v2 `r011`, `r039`), with the causes
[the baseline](./2026-11-21-baseline-reimpl-cli.md) gives ("The three misses"): the judge
flagged none of `r100`'s or `r011`'s pairs, and stage 2 dropped `r039`. Flags by verdict, qwen3: v1 31 `reuse_existing`, 5 `extract_shared`; v2 26
and 12 (unixcoder: 29/8, 29/14).

**The whole flag difference**, matching flags by file and line range: on v1 unixcoder has 2
flags qwen3 lacks, both wrong (`r001`, a block pair; `r114`), and qwen3 has 1 unixcoder
lacks, right (`r052`, a function nested in one both arms flag). On v2 unixcoder has 5 flags
qwen3 lacks: 2 wrong (`r001`, `r024`) and 3 right (`r036`, `r046`, `r105`), each a repeat of
a duplicate qwen3 also flags, against an enclosing or nested unit. So both arms report the
same duplicates; the gap is 4 wrong flags over 60 cases, plus nested repeats. By an
approximate check (line containment against the qwen3 retrieval outputs), at least 3 of
those 4 pairs never reached the judge under qwen3, which points to retrieval more than
judge variance; 4 flags is too few to lean on. The qwen3 runs took 84 min (v1) and 73 min (v2), one after
the other: a second Qwen3 process does not fit beside the first on the 4 GB GPU.

The baseline's caveats hold here
([baseline](./2026-11-21-baseline-reimpl-cli.md), "Recall is likely optimistic" and
"Precision is a lower bound"): 29/30 is about 0.83–0.99, and most wrong flags there were
real duplicates of the seed's siblings.

## Decision

**Qwen3-Embedding-0.6B** goes forward as the embedding model for E1–E3 and the phase-1
config (D27, approved by the user). By the rule: judged recall ties, and qwen3 is the only
arm whose precision is at or above the 80% target on both sets (0.861 and 0.816; unixcoder
0.811 and 0.791). The margin is 2 fewer wrong flags on each set (v1 7 against 5 wrong, v2 9
against 7), while on v2 qwen3 also flags 3 fewer right pairs (31 against 34, all nested
repeats; Metrics, "The whole flag difference"). That is well inside the intervals and may be
partly the judge's own variance, so this rests on the rule written before the run, not on a
measured gain. Two things point the same way: qwen3 is ahead on POJ-104 (0.974 against
0.326 raw; 0.402 against 0.229 whitened to 256, as the configs run, so a smaller lead), and
its 2047-token context splits fewer long units. Against it,
unixcoder ranks the right match slightly higher on hono's hardest band, and qwen3 is about
5× larger and needs the GPU for bf16 (on CPU it runs fp32 under the same config version).
gte is dropped: last on hono ranking and second on POJ-104.

Inputs for later entries:

- Recall@5 ties for every arm on both sets, so cutting `top_k` to 5 to lower judge calls
  (S18) costs no arm anything; below that the arms part, and UniXcoder leads in v2's `<0.6`
  band. If S18 goes below 5, re-run this retrieval comparison at its settings before fixing
  v1. `embedding_threshold` cosines are model-specific: calibrate them on Qwen3.
- Whitening's effect on hono is untested, and `whiten_dims` 256 was set for UniXcoder's 768
  dimensions (Qwen3 has 1024). E3 calibrates on whitened vectors, so `transform` needs
  deciding before E3, in E1 (S16).
- Stage 2 caused every retrieval miss (Metrics): see the backlog, "F4 drops short
  re-implementations".
- Precision cannot separate arms at this sample size with a lower-bound ground truth; E1–E3
  will hit the same wall: see the backlog, "A precision ground truth for the
  re-implementation sets".
- Qwen3 runs bf16 on the GPU and fp32 on CPU under one config version: see the backlog,
  "Embedding dtype and device in `Config`".
