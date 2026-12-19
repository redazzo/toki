---
kind: decision
date: 2026-11-29
status: superseded
---

# ADR-0014: Experiment scripts may send code from a cleared repository to an LLM; toki holds no private data

- **Status:** Superseded by [ADR-0034](./0034-code-goes-only-where-the-person-running-it-names.md) (2026-12-20). Accepted (2026-11-30)
- **Date:** 2026-11-29
- **Supersedes:** [ADR-0003](./0003-experiments-send-public-target-code-to-an-llm.md): its decision 3 (public target code only) is
  replaced; its decisions 1 and 2 are restated here unchanged, with ADR-0004's amendment to
  decision 2 folded in.
- **Builds on:** [ADR-0007](./0007-claude-judges-for-any-target.md): its decision 2, the two
  conditions under which a repository's code may go to Anthropic.

## Context

Step 1 of the [full-repo sweep](../backlog/sweep-design.md) is an experiment on two
repositories: hono at a pinned public commit, and the repository of the first-use trial,
which is private. Part of it asks Claude whether two files are one abstraction written twice
(the container prompt). That call goes through `experiments/llm.py`, and ADR-0003, decision 3,
lets `llm.py` send code from the public pinned target only: "A private target needs a new
decision first."

The same private code already reaches Anthropic by two cleared routes. The coding agent that
works on the repository sends it, and ADR-0007 clears both judge backends for any repository
that agent works on, under the account's accepted terms; the first-use trial judged unit
pairs from this repository that way. A container prompt sends more of a file than a judge
call does (outlines and the matched parts of two files), but to the same company, from code
the agent has already sent.

The second concern is the log. An experiment's log under `experiments/logs/` is committed and
never edited (CLAUDE.md, Conventions), and its runs go to `experiments/logs/runs/<entry>/`.
For a public target, quoting code there is harmless. For a private one it would put that code
in this repository's history for good. The first-use trial kept its outputs outside the
repository for that reason.

Under ADR-0003, decisions 1 and 2 still hold. Replacing decision 3 is a change the decisions
README says needs a new ADR, and ADR-0003 already carries two amendments, so this ADR states
the whole rule.

## Decision

In the context of experiment scripts that send code to a model, facing ADR-0003's rule that
only public target code may go, we decided for **`experiments/llm.py` sending code from any
repository cleared under ADR-0007's two conditions, and the toki repository holding no
data from a non-public repository, anywhere in its working tree** (and against a container judge inside
the package, or running the experiment on public code only), to achieve a measurement on the
real repository the sweep is meant for, accepting a second route by which private code
reaches Anthropic and a log entry that a reader cannot check against the code itself.

1. **Only `experiments/llm.py` sends code to a model from `experiments/`.** Scripts call its
   `make_ask(backend, model)`. No other file in `experiments/` runs the `claude` CLI or calls
   the Anthropic API. (ADR-0003, decision 1, unchanged.)
2. **Backends: `cli` and `api`.** `cli` is the blind `claude -p` call that the package's
   `adapters/claude_cli.py` makes (empty directory, no tools, settings, MCP servers or saved
   session, API key variables removed, so it uses the subscription). `api` calls the Messages
   API with the key `anthropic_key` finds, with no tools. A new backend is added there,
   behind the same `Ask` signature. (ADR-0003, decision 2, as ADR-0004 amended it.)
3. **Code from a public target, or from a repository cleared under ADR-0007.** What these
   calls send comes from a public target, such as the pinned one in `experiments/target.py`,
   or from a repository that meets both of ADR-0007's conditions: the harness's coding agent
   works on it, and the terms of the account in use (the subscription for `cli`, the key's
   organisation for `api`) are accepted for that code. Any other repository needs a new
   decision.
   Decisions 1–3 are about `experiments/` only. They change nothing about what the package
   sends: the judges stay under ADR-0007 and the Voyage embedder under ADR-0005.
4. **The toki repository never holds data from a non-public repository.** This holds for
   the whole repository, not only for `experiments/`: no code, symbol, path, prompt, answer,
   label, index, vector or cache built from a non-public repository is written inside
   toki's working tree, committed or not, git-ignored or not (so no private index under
   `.cache/` either). Such data lives in that repository's data directory,
   `~/.local/share/toki/<repo>-<hash>/`, as the CLI's runs already do. A script that can
   run on non-public code refuses an output path inside toki's working tree.
5. **An experiment on non-public code logs counts, not code.** Its log entry under
   `experiments/logs/` records the dataset by repository name, commit and counts, and its
   outputs by SHA-256 hash; it quotes no code, names no symbol or path from that code, and
   holds no prompt or answer. Records, backlog entries and other docs follow the same rule:
   they describe a private repository's files and functions, never name or quote them, as
   the first-use record and the sweep design already do.

### Alternatives considered

- **A container judge in the package, behind the `Judge` port.** ADR-0007 would clear it
  with no new decision, but it ships a prompt that no stage calls yet, before step 1 has shown
  the sweep is worth building.
- **Run step 1 on public code only.** No new route, but the sweep design asks whether its
  figures hold on the repository it is for; hono alone cannot answer that.
- **Amend ADR-0003 instead.** Decision 3 is replaced, not corrected, and it would be the
  third amendment; the decisions README asks for a new ADR in both cases.

## Consequences

- **Positive:** the sweep's experiment can be measured on a real private repository without
  a package change; the rule for what `llm.py` may send now matches the judge's (ADR-0007).
- **Negative / accepted trade-offs:** an N5 review now checks, for `llm.py` as for the
  judges, which accounts are in use and on which repositories. A private run's log can be
  checked only by someone who holds the repository and the outputs outside it; the hashes
  show the outputs were not changed, not that they were right. Beyond each script's own
  refusal (decision 4), nothing mechanical stops private data landing in the working tree;
  review has to check it.
- **Invariants this protects:** `toki` never imports `experiments` (ADR-0002). Source
  code leaves the environment only through the package's adapters or `experiments/llm.py`:
  through either judge or `llm.py` from any repository cleared under ADR-0007; through the
  Voyage embedder from a public target only (ADR-0005). The toki repository, its working
  tree and its history hold no data from a non-public repository.

## References

- [ADR-0003](./0003-experiments-send-public-target-code-to-an-llm.md): the decision this
  supersedes.
- [ADR-0007](./0007-claude-judges-for-any-target.md): the clearance conditions this reuses.
- [The sweep design](../backlog/sweep-design.md): step 1 and its gates.
- [Architecture reference](../reference/architecture.md#where-code-can-leave-the-machine):
  the egress routes, updated for this ADR.
- [The first-use record](../records/2026/2026-11-25-first-use-with-yotamake.md): outputs kept
  outside the repository.
- `experiments/llm.py`, `experiments/README.md`.

## Amendment, 2026-12-05

[ADR-0018](./0018-rename-yotadiff-to-toki.md) renamed the project from yotadiff to toki and
replaced the name in this ADR in place, `~/.local/share/yotadiff` becoming
`~/.local/share/toki`, as a one-off exception to "never edited". What each decision says is
unchanged.

## Amendment, 2026-12-05 (clearance)

[ADR-0020](./0020-judge-clearance-names-no-harness.md) rewords ADR-0007's first condition
so that it names no harness. Where this ADR says "the harness's coding agent", read "a
Claude coding agent", whatever runs toki. A run by hand on a repository no such agent works
on is outside the clearance.
