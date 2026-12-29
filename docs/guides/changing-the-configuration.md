---
kind: guide
status: current
updated: 2026-12-28
---

# Change a setting: make a new config version

This guide changes a setting that affects the check's output (the cut, the embedding model,
an exclude glob, …). For one repository, its first section is all you need. The rest is for
toki's developers: it makes a new shipped config version and moves an index onto it, and is
used whenever a production setting changes. Every field and the TOML format are in the
[configuration reference](../reference/configuration.md), and what a version keys is in its
[Versions](../reference/configuration.md#versions) section. This guide gives only the steps.

## Only for one repository? Use its own config

To change a setting for one repository rather than for every one, give that repository a
`.toki/config.toml` at its top instead of making a shipped version (`toki setup` writes
one). Every command run inside
it uses that file when no `--config` is given:

```toml
extends = "v6"
source_roots = ["lib", "packages"]
```

Under the shipped version it may set only a few keys that change no index or finding; any
other key needs a `version` of its own in the file (such as `version = "v6-shop"`), which
then makes its own index. The
[configuration reference](../reference/configuration.md#the-repositorys-own-config) lists the
keys and why. Check it took with `toki status`: its `config:` line names the config and the
file it comes from, and a mistake in the file is a problem with its fix. `toki history`
then counts the runs made under it apart from earlier ones: its first line names the config
and, when the file changes a value, `with` and the keys it sets, such as `v6 with
source_roots = ["src"]`. To embed through a hosted
service, for example, give the file its own `version` and the keys listed under
[hosted embedders](../reference/configuration.md#hosted-embedders), which also says what
the service is sent. The rest of this guide is for a new shipped version.

## Before you start

- The experiment entry that justifies the change, under `experiments/logs/`. A production
  setting must trace back to the experiment that chose it (CLAUDE.md, Conventions). No entry
  yet: run the experiment first ([Running an experiment](./running-an-experiment.md)).
- A branch cut from `main` (CLAUDE.md, Branching and releases).

## Steps

### 1. Copy the version the change builds on

The newest shipped version, `v6`, which is also the default (`v6-cpu` where toki is installed with the CPU-only torch: `v6` with a smaller
embedding model and its own cut).

```bash
cp src/toki/configs/v6.toml src/toki/configs/v7.toml
```

Never edit a version that has been used: its transform and index are keyed by its name, so
a changed value under the same name mixes two configurations' results (N4). A judge key
(`judge_backend`, `prompt_version`, …) is ignored with a warning in any config: do not add
one ([judge keys](../reference/configuration.md#judge-keys)).
`src/toki/configs/v0.toml` mirrors the code's defaults and stays as it is.

### 2. Set `version` and the new value

Set `version = "v7"`, change the setting, and rewrite its comment to cite the experiment
entry that chose the value, as every setting in the shipped files does. Update the
header comment's list of entries.

The file is found by its name once it is in `src/toki/configs/`: `--config v7`. To make it
the default, change `DEFAULT_CONFIG` in `adapters/files.py`. That leaves a toki installed
with the CPU-only torch on `CPU_CONFIG`, the line below it (`v6-cpu`, ADR-0048): a new version
that changes more than the embedding needs a `-cpu` config cut from it too, with `CPU_CONFIG`
moved to it. The comment `toki setup` writes on top of `CPU_CONFIG` follows `DEFAULT_CONFIG`;
the note `install.sh` prints after a CPU-only install names both configs by hand, so change
it too.

### 3. Add a test that pins it

`tests/test_cli.py` pins `v1.toml` field by field against a `Config`, and each later file
as the one before it plus its changes. Add the same for the new file, so a later edit that
changes a value fails a test. Add the new name to
the list of shipped versions the same module checks.

### 4. Update the docs

In the [configuration reference](../reference/configuration.md), say what the new version
holds in **Versions**, and fix **Known gaps** if the change closes one. If the change
settles a backlog entry, delete the entry.

### 5. Run the checks

```bash
scripts/check
```

Every line should read `PASS`.

### 6. Index under the new version

A new version needs its own index, because the transform is fitted per version and a check
uses only an index of its own version. In a repository to try it on:

```bash
cd path/to/repo
toki index --rev main --config v7
```

It builds the index beside the old version's, under the repository's directory in the home;
`toki check --config v7` would build it too, on its first run. The first build fits and
stores the new version's transform. A repository whose `.toki/config.toml`
extends the old version moves when you change its `extends`; [Upgrading
toki](./upgrading-toki.md) covers moving a machine onto a newer toki.

## Check it worked

```bash
toki check --config v7
toki history --config v7
```

The check's first line is `toki check: none` or its findings, not `failed`, and the history's
first line names config `v7`, as does the check's `compared with` line. With `--json`, the
check's document has `status` `ok`, and the run's `findings.json` has
`"config_version": "v7"`.

## Undo it

Delete the new file and go back to the old version's `--config`. Nothing of the old version
was changed. The new version's indexes stay in the repository's directory in the home until
you delete it.

## Troubleshooting

### "toki <command>: bad config: …" and exit code 2

A key is misspelt, has the wrong type, or is out of range, or a repository's
`.toki/config.toml` sets a key that needs a version of its own. The message names the file,
the key and what is accepted; the rules are in
[The TOML file](../reference/configuration.md#the-toml-file). `toki check` reports it as a
check that failed while reading the config, and exits 0.

### Suppressed pairs come back after the change

Suppression entries keep the vectors of the version that wrote them, so a new version cannot
compare against them ([backlog](../backlog.md#re-base-suppression-entries-across-config-versions-and-rethink-drift)).
No command writes suppression entries yet, so this matters only once one does.

## Related docs

- [Configuration](../reference/configuration.md) — every field, its default and the stage
  that reads it
- [Checking a diff](./checking-a-diff.md) — running the check
- [Running an experiment](./running-an-experiment.md) — producing the evidence for a setting
