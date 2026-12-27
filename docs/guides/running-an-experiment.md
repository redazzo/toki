---
kind: guide
status: current
updated: 2026-12-27
---

# Run an experiment and log it

This guide runs an experiment that compares configurations on the pinned target, and logs
it so a production setting can cite it. Use it before changing any setting in a committed
config. The datasets, the runner's flags and scoring, the analysis scripts and the log
entry's sections are owned by [experiments/README.md](../../experiments/README.md). This
guide gives only the order of the steps.

## Before you start

- This repository with its dependencies installed: `uv sync` (the embedding models'
  packages are among them).
- A GPU helps: embedding a target's index is most of a run, and two Qwen3 processes do not
  fit a 4 GB GPU. Run one experiment process at a time.
- For an experiment that sends code to a model (only through `experiments/llm.py`), the
  `claude` CLI logged in, or `ANTHROPIC_API_KEY` for its API backend, which costs money per
  call. The runner itself calls no model but the embedder.
- Code goes to a model only through `experiments/llm.py`, from a target you name and answer
  for: the account's terms, and whether that code may go there (ADR-0034, decisions 6 and
  7, which also give guidance). The pinned hono commit, a public target, needs no thought, for
  any route, a hosted embedder included. Data built from a non-public repository never goes inside
  toki's working tree, and its log quotes no code (ADR-0034, decisions 8 and 9).

## Steps

Run every command from this repository's root.

### 1. Write the question and the decision rule first

Start the log entry, `experiments/logs/<YYYY-MM-DD>-<experiment>-<slug>.md`, with its
**Question**: what it decides and the rule that will decide it, including the margin that
counts as a difference, before any run. The spec's decision rules and the entry's sections
are in [experiments/README.md](../../experiments/README.md#log).

### 2. Write one config per arm

Copy the base config into `experiments/configs/<experiment>-<arm>.toml` and change only the
setting under test. Give each arm its own `version`. Arms that differ in any setting get
separate data directories by default, so they never share an index.

### 3. Run every arm

```bash
uv run python -m experiments.runner experiments/datasets/reimpl-v2/dataset.json \
    --config experiments/configs/<experiment>-<arm>.toml --retrieval \
    --out experiments/logs/runs/<entry name>/<arm>-retrieval-reimpl-v2.json
```

The first run clones hono at the pinned commit into `.cache/targets/hono`. The runner calls
no model but the embedder, so a run costs only embedding time; `--retrieval` only gives the
run its own config version. Run it on every arm and dataset that bears on the question;
`--sample N --seed S` runs a stratified sample, the same one for every arm with the same
seed. A run gives recall and ranking; nothing judges its findings, so precision comes from
the calling agent's decisions, which a trial measures
([ADR-0044](../decisions/0044-the-driving-model-decides-and-acts-on-findings-without-asking.md), decision 8). An
entry that judged is re-run from the tag `judge-final`
([experiments/README.md](../../experiments/README.md#entries-that-judged)).

### 4. Fill in the entry and decide

Complete **Arms**, **Dataset snapshot**, **Config** and **Metrics** from the run outputs,
then **Decision** by the rule from step 1. Say so when a margin is within noise. Commit the entry, the run outputs and the arm
configs together.

### 5. Carry the decision into the config

If the decision changes a production setting, cut a new config version that cites the
entry ([Changing the configuration](./changing-the-configuration.md)).

## Check it worked

The entry has all six sections, every number in **Metrics** comes from a committed run
output under `experiments/logs/runs/<entry name>/`, and the run outputs' `config` blocks
match the arm configs.

## Undo it

A log entry is never edited or deleted once committed. If it is wrong, write a new entry
that names the one it corrects. Before commit, delete the files.

## Troubleshooting

### The runner refuses `--data`

The directory was made under another config: adding a `Config` field changes every config's
hash. Leave `--data` out to use the default directory for this config, or give a new one.

### CUDA out of memory

Another process holds the GPU (often a second experiment or the test suite). Run one at a
time.

## Related docs

- [experiments/README.md](../../experiments/README.md) — datasets, runner, scoring, analysis
  scripts and the log format
- [Phase 0 decisions](../records/2026/2026-11-21-phase-0-prototype-and-benchmark/decisions.md)
  — the D-numbers the entries cite
- [Changing the configuration](./changing-the-configuration.md) — carrying a result into a
  config version
