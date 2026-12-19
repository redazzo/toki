---
kind: decision
date: 2026-11-21
status: superseded
---

# ADR-0001: Pipes and filters for the diff check, with external services behind ports

- **Status:** Superseded by [ADR-0033](./0033-chains-of-filters-with-ports-and-two-composition-roots.md) (2026-12-20). Accepted, amended by ADR-0002 and ADR-0021
- **Date:** 2026-11-21

## Context

The [spec](../specifications/toki-diff-driven-similar-function-detection.md) defines the diff check as
eight stages in a fixed order: map diff to units, filter and prepare, embed, nearest-neighbour
search, suppression and cache check, optional alignment rerank, LLM judge, merge and emit. Each
stage takes a set of units or pairs and hands a smaller or richer set to the next.

Several of the parts that do the work are not settled and will be chosen by experiment or by
approval, not up front:

- the embedding model (E4) and the code representation fed to it (E1);
- whether alignment runs at all (E2) and with which settings (E3);
- the vector index (FAISS, or sqlite-vec for small repos);
- the LLM used as judge, and which embedding and LLM services are cleared to see source code
  (N5);
- the languages parsed, which decides the tree-sitter grammars.

The spec also requires that the check fails open (N6), stays within the review stage's time
budget (N2), and is reproducible under a versioned configuration (N4). Phase 0 builds a rough
prototype of every stage and benchmarks it offline, so stages must be testable alone with
fake services.

## Decision

In the context of the toki diff check, facing a fixed stage order but swappable models,
indexes and services, we decided for **pipes and filters with hexagonal edges** (and against a
modular monolith or plain pipes and filters) to achieve stages that can be tested and swapped
on their own and a single place where source code can leave the environment, accepting more
interfaces and mapping code than a direct design needs.

1. **Each spec stage is one filter** in `src/toki/stages/`. A filter knows only its input
   and output types, which live in `src/toki/model/`. Filters never import each other and
   share no state.
2. **Every external service sits behind a port.** `src/toki/ports/` defines Protocols
   (`Parser`, `Embedder`, `VectorIndex`, `Judge`, `Repo`, `Store`); `src/toki/adapters/`
   implements them. Stages depend on ports, never on adapters. All network, model, database
   and file I/O happens in adapters, so source code leaves the environment only through an
   adapter that has been cleared for it (N5).
3. **One composition root.** `src/toki/pipeline.py` wires adapters to ports, chains the
   stages, enforces the time budget, and catches stage errors so the review stage proceeds
   (N6). `src/toki/cli.py` builds the versioned `Config` (N4) and calls it. Only these two
   import adapters.
4. **The rules are checked.** import-linter contracts in `scripts/check` enforce points 1–3.

### Alternatives considered

- **Modular monolith (feature modules: indexing, diff check, judge, suppression, sweep).**
  Groups by subsystem, but the diff check is one linear flow across all of them; the module
  seams would cut through the pipeline rather than follow it.
- **Plain pipes and filters, services called from stages.** Less code now, but the stages
  experiments change most (embed, search, judge) would each bind to a concrete model or
  index, and N5 would have to be audited in every stage rather than in the adapters.

## Consequences

- **Positive:** a stage can be unit-tested with fake ports and no models or network.
  Experiments E1–E4 swap an adapter or a config value, not stage code. Turning alignment off
  is leaving one filter out of the chain. N5 is reviewed in one folder.
- **Negative / accepted trade-offs:** each new service needs a Protocol and an adapter.
  Types in `model/` are a shared format, so changing one touches every stage that reads it.
- **Invariants this protects:** stages import only `model/` and `ports/`; `model/` imports
  nothing else in the package; adapters never import stages; only `pipeline.py` and `cli.py`
  import adapters; no I/O outside adapters.

## References

- [CLAUDE.md](../../CLAUDE.md), Architecture — the lines this ADR backs.
- [Spec](../specifications/toki-diff-driven-similar-function-detection.md) — stages 1–8, N2, N4, N5,
  N6, experiments E1–E4.
