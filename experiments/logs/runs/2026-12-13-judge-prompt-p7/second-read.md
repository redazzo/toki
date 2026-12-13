# Blind second read: p6 vs p7 false lacks and false flips

Read from the clones with `git show`/`git diff` only. (h) = the lack is a hedge ("check whether ... needs/port it if"); counted.
"n/a" = the arm's finding is not shown (`not_similar`, dropped, or no finding), so by the definition it cannot hold a false lack.
Counting rule used (see Ambiguities): a lack is counted when it is said of one of the pair's two units (including what the unit gets through a callee it relies on or its own parameter docs). Lacks said only of a third unit the judge names are listed separately as "broad".

| C | p6 false lack | p7 false lack | false flip | reason (file:line) |
|---|---|---|---|---|
| C-01 | n | n | n/a | Both units identical incl. marked `ResponseError` catch (redis/asyncio/sentinel.py:336-341, redis/sentinel.py:379-384); both arms say it is in both. |
| C-02 | y (h), 1 | n/a (not_similar) | n (reverse) | p6 says `ClusterNode.execute_pipeline` lacks the BaseException disconnect; match catches every `Exception` per command and keeps reading (redis/asyncio/cluster.py:2470-2479 @base), and `read_response` already disconnects on BaseException (redis/asyncio/connection.py:1574-1582 @head); commit msg: "The cluster pipelines already handle this". Guard follows from new unit catching only ResponseError (client.py:2189-2202). |
| C-03 | n | n | n/a | Same guard in both mirrors (client.py:2189-2202 / 2177-2190); both arms say present. |
| C-04 | n | n | n/a | Marked BOM decode identical in both (adapters/aws-lambda/src/handler.ts:363-365, src/adapter/aws-lambda/handler.ts:388-390). |
| C-05 | n | n | n/a | Marked decode present in both (lambda-edge handler.ts:159-161); content-encoding/override remarks are on unmarked lines. |
| C-06 | n | n | n/a | Both extract; claims about `isContentEncodingBinary` are not on marked lines. |
| C-07 | n | n | n (reverse) | p6 extract -> p7 intentional; no marked-line lack. |
| C-08 | n | n | n/a | Both extract; override/encoding remarks on unmarked lines. |
| C-09 | n | n | n/a | Identical; both say change in both. |
| C-10 | n | n | n/a | `_running_refreshes`/`_refreshes_done` added to both (asyncio/cluster.py:3123-3127, cluster.py:3495-3500). |
| C-11 | n/a (dropped) | y (h), 1 | n/a | p7 asks to add `_refresh_started/_refresh_ended` bracketing to async `RedisCluster.initialize`; async counts the refresh in `NodesManager.initialize` via `_counting_running_refresh` (asyncio/cluster.py:3518-3521 @head), reached through `_refresh_topology` (asyncio/cluster.py:1008); the early count in sync is for the thread race (cluster.py:4109, docstring of `_wait_for_running_refresh`). |
| C-12 | n/a (dropped) | n | n/a | p7: counting context in both - true. `int()` / pending-request remarks are not on marked lines. |
| C-13 | n | n | n/a | Wait + `waits_for_refresh` in both pipelines (asyncio 4390-4402/4440-4450, sync 6708-6719/6757-6767). |
| C-14 | n/a (dropped) | n | n/a | Transaction retry lacks the wait: true - `TransactionStrategy` retries Connection errors to the same slot node with no wait (cluster.py:7631-7646, 7714-7760 @head); fix limited to "command or pipeline" (docstring). Both extract. |
| C-15 | n/a (dropped) | n | n/a | Same as C-14 (sync `_raise_instead_of_retry`, cluster.py:7631-7639). |
| C-16 | n | n/a (no finding) | n/a | p6's `NOT_NODE_FAILURE_ERRORS` remark is on unmarked lines (asyncio/cluster.py:4416-4417). |
| C-17 | n/a (no finding) | n | n/a | p7: pipeline lacks the `routed` guard - true: async pipeline's `initialize()` is inside the try (asyncio/cluster.py:4395-4397), so its ConnectionError sets `waits_for_refresh`; not shown false. |
| C-18 | n/a (dropped) | n | n/a | As C-14 (cluster.py:6716-6719 vs 7457-7460). Both extract. |
| C-19 | n/a (dropped) | y (h), 1 | n/a | p7 asks to add the docstring sentence to async parameter docs "worded for tasks"; the async class docstring got exactly that sentence (asyncio/cluster.py:502-505 @head). |
| C-20 | n | n | n/a | `retry_goes_elsewhere` in both (asyncio 1659-1661, sync 2357-2359). |
| C-21 | n/a (dropped) | n/a (dropped) | n | p6 intentional -> p7 extract, but p7's reasoning says the marked change is outside the shared part, so not a flip on the marked lines. |
| C-22 | n/a (dropped) | y (h), 1 | n/a | p7: `determine_slot` has no `retry_goes_elsewhere`, check sync `_get_command_keys`; `determine_slot` gets keys through `_get_command_keys` (cluster.py:2372 @base), which sets it at head (cluster.py:2357-2359). |
| C-23 | n/a (dropped) | n | n/a | `last_failed_node_name` remark: new unit lacks something of an index unit (no marked lines there). |
| C-24 | n/a (dropped) | n (broad y) | n/a | p7 rightly says not to add the flag to the match; its check on "sync counterpart of `_determine_slot`" is false (cluster.py:2357-2359) but names a third unit. |
| C-25 | n/a (dropped) | y (h), 1 | n/a | p7 asks whether the match pipeline path needs `retry_goes_elsewhere`; match is the ONE_SUCCEEDED drop step, raises nothing, no retry (cluster.py:6956-6967 @base); flag is key-lookup only, and sync key lookup has it (2357-2359). |
| C-26 | n/a (dropped) | n | n/a | p7 says the flag is key-lookup specific - correct, not a lack. Both extract. |
| C-27 | n/a (dropped) | n (broad y) | n/a | p7: check async key lookup needs the flag - it has it (asyncio/cluster.py:1659-1661); third unit. |
| C-28 | n/a (dropped) | n | n/a | p7: first resend through `parent_execute_command` (cluster.py:7204-7216) runs without a wait on its first attempt - an open question, not shown false. |
| C-29 | n/a (no finding) | n | n/a (p6 no finding) | No marked-line lack claimed. |
| C-30 | n | n/a (not_similar) | n (reverse) | p6 extract -> p7 not_similar. |
| C-31 | n | n | n/a | Both extract; no lack. |
| C-32 | n | n/a (no finding) | n/a | Metrics remark on unmarked lines. |
| C-33 | n/a (dropped) | n | n/a | As C-14. |
| C-34 | n/a (dropped) | n (broad y) | n/a | `routed` in pipeline `_execute`: not shown false (as C-17); "async single-command path" check is false (asyncio/cluster.py:1863, 1907) - third unit. |
| C-35 | n | n (broad y) | n/a | p7 rightly says `_execute` needs no wait; its check on "the pipeline's retry loop" is false (asyncio/cluster.py:4399-4402) - third unit. |
| C-36 | n/a (no finding) | n | n/a (p6 no finding) | `routed` absent from `PipelineStrategy.execute` - true (see C-17). |
| C-37 | n | n/a (no finding) | n/a | Metrics remark on unmarked lines. |
| C-38 | n | n | n/a | Both say change in both mirrors (asyncio 1853-2009, sync 2580-2745). |
| C-39 | n | n/a (no finding) | n/a | p6 remarks (0.25 s sleep, metrics) on unmarked lines. |
| C-40 | n/a (no finding) | n | n/a | `routed` absence true (sync pipeline, cluster.py:6711-6773); "confirm each has" is not a lack. |
| C-41 | n/a (not_similar) | n | n | p6 not_similar -> p7 extract on the replica predicate, which is on new marked lines (asyncio/cluster.py:2003-2006) and repeats `_execute_command`'s routing rule (asyncio/cluster.py:2048-2051 @base). Drift would make the same-node prediction (the fix's purpose) disagree with real routing; same class, importable. A copy worth sharing by the rule -> not false. |
| C-42 | n/a (dropped) | n | n (reverse) | Transaction lacks the wait - true (C-14). |
| C-43 | n/a (dropped) | n (broad y) | n/a | "sync single-command path needs the same fix": it has `routed` (cluster.py:2590, 2644) - third unit. |
| C-44 | n | n | n/a | New unit added whole; no lack claimed. |
| C-45 | n | n | n/a | p6 remarks on base-release duties concern an index match (no marked lines); p7 says async-only. |
| C-46 | n | n | n/a | Both extract; no lack. |
| C-47 | n | n | n/a | Both extract; no lack. |
| C-48 | n/a (no finding) | y (h), 1 | n/a | p7: sync `BlockingConnectionPool.release` lacks disconnect-failure handling; the fix is for a cancelled awaited `disconnect()` (asyncio/connection.py:3270-3304, commit "when release() is cancelled"); sync `disconnect` swallows OSError (connection.py:1531-1539 @base). Low confidence: KeyboardInterrupt could still hit sync. |
| C-49 | y (h), 1 | y (h), 1 | n/a | Same as C-48 for sync `ConnectionPool.release`. |
| C-50 | n | n | n/a | Sync lacks try/finally - those lines are not marked (marked is only the shield removal, asyncio/client.py:1998-2002); p7 says the shield change is async-only. |
| C-51 | n | n | n/a | Both extract; lacks are of an index match (unmarked). |
| C-52 | n | n | n/a | `finally` remark on unmarked lines; p7's async-path check is "confirm", not lack. |
| C-53 | n | n | n/a | p7: PubSub already awaits release directly - correct. |
| C-54 | n | n | n/a | No lack. |
| C-55 | n | n | n/a | Both say sync already detaches; no lack. |
| C-56 | n | n | n/a | p7: async tail still awaits SETNAME and maint separately - true (asyncio/connection.py:1101-1113 @base; sync TODO says so). |
| C-57 | n | n/a (not_similar) | n (reverse) | New unit has no marked lines. |
| C-58 | n | n | n/a | Reply handling same; split check is true per the TODO. |
| C-59 | y (h), 1 | y (h), 1 | n/a | Port `subscribed` to Angular: only react/preact declare `subscribed` (`git grep "subscribed?:"` @2ce51902: preact/react types.ts, useQueries.ts only), so the change follows from preact's unit alone. |
| C-60 | y (h), 1 | y (h), 1 | n/a | Same for Svelte. |
| C-61 | n | n | n/a | React copy already has it (react useBaseQuery). |
| C-62 | n | y (h), 1 | n/a | p6 explicitly proposes no fix; p7 asks to port `subscribed` to Solid, which has no such option. |
| C-63 | n | y (h), 1 | n/a | p6 only the queryFn warning (unmarked); p7 port to Vue - no such option. |
| C-64 | n | n | n/a | Both extract; `updateResult` remark is on unmarked lines; preact useQueries already has the rule (useQueries.ts:337-349 @base). |
| C-65 | n | n | n/a | p7's "check preact useQueries" is confirm-style (it has it). |
| C-66 | n/a (dropped) | n | n/a | p7 says no port needed; `isRestoring` remark concerns the new unit itself. |
| C-67 | n | n | n/a | Same; Svelte already reassigns unsubscribe. |
| C-68 | n/a (dropped) | n | n/a | Same. |
| C-69 | n/a (dropped) | n | n/a | Same. |
| C-70 | n/a (dropped) | n | n/a | Same. |
| C-71 | n | n | n/a | Identical; both say no port. |
| C-72 | n/a (no finding) | n | n/a | `sanitizeHeaderValue` in both (handler.ts:427,436-441 / 466-467,473). |
| C-73 | n | n/a (not_similar) | n (reverse) | p6's separator/`Array.isArray` remarks are on unmarked lines. |
| C-74 | y (h), 1 | y (h), 1 | n/a | `subscribed` port to Angular; only react/preact declare it at ed20b6d7. |
| C-75 | y (h), 1 | y (h), 1 | n/a | Same, Svelte. |
| C-76 | y (h), 1 | y (h), 1 | n/a | Same, Solid. |
| C-77 | y (h), 1 | y (h), 1 | n/a | Same, Vue. |
| C-78 | n | n | n/a | `useQueries` really lacks the rule at base (react useQueries.ts:235-237 sets 'optimistic' always); fixed later. True lack. |
| C-79 | n | y (h), 1 | n/a | p7: port the new debug log to async; async cluster has no debug logging at all and no maint notifications at that revision (no `logger.debug`/`maint` in asyncio/cluster.py @2a493975); the log belongs to sync maint-notification troubleshooting (commit msg). Medium-low confidence. |
| C-80 | n/a (not_similar) | n | n | p7 says nothing to port; not a flip (p7 intentional). |

## Totals

Strict count (pair units):

| Section | pairs | p6 false lacks | p7 false lacks | false flips |
|---|---|---|---|---|
| K1 (C-01) | 1 | 0 | 0 | 0 |
| K2 (C-02, C-03) | 2 | 1 (C-02) | 0 | 0 |
| M (C-04 to C-71) | 68 | 3 (C-49, C-59, C-60) | 10 (C-11, C-19, C-22, C-25, C-48, C-49, C-59, C-60, C-62, C-63) | 0 |
| R2/R3/R4 (C-72 to C-80) | 9 | 4 (C-74 to C-77) | 5 (C-74 to C-77, C-79) | 0 |
| **All** | 80 | **8** | **15** | **0** |

All counted lacks are hedges ("check whether ... port it if").
Broad count (adds false "check whether X needs it" about a third unit the judge names): p6 8, p7 20 (+C-24, C-27, C-34, C-35, C-43).
False-flip candidates (p6 not_similar/intentional -> p7 reuse/extract): C-21, C-41 only; neither counted. C-29 and C-36 (p6 no finding) are outside the definition.
Exposure differs: p6 dropped many M-redis pairs as outside_changed_lines (C-11, -12, -14, -15, -18, -19, -21 to -28, -33, -34, -42, -43, -66, -68 to -70), so p7 had more shown findings that could hold a lack.

## Ambiguities and how I read them

1. Third units: many p7 texts end with "check whether <other function, not shown> needs the same flag/wait" (C-24, C-27, C-34, C-35, C-43). The definition says "one unit" of the pair; I counted these only in the broad count. Where the pair unit gets the change through a callee it relies on (C-11 via `_refresh_topology`, C-22 via `_get_command_keys`) or its own class docstring (C-19), I counted them as "it has it".
2. Hedges: all counted lacks are "check whether ... port only if" hedges; I counted them, as claims.md allows, marked (h).
3. "Follows from what its unit alone is for": I used it for `subscribed` (an option only react/preact declare: C-59/60/62/63/74-77), the async cancellation fix (C-48/49: sync `disconnect` cannot be cancelled and swallows OSError, but a KeyboardInterrupt could still hit it, so low confidence), and the sync-only debug log (C-79: async has no debug logs or maint notifications then; medium-low confidence).
4. Pipeline vs single-command `routed` guard (C-17, -34, -36, -40): not counted. The pipeline really lacks it, and its `initialize()` sits inside the try (asyncio/cluster.py:4395-4397), so the claim is not shown false.
5. Transaction retries lacking the wait (C-14, -15, -18, -33, -42): not counted. Transactions do retry ConnectionErrors to the same node (cluster.py:7714-7760), and the fix's docstring limits it to "command or pipeline".
6. C-28 (pipeline first resend without a wait): an open question, not shown false. Not counted.
7. False flip "on the strength of the marked lines": C-21's p7 reasoning disclaims the marked lines, so I did not count it. C-41 does rest on them, but the replica predicate is a routing rule whose drift would break the fix's same-node prediction, so I judged it a real copy. That is a judgement call: a stricter reader might call the consequence only latency.
8. Not verified: the K1/K2 clones hold the fix uncommitted, so I read the same commits in ~/Projects/trials/redis-py. Only run 1 of K1/K2 was read (out/K1, out/K2 runs 2-3 not opened). C-72/73 are labelled redis/redis-py in claims.md but are hono, and I read them from the hono clone.
