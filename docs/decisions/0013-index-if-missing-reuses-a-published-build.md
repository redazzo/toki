---
kind: decision
date: 2026-11-29
status: superseded
---

# ADR-0013: `toki index --if-missing` reuses the published build of a commit, opt in

- **Status:** Superseded by [ADR-0022](./0022-index-builds-on-demand-under-a-lock.md)
- **Date:** 2026-11-29
- **Amends:** [ADR-0009](./0009-vector-cache-and-build-scoped-index.md): adds a way to index
  that publishes nothing when the commit's build already exists, so decision 10 does not prune
  a running check's build. Decisions 5, 9 and 10 stand for plain `toki index`.
- **Builds on:** [ADR-0011](./0011-review-script-outside-the-package.md): the review script
  reaches the package only through `toki.cli`, so reuse has to be a CLI option.

## Context

Every `toki index` makes a new build with its own id (ADR-0009, decision 5), publishes it,
then prunes. Pruning keeps only the latest build of each commit (decision 10), so the commit's
earlier build goes at once. A check that loaded that earlier build fails open on its next read
of the units (decision 14). ADR-0009 accepted this: "A check fails open when its commit is
indexed again while it runs."

It matters once something indexes a base before each check of it. The PR #18 review's stress
loop, which did that, saw 642 of 2785 checks fail open. `scripts/review.py` indexes the
merge base before every check, even when the base has not moved; only its per-repository lock,
which runs one review at a time, hides the race. Phase 1's report-only rollout runs the check
from the harness, where reviews of one repository may overlap.

The experiment harness already avoids the rebuild: `experiments.runner.ensure_index` returns
the build that `pipeline.find_build` finds for the resolved commit and config version, and
builds only when there is none.

## Decision

In the context of indexing a base just before checking against it, facing checks that fail
open when the base is indexed again under them, we decided for **an opt-in `--if-missing`
option on `toki index` that reuses the published build of the same commit and config
version** (and against keeping each commit's previous build until the next run, and against
reuse by default) to let callers index before every check without failing running checks,
accepting that a reused build may be stale or damaged in ways the store does not record.

1. **`--if-missing` reuses, and publishes and prunes nothing.** It resolves `--rev` to a
   commit and looks up the latest build of that commit under the config's version, as a check
   does (ADR-0009, decision 9). When there is one, the command returns it and reports it as
   reused; no build is written, so no build is pruned.
2. **A build without the windows the config wants is not reused.** When
   `config.windows_enabled` and the build has no statement windows, `--if-missing` builds
   again, since a check would refuse that build. This mirrors the check's own test in
   `load_index`.
3. **Plain `toki index` still rebuilds.** Without the option it makes a new build and
   prunes, as ADR-0009 says. That is the way to refresh a build after an upgrade or a damaged
   index.
4. **Callers that index before each check pass the option.** `scripts/review.py` does, and so
   does the phase 1 harness. The review script keeps its lock.
5. **Two first builds of one commit may both build.** `--if-missing` does not re-check after
   publishing; the second build to publish prunes the first, as with plain `index`. The review
   script's lock keeps its own runs apart.

### Alternatives considered

- **Keep each commit's previous build until the next index run.** It narrows the race to a
  check that outlives two re-indexes but does not close it, doubles the disk per commit,
  replaces decision 10 (so a superseding ADR), and still rebuilds a base that has not moved.
- **Reuse by default, with an option to force a rebuild.** It changes what `toki index`
  has always done, and makes the upgrade path, where a rebuild is needed, the one that has to
  remember a flag.

## Consequences

- **Positive:** indexing before a check costs a store lookup when the base is already indexed;
  a reused base never fails a running check of it; the review script's lock covers less work.
- **Negative / accepted trade-offs:**
  - (a) Pruning across commits still ranks by when a commit was last *built*, and a reuse
    does not count as a build. A check of a base that falls out of the 5 most recently built
    commits while it runs still fails open, and a base that every check reuses grows older
    with each other base built, so it can be the next one pruned: one overlapping first build
    of another base is then enough. Before, the index run just ahead of each check made its
    base the newest. `scripts/review.py`'s lock keeps its runs from overlapping.
  - (b) Two concurrent `--if-missing` runs on an unindexed commit both build, and the second
    prunes the first (decision 5 above). Nothing but the caller's own lock stops this.
  - (c) Builds record no toki or format version, so after an upgrade that changes units
    under an unchanged config version, `--if-missing` reuses the stale build. After an
    upgrade, index without the option.
  - (d) A build whose files are damaged is reused; a check fails open on it until a plain
    `toki index` replaces it.
- **Invariants this protects:** `--if-missing` never writes or removes a build when it finds
  one to reuse; it never returns a build a check would refuse for missing windows.

## References

- [ADR-0009](./0009-vector-cache-and-build-scoped-index.md): build ids, publication, pruning.
- [Pipeline reference](../reference/diff-check-pipeline.md): composition and the CLI contract.
- `experiments/runner.py`, `ensure_index`; `src/toki/pipeline.py`, `find_build` and
  `_load_index`; `scripts/review.py`, `_index_and_check` and `_locked`.
