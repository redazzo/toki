# Duplicated rules in `redis/` worth consolidating: the top ten

I've finished checking what the three sweeps found, and the ranked list is below. I changed no files and ran nothing. Every finding comes from reading the copies side by side. I re-read the evidence for items 1–8 myself. Items 9 and 10 come from a sub-agent's reading, which I didn't re-check. In most of these the copies have already drifted apart, so this is not hypothetical.

### 1. The sync cluster pipeline has its own copy of command routing, and it is broken
- **Copies:**
  - The original: `RedisCluster._resolve_command_policies`, `_determine_nodes`, `_parse_target_nodes` and `_is_nodes_flag` (`redis/cluster.py:1599-1694` and `1852-1873`).
  - The copy: `PipelineStrategy._send_cluster_commands` (`redis/cluster.py:5750-5808`) together with `_is_nodes_flag`, `_parse_target_nodes` and `_determine_nodes` (`redis/cluster.py:5994-6057`).
- **Evidence:**
  - `_is_nodes_flag` reads `self._pipe.node_flags`. That attribute is only set in `RedisCluster.__init__` (`:1092`), which `ClusterPipeline.__init__` never calls. So passing any `target_nodes=` to a sync pipeline command should raise `AttributeError`.
  - The caller passes `node_flag=` (`:5803`), but the copy reads `kwargs.pop("nodes_flag")` (`:6032`), so the flag is never seen.
  - For a dict, it returns `dict.values()`, and `target_nodes[0]` (`:5815`) can't index that.
  - It stores `_aggregate_nodes` on the strategy object rather than the pipe.
- **Recommendation:** consolidate by deleting the copy and calling the client's methods through `self._pipe`. The async pipeline already does this (`redis/asyncio/cluster.py:3674-3688`). Write a failing test first.

### 2. Connection handshake (HELLO/AUTH): the protocol check is swapped between the stacks
- **Copies:** `on_connect_check_health` in `redis/connection.py:1374-1507` and `redis/asyncio/connection.py:1168-1290`.
- **Evidence:**
  - Sync checks the "Invalid RESP version" reply after a plain `HELLO` (`:1437-1441`) and has the check commented out after `HELLO … AUTH` (`:1406-1409`). Async does exactly the reverse (`:1199-1202` vs `:1230-1233`).
  - Sync stores the HELLO reply as `handshake_metadata`; async throws it away.
- **Recommendation:** consolidate the pure parts into helpers in `redis/connection.py`: building the auth arguments (including the `["default", pw]` rule), building the HELLO arguments, and checking the HELLO reply. Each stack keeps only its own send and read calls.

### 3. Cluster slot calculation: CLIENT TRACKING exemption only in sync
- **Copies:** `RedisCluster.determine_slot` (`redis/cluster.py:1767-1838`) and `_determine_slot` (`redis/asyncio/cluster.py:1389-1438`).
- **Evidence:** sync returns `None` for `CLIENT TRACKING` (`:1792-1796`); async has no such branch. The two also read arguments at different offsets (`args[1]` vs `args[0]`).
- **Recommendation:** consolidate into one pure `_slot_for_command(...)` in `redis/cluster.py`, which also extracts the EVAL/FCALL keys. The async version would call it. Whether async `client_tracking_on()` actually fails today should be confirmed with a test.

### 4. Cluster error handling: which errors mean the node failed, and which get retried
- **Copies:** the `except` chains in `_execute_command` (`redis/cluster.py:2165-2254` and `redis/asyncio/cluster.py:1716-1794`), and the pipeline re-send lists (`ClusterPipeline.ERRORS_ALLOW_RETRY` at `redis/cluster.py:4966` vs an inline tuple at `redis/asyncio/cluster.py:3756`).
- **Evidence:**
  - Only async has a `BusyLoadingError` branch. In sync, that error (a subclass of `ConnectionError`, `redis/exceptions.py:47`) falls into the connection-failure branch: it disconnects, demotes the node and refreshes the topology.
  - The sync pipeline also re-sends connection and timeout errors one by one; async does not.
  - The sync override also hides the client-level retry list.
- **Recommendation:** consolidate into named tuples on `AbstractRedisCluster`, next to the existing `NOT_NODE_FAILURE_ERRORS` (`:715`), and have both stacks branch on them.

### 5. Building the SSL context: CA and cipher handling differ
- **Copies:** `SSLConnection._wrap_socket_with_ssl` (`redis/connection.py:2886-2969`) and `RedisSSLContext.get` (`redis/asyncio/connection.py:1909-1967`).
- **Evidence:**
  - Sync loads CA settings when they are `is not None`; async only when they are truthy, so an empty `ssl_ca_data` is ignored in async.
  - For ciphers it is the other way round: `ssl_ciphers=""` is ignored by sync, but async calls `set_ciphers("")`, which raises.
  - The `CERT_REQS` mapping and the verify-flag loops are copied verbatim.
- **Recommendation:** consolidate into a `_build_ssl_context(...)` in `redis/connection.py`, used by both. OCSP stays sync-only.

### 6. Dispatching the SMIGRATED push notification
- **Copies:** `handle_push_response` in `redis/_parsers/base.py:381-442` (sync) and `:473-534` (async).
- **Evidence:** sync sends SMIGRATED to both the maintenance handler and the OSS-cluster handler (`:423-436`). Async sends it only to the OSS handler (`:519-528`), and a test pins that async behaviour. So relaxed timeouts are reset on sync but not on async.
- **Recommendation:** consolidate into one pure function that maps a push message to a list of (handler, notification) pairs; sync calls them and async awaits them. Someone needs to decide first which of the two behaviours is correct.

### 7. Token renewal: async loses the timer handle
- **Copies:** `_renew_token` / `_renew_token_async` and `acquire_token` / `acquire_token_async` in `redis/auth/token_manager.py:236-377`.
- **Evidence:** sync stores the scheduled renewal in `self._next_timer` (`:324`); async calls `loop.call_later(...)` and throws the result away (`:369`). Because `stop()` only cancels `_next_timer`, async renewals keep firing after `stop()`. Also, `start()` calls `stop()` first and `start_async()` does not.
- **Recommendation:** consolidate the expiry and delay calculation into one helper, and have both paths store the timer handle.

### 8. Pipeline error annotation: four copies, one fixed
- **Copies:**
  - `annotate_exception` in `redis/client.py:2199-2205`, `redis/asyncio/client.py:2212-2220` and `redis/cluster.py:5601-5610`.
  - Written inline in `redis/asyncio/cluster.py:3768-3777`.
- **Evidence:** only the async cluster copy handles an exception with no arguments; its comment points at `MaxConnectionsError()`. The other three index `exception.args[0]` and would raise `IndexError` instead.
- **Recommendation:** consolidate into one module-level helper in `redis/utils.py`, next to `truncate_text`, used by all four.

### 9. Maintenance-notification rules on the connection pool
- **Copies:**
  - `_should_update_connection`, `update_connection_settings`, `_update_connection_kwargs_for_maint_notifications` and related methods are near-identical in `redis/connection.py:3332-3612` and `redis/asyncio/connection.py:2311-2624`.
  - The "is this pool eligible" check: sync in `ConnectionPool.__init__` (`:3845-3865`); async at `:2197-2239` and again in `update_maint_notifications_config` (`:2362-2394`).
- **Evidence:**
  - The async eligibility check also requires `host`, and async checks again when notifications are turned on later; sync doesn't, so a sync pool can enable them later for a Unix socket.
  - When a MOVING notification is applied, sync clears the in-maintenance flag without `try/finally` (`redis/maint_notifications.py:932-970`). If that step raises, the pool stays stuck in maintenance mode.
  - The constant `_NOTIFICATION_TYPES` (`redis/maint_notifications.py:1072`) is defined but never used.
- **Recommendation:** consolidate the eligibility check and the MOVING update arguments into `redis/maint_notifications.py`, next to the existing shared `_build_moving_connection_kwargs`, and move the pure methods into a shared base class that does no IO.

### 10. Command packing and URL parsing copied byte-for-byte
- **Copies:**
  - `PythonRespSerializer.pack` and `pack_commands` (`redis/connection.py:212-255` and `1737-1765`) vs `_pack_command_python` and `pack_commands` (`redis/asyncio/connection.py:1609-1683`).
  - `to_bool`, `parse_ssl_verify_flags`, `parse_retry_on_error` and `parse_url` (`redis/connection.py:3073-3191` vs `redis/asyncio/connection.py:1993-2121`).
- **Evidence:** no drift yet, apart from the URL parser table: async leaves out the OCSP keys, which is deliberate. But async already imports `HiredisRespSerializer` from `redis.connection` and then rewrites the pure-Python serializer by hand. A wire-format fix made in only one copy would corrupt commands in the other stack.
- **Recommendation:** consolidate by having async import these. Each stack keeps its own parser table and connection classes.

### Next in line
These did not make the top ten:
- **FT.SEARCH decoding:** RESP2 decodes bytes with `"ignore"`, RESP3 with `"replace"` (`commands/search/result.py:48-152`). The copies differ in what users see, so unifying them is a behaviour decision.
- **Choosing response callbacks by protocol:** four copies that detect RESP3 differently (`_parsers/response_callbacks.py:493`, `commands/helpers.py:150`, `search/commands.py:190`, `search/__init__.py:196`).
- **"Can this read go to a replica":** the same rule is pasted 8 times across `cluster.py`, `asyncio/cluster.py` and `commands/cluster.py`. No copy has drifted yet.
- **Lock Lua scripts:** copied verbatim in `lock.py` and `asyncio/lock.py`.
- **Pub/Sub health-check reply detection:** recognised differently in sync and async (`client.py:1445` vs `asyncio/client.py:1208`).

### Keep apart
- **The sync/async IO loops themselves** (send/read, the keyspace-notification cluster polling, pipeline execution): only `await` differs, and the mirroring is deliberate project policy. Share the pure logic inside them, not the loops.
- **`STATIC_POLICIES`, `READ_COMMANDS` and `DEFAULT_ALLOW_LIST`:** these are deliberately frozen, unread copies kept for external importers. They are not supposed to stay in sync.

I'd start with items 1, 3 and 4, writing a failing test for each first. They look like live bugs, and in item 1 the async side already shows what the fix looks like.
