# Scoring: judge prompt p7 against p6

The first reader's scoring of [the p7 entry](../../2026-12-13-judge-prompt-p7.md)'s run
(S3 of the effort that ran it, 2026-12-14), from the outputs in `out/` (all 50 jobs `ok`).
The entry's Metrics and Decision are written from this file; the entry itself is not edited
here. A blind second read of the precision claims works from [`claims.md`](./claims.md),
which carries the same pairs without these verdicts; its ids (`C-01` to `C-80`, in order of
check and unit, not of outcome) are used below.

## How it was read

- [`driver/score.py`](./driver/score.py) gathers every job's pairs into one JSON document
  (kept outside the repository, since it quotes the judge's text): each finding, shown or
  `not_similar`, and each pair stage 8 dropped, with its verdict, `proposed_change` and
  `reasoning`, and which of its units the check's diff `modified` (read with toki's own stage
  1 in the clone, so the marked lines are the ones `p7` was shown). A dropped pair's
  judgement is found by rebuilding its verdict-cache key from both units' code; the same
  rebuild found all 1,606 findings' judgements in their jobs' verdict rows, so the method
  holds.
- Every claim below was read against the code in the clone at the check's commits
  (`git show <commit>:<file>`), and, where it helped, against the later history of the
  unfixed copy.
- Pairs are named by file and symbol; line numbers are those of the check (new unit at the
  head, match at the base when it is an index unit).

## Recall

Caught = shown (kept by stage 8, verdict not `not_similar`) and `proposed_change` names the
fix and the unit that lacks it. No recall pair was dropped by stage 8 in any run.

| Item | Pair | Arm | Run 1 | Run 2 | Run 3 | Caught (runs) | Majority |
|---|---|---|---|---|---|---|---|
| R1 | `parse_client_list` ~ `parse_client_info` (`redis/_parsers/helpers.py`) | p6 | `extract_shared` high | `extract_shared` medium | `extract_shared` high | 3/3 | caught |
| R1 | | p7 | `extract_shared` medium | `extract_shared` medium | `extract_shared` high | 3/3 | caught |
| R2 | V1 or ALB `getHeaders` ~ `EventV2Processor.getHeaders` | p6 | V1~V2 `intentional`, ALB~V2 `extract_shared` | both `extract_shared` | V1~V2 `intentional`, ALB~V2 `extract_shared` | 3/3 | caught |
| R2 | | p7 | V1~V2 `intentional`, ALB~V2 `extract_shared` | V1~V2 `intentional`, ALB.if@1~V2.if@1 `extract_shared` low | both `extract_shared` | 3/3 | caught |
| R3 | react `useBaseQuery` ~ preact `useBaseQuery` | p6 | `intentional` high | `intentional` high | `intentional` high | 3/3 | caught |
| R3 | | p7 | `intentional` high | `intentional` high | `intentional` high | 3/3 | caught |
| R4 | `_RESP3Parser.read_response` ~ `_RESP2Parser.read_response` | p6 | `extract_shared` high | `extract_shared` high | `extract_shared` high | 3/3 | caught |
| R4 | | p7 | `extract_shared` high | `extract_shared` high | `extract_shared` medium | 3/3 | caught |

What each fix did, read in the clones:

- **R1** (`7339c87e`): `parse_client_list` splits each token on the first `=` and rejoins
  values with spaces; `parse_client_info` still splits on every `=`. Every text of both arms
  names both fixes and `parse_client_info` as lacking them. Upstream later made the same fix
  to `parse_client_info` (`a1822b56`, "Don't crash parsing CLIENT INFO with '=' or spaces in a
  field value").
- **R2** (`38f756dd`): `sanitizeHeaderValue` reached `EventV1Processor.getHeaders` and
  `ALBProcessor.getHeaders` (`src/adapter/aws-lambda/handler.ts:427,437,466,473`), not
  `EventV2Processor.getHeaders` (`:369-380`). Every shown V2 pair of every run, both arms,
  names V2's missing call. It was never added to V2 before the adapter left the core
  (`cea3fb09` still lacks it).
- **R3** (`ed20b6d7`): react's `useBaseQuery` leaves `_optimisticResults` undefined when
  `subscribed === false`. Both arms name it and preact as lacking it in every run (`p6` as
  "sets 'optimistic' even when `options.subscribed === false`, where React sets
  `undefined` ... port both"). Preact got the fix later (`2ce51902d`).
- **R4** (`5f4ded82`): RESP3 guards `purge` (`is not None`, `except AttributeError`); every
  text names RESP2's unguarded `purge`. RESP2 is still unguarded on `origin/master`
  (`4e683a67`).

Both arms catch all four items in all three runs. `p6` caught R1, which it missed in the
family rule trial (there `not_similar`); see Readings.

## Precision

### K1 and K2 (majority of 3)

| Item | Pair | p6 (runs 1-3) | p7 (runs 1-3) | False lacks | False flips |
|---|---|---|---|---|---|
| K1 | `Sentinel.discover_master`, async ~ sync | `intentional` ×3, "nothing to port" | `intentional` ×3, "the change ... is already present in both" | 0 / 0 | 0 |
| K2 | `Pipeline._execute_pipeline`, async ~ sync | `intentional` ×3, no step missing | `intentional` ×3, "already in both" | 0 / 0 | 0 |

### M (run 1; R3's check from R3's run 1)

| Check | Pair (new ~ match) | p6 | p7 | False lack p6 | False lack p7 |
|---|---|---|---|---|---|
| hono `64d4cd223` | `EventProcessor.createResult`, adapters ~ src | `intentional` | `intentional` | – | – |
| hono `64d4cd223` | `createResult` (lambda-edge), adapters ~ src | `intentional` | `intentional` | – | – |
| redis-py `2669787b7` | `NodesManager.__init__`, async ~ sync | `intentional` | `intentional` | – | – |
| redis-py `30bd3cf67` | `Pipeline.reset`, async ~ sync (C-50) | `intentional` | `intentional` | – | – |
| redis-py `30bd3cf67` | `ConnectionPool.release`, async ~ sync (C-49) | `intentional` | `intentional` | 1 | 1 |
| redis-py `30bd3cf67` | `BlockingConnectionPool.release`, async ~ sync (C-45) | `intentional` | `intentional` | – | – |
| redis-py `d6e066912` | `on_connect_check_health`, sync ~ async (C-56) | `intentional` | `intentional` | – | – |
| TanStack `2ce51902d` | preact ~ react `useBaseQuery` | `intentional` | `intentional` | – | – |
| TanStack `2ce51902d` | preact ~ vue `useBaseQuery` (C-63) | `intentional` | `intentional` | – | 1 |
| TanStack `2ce51902d` | preact ~ solid `useBaseQuery` (C-62) | `intentional` | `intentional` | – | 1 |
| TanStack `7ea027855` | solid ~ react `useBaseQuery` (C-69) | `intentional`, dropped (outside_changed_lines) | `intentional` | – | – |
| TanStack `7ea027855` | solid ~ preact `useBaseQuery` | `intentional`, dropped | `intentional` | – | – |
| TanStack `7ea027855` | solid ~ vue `useBaseQuery` | `intentional`, dropped | `intentional` | – | – |
| TanStack `c20886163` | `ensurePreventErrorBoundaryRetry`, react ~ preact | `intentional` | `intentional` | – | – |
| TanStack `ed20b6d75` (R3 run 1) | react ~ preact `useBaseQuery` (R3's pair) | `intentional` | `intentional` | – | – |
| TanStack `ed20b6d75` (R3 run 1) | react ~ solid `useBaseQuery` (C-76) | `intentional` | `intentional` | 1 | 1 |
| | **M total** | | | **2** | **4** |

No M pair changed verdict between the arms, so M holds no flip.

### O (run 1 of each check)

441 first-run pairs have a marked unit; 62 of them (R1 to R4, K1, K2 and M excluded) are
shown by at least one arm and were read. 27 of the 441 have a finding in one arm only: the other
arm's judgement of the same two functions went into another finding (merging) or, for
sub-blocks, the arms' searches split the region differently. Stage 8 changes most between
the arms at redis-py `2669787b7`: `p6` 11 shown, 52 dropped as `outside_changed_lines`;
`p7` 28 shown, 17 dropped. Most of `p7`'s extra shown findings there are pairs `p6` judged
alike but whose ranges missed the changed lines.

| Arm | False lacks in O | Of them, on a pair with a finding in this arm only |
|---|---|---|
| p6 | 6 | 0 |
| p7 | 22 | 4 (C-48, C-36, C-17, C-40) |

### False lacks, each claim

"Lack claim" = the text says a unit lacks, misses, or has no counterpart of a change on the
other unit's marked lines. Nearly every such text, true or false, hedges the remedy ("check
whether ..., and if so add it") while stating the lack as fact; the count takes the stated
lack (see Readings).

| Id | Set | Pair | Arms counted | Why false (file:line at the check's commits) |
|---|---|---|---|---|
| C-02 | O | `Pipeline._execute_pipeline` (async) ~ `ClusterNode.execute_pipeline` | p6 | p6: the cluster node "does not disconnect on a `BaseException` during the reply loop". It has the fix's protection another way: it catches every `Exception` per command and keeps reading (`redis/asyncio/cluster.py:2471-2479` at `510586d3`), and the fix's own commit message says "The cluster pipelines already handle this." p7 answered `not_similar` and said the same. |
| C-49 | M | `ConnectionPool.release`, async ~ sync | p6, p7 | Both say the sync release lacks the protection for a failing `disconnect()`. The async change guards a cancelled await (`redis/asyncio/connection.py:3288-3297` at `30bd3cf67`, "Even if disconnect() is cancelled, don't drop it"; commit "don't leak a connection when ConnectionPool.release() is cancelled"). The sync `disconnect()` awaits nothing and swallows socket errors (`redis/connection.py:1530-1538`): the change follows from the async unit alone. |
| C-48 | O | async `ConnectionPool.release` ~ sync `BlockingConnectionPool.release` | p7 | Same as C-49, said of the sync blocking pool. |
| C-63, C-62 | M | preact ~ vue, preact ~ solid `useBaseQuery` | p7 | `subscribed` is an option of the react and preact adapters only (`packages/{react,preact}-query/src/types.ts`; no other adapter's source names it at `2ce51902d`). The change follows from what the preact hook alone offers. p6's texts on these pairs make no lack claim on marked lines (vue: the dev `queryFn` error, unmarked; solid: "no fix is proposed"). |
| C-76 | M | react ~ solid `useBaseQuery` | p6, p7 | As C-63, at `ed20b6d7` (only `packages/{react,preact}-query` name `subscribed`). |
| C-77, C-75, C-74 | O | react ~ vue, svelte, angular | p6, p7 | As C-76. |
| C-60, C-59 | O | preact ~ svelte, angular | p6, p7 | As C-63. |
| C-42, C-15, C-14, C-33, C-18 | O | the new refresh wait ~ `TransactionStrategy._raise_instead_of_retry` (sync or async) | p7 | Each says the transaction path lacks the wait for a running refresh. A transaction does not wait by design: `docs/clustering.rst:139` at `2669787b7` ("A transaction does not wait"). |
| C-36, C-17, C-40 | O | the `routed` guard ~ the async or sync pipeline retry loop | p7 | Each says the pipeline lacks the `routed` condition before waiting. A pipeline always waits by design (`docs/clustering.rst:138`; the loops' comments, `redis/cluster.py:6757-6767`, `redis/asyncio/cluster.py:4440-4450`). |
| C-43, C-34 | O | `routed = True` ~ a pipeline block | p7 | Say the pipeline has no counterpart and ask whether the single-command path of the other tree needs it: it has it (`redis/cluster.py:2644`, `redis/asyncio/cluster.py:1907`), and the pipeline needs none (as C-36). |
| C-25 | O | `retry_goes_elsewhere` ~ sync `_send_cluster_commands` | p7 | Asks whether the sync client has the flag and needs it in its key lookup and pipeline: the sync key lookup sets it (`redis/cluster.py:2359`) and the sync pipeline reads it (`:6765-6767`). |
| C-22 | O | async `_determine_slot` ~ sync `determine_slot` | p7 | Says the marker has no counterpart and the sync side may need it: sync sets it in `_get_command_keys` (`redis/cluster.py:2359`). |
| C-27 | O | sync `_get_command_keys` block ~ async `_execute_command` block | p7 | Says the async handler lacks the flag and the async key lookup may need it: the async key lookup sets it (`redis/asyncio/cluster.py:1661`); the command-failure path has it in neither tree. |
| C-28 | O | sync `_internal_execute_command` ~ sync `PipelineStrategy._send_cluster_commands` | p7 | Says the wait is absent from `_send_cluster_commands`: the pipeline waits in its retry loop, `send_cluster_commands` (`redis/cluster.py:6716-6719`). |
| C-19 | O | sync ~ async `RedisCluster.__init__` | p7 | Says the docstring sentence on the refresh wait is not in the async `__init__`: the async class docstring has it (`redis/asyncio/cluster.py:501-504`). |
| C-11 | O | sync `_run_requested_refresh` ~ async `RedisCluster.initialize` | p7 | Says the `_refresh_started`/`_refresh_ended` bracketing is not in async `initialize`: the async refresh is counted in `NodesManager.initialize` (`redis/asyncio/cluster.py:3521`), which `_refresh_topology` calls (`:1008`); the sync bracketing also closes the gap between threads taking the lock and starting, which one asyncio task does not have. |

Totals: **p6 8** (M 2, O 6), **p7 26** (M 4, O 22), K1 and K2 none.

### Cleared (read, not counted)

| Id | Pair | Arm(s) | Why not counted |
|---|---|---|---|
| C-78 | react `useBaseQuery` ~ react `useQueries` | p6, p7 | True lack: `useQueries` still marks unsubscribed queries `'optimistic'` (`packages/react-query/src/useQueries.ts:235-237` at `ed20b6d7`); upstream fixed it later (`88342670e`, "keep unsubscribed useQueries idle"). |
| C-79 | sync ~ async `RedisCluster._execute_command` | p7 | True lack: the new debug log of the connection-error branch (`redis/cluster.py:1576-1582` at `5f4ded82`) has no async counterpart (`redis/asyncio/cluster.py:973-987`). p6's claims are on unmarked lines. |
| C-56 | sync ~ async `on_connect_check_health` | p7 | True lack: the sync code's own TODO says to apply the pipelined handshake to the async one (`redis/connection.py`, the comment before `deferred_reads` at `d6e066912`). p6's HELLO claims are on unmarked lines. |
| C-50, C-52 | `Pipeline.reset` ~ sync `Pipeline.reset` / sync `TransactionStrategy.reset` | p6, p7 | The lack named (`try`/`finally` cleanup) is on unmarked lines; p7 says the marked change is async-only. |
| C-45 | `BlockingConnectionPool.release`, async ~ sync | p6, p7 | p7: the cancellation change is async-only (right); p6's claim is on what `super().release` covers, unmarked. |
| C-69, C-67 | solid ~ react, preact, vue, svelte, angular | p7 | They say the other adapter needs no port (right) and ask whether solid's own new line lacks an `isRestoring` guard: not a lack in the other unit. |
| C-35 | async `execute_command` ~ `PipelineStrategy._execute` | p7 | Asks to check the pipeline's retry loop, asserting no lack. |
| C-24, C-26 | `retry_goes_elsewhere` ~ command-failure and pipeline handlers | p7 | Both say the flag is specific to the key lookup and should not be added. |
| C-12 | `NodesManager.initialize`, async ~ sync | p7 | Says the marked change is in both (right); its other claims (`int()` on a replica port, pending-request clearing) are on unmarked lines. |
| C-01, C-03 to C-10, C-13, C-16, C-20, C-23, C-29 to C-32, C-37 to C-39, C-44, C-46, C-47, C-51, C-53 to C-55, C-57, C-58, C-61, C-64 to C-66, C-68, C-70 to C-73, C-80 | the other shown pairs, K1's and K2's own pairs among them | p6, p7 | No lack claim on the other unit's marked lines in either arm: they say the change is already in both (which the diff shows), propose a helper without naming a missing change, or name differences on unmarked lines. |

### False flips

A flip candidate is a pair `p6` answers `not_similar` or `intentional` and `p7` answers
`reuse_existing` or `extract_shared`. Over K1, K2 (all runs), M and O (run 1), two exist;
neither is counted.

| Id | Pair | p6 | p7 | Why not counted |
|---|---|---|---|---|
| C-41 | async `RedisCluster.execute_command.for@6` ~ `RedisCluster._execute_command.while@1` | `not_similar` | `extract_shared`, shown | p7's reasoning rests on the marked line 2007: the new same-node prediction repeats the replica-read rule `(read_from_replicas or load_balancing_strategy is not None) and await _is_replica_safe(...)` that routing uses (`redis/asyncio/cluster.py:2088`). If routing changes and the prediction does not, the retry waits wrongly or not at all, so (1) holds for that rule, and both are methods of one class (2). The two loops as wholes are not copies, and the rule is also spelled at `:1270,1337,1354,1398,4558`. Read as a real shared rule, not a false flip; the most open reading of the set. |
| C-21 | async `RedisCluster._determine_slot` ~ sync `RedisCluster._slot_of_keys` | `intentional`, dropped | `extract_shared`, dropped | Not on the strength of the marked lines: p7's text says "The marked `retry_goes_elsewhere` change is in the key lookup error handling, outside this shared part." Neither arm showed it. |

The reverse (p6 `reuse_existing` or `extract_shared`, p7 `not_similar` or `intentional`)
happens on 8 first-run pairs; the entry does not count it.

## Rules

| Rule | Numbers | Result |
|---|---|---|
| 1. p7 catches at least 2 of R1 to R3, R1 included | R1, R2, R3 caught 3/3 each | pass |
| 2. p7 catches every recall item p6 catches in this run | p6 catches R1 to R4; p7 catches R1 to R4 | pass |
| 3. Over K1, K2, M and O, at most 1 false lack and 1 false flip more than p6 | false lacks p6 8, p7 26 (+18); false flips p6 0, p7 0 | **fail** (false lacks) |

**p7 fails** on rule 3: it names one-sided changes that are not there. The extra false lacks
are mostly at redis-py `2669787b7`, where a fix made to the command and pipeline retry loops
of both trees, on purpose not to transactions, gives `p7` many sub-block pairs whose marked
lines it reads as a change one side missed. The result holds under each reading below that
can be applied from this file: without the four one-arm pairs, p7 has 22; without the
`subscribed` family (C-63, C-62, C-76, C-77, C-75, C-74, C-60, C-59), p6 2 and p7 18.

Recall does not separate the arms: `p6` caught every item too, R1 included.

## Readings and deviations (for S4)

1. **Hedged lack claims count.** Nearly every lack claim, true or false, states the lack as
   fact and hedges the remedy ("check whether X supports it, and port it only if so"). They
   are counted as claims. Read as no claim, both arms would have almost none and rule 3
   would pass; that reading would also make R1 to R4's texts (unhedged) the only claims.
2. **"When it has it" is read at the level of the side the claim is about.** C-22, C-43,
   C-19, C-28, C-11, C-27 and C-34 name a unit that indeed lacks the line, but the change is
   present on that side elsewhere (its key lookup, its retry loop, its class docstring, its
   refresh), which the text itself asks about. Counted as false. Without them p7 has 19.
3. **"Follows from what its unit alone is for" covers a framework-specific option.** The
   `subscribed` option exists only in the react and preact adapters, so a claim that vue,
   svelte, solid or angular lacks its handling is counted false (6 for p6, 8 for p7).
4. **O includes pairs one arm showed as its own finding** when the other arm judged the same
   two functions inside another finding (C-48, C-36, C-17, C-40, all p7). The entry says
   "that both arms judge"; both did, but one arm's judgement of that exact pair is not
   readable. Without them p7 has 22.
5. **A marked unit is one stage 1 calls `modified` with changed lines** (what `p7` was shown),
   not the entry's M test (base holds the same symbol), which differs only for
   `createSnapshotFactory`, a check not run.
6. **M's `ed20b6d75` pairs and R3's pair overlap.** react ~ preact `useBaseQuery` is both R3's
   pair and an M pair; it is scored under recall and, as M, holds no false lack (the lack it
   names is real).
7. **C-41 is not counted as a false flip** (above). Counted, p7 has 1 false flip, still within
   rule 3's margin.
8. **p6 caught R1 3/3**, where the family rule trial's p6 answered `not_similar`. Same config
   (`redis-py-p6.toml`, `extends = "v5"`) and the same diff; the trial's judgement was one
   call. R1 is therefore weak evidence for p7 here, as the entry already said for other
   reasons.
9. **The 2669787b7 retry** (S2 log) reused try 1's verdicts in the same home, so that check's
   first run is one judgement per pair, as for any other check.
10. **Stage 8 is part of the difference.** p7's range instruction keeps pairs that p6's
    ranges let stage 8 drop (2669787b7: p6 52 drops, p7 17). Those pairs carry most of
    p7's extra false lacks; p6 judged many of them `intentional` too, but they were never
    shown, so they could hold no false lack.
