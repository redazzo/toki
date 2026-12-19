---
kind: decision
date: 2026-12-20
status: current
---

# ADR-0033: The diff check and the sweep are chains of filters, with external services behind ports and two composition roots

- **Status:** Accepted (2026-12-20), on the user's approval of the rationalisation plan
  that day. Written under autopilot; the user reads the text in the effort's report, and
  the merge answer is the acceptance.
- **Date:** 2026-12-20
- **Supersedes:** [ADR-0001](./0001-pipes-and-filters-with-hexagonal-edges.md), whole, with
  the amendments of it in ADR-0002 and ADR-0021.
  [ADR-0002](./0002-experiments-as-a-second-composition-root.md), decisions 1 and 2 and its
  two amendments; its decision 3 (where code may leave the machine) went to
  [ADR-0034](./0034-code-goes-only-where-the-person-running-it-names.md).
  [ADR-0021](./0021-command-line-for-everyday-use.md), decisions 3 and 6; its other
  decisions went to ADR-0034 (decision 10) and
  [ADR-0039](./0039-the-command-line-and-the-files-it-reads-and-writes-in-a-repository.md)
  (the rest). The decision map below says where each went.
- **Builds on:** [ADR-0035](./0035-findings-are-facts-and-the-caller-decides-each-one.md),
  decision 1 (the judge and its port are gone) and
  [ADR-0037](./0037-a-report-only-sweep-lists-copy-groups-for-a-reader-to-decide.md),
  decision 1 (the sweep's chain).

## Context

The architecture was decided on 2026-11-21 (ADR-0001), when the diff check was the spec's
eight stages and the only code. Since then three ADRs changed it without restating it: the
experiment harness became a second composition root (ADR-0002), the command line gained a
layer, `commands.py`, between `cli.py` and `pipeline.py` (ADR-0021, decision 3), and the
judge was removed with its port (ADR-0027, only under "Builds on"). A reader of ADR-0001
today meets three decisions that are no longer true:

- decision 1, "each spec stage is one filter": stage 7 is gone, and the sweep runs filters
  that are no spec stage (`group`, `deliberate`, `emit_groups`);
- decision 2 lists a `Judge` port that no longer exists;
- decision 3, "one composition root", and "only these two import adapters": `experiments/`
  is a second root and `commands.py` a third importer.

Decision 2's rule, every external service behind a port, also has exceptions nothing states.
Six adapter modules implement no port: `tree_sitter_common.py`, `toml_tables.py`,
`files.py`, `home.py`, `module_map.py` and `sweep_file.py`, and `home.py` makes git calls
beside the `Repo` port. ADR-0021 allowed `home.py` and `files.py` case by case. No rule says
when an adapter needs a port.

The rationalisation of 2026-12-20 replaces the fourteen ADRs then in force with one ADR per
subject. This one is the architecture: what the code is made of and which part may import
which. Where code may leave the machine is ADR-0034's subject, not this one's.

## Decision

In the context of toki's package and its experiment harness, facing an architecture spread
over three ADRs that each changed the last, we decided for **one statement of the design as
it is: two chains of filters, every service a stage needs behind a port, a rule for the
adapter modules that implement none, layered imports, and two composition roots** (and
against amending ADR-0001 a third time, or listing each portless adapter as an exception) to
achieve one file that is true of the code, accepting that its citations elsewhere must be
re-pointed.

1. **The diff check and the sweep are chains of filters.** A filter is one function in
   `src/toki/stages/`, one module each. It knows only its input and output types, which live
   in `src/toki/model/`. Filters never import each other and share no state; one gets
   another's output only as a `model/` value that `pipeline.py` passes along. The diff
   check's chain is the spec's stages that run: map units, prepare, embed, search,
   suppress, align (optional), merge and emit (stage 7, the judge, is removed: ADR-0035,
   decision 1). The sweep's chain reads a commit's build and runs `group`, `deliberate`,
   `suppress` per group, and `emit_groups`. A new filter is a new module in `stages/` under
   the same rules, whether or not the spec numbers it.
2. **Every external service a stage needs sits behind a port.** `src/toki/ports/` defines
   one `Protocol` per service: `Parser`, `Embedder`, `VectorIndex`, `Repo` and `Store`.
   `src/toki/adapters/` implements them. Stages depend on ports, never on adapters, so a
   stage runs in a test on the fakes in `tests/fakes/`. A new service that a stage calls
   gets a port and an adapter, never a direct call.
3. **An adapter module needs no port when no stage calls it.** Two kinds of module may live
   in `adapters/` without implementing a port: a helper several adapters share
   (`tree_sitter_common.py`, `toml_tables.py`), and the I/O of one of the composition
   layers above the stages, which hands the stages only `model/` values
   (`files.py` and `home.py` for `cli.py` and `commands.py`; `module_map.py` and
   `sweep_file.py`, read through the `Repo` port by `pipeline.py`). They sit in `adapters/`
   because all I/O does (decision 4). The test for a new one: if a stage would call it, it
   is a service, and it gets a port.
4. **Layered imports, and no I/O outside `adapters/`.** Inside the package the layers are
   `cli > commands > pipeline > adapters | stages > ports > model`: a layer imports only
   those below it, and `adapters/` and `stages/` never import each other. `model/` imports
   nothing else in the package. So only `pipeline.py`, `cli.py` and `commands.py` import
   adapters. All network, model, database and file I/O in the package happens in
   `adapters/`; `numpy` and `hashlib` are computation and allowed anywhere.
5. **Two composition roots.** A composition root builds adapters and hands them to the
   chains as ports. Inside the package it is `pipeline.py`: its `make_*` factories build
   the adapters, it chains the filters, enforces the review stage's time budget (N2) and
   fails open (N6). `cli.py` parses the command line, builds the one versioned `Config`
   (N4) and prints; `commands.py` holds the order of steps of the everyday commands, calls
   `pipeline` functions and reads their result objects. `commands.py` builds no
   implementation of a port, never calls `cli.main` and never reads printed output back.
   Outside the package, `experiments/` is the second root: it may import anything in
   `toki`, adapters and stages included, and do its own git, network and file I/O, which
   the package's rules do not cover. Nothing in `toki` imports `experiments`.
6. **Progress is a callback.** Long steps (a build, loading a model, parsing, embedding)
   report progress through a plain callable that `cli.py` passes through `commands.py` into
   the `pipeline` functions. The pipeline calls it from its own loops and from wrappers
   around the ports it hands the stages; stages never see it. `cli.py` decides whether and
   how to print it.
7. **The rules are checked.** The import-linter contracts in `pyproject.toml`, run by the
   `boundaries` check in `scripts/check`, enforce decision 4's layers (exhaustive, so a new
   top-level module fails until it is placed), decision 1's independent stages, the bar on
   I/O and ML modules in `model/`, `ports/` and `stages/`, and decision 5's rule that the
   package never imports `experiments`. What a contract cannot see is checked by review:
   `open()`, `pathlib` and `os` in those layers, that `commands.py` builds no port, and the
   I/O of `experiments/`.

### Alternatives considered

- **Amend ADR-0001 a third time.** Its decisions 1 to 3 would each need a correction, and
  the reader would still read three files to learn the design.
- **List each portless adapter module as an exception.** The list goes stale with the next
  helper module, as ADR-0001's port list did; a rule (decision 3) holds for modules not yet
  written.
- **Give `home.py`'s git calls and the module map's reads a port each.** No stage calls
  them, so a port would have one caller, a composition layer, and no fake a stage test uses.
- **A modular monolith, or plain pipes and filters with services called from stages.**
  Rejected in ADR-0001 for reasons that still hold: the diff check is one linear flow, and a
  stage bound to a concrete model or index could not be tested or swapped alone.

## Consequences

- **Positive:** one file states the design the code has. A stage is tested on fake ports
  with no model or network; experiments swap an adapter or a config value, not stage code;
  turning alignment off leaves one filter out. A new adapter module has a test for whether
  it needs a port.
- **Negative / accepted trade-offs:** each new service a stage needs is a `Protocol` and an
  adapter. Types in `model/` are a shared format, so changing one touches every filter that
  reads it. `commands.py` is one more layer between `cli.py` and `pipeline.py`. The I/O of
  `experiments/` and some of the package's rules are checked by review, not by a contract.
- **Invariants this protects:** a filter imports only `model/` and `ports/`, never another
  filter; `model/` imports nothing else in the package; `adapters/` never import `stages/`;
  only `pipeline.py`, `cli.py` and `commands.py` import `adapters/`; only `pipeline.py`,
  `cli.py` and `experiments/` build implementations of ports; no network, model, database
  or file I/O in the package outside `adapters/`; a service a stage calls is behind a port;
  stages never see the progress callback; nothing in `toki` imports `experiments`.

## Decision map

Every decision of the ADRs this supersedes, and where it is now.

| Old decision | Now |
|---|---|
| ADR-0001 d1 (each spec stage is one filter) | d1, with the sweep's chain and stage 7 removed |
| ADR-0001 d2 (every external service behind a port; ports, adapters, I/O in adapters) | d2 (no `Judge` port), d3 (adapters with no port) and d4 (I/O in adapters) |
| ADR-0001 d2, last clause (code leaves only through an adapter cleared for it, N5) | [ADR-0034](./0034-code-goes-only-where-the-person-running-it-names.md) d1 and d3 |
| ADR-0001 d3 (one composition root; only `pipeline.py` and `cli.py` import adapters) | d4 and d5: two roots, and `commands.py` imports adapters too |
| ADR-0001 d4 (import-linter enforces the rules) | d7 |
| ADR-0001 invariants | d4's and d5's rules, and this ADR's invariants |
| ADR-0002 d1 (`experiments/` may import anything and do its own I/O) | d5 |
| ADR-0002 d2 (nothing in `toki` imports `experiments`, checked) | d5 and d7 |
| ADR-0002 d3 (N5 holds; code leaves only through the package's adapters) | ADR-0034 d1 and d6 (mapped there) |
| ADR-0002 Amends line on ADR-0001 d3 | d5 |
| ADR-0002 invariant (`toki` never imports `experiments`) | d5 and d7 |
| ADR-0002 invariant (code leaves only through the package's adapters) | ADR-0034 d1, d3 and d6 (mapped there) |
| ADR-0002 amendment 2026-11-26 (`scripts/review.py` may do its own I/O) | lapsed: the script was removed (ADR-0019) |
| ADR-0002 amendment 2026-12-05 (`experiments/` again the only I/O outside the package) | d5 |
| ADR-0021 d3 (`cli` parses and prints, `commands` orders the steps, `pipeline` does the work; the layers; `commands.py` builds no port) | d4 and d5; the renames from `review.py` and `adapters/review_home.py` are done, not restated |
| ADR-0021 d3 (`home.py` holds the home, repo key, lock, run folders, snapshot commit and git calls) | d3 (why it needs no port); what the home is: [ADR-0039](./0039-the-command-line-and-the-files-it-reads-and-writes-in-a-repository.md) d2 |
| ADR-0021 d6 (progress is a callback) | d6, with "judging" dropped |
| ADR-0021 Amends line on ADR-0001's invariant (`commands.py` imports adapters) | d4 |

ADR-0021's other decisions went to ADR-0034 (decision 10) and ADR-0039 (decisions 1, 2, 4,
5 and 7 to 9), as their maps say.

## References

- [Architecture reference](../reference/architecture.md): the layers, contracts and
  composition roots as built.
- [Pipeline reference](../reference/diff-check-pipeline.md): each stage, port and adapter.
- [CLAUDE.md](../../CLAUDE.md), Architecture: the lines this ADR backs.
- `pyproject.toml`, `[tool.importlinter]`: the contracts of decision 7.
- [experiments/README.md](../../experiments/README.md): the second composition root.
- [Spec](../specifications/toki-diff-driven-similar-function-detection.md): stages 1 to 8,
  N2, N4, N6.
