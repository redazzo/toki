# Configuration

toki reads one versioned configuration per run. Most repositories need only the few lines
`toki setup` writes.

## Shipped configs

| Name | What it is |
|---|---|
| `v6` | The default, for TypeScript and Python alike: `v5` without the judge's settings. A check and a sweep make no model call but the local embedder's. |
| `v5` | `v4` with narrower exclusions for build output and migrations, so a package named `build` or a framework's own migration code is checked. |
| `v4` | `v3` plus a task instruction the embedding model reads in front of every piece of code. |
| `v3` | `v2` plus Python's exclusions (tests, stubs, migrations). |
| `v2` | `v1` plus [proven copies](how-it-works.md#proven-copies). |
| `v1` | The report-only configuration chosen by toki's benchmark experiments. |
| `v0` | The prototype's defaults. |

`v0` to `v5` were made while toki still had a judge; they still load, and the judge's
settings in them are ignored. A command uses the repository's `.toki/config.toml` if it has
one, else `v6`. `--config` picks another: a shipped name (`--config v5`) or the path of a
TOML file.

## The repository's own config

`toki setup` writes `.toki/config.toml` at the top of the repository. It names the shipped
config it builds on and sets a few keys on top:

```toml
extends = "v6"
source_roots = ["lib", "packages"]

[repository]
main = "develop"
```

Under a shipped config, the file may set only the keys that can't make a stored index
wrong:

| Key | What it sets |
|---|---|
| `source_roots` | The source folders. A file's module is the folder under one of these. |
| `time_budget_s` | How long one check may take, in seconds. |

The `[repository]` table's one key, `main`, names the main branch, so you don't have to
pass `--main` each time.

A file written for an older toki may still set the judge's keys (`judge_backend`,
`sweep_judge_budget` and the others). They are ignored, and the command prints one warning
naming them; delete the lines to silence it.

## Changing anything else

Every other setting changes what toki indexes or finds, so it needs a version of its own.
Give the file its own `version`, and it gets its own index:

```toml
extends = "v6"
version = "v6-shop"
exclude_globs = ["**/*.test.*", "**/examples/**"]
```

This rule keeps results traceable: every run records the config version it was made
under, and two different sets of settings never share a version.

An unknown key, a wrong type or a value out of range is refused with a message that names
the key and what it accepts, including the near spelling of a mistyped key.

Every field, its default and what it does is in the
[configuration reference](https://github.com/redazzo/toki/blob/main/docs/reference/configuration.md).
