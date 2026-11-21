# yotadiff

Diff-driven similar-function detection for the Yotamake harness: after a coding agent writes
code, yotadiff finds functions and fragments in the diff that duplicate existing code, and
returns structured findings the agent can act on. The design is in
[the spec](./docs/specifications/Yotamake-Diff-Driven-Similar-Function-Detection.md); how to work in this
repository is in [CLAUDE.md](./CLAUDE.md). A short explainer of what it does and why is at
[redazzo.github.io/yotadiff](https://redazzo.github.io/yotadiff/) (source in `site/`,
published by `.github/workflows/pages.yml`).

Status: phase 0 (prototype and benchmark). The data model, ports, all eight stages (`map_units`, `prepare`, `embed`, `search`, `suppress`, `align`, `judge`, `merge_emit`), the git adapter, the TypeScript parser adapter, the UniXcoder embedder, the FAISS index, the SQLite store and the Claude judge are built, and wired together by `pipeline.py` behind the `yotadiff index` and `yotadiff check` commands. The experiment harness (target fetcher, seed list, runner, partial-clone set, blind re-implementation set, POJ-104 MAP@R check) is in [experiments/](./experiments/README.md).
How the pipeline fits together is in [docs/reference/diff-check-pipeline.md](./docs/reference/diff-check-pipeline.md).

## Setup

Needs Python 3.12+ and [uv](https://docs.astral.sh/uv/).

```bash
uv sync          # install dependencies into .venv
scripts/check    # the one gate: lint, format, types, tests, docs
```

The embedding model needs the optional `models` group (torch and transformers, a few GB):
`uv sync --group models`. Without it the package and the checks still run, and the tests
marked `models` are skipped. A plain `uv sync` removes the group again. The model weights
download to the Hugging Face cache (`~/.cache/huggingface`) on first use; the GPU is used
when torch sees CUDA.

The LLM judge calls Claude through the Anthropic API and reads its key from
`ANTHROPIC_API_KEY`, or from `CLAUDE_API_KEY` when that is not set. The checks need no key:
the one test marked `live` calls the paid API, so it is skipped unless you opt in with
`YOTADIFF_LIVE=1` and a key is set (`YOTADIFF_LIVE=1 uv run pytest -m live`). No `-m`
expression alone runs it.

## Usage

Index a repository at the commit a check will diff from, then check a diff against it:

```bash
uv sync --group models   # the embedding model
uv run yotadiff index path/to/repo --rev main --data .yotadiff
uv run yotadiff check path/to/repo --base main --head my-branch --data .yotadiff --out findings.json
```

`--data` is a directory holding the index and the store; `check` needs the index built at
its `--base` commit under the same config version. `--config FILE` takes a versioned TOML
config; without it both use the prototype defaults, `config/v0.toml`. The fields and the
file format are in [docs/reference/configuration.md](./docs/reference/configuration.md).
`check` writes the findings document (schema in
[docs/reference/diff-check-pipeline.md](./docs/reference/diff-check-pipeline.md#findings-schema))
to `--out`, or to stdout. It calls the judge, so it needs the API key. If the
check errors or runs out of time it fails open: it exits 0 with no findings and
`"status": "failed_open"`, prints the reason to stderr and logs a failure event in the
store.
