---
kind: guide
status: current
updated: 2026-12-05
---

# Upgrade toki on a data directory in use

This guide moves a data directory that checks already use onto a newer toki, or onto a
new config version, without a stretch of silent misses. Use it before the first check after
an upgrade. Cutting a config version is in
[Changing the configuration](./changing-the-configuration.md), indexing and checking in
[Checking a diff](./checking-a-diff.md), and the store's tables and migrations in the
[pipeline reference](../reference/diff-check-pipeline.md#the-sqlite-store). This guide gives
only the steps.

A check that cannot load an index fails open: it exits 0 with no findings and
`"status": "failed_open"` (N6). After an upgrade that is what every check does until its base
is indexed again, and nothing else tells you. Re-indexing first, then watching for `failure`
events, closes that gap.

## Before you start

- The toki you run, on the version you run now. In a checkout, note it with
  `git rev-parse HEAD`: the package version (`toki --version`) changes only at a release,
  so between releases the commit is the version. For toki
  [installed as a tool](./installing-toki.md), note `toki --version` and the day you
  installed it.
- The data directory to upgrade (`--data`). For `toki review` it is
  `~/.local/share/toki/<repo>-<hash>/data` (`--home`), and the lock beside it is `../lock`.
- The repository it indexes, with every base commit you will re-index still present.
- `sqlite3` and `jq` — check with `sqlite3 --version` and `jq --version`.
- No check or review running on the data directory while you upgrade it.

## Across the rename to toki

The project was called yotadiff until 2026-12-05
([ADR-0018](../decisions/0018-rename-yotadiff-to-toki.md)). The old names are no longer
read, and nothing says so: a check finds no index and fails open, and a sweep or a module map
ignores its old file. Before the first check or review on a toki with the rename, with
nothing running:

1. Move the data home, before anything creates the new one:

   ```bash
   mv ~/.local/share/yotadiff ~/.local/share/toki
   ```

   If `~/.local/share/toki` exists already, that command nests the old one inside it; move
   each `<repo>-<hash>` directory across instead.
2. In each target repository that has one, `git mv .yotadiff .toki` (for `modules.toml` and
   `sweep.toml`).
3. Set `TOKI_LIVE=1` wherever `YOTADIFF_LIVE=1` was set.

A repository's `<hash>` comes from the path of its git directory, so moving its folder gives
it a new data directory. After a move, rename `<repo>-<hash>` to the new key before the first
review; from the repository's root, the new hash is

```bash
printf %s "$(realpath "$(git rev-parse --git-common-dir)")" | sha256sum | cut -c1-8
```

## Across the move to an installed tool

On 2026-12-05 toki became a tool of its own
([record](../records/2026/2026-12-05-toki-stand-alone.md)). Three changes break a command
that worked before it, and two of them fail open without a word:

- **Without `--config`, `index`, `check` and `sweep` run under `v2`**, not the built-in
  `v0`. A data directory indexed with no `--config` holds `v0` builds, so a later check
  with no `--config` finds no build of its base and fails open. Re-index its bases under
  `v2` (step 4), or pass `--config v0` to stay on it. The same bare command also moves to
  `v2`'s 1800 s budget and its CLI judge, and downloads `v2`'s embedding model on first use.
- **The config files moved** from `config/vN.toml` to the package. Pass `--config vN`
  instead of a path to them; the old path is a config that cannot be read (exit 2 from
  `index`, `check` and `sweep`, a fail-open from `toki review`). The experiment logs keep
  the old paths as they were run.
- **`scripts/review.py` is gone.** Replace a repository's instruction that names it with
  the text `toki instructions` prints
  ([Checking a diff](./checking-a-diff.md#add-the-check-to-a-repository)).

## Steps

Run every command from the toki checkout's root; with an installed tool, from any
directory and without `uv run`. `DATA` stands for the data directory.

### 1. List the indexed bases

```bash
sqlite3 DATA/store.sqlite \
  "SELECT commit_hash, config_version FROM builds ORDER BY seq"
```

It prints one line per build, oldest first: the bases checks can use now. Keep the list.
That query is for a store at schema 4 or 5, which has the `builds` table. On an older store
(schema 1 to 3: `SELECT version FROM schema_version` prints less than 4) it fails with `no such table: builds`; use
`SELECT commit_hash, config_version FROM index_info` there.
Do this before the upgrade: a schema upgrade empties this table when anything opens the
store, `toki check` included.

**Schema 5.** Opening a store with a toki that has hash proof
([ADR-0017](../decisions/0017-prove-copies-by-normalised-hash.md)) upgrades it to schema 5,
and removes every build holding a statement stored without a node count, with its units,
under every config version, `v1` included: a store last indexed by an older toki loses
all its builds. Re-index those bases (step 4), under each config version that still uses
them. Until then a check against them fails open (`"failed_open"`, a `failure` event at
`load_index`).

### 2. Copy the data directory

```bash
cp -a DATA DATA.bak
```

A schema upgrade cannot be undone, an older toki refuses the upgraded store, and
re-indexing does not rebuild the suppression list, verdict cache or event log. The copy is
the way back.

### 3. Upgrade toki

```bash
git pull
uv sync
```

`git rev-parse HEAD` now prints the new commit. An installed tool is upgraded with
`uv tool install --reinstall git+https://github.com/redazzo/toki` instead
([Install toki as a tool](./installing-toki.md#upgrade-it)).

### 4. Re-index each base under each config version

For each line of step 1 whose base checks will still use, oldest first, and with the config
file of that version:

```bash
uv run toki index path/to/repo --rev <commit_hash> --data DATA --config <version>
```

Leave out `--if-missing`. With it, a build made by the old toki is reused as it is, since
a build records no toki version
([ADR-0013](../decisions/0013-index-if-missing-reuses-a-published-build.md)). Plain `index`
replaces the commit's build. While the embedder is unchanged, code already embedded comes
from the vector cache, so a re-index costs little more than parsing. Each run prints a JSON
summary; exit code 0 means the build is published. If the upgrade also brings a new config
version, index the bases under it too, with its file.

For `toki review`'s data directory, the base is the merge base with the main branch:
`git -C path/to/repo merge-base HEAD main`. Hold its lock while you index, so no review runs
on a build as it is replaced:

```bash
flock ~/.local/share/toki/<repo>-<hash>/lock \
  uv run toki index path/to/repo --rev <base> --data ~/.local/share/toki/<repo>-<hash>/data \
  --config v2
```

### 5. Run one check

Check a small diff from one of the bases, as in
[Checking a diff](./checking-a-diff.md#3-check-the-diff), or run `toki review`.

```bash
jq '.status, .failure' findings.json
```

Expect `"ok"` and `null`. For a review, read `status` and `failure` in the run's `run.json`.

**A slow first check after a cache-key change.** When an upgrade changes how verdicts are
cached (the change of 2026-11-29 added the judge's identity to the key,
[configuration](../reference/configuration.md#versions)), every verdict cached before it
misses. The first check on each data directory judges each of its pairs again, one call
after another, and a check that used to be mostly cached may reach `time_budget_s` and fail
open (`status` `"failed_open"`, a `failure` event at `judge`). Verdicts judged before the budget
ran out are kept, so a run or two of checks recovers. The old rows stay in the store,
unread, until the data directory is deleted
([backlog](../backlog.md#cached-verdicts-are-never-evicted)).

### 6. Watch for failure events

Every check that fails open logs a `failure` event in the store. After the upgrade, list them:

```bash
sqlite3 DATA/store.sqlite "SELECT logged_at, json_extract(data, '$.stage'),
  json_extract(data, '$.config_version'), json_extract(data, '$.message')
  FROM events WHERE type = 'failure' AND logged_at >= '<upgrade time, UTC, e.g. 2026-11-29T12:00>'
  ORDER BY seq"
```

No toki command reads the events. A failure at `load_index` means a check's base has no
usable index under its config version: index that base (step 4). Look again after the first
day of checks, since a base no check used today has not been tried yet.

## Check it worked

Step 5 gives `"ok"`, and step 6 lists no failure at `load_index` since the upgrade.

## Undo it

Go back to the old toki (`git checkout <old commit>`, then `uv sync`; an installed tool:
`uv tool install --reinstall git+https://github.com/redazzo/toki@<old commit>`) and
restore the copy:

```bash
rm -rf DATA && mv DATA.bak DATA
```

Checks run since the upgrade lose their events and cached verdicts.

## What this does not catch

Two changes are not detected by toki at all, so this guide's re-index is the only guard:

- **A code-only upgrade.** A build records its commit and config version, not the toki
  that made it, so an index from older code is loaded without complaint, and
  `index --if-missing` reuses it ([backlog](../backlog.md#builds-do-not-record-the-toki-that-made-them)).
- **An embedder change behind the same name.** A check compares only the embedder's name
  with the config's, so a build embedded on another device or dtype, or under another model
  revision, loads without complaint
  ([backlog](../backlog.md#embedding-dtype-and-device-in-config)). Index and check on the same
  kind of machine.

## Troubleshooting

### "… has schema …; this code knows …"

An older toki opened a store a newer one upgraded. Upgrade toki (step 3), or restore
the copy (Undo it).

### "the store holds no index; run `toki index` first"

The schema upgrade dropped the index before step 4 ran. Re-index the bases from step 1.

### "no index of --base … under config '…'; …"

That base is not in the list you re-indexed, or not under this config version. Index it
(step 4).

## Related docs

- [Install toki as a tool](./installing-toki.md) — installing and upgrading the command
- [Checking a diff](./checking-a-diff.md) — indexing, checking and `toki review`
- [Changing the configuration](./changing-the-configuration.md) — cutting a new config
  version
- [Pipeline reference](../reference/diff-check-pipeline.md#the-sqlite-store) — the store's
  tables and schema migrations
