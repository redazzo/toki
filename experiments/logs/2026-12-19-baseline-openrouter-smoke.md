# Smoke run: toki index through OpenRouter

Does the OpenAI-compatible hosted embedder (`adapters/openai_embedder.py`,
[ADR-0030](../../docs/decisions/0030-hosted-embedders-for-any-target.md)) build a whole index
through OpenRouter, end to end, and at what time and cost? And does one model give the same
vectors on each host OpenRouter routes it to? A smoke run on one small public target
(ADR-0014); it decides no setting and measures no cut. On branch
`feat/openai-compatible-embedder`, uncommitted on top of `25d986a`, before the adapter was
committed. The Question, Arms, Dataset snapshot and Config were written before the run but
committed with its Metrics and Decision: nothing in a smoke run could be steered by the order.

## Question

1. **Works.** `toki index` under a config that names OpenRouter's address, a key variable
   and a model on the [preferred list](../../docs/reference/configuration.md#hosted-embedders)
   builds an index with status `ok`, embeds every unit the floors keep, and a second call
   reuses it. Any error, retry or refusal is reported.
2. **Time and cost.** Wall time of the build and of the reuse; the money the key spent,
   read from OpenRouter's `GET /api/v1/key` (`usage`, USD) before and after. Spend is held
   under $0.50.
3. **Host drift** (evidence for ADR-0030's "no provider pinning", decision 3). OpenRouter may
   serve one model from several hosts. For `qwen/qwen3-embedding-8b`, the same texts are sent
   to each host it lists, one host per request with fallbacks off, and the cosine between two
   hosts' vectors of each text is reported (mean, min). No rule: the reading goes to whoever
   next sets a cut for a hosted model.

## Arms

- **index**: `toki index` of pypa/build's pinned commit under `openrouter-smoke`, in a fresh
  home outside this working tree; then the same command again (reuse).
- **index-second-home**: the same build in a second fresh home, timed by the shell (the first
  was timed by its own `latency_s` only).
- **host-drift**: 20 texts embedded by `qwen/qwen3-embedding-8b` on each of its hosts, each
  request pinned with `provider: {order: [<host>], allow_fallbacks: false}`; vectors
  L2-normalised, cosine per text. Run first through a throwaway script outside the repository
  (plain `urllib` POSTs: `host-drift.json`), which broke the rule that code leaves only through
  the package's adapters (the target is public, so nothing private left); the review caught
  it. Rerun the same day through `experiments/host_drift.py`, which sends through
  `OpenAICompatibleEmbedder` with the pin as a `Service` extra (`host-drift-adapter.json`):
  the same numbers to three decimals. toki itself sends no `provider` object.

## Dataset snapshot

pypa/build 1.6.1 @ `89cccef40df9011f03bec18cf52c53d1096ed6ee` (`PYPA_BUILD` in
`experiments/target.py`), cloned by `target.fetch` into a scratch directory outside this
working tree. The host-drift texts: `src/build/*.py` in sorted order, cut into 40-line chunks,
those over 200 characters, the first 20 (6,174 prompt tokens in all).

## Config

`experiments/configs/openrouter-smoke.toml`, version `openrouter-smoke`: `extends = "v6"` with

```toml
embedding_model = "mistralai/codestral-embed-2505"
embedding_url = "https://openrouter.ai/api/v1/embeddings"
embedding_key_env = "OPENROUTER_API_KEY"
embedding_instruction = ""
```

Every other value is v6's. The key is read from `OPENROUTER_API_KEY` and written nowhere.
The run output's embedder identity: `openrouter.ai:mistralai/codestral-embed-2505`.

## Metrics

Run outputs in [`runs/2026-12-19-baseline-openrouter-smoke/`](./runs/2026-12-19-baseline-openrouter-smoke/).

**Works.** Before any request, the config as first written (v6 with the three keys, the
example the configuration reference gave) was refused by `Config`: v6 carries Qwen3's
`embedding_instruction`, which a hosted model refuses. With `embedding_instruction = ""` it
loaded, and `toki status` named the unset key variable as its one problem until the key was
set. Then (`index.json`): status `ok`, 15 files, 351 units parsed, 56 functions and 111
blocks indexed (2 more hash-only), **166 vectors embedded** for those 167 units, 0 cached;
vectors 1,536 wide (the FAISS indexes' width).
No HTTP error, no retry, no refusal. The second call reused the build (`index-reuse.json`:
`reused` true, 0 embedded).

**Time.** First build: `latency_s.total` 6.00 s, of it embed 5.83 s. Second home: 6.07 s
wall for the whole command (embed 5.65 s, total 5.81 s). Reuse: 0.23 s wall.

**Cost.** The key's `usage` went from $0.0000018 to $0.003483 over the two builds: about
**$0.0017 a build**, about 11,600 tokens at Codestral Embed's $1.5e-7 a token. The host-drift
arm cost $0.000185 (3 × 6,174 tokens at $1e-8). Whole entry: under $0.004.

**Host drift** (`host-drift.json`). OpenRouter lists three hosts for
`qwen/qwen3-embedding-8b`, each at $1e-8 a token: PrimeIntellect (bf16), Nebius (bf16),
DeepInfra (quantization not stated). Each served its request itself (the response's
`provider`), 4,096 wide, 6,174 tokens. Cosine between two hosts' vectors of the same text,
over 20 texts:

| Hosts | Mean | Min |
|---|---|---|
| PrimeIntellect – Nebius | 0.99988 | 0.99967 |
| PrimeIntellect – DeepInfra | 0.99613 | 0.99148 |
| Nebius – DeepInfra | 0.99596 | 0.99021 |

The two bf16 hosts agree to 3e-4; DeepInfra differs from both by up to 0.010. Under ADR-0030
toki sends no `provider` object, so one build or check may mix hosts, and an index built on one
host may be searched with vectors from another. A drift of 0.01 is the size of the margin v4's
cut rested on (0.014, [V4C](./2026-12-08-phase1-v4-cut.md)), and larger than the 0.0067 batch
noise of [ADR-0009](../../docs/decisions/0009-vector-cache-and-build-scoped-index.md)'s
reading. One model, 20 texts, one day: not a measurement of what a finding's cosine would do.

## Decision

The route works: `toki index` builds and reuses an index through OpenRouter, with no error, in
about 6 s and $0.002 for pypa/build. No setting is decided and no cut measured. Two readings
for later work, not changed here: the configuration reference's OpenRouter example needed
`embedding_instruction = ""` to load on top of v6 (fixed in the same branch); and a model
served by several hosts drifts by up to 0.01 cosine between them, which a cut for a hosted
model, or ADR-0030's choice not to pin a provider, should weigh.
