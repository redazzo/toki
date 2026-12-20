---
kind: decision
date: 2026-12-19
status: superseded
---

# ADR-0032: A hosted embedder sends code to the service its config names, which toki reports on every run, under a token limit toki knows or the config sets

- **Status:** Superseded by [ADR-0034](./0034-code-goes-only-where-the-person-running-it-names.md) (decisions 1, 2 and 5) and
  [ADR-0040](./0040-index-builds-the-vector-cache-and-the-embedder-identity.md) (decisions 3 and 4; 2026-12-20). Accepted (2026-12-19), on the user's decision that day after the follow-up
  review of PR #97: "just remove it completely; the fact that it's using a remote model is
  just reported". Written before any code moved.
- **Date:** 2026-12-19
- **Supersedes:** [ADR-0031](./0031-hosted-embedders-need-the-users-approval.md): its
  decision 2 (the user approves each hosted service, per repository) is replaced by
  decision 2 here; its decisions 1, 3, 4 and 5 are restated as decisions 1, 3, 4 and 5.
  Superseding is needed because one of its numbered decisions is replaced. ADR-0031's
  reading of [ADR-0027](./0027-findings-are-facts-and-the-caller-decides.md), decision 20
  becomes "the hosted embedder a config names (ADR-0032)".
  [ADR-0014](./0014-experiments-send-cleared-target-code-to-an-llm.md), which points to
  ADR-0005 for the Voyage embedder, is read through this ADR.
- **Builds on:** [ADR-0001](./0001-pipes-and-filters-with-hexagonal-edges.md): the hosted
  embedder stays one implementation of the `Embedder` port, in `adapters/`.
  [ADR-0021](./0021-command-line-for-everyday-use.md): `toki status` is where the user sees
  what a check will meet. [ADR-0022](./0022-index-builds-on-demand-under-a-lock.md),
  decision 1: the embedder's identity keys the vector cache and the index build.

## Context

ADR-0031 gated a hosted service behind an approval the user gave per repository: `toki
setup` asked on a terminal, or took `--approve <host>`; without it `toki check` failed open
and `toki index` and `toki sweep` refused. The follow-up review of PR #97 showed that a
coding session steered by a hostile branch could approve the service itself: the branch
supplies the host, and `toki setup --approve <host>` records the approval in one
non-interactive command. Taking `--approve` away would leave only a terminal's yes, which no
coding session can give and which a script or CI cannot give either.

So the gate stopped silent sending but not a steered session, and it cost an approvals store,
a setup question, a flag, and a check in three commands. On 2026-12-19 the user chose to
remove it and report instead.

## Decision

In the context of the `Embedder` port and N5, facing a repository's config that names where
its code is embedded, and models whose context toki cannot see, we decided for **the config
as the consent, with the service's host and key variable reported by `toki status` and at
the start of every run that sends code, and a token limit that comes from the config or a
table of known models' contexts and is part of the embedder's identity** (and against an
approval per repository, and a fixed limit) to achieve that the user always sees where code
goes, with one rule and no step before a hosted model's first check, accepting that a branch
or a cloned repository's config can choose the host and the environment variable sent as the
key.

1. **One adapter in `adapters/` calls hosted embedding APIs.** As ADR-0031, decision 1: it
   sends OpenAI's `/embeddings` request to the address the config gives (`embedding_url`),
   with the model it names (`embedding_model`) and a bearer key read from the environment
   variable it names (`embedding_key_env`); with no address the model is a local one.
   Voyage is this adapter with Voyage's address and its own extra request field. No other
   module in the package sends code to an embedding service.
2. **Naming the service in the config is the consent; toki reports it.** A hosted service
   needs no approval. `toki status` names the service's host and its key variable, and
   every run that sends code (`toki check`, `toki index`, `toki sweep`) names them before it
   starts. The adapter's own rules still hold: an address with no host or a bad port is
   refused, a key goes over `http://` only to a loopback host, no redirect is followed, and
   a key is never printed.
3. **Any model; the identity is the service, the model and, outside Voyage, its token
   limit.** As ADR-0031, decision 3: the token limit is `embedding_max_tokens` when the
   config sets it, else the entry in toki's table of known models' contexts; a model the
   table does not know, with no setting, is a problem in `toki status` with its fix, and the
   check fails open saying so. The identity is the service's host and the model's name, and
   the token limit for any service but Voyage. The batch sizes, `embedding_batch_texts` and
   `embedding_batch_tokens`, are settings and are not in the identity.
4. **Alignment stays off for hosted models.** As ADR-0031, decision 4.
5. **The default stays local.** As ADR-0031, decision 5: `Config`'s defaults and every
   shipped `configs/vN.toml` embed locally.

### Alternatives considered

- **An approval per repository (ADR-0031, decision 2).** A coding session steered by a
  hostile branch could approve the service itself with `--approve <host>`, and it took a
  store, a question, a flag and a check in three commands.
- **Approval only on a terminal's yes.** It stops a steered session, but no script or CI
  could use a hosted model, and the store and the gate stay.
- **Restrict `embedding_key_env` to a toki-only prefix.** It would keep other secrets out of
  a hostile config's reach, but every user re-exports their key under a new name; the user
  judged it too complicated.

## Consequences

- **Positive:** one rule, and nothing to do before a hosted model's first check. The user
  sees the host and the key variable in `toki status` and at the start of every run that
  sends code.
- **Negative / accepted trade-offs:** a branch or a cloned repository's config can name any
  host and any environment variable as the key, and the next run sends the code and that
  variable's value there; the report names them, but only as the run starts. A user checking
  a repository they do not trust reads its `.toki/config.toml` first, as ADR-0030 asked. A
  model the table does not know needs `embedding_max_tokens` set by hand.
- **Invariants this protects:** in the package, only the hosted embedder adapter sends code
  off the machine, and only to the service the config names; with a local model nothing
  leaves (N5). No vector is cached under an identity whose limit was not the one it was
  embedded under. `toki` never imports `experiments` (ADR-0002).

## References

- [ADR-0031](./0031-hosted-embedders-need-the-users-approval.md): the decision this
  supersedes.
- [Spec](../specifications/toki-diff-driven-similar-function-detection.md): N5, N6.
- [Architecture reference](../reference/architecture.md#where-code-can-leave-the-machine):
  the routes by which code leaves the machine.
- [Configuration reference](../reference/configuration.md#hosted-embedders): the settings
  and the preferred list.
