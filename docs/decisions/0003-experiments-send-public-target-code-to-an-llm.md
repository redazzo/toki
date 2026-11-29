---
kind: decision
date: 2026-11-21
status: superseded
---

# ADR-0003: Experiment scripts may send public target code to an LLM through one module

- **Status:** Superseded by [ADR-0014](./0014-experiments-send-cleared-target-code-to-an-llm.md) (2026-11-30); amended 2026-11-22 and 2026-11-23
- **Date:** 2026-11-21
- **Amends:** [ADR-0002](./0002-experiments-as-a-second-composition-root.md): decision 3
  ("N5 still holds. The harness sends source code out only through the package's adapters")
  and its matching invariant. Code from the public pinned target may now also leave through
  `experiments/llm.py`.

## Context

The re-implementation set (A9) needs two model calls per seed function: one describes the
seed, and a separate blind call writes it again from that description (D6). Making test
data is not part of the pipeline: no stage needs it, so the package's `Judge` adapter, which
classifies a pair, does not fit.

The user wants these calls to run on their Claude subscription through the `claude` CLI, not
on API credit (D14), with the backend a setting: CLI, API, or later MCP (D15). ADR-0002 lets
the harness send source code out only through the package's adapters, which rules out
both the CLI and a direct API call from `experiments/`. The design review of S13 flagged
the conflict.

The code sent is hono at a pinned public commit (D1), so N5's concern, private code leaving
an approved environment, does not apply to it.

## Decision

In the context of experiment scripts that generate data with an LLM, facing ADR-0002's rule
that code leaves only through the package's adapters, we decided for **one module,
`experiments/llm.py`, through which experiment scripts may send code from the public pinned
target to Claude**, with a backend chosen per run (and against a new port and adapter in the
package, or dropping the CLI), to achieve data generation on the user's subscription without
package code that no stage uses, accepting a second place the N5 audit must read.

1. **Only `experiments/llm.py` sends code to a model from `experiments/`.** Scripts call
   its `make_ask(backend, model)`. No other file in `experiments/` runs the `claude` CLI or
   calls the Anthropic API.
2. **Backends: `cli` and `api`.** `cli` runs `claude -p` blind (empty directory, no tools,
   settings, MCP servers or saved session) with the API key variables removed from its
   environment, so it uses the subscription. `api` calls the Messages API with the key
   `anthropic_key` finds, with no tools. A new backend is added there, behind the same
   `Ask` signature.
3. **Public target code only.** What these calls send comes from the pinned public target
   in `experiments/target.py`. A private target needs a new decision first.

### Alternatives considered

- **A `Generator` port and an adapter in the package.** It keeps ADR-0002's wording, but
  adds a port no stage calls and ships data-generation code in `yotadiff`.
- **API only, through the judge's client.** It spends API credit, which the user chose not
  to do, and stretches the judge adapter past its job.

## Consequences

- **Positive:** data generation runs on the subscription or on the API by a flag, with one
  file to audit for what leaves the machine.
- **Negative / accepted trade-offs:** an N5 review now reads `experiments/llm.py` as well as
  the package's adapters. Nothing mechanical stops another `experiments/` file from calling
  a model; review has to check it.
- **Invariants this protects:** `yotadiff` never imports `experiments` (ADR-0002, decision
  2). Source code leaves the environment only through the package's adapters or
  `experiments/llm.py`, and through `llm.py` only from the public pinned target.

## References

- [ADR-0002](./0002-experiments-as-a-second-composition-root.md): the decision this amends.
- [experiments/README.md](../../experiments/README.md): the re-implementation set and its
  backends.
- `experiments/llm.py`, `experiments/reimplement.py`.

## Amendment, 2026-11-22

[ADR-0004](./0004-claude-cli-channel-in-the-package.md) amends decision 2 and the invariant:
the `cli` backend's blind call now lives in the package's `adapters/claude_cli.py`, which
`experiments/llm.py` calls, and code from a public target may also leave through the CLI
judge (`judge_backend = "cli"`). Read the two together.

## Amendment, 2026-11-23

[ADR-0006](./0006-claude-cli-judge-for-any-target.md) supersedes ADR-0004: the CLI judge
(`judge_backend = "cli"`) is cleared for any target. This ADR's own rule is unchanged:
`experiments/llm.py` sends public target code only.
