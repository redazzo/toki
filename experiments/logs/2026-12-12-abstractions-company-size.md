# Abstractions stage 3, arm (i): does a pair's company separate families from boilerplate?

Stage 3 of the [abstractions design](../../docs/backlog/abstractions-design.md#stage-3--run-the-first-experiment),
arm (i): a pair's company, computed as `search` builds it, on the field replay's set
([judge-prompt-p6-trial-replay](./2026-12-12-judge-prompt-p6-trial-replay.md)). Its
pre-registration was merged in PR #83 (`2f8ba95`) and is copied below, with the pinning
that applies it, before any store was read. Arm (ii), the judge told the company's size,
was not run, and co-change, which only this arm's *overlaps* calls for, was not either: the
Decision says why.

## Question

Does a pair's company (the largest set of other functions sharing one statement-run hash
with the item's unit, as `search._matches` keeps it) put the four families of copies the
replay found above the boilerplate copies, among items that have a run? The rule and its four
outcomes are the pre-registration's, quoted here as merged:

> ### Stage 3 — open: the first experiment
>
> Pre-registered, as the [experiment guide](../../docs/guides/running-an-experiment.md) says, on the
> replay's set: positives, the four families the family entry names; negatives, toki's
> per-grammar child loops, one-line flatten comprehensions and dev-only guards. The set is
> labelled for families only, so the experiment measures Use B: (i) size alone, with spread
> reported, by a rule written first, on items with a proven run; (ii) the pair judge told the
> company's size. Co-change joins as a third arm if (i) cannot separate the sets. Telling the judge `existing`
> waits for a set labelled for Use A (stage 2). Scoring the family layer, the skeleton and
> judging the family (the family entry's (b) to (d)) waits for stage 4. **Trigger:** stage 1
> has landed.
>
> **Pre-registration draft (2026-12-12), for review.** The experiment's log copies it before
> any run, as the [experiment guide](../../docs/guides/running-an-experiment.md) says, under a new
> experiment tag, `abstractions`, added to the list in `experiments/README.md`.
>
> - *What a company can and cannot see.* A company exists only for a unit with a statement
>   run: four statements or more (`RUN_LENGTH`) of 30 nodes or more (`hash_min_nodes`). The
>   named negatives are mostly shorter (the child-loop findings are 3-4 line blocks with no
>   proof; a one-line comprehension is one statement), so they have no run at any floor, and
>   a rule that scored them 0 would separate the sets on having a run, not on the company.
>   So arm (i) is scored only on items that have a run, and the negatives are widened to
>   ones that do (below). An item with no run is reported, not scored; a family with no run
>   is a miss for the company (the outcomes below keep it apart from a failure on size).
> - *Set.* Positives: the four families above. Negatives: the named three, and every copy
>   verdict the replay's review read as boilerplate (the 78, in the archive's review files),
>   less any member of the four families. Both labels were fixed by the replay's review,
>   before this experiment. Each item is pinned to its repository, commit and unit before
>   any run. All four repositories (toki, hono, TanStack Query, redis-py) are public, so the
>   items may be quoted and kept under `experiments/`
>   ([ADR-0014](../../docs/decisions/0014-experiments-send-cleared-target-code-to-an-llm.md) binds
>   non-public ones). The set is small (four families, three of them from redis-py; the
>   number of scored negatives is known only once runs are counted), so its result is a
>   lead, stated with its counts, not a measured rate.
> - *Where the company comes from.* Most items are sweep groups, and the sweep never runs
>   `search`, so the replay holds no `Proof` or `Company` for them. A runner computes each
>   item's company as `search` would, from the trial homes' stores (through
>   `Store.runs_by_fingerprint`), which hold runs only at their build's floor: the item's
>   unit is its first member by path, then start line; a block item's runs are those of its
>   enclosing function that overlap the block (a run belongs to its function: ADR-0017). The
>   company is the largest bucket among those runs, as `_matches` keeps it, with its files and
>   modules. For a group item, a bucket that holds no other member of its group is someone
>   else's family: the item counts as having no run. No judge call.
> - *Config and snapshot.* Arm (i) reads the stores as built, so its config is each trial
>   home's own (`extends = "v4"`, its `source_roots`, floor 30), copied into
>   `experiments/configs/abstractions-company.toml` with each home's build id and commit; it
>   builds nothing. Arm (ii) has one config per arm.
> - *Arm (i), the rule.* No threshold is fixed, since the four families were in view when
>   one would be chosen and their sizes are not all known (sync and async `scan_iter` hash
>   apart, as the hash keeps keywords; the re-auth family is two classes). It separates the
>   sets when every family has a run and the smallest family's count beats the largest
>   scored negative's by at least 2. Spread is reported, not used: a family can span
>   modules. Four outcomes, in this order:
>   - *Not measurable:* fewer than 3 negatives have a run. No decision; the set needs
>     negatives that have a company.
>   - *Unseen:* a family has no run. The company cannot see it, which co-change would not
>     fix; recorded as a limit of the company, and stage 4 does not fire on this experiment.
>   - *Separates:* fires stage 4's trigger.
>   - *Overlaps:* every family has a run but the counts do not separate; co-change is run.
> - *Arm (ii).* One proven pair per item, for the four families and at most 10 scored
>   negatives drawn with `experiments/common.py`'s `SEED` (a family's first two members; a
>   negative's finding or group pair): at most 84 calls. Each pair is judged under the
>   shipped prompt, `p5`, and under `p5` plus one sentence giving the company's count, files
>   and modules, three times each: 6 calls an item. Each arm has its own prompt version,
>   and the runs go through `experiments/llm.py` (the experiments' one road to a model:
>   ADR-0014) with no verdict cache, so neither an arm nor a repeat reads another's verdict.
>   The negatives are scored ones, so each has a company to be told: the risk tested is
>   boilerplate with a large company pushed to a copy verdict. Per item and arm, the majority
>   verdict and confidence of its three repeats, and whether most of its reasonings say the
>   pair is one of many copies of one rule (a hand read; not blind, as the told reasoning
>   may quote the count). *Decision:* telling the size is worth a prompt revision when
>   told, at least 3 of the 4 families are said to be one of many copies, and at least 2
>   more families than untold; and no negative's majority verdict or confidence is higher
>   told than untold.
> - *Co-change, only on arm (i)'s "overlaps".* For each scored item, the share of commits on its
>   repository's main branch touching any member that touch two or more, from `git log` in
>   the runner. The same rule as arm (i): every family's share beats the largest negative's
>   by at least 0.2.
>

**Pinning, written before the run.** The set and every unit were fixed by
`uv run python -m experiments.company_size pin` from the replay's archive, which it reads
in place; no store was opened. Its output is `runs/2026-12-12-abstractions-company-size/items.json`.
Where the pre-registration leaves a choice, the pinning makes it so:

- *Families.* Each family is one item, pinned to one sweep group of its swept commit: the
  recorder `g-copies-722838b69dd34fa4` (`redis/observability/recorder.py`, three
  `record_*` functions; the group the review read, chunk D, since the family entry names
  none), lit-query `g-copies-86172c4392fe29c6` (the three `*Controller.subscribe`), re-auth
  `g-near_copies-9dac6434ecb32c01` (the three `RegisterReAuthFor*.listen`), and `scan_iter`
  `g-near_copies-706417b129658832` (six `*scan_iter.while@1` blocks). The family's other
  sweep groups are read the same way and reported, not decided on.
- *Membership.* A unit is a family member when it is in `redis/observability/recorder.py`
  or `redis/asyncio/observability/recorder.py`; in lit-query's `BaseController.ts` or one
  of its seven subclass files (`createQueryController.ts`, `createInfiniteQueryController.ts`,
  `createMutationController.ts`, `createQueriesController.ts`, `useIsFetching.ts`,
  `useIsMutating.ts`, `useMutationState.ts`); a `RegisterReAuth*` symbol in `redis/event.py`;
  or a `(Async)ScanCommands.*scan_iter` symbol in `redis/commands/core.py`. A negative with
  any member in a family is left out.
- *The 78 boilerplate verdicts.* The four review chunks counted them in different shapes,
  so each chunk has its own rule (`company_size.boilerplate_ids`): chunk A, the rows marked
  "p6 noise" (12; the chunk's own count says 11); B, the rows whose `share?` cell is
  "boilerplate" (27; its count says 28); C, the 16 ids its count lists (one, `f-70a72949`,
  is a typo for `f-70a729b491e61dc4`, the only id that starts `f-70a7`); D, the 23 rows of
  its `intentional -> delivered` table its counts name neither shareable nor better kept.
  That is 78 in all. The named negatives are among them, except toki's child loop
  `f-f74458d0`, added. Less the three that are pinned families and twelve family members
  (nine lit-query, two recorder, one re-auth), 63 negatives remain.
- *Commit and unit.* Every item is read at its repository's swept commit, the one build of
  it in the trial home's store (Config). A sweep group's members are that build's units. A
  check finding names units at a check's head or base, which no store holds as built, so
  its two units are looked up in the swept build by file, symbol and level; a finding
  either of whose units is not there is reported as not pinned, not scored. The item's unit
  is its first member by path, then start line.
- *A finding's other unit.* The rule that a group's bucket must hold another member of the
  group applies to a finding too: its bucket must hold the pair's other unit.
- *Count.* The company's count is the functions in the bucket, the item's own function left
  out (`Company.count`). Its files and modules are its members', modules as `Member.module`
  spells them (`model.module_of` with the home's source roots).

## Arms

One arm: the company at the shipped floor, read from the stores. No model, no embedder, no
judge call. Arm (ii) and co-change are not in this entry.

## Dataset snapshot

The replay's four public repositories at its swept commits (its Dataset snapshot), each
fetched again from its public remote on 2026-12-12 into a scratch directory outside this
tree to confirm the commit is there: toki `599fad4e`, hono `f2d18687`, TanStack Query
`e5e5f4d8`, redis-py `4e683a67`. Labels and units come from the replay's archive,
`runs/2026-12-12-judge-prompt-p6-trial-replay/replay.tar.gz` (SHA-256 `027bc010…`): its
`review/verdicts-A.md` to `-D.md`, its sweep outputs `out/<project>/p5|p6/sweep.json` and
its saved checks `saved-runs/`.

## Config

`experiments/configs/abstractions-company.toml`: `hash_min_nodes = 30` and, per home, its
store, build id, commit, the build's config version and source roots. The builds were made
by the 2026-12-09 trials under their own configs (`extends = "v4"` with each trial's
`source_roots`), all at v4's floor of 30. Each home is the trial home of one of the four
public repositories (`toki-f3746e12`, `hono-35357456`, `query-98c29e8f`,
`redis-py-302f1889`), outside this tree; each build's commit is the swept commit fetched
above. The run output repeats the config.

## Metrics

From `runs/2026-12-12-abstractions-company-size/arm-i.json`, written by
`uv run python -m experiments.company_size run runs/…/items.json experiments/configs/abstractions-company.toml runs/…/arm-i.json`
(about 1 s). Every family and 59 of the 63 negatives are units of the swept builds; the other
4 are check findings whose units are not at the swept commit (hono `f-7f3bcc8c`, redis-py
`f-6a04f4bb`, `f-70a729b4`, `f-e23c152d`).

**Families:**

| Family | Item's unit | Runs at 30 | Largest bucket of any run | Company (files, modules) |
|---|---|---|---|---|
| recorder | `redis/observability/recorder.py` `record_connection_timeout` | 0 | — | none |
| lit-query | `packages/lit-query/src/useIsFetching.ts` `IsFetchingController.subscribe` | 1 | 2 | 2 (2, 1) |
| re-auth | `redis/event.py` `RegisterReAuthForPooledConnections.listen` | 8 | 0 | none |
| `scan_iter` | `redis/commands/core.py` `ScanCommands.sscan_iter.while@1` | 1 | 0 | none |

The recorder's function holds no run at any floor: the store has no hash row for it or its
blocks. Its body is three statements (the collector lookup, the `if` that resolves it, the
`try` that calls it), and a run is four (`RUN_LENGTH`), so the eight shared lines never form
a run. The re-auth and `scan_iter` units have runs at the floor, but no other function shares
any of their fingerprints.

**The families' other sweep groups** (reported, not decided on): recorder, 32 groups, 20
with a run at 30, 15 with a company, all of count 1 but one of 2; lit-query, 16 groups, 8
with a run, 3 with a company, each of count 3 (2 or 3 files, 1 module); re-auth, 3 groups, 1
with a run, none with a company; `scan_iter`, no other group.

**Negatives:** of the 59 read, 43 have a run at 30 and 15 have a company: one bucket that
holds the pair's other unit. Of the 28 with a run and no company, 27 share no fingerprint
with any other function; one (`g-copies-ba4e2ba8`) shares one with a function that is not
its pair. The 15 by project: redis-py 9, TanStack Query 5, hono 1, toki 0. Their counts:
7 (`TimeSeriesCommands.__range_params`, 1 file, 1 module), 2
(`MaintNotificationsAbstractConnectionPool.update_active_connections_for_reconnect`, 2 files,
2 modules), and 1 for the other 13.

Every item:

| Label | Item | Unit | Runs at 30 | Company (files, modules) |
|---|---|---|---|---|
| family | g-copies-722838b69dd34fa4 | `redis/observability/recorder.py` `record_connection_timeout` | 0 | — |
| family | g-copies-86172c4392fe29c6 | `packages/lit-query/src/useIsFetching.ts` `IsFetchingController.subscribe` | 1 | 2 (2, 1) |
| family | g-near_copies-9dac6434ecb32c01 | `redis/event.py` `RegisterReAuthForPooledConnections.listen` | 8 | — |
| family | g-near_copies-706417b129658832 | `redis/commands/core.py` `ScanCommands.sscan_iter.while@1` | 1 | — |
| negative | f-5fd087233df68aeb | `src/toki/adapters/py_parser.py` `_statements.if@1` | 0 | — |
| negative | g-near_copies-29d3a471ef6e03fd | `src/toki/adapters/py_parser.py` `_statements.if@4` | 3 | — |
| negative | g-near_copies-7a926affa60b5fec | `src/toki/adapters/module_map.py` `_module.for@5` | 4 | — |
| negative | g-near_copies-8af77e85fa81770c | `src/toki/adapters/py_parser.py` `_FileParse.block.if@3` | 6 | — |
| negative | g-near_copies-e557bbd4441594c5 | `src/toki/adapters/py_parser.py` `_statements.if@1` | 0 | — |
| negative | f-7f3bcc8c4914d716 | `src/adapter/aws-lambda/handler.ts` `ALBProcessor.getHeaders.for@2` | not at the swept commit | |
| negative | g-copies-28b7592df5d004ed | `src/client/client.ts` `ClientRequestImpl.fetch.if@6` | 0 | — |
| negative | g-near_copies-173f815f525d0e9a | `src/jsx/dom/intrinsic-element/components.ts` `style` | 2 | — |
| negative | g-near_copies-18b3bd710437b464 | `src/middleware/jwk/jwk.ts` `jwk.jwk.if@12` | 7 | 1 (1, 1) |
| negative | g-near_copies-244efba3dbed9224 | `src/helper/html/index.ts` `html.if@4` | 9 | — |
| negative | g-near_copies-be1b161153851c7b | `src/middleware/timing/timing.ts` `setMetric.if@1` | 1 | — |
| negative | g-near_copies-e28bdd8e6ae82138 | `src/jsx/dom/render.ts` `update.else@5` | 3 | — |
| negative (member of the lit-query family) | g-copies-2fc6516b967f6643 | `packages/lit-query/src/useIsFetching.ts` `IsFetchingController.constructor` | 0 | — |
| negative | g-copies-497556fb91b02850 | `packages/angular-query/src/inject-is-fetching.ts` `injectIsFetching` | 1 | 1 (1, 1) |
| negative (member of the lit-query family) | g-copies-b1a2af61dc81db62 | `packages/lit-query/src/createInfiniteQueryController.ts` `InfiniteQueryController.syncClient.if@1` | 0 | — |
| negative (member of the lit-query family) | g-copies-be6c707e75f8c39a | `packages/lit-query/src/createInfiniteQueryController.ts` `InfiniteQueryController.subscribe` | 1 | 3 (3, 1) |
| negative (member of the lit-query family) | g-copies-cbf9465f6f0a1aab | `packages/lit-query/src/useIsFetching.ts` `IsFetchingController.onQueryClientChanged.if@2` | 0 | — |
| negative | g-copies-cc2bc97aadbb1441 | `packages/query-persist-client-core/src/createPersister.ts` `experimental_createQueryPersister.retrieveQuery.try@4` | 0 | — |
| negative | g-copies-ce764dc39c475946 | `packages/preact-query/src/useSuspenseInfiniteQuery.ts` `useSuspenseInfiniteQuery.if@1` | 1 | 1 (1, 1) |
| negative | g-copies-ebc9f6243de4683d | `packages/query-persist-client-core/src/persist.ts` `persistQueryClientRestore.if@8` | 2 | — |
| negative | g-copies-f4dc5b692a04e6dd | `packages/query-core/src/queryObserver.ts` `QueryObserver.#clearStaleTimeout.if@1` | 0 | — |
| negative | g-near_copies-0869344ff8c3e9c6 | `packages/query-persist-client-core/src/createPersister.ts` `experimental_createQueryPersister.retrieveQuery.if@11` | 3 | — |
| negative | g-near_copies-138ef26f79e8c753 | `packages/solid-query/src/useQueries.ts` `useQueries.for@1` | 5 | — |
| negative | g-near_copies-1d7fcb138e23c02b | `packages/query-core/src/retryer.ts` `createRetryer.resolve.if@1` | 0 | — |
| negative | g-near_copies-1f51897487d78607 | `packages/eslint-plugin-query/src/rules/no-unstable-deps/no-unstable-deps.rule.ts` `FunctionDeclaration` | 1 | — |
| negative (member of the lit-query family) | g-near_copies-2236f953b2e7aa27 | `packages/lit-query/src/useMutationState.ts` `MutationStateController.onConnected.if@1` | 0 | — |
| negative (member of the lit-query family) | g-near_copies-2d92c191cd067bd7 | `packages/lit-query/src/createInfiniteQueryController.ts` `InfiniteQueryController.onConnected` | 1 | 3 (2, 1) |
| negative | g-near_copies-37771a61f0cf70e7 | `packages/query-devtools/src/TanstackQueryDevtools.tsx` `TanstackQueryDevtools.constructor` | 6 | 1 (1, 1) |
| negative | g-near_copies-3fa176d0bdb6b91d | `packages/angular-query/src/inject-base-query.ts` `injectBaseQuery.if@2` | 3 | — |
| negative | g-near_copies-4df2bfd329662eaf | `packages/query-core/src/focusManager.ts` `FocusManager.onUnsubscribe.if@1` | 0 | — |
| negative (member of the lit-query family) | g-near_copies-62e79734bacf9780 | `packages/lit-query/src/useIsFetching.ts` `IsFetchingController.onConnected.if@1` | 0 | — |
| negative | g-near_copies-714c16f77627f306 | `packages/query-core/src/utils.ts` `matchQuery.if@1` | 0 | — |
| negative | g-near_copies-7b8459e862de1e66 | `packages/preact-query/src/useSuspenseInfiniteQuery.ts` `useSuspenseInfiniteQuery.if@1` | 1 | 1 (1, 1) |
| negative (member of the lit-query family) | g-near_copies-a181a57e59c09f56 | `packages/lit-query/src/controllers/BaseController.ts` `BaseController.dispatchContextRequest.if@4` | 1 | — |
| negative | g-near_copies-c75d1c634a0e56b4 | `packages/vue-query/src/vueQueryPlugin.ts` `VueQueryPlugin.install.beforeCreate.if@2` | 3 | — |
| negative | g-near_copies-d0649f6153e1dcc4 | `packages/query-core/src/mutation.ts` `Mutation.addObserver.if@1` | 2 | — |
| negative (member of the lit-query family) | g-near_copies-ea4feaf7639a7508 | `packages/lit-query/src/createInfiniteQueryController.ts` `InfiniteQueryController.constructor` | 1 | — |
| negative | g-near_copies-fefdc2d1a0d009e0 | `packages/query-devtools/src/utils.tsx` `updateNestedDataByPath.if@2` | 11 | 1 (1, 1) |
| negative | f-6a04f4bbb9e10cb4 | `redis/connection.py` `AbstractConnection.on_connect_check_health.if@13` | not at the swept commit | |
| negative | f-2732ce3f7396f2f2 | `redis/asyncio/client.py` `Redis.aclose.if@1` | 1 | — |
| negative | f-70a729b491e61dc4 | `redis/asyncio/cluster.py` `ClusterNode.disconnect_if_needed.if@1` | not at the swept commit | |
| negative | f-e23c152d2027a188 | `redis/asyncio/cluster.py` `ClusterNode.release.if@1` | not at the swept commit | |
| negative | f-e65d46b98895eae1 | `redis/asyncio/client.py` `PubSub._aclose.if@2` | 27 | — |
| negative | f-ebacffd8888f849f | `redis/asyncio/cluster.py` `ClusterNode.__init__` | 8 | 1 (1, 1) |
| negative | f-ed8146bca0103920 | `redis/asyncio/connection.py` `ConnectionPool.release.except@8` | 6 | — |
| negative | f-20358bea1f05865d | `redis/commands/timeseries/utils.py` `parse_m_get_unified.for@2` | 12 | — |
| negative | f-9ad50c3316165926 | `redis/commands/timeseries/utils.py` `parse_m_get_resp3_to_resp2_legacy` | 8 | — |
| negative (member of the recorder family) | g-copies-a24b6f3a5dbdb56b | `redis/observability/recorder.py` `record_pubsub_message.if@4` | 1 | 1 (1, 1) |
| negative | g-copies-ba4e2ba8ab3d68f4 | `redis/asyncio/connection.py` `AbstractConnection.send_packed_command.except@13` | 3 | — |
| negative | g-copies-d666bca7766bb0b5 | `redis/_parsers/helpers.py` `parse_lcs_idx_resp3_to_resp2_legacy.for@2` | 0 | — |
| negative | g-near_copies-0e1502c580b5d113 | `redis/commands/search/__init__.py` `Pipeline._register_module_callbacks.else@5` | 1 | — |
| negative | g-near_copies-160a0d634fa315d3 | `redis/commands/core.py` `StreamCommands.xautoclaim.try@4` | 1 | — |
| negative | g-near_copies-a7f1f05af9160681 | `redis/_parsers/helpers.py` `parse_function_list_unified` | 5 | — |
| negative | g-near_copies-6a886f6862f81717 | `redis/asyncio/cluster.py` `ClusterPubSub._sharded_pass.for@2` | 34 | 1 (1, 1) |
| negative | g-copies-83b4137e238f1cb5 | `redis/commands/core.py` `BasicKeyCommands.hrandfield` | 1 | 1 (1, 1) |
| negative | g-copies-a84faa36c9088b48 | `redis/asyncio/maint_notifications.py` `AsyncOSSMaintNotificationsHandler.handle_oss_maintenance_completed_notification.for@6` | 13 | 1 (1, 1) |
| negative | g-copies-0b0a582cb92fb28d | `redis/connection.py` `MaintNotificationsAbstractConnectionPool.update_active_connections_for_reconnect` | 8 | 2 (2, 2) |
| negative | g-copies-69621fa1c763ab5b | `redis/asyncio/cluster.py` `ClusterNode.release.if@2` | 9 | — |
| negative | g-near_copies-4d0e462246b98f09 | `redis/_parsers/hiredis.py` `_HiredisParser.__init__` | 0 | — |
| negative | g-near_copies-e331aed55f26e7e6 | `redis/asyncio/cluster.py` `RedisCluster._determine_slot.if@2` | 11 | — |
| negative | g-copies-f6b41afd8751994a | `redis/asyncio/client.py` `Redis._release_usage.with@1` | 0 | — |
| negative | g-near_copies-e2c48ecc963ce333 | `redis/asyncio/client.py` `Redis.initialize.with@2` | 3 | — |
| negative | g-near_copies-1fd326ba1ae7d667 | `redis/asyncio/client.py` `Redis._send_command_parse_response.if@1` | 2 | — |
| negative | g-near_copies-fe01d80f61ae0898 | `redis/commands/search/aggregation.py` `AggregateRequest.apply` | 0 | — |
| negative | g-near_copies-78b383d2d7704a2e | `redis/commands/search/commands.py` `SearchCommands.hybrid_search.if@3` | 1 | 1 (1, 1) |
| negative | g-near_copies-d9130b4e9ca20850 | `redis/asyncio/multidb/client.py` `MultiDBClient.set_active_database.for@1` | 0 | — |
| negative | g-near_copies-b8ec4703421ba54d | `redis/commands/core.py` `SortedSetCommands.zadd.for@12` | 2 | — |
| negative (member of the re-auth family) | g-near_copies-10cac5c5083492d1 | `redis/_himport_exec.py` `drain_pipeline_prepares.except@3` | 0 | — |
| negative | g-near_copies-33c0da2c8ddbfb2d | `redis/asyncio/keyspace_notifications.py` `AsyncClusterKeyspaceNotifications.get_message.if@11` | 0 | — |
| negative | g-near_copies-2b8aab7ffde82f8a | `redis/commands/timeseries/commands.py` `TimeSeriesCommands.__range_params` | 6 | 7 (1, 1) |
| negative | g-near_copies-9945c400a9531816 | `redis/commands/core.py` `ManagementCommands.client_list.if@4` | 0 | — |
| negative | g-copies-810de207bdcd7c08 | `redis/commands/search/index_definition.py` `IndexDefinition._append_language` | 2 | 1 (1, 1) |
| negative (member of the recorder family) | g-near_copies-97744f57a221e135 | `redis/asyncio/observability/recorder.py` `record_operation_duration.if@1` | 3 | — |
| negative | g-near_copies-b890618710fa9358 | `redis/asyncio/maint_notifications.py` `AsyncOSSMaintNotificationsHandler.handle_oss_maintenance_completed_notification.for@6` | 13 | 1 (1, 1) |
| negative | f-f74458d03163671f | `src/toki/adapters/py_parser.py` `_statements.if@1` | 0 | — |

## Decision

**Unseen.** By the rule's order: 15 negatives have a company, so the set is measurable
(at least 3 needed); then three of the four families, the recorder, re-auth and `scan_iter`,
have no company, so the outcome is *unseen*, and the margin rule is not reached. The company,
as `search` builds it from statement runs of four statements at 30 nodes, cannot see those
three families: the recorder's shared code is too short to form a run at any floor, and the
re-auth listeners and the `scan_iter` loops form runs that no other function shares, so the
code the family repeats does not hash equal from one member to the next. That is a limit of
the company, which co-change would not fix, so co-change is not run, and stage 4 does not
fire on this experiment.

A lead, which decides nothing: the one family with a company, lit-query, counts 2, no more than
two of the 15 scored negatives (7 and 2), so size would not have separated the sets on it
either.
**Arm (ii) not run** (decided 2026-12-12, after this outcome, by the user, before any judge
call). Its pre-registered decision needs at least 3 of the 4 families, told their company,
to be said to be one of many copies. Only lit-query has a company to tell, so the decision
cannot be met whatever the judge says, and its up to 84 `claude` calls would decide nothing.
Telling the judge the size waits for a company that can see the families.
