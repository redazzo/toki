---
kind: decision
date: 2026-11-24
status: superseded
---

# ADR-0007: Both Claude judge backends are cleared for any repository the coding agent works on

- **Status:** Superseded by [ADR-0027](./0027-findings-are-facts-and-the-caller-decides.md) (2026-12-14). Accepted, amended 2026-12-05
- **Date:** 2026-11-24
- **Supersedes:** [ADR-0006](./0006-claude-cli-judge-for-any-target.md): its decision 2
  (the API judge on a private repository needs a decision of its own) is replaced; its
  decisions 1 and 3 are restated here unchanged.

## Context

N5 says no source code leaves the approved environment unless the service receiving it is
cleared for it. The judge (stage 7) sends both units of a pair to Claude, by one of two
transports: the `claude` CLI on the user's subscription (`judge_backend = "cli"`) or the
Anthropic Messages API with a key (`judge_backend = "api"`).

ADR-0004 cleared the CLI judge for public targets only. ADR-0006 replaced that with "any
target" on the user's ruling (2026-11-23) that the subscription is a cleared service, but did
not say why, and left the API judge on a private repository without a decision. `Config`
defaults to `api`, and so does `config/v0.toml`, the config used when `--config` is not
given, so a check run without `config/v1.toml` used the uncleared path (D47).

The reason, which the user confirmed on 2026-11-24: toki runs inside the Yotamake
harness, after a coding agent (Claude Code) has written the diff. To write it, that agent has
already sent the repository's code to Anthropic. The judge sends a subset of that same code
(the new unit and the unit it resembles, from the same repository) to the same company. The
call is blind (ADR-0003, decision 2): no tools, no saved session, no context beyond the
pair, so the judge sees less than the agent that wrote the diff.

## Decision

In the context of the LLM judge (stage 7), facing N5's rule that code leaves only to cleared
services, we decided for **both judge backends cleared for any repository the harness's
coding agent is already allowed to send to Anthropic**, on the grounds that the judge adds no
new recipient, and against keeping the API judge to public targets, to achieve one clearance
rule that does not depend on the transport and a `Config` default that is cleared, accepting
that the clearance rests on the account's data-use terms rather than on anything toki
controls.

1. **`adapters/claude_cli.py` is the one place that runs the `claude` CLI.** The CLI judge
   (`adapters/claude_cli_judge.py`) and `experiments/llm.py`'s `cli` backend both call it.
   No other module runs the CLI. The call stays blind (ADR-0003, decision 2).
2. **`judge_backend = "cli"` and `judge_backend = "api"` are both cleared for any target**,
   public or private, under two conditions:
   - **The harness's coding agent works on that repository.** The argument is that the
     judge sends code the agent has already sent. A repository that the coding agent is not
     allowed to read is not cleared by this ADR, and running `toki check` on it needs a
     decision of its own.
   - **The account's terms are accepted for that code.** For `cli` that is the Claude
     subscription the CLI is logged in to; for `api` it is the organisation that owns the
     API key, which may have different terms from the subscription. If either account's
     data-use terms or settings change, or a different account is used, the clearance is
     checked again.
3. **`Config` keeps `api` as its default; any configuration file may choose `cli`.**
   `config/v1.toml` chooses `cli`, so phase 1 runs on the judge path phase 0 measured.
   With both backends cleared, the default is no longer an uncleared path, and `config/v0.toml`
   needs no change.

### Alternatives considered

- **Keep the API judge to public targets and make `cli` the default.** It closes the gap
  by moving the default, but a new default changes what `v0` means, and it keeps a
  distinction the reason above does not support: both transports reach the same company
  with the same code.
- **Record the reason as an amendment to ADR-0006 and clear the API judge separately.**
  Clearing the API judge replaces ADR-0006's decision 2, which the decisions README says
  needs a new ADR; one ADR keeps the rule and its reason in one place.
- **Clear any repository outright, with no condition.** Simpler, but then the clearance no
  longer follows from the reason given, which holds only where the coding agent already
  sends the code.

## Consequences

- **Positive:** the clearance has a stated reason that a reviewer can check; phase 1 can switch transport (for
  example, to run judge calls in parallel over the API) without a new decision.
- **Negative / accepted trade-offs:** a private repository's code goes to Anthropic through
  whichever judge a config chooses. The clearance depends on account terms outside the
  repository, so an N5 review must check which accounts are in use, not only the code. The
  API judge was never run at scale in phase 0; that is a measurement gap, not a clearance
  one.
- **Invariants this protects:** only `adapters/claude_cli.py` runs the `claude` CLI. Source
  code leaves the environment only through the package's adapters or `experiments/llm.py`:
  through either judge from any repository the coding agent works on; through
  `experiments/llm.py` and the Voyage embedder from a public target only. `toki` never
  imports `experiments` (ADR-0002).

## References

- [ADR-0006](./0006-claude-cli-judge-for-any-target.md): the decision this supersedes.
- [Architecture reference](../reference/architecture.md#where-code-can-leave-the-machine):
  the egress routes.
- [Configuration](../reference/configuration.md): `judge_backend`.

## Amendment, 2026-12-05

[ADR-0020](./0020-judge-clearance-names-no-harness.md) rewords the first condition of
decision 2 so that it names no harness: a Claude coding agent works on that repository,
whatever runs toki. A run by hand on a repository no such agent works on is outside the
clearance. The second condition and decisions 1 and 3 stand.
