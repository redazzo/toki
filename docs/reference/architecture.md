---
kind: reference
status: current
updated: 2026-12-28
owns: [architecture, module-layout, layer-rules, io-boundary-check, composition-roots, code-egress, persisted-state]
---

# Architecture

How toki is put together as a system: the parts, which may import which, the two places
that wire adapters, where source code can leave the machine, and what state persists between
runs. How each stage, port and adapter works inside is in the
[diff-check pipeline reference](./diff-check-pipeline.md). Every setting is in the
[configuration reference](./configuration.md), and the experiment harness is in
[experiments/README.md](../../experiments/README.md). This doc does not repeat them.

## The system in one paragraph

toki is a Python library and command line with two jobs. `toki index` parses a
repository at one commit and stores a vector index of its functions and sub-blocks.
`toki check` maps a diff to units, finds near-duplicates in that index, and writes each pair
over the cut, or proven by hash, as a finding of facts for the coding agent, which decides it
([ADR-0035](../decisions/0035-findings-are-facts-and-the-caller-decides-each-one.md)). Inside, it is
chains of filters with external services behind ports ([ADR-0033](../decisions/0033-chains-of-filters-with-ports-and-two-composition-roots.md)). Seven stage functions (stage 7, the judge,
is removed) pass immutable `model/` values along a chain. Every external service reaches a stage as a port (a `Protocol` in `ports/`),
implemented by an adapter in `adapters/`. Only the composition root (`pipeline.py`, called
by `cli.py`) builds adapters. The experiment harness in `experiments/` is a second
composition root outside the package (ADR-0033, decision 5). Source code leaves the machine
only to a service the person running toki or an experiment has named, through the hosted
embedder or `experiments/llm.py`, and whatever sends it says where (ADR-0034, decision 1);
the package sends code to no model (ADR-0034, decision 2).

```
                     ┌─────────────── toki package ───────────────┐
  toki CLI ───►  │ cli.py ─► commands.py ─► pipeline.py ─┬─► stages/ ─┐   │
                     │  │                     (composition root) │            ├─► ports/ ─► model/
                     │  └────────────────────────────────────────┴─► adapters/┘   │
                     └──────────────▲──────────────────────────────────────────────┘
  experiments/ ──── imports any of it, does its own I/O (ADR-0033)
                    nothing in the package imports experiments/

  adapters/ ──► git CLI · tree-sitter · Hugging Face model (local) · FAISS files · SQLite
             ──► hosted embedding API (the one a config names, any target)
  experiments/llm.py ──► `claude` CLI (experiments/claude_cli.py) or Anthropic API
```

## Layers and modules

All code is under `src/toki/`. A layer may import the layers below it, never above. The
two in a row (`stages/` and `adapters/`) may not import each other.

| Layer | Modules | What it holds | May import |
|---|---|---|---|
| Entry point | `cli.py` | `toki check`, `toki status`, `toki setup`, `toki history`, `toki answer`, `toki index`, `toki sweep` and `toki instructions`: arguments, config file, exit codes, and printing: each command's text, or one JSON document with `--json`, and the progress the pipeline reports through the callback `cli.py` passes in ([ADR-0039](../decisions/0039-the-command-line-and-the-files-it-reads-and-writes-in-a-repository.md), decision 4; [ADR-0033](../decisions/0033-chains-of-filters-with-ports-and-two-composition-roots.md), decision 6) | everything below |
| Everyday commands | `commands.py` | `toki check`: the order of its steps, the run it saves, what it found (`CheckOutcome`); `toki history`, the counts of saved runs and their answers (`History`); `toki answer`, one answer written into the run that last showed the finding (`AnswerOutcome`); `toki status`, what a check or sweep would meet, each problem with its fix (`Status`); `toki setup`, the repository's `.toki/config.toml` and toki section it would write (`SetupPlan`), each written after a yes (`SetupOutcome`). It calls `pipeline` functions and reads their result objects, and builds no adapter ([ADR-0033](../decisions/0033-chains-of-filters-with-ports-and-two-composition-roots.md), decision 5; [guide](../guides/checking-a-diff.md#check-your-work-in-one-command)) | everything below |
| Composition root | `pipeline.py` | `build_index`, `check`, `sweep`/`run_sweep`, the time budget, fail open, the adapter factories (`make_*`) | everything below |
| Filters / adapters | `stages/` (`map_units`, `prepare`, `embed`, `search`, `suppress`, `align`, `merge_emit`; the sweep's `group`, `deliberate`, `emit_groups`) · `adapters/` (one module per adapter, plus `tree_sitter_common.py` (the language-generic half of a tree-sitter parser), `files.py`, `module_map.py`, `sweep_file.py`, `toml_tables.py`, and `home.py`: the home, its lock, and the check's git calls, snapshot commit and run folders) | One function per spec stage · the implementations of the ports | `ports/`, `model/` |
| Ports | `ports/` (`Repo`, `Parser`, `Embedder`, `VectorIndex`, `Store`) | One `Protocol` per external service | `model/` |
| Model | `model/` | The values passed between stages (`Unit`, `Pair`, `Finding`, `Config`, `ModuleMap`, events) and the pure helpers several stages share | nothing in the package |

An adapter module needs no port when no stage calls it: a helper several adapters share
(`tree_sitter_common.py`, `toml_tables.py`), or the I/O of a layer above the stages, which
hands the stages only `model/` values (`files.py` and `home.py` for `cli.py` and
`commands.py`; `module_map.py` and `sweep_file.py`, read through the `Repo` port by
`pipeline.py`). A module a stage would call is a service, and gets a port
([ADR-0033](../decisions/0033-chains-of-filters-with-ports-and-two-composition-roots.md), decisions 2 and 3).

`src/toki/configs/` is package data, not a module: the shipped config files `v0.toml`
(prototype defaults) to `v6.toml` (v5 without the judge's keys; the default of every command
when the repository has no `.toki/config.toml` of its own), and `v6-cpu.toml` (v6 with a
smaller embedding model; that default instead where toki is installed with the CPU-only
torch, ADR-0048). Older ones still load: their
judge keys are ignored with a warning (ADR-0035, decision 11). `adapters/files.py`
reads them, and the repository's file
([configuration reference](./configuration.md#versions)). `src/toki/instructions.md` is
package data too: the section `toki instructions` prints for a repository's `CLAUDE.md`
or `AGENTS.md`, read by the same module
([guide](../guides/checking-a-diff.md#add-the-check-to-a-repository)); so is
`src/toki/deciding.md`, the decision rules `toki check` prints after its findings, and
`src/toki/skill.md` and `src/toki/toki_skill.md`, the skills `toki setup` may write
([ADR-0045](../decisions/0045-setup-may-write-a-second-skill-for-the-rest-of-toki.md)).

Outside the package:

| Directory | What it holds |
|---|---|
| `experiments/` | The experiment runners, datasets and append-only logs; a composition root of its own |
| `tests/` | One test module per stage, adapter and experiment script; `tests/fakes/` holds an in-memory fake per port, `tests/fixtures/` a throwaway git repository, alone and with what running a command in it needs |
| `scripts/check` | The one gate: lint, format, types, import contracts, tests, docs |
| `install.sh` | The install script: asks where the embedding model runs, looks for an NVIDIA card, and runs the one `uv tool install` that fits ([Install toki as a tool](../guides/installing-toki.md#1-install-the-tool)) |

## Layer rules and the I/O boundary check

The rules are import-linter contracts in `pyproject.toml` (`[tool.importlinter]`), run by
the `boundaries` check in `scripts/check`, so a change that breaks one fails the gate.

1. **Layers.** "Boundaries: cli > commands > pipeline > adapters | stages > ports > model",
   exhaustive, so a new top-level module fails until it is placed in a layer. Stages and
   adapters may not import each other. So only `pipeline.py`, `cli.py` and `commands.py`
   import `adapters/` (ADR-0033, decision 4).
2. **Stages are independent.** "Stages never import another stage": a stage gets another
   stage's output only as a `model/` value passed along by `pipeline.py`.
3. **No I/O or ML modules in `model/`, `ports/` or `stages/`.** A `forbidden` contract bars
   process, file, database and network modules of the standard library, and network clients,
   LLM APIs, model, index, parser and git packages. A barred package need not be installed
   to be caught. numpy and hashlib are allowed (computation). `open()`, `pathlib` and `os`
   are not caught; review covers them. This keeps every route out of the machine inside
   `adapters/` (N5).
4. **The package never imports `experiments`.** A `forbidden` contract (ADR-0033, decision 5).
5. **The package never calls a model's API.** A `forbidden` contract bars `anthropic` from
   the whole package (ADR-0034, decision 2). Nothing in it runs the `claude` CLI either;
   that is checked by review, since `subprocess` is the git adapter's too.

The contracts cover the `toki` package only. `experiments/` may import any of it and do
its own I/O (ADR-0033, decision 5), and is checked by review. The third contract does not name
`commands.py`: that it keeps its I/O in `adapters/home.py`, and that neither opens a
network connection or calls a model (ADR-0034, decision 2), is checked by review.

## Composition roots

A composition root is where adapters are built and handed to the stages as ports. There are
two, and nothing else builds adapters.

- **`pipeline.py`** (with `cli.py`; `commands.py` calls it and builds none). `run_index`,
  `run_check` and `run_sweep` build the real
  adapters through the `make_*` factories and call `build_index`, `check` and `sweep`, which
  take ports, so tests run them on fakes. What they do, the lazy factories, and the
  time budget and fail-open rules are in the
  [pipeline reference](./diff-check-pipeline.md#composition-pipelinepy-and-clipy).
- **`experiments/`** (ADR-0033, decision 5). The runners reuse `pipeline.py`'s functions and factories,
  and add experiment-only wiring: a capture of the pairs each check hands stage 8 and a
  caching embedder for the alignment grid, the model calls that write the re-implementation
  sets (`experiments/llm.py`, through `experiments/claude_cli.py` or the Anthropic API). How each runner works is in
  [experiments/README.md](../../experiments/README.md).

`Config` is built once, by `cli.py` from a TOML file or by a runner, and passed in; no stage
reads the environment.

## Where code can leave the machine

One rule covers every route ([ADR-0034](../decisions/0034-code-goes-only-where-the-person-running-it-names.md)): code goes only to a service the person running toki,
or an experiment, has named, whatever sends it says where before it sends, and with the
shipped settings nothing leaves. N5's "cleared" means named, and reported. The package sends
code to no model: its one route out is the hosted embedder a config names, which `toki
status` and every run that sends code name.

| Route | Module | Sends | Named by | Decision |
|---|---|---|---|---|
| Experiment model calls over the `claude` CLI | `experiments/claude_cli.py`, for `experiments/llm.py` (`cli` backend) | Experiment prompts (re-implementation, container prompts) | The person running the script: its backend and model, and the target | ADR-0034 (decisions 6, 7) |
| Experiment model calls over the API | `experiments/llm.py` (`api` backend) | Experiment prompts | As above | ADR-0034 (decisions 6, 7) |
| Hosted embedder (any OpenAI-compatible embedding API: OpenRouter, OpenAI, a local server) | `adapters/openai_embedder.py` | Unit code, to embed, to the service the config names | The config; `toki status` and each `check`, `index` and `sweep` name its host, address and key variable. A branch or a cloned repository's config can name any host and any variable as the key, so read an untrusted repository's `.toki/config.toml` before running toki there | ADR-0046 (decision 1), ADR-0034 (decision 4) |
| Hugging Face model download | `adapters/hf_embedder.py` | Nothing of the target: it downloads pinned model weights | n/a | ADR-0034 (decision 5) |

Nothing built from a non-public repository (its code, symbols, paths, indexes, vectors,
prompts, answers, labels, sweep reports or audit outputs) is written inside toki's working
tree, committed or not: it lives in that repository's data directory,
`~/.local/share/toki/<repo>-<hash>/`, and logs and docs describe it by counts and hashes
(ADR-0034, decisions 8 and 9).

The person who runs `experiments/llm.py`, or an agent panel that audits findings, on a
non-public repository answers for the account's terms and for whether that code may go
there (ADR-0034, decision 7). As guidance: such a repository is on firm ground when a Claude
coding agent already works on it, so its code already reaches Anthropic, and the account's
data-use terms are accepted for that code (the subscription the CLI is logged in to, or the
organisation that owns the API key). A change of account or terms is a reason to think
again.

Adding a route in the package means a new adapter and a new ADR (the
[adapter guide](../guides/adding-an-adapter.md)).

## Persisted state

Each run reads and writes the repository's data directory under the home
(`<home>/<repo-key>/data`, the same for every command), plus caches outside it. How each
store table is keyed is in the pipeline reference's
[SQLite store](./diff-check-pipeline.md#the-sqlite-store) section; what a config version keys
is in the configuration reference's [Versions](./configuration.md#versions).

| State | Where | Written by | Lifetime |
|---|---|---|---|
| Vector index | `<data>/index/<build>/` (FAISS files) | `toki index`, and `toki check` and `toki sweep` when their commit has no build | Per build; the latest build of each of the 5 last built commits per build key is kept, builds of another index format go, and an index build prunes the rest when no other run holds the lock ([composition](./diff-check-pipeline.md#composition-pipelinepy-and-clipy)) |
| Units, index info | `<data>/store.sqlite` | as the vector index | Kept and pruned per build, like the vectors, and published in one transaction once the vector files are on disk ([ADR-0040](../decisions/0040-index-builds-the-vector-cache-and-the-embedder-identity.md), decision 5) |
| Fitted transform | `store.sqlite` | the first build under a build key | Reused by every later build under that key (N4) |
| Vector cache | `store.sqlite` | every build | Permanent; shared by every build into the directory ([`VectorCache`](./diff-check-pipeline.md#3-embed-stagesembedpy)) |
| Events, and the verdict cache (unused since ADR-0027) | `store.sqlite` | `toki check`, `toki sweep` (events) | Permanent |
| Suppression list | `store.sqlite` | `Store.add_suppression`; no command writes entries yet | Permanent; its vectors are tied to the config version that wrote them ([backlog](../backlog.md#re-base-suppression-entries-across-config-versions-and-rethink-drift)) |
| Model weights | `~/.cache/huggingface` | the Hugging Face embedder | Outside the project |
| Locks | `<data>/lock` (shared while a build is used, exclusive to prune), `<data>/locks/` (one per commit and build key, exclusive while it is built) | `index`, `check`, `sweep` | The key locks are deleted when a run prunes alone ([ADR-0040](../decisions/0040-index-builds-the-vector-cache-and-the-embedder-identity.md), decisions 10 and 11) |
| Experiment data | `.cache/experiments/<dataset>/<version>-<digest>/` | the runners | Git-ignored; one per arm |
| Runs, data and lock | `<home>/<repo>-<hash>/`; the home is `--home`, else `TOKI_HOME`, else `$XDG_DATA_HOME/toki`, else `~/.local/share/toki` ([ADR-0039](../decisions/0039-the-command-line-and-the-files-it-reads-and-writes-in-a-repository.md), decision 2) | `toki check` (`adapters/home.py`) | Permanent; private code: a home inside toki's checkout is refused, and each repository's folder holds a `.gitignore` of `*`, so a home inside the repository checked never reaches a commit ([ADR-0043](../decisions/0043-a-home-may-be-inside-the-repository-checked-and-git-ignores-it.md)) |
| Check snapshot | unreferenced objects in the checked repository | `toki check` without `--commits` (`adapters/home.py`) | Until git prunes them |

A data directory belongs to one repository and holds builds of several base commits and build
keys. A build key is the config version, the embedder's identity (everything that changes a
vector: for a local model its revision, dtype, device, special tokens, pooling and
instruction; for a hosted one its service, model, and width and token limit where they
matter; [ADR-0040](../decisions/0040-index-builds-the-vector-cache-and-the-embedder-identity.md), decision 1) and an index format number that a toki change
altering builds bumps (ADR-0040, decision 7): `check` uses the latest build of its `--base` commit and key,
and builds one first when there is none, outside its time budget
([composition](./diff-check-pipeline.md#composition-pipelinepy-and-clipy)); so does `sweep`
for its commit. A new config version gets its own builds, in the same directory.

`store.sqlite` opens only at its own schema version. A store of another version, older or
newer, is never upgraded: it is refused with a message that names it, says what deleting it
loses (the vector cache, the transforms, the event log and the builds), and
gives the command that deletes it
([ADR-0040](../decisions/0040-index-builds-the-vector-cache-and-the-embedder-identity.md), decision 12; the
[store section](./diff-check-pipeline.md#the-sqlite-store)).

## Invariants

The layer rules above, plus:

1. **Every setting that changes output is a `Config` field, and a changed value needs a new
   `version`** (N4; [Versions](./configuration.md#versions)).
2. **`check` never raises and never blocks the caller's review stage** (N6): any failure gives no
   findings, exit code 0 and a failure event.
3. **A production setting traces to the experiment that chose it** (CLAUDE.md,
   Conventions).

## Known gaps and concerns

Checked against the code on 2026-11-24.

- The import contracts do not cover `experiments/`, and `tests/` are not type-checked
  ([backlog](../backlog.md#type-check-tests-and-put-experiments-under-the-import-contracts)).

## Where to go next

| You want | Read |
|---|---|
| How each stage, port and adapter works | [Diff-check pipeline](./diff-check-pipeline.md) |
| Every `Config` field | [Configuration](./configuration.md) |
| Why chains of filters with ports, and why `experiments/` is a second composition root | [ADR-0033](../decisions/0033-chains-of-filters-with-ports-and-two-composition-roots.md) |
| Where code may go | [ADR-0034](../decisions/0034-code-goes-only-where-the-person-running-it-names.md) |
| To run a check | [Checking a diff](../guides/checking-a-diff.md) |
| To add an adapter or a model | [Adding an adapter](../guides/adding-an-adapter.md) |
| To change a setting | [Changing the configuration](../guides/changing-the-configuration.md) |
| To run an experiment | [Running an experiment](../guides/running-an-experiment.md) |
| How phase 0 built it | [Phase 0 record](../records/2026/2026-11-21-phase-0-prototype-and-benchmark/README.md) |
