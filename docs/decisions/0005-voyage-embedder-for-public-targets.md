---
kind: decision
date: 2026-11-22
status: superseded
---

# ADR-0005: The Voyage embedding API is an embedder backend, through one adapter, for public targets only

- **Status:** Superseded by [ADR-0030](./0030-hosted-embedders-for-any-target.md) (2026-12-19); amended 2026-11-23
- **Date:** 2026-11-22
- **Amends:** [ADR-0004](./0004-claude-cli-channel-in-the-package.md): its invariant (source
  code may also leave through the Voyage embedder, from a public target only).

## Context

Experiment E4 picks the embedding model (spec, "Evaluation and rollout"). The candidates the
user chose (D8, D25) are three local models (UniXcoder, Qwen3-Embedding-0.6B,
gte-modernbert-base) and voyage-code-3, which is served only through Voyage AI's HTTP API.
The embedder is the package's `Embedder` port, chosen by `Config.embedding_model` in
`pipeline.make_embedder`, so an API embedder belongs in `adapters/`, beside the local ones.

N5 says no source code leaves the approved environment unless the embedding service is
cleared for it. Until now only Claude was cleared (ADR-0003, ADR-0004), and only for public
target code. Once a Voyage adapter is in the package, `toki check` with
`embedding_model = "voyage-code-3"` would send any repository's code, and the index build
would send the whole codebase, to a third party. The S15 design step raised this (D22).

## Decision

In the context of E4 comparing voyage-code-3 with local models, facing N5's rule that code
leaves only to cleared services, we decided for **one Voyage adapter in the package,
`adapters/voyage_embedder.py`, chosen by `embedding_model = "voyage-code-3"` and cleared
for public target code only**, and against leaving voyage-code-3 out of E4 or putting its
client in `experiments/`, to achieve a like-for-like comparison through the same port and
stages, accepting that nothing in the code stops it from running on a private repository.

1. **`adapters/voyage_embedder.py` is the one place that calls the Voyage API.** It reads
   its key from `VOYAGE_API_KEY`. No other module sends code to Voyage.
2. **The Voyage embedder is cleared for public targets only.** In phase 0 that is the pinned
   target of `experiments/target.py` (and the public POJ-104 programs). Using it on a
   private repository needs a new decision first.
3. **The default stays local.** `config/v0.toml` and `Config` default to UniXcoder; the
   Voyage embedder is chosen in an experiment config (`experiments/configs/`). If E4 picks
   it for phase 1, that choice needs the clearance for the target's code that N5 asks for.

### Alternatives considered

- **Leave voyage-code-3 out of E4.** No new channel for code, but E4 then compares only
  local models, and the one hosted code model the user chose goes untested.
- **A Voyage client in `experiments/`, injected by the runner.** It keeps the channel out
  of `toki check`, but it puts a second `Embedder` implementation outside the package,
  the runner would build the embedder differently from `pipeline.make_embedder`, and
  ADR-0003 allows only `experiments/llm.py` to send code to a model.

## Consequences

- **Positive:** every E4 arm runs through the same port, stages and runner, so the arms
  differ only in the model; one file to audit for every Voyage call.
- **Negative / accepted trade-offs:** an N5 review now also reads
  `adapters/voyage_embedder.py` and the configs that choose `voyage-code-3`. An index build
  sends the whole target to Voyage, which costs money per token. Alignment's per-node
  vectors (`embed_nodes`) need token states the API does not return, so the Voyage
  embedder cannot run with alignment on.
- **Invariants this protects:** source code leaves the environment only through the
  package's adapters or `experiments/llm.py`, and through the `claude` CLI or the Voyage
  API only from a public target. `toki` never imports `experiments` (ADR-0002).

## References

- [ADR-0004](./0004-claude-cli-channel-in-the-package.md): the decision this amends.
- [Spec](../specifications/toki-diff-driven-similar-function-detection.md): N5 and E4.
- [Pipeline reference](../reference/diff-check-pipeline.md): the embedder adapters.

## Amendment, 2026-11-23

[ADR-0006](./0006-claude-cli-judge-for-any-target.md) supersedes ADR-0004 and amends the
invariant above: the CLI judge may send code from any target; `experiments/llm.py` (through
the CLI or the API) and the Voyage API still only from a public target.
