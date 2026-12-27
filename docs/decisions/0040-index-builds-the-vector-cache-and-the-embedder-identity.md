---
kind: decision
date: 2026-12-20
status: current
---

# ADR-0040: Index builds are found or made on demand under a per-repository lock, keyed by commit, config, embedder identity and format, and the embedder's identity names everything that changes a vector

- **Status:** Superseded in part by
  [ADR-0046](./0046-a-hosted-embedder-is-any-service-at-an-address-with-no-service-of-its-own.md)
  (decisions 1 and 2; 2026-12-27); decisions 3 to 12 in force. Accepted (2026-12-20), on the user's approval of the rationalisation plan
  that day and of its decisions D2 (tuned values out of ADRs) and D4 (no compatibility
  before 1.0). Written under autopilot; the user reads the text in the effort's report, and
  the merge answer is the acceptance.
- **Date:** 2026-12-20
- **Supersedes:**
  [ADR-0022](./0022-index-builds-on-demand-under-a-lock.md), whole, with its amendment of
  2026-12-08: decision 1's "the identity is not in `Config`", which the amendment and
  ADR-0032 had each made false, is replaced by one definition of the identity (decision 1
  here); the number of commits pruning keeps is named as a constant, its value owned by the
  pipeline reference; the cached verdicts that decisions 8 and 11 name lapse with the judge;
  decision 11's "toki is new" gives way to ADR-0039's compatibility policy.
  [ADR-0032](./0032-hosted-embedders-are-reported-not-approved.md), decisions 3 and 4: its
  account of Voyage's identity is corrected to what the adapter does. Its decisions 1, 2
  and 5 went to ADR-0034, so ADR-0032 is now wholly superseded.
  The decision map below says where each went.
- **Builds on:** [ADR-0033](./0033-chains-of-filters-with-ports-and-two-composition-roots.md)
  (the `Embedder`, `VectorIndex` and `Store` ports; `pipeline.py` builds the adapters;
  progress is a callback),
  [ADR-0034](./0034-code-goes-only-where-the-person-running-it-names.md), decisions 3 and 4
  (the hosted embedder adapter and what toki reports of it),
  [ADR-0037](./0037-a-report-only-sweep-lists-copy-groups-for-a-reader-to-decide.md),
  decision 6 (a sweep's setup error stops it with no report), and
  [ADR-0039](./0039-the-command-line-and-the-files-it-reads-and-writes-in-a-repository.md),
  decisions 2, 5 and 11 (the home and its data directories, the exit codes, and the
  compatibility policy).

## Context

How index builds are made and kept was decided by ADR-0022 (2026-12-06), when the command
line began to build a check's base index on demand. It restated ADR-0009's vector cache and
build-scoped index, keyed a build by commit, config version, embedder identity and an index
format number, put builds outside the check's time budget, and added a per-repository lock.
That rule stands, and the code is built to it. Read beside the ADRs that came after it, three
parts of the text no longer are true or no longer belong in an ADR:

- **The embedder's identity is described in three places, differently.** ADR-0022,
  decision 1, says "the identity is not in `Config`"; its own amendment of 2026-12-08 adds the
  hash of the config's embedding instruction, and ADR-0032, decision 3 (through ADR-0030 and
  ADR-0031, each listing ADR-0022 only under "Builds on") adds a hosted service's host,
  model and token limit, which are config keys. ADR-0022 calls Voyage's identity "the
  model's name and width", ADR-0032 "the service's host and the model's name, and the token
  limit for any service but Voyage". The adapter does neither exactly: a model other than
  `voyage-code-3` at Voyage's address carries its limit, and Voyage's label is `voyage`,
  not its host.
- **Judge residue.** Decision 8 says cached verdicts are never pruned, and decision 11 that
  deleting a refused store loses its cached verdicts, "rebuilt or re-judged on later runs".
  The judge went with ADR-0027; the store keeps an unused `verdicts` table, and its refusal
  no longer names verdicts.
- **A tuned value and an unbounded policy.** Decision 8 keeps "the 5 most recently built
  commits", a value frozen as a decision. Decision 11 drops in-place store upgrades because
  "toki is new and needs no backward compatibility", a reason with no end; ADR-0039,
  decision 11, now states the policy for every kind of data toki keeps.

ADR-0032's decisions 1, 2 and 5 went to ADR-0034. Its decisions 3 and 4, the hosted
model's identity and token limit and alignment off, belong with the identity, so they come
here.

## Decision

In the context of the index builds every check and sweep needs, and the vectors those builds
are made from, facing commands that build on demand and may run side by side, and embedders
local and hosted whose vectors change with settings in two places, we decided for **builds
found or made on demand, outside the check's time budget, under a per-repository lock that
lets users of a build run side by side, keyed by commit, config version, embedder identity
and an index format number, in a store that refuses any schema but its own, with one
definition of the identity that names everything the adapter and the config set that changes
a vector** (and against an explicit index step, one run at a time per repository, in-place
store upgrades, or an identity that leaves out the config's settings) to make the first check
in a repository work with no setup while never building twice, never pruning a build in use
and never reusing a vector made another way, accepting a first check that takes minutes, a
store that must be deleted when its schema changes, and a hosted model changed behind its
name going unnoticed.

1. **The embedder's identity names everything that changes a text's vector, and nothing
   else.** It is a string the embedder adapter makes from the config's embedder settings and
   its own fixed specs, without loading a model or calling a service (`identity_of` in each
   adapter), so a command finds its build by key before it loads anything. For a local
   (Hugging Face) model it names the model, its pinned revision, the dtype, the device, the
   special tokens around the code and the pooling, and, when the config sets an embedding
   instruction, `+instruct-` and the first 16 hex digits of the SHA-256 of what goes in
   front of a text; with no instruction it ends after the pooling. For a hosted model it
   names the service's label (the address's host, or `voyage` at Voyage's address), the
   model's name, the vectors' width where the adapter pins one (`voyage-code-3`'s), and the
   token limit wherever the service's tokens are counted as UTF-8 bytes (every hosted model
   but `voyage-code-3`, whose own tokenizer and context fix its limit). The request batch
   sizes change no vector and are not in it. A field of a local model's spec that changes
   vectors but is not in the identity (its input length) changes only under a new config
   version (N4). Where the identity is built and how it reads is the
   [pipeline reference](../reference/diff-check-pipeline.md)'s to describe, with the
   [configuration reference](../reference/configuration.md#hosted-embedders) for the
   settings in it.
2. **A hosted model's token limit comes from the config or toki's table, never a guess.**
   toki keeps no list of allowed models. The token limit is `embedding_max_tokens` when the
   config sets it, else the entry for the model in toki's table of known models' contexts;
   a model the table does not know, with no setting, is a problem in `toki status` with its
   fix, and a check fails open saying so, rather than truncate in silence. `voyage-code-3`
   refuses the setting: its tokenizer and context fix its limit. The batch sizes,
   `embedding_batch_texts` and `embedding_batch_tokens`, are settings outside the identity.
   A preferred list of models known to be good at code embeddings is advice in the
   configuration reference.
3. **Alignment stays off for hosted models.** An embedding API returns no token states, so
   no node vectors: a config that names a hosted model and turns alignment on is refused,
   and the hosted adapter's `embed_nodes` raises.
4. **Vectors are cached by (embedder identity, SHA-256 of the embedded text).** The vector
   is per piece, raw, before any transform. The cache is shared across config versions and
   representations that embed the same text with the same embedder; only index builds use
   it, not checks. Nothing is evicted. Batch noise is accepted: a cached vector can differ
   from a fresh one by floating-point noise, measured as the pipeline reference records.
   A vector that is not finite is not cached.
5. **A build has a unique id, is published whole, and is never edited.** Every build
   writes its vectors under its own id, and the store keys units, statement runs and the
   index record by it; a build never changes another build's rows or files. The vector
   files, their folder and the two directories above it are synced first; one store
   transaction then adds the units and the record. A build with no record does not exist for
   a reader. The store runs in WAL mode with `synchronous=NORMAL`: a power loss may undo the
   last publication, but a record that survives has its files. Published rows and files are
   never patched: a unit's id holds its line numbers, so an edit would move every id below
   it.
6. **A reader works on one build, and fails safe if it goes.** It takes a record, then loads
   that record's vectors and reads that record's units, whatever is published meanwhile
   (`Store.use_build` makes the port stateful, so stages read units without knowing of
   builds). The store refuses to read units of a build it no longer holds, rather than leave
   them out as unknown; a check that meets that fails open.
7. **The build key is (commit, config version, embedder identity, index format number).**
   The format number is the constant `INDEX_FORMAT`, bumped by any toki change that alters
   units, vectors, statement runs or index records under an unchanged config version (a new
   statement-run length among them, [ADR-0036](./0036-copies-are-proven-by-normalised-hash-and-search-has-no-statement-windows.md), decision 12). toki's own version is not in the
   key, so an upgrade that changes none of them rebuilds nothing. A fitted transform is
   keyed by the same key less the commit. Because the identity holds the device, a build made
   on a GPU is not reused on a CPU, and the reverse.
8. **A command finds the build it needs, or makes it.** `check` (for its base), `sweep`
   (for its commit) and `index` look up the latest build with the key; when there is one,
   they use it and write and prune nothing. When there is none, they build it first.
   `toki index --rebuild` makes a new build even when one exists: the way to replace a
   damaged build. A base where no unit can be indexed is an outcome the command reports,
   not an error.
9. **A build runs outside the check's time budget, and fails as its command fails.** The
   check's clock (N2) starts after its base build is found or made; the build, and any wait
   for the lock, are outside it, bounded by `--wait`. The build reports progress through the
   callback (ADR-0033, decision 6). When the build fails, or the lock wait runs out, a check
   fails open (N6, exit 0, ADR-0039 decision 5), a sweep stops with a setup error and no
   report (ADR-0037, decision 6), and `index` exits 1.
10. **One lock per repository data directory, shared to use, exclusive to build.** A check,
    sweep or index holds the data directory's lock shared for as long as it uses a build,
    so checks run side by side and a sweep does not block them. Making a build takes an
    exclusive lock for its key, then looks again: when another process published that build
    meanwhile, it uses that one, so two first builds of one key build once. A waiter's clock
    restarts when the holder changes, so a queue of healthy runs does not time out. The
    system drops a lock when its process ends, however it ends. `flock` is needed, so POSIX
    and a file system that has it: elsewhere `index` fails and every `check` fails open.
11. **Pruning runs only when nobody else holds the lock, and otherwise skips.** After a
    command that made a build lets go of its shared hold, it prunes only if it can take the
    data directory's lock alone. Pruning removes every build of an index format other than
    the current one, and keeps, per key less the commit, the latest build of each of the
    `KEEP_COMMITS` most recently built commits (a constant in `pipeline.py`, whose value the
    [pipeline reference](../reference/diff-check-pipeline.md#composition-pipelinepy-and-clipy)
    owns); a commit's superseded builds go at once. Ranking is by when a commit was last
    built, not used, so a base every check reuses can be pruned while nobody holds the lock;
    its next check builds it again. Pruning removes the records, their units and runs in one
    transaction under `synchronous=FULL` before it deletes any file, so a stop in between
    leaves files without a record, never a record without files. It deletes only file names
    the index writes. Files without a record are told from a build being written by the
    lock: a build holds it from before it writes until it is published, so files found while
    pruning alone belong to a stopped build and go. A pruning failure does not fail the
    build, which is already published: the result says so. Suppressions, transforms, the
    event log and cached vectors are never pruned.
12. **The store has one schema and refuses any other.** A new store is made by one CREATE
    script at the current `SCHEMA_VERSION`; there are no in-place upgrades. A store of any
    other version, older or newer, is refused with a message that names its path, says
    what deleting it loses and that later runs rebuild the index, and gives the command to
    delete it; `toki status` reports a refused store. A
    schema change bumps the version. That no store or build is migrated is ADR-0039's
    compatibility policy (decision 11), not a rule of this ADR's own. The `verdicts` table,
    the judge's cache, is a leftover that no command reads or writes; it stays in the schema
    until the next schema change, which drops it.

### Alternatives considered

- **Keep `toki index` a step the user runs first.** The first thing a newcomer meets is an
  error that names a command they have not heard of.
- **One run at a time per repository.** Simple, but checks from parallel sessions queue
  behind each other, and behind a sweep.
- **Look again after publishing, and drop the second build.** Closes the double build only
  after both have embedded everything; a lock per key does not build twice.
- **toki's version in the build key.** Every upgrade would rebuild every base, though most
  change nothing the index holds.
- **Rank pruning by last use.** Needs a store write on every reuse; with the lock, pruning a
  base in use cannot happen, and a pruned base costs one rebuild.
- **Keep in-place schema upgrades.** About 120 lines and their tests, for data directories
  that ADR-0039's policy does not carry forward before 1.0.
- **Delete a store of another schema without asking.** It holds the event log and the
  suppression list, which are the user's to give up.
- **Keep "the identity is not in `Config`", with the instruction and a hosted model's
  settings as exceptions.** Two exceptions already outnumber the rule; the rule that holds
  is that the identity names whatever changes a vector, wherever it is set.
- **Drop the `verdicts` table now.** A schema change refuses every store in use, so every
  user loses their builds for a table that costs nothing; it goes with the next change made
  for its own reason.
- **Patch the index in place; cache by unit id or per config version; evict by age;
  vectors in SQLite; a pointer file naming the current build; a lock per build folder.**
  Rejected in ADR-0009 for the reasons it gives, which stand.

## Consequences

- **Positive:** the first check in a repository works with no setup; a sweep reuses the
  build a check made for the same commit and key; two sessions checking one repository
  build a base once and never prune it under each other; a toki change that alters builds
  bumps one number and old builds are not read; a GPU and a CPU build of one commit do not
  mix; a new instruction, limit or hosted model never reuses another's vectors; a new
  pruning count is a code change with no new ADR.
- **Negative / accepted trade-offs:** a first check, or one after a format bump, takes
  minutes, and the caller's review stage waits that long; a store of another schema must be
  deleted, losing its builds, vectors and event log; while checks run back to back, pruning
  keeps skipping and builds pile up until a quiet moment; config versions and embedders no
  longer used keep their builds; removing rows does not shrink `store.sqlite`; a data
  directory cannot go back to an older toki; library, driver and GPU versions are not in the
  identity; a hosted API pins no revision, so a model a service changes under one name
  reuses cached vectors and builds unnoticed; the unused `verdicts` table stays until a
  schema change.
- **Invariants this protects:** published rows and files are never edited; a record is
  written only after its files are synced; a reader reads units and vectors of one build;
  no build is pruned while another process holds the lock; files are deleted only with no
  record and no build being written; a build's key names its commit, config version,
  embedder identity and index format number; no vector is reused under an identity that
  differs in anything that changes it, a hosted model's token limit included; a check's
  time budget never includes a build; the store opens only its own schema.

## Decision map

Every decision of the ADRs this supersedes, and where it is now.

| Old decision | Now |
|---|---|
| ADR-0022 d1 (vectors cached by identity and text hash; per piece, raw; shared; builds only; no eviction; batch noise accepted) | d4; the measurement stays in the pipeline reference (stage 3, `VectorCache`) |
| ADR-0022 d1 (what a local identity covers; Voyage's is the model's name and width) | d1, with Voyage's as the adapter makes it |
| ADR-0022 d1 ("the identity is not in `Config`") | lapsed: replaced by d1's one definition, which names the config's settings that change a vector |
| ADR-0022 d2 (unique id, published whole, synced first, WAL) | d5 |
| ADR-0022 d3 (a reader works on one build; `use_build`) | d6 |
| ADR-0022 d4 (the build key; `INDEX_FORMAT`; toki's version not in it; transform keyed alike; GPU and CPU) | d7 |
| ADR-0022 d5 (find or make; `--rebuild`; a base with no unit is an outcome) | d8; "not an exit code" is ADR-0039 d5's |
| ADR-0022 d6 (outside the time budget; fails as its command fails) | d9, with ADR-0021 to ADR-0039 d5 and ADR-0015 d3 to ADR-0037 d6 |
| ADR-0022 d7 (one lock per data directory, shared to use, exclusive per key; clock restarts; `flock`) | d10 |
| ADR-0022 d8 (pruning only alone; what is kept; records before files; stopped builds' files) | d11; "the 5 most recently built commits" is `KEEP_COMMITS`, value in the pipeline reference (D2) |
| ADR-0022 d8 ("verdicts … are never pruned") | lapsed: no verdicts are kept since ADR-0027 |
| ADR-0022 d9 (a build pruned under its reader fails safe) | d6 |
| ADR-0022 d10 (published rows and files are never edited) | d5 |
| ADR-0022 d11 (one schema, refused otherwise, with what deleting loses and the command) | d12 |
| ADR-0022 d11 ("the cached verdicts", "re-judged") | lapsed: the judge is gone (ADR-0027); the `verdicts` table is a leftover (d12) |
| ADR-0022 context ("toki is new and needs no backward compatibility") | ADR-0039 d11, cited by d12 |
| ADR-0022 amendment 2026-12-08 (the identity carries the instruction's hash; an empty one leaves it unchanged) | d1 |
| ADR-0022 invariants | this ADR's invariants |
| ADR-0032 d3 (any model; the token limit from the config or the table; an unknown model is a problem; batch sizes outside the identity) | d2 |
| ADR-0032 d3 (the identity is the host, the model and, outside Voyage, the limit) | d1, as the adapter makes it: the label, the model, a pinned width, and the limit wherever tokens are counted as bytes |
| ADR-0032 d3 (a preferred list stays advice) | the [configuration reference](../reference/configuration.md#hosted-embedders) |
| ADR-0032 d4 (alignment stays off for hosted models) | d3 |
| ADR-0032 invariant (no vector cached under an identity whose limit was not the one it was embedded under) | this ADR's invariants |
| ADR-0032 invariant (`toki` never imports `experiments`) | ADR-0033 d5 and d7 |

ADR-0032's decisions 1, 2 and 5 and its other invariants went to ADR-0034, as that ADR's
map says.

## References

- [ADR-0022](./0022-index-builds-on-demand-under-a-lock.md) and
  [ADR-0032](./0032-hosted-embedders-are-reported-not-approved.md): the decisions this
  supersedes; [ADR-0009](./0009-vector-cache-and-build-scoped-index.md) and
  [ADR-0013](./0013-index-if-missing-reuses-a-published-build.md), with their measurements.
- [Pipeline reference](../reference/diff-check-pipeline.md): stage 3 and the vector cache,
  composition (finding, making and pruning builds; `KEEP_COMMITS`), the FAISS index, the
  SQLite store, the embedders' identities.
- [Configuration reference](../reference/configuration.md#hosted-embedders): the hosted
  embedder's settings, the token limit and the preferred list.
- `src/toki/pipeline.py` (`build_index`, `find_build`, `using_build`, `old_builds`,
  `KEEP_COMMITS`, `embedder_identity`), `src/toki/model/records.py` (`BuildKey`,
  `INDEX_FORMAT`), `src/toki/adapters/hf_embedder.py` and
  `src/toki/adapters/openai_embedder.py` (`identity_of`), `src/toki/adapters/sqlite_store.py`
  (`SCHEMA_VERSION`), `src/toki/adapters/faiss_index.py`, `src/toki/adapters/home.py`
  (`locked`, `key_lock`).
