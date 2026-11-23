---
kind: decision
date: 2026-11-23
status: superseded
---

# ADR-0006: The `claude` CLI is a judge backend, through one adapter, for any target

- **Status:** Superseded by [ADR-0007](./0007-claude-judges-for-any-target.md)
- **Date:** 2026-11-23
- **Supersedes:** [ADR-0004](./0004-claude-cli-channel-in-the-package.md): its decision 2
  (`judge_backend = "cli"` cleared for public targets only) is replaced for the CLI judge,
  and its clause that the API judge on a private repository needs a decision of its own is
  restated here (decision 2); its decision 3 (`cli` chosen only in experiment configs) is
  replaced; decision 1 is restated here unchanged.
- **Amends:** [ADR-0003](./0003-experiments-send-public-target-code-to-an-llm.md): its
  2026-11-22 amendment's pointer to ADR-0004 now reads ADR-0006, and the CLI judge is no
  longer limited to public targets (`experiments/llm.py`'s public-target rule stands);
  [ADR-0005](./0005-voyage-embedder-for-public-targets.md): its invariant, in which the
  `claude` CLI now leaves the public-target limit to `experiments/llm.py` (the Voyage API
  keeps it).

## Context

ADR-0004 moved the blind `claude -p` call into the package (`adapters/claude_cli.py`) so the
judge could run on the user's Claude subscription, and cleared that channel for public target
code only: under N5, code may leave the environment only to a service cleared for it, and at
the time only the public pinned target was.

Every judged run in phase 0 used the CLI judge. Phase 1 runs the check live, in report-only
mode, with the configuration phase 0 chose (`config/v1.toml`). On 2026-11-23, while S18b was
writing that configuration, the user ruled that ADR-0004's restriction was wrong: the Claude
subscription reached through the CLI is cleared for any repository's code. N5 holds as
written; what changed is which services count as cleared. The ruling covers the CLI only;
ADR-0004 also said the API judge on a private repository needs a decision of its own, and
no ADR has made it.

## Decision

In the context of the LLM judge (stage 7), facing N5's rule that code leaves only to cleared
services, we decided for **the CLI judge (`judge_backend = "cli"`) cleared for any target**,
on the user's ruling that the subscription is a cleared service, and against keeping
ADR-0004's public-only limit, to achieve the phase-1 check on the same judge path phase 0
measured, accepting that the subscription now sees private code whenever a config chooses
`cli`.

1. **`adapters/claude_cli.py` is the one place that runs the `claude` CLI.** The CLI judge
   (`adapters/claude_cli_judge.py`) and `experiments/llm.py`'s `cli` backend both call it.
   No other module runs the CLI. The call stays blind (ADR-0003, decision 2).
2. **`judge_backend = "cli"` is cleared for any target**, public or private. The API
   judge (`judge_backend = "api"`) is not covered: running it on a private repository still
   needs its own decision under N5, as ADR-0004 said. This ADR changes nothing for
   `experiments/llm.py`: experiment scripts still send public target code only (ADR-0003). It
   also changes nothing for the Voyage embedder (ADR-0005).
3. **`Config` keeps `api` as its default; any configuration file may choose `cli`.**
   ADR-0004 kept `cli` to experiment configs; `config/v1.toml` now chooses it, so phase 1
   runs on the judge path phase 0 measured.

### Alternatives considered

- **Keep ADR-0004's limit and run phase 1 on the API judge.** It keeps the old line, but
  the user ruled the line wrong, and the API path was never run at scale in phase 0, so
  phase 1 would start on an unmeasured transport.
- **Amend ADR-0004 instead of superseding it.** The change replaces one of its numbered
  decisions, which the decisions README says needs a new ADR.

## Consequences

- **Positive:** phase 1 runs on the transport phase 0 measured; the subscription spends no
  API credit.
- **Negative / accepted trade-offs:** a private repository's code goes to the subscription
  whenever its config chooses `cli`; an N5 review reads `adapters/claude_cli.py` and the
  configs that choose it. The CLI judge's latency (several seconds per call, calls in
  sequence) sets phase 1's check time until stage 7 runs calls in parallel (backlog, "Check
  latency").
- **Invariants this protects:** only `adapters/claude_cli.py` runs the `claude` CLI. Source
  code leaves the environment only through the package's adapters or `experiments/llm.py`;
  through the CLI judge from any target; through `experiments/llm.py` and the Voyage
  embedder from a public target only. `yotadiff` never imports `experiments` (ADR-0002).

## References

- [ADR-0004](./0004-claude-cli-channel-in-the-package.md): the decision this supersedes.
- [Pipeline reference](../reference/diff-check-pipeline.md): the CLI judge and `claude_cli`.
- [Configuration](../reference/configuration.md): `judge_backend`.
