# Documentation

Everything is one of four kinds, and the kind decides how it is maintained. Every document in
`docs/` is reachable from this page, and listed on it once.

| Kind | Directory | What it is | Update rule |
|---|---|---|---|
| **Reference** | [`reference/`](#reference) | How the system works **now** | Corrected in place; must be true at HEAD |
| **Guides** | [`guides/`](#guides) | How to do a thing | Corrected in place |
| **Decisions** | [`decisions/`](./decisions/README.md) | Why the system is built this way | Never edited — superseded by a later ADR, or given a dated amendment |
| **Records** | [`records/`](./records/README.md) | What was done, and when | Written once, never revised |

Plus [`principles.md`](./principles.md) for the design principles that guide them all,
[`backlog.md`](./backlog.md) for open work, and
[`definition-of-done.md`](./definition-of-done.md) for when toki counts as done.

## When two documents disagree

**Code > decisions > reference > records.**

The code is the only thing that cannot be out of date. An ADR beats a reference doc because
it records a decision that was actually taken. A reference doc beats a record because a
record is a snapshot of a day that has passed. Where a record contradicts today's system, the
record is not wrong, it is history.

**Requirements sit outside that order.** The order says what the system does today. A
requirement says what must stay true, however the system is built. They are the N and F
requirements in the
[spec](./specifications/toki-diff-driven-similar-function-detection.md). When the code
breaks a requirement, the code is wrong. Only the user adds, changes or drops one.

Every subject has **one** document that owns it (the table below). Anything else that
mentions the subject links here rather than restating it. Two documents explaining the same
thing is a bug in the docs.

An overview (the root `README.md`, an index, a landing page) owns what exists and how the
parts fit, never how a part works. It sums each part up in a line or two and links to the
document that owns it. When an overview section grows into a manual, move the detail to its
owner.

---

## Principles

[**principles.md**](./principles.md) — the broad approaches that guide how toki is designed
and built, by category, with what each means and why it is a good one. The spec's
requirements and the ADRs are how they play out in one place.

## Reference

How the system works today. If one of these disagrees with the code, the doc is wrong. The
requirements in the spec are the exception (see above).

| Document | Owns |
|---|---|
| [reference/architecture.md](./reference/architecture.md) | The system as a whole: layers and module layout, the layer rules and the I/O boundary check, the two composition roots, where source code can leave the machine, persisted state (the data directory, caches and their lifetimes) |
| [reference/diff-check-pipeline.md](./reference/diff-check-pipeline.md) | The diff-check pipeline: data model (`model/`), ports, stage chain, the composition root (`pipeline.py`: index build, check, time budget, fail-open; the sweep's chain), the everyday commands (`commands.py`) and the CLI with its output, messages and exit codes, adapters (the sweep file among them), findings JSON schema and the sweep report |
| [reference/configuration.md](./reference/configuration.md) | `Config`: every field, its default and the stage that reads it; config versions; the TOML file format; what the shipped configs in `src/toki/configs/` (`v0` to `v6`, and `v6-cpu`) hold |
| [../experiments/README.md](../experiments/README.md) | The experiment harness: the pinned targets and their fetcher, the dataset formats (seed list, test-diff datasets, the partial-clone set, the fragment sets, the blind re-implementation set and its model backends, `experiments/llm.py`), the runner's scoring (recall, precision, localisation), the POJ-104 MAP@R check, and the append-only experiment log format |
| [../experiments/logs/README.md](../experiments/logs/README.md) | The index of experiment log entries: each entry's date, question, outcome, and the setting or ADR it decided |

## Specifications

The product spec and reviews of it, in `specifications/`. They state what to build; the docs
above say how it is built now.

- [specifications/toki-diff-driven-similar-function-detection.md](./specifications/toki-diff-driven-similar-function-detection.md): the spec (stages 1–8, the N and F requirements, experiments E1–E4)
- [specifications/yotamake_specification_review_architecture_report.md](./specifications/yotamake_specification_review_architecture_report.md): a review of the spec, with architecture recommendations (2026-11-21)

## Guides

Task recipes. Read the one that matches what you are doing.

- [guides/installing-toki.md](./guides/installing-toki.md): install toki as a tool on a
  machine, what the machine needs, set up a first repository, and upgrade or remove it
- [guides/checking-a-diff.md](./guides/checking-a-diff.md): check uncommitted work, or one
  commit against another, with `toki check`, read the findings, record and count the answers,
  and add the check to a repository's coding sessions with `toki setup`
- [guides/changing-the-configuration.md](./guides/changing-the-configuration.md): change a
  setting by cutting a new config version, and move an index onto it
- [guides/upgrading-toki.md](./guides/upgrading-toki.md): move a machine and the
  repositories it checks onto a newer toki: a refused store, new instructions, and what
  changed across the command-line redesign
- [guides/running-a-sweep.md](./guides/running-a-sweep.md): list a whole repository's
  copies and near-copies with `toki sweep`, declare its deliberate copies, and read the
  report
- [guides/running-an-experiment.md](./guides/running-an-experiment.md): run an experiment on
  the pinned target and log it so a setting can cite it
- [guides/adding-an-adapter.md](./guides/adding-an-adapter.md): add an implementation behind
  a port, or a new local embedding model

## Public site

[`site/`](../site/index.md), built with MkDocs by [`mkdocs.yml`](../mkdocs.yml) and
published to GitHub Pages by `.github/workflows/pages.yml`, is a short user-facing summary
of toki; its pages are the `nav` in `mkdocs.yml`, and its look (colours, system fonts, the
home page's cards) is `site/assets/extra.css`. It owns no subject: the guides and
reference docs above do, and its pages link to them. A change that makes a site page
untrue updates that page in the same branch. Preview it with
`uv run --group docs mkdocs serve`; `scripts/check` builds it in strict mode.
The workflow also copies the [white paper](./records/2026/2026-12-05-toki-white-paper/README.md)
and the [experiments report](./records/2026/2026-12-08-experiments-report/README.md), each
one's self-contained HTML, into the built site (`white-paper.html`, `experiments-report.html`),
which "How it works" links to; the preview and `scripts/check` leave them out.
`site/assets/figures/` holds copies of three of the white paper's figures (`fig-1-units.svg`
as `units.svg`, `fig-2-vector-and-fingerprint.svg` as `vector-and-fingerprint.svg`,
`fig-3-similarity-search.svg` as `similarity-search.svg`), which "How it works" shows; a change
to any of them copies it again.

## Decisions

[**decisions/README.md**](./decisions/README.md) — the ADR register: the load-bearing,
hard-to-reverse choices, with the alternatives rejected and the trade-offs accepted.

## Records

[**records/README.md**](./records/README.md) — generated index of dated records. Regenerate it
with `node scripts/docs/generate-records-index.mjs` after adding one.
The [phase 0 decision list](./records/2026/2026-11-21-phase-0-prototype-and-benchmark/decisions.md)
defines the D-numbers (D0–D48) that code, configs and experiment logs cite.
The [whitepaper](./records/2026/2026-11-24-yotadiff-whitepaper.md) sums up the problem, the
design, phase 0's evaluation, related tools and the phase-1 configuration, as they stood on
2026-11-24.
Two later whitepapers cover the
[evaluation and its results](./records/2026/2026-11-25-catching-reimplemented-code-whitepaper.md)
and [how toki works](./records/2026/2026-11-26-how-yotadiff-works-whitepaper.md), at `cd20400`.

## Backlog

[**backlog.md**](./backlog.md) — **the** register of open engineering work. One `##` entry per
item, each with an **Added** date and a **Trigger to act**. Longer analysis goes in
`backlog/<slug>.md`, linked from the entry.

## Definition of done

[**definition-of-done.md**](./definition-of-done.md) — when toki is practically done, as
a checklist in plain English, with the progress so far. Tick an item in the branch that
earns it.

---

## Adding a document

1. **Decide the kind.** How something works → `reference/`. How to do something → `guides/`.
   What must stay true, however it is built → a requirement in the spec, with the user's yes.
   A choice that constrains future work → `decisions/`. Work you did → `records/`. Something
   that needs doing → an entry in `backlog.md`. A broad approach that guides design is not a
   new document: it goes in [`principles.md`](./principles.md), which owns them.
2. **Check nothing already owns the subject.** If a reference doc covers it, extend that doc.
3. **Name it in kebab-case.**
4. **Link it from this page** — except records, whose index is generated.
5. **Run `node scripts/docs/lint-docs.mjs`.** It fails on a broken link or anchor, a stale
   records index, an inventory block that does not match the disk, or a document in `docs/`
   that nothing links to.

Every document carries `kind:` front-matter (`reference`, `guide`, `decision` or `record`),
plus `updated:` for reference and guides and `date:` for decisions and records. The linter
validates them. The `write-doc` skill has templates.

## Changing a document

| Kind | How it changes | Why |
|---|---|---|
| `reference/` | **Corrected in place**, `updated:` bumped | It describes the system now. A stale sentence is a bug. |
| `guides/` | **Corrected in place**, `updated:` bumped | A procedure that no longer works is simply wrong. |
| `decisions/` | **Never edited, only superseded or amended** | An ADR records a choice made on a date. Add one that supersedes it, or append a dated amendment. The one exception, the rename to toki, is [ADR-0018](./decisions/0018-rename-yotadiff-to-toki.md)'s decision 6. |
| `records/` | **Never revised** | A snapshot of a day that has passed. Promote it with a one-line `status:` edit, never a rewrite or a move. |

The one exception for records: a claim about what the system does *today* that has since
become false gets a short dated note, not a rewrite.
