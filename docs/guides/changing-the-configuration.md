---
kind: guide
status: current
updated: 2026-12-06
---

# Change a setting: cut a new config version

This guide changes a setting that affects the check's output (a threshold, the embedding
model, the judge's prompt, …) by cutting a new config version, and moves an index onto it.
Use it whenever a production setting changes. Every field and the TOML format are in the
[configuration reference](../reference/configuration.md), and what a version keys is in its
[Versions](../reference/configuration.md#versions) section. This guide gives only the steps.

## Only for one repository? Use its own config

To change a setting for one repository rather than for every one, give that repository a
`.toki/config.toml` at its top instead of cutting a shipped version. Every command run inside
it uses that file when no `--config` is given:

```toml
extends = "v2"
source_roots = ["lib", "packages"]
```

Under the shipped version it may set only `source_roots`, `judge_backend`, `time_budget_s`
and `sweep_judge_budget`. Any other key needs a `version` of its own in the file (such as
`version = "v2-shop"`), which then builds its own index and starts its own verdict cache.
The [configuration reference](../reference/configuration.md#the-repositorys-own-config) gives
the rules and why. Check it took with `toki history`: its first line names the config and,
when the file changes a value, `with overrides` and their id. The rest of this guide is for
a new shipped version.

## Before you start

- The experiment entry that justifies the change, under `experiments/logs/`. A production
  setting must trace back to the experiment that chose it (CLAUDE.md, Conventions). No entry
  yet: run the experiment first ([Running an experiment](./running-an-experiment.md)).
- A branch cut from `main` (CLAUDE.md, Branching and releases).

## Steps

### 1. Copy the current version

```bash
cp src/toki/configs/v2.toml src/toki/configs/v3.toml
```

Never edit a version that has been used: its transform and index are keyed by its name, and
its verdict cache by its name and the judge settings, so a changed value under the same name
mixes two configurations' results (N4).
`src/toki/configs/v0.toml` mirrors the code's defaults and stays as it is.

### 2. Set `version` and the new value

Set `version = "v3"`, change the setting, and rewrite its comment to cite the experiment
entry that chose the value, as every setting in `v1.toml` and `v2.toml` does. Update the
header comment's list of entries.

The file is found by its name once it is in `src/toki/configs/`: `--config v3`.

### 3. Add a test that pins it

`tests/test_cli.py` pins `v1.toml` and `v2.toml` field by field against a `Config`. Add the
same for the new file, so a later edit that changes a value fails a test. Add the new name to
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

A new version needs its own index, because the transform is fitted per version and `check`
uses only an index of its own version. A data directory can hold both; a new one, as here, is
easier to delete.

```bash
uv run toki index path/to/repo --rev main --data .toki/myrepo-v3 --config v3
```

The first build fits and stores the new version's transform. The verdict cache starts empty
under the new version, so the first checks make every judge call afresh. To move a data
directory that checks already use, follow [Upgrading toki](./upgrading-toki.md) instead.

## Check it worked

```bash
uv run toki check path/to/repo --base main --head my-branch \
  --data .toki/myrepo-v3 --config v3 --out findings.json
jq '.status, .config_version' findings.json
```

Expect `"ok"` and `"v3"`.

## Undo it

Delete the new file and its data directory, and go back to the old version's `--config` and
`--data`. Nothing of the old version was changed.

## Troubleshooting

### "no index of --base … under config 'v3'; …"

The base was not indexed under the new version in this data directory. The message lists what
is there; often it is the old version's directory. Use the new one (step 6).

### `toki: bad config: …` and exit code 2

A key is misspelt, has the wrong type, or is out of range, or a repository's
`.toki/config.toml` sets a key that needs a version of its own. The message names the file,
the key and what is accepted; the rules are in
[The TOML file](../reference/configuration.md#the-toml-file).

### Suppressed pairs come back after the change

Suppression entries keep the vectors of the version that wrote them, so a new version cannot
compare against them ([backlog](../backlog.md#re-base-suppression-entries-across-config-versions-and-rethink-drift)).
No command writes suppression entries yet, so this matters only once one does.

## Related docs

- [Configuration](../reference/configuration.md) — every field, its default and the stage
  that reads it
- [Checking a diff](./checking-a-diff.md) — running the check
- [Running an experiment](./running-an-experiment.md) — producing the evidence for a setting
