---
kind: decision
date: 2026-12-19
status: current
---

# ADR-0031: A hosted embedder sends code only to a service the user approved for the repository, under a token limit toki knows or the config sets

- **Status:** Accepted (2026-12-19), on the user's decisions of that day in the PR #97 review
  fixes (D0 and D0b; D1 to D4 taken as recommended under autopilot, then accepted with the
  ADR). Written before any code moved.
- **Date:** 2026-12-19
- **Supersedes:** [ADR-0030](./0030-hosted-embedders-for-any-target.md): its
  decision 2 (naming the service in a config is the consent) is replaced by decision 2 here,
  and its decision 3 (any model, the name is the identity) by decision 3; its decisions 1, 4
  and 5 are restated as decisions 1, 4 and 5. Superseding is needed because two of its
  numbered decisions are replaced. ADR-0030's amendment of
  [ADR-0027](./0027-findings-are-facts-and-the-caller-decides.md), decision 20 ("the hosted
  embedder a config names, from any target (ADR-0030)") carries over: read "the hosted
  embedder a config names and the user approved for the repository (ADR-0031)".
  [ADR-0014](./0014-experiments-send-cleared-target-code-to-an-llm.md), which points to
  ADR-0005 for the Voyage embedder, is read through this ADR too.
- **Builds on:** [ADR-0001](./0001-pipes-and-filters-with-hexagonal-edges.md): the hosted
  embedder stays one implementation of the `Embedder` port, in `adapters/`.
  [ADR-0021](./0021-command-line-for-everyday-use.md): an approval is kept in the
  repository's home, outside its working tree, and `toki setup` and `toki status` are where
  the user sets up and sees what a check will meet.
  [ADR-0022](./0022-index-builds-on-demand-under-a-lock.md), decision 1: the embedder's
  identity keys the vector cache and the index build, so what goes into it decides when
  vectors are reused.

## Context

ADR-0030 let any target send its code to the hosted embedding service its config names, and
made the config the consent: "the config file is reviewed with the repository it sits in".
The review of PR #97 found two gaps in that.

**The config chooses where code and a secret go, and no one is asked.** `toki check` reads
`.toki/config.toml` from the working tree. A branch, or a repository the user has just
cloned, can set `embedding_url` to any host and `embedding_key_env` to any environment
variable (`GITHUB_TOKEN`, `AWS_SECRET_ACCESS_KEY`). The next check sends the base index's code
to that host, with that variable's value as the bearer key. A coding session runs the check
on every branch, before anyone reviews the config. ADR-0030 weighed code leaving, not a
secret, and nothing on screen named the host: `toki status` said only "an API: nothing to
download".

**One fixed limit for every service but Voyage.** The adapter counts a text's tokens as UTF-8
bytes under a limit of 8,192, the shortest context of the preferred code models. Many models
a local server runs take 512 or 2,048 tokens. Over its context a server either refuses the
request, so no index is ever built, or truncates it without saying so, and the cut vectors are
cached under the model's identity. The batch limits (128 texts, 100,000 bytes a request) are
fixed too, and a service with lower per-request limits answers every build with an error.

The user decided on 2026-12-19 that an approval kept outside the repository, asked for by
`toki setup`, gates a hosted service, with the host shown wherever code is sent (D0), and
that the limits become settings, with suggested limits taken from the model (D0b).

## Decision

In the context of the `Embedder` port and N5, facing a repository's config that can send its
code and an environment secret to any host without the user's knowledge, and models whose
context toki cannot see, we decided for **an approval of each hosted service, given by the
user per repository and kept in the repository's toki home, and a token limit that comes
from the config or a table of known models' contexts, and is part of the embedder's
identity** (and against the config as the consent, one approval for all of a user's
repositories, and a fixed limit) to achieve that code and a key leave only for a service the
user said yes to, and that vectors are never cut silently, accepting one more step before a
hosted model's first check, and a model toki does not know that needs its limit set by hand.

1. **One adapter in `adapters/` calls hosted embedding APIs.** As ADR-0030, decision 1: it
   sends OpenAI's `/embeddings` request to the address the config gives (`embedding_url`),
   with the model it names (`embedding_model`) and a bearer key read from the environment
   variable it names (`embedding_key_env`); with no address the model is a local one.
   Voyage is this adapter with Voyage's address and its own extra request field. No other
   module in the package sends code to an embedding service.
2. **The user approves each hosted service, per repository; the config alone is not the
   consent.** An approval names the service's address and its key variable, and is kept in
   the repository's home (ADR-0021), outside its working tree, so no branch or clone can
   write one. A config whose service, or key variable, has no approval in that home sends
   nothing:
   - `toki status` names the service's host and whether it is approved; an unapproved one is
     a problem whose fix is `toki setup`.
   - `toki check` fails open before it sends anything (N6), saying the work was not
     checked and giving that fix; `toki index` and `toki sweep` refuse with the same text.
   - `toki setup` asks the user to approve the service the config names. Only an
     interactive yes, or `--approve <host>` naming the service's host, approves it: `--yes`
     does not, as a coding session steered by a hostile branch could pass it.

   Every hosted service needs one, Voyage with no address and a keyless server on a loopback
   address included: one rule, and a loopback port can be a tunnel. An approval given in one
   repository does not hold in another, so approving a service for a public repository does
   not let a branch of a private one send its code there. Every run that sends code names the
   host before it starts.
3. **Any model; the identity is the service, the model and, outside Voyage, its token
   limit.** toki keeps no list of allowed models and pins no provider behind a broker. It
   keeps a table of known models' contexts, the suggested limits: the token limit is
   `embedding_max_tokens` when the config sets it, else the table's entry for the model;
   a model the table does not know, with no setting, is a problem in `toki status` with its
   fix (set `embedding_max_tokens`), and the check fails open saying so, rather than a
   guess that would truncate in silence. The identity, which keys the vector cache and the
   index build (ADR-0022, decision 1), is the service's host and the model's name, and the
   token limit for any service but Voyage: a limit that changes which texts are split
   changes the vectors. Voyage's identity stays its model name and width, its limit fixed by
   its tokenizer. The batch sizes, `embedding_batch_texts` and `embedding_batch_tokens`, are
   settings too, and are not in the identity: they change how texts are sent, not their
   vectors. A preferred list of models known to be good at code embeddings stays advice in
   the [configuration reference](../reference/configuration.md).
4. **Alignment stays off for hosted models.** As ADR-0030, decision 4: an embedding API
   returns no token states, so a config that sets an address and turns alignment on is
   refused.
5. **The default stays local.** As ADR-0030, decision 5: `Config`'s defaults and every
   shipped `configs/vN.toml` embed locally; a shipped config that uses a hosted model needs
   its own experiment, for the model and its cut.

### Alternatives considered

- **The config is the consent (ADR-0030, decision 2).** It lets a branch or a clone pick the
  host and the secret, and a coding session runs the check before anyone reads the config.
- **One approval per user, for all their repositories.** Simpler to give, but approving a
  service for one repository would let any other, a private one included, send its code
  there.
- **`toki setup --yes` approves the service.** A session can be told to run it; an approval
  must take a person's yes or name the host it approves.
- **Approve only remote services, not Voyage's default or a keyless loopback server.** Two
  rules where one does, and a loopback port can forward to any host.
- **One fixed limit of 8,192 bytes, or a guess for an unknown model.** A model with a shorter
  context is refused by its server or truncated in silence, and the cut vectors are cached as
  if whole.
- **Put the batch sizes in the identity.** They do not change a vector, so it would only
  rebuild indexes for nothing.

## Consequences

- **Positive:** code and a key leave only for a service the user approved in that
  repository, and the user sees its host in `toki status` and at the start of every run that
  sends code. A model with a short context gets a limit that fits it, set by the table or by
  hand, and a service with low per-request limits gets batches that fit.
- **Negative / accepted trade-offs:** one more step before a hosted model's first check in
  each repository, and again when its address or key variable changes. An approval lives in
  the home, so it does not travel with the repository or to another machine. A model the
  table does not know needs `embedding_max_tokens` set by hand, and a wrong value set by hand
  still truncates or is refused. The table is toki's to keep current. A changed limit
  changes a non-Voyage identity, so the index is built again. As before, a service may change
  a model behind one name, and hosted models' cosines are unmeasured.
- **Invariants this protects:** in the package, only the hosted embedder adapter sends code
  off the machine, and only to the service the config names and the user approved for that
  repository; with a local model nothing leaves (N5). An approval is read from the
  repository's home, never from its working tree. No vector is cached under an identity whose
  limit was not the one it was embedded under. `toki` never imports `experiments`
  (ADR-0002).

## References

- [ADR-0030](./0030-hosted-embedders-for-any-target.md): the decision this supersedes once
  accepted.
- [Spec](../specifications/toki-diff-driven-similar-function-detection.md): N5, N6.
- [Architecture reference](../reference/architecture.md#where-code-can-leave-the-machine):
  the routes by which code leaves the machine.
- [Configuration reference](../reference/configuration.md#hosted-embedders): the settings
  and the preferred list.
