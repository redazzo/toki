---
kind: decision
date: 2026-11-21
status: superseded
---

# ADR-0002: The experiment harness is a second composition root, outside the package

- **Status:** Superseded by [ADR-0033](./0033-chains-of-filters-with-ports-and-two-composition-roots.md) (decisions 1 and 2, and both
  amendments) and [ADR-0034](./0034-code-goes-only-where-the-person-running-it-names.md) (decision 3; 2026-12-20). Accepted, amended 2026-11-26 and 2026-12-05
- **Date:** 2026-11-21
- **Amends:** [ADR-0001](./0001-pipes-and-filters-with-hexagonal-edges.md): decision 3 ("One
  composition root") and the invariants "only `pipeline.py` and `cli.py` import adapters" and
  "no I/O outside adapters" now hold for the `toki` package. `experiments/` sits outside
  the package and may break them.

## Context

Phase 0 benchmarks the pipeline offline (the spec's experiments E1–E4). The harness in
`experiments/` fetches the pinned target and the POJ-104 archive, builds datasets of test
diffs, commits each patch with git plumbing, runs `pipeline.build_index` and `pipeline.check`,
and writes run outputs. To do that it imports `toki.pipeline`, the adapters' factories,
`toki.adapters.files` and stage functions such as `prepare` and `embed_raw`, and it runs
`subprocess`, `urllib` and `tarfile` itself.

ADR-0001 allows exactly one composition root (`pipeline.py`, with `cli.py`) and puts all I/O
in adapters. The harness breaks both rules as written. The import-linter contracts do not
catch it, because their `root_package` is `toki`. The PR #5 review raised this.

The harness is composition code: it wires the same adapters the CLI does and adds
measurement around them. Its I/O never runs inside a diff check. It runs only when someone
starts an experiment on their own machine, against a public target or a public dataset.

## Decision

In the context of the phase 0 experiment harness, facing a rule that allows one composition
root, we decided for **naming `experiments/` as a second composition root outside the
package** (and against moving its I/O behind ports, or putting it in the package) to achieve
a harness that reuses the real pipeline without new ports for one-off work, accepting that
the N5 audit now covers two places.

1. **`experiments/` may import anything in `toki`**, including `pipeline`, `adapters/`
   and `stages/`, and may do its own git, network and file I/O.
2. **Nothing in `toki` imports `experiments`.** An import-linter `forbidden` contract
   checks this, so the package's own boundaries stay as ADR-0001 states them.
3. **N5 still holds.** The harness sends source code out only through the package's
   adapters (the embedder and the judge). Its own network I/O only downloads the pinned
   target and datasets.

### Alternatives considered

- **Ports and adapters for the harness's own I/O (target fetch, archive download, patch
  commit).** It is one-off experiment code ("one-off operations are scripts"). The ports would
  have one caller each and add interfaces the pipeline never uses.
- **Move the harness into the package.** The `toki` package would then ship benchmark
  code and dataset fetchers, and its boundary contracts would need exceptions inside the
  package.

## Consequences

- **Positive:** experiments run the same `build_index` and `check` code that ships, wired
  the same way. The package's import-linter contracts stay unchanged.
- **Negative / accepted trade-offs:** an N5 review must read `experiments/` as well as
  `adapters/`. The harness's I/O is not covered by import-linter, so review has to check it.
- **Invariants this protects:** `toki` never imports `experiments`. Source code leaves
  the environment only through the package's adapters, even in an experiment.

## References

- [ADR-0001](./0001-pipes-and-filters-with-hexagonal-edges.md): the decision this amends.
- [CLAUDE.md](../../CLAUDE.md), Architecture, Boundaries: the line this ADR backs.
- [experiments/README.md](../../experiments/README.md): the harness.
- `pyproject.toml`, `[tool.importlinter]`: the contract for decision 2.

## Amendment, 2026-11-26

[ADR-0011](./0011-review-script-outside-the-package.md): `scripts/review.py` may also do its own
I/O outside the package. It builds no adapter.

## Amendment, 2026-12-05

[ADR-0019](./0019-toki-review-is-a-command-in-the-package.md) supersedes ADR-0011: the review
becomes a command in the package, with its I/O in an adapter module. Once `scripts/review.py`
is removed, `experiments/` is again the only code outside the package that does its own I/O.
