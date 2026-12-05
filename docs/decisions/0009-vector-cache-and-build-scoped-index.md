---
kind: decision
date: 2026-11-25
status: superseded
---

# ADR-0009: Cached vectors are shared by text, and an index build is published whole

- **Status:** Superseded by [ADR-0022](./0022-index-builds-on-demand-under-a-lock.md)
- **Date:** 2026-11-25
- **Builds on:** [ADR-0001](./0001-pipes-and-filters-with-hexagonal-edges.md): the stages,
  ports and composition root stay as they are.

## Context

`toki index` re-parses and re-embeds the whole repository. Measured on hono under
`config/v1.toml`, on an RTX 3050 laptop:

- Embedding is 94% of a 26 s build. Between one commit and another 20 before it, 48 of 1002
  distinct texts differ; 100 before, 179.
- Units were only ever inserted: 174 units of the ancestor 20 commits back stay behind at HEAD.
- The index record was cleared, then files were replaced in place, so a build that stopped
  lost the previous index. A data directory held one index.
- A vector depends slightly on the batch it was embedded in (cosine at least 0.9996).

A unit's id holds its line numbers, so an edit changes the id of every unit below it. That
makes patching an index in place awkward.

## Decision

In the context of the index build, facing slow, destructive re-indexing, we decided for **a
cache of raw vectors by text, and whole index builds stored side by side and published in one
transaction** (and against patching the index in place, and a cache per unit or per config) to
make re-indexing fast and never expose a half-built index, accepting disk growth and vectors
that differ from fresh ones by batch noise.

1. **The cache key is (embedder identity, sha256 of the embedded text).** The identity covers
   model, revision, dtype, device, special tokens and pooling, so a changed one never reuses a
   vector. The Voyage API pins no revision, dtype or device: its identity is the model's name
   and width, so a model changed behind that name is not noticed. The identity is not in
   `Config`, so config digests do not change. The vector is per piece, raw, before any
   transform.
2. **The cache is shared across config versions** that embed the same text with the same
   embedder. Only index builds use it, not checks.
3. **Nothing is evicted.** A fresh hono costs about 4 MB; later builds add changed texts only.
4. **Batch noise is accepted.** Against a fresh build, a cached one gave the same top-10 set for
   at least 95% of hono's units, and about 1 in 200 pairs over 0.65 differed.
5. **A build has a unique id.** Every build, even of the same commit and config version, writes
   its vectors under its own id, and the store keys units and the index record by it. A build
   never changes another build's rows or files.
6. **Publication is the store transaction, and files reach the disk before it.** The vector
   files, their folder and the two directories above it are synced (`fsync`)
   first. One transaction then adds the units and the record. A build with no record does not
   exist for a reader. The store runs in WAL mode with `synchronous=NORMAL`, where a power loss
   may undo the last commits but leaves the database consistent: it can undo a publication, so
   the build before it is the latest again, but a record that survives has its files.
7. **A reader works on one build.** It takes a record, then loads that record's vectors and reads
   that record's units, whatever is published meanwhile.
8. **Schema 3 to 4 drops the units and the index record**, which are derived, and asks for one
   re-index. Verdicts, suppressions, transforms, events and cached vectors stay.
9. **A check uses the latest build of its `--base` commit and config version.** With none it
   fails open and names what is indexed.
10. **Pruning keeps, per config version, the latest build of each of the 5 most recently built
    commits.** Counting commits rather than builds keeps repeated builds of one commit from
    pushing the other bases out; a commit's superseded builds go at once. Each index build prunes
    after it has published. Verdicts, suppressions, transforms, events and cached vectors are
    never pruned.
11. **A record and its units are durably gone before its files are deleted.** One transaction
    removes them under `synchronous=FULL`, which syncs the log at commit, the publications
    before it included. Only then are files deleted, so a stop in between leaves files without
    a record, never a record without files.
12. **Files without a record are told from a build being written by a lock.** A build holds a
    shared `flock` on `index/.lock` from before it writes until it is published. Pruning reads
    the records and deletes only while it holds the lock alone; when it cannot, it leaves the
    files to the next index build. The system drops the lock when a process dies, so a stopped
    build's folder is removed next time, at any age. Pruning deletes only file names the index
    writes, so also the files from before schema 4 that lie directly under `index/`.
13. **A pruning failure does not fail the build**, which is already published: the summary and
    stderr say so, and the exit code is 0.
14. **A check whose build is pruned under it fails open.** The store refuses to read units of a
    build it no longer holds, rather than leave the ids out as unknown.

### Alternatives considered

- **Patch the index and the units in place.** Ids move with line numbers, and a stopped patch
  needs its own recovery.
- **Cache by unit id, or per config version.** An id moves with every edit above it; a version
  bump that does not change the text would embed everything again.
- **Evict by age or size.** A rule to tune and test for a few megabytes.
- **Bypass the noise by embedding each text alone.** Every build and check would be slower, and
  a check already embeds in other batches than the index.
- **Vectors in SQLite, published in the same transaction.** One store, but the FAISS files and
  their port would go, and the index would be rebuilt on every load.
- **A pointer file naming the current build.** A second record that can disagree with the store.
- **Keep the last 5 builds, whatever their commits.** Five re-runs at one commit would remove
  every other base.
- **Tell stopped builds by age.** A slow or suspended build looks stopped, and a stopped one
  stays until it is old enough.
- **A lock per build folder.** Pruning could remove a folder between its creation and its lock.
- **Migrate the old units into a first build.** They may include stale units no row marks.

## Consequences

- **Positive:** a build at the same commit embeds nothing; stale units cannot be read; a build
  that stops leaves the earlier one usable; several commits can live in one data directory.
- **Negative / accepted trade-offs:** a power loss soon after a build may undo its publication. A check
  fails open when its commit is indexed again while it runs. Removing rows frees space for
  reuse inside `store.sqlite` but does not shrink it. Config versions no longer used keep their
  builds. Pruning needs `flock`, so POSIX and a file system that has it. A data directory cannot
  go back to an older toki. Library, driver and GPU versions are not in the identity.
- **Invariants this protects:** published rows and files are never edited; a record is written
  only after its files are synced; a check reads units and vectors of one build;
  files are deleted only with no record and no build being written.

## References

- [Pipeline reference](../reference/diff-check-pipeline.md): stage 3, composition, the FAISS
  index, the SQLite store.
- [Spec](../specifications/toki-diff-driven-similar-function-detection.md): F2, N4.

## Amendment, 2026-11-25

From the review of PR #18. No numbered decision changes.

- **POSIX is needed by more than pruning.** "Pruning needs `flock`" understates it: the FAISS
  adapter imports `fcntl` when it is loaded, and a build takes the lock before it writes. So
  on Windows `toki index` fails and every `toki check` fails open, and on a file system
  without `flock` a build fails.
- **Alternative: pass the build to each store read.** `Store.use_build` makes the port stateful
  instead, which keeps builds out of the stages: they read units without knowing of them. A
  caller that reads two builds through one store has to switch between them.
