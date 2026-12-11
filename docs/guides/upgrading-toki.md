---
kind: guide
status: current
updated: 2026-12-11
---

# Upgrade toki on a repository in use

This guide moves a machine, and the repositories it checks, onto a newer toki without a
stretch of checks that fail unnoticed. Use it after every upgrade, and once more for each
older toki that a section below names. Installing and reinstalling the tool is in
[Install toki as a tool](./installing-toki.md), cutting a config version in
[Changing the configuration](./changing-the-configuration.md), and the store and how
builds are keyed in the [pipeline reference](../reference/diff-check-pipeline.md#the-sqlite-store).
This guide gives only the steps.

What carries across an upgrade, and what does not:

- **A store of another schema is refused, never migrated.** Delete it when `toki status`
  says so (step 2); the next runs rebuild the index and judge again
  ([the SQLite store](../reference/diff-check-pipeline.md#the-sqlite-store)).
- **An index rebuilds by itself when it must.** An upgrade that changes what an index holds
  makes the first `check` or `sweep` build again, which takes a few minutes; nothing to do
  ([ADR-0022](../decisions/0022-index-builds-on-demand-under-a-lock.md), decision 4).
- **Saved runs are not migrated.** `toki history` counts the runs it can read and names the
  rest in one `skipped:` line.

## Before you start

- The toki you run now. For an installed tool, note `toki --version` and the day you
  installed it; in a checkout, note `git rev-parse HEAD`. The package version changes only
  at a release, so between releases the commit is the version.
- No `toki check`, `sweep` or `index` running on the machine while you upgrade.

## Steps

### 1. Upgrade toki

```bash
uv tool install --reinstall git+https://github.com/redazzo/toki
```

In a checkout of toki instead: `git pull`, then `uv sync`. If the old toki is listed under
the sections below, follow them as well.

### 2. Run `toki status` in each repository

```bash
cd path/to/repo
toki status
```

It changes nothing. Its first line says `ready`, or how many problems to fix first; each
problem ends with its fix. After an upgrade, look for these:

- **A refused store.** The `index` item quotes the refusal: `… is a toki store of schema …,
  and this toki reads only schema …`, what deleting it loses, and the `rm -f` command that
  deletes it with its `-wal` and `-shm` files. To keep a way back, move the three files
  aside instead (`mv`), and delete them once the new toki is settled.
- **A bad config.** A repository's `.toki/config.toml`, or a config named with `--config`,
  that the new toki reads differently. The message names the file, the key and what is
  accepted ([the TOML file](../reference/configuration.md#the-toml-file)).

### 3. Take the new instructions

A newer toki may change the section that makes a repository's coding sessions run the
check. In each repository you set up:

```bash
toki setup
```

It replaces the toki section of `CLAUDE.md` or `AGENTS.md` with the current one (or says the
file already holds it) and keeps an existing `.toki/config.toml`. Review and commit the
change yourself.

### 4. Run one check

```bash
toki check
```

When the store was deleted, or the build key changed, it first builds the base's index
again, which takes a few minutes. The verdict cache starts empty in a new store, so the
first checks make every judge call afresh, and a check that used to be mostly cached may run
out of `time_budget_s`; verdicts judged before that are kept, so a check or two recovers.
The same holds once after an upgrade to a toki whose verdict key changed, as it did after
`v0.4.0` when each unit's file and symbol joined it: the old verdicts stay in the store but
are not found. Since then a verdict is also judged afresh after a unit moves to another
file or is renamed, or after a block is added or removed above a sub-block in its function
([pipeline reference](../reference/diff-check-pipeline.md), stage 5).

## Check it worked

`toki status` starts `toki status: ready`, and `toki check` prints `none` or its findings as
its first line, not `failed` or `not checked`.

## Undo it

Reinstall the old toki
(`uv tool install --reinstall git+https://github.com/redazzo/toki@<old tag or commit>`; in a
checkout, `git checkout <old commit>`, then `uv sync`). The store the new toki made has its
schema, so the old one refuses it: delete it, as `toki status` says, and move back the files
you moved aside in step 2. Checks run since the upgrade lose their cached verdicts and
events.

## Across the command-line redesign

On 2026-12-06 the commands were redesigned for everyday use
([ADR-0021](../decisions/0021-command-line-for-everyday-use.md),
[ADR-0022](../decisions/0022-index-builds-on-demand-under-a-lock.md)). Coming from a toki
before it:

- **`toki review` is now `toki check`**, and `toki review --tally` is `toki history`. The
  old command prints that and exits 2, so a coding session whose instructions still name it
  is not checked: run `toki setup` in each repository (step 3).
- **No command takes a data directory or the repository as an argument.** `--data`,
  `index`'s and `sweep`'s repository argument and `index --if-missing` are gone. Every
  command works on the repository it runs in, or the one `-C PATH` names, and keeps its data
  under the home ([What a run saves](./checking-a-diff.md#what-a-run-saves)). Reuse is the
  default; `toki index --rebuild` forces a build.
- **`toki check --base A --head B --data DIR --out FILE` is now
  `toki check --commits A..B`**, and the findings go into the run folder it saves. `check`
  and `sweep` build the index they need, so `toki index` before them is not needed.
- **Exit code 3 is gone.** A commit with nothing to index is reported and exits 0.
- **Output is text.** Every command prints readable text; `--json` prints one JSON
  document, its outcome in `status`.
- **The store is refused.** The store a toki before the redesign made, under
  `~/.local/share/toki/<repo>-<hash>/data/` or a data directory of your own, has an older
  schema: delete it as step 2 says. A data directory you named with `--data` is no longer
  read at all; delete it too. Runs saved by `toki review` are not migrated.

## Across the move to an installed tool

On 2026-12-05 toki became a tool of its own
([record](../records/2026/2026-12-05-toki-stand-alone.md)). Coming from a toki before it:

- **The config files moved** from `config/vN.toml` into the package. Pass `--config vN`
  instead of a path to them, or leave `--config` out: the default is the repository's
  `.toki/config.toml`, else `v2`. The experiment logs keep the old paths as they were run.
- **`scripts/review.py` is gone.** Replace a repository's instruction that names it with
  `toki setup` (step 3).

## Across the rename to toki

The project was called yotadiff until 2026-12-05
([ADR-0018](../decisions/0018-rename-yotadiff-to-toki.md)). The old names are no longer
read, and nothing says so: a sweep or a module map ignores its old file. Coming from
yotadiff, with nothing running:

1. In each target repository that has one, `git mv .yotadiff .toki` (for `modules.toml` and
   `sweep.toml`).
2. Set `TOKI_LIVE=1` wherever `YOTADIFF_LIVE=1` was set.
3. Delete the old data home, `~/.local/share/yotadiff`: its stores have an older schema, so
   toki would refuse them, and its runs are not counted.

## Troubleshooting

### "… is a toki store of schema …, and this toki reads only schema …"

The store was made by another version of toki, older or newer. Delete it with the command
the message gives (step 2), or go back to the toki that made it (Undo it).

### "toki: `toki review` is now `toki check`, …"

A command or a repository's instructions still name `toki review`. Run `toki check` (or
`toki history` for `--tally`), and `toki setup` in the repository to replace its section.

### "toki <command>: bad config: …"

A config the new toki reads differently. Fix the key the message names, or name another
config with `--config`.

### "toki: error: unrecognized arguments: …"

A command line from before the redesign: `--data`, `--if-missing`, `--base`, `--head` or a
repository argument. It exits 2. Use the commands in
[Across the command-line redesign](#across-the-command-line-redesign).

## Related docs

- [Install toki as a tool](./installing-toki.md) — installing and upgrading the command
- [Checking a diff](./checking-a-diff.md) — `toki check`, `toki history` and `toki setup`
- [Changing the configuration](./changing-the-configuration.md) — cutting a new config
  version
- [Pipeline reference](../reference/diff-check-pipeline.md#the-sqlite-store) — the store and
  its one schema
