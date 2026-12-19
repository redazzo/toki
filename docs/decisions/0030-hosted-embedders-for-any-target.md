---
kind: decision
date: 2026-12-19
status: superseded
---

# ADR-0030: Any OpenAI-compatible embedding API is an embedder backend, through one adapter, for any target whose config names it

- **Status:** Superseded by [ADR-0031](./0031-hosted-embedders-need-the-users-approval.md)
  (2026-12-19); accepted 2026-12-19, on the user's decisions that day (D1 to D3 of the
  OpenRouter embedder effort).
- **Date:** 2026-12-19
- **Supersedes:** [ADR-0005](./0005-voyage-embedder-for-public-targets.md): its decision 1
  (one Voyage adapter, the one place that calls the Voyage API) is replaced by decision 1
  here, and its decision 2 (public targets only) by decision 2; its decision 3 (the default
  stays local) is restated as decision 5, and the trade-off it accepted for alignment as
  decision 4. Superseding is needed because two of its numbered decisions are replaced.
  [ADR-0014](./0014-experiments-send-cleared-target-code-to-an-llm.md) (decision 3 and its
  invariants) points to ADR-0005 for the Voyage embedder; read this ADR there.
- **Amends:** [ADR-0027](./0027-findings-are-facts-and-the-caller-decides.md), decision 20:
  "an embedder that does so, which today is the Voyage embedder, for public targets only
  (ADR-0005)" now reads "the hosted embedder a config names, from any target (ADR-0030)".
  The rest of decision 20, and decision 21, stand.
- **Builds on:** [ADR-0001](./0001-pipes-and-filters-with-hexagonal-edges.md): the hosted
  embedder is one more implementation of the `Embedder` port, in `adapters/`.
  [ADR-0022](./0022-index-builds-on-demand-under-a-lock.md), decision 1: a hosted model's
  identity is its name (and the service), computed with no call, as Voyage's already is.

## Context

toki embeds with a local Hugging Face model or with voyage-code-3, which ADR-0005 let into
the package as the one hosted embedder, for public targets only. The user wants to embed
through OpenRouter, a broker that serves many embedding models (Voyage's, Mistral's
Codestral Embed, Qwen3-Embedding, OpenAI's and others) behind one API, and through any other
service with the same request shape: OpenAI's `/embeddings` (a model name and a list of
texts in, a list of vectors out, a bearer key). OpenAI, Voyage, and local servers such as
Ollama and LM Studio all accept that shape.

The Voyage adapter is already such a client with Voyage's values built in: its address, key
variable, tokenizer and batch limits are the only parts that are Voyage's own; batching,
retries and parsing are not. A second service written beside it would copy that code.

ADR-0005 also limited Voyage to public targets: "Using it on a private repository needs a
new decision first." N5 lets code leave only to an embedding service that is cleared for it.
The user decided on 2026-12-19 who clears it: whoever writes the config. A repository whose
config names a hosted embedder has chosen to send its code there, as a team that adopts any
hosted code tool does; toki does not second-guess that choice with a list of its own.

## Decision

In the context of the `Embedder` port and N5, facing users who want hosted code-embedding
models from many services, we decided for **one adapter for every embedding API with
OpenAI's `/embeddings` request shape, chosen by config settings, that any target may use
when its config names the service** (and against an allow-list of models with pinned
providers, a separate consent switch, or a sibling adapter per service) to achieve one
small, audited channel that any such service fits, accepting that toki does not stop a
config from sending private code to a service its owner has not vetted, nor notice a model
that a service changes behind one name.

1. **One adapter in `adapters/` calls hosted embedding APIs.** It sends OpenAI's
   `/embeddings` request to the address the config gives, with the model the config names
   and a bearer key read from the environment variable the config names. Three settings
   choose it: the service's address (`embedding_url`), the model (`embedding_model`), and
   the name of the key's environment variable (`embedding_key_env`); with no address the
   model is a local one, as today. Voyage is this adapter with Voyage's address and its own
   extra request field: `embedding_model = "voyage-code-3"` keeps working as it does. No
   other module in the package sends code to an embedding service.
2. **Naming the service in a config is the consent.** Any target may send code to the
   hosted embedder its config names. There is no list of cleared repositories, no switch
   beside the settings, and no check that the target is public. The config file is
   reviewed with the repository it sits in.
3. **Any model, and the name is the identity.** toki keeps no list of allowed models and
   pins no provider behind a broker. The embedder's identity, which keys the vector cache
   and the index build (ADR-0022, decision 1), is the service's host and the model's name,
   as Voyage's is its model name and width. A preferred list of models known to be good at
   code embeddings is advice in the [configuration reference](../reference/configuration.md),
   and nothing in the code reads it.
4. **Alignment stays off for hosted models.** Alignment's per-node vectors need token
   states that an embedding API does not return, so a config that sets an address and turns
   alignment on is refused, as voyage-code-3 with alignment is today.
5. **The default stays local.** `Config`'s defaults and every shipped `configs/vN.toml` embed
   locally; a hosted embedder is chosen in a repository's own config or an experiment's. A
   shipped config that uses one needs its own experiment, for the model and its cut.

### Alternatives considered

- **An allow-list of models, each with a pinned provider on OpenRouter.** It keeps one
  vector space per identity when a broker falls back to another provider, but it needs a
  code change for every new model and a decision for each; the user rejected it as more
  than the risk warrants. Decision 3 accepts the risk instead.
- **A consent switch beside the settings** (such as `allow_hosted_embedder = true`). It
  asks twice for one choice: a config that names a service and a key already says where the
  code is meant to go.
- **A sibling adapter per service, as Voyage's was.** Each would copy Voyage's batching,
  retries and parsing (about 120 lines), and an N5 review would read one file per service.
- **Keep hosted embedders for public targets only.** It keeps ADR-0005's rule, but users who
  choose a hosted model for their own code, the case the user asked for, could not use it.

## Consequences

- **Positive:** OpenRouter's embedding models, OpenAI's, Voyage's and a local server's are
  all reached by setting three values, with no code change; one file to audit for every
  hosted embedding call.
- **Negative / accepted trade-offs:** a config can send a whole private codebase to any
  service it names; nothing but review of that config stops it. A service, or a broker's
  provider, may change a model behind one name, and toki will mix the two vector spaces in
  one cache without noticing. Hosted models' cosines are unmeasured: the shipped cut (v6's
  0.70) was chosen for a local model, and a hosted model may need another. An index build
  sends the whole target and costs money per token.
- **Invariants this protects:** source code leaves the environment only through the
  package's adapters or `experiments/llm.py`. In the package, only the hosted embedder
  adapter sends code off the machine, and only to the service the config names; with a
  local model nothing leaves (N5). `toki` never imports `experiments` (ADR-0002).

## References

- [ADR-0005](./0005-voyage-embedder-for-public-targets.md): the decision this supersedes.
- [Spec](../specifications/toki-diff-driven-similar-function-detection.md): N5.
- [Architecture reference](../reference/architecture.md#where-code-can-leave-the-machine):
  the routes by which code leaves the machine.
- [Configuration reference](../reference/configuration.md): the settings and the preferred
  list.
