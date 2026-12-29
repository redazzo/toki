# toki

Catch exact and near-duplicate code written by coding agents.

Coding agents often write again what a repository already has, because they see only a
slice of it. The new copy passes the tests, and a reviewer rarely sees the original, since
it is not in the diff. Later the copies drift: a fix lands in one and not the other.

toki checks the work on a branch against an index of the whole repository and reports each
likely copy as facts: where both sides are, and either a hash proof of copying or a cosine
and the embedding model that gave it. It judges nothing. The coding agent, which can read
the repository and its history, decides each finding (reuse, extract or keep).

```console
$ toki check
toki check: 1 finding
  compared with 3f9c1d2a7b4e, where your branch left main, under config v6

f-3c2a9e01b47d5f10  proof, cosine 0.912 (Qwen/Qwen3-Embedding-0.6B)
  new:   src/order.ts:30-52 roundTotal (base 30-41)
  match: src/cart.ts:12-31 roundPrice
  lines: new 32-50 = match 14-29
  proof: the largest matched run is a copy with identifiers or literals changed
```

- **Two modes.** `toki check` checks new work before a commit; `toki sweep` reports the
  copies already in a whole repository.
- **TypeScript and Python**, in one repository or both together.
- **Local by default.** The embedding model runs on your machine, so no code leaves it
  ([where your code goes](https://redazzo.github.io/toki/privacy/)).
- **Report-only.** On an error or a timeout `toki check` says why and exits 0, so it never
  blocks a session.
- **Measured.** What the experiments showed, and where toki falls short, is in
  [evidence and limits](https://redazzo.github.io/toki/evidence/).

The [site](https://redazzo.github.io/toki/) has the full guide, starting with
[getting started](https://redazzo.github.io/toki/getting-started/).

## Quick start

It needs Linux or another POSIX system (not Windows), [uv](https://docs.astral.sh/uv/) and
git. The install script asks where the embedding model should run and looks for an NVIDIA
card, then installs only what that needs: about 5.5 GB of disk on Linux for a local model
with the card, about 1.1 GB without one, about 130 MB for a hosted model only. A local
model's weights, about 1.2 GB, download on the first check.

```bash
curl -LsSf https://raw.githubusercontent.com/redazzo/toki/main/install.sh | sh
cd path/to/repo
toki setup     # writes .toki/config.toml and the section that makes coding sessions run the check
toki sweep     # the copies already there
toki check     # the work on your branch
```

## Status

toki is young, used so far on a handful of repositories. Phase 0 (prototype
and benchmark) is complete
([phase 0 record](./docs/records/2026/2026-11-21-phase-0-prototype-and-benchmark/README.md)),
and next is phase 1, the report-only rollout. Open work is in the
[backlog](./docs/backlog.md). The design is in
[the spec](./docs/specifications/toki-diff-driven-similar-function-detection.md), the
principles behind it in [docs/principles.md](./docs/principles.md), how the parts fit in
[docs/reference/architecture.md](./docs/reference/architecture.md), and the experiment
harness in [experiments/](./experiments/README.md). toki was first built for the Yotamake
harness, which this repository is still developed with.

Bug reports and pull requests are welcome: see [CONTRIBUTING.md](./CONTRIBUTING.md), and
[SECURITY.md](./SECURITY.md) for a security problem.

## Setup

To use toki, install it as a tool; no checkout is needed. It takes one command. What a
machine needs, the script's options for an install nobody answers, the upgrade and the
removal are in [docs/guides/installing-toki.md](./docs/guides/installing-toki.md):

```bash
curl -LsSf https://raw.githubusercontent.com/redazzo/toki/main/install.sh | sh
```

To work on toki, use a checkout. It needs Python 3.12+, [uv](https://docs.astral.sh/uv/) and a POSIX system (not Windows), with
toki's home (`--home`) on a file system that supports `flock`.

```bash
uv sync          # install dependencies into .venv
scripts/check    # the one gate: lint, format, types, tests, docs
```

A local embedding model runs on torch and transformers, the package's `local` extra. In a
checkout `uv sync` installs them, through the `models` dependency group that `dev` includes:
most of about 5.5 GB on Linux, as torch's default Linux build bundles CUDA. The model weights download to the Hugging Face cache
(`~/.cache/huggingface`) on first use; the GPU is used when torch sees CUDA. The tests
marked `models` load a real model: each is skipped unless that model's weights are already
in the cache, so a test run never downloads one.
A config can instead name any service with OpenAI's embeddings API, such as OpenRouter, by
`embedding_url` and `embedding_key_env`: it costs money per token and sends your code to
that service, which every run names as it starts (ADR-0034;
[configuration reference](docs/reference/configuration.md#hosted-embedders)).

toki itself calls no other model. Only the experiments' `experiments/llm.py` sends code to
Claude, through the `claude` CLI or the Anthropic API (`ANTHROPIC_API_KEY`, else
`CLAUDE_API_KEY`); the `anthropic` package is in the `dev` group for it. The checks need no
key. A test that calls a paid service is marked `live` and runs only with `TOKI_LIVE=1`
(`TOKI_LIVE=1 uv run pytest -m live`); none does today.

## Usage

Run toki inside a git repository, or name one with `-C PATH`. The commands below are the
[installed tool](./docs/guides/installing-toki.md)'s; from a checkout of toki, after
`uv sync`, put `uv run` in front of each. `toki` with no command prints a short start guide,
and each command's `--help` ends with examples and its exit codes.

```bash
toki setup                          # once per repository: write .toki/config.toml and the toki section
toki status                         # what is set up, and the fix for what is not
toki check                          # check the work on your branch, committed or not
toki check --commits HEAD~1..HEAD   # check the last commit against the one before it
toki answer <finding> copy          # record your own answer to a finding (optional)
toki history                        # count the answers over the saved runs
toki sweep                          # report copies and near copies across HEAD
```

The everyday commands:

- `toki setup` finds the main branch and the source folders, then offers to write
  `.toki/config.toml`, the short section of `CLAUDE.md` or `AGENTS.md` that makes the
  repository's coding sessions run `toki check`, and, with `CLAUDE.md`, two Claude Code
  skills, `toki-check` for that check and `toki` for the other commands and the sweep
  (`--no-skill` leaves both out); it writes each only after a yes (or `--yes`), and never
  commits: commit the files it wrote, so every clone has them.
- `toki status` reports the repository, main branch, config, home, indexes and
  model weights, each problem with its fix. It calls no model.
- `toki check` checks the work on your branch, committed or not (or, with `--commits A..B`,
  commit B against commit A), against the commit where the branch left the main branch. It
  makes that commit's index first when there is none, prints the findings (each with `proof`
  or its cosine and embedding model, and both sides' places) and saves the run in the
  repository's own folder in toki's home, the folder outside the repository where toki keeps
  indexes and saved runs (`--home`, else `TOKI_HOME`, else `$XDG_DATA_HOME/toki`, else
  `~/.local/share/toki`). Saved runs are kept until you delete them; how the home grows, and
  how to remove toki from a repository or wholly, are in [checking a
  diff](./docs/guides/checking-a-diff.md#what-a-run-saves) and [installing
  toki](./docs/guides/installing-toki.md#undo-it). When it shows a finding it ends with the
  rules, how the coding agent decides, acts on and records each one. toki itself is
  report-only: if it errors or runs out of time it still exits 0, and prints what it was
  doing, the reason and the fix.
- `toki answer` records the coding agent's or your answer to a finding in its saved run;
  `toki history` counts those answers over the runs.
- `toki sweep` lists the copies and near copies already in a whole commit, report-only
  ([ADR-0037](./docs/decisions/0037-a-report-only-sweep-lists-copy-groups-for-a-reader-to-decide.md)). It
  judges nothing, lists every group with its cosines and prints a text summary; the
  ranked group report goes to `--out FILE` or, with `--json`, to stdout. A repository can
  declare deliberate copies for it to leave out in `.toki/sweep.toml`.

The low-level commands: `toki index` makes or reuses a commit's index (`--rebuild` replaces
a damaged one), and `toki instructions` prints the section `toki setup` adds (with `--decide`,
the rules `toki check` prints after its findings). Every command but `toki instructions`
prints text by default and one JSON document with `--json`.

`check` and `sweep` call no model but the embedding model, which runs locally under the shipped
configs, so no code leaves the machine. Without `--config` a command runs under the
repository's `.toki/config.toml`, else under `v6`: TypeScript and Python settings, hash
proof on, an instruction for the embedding model, and no judge (or, where toki is installed
with the CPU-only torch, under `v6-cpu`: the same with a smaller embedding model that takes
no instruction). `--config` takes the name
of a config the package ships (`v0` to `v6` and `v6-cpu`, in `src/toki/configs/`; an older one's judge
keys are ignored with a warning;
[versions](./docs/reference/configuration.md#versions)) or the path of a TOML file.

Where each subject is described:

- step by step, with troubleshooting: [checking a diff](./docs/guides/checking-a-diff.md) and
  [running a sweep](./docs/guides/running-a-sweep.md);
- the commands, their output and exit codes (each command's `--help` lists its own):
  [the pipeline reference](./docs/reference/diff-check-pipeline.md#composition-pipelinepy-and-clipy);
  the findings document and the sweep report: its
  [findings schema](./docs/reference/diff-check-pipeline.md#findings-schema);
- the config fields, the file format and the repository's own config:
  [docs/reference/configuration.md](./docs/reference/configuration.md).

## License

toki is released under the [MIT License](./LICENSE). The third-party code quoted in
`experiments/datasets/` keeps its own licences
([experiments/README.md](./experiments/README.md#datasets)).
