---
kind: guide
status: current
updated: 2026-12-11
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
- The `claude` CLI logged in, for judged runs on the subscription (`judge_backend = "cli"`).
  The API judge (`"api"`) needs `ANTHROPIC_API_KEY` and costs money per call.
- A GPU helps: phase 0's judged 30-case runs took 73–88 minutes per set, almost all of it
  sequential judge calls, and two Qwen3 processes do not fit a 4 GB GPU. Run one experiment
  process at a time.
- Only public target code may go to a model, except that `experiments/llm.py` and the judges
  may also send code from a repository cleared under ADR-0007 (ADR-0014). The pinned hono
  commit qualifies for all routes, Voyage included (ADR-0005). Data built from a non-public
  repository never goes inside toki's working tree, and its log quotes no code
  (ADR-0014, decisions 4 and 5).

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
separate data directories by default, so they never share an index or verdict cache.

### 3. Screen every arm retrieval-only

```bash
uv run python -m experiments.runner experiments/datasets/reimpl-v2/dataset.json \
    --config experiments/configs/<experiment>-<arm>.toml --retrieval \
    --out experiments/logs/runs/<entry name>/<arm>-retrieval-reimpl-v2.json
```

The first run clones hono at the pinned commit into `.cache/targets/hono`. `--retrieval`
calls no judge, so it costs only embedding time. Run it on every arm and
dataset that bears on the question, and drop the arms that lose here.

### 4. Judge the arms that survive, on a sample

```bash
uv run python -m experiments.runner experiments/datasets/reimpl-v2/dataset.json \
    --config experiments/configs/<experiment>-<arm>.toml --sample 30 --seed 20261121 \
    --out experiments/logs/runs/<entry name>/<arm>-reimpl-v2.json
```

Use the same `--sample` and `--seed` as the runs you compare against, so the arms judge the
same cases; the earlier judged runs used 30 cases and the default seed. Judged runs are where precision and
localisation come from. To measure the judge again rather than its cache, use a fresh
`--data`.

### 5. Fill in the entry and decide

Complete **Arms**, **Dataset snapshot**, **Config** and **Metrics** from the run outputs,
then **Decision** by the rule from step 1. Say so when a margin is within noise. Commit the entry, the run outputs and the arm
configs together.

### 6. Carry the decision into the config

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

### A run makes almost no judge calls

The verdict cache in that `--data` already holds the pairs. That is right for a rerun, but it
does not measure the judge. Use a fresh `--data` to measure it.

A store judged before 2026-12-11 is the exception: its verdicts are keyed without the units'
places, so a run into it judges every pair again
([experiments/README.md](../../experiments/README.md)).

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
