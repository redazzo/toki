---
kind: record
date: 2026-12-19
status: current
---

# Hosted embedders through any OpenAI-compatible API

**Date:** 2026-12-19 · **Status:** open, on branch `feat/openai-compatible-embedder` (PR #97),
not yet merged; the review fixes below are committed (`6906f27`), the approval's removal
not yet.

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

## Review fixes

The review of PR #97 (a summary and six line comments, on `f8c4bbf`) found ten problems,
F1 to F10. They were fixed on the same branch as a second multi-session effort under
autopilot, S0 to S5, uncommitted until its end. The user decided how to gate a hosted
service (D0: an approval kept outside the repository, asked for by `toki setup`, with the
host shown wherever code is sent) and that the limits become settings with suggested values
(D0b); autopilot took the recommended answer to D1 to D4.

| Step | What |
|---|---|
| S1 | [ADR-0031](../../decisions/0031-hosted-embedders-need-the-users-approval.md), Proposed, then accepted at the merge question: a hosted service sends code only once the user approved it for the repository; the token limit comes from the config or a table of known models and is in the identity; batch sizes are settings. It supersedes ADR-0030 (two of its numbered decisions change, so an amendment would not do). |
| S2 | Adapter fixes. A URL with no host or a bad port is an `AdapterError`, not a crash in `status`, `index` and `sweep` (F2). Voyage's address is compared normalised, and Voyage's preset (width, tokenizer, limit) applies to `voyage-code-3` only (F3). `http://` with a key only to a loopback host, and no redirect is followed (F6). An `error` member in a 200 reply is raised with its text (F7). The key is stripped, and one with a space, control or non-ASCII character left is refused without printing it (F8). |
| S3 | `embedding_max_tokens`, `embedding_batch_texts` and `embedding_batch_tokens` (hosted only). The limit is the setting, else the adapter's `KNOWN_CONTEXTS` table, else a problem with its fix; a non-Voyage identity ends `/max<limit>`; batch sizes are not in the identity. `toki status` names the limit and where it came from (F4, F5). |
| S4 | The approval (F1): `approved-services.json` in the repository's home, read and written by `adapters/home.py`. `toki status` names the host and whether it is approved; `toki check` fails open before sending anything; `toki index` and `toki sweep` refuse; every run that sends code names the host first. `toki setup` asks on a terminal, or takes `--approve <host>`; `--yes` approves nothing. |
| S5 | Stale references (F9): a backlog entry for ADR-0014's invariant, `experiments/target.py`'s ADR reference, a note on `site/sweep.md`'s example output. |

Tests: `tests/test_openai_embedder.py` gained a test for each S2 and S3 fix; the new
`tests/test_approval.py` covers the approval in `status`, `check`, `index`, `sweep` and
`setup`, with a check that sends nothing until the service is approved (F10).

How it works now: the [configuration reference](../../reference/configuration.md#hosted-embedders)
(the new settings, "Approving the service") and the
[pipeline reference](../../reference/diff-check-pipeline.md) ("Hosted services' approval",
"The hosted embedder").

**Changes from the plan.**

- S1 planned to amend ADR-0030; `docs/decisions/README.md` requires a supersede when a
  numbered decision is replaced, so ADR-0031 supersedes it; the user accepted it on
  2026-12-19.
- The limit above, and the identities given earlier in this record, changed in S3: the
  8192 limit is no longer fixed, and every non-Voyage identity now ends `/max<limit>`, so a
  hosted index built before these fixes is built again. A model outside the table (a local
  Ollama model, `voyage-4`) needs `embedding_max_tokens` set by hand.
  `experiments/host_drift.py` passes the 8192 it ran with.
- S4 came to about 545 changed lines in 15 files, over the session size; it was not split,
  since a gate with no way to approve would have left hosted checks unusable between
  sessions.
- An approval matches the exact address string. `experiments/` stays ungated: it is its own
  composition root (ADR-0002) and does not go through `commands.py`.

**The approval removed (2026-12-19).** The follow-up review of PR #97 showed that a coding
session steered by a hostile branch could approve the service itself with `toki setup
--approve <host>`, so the gate stopped silent sending but not a steered session. The user
chose to remove the gate and report the service instead:
[ADR-0032](../../decisions/0032-hosted-embedders-are-reported-not-approved.md) supersedes
ADR-0031. Naming the service in the config is the consent; `toki status` names its host,
address and key variable, and `toki check`, `toki index` and `toki sweep` name them on
stderr before they start. `approved-services.json`, `toki setup --approve`, setup's question
and check's `approval` failure are gone; `tests/test_approval.py` became
`tests/test_hosted_report.py`. A reply with `"error": null` beside its data is no longer an
error. How it works now: the configuration reference ("Reporting the service") and the
pipeline reference ("Hosted services, reported").

## What is left

- A cut for a hosted model — [backlog entry](../../backlog.md#a-cut-for-a-hosted-embedding-model)
- Host drift on OpenRouter — [backlog entry](../../backlog.md#host-drift-on-openrouter)
- A supersede of ADR-0014 — [backlog entry](../../backlog.md#adr-0014s-invariant-still-sends-the-voyage-embedder-to-adr-0005)
- The install guide and the site pin `@v0.7.0`, so the tag must follow the merge.
