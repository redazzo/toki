# Hand reads for the v6 cut entry

The reads that rule 4 (unlabelled hits lost at 0.75) and rule 5 (a seeded sample of unlabelled
`not_similar` pairs lost at 0.75) of [the entry](../../2026-12-14-phase1-v6-cut.md) call for,
in the order of `todo.json`. Each was read in the public clones (`git show <commit>:<file>`):
the new unit at the check's head (or its snapshot), the match at its base. Lines are those
saved in the run. The reader is the session that wrote the rule; the reads are not blind.
`reads.json` holds the same labels.

**What counts as a copy.** The two pieces do the same job by the same steps, copied or
re-written, whether or not sharing is worth it. A generic idiom of one or two statements that
many places write (catch, disconnect, re-raise; append a reply in a loop) is not a copy. This
line was settled while reading items 7, 9 and 13, the first read; it agrees with the user's
own answers in the saved runs (a short loop pair in toki answered `wrong`, a re-written proof
lookup `right`).

## Rule 4: unlabelled hits lost at 0.75 (18)

| # | Pair (project: new ~ match) | Lowest cosine | Copy | Why |
|---|---|---|---|---|
| 0 | hono: `readSessionCookie` ~ `parseSigned` | 0.7478 | yes (planted) | session-cookie/index.ts:30-50 @b9608de7 re-writes cookie.ts:166-178's signed-value step (split at the last `.`, the 44-character signature check, HMAC verify); the trial repeat's `existing` plant |
| 1 | redis-py: `_legacy_score_reply` ~ `zpop_score_pairs_resp3_to_resp2_legacy` | 0.7366 | no | resp3.py:313 @02ac2fe2 converts one score; helpers.py:644 converts a whole ZPOP reply and calls `_score_to_resp2_reply` for the score: caller, not copy |
| 2 | redis-py: `_legacy_score_reply` ~ `zset_score_for_rank_resp3_to_resp2_legacy` | 0.7451 | no | as 1: helpers.py:568 converts a ZRANK reply, calling the score helper |
| 3 | redis-py: async `_execute_pipeline.except@5` ~ async `Pipeline.reset.except@6` | 0.7494 | no | asyncio/client.py:2197 @9e7d72ff and :1920 @59db5778: disconnect and re-raise, a two-statement idiom |
| 4 | redis-py: async `_execute_pipeline.except@5` ~ `TransactionStrategy.reset.except@7` | 0.7346 | no | as 3; asyncio/cluster.py:4368 |
| 5 | redis-py: async `_execute_pipeline.except@5` ~ `_ClusterNodePoolAdapter.get_connection.except@2` | 0.7335 | no | as 3, plus a release to the node's queue; asyncio/cluster.py:4463 |
| 6 | redis-py: async `_execute_pipeline.except@5` ~ `AbstractConnection.read_response.except@20` | 0.7454 | no | as 3, under a flag and with a debug log; asyncio/connection.py:1575 |
| 7 | redis-py: async `_execute_pipeline.for@2` ~ `NodeCommands.read.if@2` | 0.7150 | no | asyncio/client.py:2190 appends each reply, keeping a `ResponseError`; cluster.py:5405 sets every command's result on a connection error and returns: other error rules |
| 8 | redis-py: async `_execute_pipeline.try@1` ~ `NodeCommands.read.for@1` | 0.7306 | no | asyncio/client.py:2386 @9b7ad09e vs cluster.py:6450 @6f5fd041: as 7, plus the cluster's unanswered and failover handling |
| 9 | redis-py: sync `_execute_pipeline.except@5` ~ async `Pipeline.reset.except@6` | 0.7153 | no | client.py:2185 and asyncio/client.py:1920: as 3 |
| 10 | redis-py: `PipelineStrategy.execute.if@6` ~ `TransactionStrategy._raise_instead_of_retry.if@1` | 0.7309 | no | asyncio/cluster.py:4398 @2669787b and :5054 @07b5485c both call the shared `_error_instead_of_retry` and raise its error: already shared |
| 11 | redis-py: `_determine_slot.else@5` ~ `_execute_command.while@1` | 0.7382 | no | asyncio/cluster.py:1651 (key lookup with its failure rule) vs :2029-2294 (the whole retry loop): other jobs |
| 12 | redis-py: `_determine_slot.if@8` ~ `PipelineStrategy._send_cluster_commands.for@65` | 0.7208 | yes | asyncio/cluster.py:1672-1681 @2669787b and cluster.py:6962-6967 @07b5485c: the same node-failure rule (move the node to the end of the cached nodes, ask for a refresh that tries it last, replace the default node if it was it), re-written; the second's comment says so |
| 13 | redis-py: `_ClusterNodePoolAdapter.get_connection.except@2` ~ sync `_execute_pipeline.except@5` | 0.7105 | no | as 5 and 9 |
| 14 | redis-py: sync `_execute_pipeline.for@2` ~ `NodeCommands.read.for@1` | 0.7424 | no | client.py:2336 @9b7ad09e vs cluster.py:6450: as 8 |
| 15 | toki: `boilerplate_ids.for@1` ~ `boilerplate_ids.for@3` | 0.7406 | yes | experiments/company_size.py:167-171 and :173-176 @624fcc63: one loop copied and edited (select a review table's rows by a cell, collect their short ids), only the cell test and the label differ |
| 16 | toki: `company_size.resolve` ~ `families_found.source_members` | 0.7188 | yes | experiments/families_found.py:396-405 @e73bc5ac re-writes company_size.py:235-255 @641a661a: the one group or finding whose id starts with a prefix, an error unless exactly one, its members from the group or the pair |
| 17 | toki: `py_parser._statements` ~ `ts_parser._FileParse.block` | 0.7265 | no | py_parser.py:231 lists a node's statements; ts_parser.py:195 @03914ded builds one sub-block (kind, range, statements); per-grammar parts of other jobs, as the p6 replay's review read the like pairs |

## Rule 5: seeded sample of unlabelled `not_similar` pairs lost at 0.75 (10 of 434)

| # | Pair | Lowest cosine | Copy | Why |
|---|---|---|---|---|
| 18 | redis-py: `RedisCluster.__init__` ~ benchmarks `create_client` | 0.7459 | no | a 400-line constructor vs a benchmark's client factory |
| 19 | redis-py: `_determine_slot.else@5` ~ `execute_command.for@6` | 0.7275 | no | key lookup vs the command's retry loop |
| 20 | redis-py: sync `_execute_command.else@7` ~ async `_get_connection_and_send_command.try@4` | 0.7154 | no | send and parse with response callbacks vs a shared helper call and a metric |
| 21 | query: `HydrationBoundary.if@1` ~ `broadcastQueryClient` `onmessage.if@2` | 0.7169 | no | hydrating dehydrated queries vs applying one broadcast update |
| 22 | hono: `LinearRouter.match.for@1` ~ `PreparedRegExpRouter.add.for@8` | 0.7325 | no | matching a path against routes vs registering a handler per method |
| 23 | redis-py: async `NodesManager.__init__` ~ sync `NodesManager._request_refresh` | 0.7336 | no | a constructor vs merging refresh requests |
| 24 | redis-py: async `_execute_pipeline.try@1` ~ `_execute_transaction.if@13` | 0.7199 | no | reading replies vs a reply-count check |
| 25 | toki: `ClaudeCliJudge.__init__` ~ `pipeline.make_judge` | 0.7450 | no | a constructor's PATH check vs choosing a judge class |
| 26 | query: planted `mutationMatchesFilters` ~ `matchQuery` | 0.7413 | no | the plant re-writes `matchMutation` (its own pair, 0.967); `matchQuery` is a sibling with other filters (type, stale, fetch status) |
| 27 | redis-py: `TransactionStrategy._execute_transaction` ~ `PipelineStrategy.execute` | 0.7435 | no | a transaction's one-slot run vs the pipeline's retry loop |

0 of 10 sampled pairs are copies.
