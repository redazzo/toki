---
kind: guide
status: current
updated: 2026-12-04
---

# Upgrade yotadiff on a data directory in use

This guide moves a data directory that checks already use onto a newer yotadiff, or onto a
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

- The yotadiff checkout you run from, on the version you run now — note it with
  `git rev-parse HEAD`. The package version stays `0.0.0`, so the commit is the version.
- The data directory to upgrade (`--data`). For `scripts/review.py` it is
  `~/.local/share/yotadiff/<repo>-<hash>/data` (`--home`), and the lock beside it is `../lock`.
- The repository it indexes, with every base commit you will re-index still present.
- `sqlite3` and `jq` — check with `sqlite3 --version` and `jq --version`.
- No check or review running on the data directory while you upgrade it.

## Steps

Run every command from the yotadiff checkout's root. `DATA` stands for the data directory.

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
store, `yotadiff check` included.

**Schema 5.** Opening a store with a yotadiff that has hash proof
([ADR-0017](../decisions/0017-prove-copies-by-normalised-hash.md)) upgrades it to schema 5,
and removes every build holding a statement stored without a node count, with its units,
under every config version, `v1` included: a store last indexed by an older yotadiff loses
all its builds. Re-index those bases (step 4), under each config version that still uses
them. Until then a check against them fails open (`"failed_open"`, a `failure` event at
`load_index`).

### 2. Copy the data directory

```bash
cp -a DATA DATA.bak
```

A schema upgrade cannot be undone, an older yotadiff refuses the upgraded store, and
re-indexing does not rebuild the suppression list, verdict cache or event log. The copy is
the way back.

### 3. Upgrade yotadiff

```bash
git pull
uv sync --group models
```

A plain `uv sync` removes the embedding model group. `git rev-parse HEAD` now prints the new
commit.

### 4. Re-index each base under each config version

For each line of step 1 whose base checks will still use, oldest first, and with the config
file of that version:

```bash
uv run yotadiff index path/to/repo --rev <commit_hash> --data DATA --config config/<version>.toml
```

Leave out `--if-missing`. With it, a build made by the old yotadiff is reused as it is, since
a build records no yotadiff version
([ADR-0013](../decisions/0013-index-if-missing-reuses-a-published-build.md)). Plain `index`
replaces the commit's build. While the embedder is unchanged, code already embedded comes
from the vector cache, so a re-index costs little more than parsing. Each run prints a JSON
summary; exit code 0 means the build is published. If the upgrade also brings a new config
version, index the bases under it too, with its file.

For `scripts/review.py`'s data directory, the base is the merge base with the main branch:
`git -C path/to/repo merge-base HEAD main`. Hold its lock while you index, so no review runs
on a build as it is replaced:

```bash
flock ~/.local/share/yotadiff/<repo>-<hash>/lock \
  uv run yotadiff index path/to/repo --rev <base> --data ~/.local/share/yotadiff/<repo>-<hash>/data \
  --config config/v2.toml
```

### 5. Run one check

Check a small diff from one of the bases, as in
[Checking a diff](./checking-a-diff.md#3-check-the-diff), or run `scripts/review.py`.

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

No yotadiff command reads the events. A failure at `load_index` means a check's base has no
usable index under its config version: index that base (step 4). Look again after the first
day of checks, since a base no check used today has not been tried yet.

## Check it worked

Step 5 gives `"ok"`, and step 6 lists no failure at `load_index` since the upgrade.

## Undo it

Go back to the old yotadiff (`git checkout <old commit>`, then `uv sync --group models`) and
restore the copy:

```bash
rm -rf DATA && mv DATA.bak DATA
```

Checks run since the upgrade lose their events and cached verdicts.

## What this does not catch

Two changes are not detected by yotadiff at all, so this guide's re-index is the only guard:

- **A code-only upgrade.** A build records its commit and config version, not the yotadiff
  that made it, so an index from older code is loaded without complaint, and
  `index --if-missing` reuses it ([backlog](../backlog.md#builds-do-not-record-the-yotadiff-that-made-them)).
- **An embedder change behind the same name.** A check compares only the embedder's name
  with the config's, so a build embedded on another device or dtype, or under another model
  revision, loads without complaint
  ([backlog](../backlog.md#embedding-dtype-and-device-in-config)). Index and check on the same
  kind of machine.

## Troubleshooting

### "… has schema …; this code knows …"

An older yotadiff opened a store a newer one upgraded. Upgrade yotadiff (step 3), or restore
the copy (Undo it).

### "the store holds no index; run `yotadiff index` first"

The schema upgrade dropped the index before step 4 ran. Re-index the bases from step 1.

### "no index of --base … under config '…'; …"

That base is not in the list you re-indexed, or not under this config version. Index it
(step 4).

## Related docs

- [Checking a diff](./checking-a-diff.md) — indexing, checking and `scripts/review.py`
- [Changing the configuration](./changing-the-configuration.md) — cutting a new config
  version
- [Pipeline reference](../reference/diff-check-pipeline.md#the-sqlite-store) — the store's
  tables and schema migrations
