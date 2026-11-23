---
kind: reference
status: current
updated: 2026-11-24
owns: [architecture, module-layout, layer-rules, io-boundary-check, composition-roots, code-egress, persisted-state]
---

# Architecture

How yotadiff is put together as a system: the parts, which may import which, the two places
that wire adapters, where source code can leave the machine, and what state persists between
runs. How each stage, port and adapter works inside is in the
[diff-check pipeline reference](./diff-check-pipeline.md). Every setting is in the
[configuration reference](./configuration.md), and the experiment harness is in
[experiments/README.md](../../experiments/README.md). This doc does not repeat them.

## The system in one paragraph

yotadiff is a Python library and command line with two jobs. `yotadiff index` parses a
repository at one commit and stores a vector index of its functions and sub-blocks.
`yotadiff check` maps a diff to units, finds near-duplicates in that index, has an LLM judge
classify each pair, and writes findings as JSON for the coding agent. Inside, it is pipes and
filters with hexagonal edges (ADR-0001). Eight stage functions pass immutable `model/` values
along a chain. Every external service reaches a stage as a port (a `Protocol` in `ports/`),
implemented by an adapter in `adapters/`. Only the composition root (`pipeline.py`, called
by `cli.py`) builds adapters. The experiment harness in `experiments/` is a second
composition root outside the package (ADR-0002). Source code leaves the machine only through
the judge, the Voyage embedder and `experiments/llm.py`, each covered by an ADR, except the
API judge on a private repository, which no ADR clears yet
([backlog](../backlog.md#the-api-judge-is-the-config-default-but-not-cleared-for-private-repositories)).

```
                     ┌─────────────── yotadiff package ───────────────┐
  yotadiff CLI ───►  │ cli.py ─► pipeline.py ─┬─► stages/ ─┐          │
                     │  (composition root)    │            ├─► ports/ ─► model/
                     │                        └─► adapters/┘          │
                     └──────────────▲─────────────────────────────────┘
  experiments/ ──── imports any of it, does its own I/O (ADR-0002)
                    nothing in the package imports experiments/

  adapters/ ──► git CLI · tree-sitter · Hugging Face model (local) · FAISS files · SQLite
             ──► Anthropic API or `claude` CLI (judge) · Voyage API (embedder)
```

## Layers and modules

All code is under `src/yotadiff/`. A layer may import the layers below it, never above. The
two in the middle row may not import each other.

| Layer | Modules | What it holds | May import |
|---|---|---|---|
| Entry point | `cli.py` | `yotadiff index`, `yotadiff check`: arguments, config file, exit codes | everything below |
| Composition root | `pipeline.py` | `build_index`, `check`, the time budget, fail open, the adapter factories (`make_*`) | everything below |
| Filters / adapters | `stages/` (`map_units`, `prepare`, `embed`, `search`, `suppress`, `align`, `judge`, `merge_emit`) · `adapters/` (one module per adapter, plus `files.py`, `anthropic_key.py`, `claude_cli.py`) | One function per spec stage · the implementations of the ports | `ports/`, `model/` |
| Ports | `ports/` (`Repo`, `Parser`, `Embedder`, `VectorIndex`, `Judge`, `Store`) | One `Protocol` per external service | `model/` |
| Model | `model/` | The values passed between stages (`Unit`, `Pair`, `Judgement`, `Finding`, `Config`, events) and the pure helpers several stages share | nothing in the package |

Outside the package:

| Directory | What it holds |
|---|---|
| `experiments/` | The experiment runners, datasets and append-only logs; a composition root of its own |
| `config/` | The versioned config files: `v0.toml` (prototype defaults) and `v1.toml` (phase 1) |
| `tests/` | One test module per stage, adapter and experiment script; `tests/fakes/` holds an in-memory fake per port, `tests/fixtures/` a throwaway git repository |
| `scripts/check` | The one gate: lint, format, types, import contracts, tests, docs |

## Layer rules and the I/O boundary check

The rules are import-linter contracts in `pyproject.toml` (`[tool.importlinter]`), run by
the `boundaries` check in `scripts/check`, so a change that breaks one fails the gate.

1. **Layers.** "Boundaries: cli > pipeline > adapters | stages > ports > model", exhaustive,
   so a new top-level module fails until it is placed in a layer. Stages and adapters may
   not import each other.
2. **Stages are independent.** "Stages never import another stage": a stage gets another
   stage's output only as a `model/` value passed along by `pipeline.py`.
3. **No I/O or ML modules in `model/`, `ports/` or `stages/`.** A `forbidden` contract bars
   process, file, database and network modules of the standard library, and network clients,
   LLM APIs, model, index, parser and git packages. A barred package need not be installed
   to be caught. numpy and hashlib are allowed (computation). `open()`, `pathlib` and `os`
   are not caught; review covers them. This keeps every route out of the machine inside
   `adapters/` (N5).
4. **The package never imports `experiments`.** A `forbidden` contract (ADR-0002).

The contracts cover the `yotadiff` package only. `experiments/` may import any of it and do
its own I/O (ADR-0002), and is checked by review.

## Composition roots

A composition root is where adapters are built and handed to the stages as ports. There are
two, and nothing else builds adapters.

- **`pipeline.py`** (with `cli.py`). `run_index` and `run_check` build the real adapters
  through the `make_*` factories and call `build_index` and `check`, which take ports, so
  tests run them on fakes. What `build_index` and `check` do, the lazy factories, and the
  time budget and fail-open rules are in the
  [pipeline reference](./diff-check-pipeline.md#composition-pipelinepy-and-clipy).
- **`experiments/`** (ADR-0002). The runners reuse `pipeline.py`'s functions and factories,
  and add experiment-only wiring: a flag-all judge for retrieval-only runs, a capturing
  judge and a caching embedder for the alignment grid, the model calls that write the
  re-implementation sets (`experiments/llm.py`). How each runner works is in
  [experiments/README.md](../../experiments/README.md).

`Config` is built once, by `cli.py` from a TOML file or by a runner, and passed in; no stage
reads the environment.

## Where code can leave the machine

N5 says no source code leaves the approved environment unless the service receiving it is
cleared for it. These are the only routes (ADR-0003 and ADR-0006 name them: the package's
adapters and `experiments/llm.py`):

| Route | Module | Sends | Cleared for | Decision |
|---|---|---|---|---|
| Judge over the `claude` CLI | `adapters/claude_cli.py` (used by `claude_cli_judge.py` and `experiments/llm.py`) | Both units of a pair; for `llm.py`, public target code | Any target (the judge); public targets (`llm.py`) | ADR-0006, ADR-0003 |
| Judge over the Anthropic API | `adapters/claude_judge.py` | Both units of a pair | Public targets; ADR-0006 does not cover it, so a private repository needs its own decision ([backlog](../backlog.md#the-api-judge-is-the-config-default-but-not-cleared-for-private-repositories)) | ADR-0004's limit, restated in ADR-0006 |
| Experiment model calls over the API | `experiments/llm.py` (`api` backend) | Public target code, to describe and re-implement it | Public targets only | ADR-0003 |
| Voyage embedder | `adapters/voyage_embedder.py` | Unit code, to embed | Public targets only | ADR-0005 |
| Hugging Face model download | `adapters/hf_embedder.py` | Nothing of the target: it downloads pinned model weights | n/a | none |

Adding a route means a new adapter and an ADR clearing it (the
[adapter guide](../guides/adding-an-adapter.md)).

## Persisted state

Each run reads and writes one data directory (`--data`), plus caches outside it. How each
store table is keyed is in the pipeline reference's
[SQLite store](./diff-check-pipeline.md#the-sqlite-store) section; what a config version keys
is in the configuration reference's [Versions](./configuration.md#versions).

| State | Where | Written by | Lifetime |
|---|---|---|---|
| Vector index | `<data>/index/` (FAISS files) | `yotadiff index` | Until the next build into that directory |
| Units, index info | `<data>/store.sqlite` | `yotadiff index` | Index info is cleared before the index files are replaced, and written last; earlier builds' units stay ([backlog](../backlog.md#incremental-index-updates-and-stale-units-after-re-indexing)) |
| Fitted transform | `store.sqlite` | the first `yotadiff index` under a config version | Reused by every later build under that version (N4) |
| Verdict cache, events | `store.sqlite` | `yotadiff check` | Permanent |
| Suppression list | `store.sqlite` | `Store.add_suppression`; no command writes entries yet | Permanent; its vectors are tied to the config version that wrote them ([backlog](../backlog.md#re-base-suppression-entries-across-config-versions-and-rethink-drift)) |
| Model weights | `~/.cache/huggingface` | the Hugging Face embedder | Outside the project |
| Experiment data | `.cache/experiments/<dataset>/<version>-<digest>/` | the runners | Git-ignored; one per arm |

A data directory belongs to one repository, one base commit and one config version: `check`
fails open on an index of another commit or version
([load_index](./diff-check-pipeline.md#composition-pipelinepy-and-clipy)). A new config
version needs a new data directory, or a rebuild into the old one (the
[config guide](../guides/changing-the-configuration.md)).

## Invariants

The layer rules above, plus:

1. **Every setting that changes output is a `Config` field, and a changed value needs a new
   `version`** (N4; [Versions](./configuration.md#versions)).
2. **`check` never raises and never blocks the review stage** (N6): any failure gives no
   findings, exit code 0 and a failure event.
3. **A production setting traces to the experiment that chose it** (CLAUDE.md,
   Conventions).

## Known gaps and concerns

Checked against the code on 2026-11-24.

- `Config` defaults to the API judge, which is not cleared for private repositories, and so
  does `config/v0.toml`, used when `--config` is not given
  ([backlog](../backlog.md#the-api-judge-is-the-config-default-but-not-cleared-for-private-repositories)).
- The import contracts do not cover `experiments/`, and `tests/` are not type-checked
  ([backlog](../backlog.md#type-check-tests-and-put-experiments-under-the-import-contracts)).

## Where to go next

| You want | Read |
|---|---|
| How each stage, port and adapter works | [Diff-check pipeline](./diff-check-pipeline.md) |
| Every `Config` field | [Configuration](./configuration.md) |
| Why pipes and filters with ports | [ADR-0001](../decisions/0001-pipes-and-filters-with-hexagonal-edges.md) |
| Why `experiments/` is a second composition root | [ADR-0002](../decisions/0002-experiments-as-a-second-composition-root.md) |
| What is cleared to receive code | [ADR-0003](../decisions/0003-experiments-send-public-target-code-to-an-llm.md), [ADR-0005](../decisions/0005-voyage-embedder-for-public-targets.md), [ADR-0006](../decisions/0006-claude-cli-judge-for-any-target.md) |
| To run a check | [Checking a diff](../guides/checking-a-diff.md) |
| To add an adapter or a model | [Adding an adapter](../guides/adding-an-adapter.md) |
| To change a setting | [Changing the configuration](../guides/changing-the-configuration.md) |
| To run an experiment | [Running an experiment](../guides/running-an-experiment.md) |
| How phase 0 built it | [Phase 0 record](../records/2026/2026-11-21-phase-0-prototype-and-benchmark/README.md) |
