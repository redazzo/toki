# Architecture Decision Records (ADRs)

This directory records the **architecturally significant decisions** behind the project: the
choices that are load-bearing, costly to reverse, and that constrain how the rest of the
system is built. Each ADR captures one decision, the alternatives considered, and the
trade-offs accepted, so future contributors can see which invariants are deliberate.

**The bar.** Write an ADR when reversing the choice later would mean touching many files,
migrating data, or breaking callers. A local implementation choice belongs in a record, not
here. Ask the user before writing one.

## Status legend

- **Accepted** — in force; the system is built this way today.
- **Proposed** — under discussion. Listed with the ADRs in force until it is accepted or
  withdrawn.
- **Superseded** — replaced by a later ADR, which its Status line links. The old one stays.
- **Withdrawn** — a proposal dropped before it was accepted. It stays, and its Status line
  says why.

## Supersede or amend

An ADR is never edited to reflect a change of mind. A dated amendment section at the end,
or a later ADR's **Amends** line, may correct a detail or add one. Write a new ADR that
states the whole decision as it now stands, and supersedes the old one, when the change
would:

- replace one of the old ADR's numbered decisions; or
- be its third amendment.

Then a reader finds the decision in one file, not spread over several amendments.

One exception: the rename from yotadiff to toki replaced the name in ADRs 0001 to 0015 in
place ([ADR-0018](./0018-rename-yotadiff-to-toki.md), decision 6). The ADRs whose decisions
name a renamed path (0012, 0014, 0015) carry a dated amendment saying so; with ADR-0018's
**Amends** line it counts as one amendment.

A link to a file that is renamed later is pointed at the new name, in any ADR, with its text
and the prose unchanged. That is not an amendment of the ADR it touches (ADR-0018's amendment
of 2026-12-05).

## Index

### In force

| ADR | Title | Status |
|-----|-------|--------|
| [0001](./0001-pipes-and-filters-with-hexagonal-edges.md) | Pipes and filters for the diff check, with external services behind ports | Accepted |
| [0002](./0002-experiments-as-a-second-composition-root.md) | The experiment harness is a second composition root, outside the package | Accepted |
| [0014](./0014-experiments-send-cleared-target-code-to-an-llm.md) | Experiment scripts may send code from a cleared repository to an LLM; toki holds no private data | Accepted |
| [0016](./0016-no-statement-windows.md) | Statement windows are removed; search compares units only | Accepted |
| [0017](./0017-prove-copies-by-normalised-hash.md) | An equal normalised hash of a statement run proves a copy, pairs it whatever its cosine, and is told to the judge | Accepted |
| [0018](./0018-rename-yotadiff-to-toki.md) | The project is renamed from yotadiff to toki, with no fallback for the old names | Accepted |
| [0021](./0021-command-line-for-everyday-use.md) | toki's command line has everyday and low-level commands, one home per repository, and readable output | Accepted |
| [0022](./0022-index-builds-on-demand-under-a-lock.md) | Index builds are made on demand under a per-repository lock, keyed by commit, config, embedder and format | Accepted |
| [0023](./0023-setup-saves-the-main-branch.md) | `toki setup --main` saves the main branch in the repository's config, outside `Config` | Accepted |
| [0026](./0026-the-caller-finds-families-in-the-findings.md) | The calling agent finds families of copies in toki's findings, and toki computes none | Accepted |
| [0027](./0027-findings-are-facts-and-the-caller-decides.md) | Findings are facts: the judge is removed, and the caller decides every finding | Accepted |
| [0028](./0028-the-caller-may-propose-a-shared-part-of-a-pair.md) | The caller may propose extracting a part that both sides of a pair share | Accepted |
| [0029](./0029-an-agent-panel-may-audit-precision.md) | An agent panel on Opus 5.5 or above may audit precision in place of a person | Accepted |
| [0032](./0032-hosted-embedders-are-reported-not-approved.md) | A hosted embedder sends code to the service its config names, which toki reports on every run, under a token limit toki knows or the config sets | Accepted |

### Superseded and withdrawn

| ADR | Title | Status |
|-----|-------|--------|
| [0003](./0003-experiments-send-public-target-code-to-an-llm.md) | Experiment scripts may send public target code to an LLM through one module | Superseded by [0014](./0014-experiments-send-cleared-target-code-to-an-llm.md) |
| [0004](./0004-claude-cli-channel-in-the-package.md) | The `claude` CLI is a judge backend, through one adapter, for public targets only | Superseded by [0006](./0006-claude-cli-judge-for-any-target.md) |
| [0005](./0005-voyage-embedder-for-public-targets.md) | The Voyage embedding API is an embedder backend, through one adapter, for public targets only | Superseded by [0030](./0030-hosted-embedders-for-any-target.md) |
| [0006](./0006-claude-cli-judge-for-any-target.md) | The `claude` CLI is a judge backend, through one adapter, for any target | Superseded by [0007](./0007-claude-judges-for-any-target.md) |
| [0007](./0007-claude-judges-for-any-target.md) | Both Claude judge backends are cleared for any repository the coding agent works on | Superseded by [0027](./0027-findings-are-facts-and-the-caller-decides.md) |
| [0008](./0008-statement-windows-for-fragments.md) | Statement windows find copied fragments, and put forward their functions | Superseded by [0016](./0016-no-statement-windows.md) |
| [0009](./0009-vector-cache-and-build-scoped-index.md) | Cached vectors are shared by text, and an index build is published whole | Superseded by [0022](./0022-index-builds-on-demand-under-a-lock.md) |
| [0010](./0010-judge-filters-invoking-llm-decides.md) | The judge filters, the invoking LLM decides, and the user approves | Superseded by [0024](./0024-intentional-pair-without-ranges-passes-f1-on-its-units.md) |
| [0011](./0011-review-script-outside-the-package.md) | The review script runs outside the package, through the CLI | Superseded by [0019](./0019-toki-review-is-a-command-in-the-package.md) |
| [0012](./0012-module-map-from-repository-declarations.md) | Scope and dependency rules come from a module map read from the repository's own declarations | Superseded by [0027](./0027-findings-are-facts-and-the-caller-decides.md) |
| [0013](./0013-index-if-missing-reuses-a-published-build.md) | `toki index --if-missing` reuses the published build of a commit, opt in | Superseded by [0022](./0022-index-builds-on-demand-under-a-lock.md) |
| [0015](./0015-report-only-sweep-for-copies-and-near-copies.md) | A report-only `toki sweep` lists copies and near-copies across a repository, ahead of phase 4 | Superseded by [0027](./0027-findings-are-facts-and-the-caller-decides.md) |
| [0019](./0019-toki-review-is-a-command-in-the-package.md) | `toki review` is a command in the package, with its I/O in an adapter module | Superseded by [0021](./0021-command-line-for-everyday-use.md) |
| [0020](./0020-judge-clearance-names-no-harness.md) | The judges are cleared for any repository a Claude coding agent works on, whatever runs toki | Superseded by [0027](./0027-findings-are-facts-and-the-caller-decides.md) |
| [0024](./0024-intentional-pair-without-ranges-passes-f1-on-its-units.md) | The judge filters, the invoking LLM decides, and an `intentional` pair without ranges is checked on its whole units | Superseded by [0027](./0027-findings-are-facts-and-the-caller-decides.md) |
| [0025](./0025-families-are-facts-for-the-caller.md) | toki tells the calling agent the families of copies it finds, and the agent decides on an abstraction | Superseded by [0026](./0026-the-caller-finds-families-in-the-findings.md) |
| [0030](./0030-hosted-embedders-for-any-target.md) | Any OpenAI-compatible embedding API is an embedder backend, through one adapter, for any target whose config names it | Superseded by [0031](./0031-hosted-embedders-need-the-users-approval.md) |
| [0031](./0031-hosted-embedders-need-the-users-approval.md) | A hosted embedder sends code only to a service the user approved for the repository, under a token limit toki knows or the config sets | Superseded by [0032](./0032-hosted-embedders-are-reported-not-approved.md) |

## Template

File: `docs/decisions/NNNN-<kebab-slug>.md`, numbered one above the highest here. Add a row
under "In force" above. Start from the decision template of the `write-doc` skill
(`templates/decision.md` in the skill). It says how to supersede or amend an ADR later.
When an ADR is superseded or withdrawn, move its row to the second table with its new
status, e.g. `Superseded by [NNNN](./NNNN-<slug>.md)`.

Older ADRs may have one `**Supersedes / amends:**` line. It means the same as the template's
separate **Supersedes** and **Amends** lines.
