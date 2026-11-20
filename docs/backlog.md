---
kind: reference
status: current
updated: 2026-11-21
owns: [open-work-register]
---

# Backlog

**The** register of open engineering work: everything outstanding that is not already an ADR
or an in-flight branch.

**Format.** One `##` entry per item, each carrying **Added** and a **Trigger to act**: the
observable condition that should make someone pick it up. An item with no trigger is a wish,
not a backlog entry. Items with substantial written analysis keep a detail document in
`backlog/` and link to it from here. An entry may carry **Priority: High**; those sit at the
top.

**Done means gone.** Delete the entry when the work lands, and write a
[record](./records/README.md) if it was worth explaining.

---

## Check "no I/O outside adapters/" mechanically

- **Added:** 2026-11-21
- **Trigger to act:** the first stage or `model/` code lands in `src/yotadiff/`, or a review
  finds I/O outside `adapters/`.

The import-linter contracts in `pyproject.toml` check the module rules of the Boundaries line
(CLAUDE.md, Architecture) and ADR-0001, but not "no network, model, database or file I/O
outside `adapters/`" (N5). Today only review catches it. Options: a `forbidden` contract
that bars `yotadiff.model`, `yotadiff.stages` and `yotadiff.ports` from I/O modules
(`socket`, `urllib`, `http`, `sqlite3`, `subprocess`, `requests`, …) with
`include_external_packages = true`, or a ruff banned-API rule (`flake8-tidy-imports`) scoped
to those folders. Neither catches `open()` or `pathlib`, so review still covers those.
