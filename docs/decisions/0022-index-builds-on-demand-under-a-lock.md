---
kind: decision
date: 2026-12-06
status: superseded
---

# ADR-0022: Index builds are made on demand under a per-repository lock, keyed by commit, config, embedder and format

- **Status:** Superseded by [ADR-0040](./0040-index-builds-the-vector-cache-and-the-embedder-identity.md) (2026-12-20). Accepted (2026-12-06), on the user's approval of the CLI redesign's spec and
  plan. Written under autopilot before any code moved, with the open choices taken as
  recommended; the user sees the text in the effort's report. Amended 2026-12-08.
- **Date:** 2026-12-06
- **Supersedes:** [ADR-0009](./0009-vector-cache-and-build-scoped-index.md) and
  [ADR-0013](./0013-index-if-missing-reuses-a-published-build.md), together. ADR-0009's
  decisions 1 to 7 and 10 to 14 are restated here (decisions 1 to 3 and 7 to 10), with its
  amendment folded in; its decision 8 (the schema 3 to 4 upgrade) is replaced by decision
  11, and its decision 9 (a check with no build fails open) by decisions 5 and 6. ADR-0013's
  decision 1 (a reuse writes and prunes nothing) becomes the default (decision 5); its
  decision 2 went with statement windows
  ([ADR-0016](./0016-no-statement-windows.md)); its decisions 3 to 5 (plain `index`
  rebuilds; callers pass `--if-missing`; two first builds both build) are replaced by
  decisions 5 and 7.
- **Builds on:** [ADR-0001](./0001-pipes-and-filters-with-hexagonal-edges.md): the stages,
  ports and composition root stay as they are.
  [ADR-0015](./0015-report-only-sweep-for-copies-and-near-copies.md), decisions 1 and 3:
  the sweep still reads the built index of one commit, and a setup error still stops it with
  no report. [ADR-0021](./0021-command-line-for-everyday-use.md): the home, the commands,
  their exit codes and the progress callback.

## Context

ADR-0009 made re-indexing fast and safe: vectors cached by text, and whole builds published
in one transaction and pruned later. ADR-0013 let a caller reuse a commit's build instead of
building it again, opt in, because a rebuild pruned the build a running check was reading.
Measured then on hono under `config/v1.toml`, on an RTX 3050 laptop: embedding was 94% of a
26 s build, and between one commit and another 20 before it, 48 of 1002 distinct texts
differed.

The command line of ADR-0021 builds a check's base index when it is missing, so every check
and sweep may now write a build. That exposes what the two ADRs left to the caller:

- Builds are keyed by commit and config version only. A toki change that alters units under
  an unchanged config version, or another embedder, reuses a stale build (ADR-0013,
  trade-off (c)).
- Two first builds of one commit both build, and the second prunes the first under a check
  reading it (ADR-0013, decision 5). Only `toki review`'s lock, one run at a time per
  repository, kept its own runs apart.
- A check's time budget (`time_budget_s`, 120 s) starts before its adapters are built, so a
  first build inside it would use the budget up; a first build takes minutes.
- The store upgrades itself in place through four migrations, about 120 lines, so that old
  data directories keep working. toki is new and needs no backward compatibility (user,
  2026-12-06).

ADR-0009 already has two amendments, and the change replaces numbered decisions of both
ADRs, so this ADR states the whole rule for index builds.

## Decision

In the context of the index builds every check and sweep needs, facing commands that now
build on demand and may run side by side, we decided for **builds found or made on demand,
outside the check's time budget, under a per-repository lock that lets users of a build run
side by side, keyed by commit, config version, embedder identity and an index format
number, in a store that refuses any schema but its own** (and against an explicit index
step, one run at a time per repository, or in-place store upgrades) to make the first check
in a repository work with no setup while never building twice or pruning a build in use,
accepting a first check that takes minutes and a store that must be deleted when its schema
changes.

1. **Vectors are cached by (embedder identity, sha256 of the embedded text).** The identity
   covers model, revision, dtype, device, special tokens and pooling, so a changed one never
   reuses a vector. The Voyage API pins no revision, dtype or device: its identity is the
   model's name and width, so a model changed behind that name is not noticed. The identity
   is not in `Config`. The vector is per piece, raw, before any transform. The cache is
   shared across config versions that embed the same text with the same embedder; only
   index builds use it, not checks. Nothing is evicted (a fresh hono costs about 4 MB).
   Batch noise is accepted: against a fresh build, a cached one gave the same top-10 set for
   at least 95% of hono's units.
2. **A build has a unique id, and is published whole.** Every build writes its vectors
   under its own id, and the store keys units and the index record by it; a build never
   changes another build's rows or files. The vector files, their folder and the two
   directories above it are synced first; one store transaction then adds the units and the
   record. A build with no record does not exist for a reader. The store runs in WAL mode
   with `synchronous=NORMAL`: a power loss may undo the last publication, but a record that
   survives has its files.
3. **A reader works on one build.** It takes a record, then loads that record's vectors and
   reads that record's units, whatever is published meanwhile. `Store.use_build` makes the
   port stateful, so stages read units without knowing of builds.
4. **The build key is (commit, config version, embedder identity, index format number).**
   The format number is a constant in the code, bumped by any toki change that alters
   units, vectors or index records under an unchanged config version; toki's own version is
   not in the key, so an upgrade that changes none of them rebuilds nothing. A stored
   transform has the same key. Because the identity holds the device, a build made on a GPU
   is not reused on a CPU, and the reverse.
5. **A command finds the build it needs, or makes it.** `check` (for its base), `sweep`
   (for its commit) and `index` look up the latest build with the key; when there is one,
   they use it and write and prune nothing. When there is none, they build it first.
   `toki index --rebuild` makes a new build even when one exists: the way to replace a
   damaged build. A base where no unit can be indexed is an outcome the command reports,
   not an error and not an exit code.
6. **A build runs outside the check's time budget, and fails as its command fails.** The
   check's clock (N2) starts after its base build is found or made; the build, and any wait
   for the lock, are outside it, bounded by `--wait`. The build reports progress through
   ADR-0021's callback. When the build fails, or the lock wait runs out, a check fails open
   (N6, exit 0 under ADR-0021), a sweep stops with a setup error and writes no report
   (ADR-0015, decision 3), and `index` exits 1.
7. **One lock per repository data directory, shared to use, exclusive to build.** A check
   or sweep holds the lock shared for as long as it uses a build, so checks run side by side
   and a sweep does not block them. Making a build takes an exclusive lock for its key, then
   looks again: when another process published that build meanwhile, it uses that one. So
   two first builds of one key build once. A waiter's clock restarts when the holder
   changes, as `toki review`'s lock does today, so a queue of healthy runs does not time
   out. The system drops a lock when its process ends, however it ends. `flock` is needed,
   so POSIX and a file system that has it: elsewhere `index` fails and every `check` fails
   open.
8. **Pruning runs only when nobody else holds the lock, and otherwise skips.** After a
   build is published, pruning keeps, per key less the commit, the latest build of each of
   the 5 most recently built commits, and removes builds of an index format number other
   than the current one. A commit's superseded builds go at once. Ranking is by when a
   commit was last built, not used, so a base every check reuses can be pruned while nobody
   holds the lock; its next check builds it again. Pruning removes a record and its units in
   one transaction under `synchronous=FULL` before it deletes any file, so a stop in
   between leaves files without a record, never a record without files. It deletes only
   file names the index writes. Files without a record are told from a build being written
   by the lock: a build holds it from before it writes until it is published, so files
   found while pruning alone belong to a stopped build and go. A pruning failure does not
   fail the build, which is already published: the result says so. Verdicts, suppressions,
   transforms, events and cached vectors are never pruned.
9. **A build pruned under its reader still fails safe.** The lock keeps pruning away from
   a build in use, but the store still refuses to read units of a build it no longer holds,
   rather than leave the ids out as unknown; a check that meets that fails open.
10. **Published rows and files are never edited.** There is no patching of a build in place:
    a unit's id holds its line numbers, so an edit moves every id below it.
11. **The store has one schema and refuses any other.** A new store is made by one CREATE
    script at the current `SCHEMA_VERSION`; there are no in-place upgrades. A store of any
    other version, older or newer, is refused with a message that names its path, says that
    deleting it loses the cached verdicts, vectors, transforms, event log and builds (all
    rebuilt or re-judged on later runs), and gives the command to delete it. A schema
    change bumps the version. `toki status` reports a refused store.

### Alternatives considered

- **Keep `toki index` a step the user runs first.** The first thing a newcomer meets is an
  error that names a command they have not heard of.
- **One run at a time per repository, as `toki review`'s lock.** Simple, but checks from
  parallel sessions queue behind each other, and behind a sweep that judges for 15 minutes.
- **Look again after publishing, and drop the second build.** Closes the double build only
  after both have embedded everything; a lock per key does not build twice.
- **toki's version in the build key.** Every upgrade would rebuild every base, though most
  change nothing the index holds.
- **Rank pruning by last use.** Needs a store write on every reuse; with the lock, pruning a
  base in use cannot happen, and a pruned base costs one rebuild.
- **Keep in-place schema upgrades.** About 120 lines and their tests, kept for data
  directories toki does not need to carry forward.
- **Delete a store of another schema without asking.** The verdict cache cost judge calls;
  deleting it is the user's choice.
- **Patch the index in place; cache by unit id or per config version; evict by age;
  vectors in SQLite; a pointer file naming the current build; a lock per build folder.**
  Rejected in ADR-0009 for the reasons it gives, which stand.

## Consequences

- **Positive:** the first check in a repository works with no setup; a sweep reuses the
  build a check made for the same commit and key; two sessions checking one repository
  build a base once and never prune it under each other; a toki change that alters builds
  bumps one number and old builds are not read; a GPU and a CPU build of one commit do not
  mix; the store code loses its migrations.
- **Negative / accepted trade-offs:** a first check, or one after a format bump, takes
  minutes, and the caller's review stage waits that long; a store of an older schema must
  be deleted, losing its cached verdicts; while checks run back to back, pruning keeps
  skipping and builds pile up until a quiet moment; config versions and embedders no longer
  used keep their builds; removing rows does not shrink `store.sqlite`; a data directory
  cannot go back to an older toki; library, driver and GPU versions are not in the identity.
- **Invariants this protects:** published rows and files are never edited; a record is
  written only after its files are synced; a reader reads units and vectors of one build;
  no build is pruned while another process holds the lock; files are deleted only with no
  record and no build being written; a build's key names its commit, config version,
  embedder identity and index format number; a check's time budget never includes a build;
  the store opens only its own schema.

## References

- [ADR-0009](./0009-vector-cache-and-build-scoped-index.md) and
  [ADR-0013](./0013-index-if-missing-reuses-a-published-build.md): the decisions this
  supersedes, with their measurements.
- [ADR-0021](./0021-command-line-for-everyday-use.md): the commands that build on demand.
- [Pipeline reference](../reference/diff-check-pipeline.md): stage 3, composition, the FAISS
  index, the SQLite store.
- `src/toki/pipeline.py` (`build_index`, `find_build`, `reusable_build`, `run_check`),
  `src/toki/adapters/sqlite_store.py`, `src/toki/adapters/faiss_index.py`.

## Amendment (2026-12-08) — the identity also covers the embedding instruction

Decision 1 lists what a local model's identity covers. It also covers the task instruction a
config sets (`Config.embedding_instruction`, adopted by the
[instruction experiment](../../experiments/logs/2026-12-07-e4-embedding-instruction.md)):
the Hugging Face adapter puts the instruction, in the model's format, in front of every text
it embeds, and appends `+instruct-` and the first 16 hex digits of the SHA-256 of what goes
in front of a text to its identity. So a vector made with one wording, or with none, is
never reused for another, and a build made with an instruction is found only under a key
that names it. An empty instruction leaves the identity exactly as it was, so the vectors
and builds of configs that set none stay valid.

"The identity is not in `Config`" now has this one exception: the instruction is a setting
of the config, and the identity carries its hash. Model, revision, dtype, device, special
tokens and pooling are still the adapter's. Every other decision stands.
