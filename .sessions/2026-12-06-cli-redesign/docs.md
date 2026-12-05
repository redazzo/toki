# Docs ledger

Every change a durable doc must reflect, logged by the session that made it. Close-out
works through this file; nothing here may be left `open` when the folder is deleted.

Status values: `done` (the doc was changed in that session), `open` (still to do; say who
does it), `none` (checked; no doc needs it, and why).

## Changes

| Session | What changed | Doc that owns it | Status |
|---|---|---|---|
| S1 | ADR-0021 written (command split, one home, `commands.py` calls `pipeline`, progress callback, text and `--json`, exit codes, repository config and version policy, `setup` writes, `review` stub); supersedes ADR-0019 | `docs/decisions/0021-command-line-for-everyday-use.md`, `docs/decisions/README.md` | done |
| S1 | ADR-0022 written (build key with embedder identity and format number, on-demand builds outside the time budget, per-repository shared/exclusive lock, pruning only when alone, one store schema refused otherwise, `toki index --rebuild`); supersedes ADR-0009 and ADR-0013 | `docs/decisions/0022-index-builds-on-demand-under-a-lock.md`, `docs/decisions/README.md` | done |
| S1 | ADR-0009, 0013 and 0019 marked superseded (front-matter, Status line, index rows) | `docs/decisions/` | done |
| S1 | Docs and code comments still cite ADR-0009, 0013 or 0019 for behaviour the later sessions change: CLAUDE.md (Architecture, Patterns), `docs/reference/architecture.md`, `docs/reference/diff-check-pipeline.md`, `docs/guides/checking-a-diff.md`, `docs/guides/upgrading-toki.md`, `docs/backlog.md`, comments in `src/toki/` | each session that changes the code repoints its own citations to ADR-0021/0022 (S2 store, S3a/S3b builds and lock, S4a commands); S11b greps for what is left | open |
| S1 | CLAUDE.md Constraints says the diff check stays within the review stage's time budget (N2); ADR-0022 decision 6 puts an on-demand base build outside it | CLAUDE.md Constraints and `diff-check-pipeline.md` | open (S3b) |
| S1 | ADR-0022 decision 5 adds `toki index --rebuild`, not in the plan's task lists | `diff-check-pipeline.md` (CLI contract) | open (S3b or S4c) |
| S2a | Store has one schema (version 6, one CREATE script, no migrations); a store of any other version is refused, left as it was, with a message naming the path, what deleting it loses and the `rm -f` command; `builds.windows` column and the `hash_only` read fallback removed | `docs/reference/diff-check-pipeline.md` (The SQLite store), `docs/reference/architecture.md` (Persisted state) | done |
| S2a | User guides still describe store migrations (`checking-a-diff.md:50`, `upgrading-toki.md` "Schema 5" and its schema 4/5 query notes, :13, :245) | `docs/guides/checking-a-diff.md`, `docs/guides/upgrading-toki.md` | open (S11a) |
| S2a | The FAISS adapter still handles layouts the store no longer has (statement-window files, files directly in `index/` from before schema 4); no compatibility is needed | `docs/reference/diff-check-pipeline.md` (FAISS index) | open (backlog candidate; S11b decides) |
| S2b | Build key is the commit plus `BuildKey` (config version, embedder `identity`, `INDEX_FORMAT`); the fitted transform is keyed by `BuildKey`; store schema 7 (`builds` and `transforms` gain `embedder` and `index_format`); `toki index` JSON gains `embedder` and `index_format` | `docs/reference/diff-check-pipeline.md` (data model, `Store` port, composition, SQLite store, embedders), `docs/reference/architecture.md` (Persisted state) | done |
| S2b | Pruning also removes every build of another index format number (ADR-0022 decision 8) | `docs/reference/diff-check-pipeline.md` (composition), `docs/reference/architecture.md` | done |
| S2b | `pipeline.embedder_identity(config)` (backed by `hf_embedder.identity_of`, `voyage_embedder.identity_of`) gives the identity without loading a model; `sweep(…, *, identity)`; `find_build`/`reusable_build` take a `BuildKey` | `docs/reference/diff-check-pipeline.md` (composition, embedders) | done |
| S2b | The `load_index` refusal now names the config and the embedder identity ("for config 'v2' and embedder hf:…") | S7 rewrites the message; no doc quotes it | none |
| S2b | User guides still describe builds keyed by commit and config version only: `checking-a-diff.md:79`, `running-a-sweep.md:126`, `upgrading-toki.md` (:105, :139-141, :213-215 "a code-only upgrade" reuses an old build; now an `INDEX_FORMAT` bump rebuilds, and a GPU build is not reused on a CPU) | the three guides | open (S11a) |
| S2b | Backlog entry "Builds do not record the toki that made them" is done by `INDEX_FORMAT`; `upgrading-toki.md:215` links to it, so it goes with that guide's rewrite | `docs/backlog.md` | open (S11a) |

## Renames and removals

Old names that docs may still use. Close-out greps `docs/` and CLAUDE.md for each one.

| Session | Old name | New name, or "removed" |
|---|---|---|
| S1 | `toki index --if-missing` (ADR-0013) | removed: reuse is the default; `toki index --rebuild` forces a build (ADR-0022) |
| S2a | store schema migrations (`_MIGRATIONS`, `_SCHEMA_V1`), schema 5 | removed: one `_SCHEMA` at version 6, other versions refused |
| S2a | `builds.windows` column | removed |
| S2b | `Store.put_transform(config_version, …)`, `get_transform(config_version)` | `put_transform(key: BuildKey, …)`, `get_transform(key)` |
| S2b | `IndexInfo.config_version` | `IndexInfo.key.config_version` |
| S2b | `reusable_build(repo, store, config, rev)`, `find_build(builds, commit, config_version)` | take a `BuildKey` in place of the config or version |
| S2b | store schema 6 | schema 7 |

## For close-out

- **Record:** S1 wrote ADR-0021 and ADR-0022, superseding ADR-0019, 0009 and 0013; ADR-0014 and 0015 stand as written (default home path unchanged; the sweep still reads one commit's build, and a failed on-demand build is decision 3's setup error).
- **Backlog:** S1 added no entry: the effort is an in-flight branch, which the backlog excludes. Entries that cite ADR-0013 (:395 two first builds; :1316 builds do not record the toki) are closed by ADR-0022 and go when S3b and S2 land.
- **Record:** S2a made the store one schema (6) and refuses any other version (A14); S2 was split into S2a and S2b (D17).
- **ADR candidates:** S1 writes the ADRs itself (ADR-0021, ADR-0022; D12).
- **Record:** S2b keyed builds and transforms by `BuildKey` (config version, embedder identity, `INDEX_FORMAT`; ADR-0022 decision 4), store schema 7, pruning of other index formats, and `embedder_identity` for model-free lookups.
