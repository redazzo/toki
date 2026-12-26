---
kind: decision
date: 2026-12-20
status: current
---

# ADR-0034: Code goes only where the person running toki or an experiment has named, toki says where, and toki's tree holds no private data

- **Status:** Superseded in part by
  [ADR-0045](./0045-a-hosted-embedder-is-any-service-at-an-address-with-no-service-of-its-own.md)
  (decision 3; 2026-12-27); decisions 1, 2 and 4 to 9 in force. Accepted (2026-12-20), on the user's approval of the rationalisation plan
  that day and of its decision D1 (one rule for every route, and the principle reworded).
  Written under autopilot; the user reads the text in the effort's report, and the merge
  answer is the acceptance.
- **Date:** 2026-12-20
- **Supersedes:**
  [ADR-0014](./0014-experiments-send-cleared-target-code-to-an-llm.md), whole, with its two
  amendments: its decision 3's gate (the two conditions) becomes guidance in decision 7
  here.
  [ADR-0027](./0027-findings-are-facts-and-the-caller-decides.md), decisions 13, 20 and 21;
  its other decisions went to
  [ADR-0035](./0035-findings-are-facts-and-the-caller-decides-each-one.md),
  [ADR-0037](./0037-a-report-only-sweep-lists-copy-groups-for-a-reader-to-decide.md) and
  [ADR-0038](./0038-a-module-map-from-the-repositorys-declarations-gives-stage-8-facts.md).
  [ADR-0032](./0032-hosted-embedders-are-reported-not-approved.md), decisions 1, 2 and 5;
  its decisions 3 and 4 (the embedder's identity and token limit, alignment off) went to
  [ADR-0040](./0040-index-builds-the-vector-cache-and-the-embedder-identity.md).
  [ADR-0029](./0029-an-agent-panel-may-audit-precision.md), decision 2; its other
  decisions went to
  [ADR-0041](./0041-precision-audits-by-a-person-or-an-agent-panel.md).
  [ADR-0021](./0021-command-line-for-everyday-use.md), decision 10, with ADR-0027's
  amendment of it.
  [ADR-0002](./0002-experiments-as-a-second-composition-root.md), decision 3 and its
  invariant on where code leaves, which were no longer true.
  The decision map below says where each went.
- **Builds on:** [ADR-0033](./0033-chains-of-filters-with-ports-and-two-composition-roots.md):
  every service a stage needs is a port, all I/O in the package is in `adapters/`, and
  `experiments/` is a composition root outside the package.

## Context

Code can leave the machine by three routes today: the hosted embedder adapter in the package,
and the two backends of `experiments/llm.py` (the `claude` CLI through
`experiments/claude_cli.py`, and the Messages API). The rules for them are spread over six
ADRs, several of which say things that are no longer true:

- ADR-0002, decision 3, and its invariant say the harness sends code out only through the
  package's adapters. Since ADR-0014, `experiments/llm.py` sends code itself, and since
  ADR-0027 the module that runs the `claude` CLI lives in `experiments/`.
- ADR-0014 names the package's `adapters/claude_cli.py` (moved), keeps "the judges under
  ADR-0007 and the Voyage embedder under ADR-0005" (both gone), and its invariant allows the
  Voyage embedder "from a public target only". ADR-0032 allows any target. A reader had to
  follow ADR-0014 to ADR-0005, ADR-0030, ADR-0031 and ADR-0032, each "read through" the next.
- ADR-0027, decision 20, still says the Voyage embedder is the one route, "for public
  targets only".

The rules also pull against each other. A run of `experiments/llm.py`, which a person starts
by hand, needs ADR-0027 decision 21's two conditions (a Claude coding agent works on the
repository; the account's terms are accepted for its code), which "nothing can check but the
person who runs the script". The shipped tool sends any repository's code to whatever host a
config in that repository names, with a report and no gate (ADR-0032, decision 2), because a
gate that a steered coding session could pass itself protected less than it cost
(ADR-0031's review). So the strictest rule sat on the route used least, and ADR-0032 departed
from the principle "No new exposure" (`docs/principles.md`) without saying so.

On 2026-12-20 the user chose one rule for every route (decision D1 of the rationalisation),
with the principle reworded to "No new exposure by default".

## Decision

In the context of the routes by which a target repository's code can leave the machine,
facing two rules that were strictest where it mattered least and six ADRs that each read the
last one differently, we decided for **one rule for every route: code goes only to a service
that the person running toki, or an experiment, has named, whatever sends it says where, and
the shipped settings send nothing** (and against keeping a gate for experiments only, or a
gate per repository for the package) to achieve one rule a reader can find and check,
accepting that the person who names a service answers for what goes there.

1. **One rule.** A target repository's code leaves the machine only to a service the person
   running toki, an experiment or an audit has named: the hosted embedder a config names
   (decisions 3 and 4), the backend and model an experiment script is run with (decision
   6), or the model an audit panel runs on (decision 7). Whatever sends it says where: toki
   before it sends (decision 4); an experiment in its log entry, which records the backend
   and model with the rest of its configuration; and a panel in the record of each judge's
   model id that its run keeps
   ([ADR-0041](./0041-precision-audits-by-a-person-or-an-agent-panel.md), decision 2). With
   toki's shipped settings nothing leaves (decision 5). This is what N5's "cleared" means:
   named, and reported.
2. **The package sends code to no model.** No toki command, `check`, `sweep` and `index`
   included, makes a model call other than the embedder's. Nothing in the package imports
   `anthropic` or runs the `claude` CLI. `commands.py` and `adapters/home.py` open no
   network connection and call no model: they reach the embedder only through `pipeline`.
3. **One adapter sends code off the machine: the hosted embedder.**
   `adapters/openai_embedder.py` sends OpenAI's `/embeddings` request to the address the
   config gives (`embedding_url`), with the model it names (`embedding_model`) and a bearer
   key read from the environment variable it names (`embedding_key_env`); with no address
   the model is a local one. Voyage is this adapter with Voyage's address. No other module
   in the package sends code to any service. The adapter refuses an address with no host
   or a bad port, sends a key over `http://` only to a loopback host, follows no redirect
   and never prints a key.
4. **The config is the consent, and toki says where.** A hosted service needs no approval:
   naming it in a config is the choice. `toki status` names its host, address and key
   variable, and every run that sends code (`toki check`, `toki index`, `toki sweep`) names
   them before it starts. A repository's `.toki/config.toml` can name any host and any
   environment variable as the key, so a person running toki on a repository they do not
   trust reads that file first.
5. **The default stays local.** `Config`'s defaults and every shipped `configs/vN.toml`
   embed with a local model. Downloading a local model's pinned weights sends nothing of the
   target.
6. **In `experiments/`, only `llm.py` sends code to a model.** Scripts call its
   `make_ask(backend, model)`; no other file there calls a model's API. Its backends are
   `cli`, the blind `claude -p` call that `experiments/claude_cli.py` makes (an empty
   directory, no tools, settings, MCP servers or saved session, and the variables that would
   bill the API or route the call elsewhere removed, so it runs on the subscription), and
   `api`, the Messages API with the key `find_api_key` finds, with no tools.
   `experiments/claude_cli.py` is the one module that runs the `claude` CLI. A new backend
   goes in `llm.py` behind the same signature. A script names its backend and model on its
   command line, and its output records the model that answered. The harness's other
   network I/O only downloads pinned targets and datasets.
7. **The person who runs an experiment or an audit names the target, and answers for it.**
   `experiments/llm.py`, and an agent panel that audits findings (ADR-0041), may send code
   from any repository the person running them chooses. That person answers for the terms
   of the account in use (the subscription the `claude` CLI is logged in to, or the
   organisation that owns the API key) and for whether that code may go there. As guidance,
   not a gate: a public target, such as the pinned one in `experiments/target.py`, needs no
   thought; a non-public repository is on firm ground when a Claude coding agent already
   works on it, so its code already reaches that company, and the account's terms are
   accepted for that code. A change of account, terms or settings is a reason to think
   again.
8. **toki's working tree holds no data from a non-public repository.** No code, symbol,
   path, prompt, answer, label, index, vector, cache, sweep report or audit output built
   from a non-public repository is written inside toki's working tree, committed or not,
   git-ignored or not. It lives in that repository's data directory under toki's home
   (`~/.local/share/toki/<repo>-<hash>/` by default), as the commands' runs do. A script
   that can run on non-public code refuses an output path inside toki's working tree.
9. **A non-public run is described by counts, not code.** A log entry under
   `experiments/logs/` for a run on non-public code records the dataset by repository
   name, commit and counts, and its outputs by SHA-256 hash; it quotes no code, names no
   symbol or path from that code, and holds no prompt or answer. Records, backlog entries
   and other docs follow the same rule.

### Departure from the principle

The principle "No new exposure" said that using the tool sends the code to no one who does
not already have it. Hosted embedders (ADR-0030 to ADR-0032) and experiments on any cleared
repository (ADR-0014) already broke it without saying so. This ADR departs from it openly:
the principle is now "No new exposure by default" ([principles](../principles.md)). With
its shipped settings toki sends code to no one; it sends code elsewhere only where the
person running it has named, and it says where. The reason: a choice the person makes and
sees protects more than a gate that a steered session could pass (ADR-0032's context), and
one rule, the same for a config and an experiment, is one a reader can check.

### Alternatives considered

- **Keep the two conditions as a gate for experiments, and the report for the package.**
  It leaves the strictest rule on the route a person runs by hand and reads the output of,
  while the shipped tool, run by coding sessions on any repository, has none; and nothing
  but the person running the script could check the conditions anyway.
- **A gate per repository for hosted services (ADR-0031, decision 2).** A coding session
  steered by a hostile branch could approve the service itself, and the gate cost a store,
  a question, a flag and a check in three commands.
- **Keep "No new exposure" as it was, and list the routes as exceptions.** The principle
  would be false of the shipped tool the moment a config names a hosted model.
- **Restate each old ADR's egress rule where it was.** Six files would still each hold a
  part, and a citation of one would still have to be followed through the others.

## Consequences

- **Positive:** one rule, in one file, for every route; ADR-0002, ADR-0014, ADR-0027 and
  ADR-0032 no longer disagree on it. The person who names a service sees where code goes
  before it goes, whether it is a config or an experiment.
- **Negative / accepted trade-offs:** an experiment on a non-public repository no longer
  needs the two conditions to hold; the person running it answers for it, guided by them. A
  branch or a cloned repository's config can name any host and any environment variable as
  the key, and the next run sends the code and that variable's value there; the report
  names them, but only as the run starts. A private run's log can be checked only by
  someone who holds the repository and the outputs outside it. Beyond each script's refusal
  (decision 8), nothing mechanical stops private data landing in toki's working tree;
  review checks it.
- **Invariants this protects:** with the shipped settings no code leaves the machine; in the
  package only `adapters/openai_embedder.py` sends code off the machine, and only to the
  service a config names, which toki names before it sends; nothing in the package imports
  `anthropic` (an import-linter `forbidden` contract) or runs the `claude` CLI; in
  `experiments/` only `llm.py` sends code to a model and only `claude_cli.py` runs the
  `claude` CLI; toki's working tree and history hold no data from a non-public repository.

## Decision map

Every decision of the ADRs this supersedes, and where it is now.

| Old decision | Now |
|---|---|
| ADR-0014 d1 (only `experiments/llm.py` sends code to a model from `experiments/`) | d6 |
| ADR-0014 d2 (backends `cli` and `api`; the blind call) | d6, with the CLI call in `experiments/claude_cli.py` and the key from `find_api_key` |
| ADR-0014 d3 (code from a public target or a repository cleared under ADR-0007's two conditions; else a new decision) | d7: the two conditions become guidance, and the person running the script answers for the target |
| ADR-0014 d3, last clause (the judges under ADR-0007, the Voyage embedder under ADR-0005) | lapsed: the judges are gone (ADR-0027) and the hosted embedder is d3 and d4 |
| ADR-0014 d4 (no data from a non-public repository in toki's working tree) | d8 |
| ADR-0014 d5 (a non-public run logs counts, not code) | d9 |
| ADR-0014 invariants | d1 to d8 and this ADR's invariants; "the Voyage embedder from a public target only" lapsed (ADR-0030, ADR-0032) |
| ADR-0014 amendment 2026-12-05 (rename) | done, not restated |
| ADR-0014 amendment 2026-12-05 (clearance names no harness) | d7's guidance ("a Claude coding agent") |
| ADR-0027 d13 (a sweep sends no code to a model; its report from a non-public repository stays out of toki's tree) | d2 and d8 |
| ADR-0027 d20 (commands send no code to a model; `claude_cli.py` moves to `experiments/`; the one module that runs the CLI; the call stays blind) | d2 and d6; "the Voyage embedder, for public targets only" lapsed (ADR-0032) |
| ADR-0027 d21 (the two conditions for `experiments/llm.py`) | d7, as guidance |
| ADR-0027 Supersedes line, ADR-0007 and ADR-0020 (the judges' clearance; the two conditions) | through ADR-0027 d20 and d21 above; the judges' clearance lapsed with the judges in ADR-0027 |
| ADR-0027 invariants (no model call but the embedder's; only `experiments/claude_cli.py` runs the `claude` CLI) | d2, d6 and this ADR's invariants; its other invariants are ADR-0035's |
| ADR-0032 d1 (one adapter calls hosted embedding APIs) | d3 |
| ADR-0032 d2 (naming the service is the consent; `status` and each run report it; the adapter's rules) | d4 and d3; `status` also names the address, as built |
| ADR-0032 d5 (the default stays local) | d5 |
| ADR-0032 invariant (only the hosted embedder sends code off the machine; nothing leaves with a local model) | d3, d5 and this ADR's invariants |
| ADR-0029 d2 (a panel on a non-public repository needs ADR-0027 d21's conditions; its outputs stay out of toki's tree) | d7 and d8 |
| ADR-0029 invariant (code reaches a model only on the terms of ADR-0014 and ADR-0027 d21; toki sends code to no model) | d7 and d2 |
| ADR-0021 d10 (neither `commands.py` nor `adapters/home.py` opens a network connection or calls a model) | d2 |
| ADR-0021 d10, second half (the start guide, `setup` and `status` say the judge sends code to Anthropic) | lapsed by ADR-0027's amendment of 2026-12-14: no command sends code to a model |
| ADR-0002 d3 (N5 holds; the harness sends code only through the package's adapters; its own network I/O only downloads) | d1 and d6: `experiments/llm.py` is a route of its own |
| ADR-0002 invariant (code leaves only through the package's adapters, even in an experiment) | d1, d3 and d6 |

ADR-0032's decisions 3 and 4 went to ADR-0040; ADR-0027's decisions 1 to 7 to ADR-0035, 8
to 12 to ADR-0037 and 14 to 19 to ADR-0038; ADR-0029's decisions 1, 3 and 4 to ADR-0041; and
ADR-0021's decisions 3 and 6 to ADR-0033 and 1, 2, 4, 5 and 7 to 9 to
[ADR-0039](./0039-the-command-line-and-the-files-it-reads-and-writes-in-a-repository.md), as
their maps say.

## References

- [Design principles](../principles.md): "No new exposure by default".
- [Architecture reference](../reference/architecture.md#where-code-can-leave-the-machine):
  the routes as built.
- [Configuration reference](../reference/configuration.md#hosted-embedders): the hosted
  embedder's settings.
- [Spec](../specifications/toki-diff-driven-similar-function-detection.md): N5.
- `src/toki/adapters/openai_embedder.py`, `src/toki/commands.py` (`sending_to`),
  `experiments/llm.py`, `experiments/claude_cli.py`; `pyproject.toml`,
  `[tool.importlinter]`: the `anthropic` contract.
- [experiments/README.md](../../experiments/README.md): the scripts that call `llm.py`.
