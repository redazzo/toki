# yotadiff

Diff-driven similar-function detection for the Yotamake harness: after a coding agent writes
code, yotadiff finds functions and fragments in the diff that duplicate existing code, and
returns structured findings the agent can act on. The design is in
[the spec](./docs/specifications/Yotamake-Diff-Driven-Similar-Function-Detection.md); how to work in this
repository is in [CLAUDE.md](./CLAUDE.md).

Status: phase 0 (prototype and benchmark) is complete. All eight stages, their adapters and
the `yotadiff index`, `yotadiff check` and `yotadiff sweep` commands are built, and
`config/v1.toml` is the phase-1 (report-only) configuration phase 0's experiments chose
([phase 0 record](./docs/records/2026/2026-11-21-phase-0-prototype-and-benchmark/README.md)).
`config/v2.toml` is v1 with hash proof on
([ADR-0017](./docs/decisions/0017-prove-copies-by-normalised-hash.md)), and is the
configuration to run.
A report-only trial on one repository has run ahead of phase 1
([first-use record](./docs/records/2026/2026-11-25-first-use-with-yotamake.md)).
How the parts fit is in [docs/reference/architecture.md](./docs/reference/architecture.md);
the experiment harness is in [experiments/](./experiments/README.md).

## Setup

Needs Python 3.12+, [uv](https://docs.astral.sh/uv/) and a POSIX system (not Windows), with
`--data` on a file system that supports `flock`.

```bash
uv sync          # install dependencies into .venv
scripts/check    # the one gate: lint, format, types, tests, docs
```

The embedding model needs the optional `models` group (torch and transformers, a few GB):
`uv sync --group models`. Without it the package and the checks still run, and the tests
marked `models` are skipped. A plain `uv sync` removes the group again. The model weights
download to the Hugging Face cache (`~/.cache/huggingface`) on first use; the GPU is used
when torch sees CUDA.
`embedding_model = "voyage-code-3"` embeds through the Voyage AI API instead: it reads
`VOYAGE_API_KEY`, costs money per token, and is cleared for public code only (ADR-0005).

The LLM judge calls Claude through the Anthropic API and reads its key from
`ANTHROPIC_API_KEY`, or from `CLAUDE_API_KEY` when that is not set. With
`judge_backend = "cli"` in the config it calls the `claude` CLI instead, on your Claude
subscription, and needs no key. The checks need no key:
the one test marked `live` calls the paid API, so it is skipped unless you opt in with
`YOTADIFF_LIVE=1` and a key is set (`YOTADIFF_LIVE=1 uv run pytest -m live`). No `-m`
expression alone runs it.

## Usage

Index a repository at the commit a check will diff from, then check a diff against it (step
by step, with troubleshooting: [docs/guides/checking-a-diff.md](./docs/guides/checking-a-diff.md)):

```bash
uv sync --group models   # the embedding model
uv run yotadiff index path/to/repo --rev main --data .yotadiff --config config/v2.toml
uv run yotadiff check path/to/repo --base main --head my-branch --data .yotadiff \
    --config config/v2.toml --out findings.json
```

To check uncommitted work in one command, run `scripts/review.py`
([guide](./docs/guides/checking-a-diff.md#check-uncommitted-work-in-one-command)).

`--data` is a directory holding the indexes and the store; `check` needs its `--base` commit
indexed there under the same config version. `--config FILE` takes a versioned TOML
config; without it both use the prototype defaults, `config/v0.toml`. Use
`--config config/v2.toml`: the phase-1 configuration phase 0's experiments chose
(`config/v1.toml`, which judges through the `claude` CLI) with hash proof on. The fields and the
file format are in [docs/reference/configuration.md](./docs/reference/configuration.md).
`check` writes the findings document (schema in
[docs/reference/diff-check-pipeline.md](./docs/reference/diff-check-pipeline.md#findings-schema))
to `--out`, or to stdout. It calls the judge: through the `claude` CLI under v1 and v2, or through the API, with the key,
under v0. If the check errors or runs out of time it fails open: it exits 0
with no findings and `"status": "failed_open"`, prints the reason to stderr and logs a
failure event in the store.

To list the copies and near-copies already in a whole repository, report-only, index the
commit and run `yotadiff sweep` on it
([ADR-0015](./docs/decisions/0015-report-only-sweep-for-copies-and-near-copies.md); step by
step: [docs/guides/running-a-sweep.md](./docs/guides/running-a-sweep.md)):

```bash
uv run yotadiff sweep path/to/repo --rev main --data .yotadiff --config config/v2.toml \
    --out sweep.json
```

It judges at most `sweep_judge_budget` pairs (300 by default) and writes a ranked group
report (schema in
[docs/reference/diff-check-pipeline.md](./docs/reference/diff-check-pipeline.md#the-sweep-report)).
A repository can declare deliberate copies for it to leave out in `.yotadiff/sweep.toml`.
