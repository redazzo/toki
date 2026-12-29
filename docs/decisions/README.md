# Architecture Decision Records (ADRs)

This directory records the **architecturally significant decisions** behind the project: the
choices that are load-bearing, costly to reverse, and that constrain how the rest of the
system is built. Each ADR captures one decision, the alternatives considered, and the
trade-offs accepted, so future contributors can see which invariants are deliberate.

**The bar.** Write an ADR when reversing the choice later would mean touching many files,
migrating data, or breaking callers. A local implementation choice belongs in a record, not
here. Ask the user before writing one.

**Requirements go elsewhere.** What must stay true, however the system is built, is an N or F
requirement in the [spec](../specifications/toki-diff-driven-similar-function-detection.md). An
ADR holds a choice between ways to meet it: its Context cites the requirements it serves by ID,
and does not restate them.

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

A new ADR may supersede only some of an old ADR's numbered decisions. The rest stay in force
in the old file until another ADR takes them. The old ADR's Status line then reads
"Superseded in part by ADR-NNNN (decisions 1 and 2), ADR-MMMM (decision 5); decisions 3
and 4 in force", each ADR linked. It keeps `status: current` in its front-matter and its row
under "In force", with the same words in the index's Status column. The ADR that takes its
last decision makes the Status line "Superseded by" every ADR that took a part, sets
`status: superseded`, and moves the row to "Superseded and withdrawn".

One exception: the rename from yotadiff to toki replaced the name in ADRs 0001 to 0015 in
place ([ADR-0018](./0018-rename-yotadiff-to-toki.md), decision 6). The ADRs whose decisions
name a renamed path (0012, 0014, 0015) carry a dated amendment saying so; with ADR-0018's
**Amends** line it counts as one amendment.

A link to a file that is renamed later is pointed at the new name, in any ADR, with its text
and the prose unchanged. That is not an amendment of the ADR it touches (ADR-0018's amendment
of 2026-12-05).

### What every ADR keeps to

Three rules, added on 2026-12-20 when the ADRs then in force were restated as
[ADR-0033](./0033-chains-of-filters-with-ports-and-two-composition-roots.md) and the ADRs
after it:

1. **No tuned value and no instruction wording.** An ADR names a setting (the cut, a run
   length, how many builds are kept), not its value, and names the reference doc that owns the value: for a config setting, the
   [configuration reference](../reference/configuration.md), which links the experiment
   that chose it. Wording the calling agent reads is owned by the four texts toki ships
   ([ADR-0045](./0045-setup-may-write-a-second-skill-for-the-rest-of-toki.md),
   decision 1): `src/toki/instructions.md` (the section `toki setup` writes),
   `src/toki/deciding.md` (the decision rules `toki check` prints after its findings), and
   `src/toki/skill.md` and `src/toki/toki_skill.md` (the skills `toki setup` may write); an ADR states only the rules
   that wording must keep. A new value or a reworded
   instruction then needs no new ADR.
2. **A change to another ADR's decision is named as one.** An ADR that replaces, narrows or
   drops a decision of another ADR says so on its **Supersedes** or **Amends** line, naming
   the decision. **Builds on** is only for what it relies on unchanged. A change is never
   left in a "Builds on" line, or to "read the old ADR through this one".
3. **A superseding ADR carries a decision map.** A table in its own section, "Decision
   map", lists every numbered decision of each ADR it supersedes, in whole or in part, and
   where each went: a decision here (`ADR-0001 d2 → d2`), another ADR, a doc that owns it
   now, `lapsed` (with why), or `done, not restated` (a one-off step that is history).
   Invariants and amendments that hold a rule of their own are mapped the same way. No old
   decision is left out, so a citation of one can always be followed.

## Index

### In force

| ADR | Title | Status |
|-----|-------|--------|
| [0033](./0033-chains-of-filters-with-ports-and-two-composition-roots.md) | The diff check and the sweep are chains of filters, with external services behind ports and two composition roots | Accepted |
| [0034](./0034-code-goes-only-where-the-person-running-it-names.md) | Code goes only where the person running toki or an experiment has named, toki says where, and toki's tree holds no private data | Superseded in part by [0046](./0046-a-hosted-embedder-is-any-service-at-an-address-with-no-service-of-its-own.md) (decision 3); decisions 1, 2 and 4 to 9 in force |
| [0035](./0035-findings-are-facts-and-the-caller-decides-each-one.md) | Findings are facts, toki computes no families, and the calling agent decides each finding with the user's yes | Superseded in part by [0042](./0042-the-decision-rules-come-from-the-tool-and-the-section-says-when-to-check.md) (decision 6) and [0044](./0044-the-driving-model-decides-and-acts-on-findings-without-asking.md) (decisions 4, 5, 8 and 9, and the invariants on the user's yes); decisions 1 to 3, 7, 10 and 11 in force |
| [0036](./0036-copies-are-proven-by-normalised-hash-and-search-has-no-statement-windows.md) | Copies are proven by an equal normalised hash of a statement run, and search compares units only, with no statement windows | Accepted |
| [0037](./0037-a-report-only-sweep-lists-copy-groups-for-a-reader-to-decide.md) | A report-only `toki sweep` lists a commit's copy and near-copy groups as leads, and its reader decides each one | Superseded in part by [0044](./0044-the-driving-model-decides-and-acts-on-findings-without-asking.md) (decision 4, and the invariant on acting without the user); its other decisions in force |
| [0038](./0038-a-module-map-from-the-repositorys-declarations-gives-stage-8-facts.md) | A module map read from the repository's own declarations gives stage 8 facts, never a gate | Accepted |
| [0039](./0039-the-command-line-and-the-files-it-reads-and-writes-in-a-repository.md) | toki's command line has everyday and low-level commands and one home outside the repository, and reads and writes only the repository files it lists | Superseded in part by [0042](./0042-the-decision-rules-come-from-the-tool-and-the-section-says-when-to-check.md) (decisions 8 and 9, and the invariant on the files toki writes in a repository) and [0043](./0043-a-home-may-be-inside-the-repository-checked-and-git-ignores-it.md) (decision 2, and the invariant on where the home may be); decisions 1, 3 to 7, 10 and 11 in force; amended 2026-12-20 |
| [0040](./0040-index-builds-the-vector-cache-and-the-embedder-identity.md) | Index builds are found or made on demand under a per-repository lock, keyed by commit, config, embedder identity and format, and the embedder's identity names everything that changes a vector | Superseded in part by [0046](./0046-a-hosted-embedder-is-any-service-at-an-address-with-no-service-of-its-own.md) (decisions 1 and 2); decisions 3 to 12 in force |
| [0041](./0041-precision-audits-by-a-person-or-an-agent-panel.md) | Precision is audited by a person, an agent panel or both, and an audit never lets an agent act without the user | Superseded in part by [0044](./0044-the-driving-model-decides-and-acts-on-findings-without-asking.md) (decision 5, and the invariant on acting without the user); decisions 1 to 4 and 6 in force |
| [0042](./0042-the-decision-rules-come-from-the-tool-and-the-section-says-when-to-check.md) | The decision rules come from toki after a check's findings, the section a repository holds says only when to check, and `toki setup` may write a skill that holds no rule | Superseded in part by [0044](./0044-the-driving-model-decides-and-acts-on-findings-without-asking.md) (decisions 2, 4 and 5, and in decision 1 the rules the wording must keep) and [0045](./0045-setup-may-write-a-second-skill-for-the-rest-of-toki.md) (the rest of decision 1, decisions 6 and 7, and the invariants on the files in a repository and on the skill); decisions 3 and 8 in force |
| [0043](./0043-a-home-may-be-inside-the-repository-checked-and-git-ignores-it.md) | toki's home may be inside the repository it checks, and each repository's folder under it tells git to ignore it | Accepted (2026-12-22) |
| [0044](./0044-the-driving-model-decides-and-acts-on-findings-without-asking.md) | The driving model decides each finding and acts on it without asking, and its report lists only what it changed or would change | Accepted (2026-12-26) |
| [0045](./0045-setup-may-write-a-second-skill-for-the-rest-of-toki.md) | `toki setup` may write a second skill, `toki`, for the commands other than the check, and neither skill holds a decision rule | Accepted (2026-12-27) |
| [0046](./0046-a-hosted-embedder-is-any-service-at-an-address-with-no-service-of-its-own.md) | A hosted embedder is the service at the address a config gives, and toki knows no service by name | Accepted (2026-12-27) |
| [0047](./0047-an-install-carries-only-what-its-machine-needs-chosen-by-an-install-script.md) | An install carries only what its machine needs: the local model's packages are optional extras, and an install script asks where the model runs, looks for an NVIDIA card, and keeps the earlier answers on an upgrade | Accepted (2026-12-27) |
| [0048](./0048-a-machine-with-no-gpu-runs-a-smaller-model-under-a-config-of-its-own.md) | A machine with no GPU runs a smaller embedding model: a shipped config `v6-cpu` (gte-modernbert-base, cut 0.75), the default where toki is installed with torch's CPU-only build, and what `toki setup` writes there | Accepted (2026-12-28) |

### Superseded and withdrawn

| ADR | Title | Status |
|-----|-------|--------|
| [0001](./0001-pipes-and-filters-with-hexagonal-edges.md) | Pipes and filters for the diff check, with external services behind ports | Superseded by [0033](./0033-chains-of-filters-with-ports-and-two-composition-roots.md) |
| [0002](./0002-experiments-as-a-second-composition-root.md) | The experiment harness is a second composition root, outside the package | Superseded by [0033](./0033-chains-of-filters-with-ports-and-two-composition-roots.md) (decisions 1 and 2) and [0034](./0034-code-goes-only-where-the-person-running-it-names.md) (decision 3) |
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
| [0014](./0014-experiments-send-cleared-target-code-to-an-llm.md) | Experiment scripts may send code from a cleared repository to an LLM; toki holds no private data | Superseded by [0034](./0034-code-goes-only-where-the-person-running-it-names.md) |
| [0015](./0015-report-only-sweep-for-copies-and-near-copies.md) | A report-only `toki sweep` lists copies and near-copies across a repository, ahead of phase 4 | Superseded by [0027](./0027-findings-are-facts-and-the-caller-decides.md) |
| [0016](./0016-no-statement-windows.md) | Statement windows are removed; search compares units only | Superseded by [0036](./0036-copies-are-proven-by-normalised-hash-and-search-has-no-statement-windows.md) |
| [0017](./0017-prove-copies-by-normalised-hash.md) | An equal normalised hash of a statement run proves a copy, pairs it whatever its cosine, and is told to the judge | Superseded by [0036](./0036-copies-are-proven-by-normalised-hash-and-search-has-no-statement-windows.md) |
| [0018](./0018-rename-yotadiff-to-toki.md) | The project is renamed from yotadiff to toki, with no fallback for the old names | Superseded by [0039](./0039-the-command-line-and-the-files-it-reads-and-writes-in-a-repository.md) |
| [0019](./0019-toki-review-is-a-command-in-the-package.md) | `toki review` is a command in the package, with its I/O in an adapter module | Superseded by [0021](./0021-command-line-for-everyday-use.md) |
| [0020](./0020-judge-clearance-names-no-harness.md) | The judges are cleared for any repository a Claude coding agent works on, whatever runs toki | Superseded by [0027](./0027-findings-are-facts-and-the-caller-decides.md) |
| [0021](./0021-command-line-for-everyday-use.md) | toki's command line has everyday and low-level commands, one home per repository, and readable output | Superseded by [0033](./0033-chains-of-filters-with-ports-and-two-composition-roots.md) (decisions 3 and 6), [0034](./0034-code-goes-only-where-the-person-running-it-names.md) (decision 10) and [0039](./0039-the-command-line-and-the-files-it-reads-and-writes-in-a-repository.md) (decisions 1, 2, 4, 5 and 7 to 9) |
| [0022](./0022-index-builds-on-demand-under-a-lock.md) | Index builds are made on demand under a per-repository lock, keyed by commit, config, embedder and format | Superseded by [0040](./0040-index-builds-the-vector-cache-and-the-embedder-identity.md) |
| [0023](./0023-setup-saves-the-main-branch.md) | `toki setup --main` saves the main branch in the repository's config, outside `Config` | Superseded by [0039](./0039-the-command-line-and-the-files-it-reads-and-writes-in-a-repository.md) |
| [0024](./0024-intentional-pair-without-ranges-passes-f1-on-its-units.md) | The judge filters, the invoking LLM decides, and an `intentional` pair without ranges is checked on its whole units | Superseded by [0027](./0027-findings-are-facts-and-the-caller-decides.md) |
| [0025](./0025-families-are-facts-for-the-caller.md) | toki tells the calling agent the families of copies it finds, and the agent decides on an abstraction | Superseded by [0026](./0026-the-caller-finds-families-in-the-findings.md) |
| [0026](./0026-the-caller-finds-families-in-the-findings.md) | The calling agent finds families of copies in toki's findings, and toki computes none | Superseded by [0035](./0035-findings-are-facts-and-the-caller-decides-each-one.md) |
| [0027](./0027-findings-are-facts-and-the-caller-decides.md) | Findings are facts: the judge is removed, and the caller decides every finding | Superseded by [0034](./0034-code-goes-only-where-the-person-running-it-names.md) (decisions 13, 20 and 21), [0035](./0035-findings-are-facts-and-the-caller-decides-each-one.md) (decisions 1 to 7, and the amendment of 2026-12-18), [0037](./0037-a-report-only-sweep-lists-copy-groups-for-a-reader-to-decide.md) (decisions 8 to 12) and [0038](./0038-a-module-map-from-the-repositorys-declarations-gives-stage-8-facts.md) (decisions 14 to 19) |
| [0028](./0028-the-caller-may-propose-a-shared-part-of-a-pair.md) | The caller may propose extracting a part that both sides of a pair share | Superseded by [0035](./0035-findings-are-facts-and-the-caller-decides-each-one.md) |
| [0029](./0029-an-agent-panel-may-audit-precision.md) | An agent panel on Opus 5.5 or above may audit precision in place of a person | Superseded by [0034](./0034-code-goes-only-where-the-person-running-it-names.md) (decision 2) and [0041](./0041-precision-audits-by-a-person-or-an-agent-panel.md) (decisions 1, 3 and 4) |
| [0030](./0030-hosted-embedders-for-any-target.md) | Any OpenAI-compatible embedding API is an embedder backend, through one adapter, for any target whose config names it | Superseded by [0031](./0031-hosted-embedders-need-the-users-approval.md) |
| [0031](./0031-hosted-embedders-need-the-users-approval.md) | A hosted embedder sends code only to a service the user approved for the repository, under a token limit toki knows or the config sets | Superseded by [0032](./0032-hosted-embedders-are-reported-not-approved.md) |
| [0032](./0032-hosted-embedders-are-reported-not-approved.md) | A hosted embedder sends code to the service its config names, which toki reports on every run, under a token limit toki knows or the config sets | Superseded by [0034](./0034-code-goes-only-where-the-person-running-it-names.md) (decisions 1, 2 and 5) and [0040](./0040-index-builds-the-vector-cache-and-the-embedder-identity.md) (decisions 3 and 4) |

## Template

File: `docs/decisions/NNNN-<kebab-slug>.md`, numbered one above the highest here. Add a row
under "In force" above. Start from the decision template of the `write-doc` skill
(`templates/decision.md` in the skill). It says how to supersede or amend an ADR later.
When an ADR is superseded or withdrawn, move its row to the second table with its new
status, e.g. `Superseded by [NNNN](./NNNN-<slug>.md)`.

Older ADRs may have one `**Supersedes / amends:**` line. It means the same as the template's
separate **Supersedes** and **Amends** lines.
