# toki

Diff-driven similar-function detection: after a coding agent writes
code, toki finds functions and fragments in the diff that duplicate existing code, and
returns findings of fact (a proof of copying, or a cosine and the model that gave it, and
where both sides are) that the agent decides. It is a tool of its own, run in any
repository by a harness or a single coding session; it was first built for the Yotamake
harness, which this repository is still developed with. The design is in
[the spec](./docs/specifications/toki-diff-driven-similar-function-detection.md); how to work in this
repository is in [CLAUDE.md](./CLAUDE.md).

Status: phase 0 (prototype and benchmark) is complete. The stages, their adapters and
the command line (`toki setup`, `status`, `check`, `answer`, `history`, `sweep`, `index`,
`instructions`) are built, and
`src/toki/configs/v1.toml` is the phase-1 (report-only) configuration phase 0's experiments chose
([phase 0 record](./docs/records/2026/2026-11-21-phase-0-prototype-and-benchmark/README.md)).
Hash proof came after it
([ADR-0036](./docs/decisions/0036-copies-are-proven-by-normalised-hash-and-search-has-no-statement-windows.md)), and the LLM judge
that classified each pair was removed: a finding states facts
([ADR-0035](./docs/decisions/0035-findings-are-facts-and-the-caller-decides-each-one.md)), and
the agent decides it and acts on it without asking
([ADR-0044](./docs/decisions/0044-the-driving-model-decides-and-acts-on-findings-without-asking.md)).
`src/toki/configs/v6.toml` is the configuration to run.
A report-only trial on one repository has run ahead of phase 1
([first-use record](./docs/records/2026/2026-11-25-first-use-with-yotamake.md)).
The design principles behind it are in [docs/principles.md](./docs/principles.md).
How the parts fit is in [docs/reference/architecture.md](./docs/reference/architecture.md);
the experiment harness is in [experiments/](./experiments/README.md).

## Setup

To use toki, install it as a tool; no checkout is needed. It takes one command and about 5.5 GB
of disk on Linux. What a machine needs, the upgrade and the removal are in
[docs/guides/installing-toki.md](./docs/guides/installing-toki.md):

```bash
uv tool install git+https://github.com/redazzo/toki
```

To work on toki, use a checkout. It needs Python 3.12+, [uv](https://docs.astral.sh/uv/) and a POSIX system (not Windows), with
toki's home (`--home`) on a file system that supports `flock`.

```bash
uv sync          # install dependencies into .venv
scripts/check    # the one gate: lint, format, types, tests, docs
```

The embedding model runs on torch and transformers. Both are core dependencies, so
`uv sync` installs them: most of the 5.5 GB above, as torch's default Linux build bundles
CUDA. (The
`models` dependency group is empty and kept only so `uv sync --group models`, as older notes
give it, still works.) The model weights download to the Hugging Face cache
(`~/.cache/huggingface`) on first use; the GPU is used when torch sees CUDA. The tests
marked `models` load a real model: each is skipped unless that model's weights are already
in the cache, so a test run never downloads one.
`embedding_model = "voyage-code-3"` embeds through the Voyage AI API instead: it reads
`VOYAGE_API_KEY`, costs money per token, and sends your code to Voyage, which every run names
as it starts (ADR-0034). So does any service with OpenAI's
embeddings API, such as OpenRouter, named by `embedding_url` and `embedding_key_env`
([configuration reference](docs/reference/configuration.md#hosted-embedders)).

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
proof on, an instruction for the embedding model, and no judge. `--config` takes the name
of a config the package ships (`v0` to `v6`, in `src/toki/configs/`; an older one's judge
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
