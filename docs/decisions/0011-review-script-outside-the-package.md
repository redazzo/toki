---
kind: decision
date: 2026-11-26
status: superseded
---

# ADR-0011: The review script runs outside the package, through the CLI

- **Status:** Superseded by [ADR-0019](./0019-toki-review-is-a-command-in-the-package.md)
- **Date:** 2026-11-26
- **Amends:** [ADR-0002](./0002-experiments-as-a-second-composition-root.md): `experiments/` is
  no longer the only code outside the package that may do its own I/O.
- **Builds on:** [ADR-0010](./0010-judge-filters-invoking-llm-decides.md): the report the
  invoking LLM reads.

## Context

A session's review runs before the commit, and `toki check` reads commits. Something has to
snapshot the working tree, index the base, hold a lock and save the run, so it needs git and file
I/O. ADR-0001 puts I/O in adapters, and ADR-0002 exempts only `experiments/`, as one-off code
whose I/O never runs inside a diff check. This command is neither.

## Decision

In the context of checking uncommitted work, facing I/O the pipeline itself never needs, we
decided for **a script, `scripts/review.py`, that calls `toki.cli`** (and against new ports
and adapters, and a third composition root) to achieve first use without changing the package,
accepting I/O that import-linter does not check.

1. **`scripts/review.py` may do its own git, file and lock I/O.**
2. **It imports only `toki.cli` from the package** and builds no adapter, so it is not a
   composition root. Nothing in `toki` imports it.
3. **N5 still holds.** It opens no network connection and calls no model itself.

### Alternatives considered

- **A `toki review` command with ports.** Each port would have one caller, and whether the
  command stays at all is decided after first use.
- **Put it in `experiments/`.** It is not an experiment.

## Consequences

- **Positive:** the package and its contracts stay unchanged.
- **Negative / accepted trade-offs:** review, not import-linter, checks the script. Its small
  JSON writer overlaps `adapters/files.py`.
- **Invariants this protects:** only `pipeline.py`, `cli.py` and `experiments/` build adapters.

## References

- [ADR-0001](./0001-pipes-and-filters-with-hexagonal-edges.md): I/O stays in adapters.
- [CLAUDE.md](../../CLAUDE.md), Architecture, Boundaries: the line this ADR backs.
