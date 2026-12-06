---
kind: record
date: 2026-12-06
status: current
---

# toki made public: a GitHub Pages site and the MIT licence

**Date:** 2026-12-06 · **Status:** on branch `docs/pages-site`, not yet merged.

The user asked for a documentation site for toki, structured like
[junegunn.github.io](https://junegunn.github.io): a short About home page, a sidebar of
pages, and a table of contents on each page, in plain English for a technical audience.
During the work the user made the repository public and chose the MIT licence.

## What was built

- **The site.** Eight pages under `site/`, built with MkDocs Material (`mkdocs.yml`, a
  `docs` dependency group) and published to GitHub Pages by `.github/workflows/pages.yml`.
  `scripts/check` builds it in strict mode. How it is kept true is in
  [docs/README.md](../../README.md#public-site).
- **Public repository.** The install steps that needed read access to a private repository
  are gone from the README, the install guide and the site.
- **Licence.** `LICENSE` (MIT), with `license` and `license-files` in `pyproject.toml`, so
  the wheel carries it. The third-party code quoted in `experiments/datasets/` (hono,
  typeorm, mikro-orm, ionic-framework) keeps its own MIT licences, as
  [experiments/README.md](../../../experiments/README.md#datasets) says.

## Decided along the way

- **MkDocs Material over Hugo.** junegunn.github.io is built with Hugo and the hugo-book
  theme. The user chose MkDocs Material: it installs through uv like the rest of the
  toolchain and gives the same layout. Material reaches end of life on 2027-05-05; moving to
  its successor, Zensical, is in the [backlog](../../backlog.md).
- **An exception to one owner per subject.** The site restates, in short, what the guides
  and reference docs own, and links to them for the detail. CLAUDE.md and
  [docs/README.md](../../README.md#public-site) record the exception.
- **MIT**, chosen by the user, with the copyright held as "Redazzo".
- **No ADR.** Neither the site nor the licence constrains the architecture, so neither met
  the [ADR register](../../decisions/README.md)'s bar.

With the repository public, ADR-0014's rule matters more: no data built from a non-public
repository is written inside this working tree.
