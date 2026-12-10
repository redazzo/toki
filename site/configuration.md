# Configuration

toki reads one versioned configuration per run. Most repositories need only the few lines
`toki setup` writes.

## Shipped configs

| Name | What it is |
|---|---|
| `v5` | `v4` with narrower exclusions for build output and migrations, so a package named `build` or a framework's own migration code is checked. For Python repositories; not the default. |
| `v4` | `v3` plus a task instruction the embedding model reads in front of every piece of code, which leaves the judge fewer pairs to read. `v5` builds on it. |
| `v3` | `v2` plus Python's exclusions (tests, stubs, migrations) and a judge prompt that names no language. Not the default; `v4` builds on it. |
| `v2` | The default: `v1` plus [proven copies](how-it-works.md#proven-copies). |
| `v1` | The report-only configuration chosen by toki's benchmark experiments. |
| `v0` | The prototype's defaults. Judges through the Anthropic API. |

A command uses the repository's `.toki/config.toml` if it has one, else `v2`. `--config`
picks another: a shipped name (`--config v1`) or the path of a TOML file.

## The repository's own config

`toki setup` writes `.toki/config.toml` at the top of the repository. It names the shipped
config it builds on and sets a few keys on top:

```toml
extends = "v2"
source_roots = ["lib", "packages"]

[repository]
main = "develop"
```

Under a shipped config, the file may set only the keys that can't make a stored index or
a cached verdict wrong:

| Key | What it sets |
|---|---|
| `source_roots` | The source folders. A file's module is the folder under one of these, which decides whether a finding stays inside one module. |
| `judge_backend` | How the judge reaches Claude: see [Choosing the judge](#choosing-the-judge). |
| `time_budget_s` | How long one check may take, in seconds. |
| `sweep_judge_budget` | How many pairs one sweep may judge. |

The `[repository]` table's one key, `main`, names the main branch, so you don't have to
pass `--main` each time.

## Changing anything else

Every other setting changes what toki indexes or how it judges, so it needs a version of
its own. Give the file its own `version`, and it gets its own index and its own verdict
cache:

```toml
extends = "v2"
version = "v2-shop"
exclude_globs = ["**/*.test.*", "**/examples/**"]
```

This rule keeps results traceable: every finding records the config version it was made
under, and two different sets of settings never share a version.

An unknown key, a wrong type or a value out of range is refused with a message that names
the key and what it accepts, including the near spelling of a mistyped key.

## Choosing the judge

| `judge_backend` | How it calls Claude | Needs |
|---|---|---|
| `cli` (default) | Runs the `claude` CLI | Claude Code installed and signed in |
| `api` | Calls the Anthropic API | `ANTHROPIC_API_KEY` (or `CLAUDE_API_KEY`) set |

`toki status` reports whether the judge it would use is ready.

Every field, its default and what it does is in the
[configuration reference](https://github.com/redazzo/toki/blob/main/docs/reference/configuration.md).
