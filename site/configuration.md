# Configuration

toki reads one versioned configuration per run, and every run records the version under which
it was made. Most repositories need only the few lines that `toki setup` writes.

## Shipped configurations

| Name | What it is |
|---|---|
| `v6` | The default, for TypeScript and Python alike: `v5` without the judge's settings, with the search cut at 0.70. A check or a sweep makes no model call other than the local embedder's. |
| `v5` | `v4` with narrower exclusions for build output and migrations, so that a package named `build`, or a framework's own migration code, is checked. |
| `v4` | `v3` plus an instruction that the embedding model reads in front of every piece of code. |
| `v3` | `v2` plus Python's exclusions (tests, stubs, migrations). |
| `v2` | `v1` plus [proven copies](how-it-works.md#proven-copies). |
| `v1` | The report-only configuration chosen by toki's benchmark experiments. |
| `v0` | The prototype's defaults. |

Every setting in `v6` cites the logged experiment that chose it, or records that no experiment
tested it. `v0` to `v5` were made while toki still had a judge; they still load, and the
judge's settings in them are ignored. A command uses the repository's `.toki/config.toml` if it
has one, and `v6` otherwise. `--config` selects another: a shipped name (`--config v5`) or the
path of a TOML file.

## The repository's own configuration

`toki setup` writes `.toki/config.toml` at the top of the repository. It names the shipped
configuration on which it builds, and sets a few keys on top:

```toml
extends = "v6"
source_roots = ["lib", "packages"]

[repository]
main = "develop"
```

Under a shipped configuration, the file may set only the keys that cannot make a stored index
wrong:

| Key | What it sets |
|---|---|
| `source_roots` | The source folders, `["src"]` by default; a root may have several segments, such as `src/toki`. A file's module is the folder under one of them, and a sweep covers only the code under them. |
| `time_budget_s` | How long one check may take, in seconds. |

The `[repository]` table's one key, `main`, names the main branch, so that `--main` need not be
passed each time.

A file written for an older toki may still set the judge's keys (`judge_backend`,
`sweep_judge_budget` and the others). They are ignored, and the command prints one warning
that names them; delete the lines to silence it.

## Changing anything else

Every other setting changes what toki indexes or finds, so it needs a version of its own. Give
the file its own `version`, and it receives its own index:

```toml
extends = "v6"
version = "v6-shop"
exclude_globs = [
  # ... every glob of v6's exclude_globs, copied from src/toki/configs/v6.toml ...
  "**/examples/**",
]
```

This rule keeps results traceable: two different sets of settings never share a version, so a
saved run can always be traced to the settings that produced it.

A list such as `exclude_globs` replaces the shipped list rather than adding to it, so copy the
shipped globs you want to keep: a list of only your own globs would index tests, vendored and
built code again.

An unknown key, a value of the wrong type or a value out of range is refused with a message
that names the key and what it accepts, including the nearest spelling of a mistyped key.

The sweep's own settings (a node floor of 20 for copy groups, ten neighbours per unit, and a
near-copy cut of 0.85) are toki's defaults rather than part of `v6`.

Every field, its default and its effect is in the
[configuration reference](https://github.com/redazzo/toki/blob/main/docs/reference/configuration.md).
