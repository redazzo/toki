# yotadiff

Diff-driven similar-function detection for the Yotamake harness: after a coding agent writes
code, yotadiff finds functions and fragments in the diff that duplicate existing code, and
returns structured findings the agent can act on. The design is in
[the spec](./Yotamake-Diff-Driven-Similar-Function-Detection.md); how to work in this
repository is in [CLAUDE.md](./CLAUDE.md).

Status: phase 0 (prototype and benchmark). The package is scaffolded; no stage is built yet.

## Setup

Needs Python 3.12+ and [uv](https://docs.astral.sh/uv/).

```bash
uv sync          # install dependencies into .venv
scripts/check    # the one gate: lint, format, types, tests, docs
```
