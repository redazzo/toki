---
kind: guide
status: current
updated: 2026-12-27
---

# Add an adapter or an embedding model

This guide adds a new implementation behind an existing port (a parser for another language,
another vector index or embedder), or a new local embedding model to the Hugging Face
embedder. Use it when a stage needs a service done another way. The layer rules and where
code may leave the machine are in the [architecture reference](../reference/architecture.md);
the ports' methods and the existing adapters are in the
[pipeline reference](../reference/diff-check-pipeline.md#ports). This guide gives only the
steps.

## Before you start

- A branch cut from `main` (CLAUDE.md, Branching and releases).
- Decide whether the adapter sends source code off the machine (an API, a hosted model).
  If it does, it needs a new ADR before any code is written: the hosted embedder is the one
  adapter that sends code off the machine ([ADR-0034](../decisions/0034-code-goes-only-where-the-person-running-it-names.md), decision 3; N5). Raise it
  with the project owner first.
- Decide whether an existing port fits. A service no port covers needs a new port, which
  changes the architecture: raise it before writing code (CLAUDE.md, Architecture).

## Steps

### A new local embedding model

The Hugging Face embedder takes any model with a `ModelSpec` in `MODELS`
(`src/toki/adapters/hf_embedder.py`).

1. Add a `ModelSpec`: the special tokens before and after the code, the input limit
   (`positions`), the pooling (`mean`, `first` or `last` token), a pinned `revision`, `bf16`
   if it must run in bfloat16 to fit the GPU, and `batch_tokens` sized for that GPU.
   Models that need `trust_remote_code` are not used (phase 0 decisions D24, D25).
2. Add a test marked `models` that loads it and embeds a short text, beside the existing
   ones in `tests/test_embed.py`. It calls `need_weights` (`tests/conftest.py`) first, so it
   skips where the weights are not in the Hugging Face cache.
3. Add the name to the `embedding_model` row of the
   [configuration reference](../reference/configuration.md#fields).
4. Compare it with the current model in an experiment before any config uses it
   ([Running an experiment](./running-an-experiment.md)).

### A new adapter behind an existing port

1. **Write the adapter** as one module in `src/toki/adapters/`. It implements the port's
   `Protocol` from `src/toki/ports/`, imports only `ports/`, `model/` and third-party
   packages, and raises `AdapterError` (naming itself) when its service fails. Where it keeps
   its files is a constructor argument; no port method takes a path.
2. **Wire it in a factory.** Add a branch to the matching `make_*` function in
   `src/toki/pipeline.py`, importing the module inside the function so `--help` stays
   light. If a config must choose it, add a `Config` field in `src/toki/model/config.py`
   (as `embedding_model` chooses the embedder); a new field changes every config digest, so old experiment data
   directories are rebuilt. A parser for a new language is not a branch: add its suffixes
   and a function that builds it to `LANGUAGES` in `src/toki/adapters/multi_parser.py`,
   which `make_parser` serves, and to the test that holds `LANGUAGES` equal to each parser's
   `supports`.
3. **Add its dependency** to `pyproject.toml`. A dependency is a core one, but a local
   model's runtime, which goes in the `local` and `local-cpu` extras beside torch and transformers, so an
   install for hosted models stays small; tests that load a real model are marked
   `models` and skip unless its weights are already in the Hugging Face cache, so
   `scripts/check` never downloads one.
   If the module's top-level package is an I/O or ML package not yet listed, add it to the
   "No I/O or ML modules in model, ports or stages" contract in `pyproject.toml`.
   An embedder's `identity` must change with anything that changes its vectors (model,
   revision, dtype, device, pooling): a wrong one reuses cached vectors silently.
4. **Test it.** One test module, `tests/test_<adapter>.py`. Stage tests already use the
   fakes in `tests/fakes/`, so only the adapter itself needs testing. A test that calls a
   paid service is marked `live` and skipped unless `TOKI_LIVE=1`.
5. **Document it.** Add a row to the Adapters table in the
   [pipeline reference](../reference/diff-check-pipeline.md#adapters) and a section if it has
   rules of its own. If it sends code off the machine, add it to "Where code can leave the
   machine" in the [architecture reference](../reference/architecture.md#where-code-can-leave-the-machine),
   and to the Boundaries line of CLAUDE.md, citing the ADR.
6. **Run the checks.**

   ```bash
   scripts/check
   ```

   The `boundaries` line fails if the adapter imports a stage, or a stage imports it.

## Check it worked

`scripts/check` prints `PASS` on every line, and a check on a real repository with a config
that selects the adapter gives `"status": "ok"`
([Checking a diff](./checking-a-diff.md)).

## Troubleshooting

### `boundaries` fails with "toki.stages… is not allowed to import toki.adapters…"

A stage imported the adapter. Pass it to the stage as its port instead, from `pipeline.py`.

### `boundaries` fails on the forbidden contract

An I/O or ML import landed in `model/`, `ports/` or `stages/`. Move that code into the
adapter.

### "unknown model '…'; known: …"

The `embedding_model` in the config has no `ModelSpec` in `MODELS`. Add one, or fix the
name.

## Related docs

- [Architecture](../reference/architecture.md) — layers, composition roots, code egress
- [Diff-check pipeline](../reference/diff-check-pipeline.md) — the ports and the existing
  adapters
- [ADR-0033](../decisions/0033-chains-of-filters-with-ports-and-two-composition-roots.md) — why every service
  sits behind a port, and when an adapter module needs none
