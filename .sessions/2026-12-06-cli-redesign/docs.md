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
| S1 | CLAUDE.md Constraints says the diff check stays within the review stage's time budget (N2); ADR-0022 decision 6 puts an on-demand base build outside it | CLAUDE.md Constraints and `diff-check-pipeline.md` | done (S3b: the budget starts once the base build is found or made) |
| S1 | ADR-0022 decision 5 adds `toki index --rebuild`, not in the plan's task lists | `diff-check-pipeline.md` (CLI contract) | open (S4c): S3b gave `run_index` a `rebuild` flag and made reuse its default; the command line still has `--if-missing` (plain `index` passes `rebuild`), and the reference says so |
| S2a | Store has one schema (version 6, one CREATE script, no migrations); a store of any other version is refused, left as it was, with a message naming the path, what deleting it loses and the `rm -f` command; `builds.windows` column and the `hash_only` read fallback removed | `docs/reference/diff-check-pipeline.md` (The SQLite store), `docs/reference/architecture.md` (Persisted state) | done |
| S2a | User guides still describe store migrations (`checking-a-diff.md:50`, `upgrading-toki.md` "Schema 5" and its schema 4/5 query notes, :13, :245) | `docs/guides/checking-a-diff.md`, `docs/guides/upgrading-toki.md` | open (S11a) |
| S2a | The FAISS adapter still handles layouts the store no longer has (statement-window files, files directly in `index/` from before schema 4); no compatibility is needed | `docs/reference/diff-check-pipeline.md` (FAISS index) | open (backlog candidate; S11b decides) |
| S2b | Build key is the commit plus `BuildKey` (config version, embedder `identity`, `INDEX_FORMAT`); the fitted transform is keyed by `BuildKey`; store schema 7 (`builds` and `transforms` gain `embedder` and `index_format`); `toki index` JSON gains `embedder` and `index_format` | `docs/reference/diff-check-pipeline.md` (data model, `Store` port, composition, SQLite store, embedders), `docs/reference/architecture.md` (Persisted state) | done |
| S2b | Pruning also removes every build of another index format number (ADR-0022 decision 8) | `docs/reference/diff-check-pipeline.md` (composition), `docs/reference/architecture.md` | done |
| S2b | `pipeline.embedder_identity(config)` (backed by `hf_embedder.identity_of`, `voyage_embedder.identity_of`) gives the identity without loading a model; `sweep(…, *, identity)`; `find_build`/`reusable_build` take a `BuildKey` | `docs/reference/diff-check-pipeline.md` (composition, embedders) | done |
| S2b | The `load_index` refusal now names the config and the embedder identity ("for config 'v2' and embedder hf:…") | S7 rewrites the message; no doc quotes it | none |
| S2b | User guides still describe builds keyed by commit and config version only: `checking-a-diff.md:79`, `running-a-sweep.md:126`, `upgrading-toki.md` (:105, :139-141, :213-215 "a code-only upgrade" reuses an old build; now an `INDEX_FORMAT` bump rebuilds, and a GPU build is not reused on a CPU) | the three guides | open (S11a) |
| S2b | Backlog entry "Builds do not record the toki that made them" is done by `INDEX_FORMAT`; `upgrading-toki.md:215` links to it, so it goes with that guide's rewrite | `docs/backlog.md` | open (S11a) |
| S3a | `adapters/review_home.py` renamed `adapters/home.py` (D5); its `ReviewError` is `StepError`; its docstring, CLAUDE.md (Modules, Boundaries) and `files.py` cite ADR-0021 for it | `docs/reference/architecture.md`, `docs/reference/diff-check-pipeline.md`, CLAUDE.md | done |
| S3a | The home is `--home`, else `TOKI_HOME`, else an absolute `$XDG_DATA_HOME/toki`, else `~/.local/share/toki` (`home.default_home`); `home.home_for` refuses one inside the repository checked or inside toki's checkout (an editable install's tree), failing open at `home` under `toki review`, and allows one inside any other working tree | `docs/reference/diff-check-pipeline.md` (composition, `toki review`), `docs/reference/architecture.md` (Persisted state) | done |
| S3a | Guides still give the home as `~/.local/share/toki` only: `checking-a-diff.md:143`, `installing-toki.md:117,140`, `upgrading-toki.md:30` | the three guides | open (S11a) |
| S3a | The lock: `home.locked(path, wait_s, waiting, shared=…)` (shared side by side, exclusive alone), `home.try_locked(path)` (pruning's test after its shared hold ends: exclusive at once or not at all, never waiting), `home.key_lock(own, commit, key)` (the per-key build lock's file, under `<own>/locks/`) | `docs/reference/diff-check-pipeline.md` (composition, `toki review`) | done |
| S3a | Nothing uses the shared lock, `try_locked` or `key_lock` yet: `build_index` still prunes without asking `try_locked`, and `toki review` still holds the lock exclusive around `index` and `check` | `docs/reference/diff-check-pipeline.md` (says so now; S3b rewrites it) | done (S3b: `pipeline.using_build` takes all three; `toki review` takes none) |
| S3a | Per-key lock files under `<own>/locks/` are never removed (one empty file per commit and key built) | S3b decides whether pruning removes them; else a backlog entry at S11b | done (S3b: a run that prunes alone deletes them, `home.remove_key_locks`; every key lock is taken under a shared hold, so none is in use then; `diff-check-pipeline.md`, `architecture.md`) |
| S3a | Store safe for two writers at once: a write waits up to 30 s (`_BUSY_S`, was SQLite's default 5 s) for another's; turning on WAL is tried again for as long, since SQLite does not wait for it (two first opens of one new store failed about 1 run in 20 before) | `docs/reference/diff-check-pipeline.md` (The SQLite store) | done |
| S3a | Backlog entry "`toki review` accepts a `--home` inside toki's working tree" done by `home_for`, deleted | `docs/backlog.md` | done |
| S3a | A refused home fails open with exit 0 in `toki review`; ADR-0021 decision 2 says exit 2 | S4c (exit codes) | open |
| S3a | Two lock protocols for "prune only when alone": the repository lock in `home.py` and the FAISS adapter's own lock file (`faiss_index.py` `writing`/`prune`) | S3b picks one and removes the other, or says why both stay | done (S3b: both stay, written in `diff-check-pipeline.md` (composition): commands prune only under the data directory's lock; the adapter's lock still guards `build_index` called by `experiments/` and tests, which take no directory lock, and removing it would change the `VectorIndex` port for no gain) |
| S3a | `_BUSY_S = 30` in `sqlite_store.py`: a check's store write can wait up to 30 s inside its time budget | S3b checks it against N2 | done (S3b: kept, and the time-budget paragraph of `diff-check-pipeline.md` says so; the budget is checked only between stages and judge calls, so a running step can overrun it already, and 30 s is small beside v1's and v2's 1800 s; the long writers, a build's publish and pruning, take the store briefly) |

| S3b | Builds on demand: `pipeline.using_build` (data directory's `lock` shared while a build is used, the key's lock exclusive to make it, prune only when `try_locked` finds no other holder); `run_index(…, rebuild, wait_s, waiting)` reuses by default; `run_check` and `run_sweep` make their commit's build when none is published, take `wait_s` and `waiting`; `LockError`; `build_index(…, prune=)` and `prune_builds`; `CheckResult.built` and `nothing_to_index` (status `not_checked`); a sweep of a commit with nothing to index gives an empty report; the check's clock starts after the base build; `index`, `check`, `sweep` take `--wait` | `docs/reference/diff-check-pipeline.md` (composition, time budget, findings document), `docs/reference/architecture.md` (persisted state), CLAUDE.md Constraints | done |
| S3b | `toki review` takes no lock of its own (the lock moved from `<own>/lock` to `<own>/data/lock`, the pipeline's) and passes `--wait` to `index` and `check` | `docs/reference/diff-check-pipeline.md` (`toki review`) | done |
| S3b | Guides still say to run `toki index` before `check` and `sweep`, and describe the review's lock as held while a run indexes and checks, at `<own>/lock` (`checking-a-diff.md:61,136-146,264-275`, `running-a-sweep.md:67`) | the two guides | open (S11a) |
| S3b | `toki review` captures `index`'s stderr, so the new "waiting for another run on this index" note reaches its output only inside a warning or failure line, not as it waits | S4a (the commands module calls the pipeline and passes the waiting callback itself) | done (S4a: `commands.check` hands `pipeline.run_check` the `waiting` callback `cli.py` gives it, so "toki check: waiting for another run on this index" goes to stderr as it waits; `diff-check-pipeline.md`) |
| S3b | `toki index` still exits 3 for nothing to index; ADR-0022 decision 5 says it is an outcome, not an exit code (`check` and `sweep` now report it and exit 0) | S4c (exit codes) | open (S4c) |
| S3b | Backlog entry "Two first `--if-missing` builds of one commit both build" done by the key lock and the shared lock (ADR-0022, decisions 7 and 8), deleted; the phase 1 readiness record's link to it now says "since fixed" | `docs/backlog.md`, `docs/records/2026/2026-11-29-phase-1-readiness.md` | done |

| S4a | `toki check` replaces `toki review`: `review.py` → `commands.py` (`CheckRequest`, `check`, `tally_report`), which calls `pipeline.run_check` and reads the `CheckResult` (no `cli.main`, no captured output, no temporary `--out`); `-C PATH`, `--commits A..B`, `--main`, `--home`, `--config`, `--wait`; text on stdout, the run saved as before (`run.json` gains `head`; `snapshot` and `main_ref` are null with `--commits`; `findings.json` is saved whenever `run_check` ran, failed open or not); always exit 0 after a valid command line | `docs/reference/diff-check-pipeline.md` (CLI contract, `toki check`, findings document, key files), `docs/reference/architecture.md` (layers, composition roots, persisted state), CLAUDE.md (Modules, Boundaries, Patterns) | done |
| S4a | A bad config fails `toki check` open at `config` (was at `index`, read by `review.py` itself); `cli.py` builds the one `Config` and hands `commands.check` the `ConfigError` (ADR-0019's amendment ends, ADR-0021 decision 8) | `docs/reference/configuration.md`, `diff-check-pipeline.md`, CLAUDE.md Patterns | done |
| S4a | Hidden `toki review`: prints that `toki check` replaced it and exits 2; `toki review --tally` still runs the tally until S4b (D14) | `diff-check-pipeline.md` (CLI contract) | done |
| S4a | Import layers `cli > commands > pipeline > adapters \| stages > ports > model` (was `cli > pipeline \| review > …`) | `pyproject.toml`, `docs/reference/architecture.md` (layer rules), CLAUDE.md Boundaries | done |
| S4a | `instructions.md` runs `toki check` and says a first run builds the main branch's index; still names `toki review --tally` for the tally | `src/toki/instructions.md` | done (S4b: names `toki history`; S8's rewrite around `toki answer` is its own plan task) |
| S4a | Root `README.md` Usage and `configuration.md` describe `toki check` (the old `check <repo> --base --head --data --out` is gone); README's sweep example still uses `--data .toki` | `README.md`, `docs/reference/configuration.md` | done (sweep example: S4c/S11b) |
| S4a | Guides still describe `toki review` and the old `toki check --base --head --data --out`: `checking-a-diff.md` (the one-command section, the anchor `#check-uncommitted-work-in-one-command` that README and architecture link), `installing-toki.md`, `upgrading-toki.md`; backlog and records mention `toki review` | the guides; `docs/backlog.md` | open (S11a guides; S11b backlog) |
| S4a | `toki check`'s text is still built in `commands.py` (`_findings`, `_failure`), not in `cli.py`'s renderers as ADR-0021 decision 3 puts it; no JSON on stdout until `--json` (the findings document is in the run folder) | `diff-check-pipeline.md` | open (S6) |
| S4a | The `load_index` hint names `toki index <root> --data <data> --rev <base> --config <cfg>`, the command that rebuilds today | `diff-check-pipeline.md` (says it gives the command) | open (S4c: `toki index --rebuild` once `--data` goes) |
| S4a | `--main` still defaults to `main`; `-C` is on `check` alone | `diff-check-pipeline.md` | open (S4c: global options, main-branch detection) |

| S4b | `toki history [-C PATH] [--config] [--home]` replaces `toki review --tally`: `cli.py` builds the one `Config` and hands it to `commands.history` (no config read of its own; ADR-0021 d8); counts the runs of the config's group, names other groups' runs in one line (`no readable config` for a run that failed open at `config`), skips unreadable run folders in one `skipped:` line naming the first and why (D6; the `unreadable` count left the runs line); bad config exit 2, repository or home not found `failed at <step>` exit 1 (was fail-open exit 0 under `--tally`) | `docs/reference/diff-check-pipeline.md` (CLI contract, `toki history`, key files), `docs/reference/architecture.md`, CLAUDE.md Modules | done |
| S4b | Hidden `review` no longer runs anything: every old command line, `--tally` included, gets the "replaced" message naming `toki check` and `toki history`, exit 2 | `diff-check-pipeline.md` (CLI contract) | done |
| S4b | `history` groups runs by config version only: no override hash exists yet. The hook is `commands._group_of_run` / `_group_of_config` (the `Group` type); S5 adds the hash of the repository config's overrides to both once `run.json` records it (ADR-0021 d8, D2), and says how `--config` selects a group with other overrides | `diff-check-pipeline.md` (`toki history`, says so) | open (S5) |
| S4b | `history`'s text is built in `commands.py` (`tally`), not by `cli.py`'s renderers; no `--json` yet | `diff-check-pipeline.md` | open (S6) |
| S4b | A refused home is exit 1 for `history` (`failed at home`); ADR-0021 decision 2 says exit 2 | S4c (exit codes) | open (S4c) |
| S4b | `-C`, `--home` and `--config` declared per command (`check`, `history`) through `cli._parser`'s `repository`, `home_option`, `config_option` helpers | S4c makes them global options | open (S4c) |
| S4b | Guides and backlog still name `--tally`: `docs/guides/checking-a-diff.md`, `docs/backlog.md` | the guide; the backlog | open (S11a guide; S11b backlog) |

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
| S3a | `adapters/review_home.py` | `adapters/home.py` |
| S3a | `review_home.ReviewError` | `home.StepError` |
| S3a | `review._home(args)` | removed: `home.home_for(args.home, root)` |
| S3b | `run_index(…, if_missing=False)` | `run_index(…, rebuild=False)`: reuse is the default |
| S3b | the review's lock at `<home>/<repo-key>/lock` | the data directory's `<home>/<repo-key>/data/lock`, taken by `index`, `check` and `sweep` |
| S3b | `review._seconds`, `review._waiting` | `review.seconds`; `_waiting` removed (the CLI's `_waiting(command)`) |
| S4a | `src/toki/review.py`, `tests/test_review.py` | `src/toki/commands.py`, `tests/test_check.py` |
| S4a | `toki review` | `toki check`; a hidden `review` says so and exits 2 (its `--tally` until S4b) |
| S4a | `toki check <repo> --base REV --head REV --data DIR [--out FILE]` | `toki check [-C PATH] [--commits A..B] [--home DIR]`; findings in the run folder |
| S4a | `review.run`, `review.add_arguments`, `review.add_wait_argument`, `review._toki`, `review.Toki`, `review._index_and_check`, `review._tally` | removed: `commands.check`, `commands.tally_report`; arguments declared in `cli._parser` |
| S4a | `review.DEFAULT_CONFIG` | `cli.DEFAULT_CONFIG` |
| S4a | `home.read_document` | removed (the check reads the `CheckResult`) |
| S4b | `toki review --tally`, `commands.tally_report` | `toki history`, `commands.history(repo, config, home)` |
| S4b | `tests/test_review_tally.py` | `tests/test_history.py` |
| S4b | `files.config_version_named`, `files._config_text` | removed (`history` gets the `Config` from `cli.py`) |
| S4b | tally heading `toki review tally: config V, DIR`; `N unreadable` in its runs line; one `warning: cannot read …` per unreadable run | `toki history: config V, DIR`; one `skipped: N runs that cannot be read …` line |

## For close-out

- **Record:** S1 wrote ADR-0021 and ADR-0022, superseding ADR-0019, 0009 and 0013; ADR-0014 and 0015 stand as written (default home path unchanged; the sweep still reads one commit's build, and a failed on-demand build is decision 3's setup error).
- **Backlog:** S3b: `build_index(prune=True)` is the default, so `experiments/` prune without the repository lock (ADR-0022 d8); harmless in their own data directories; decide whether the default becomes `False`. S1 added no entry: the effort is an in-flight branch, which the backlog excludes. Entries that cite ADR-0013 (:395 two first builds; :1316 builds do not record the toki) are closed by ADR-0022 and go when S3b and S2 land.
- **Record:** S2a made the store one schema (6) and refuses any other version (A14); S2 was split into S2a and S2b (D17).
- **ADR candidates:** S1 writes the ADRs itself (ADR-0021, ADR-0022; D12).
- **Record:** S2b keyed builds and transforms by `BuildKey` (config version, embedder identity, `INDEX_FORMAT`; ADR-0022 decision 4), store schema 7, pruning of other index formats, and `embedder_identity` for model-free lookups.
- **Record:** S3a renamed `review_home.py` to `home.py`, made the home `--home`, `TOKI_HOME`, XDG, then `~/.local/share/toki` with a refusal inside the repository checked or toki's checkout, gave the lock a shared mode, `try_locked` and `key_lock` (wired in S3b), and made the store safe for two first opens and writers at once.
- **Record:** S3b made `check` and `sweep` build their commit's index on demand under the data directory's lock (shared to use, a per-key lock to build, pruning only when alone, key locks deleted then), started the check's clock after its base build, made nothing to index an outcome of `check` and `sweep`, and took `toki review`'s own lock away.
- **Record:** S4a made `toki check` the everyday command (uncommitted work, or `--commits A..B`), `review.py` became `commands.py` calling `pipeline.run_check` with no screen-scraping, `toki review` became a hidden stub (its `--tally` kept until S4b), and the import layers became `cli > commands > pipeline`. Manual A1 run on a throwaway repository: first `toki check` built the base index and printed one finding in about 11 s (model already cached).
- **Record:** S4b replaced `toki review --tally` with `toki history`, which takes the one `Config` from `cli.py`, groups runs by config version (S5 adds the override hash), names other configs' runs and counts unreadable run folders in one line; `files.config_version_named` went with the last config read outside `cli.py`.
