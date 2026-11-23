---
kind: decision
date: 2026-11-21
status: superseded
---

# ADR-0004: The `claude` CLI is a judge backend, through one adapter, for public targets only

- **Status:** Superseded by [ADR-0006](./0006-claude-cli-judge-for-any-target.md)
- **Date:** 2026-11-21
- **Amends:** [ADR-0003](./0003-experiments-send-public-target-code-to-an-llm.md): decision 2
  (the `cli` backend's call now lives in the package's `adapters/claude_cli.py`, which
  `experiments/llm.py` calls) and its invariant (code may also leave through the CLI judge,
  for a public target only).

## Context

The baseline runs of the re-implementation sets (A9) need the LLM judge on every candidate
pair, about 40 per case. Over the API that costs money the user chose not to spend; they
want the judge on their Claude subscription through the `claude` CLI, as the data generation
already is (D14, D18). The judge is the package's `Judge` port, so a CLI judge belongs in
`adapters/`, beside the API judge, and is chosen by a `Config` field.

ADR-0003 put the blind CLI call in `experiments/llm.py` and cleared it only for code from
the public pinned target. Adapters must not import `experiments`, so the call has to move
into the package for the judge to use it. And a backend in the shipped `Config` lets
`yotadiff check` send any repository's code over the subscription, which N5 does not allow
unless that service is cleared for the code. The S13b design read raised both points (D20).

## Decision

In the context of a judge on the user's Claude subscription, facing ADR-0003's rule that the
CLI call lives in `experiments/` and N5's rule that code leaves only to cleared services, we
decided for **one blind CLI call in the package, `adapters/claude_cli.py`, used by a CLI
judge (`Config.judge_backend = "cli"`) and by `experiments/llm.py`, cleared for public
target code only**, and against keeping the CLI judge in `experiments/` or adding a
config guard, to achieve the same judge, prompt and verdicts on either backend, accepting
that nothing in the code stops the CLI judge from running on a private repository.

1. **`adapters/claude_cli.py` is the one place that runs the `claude` CLI.** The CLI judge
   (`adapters/claude_cli_judge.py`) and `experiments/llm.py`'s `cli` backend both call it.
   No other module runs the CLI. The call stays blind, as ADR-0003 decision 2 describes.
2. **`judge_backend = "cli"` is cleared for public targets only.** In phase 0 that is the
   pinned target of `experiments/target.py`. Running the CLI judge on a private repository
   needs a new decision first, as does running the API judge on one under N5.
3. **The default stays `api`.** `config/v0.toml` and `Config` default to the API judge; the
   CLI judge is chosen in an experiment config (`experiments/configs/`).

### Alternatives considered

- **Keep the CLI judge in `experiments/`, built by the runner behind a flag.** It needs no
  amendment, but puts a second `Judge` implementation outside the package, and the runner
  would build the judge differently from `pipeline.make_judge`.
- **A config guard (`allow_subscription_judge = true`) besides this ADR.** It makes turning
  the CLI on a deliberate act, but a flag in the same file as the backend adds little over
  choosing the backend, and phase 0 runs only on a public target.

## Consequences

- **Positive:** the judge runs on either backend with the same prompt, schema and answer
  checks (`PromptJudge`), so a run's verdicts do not depend on how the model was reached;
  one file to audit for every CLI call.
- **Negative / accepted trade-offs:** an N5 review now reads `adapters/claude_cli.py` and
  the configs that choose `cli`. Nothing mechanical stops a private repository's check from
  choosing the CLI judge; review and this ADR have to.
- **Invariants this protects:** only `adapters/claude_cli.py` runs the `claude` CLI. Source
  code leaves the environment only through the package's adapters or `experiments/llm.py`,
  and through the CLI (either caller) only from a public target. `yotadiff` never imports
  `experiments` (ADR-0002).

## References

- [ADR-0003](./0003-experiments-send-public-target-code-to-an-llm.md): the decision this
  amends.
- [Pipeline reference](../reference/diff-check-pipeline.md): the CLI judge and `claude_cli`.
- [Configuration](../reference/configuration.md): `judge_backend`.
