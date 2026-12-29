---
kind: decision
date: 2026-12-28
status: current
---

# ADR-0048: A machine with no GPU runs a smaller model, under a shipped config of its own

- **Status:** Accepted (2026-12-28): the user said yes that day to the installer using
  gte-modernbert at a cut of 0.75 where it finds no GPU (decision 1), and their merge of the
  pull request that carries this ADR and builds it is their yes to how toki comes to use it
  (decisions 2 to 5), which the session's coordinator chose and the pull request put to
  them, as with ADR-0047.
- **Date:** 2026-12-28
- **Builds on:** [ADR-0039](./0039-the-command-line-and-the-files-it-reads-and-writes-in-a-repository.md),
  decision 6 (the repository's own config, else "the shipped default, which the
  configuration reference names": that text stands, and this ADR says there are two such
  defaults and which machine gets which);
  [ADR-0047](./0047-an-install-carries-only-what-its-machine-needs-chosen-by-an-install-script.md),
  decision 2 (the install script takes torch's CPU-only build where it finds no NVIDIA card).

## Context

Under `v6` the first index of a repository is the slow step on a machine with no GPU: 6 to
9 minutes for hono on 4 cores, and over an hour for toki's own repository. A check that runs
out of its time reports nothing (N2, N6), and a person who waits that long for a first run
may not make a second. Two experiments measured a smaller local model:

- the [CPU model cut](../../experiments/logs/2026-12-27-phase1-cpu-model-cut.md): on the four
  rule datasets gte-modernbert-base at a cut of 0.75 leaves 6% fewer pairs than `v6`'s
  embedding at 0.70 and keeps 255 of its 259 cosine-route hits, and indexes hono about 3 to 4
  times as fast;
- [real changes](../../experiments/logs/2026-12-28-phase1-cpu-model-real-changes.md): on 24
  commits of hono, TanStack Query, redis-py and toki, 0.75 keeps all 39 labelled copies
  `v6`'s embedding showed, with 1.17 times its findings; 0.80 loses 6 of the 39.

Precision comes before recall (N1), and the smaller model is the noisier one on toki's own
Python (2.6 times `v6`'s findings on its real changes at 0.75). So it is not made the default
for every machine.

## Decision

1. **A shipped config, `v6-cpu`, is `v6` with gte-modernbert-base, no embedding instruction,
   and a cut of 0.75.** Every other key is `v6`'s, carried over and not measured again under
   this model, the sweep's `sweep_near_cut` and `sweep_top_k` among them. A test pins it as `v6` but for those keys. It has a version of its own, so an
   index of its own (N4).
2. **The default follows the torch toki is installed with.** Where nothing names a config
   (no `--config`, and no `.toki/config.toml` in the repository), a command runs under
   `v6-cpu` when the installed torch is PyTorch's CPU-only build for Linux, whose version
   ends in `+cpu`, and under `v6` otherwise. toki reads the installed version and imports no
   torch for it. That build is what `install.sh` takes where it finds no NVIDIA card, or is
   told `--cpu`.
3. **`toki setup` writes the same default** as the `extends` of the `.toki/config.toml` it
   makes, unless `--config` names another. On top of `v6-cpu` the file says, in a comment,
   that everyone who uses the repository then runs the smaller model, and how to name `v6`.
4. **The repository's own config still comes first** (ADR-0039, decision 6). So a
   repository set up on a machine with no GPU, once its config is committed, runs the
   smaller model for everyone who uses it, on a GPU too; and a repository whose config
   extends `v6` runs `v6` on a CPU-only machine, as before. `--config v6` or
   `--config v6-cpu`, to `toki setup` or to any command, chooses either on any machine.
5. **The install script says so.** After an install of the main branch (no `--ref`, or
   `--ref main`) with the CPU-only torch it prints that toki will use `v6-cpu` by default,
   that `toki setup` writes it for everyone who uses the repository, and how to choose `v6`.
   An install pinned to another ref is told nothing: that toki may be older than the config.

## Consequences

- Two people on one repository with no committed config can see different findings: one
  under `v6`, one under `v6-cpu`. Each run names its config, and `toki history` counts the
  two apart. A committed `.toki/config.toml` ends the difference.
- A repository first set up on a laptop commits the smaller model for a team with GPUs,
  unless someone names `v6`. The file `toki setup` writes says so in a comment, which setup
  prints and a teammate reads, and the install script says so after each install of the main
  branch.
- A committed config that extends `v6-cpu` stops every toki older than this decision: it
  knows no shipped config of that name, each command exits 2, and `toki check` fails open.
  Everyone who uses the repository, CI included, upgrades first. A config of a person's own
  that already used the version `v6-cpu` is refused from now on, and needs another version.
- A repository set up on a machine with a GPU, on a Mac or from a checkout commits `v6`, and
  a teammate with the CPU-only torch then runs `v6`, with its slow first index, and is not
  told that `v6-cpu` exists.
- The cut is tuned on planted copies and read on 24 real changes of four projects. No
  caller has decided findings under this model, and copies only it finds are not counted.
- macOS is not covered: torch has one build there, with no `+cpu` in its version, so a Mac
  runs `v6`. A checkout (`uv sync`) has torch's default build and runs `v6` too.
- A pip install of `local-cpu` gets torch's default build (ADR-0047, consequences), so it
  runs `v6`.
- Rejected: `toki setup` always writing `v6`, with only the no-config default following the
  torch build (a person on a CPU-only machine is back on `v6` as soon as they run setup,
  which the install script tells everyone to do); a per-machine choice kept out of the
  committed file (a second config source beside the repository's, which ADR-0039's decision
  6 would have to take in; it may be the better end state, and is in the backlog); making the smaller model the default everywhere (noisier on Python, and `v6`'s
  cut rests on more evidence); only shipping the config and leaving the choice to the person
  (the user asked for the installer to use it); having the install script write a file that
  names the default (a second place that can disagree with what is installed); and looking
  for a GPU at run time by importing torch, which costs seconds on every command.
