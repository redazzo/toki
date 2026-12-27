---
kind: decision
date: 2026-12-27
status: current
---

# ADR-0046: A hosted embedder is the service at the address a config gives, and toki knows no service by name

- **Status:** Accepted (2026-12-27), on the user's decision that day to remove Voyage as an
  option, and their choice, between removing the special case, removing it from the docs
  only, and leaving it, of the first.
- **Date:** 2026-12-27
- **Supersedes:**
  [ADR-0034](./0034-code-goes-only-where-the-person-running-it-names.md), decision 3: its
  sentence "Voyage is this adapter with Voyage's address" is dropped, and the rest is
  restated as decision 1 here.
  [ADR-0040](./0040-index-builds-the-vector-cache-and-the-embedder-identity.md), decisions 1
  and 2: what they say of `voyage-code-3` and of Voyage's address is dropped, and the rest
  is restated as decisions 2 and 3 here.
  The decision map below says where each went.
- **Builds on:** ADR-0034, decisions 1, 2 and 4 (code goes only where the person running
  toki has named, and toki says where); ADR-0040, decision 3 (alignment stays off for a
  hosted model) and decisions 4 to 12.

## Context

The hosted embedder began as an adapter for one service, Voyage AI
([ADR-0005](./0005-voyage-embedder-for-public-targets.md)), and became the adapter for any
service with OpenAI's `/embeddings` request shape
([ADR-0030](./0030-hosted-embedders-for-any-target.md)). Voyage stayed in it as a special
case: `embedding_model = "voyage-code-3"` with no `embedding_url` named Voyage's API;
Voyage's address got Voyage's key variable (`VOYAGE_API_KEY`), a label of its own in the
embedder's identity (`voyage`) and a request field (`truncation: false`); and
`voyage-code-3` had a pinned vector width and its own tokenizer, loaded through
transformers, which fixed its token limit and refused `embedding_max_tokens`.

That is one service's rules inside an adapter for any service: a second way to name a
hosted model, a second way to count tokens, a second shape of identity, and the hosted
path's only use of transformers. No default or shipped config uses it, and the cut and every
result were measured with a local model. The user decided to remove it.

## Decision

In the context of a hosted embedder that serves any service at an address, facing one
service with rules of its own in it, we decided for **one rule for every hosted service:
the address, the model and the key variable all come from the config, and toki knows no
service by name** (and against keeping Voyage's rules, or only leaving them out of the
docs) to achieve one way to name, measure and identify a hosted model, accepting that a
`voyage-code-3` config stops working as written and an index built under it is not found
again.

1. **One adapter sends code off the machine: the hosted embedder.**
   `adapters/openai_embedder.py` sends OpenAI's `/embeddings` request to the address the
   config gives (`embedding_url`), with the model it names (`embedding_model`) and a bearer
   key read from the environment variable it names (`embedding_key_env`); with no address
   the model is a local one, whatever its name. No address, key variable or request field
   is built in for any service. No other module in the package sends code to any service.
   The adapter refuses an address with no host or a bad port, sends a key over `http://`
   only to a loopback host, follows no redirect and never prints a key.
2. **The embedder's identity names everything that changes a vector, and nothing else.** It
   is a string the embedder adapter makes from the config's embedder settings and its own
   fixed specs, without loading a model or calling a service (`identity_of` in each
   adapter), so a command finds its build by key before it loads anything. For a local
   (Hugging Face) model it names the model, its pinned revision, the dtype, the device, the
   special tokens around the code and the pooling, and, when the config sets an embedding
   instruction, `+instruct-` and the first 16 hex digits of the SHA-256 of what goes in
   front of a text; with no instruction it ends after the pooling. For a hosted model it
   names the address's host, the model's name and the token limit. The request batch sizes
   change no vector and are not in it. A field of a local model's spec that changes vectors
   but is not in the identity (its input length) changes only under a new config version
   (N4). Where the identity is built and how it reads is the
   [pipeline reference](../reference/diff-check-pipeline.md)'s to describe, with the
   [configuration reference](../reference/configuration.md#hosted-embedders) for the
   settings in it.
3. **A hosted model's token limit comes from the config or toki's table, never a guess,
   and its tokens are counted as UTF-8 bytes.** toki keeps no list of allowed models and
   loads no service's tokenizer. The token limit is `embedding_max_tokens` when the config
   sets it, else the entry for the model in toki's table of known models' contexts; a model
   the table does not know, with no setting, is a problem in `toki status` with its fix,
   and a check fails open saying so, rather than truncate in silence. A text's bytes are
   never fewer than its tokens, so a text under the limit in bytes is under it in tokens.
   The batch sizes, `embedding_batch_texts` and `embedding_batch_tokens`, are settings
   outside the identity. A preferred list of models known to be good at code embeddings is
   advice in the configuration reference.
4. **Voyage is a service like any other.** A config may still give Voyage's address in
   `embedding_url`, with a model and a key variable, as for any service; toki adds nothing
   for it. `embedding_model = "voyage-code-3"` with no address names a local model toki
   does not have, and is refused as any unknown local model is. There is no fallback or
   alias (ADR-0039, decision 11: no compatibility before 1.0).

### Alternatives considered

- **Leave Voyage's rules in.** They work, and its tokenizer counts exactly where bytes
  over-count. But they are the only service-specific code in the adapter, and nothing
  measured depends on them.
- **Stop offering Voyage in the README and the site, and keep the code.** The smaller
  change, but the second set of rules stays to be read, tested and kept right.
- **Refuse Voyage's address.** Nothing is gained: the config is the consent (ADR-0034,
  decision 4), for that address as for any other.

## Consequences

- **Positive:** one way to name a hosted model, one way to count its tokens and one shape
  of identity. The hosted path no longer imports transformers, so an install without the
  local model's packages would need only the adapter's standard-library HTTP (not built;
  torch and transformers are still core dependencies).
- **Negative / accepted trade-offs:** a config with `embedding_model = "voyage-code-3"` and
  no address is refused until it gives `embedding_url`, `embedding_key_env` and
  `embedding_max_tokens`. Counted in bytes, code with many multi-byte characters is split
  sooner than Voyage's tokenizer would split it. The request no longer carries
  `truncation: false`; the byte count keeps a text under the limit the config or the table
  gives, so a wrong limit there is the one way a text could be cut in silence. An index
  built under the identity `voyage:voyage-code-3/1024` is not found again and is rebuilt.
  The E4 experiment's Voyage arm (`experiments/configs/e4-voyage.toml`) no longer runs at
  the head; it runs at the tag `v0.11.0`.
- **Invariants this protects:** code leaves the machine only through the hosted embedder,
  only to the address the config names; a key goes only there; the identity covers
  everything that changes a vector; a hosted model's limit is never guessed.

## Decision map

| Old decision | Where it went |
|---|---|
| ADR-0034 d3 (one adapter sends code off the machine; "Voyage is this adapter with Voyage's address") | d1; the sentence on Voyage lapsed (d4) |
| ADR-0040 d1 (the identity; a hosted one names the label, `voyage` at Voyage's address, the model, a pinned width and the limit where tokens are counted as bytes) | d2: the host, the model and the limit, for every hosted model |
| ADR-0040 d2 (the limit from the config or the table; `voyage-code-3` refuses the setting) | d3; the refusal lapsed with the tokenizer |

## References

- [ADR-0034](./0034-code-goes-only-where-the-person-running-it-names.md) and
  [ADR-0040](./0040-index-builds-the-vector-cache-and-the-embedder-identity.md): the
  decisions this restates.
- [Configuration reference](../reference/configuration.md#hosted-embedders): the settings.
- `src/toki/adapters/openai_embedder.py`: the adapter.
