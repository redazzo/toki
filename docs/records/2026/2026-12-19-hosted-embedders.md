---
kind: record
date: 2026-12-19
status: current
---

# Hosted embedders through any OpenAI-compatible API

**Date:** 2026-12-19 · **Status:** open, on branch `feat/openai-compatible-embedder`, not yet
committed or merged.

The user wanted toki to embed through OpenRouter, and through any other service with
OpenAI's embeddings API shape (OpenAI, Ollama, LM Studio), by setting a few config values.
toki could embed only with a local model or with voyage-code-3, which
[ADR-0005](../../decisions/0005-voyage-embedder-for-public-targets.md) cleared for public
targets only, through one Voyage adapter. Voyage's API already has OpenAI's shape, so the
work generalised that adapter rather than adding a second one beside it.

How it works now: [ADR-0030](../../decisions/0030-hosted-embedders-for-any-target.md) (what
may send code where), the [configuration reference](../../reference/configuration.md#hosted-embedders)
(the three settings, an OpenRouter example, the preferred models) and the
[pipeline reference](../../reference/diff-check-pipeline.md) ("The hosted embedder", the
adapter table, `embedder_identity`). This record holds what was built, in what order, and
what was decided on the way.

## What was built

The effort ran as a multi-session effort under autopilot, all on the one branch, uncommitted
until its end.

| Step | What |
|---|---|
| S0 | Analysis and plan: the Voyage adapter was a generic HTTP embedder with Voyage's values baked in; the remote case was keyed on `== VOYAGE_MODEL` in four places; `pipeline._embedder_adapter` was the one place an embedder is chosen. |
| S1 | ADR-0030, Accepted: one adapter for OpenAI-compatible embedding APIs, any target whose config names the service, any model; supersedes ADR-0005, amends ADR-0027 decision 20. "Public targets only" rewritten in CLAUDE.md, the architecture, configuration and pipeline references, two guides, README and `site/privacy.md`. |
| S2 | `adapters/voyage_embedder.py` moved to `adapters/openai_embedder.py`: a `Service` record (address, key variable, label, token limit, tokenizer, width, extra body fields), `VOYAGE`, `service_for(config)`, `api_key`, `identity_of(model, service)` and `OpenAICompatibleEmbedder`. `Config.embedding_url`, `Config.embedding_key_env` and the `hosted_embedder` property replace the `== VOYAGE_MODEL` checks; `_embedder_adapter` branches on it. The preferred list of code models went into the configuration reference. |
| S3 | A smoke run through OpenRouter ([log](../../../experiments/logs/2026-12-19-baseline-openrouter-smoke.md), `experiments/configs/openrouter-smoke.toml`). |

Tests: `tests/test_openai_embedder.py` (moved from `tests/test_voyage_embedder.py`) keeps
Voyage's tests and pins its identity, `voyage:voyage-code-3/1024`; new tests send a
configured service's URL, model and bearer key to a fake `Post`, give its identity
(`openrouter.ai:qwen/qwen3-embedding-8b`) with no key or call, refuse a missing key,
alignment, an instruction and a key variable with no address, report the missing key to
`toki status`, and turn HTTP errors and malformed replies into `AdapterError`.

**Smoke run.** `toki index` on pypa/build 1.6.1 under v6 with OpenRouter and Codestral Embed:
status `ok`, 166 vectors 1,536 wide, no error or retry, about 6 s and $0.0017 a build; a
second call reused the build in 0.23 s. **Host drift:** `qwen/qwen3-embedding-8b` sent the
same 20 texts to each of its three OpenRouter hosts: the two bf16 hosts agreed to 3e-4
cosine, the third differed from both by up to 0.010 (mean about 0.996).

## Decisions taken along the way

- **Any target; naming the service is the consent** (D1). No list of cleared repositories
  and no separate switch: a config that names a service and a key already says where the
  code is meant to go.
- **Any model, with a preferred list as advice** (D2). An approved list would need a code
  change per model; the list lives in the configuration reference only (D5), and nothing in
  the code reads it.
- **No provider pinning on OpenRouter** (D3). The identity is the host and the model. The
  smoke run's host drift bears on this; it is left in the backlog, not changed.
- **Voyage folds into the adapter** (D4), with its identity unchanged, so existing Voyage
  indexes are reused.
- **Tokens counted as UTF-8 bytes for any service but Voyage.** An upper bound for byte-level
  tokenizers, under 8192, so no per-model tokenizer is needed; Voyage keeps its pinned one.
- **An empty key variable sends no `Authorization` header**, for local servers that take no
  key.

## Changes from the plan

- The configuration reference's OpenRouter example, on top of v6, was refused by `Config`:
  v6 carries Qwen3's `embedding_instruction`, which a hosted model refuses. The example now
  sets `embedding_instruction = ""`. The same paragraph wrongly said v6's 0.70 was chosen for
  UniXcoder; it was chosen for Qwen3-Embedding-0.6B.
- The host-drift arm was added to the smoke run to put a number on D3's risk.

## What is left

- A cut for a hosted model — [backlog entry](../../backlog.md#a-cut-for-a-hosted-embedding-model)
- Host drift on OpenRouter — [backlog entry](../../backlog.md#host-drift-on-openrouter)
