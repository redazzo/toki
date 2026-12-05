# toki

Diff-driven similar-function detection: after a coding agent writes
code, toki finds functions and fragments in the diff that duplicate existing code, and
returns structured findings the agent can act on. It is a tool of its own, run in any
repository by a harness or a single coding session; it was first built for the Yotamake
harness, which this repository is still developed with. The design is in
[the spec](./docs/specifications/toki-diff-driven-similar-function-detection.md); how to work in this
repository is in [CLAUDE.md](./CLAUDE.md).

Status: phase 0 (prototype and benchmark) is complete. All eight stages, their adapters and
the `toki index`, `toki check` and `toki sweep` commands are built, and
`src/toki/configs/v1.toml` is the phase-1 (report-only) configuration phase 0's experiments chose
([phase 0 record](./docs/records/2026/2026-11-21-phase-0-prototype-and-benchmark/README.md)).
`src/toki/configs/v2.toml` is v1 with hash proof on
([ADR-0017](./docs/decisions/0017-prove-copies-by-normalised-hash.md)), and is the
configuration to run.
A report-only trial on one repository has run ahead of phase 1
([first-use record](./docs/records/2026/2026-11-25-first-use-with-yotamake.md)).
How the parts fit is in [docs/reference/architecture.md](./docs/reference/architecture.md);
the experiment harness is in [experiments/](./experiments/README.md).

## Setup

To use toki, install it as a tool; no checkout is needed. It takes one command, access to
this private repository, and about 5.5 GB of disk on Linux. What a machine needs, the
upgrade and the removal are in
[docs/guides/installing-toki.md](./docs/guides/installing-toki.md):

```bash
uv tool install git+https://github.com/redazzo/toki
```

To work on toki, use a checkout. It needs Python 3.12+, [uv](https://docs.astral.sh/uv/) and a POSIX system (not Windows), with
`--data` on a file system that supports `flock`.

```bash
uv sync          # install dependencies into .venv
scripts/check    # the one gate: lint, format, types, tests, docs
```

The embedding model runs on torch and transformers. Both are core dependencies, so
`uv sync` installs them: about 5 GB on Linux, where torch's default build bundles CUDA. (The
`models` dependency group is empty and kept only so `uv sync --group models`, as older notes
give it, still works.) The model weights download to the Hugging Face cache
(`~/.cache/huggingface`) on first use; the GPU is used when torch sees CUDA. The tests
marked `models` load a real model: each is skipped unless that model's weights are already
in the cache, so a test run never downloads one.
`embedding_model = "voyage-code-3"` embeds through the Voyage AI API instead: it reads
`VOYAGE_API_KEY`, costs money per token, and is cleared for public code only (ADR-0005).

The LLM judge calls Claude through the Anthropic API and reads its key from
`ANTHROPIC_API_KEY`, or from `CLAUDE_API_KEY` when that is not set. With
`judge_backend = "cli"` in the config it calls the `claude` CLI instead, on your Claude
subscription, and needs no key. The checks need no key:
the one test marked `live` calls the paid API, so it is skipped unless you opt in with
`TOKI_LIVE=1` and a key is set (`TOKI_LIVE=1 uv run pytest -m live`). No `-m`
expression alone runs it.

## Usage

Index a repository at the commit a check will diff from, then check a diff against it (step
by step, with troubleshooting: [docs/guides/checking-a-diff.md](./docs/guides/checking-a-diff.md)).
The commands below run from a checkout, after `uv sync`; with the
[installed tool](./docs/guides/installing-toki.md), leave out `uv run`:

```bash
uv run toki index path/to/repo --rev main --data .toki --config v2
uv run toki check path/to/repo --base main --head my-branch --data .toki \
    --config v2 --out findings.json
```

To check uncommitted work in one command, run `toki review` in the repository
([guide](./docs/guides/checking-a-diff.md#check-uncommitted-work-in-one-command)). To have a
repository's coding sessions run it, add the instruction `toki instructions` prints to its
`CLAUDE.md` or `AGENTS.md`
([guide](./docs/guides/checking-a-diff.md#add-the-check-to-a-repository)).

`--data` is a directory holding the indexes and the store; `check` needs its `--base` commit
indexed there under the same config version. `--config` takes the name of a config the
package ships (`v0`, `v1`, `v2`; the files are in `src/toki/configs/`) or the path of a
versioned TOML config of your own; without it the commands run under `v2`: the phase-1
configuration phase 0's experiments chose (`v1`, which judges through the `claude` CLI) with
hash proof on. The fields and the file format are in [docs/reference/configuration.md](./docs/reference/configuration.md).
`check` writes the findings document (schema in
[docs/reference/diff-check-pipeline.md](./docs/reference/diff-check-pipeline.md#findings-schema))
to `--out`, or to stdout. It calls the judge: through the `claude` CLI under v1 and v2, or through the API, with the key,
under v0. If the check errors or runs out of time it fails open: it exits 0
with no findings and `"status": "failed_open"`, prints the reason to stderr and logs a
failure event in the store.

To list the copies and near-copies already in a whole repository, report-only, index the
commit and run `toki sweep` on it
([ADR-0015](./docs/decisions/0015-report-only-sweep-for-copies-and-near-copies.md); step by
step: [docs/guides/running-a-sweep.md](./docs/guides/running-a-sweep.md)):

```bash
uv run toki sweep path/to/repo --rev main --data .toki --config v2 \
    --out sweep.json
```

It judges at most `sweep_judge_budget` pairs (300 by default) and writes a ranked group
report (schema in
[docs/reference/diff-check-pipeline.md](./docs/reference/diff-check-pipeline.md#the-sweep-report)).
A repository can declare deliberate copies for it to leave out in `.toki/sweep.toml`.
