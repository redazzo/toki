# Stage 4 hand read: groups to classify

Each group below is a set of units proposed as one family. Read each against the code
of its project at the commit given and sort it into exactly one class (B5):

- *family*: one rule or behaviour kept in step by hand;
- *sibling*: one role done in different ways;
- *unrelated*: no shared job.

Read a file with `git -C <clone> show <commit>:<file>`. Lines are at that commit.

Units drawn: draw. Groups: 24.

## h01

- project: query; clone `/home/redazzo/Projects/trials/query`; commit `e5e5f4d807f3a1c47924ad8fc2afa9c0d8207881`
- members:
  - `packages/preact-query-devtools/src/PreactQueryDevtools.tsx:PreactQueryDevtools:78-147`
  - `packages/preact-query-devtools/src/PreactQueryDevtoolsPanel.tsx:PreactQueryDevtoolsPanel:66-134`
  - `packages/react-query-devtools/src/ReactQueryDevtools.tsx:ReactQueryDevtools:77-149`

## h02

- project: query; clone `/home/redazzo/Projects/trials/query`; commit `e5e5f4d807f3a1c47924ad8fc2afa9c0d8207881`
- members:
  - `packages/preact-query/src/useBaseQuery.ts:useBaseQuery:38-152`
  - `packages/preact-query/src/useQueries.ts:useQueries:303-440`
  - `packages/react-query/src/useBaseQuery.ts:useBaseQuery:38-152`

## h03

- project: redis-py; clone `/home/redazzo/Projects/trials/redis-py`; commit `4e683a6776fee9d8bc4fc2ecc4ebfc138b021aec`
- members:
  - `redis/_parsers/helpers.py:zset_score_pairs_resp3_to_resp2_legacy:526-544`
  - `redis/_parsers/helpers.py:zset_score_for_rank_resp3_to_resp2_legacy:568-585`
  - `redis/_parsers/helpers.py:zpop_score_pairs_resp3_to_resp2_legacy:644-668`

## h04

- project: hono; clone `/home/redazzo/Projects/trials/hono`; commit `f2d18687692ee6300620f80f392f9eaea2c1ab29`
- members:
  - `src/utils/cookie.ts:getCryptoKey:40-43`
  - `src/utils/cookie.ts:signedData:47-48`
  - `src/utils/cookie.ts:makeSignature:50-59`
  - `src/utils/cookie.ts:verifySignature:61-77`
  - `src/utils/cookie.ts:parse:120-155`
  - `src/utils/cookie.ts:parseSigned:157-182`
  - `src/utils/cookie.ts:_serialize:184-270`
  - `src/utils/cookie.ts:serializeSigned:281-291`

## h05

- project: query; clone `/home/redazzo/Projects/trials/query`; commit `e5e5f4d807f3a1c47924ad8fc2afa9c0d8207881`
- members:
  - `packages/preact-query/src/useMutationState.ts:createSnapshotFactory:69-111`
  - `packages/react-query/src/useMutationState.ts:createSnapshotFactory:69-111`

## h06

- project: redis-py; clone `/home/redazzo/Projects/trials/redis-py`; commit `4e683a6776fee9d8bc4fc2ecc4ebfc138b021aec`
- members:
  - `redis/_parsers/helpers.py:zset_score_pairs_resp3_to_resp2_legacy:526-544`
  - `redis/_parsers/helpers.py:zset_score_for_rank_resp3_to_resp2_legacy:568-585`
  - `redis/_parsers/helpers.py:zpop_score_pairs_resp3_to_resp2_legacy:644-668`
  - `redis/_parsers/helpers.py:zmpop_resp3_to_resp2_legacy:691-707`

## h07

- project: query; clone `/home/redazzo/Projects/trials/query`; commit `e5e5f4d807f3a1c47924ad8fc2afa9c0d8207881`
- members:
  - `packages/preact-query/src/useBaseQuery.ts:useBaseQuery:38-152`
  - `packages/preact-query/src/useQueries.ts:useQueries:303-440`
  - `packages/react-query/src/useBaseQuery.ts:useBaseQuery:38-152`
  - `packages/solid-query/src/useBaseQuery.ts:useBaseQuery:124-419`
  - `packages/vue-query/src/useBaseQuery.ts:useBaseQuery:112-308`

## h08

- project: query; clone `/home/redazzo/Projects/trials/query`; commit `e5e5f4d807f3a1c47924ad8fc2afa9c0d8207881`
- members:
  - `packages/preact-query/src/useBaseQuery.ts:useBaseQuery:38-152`
  - `packages/react-query/src/useBaseQuery.ts:useBaseQuery:38-152`
  - `packages/solid-query/src/useBaseQuery.ts:useBaseQuery:124-419`
  - `packages/vue-query/src/useBaseQuery.ts:useBaseQuery:112-308`

## h09

- project: toki; clone `/home/redazzo/Projects/trials/toki`; commit `599fad4e24cf46c4bd336c6012d68e919c9b4c4b`
- members:
  - `src/toki/adapters/tree_sitter_common.py:tokens:269-311`
  - `src/toki/adapters/tree_sitter_common.py:_template:318-330`

## h10

- project: redis-py; clone `/home/redazzo/Projects/trials/redis-py`; commit `4e683a6776fee9d8bc4fc2ecc4ebfc138b021aec`
- members:
  - `redis/asyncio/connection.py:parse_ssl_verify_flags:2150-2161`
  - `redis/connection.py:parse_ssl_verify_flags:3288-3299`

## h11

- project: hono; clone `/home/redazzo/Projects/trials/hono`; commit `f2d18687692ee6300620f80f392f9eaea2c1ab29`
- members:
  - `src/router/trie-router/node.ts:Node.insert:28-60`
  - `src/router/trie-router/node.ts:Node.search:84-226`
  - `src/utils/url.ts:getPattern:51-78`
  - `src/utils/url.ts:getPathNoStrict:152-157`

## h12

- project: redis-py; clone `/home/redazzo/Projects/trials/redis-py`; commit `4e683a6776fee9d8bc4fc2ecc4ebfc138b021aec`
- members:
  - `redis/connection.py:SSLConnection._build_ssl_context:3102-3136`
  - `redis/connection.py:SSLConnection._wrap_socket_with_ssl:3138-3239`
  - `redis/connection.py:UnixDomainSocketConnection.__init__:3245-3248`
  - `redis/connection.py:UnixDomainSocketConnection.repr_pieces:3250-3254`
  - `redis/connection.py:UnixDomainSocketConnection._connect:3256-3271`
  - `redis/connection.py:UnixDomainSocketConnection._host_error:3273-3274`
  - `redis/connection.py:to_bool:3280-3285`
  - `redis/connection.py:parse_ssl_verify_flags:3288-3299`
  - `redis/connection.py:parse_url:3339-3395`
  - `redis/connection.py:ConnectionPoolInterface.get_protocol:3402-3404`
  - `redis/connection.py:ConnectionPoolInterface.reset:3406-3408`
  - `redis/connection.py:ConnectionPoolInterface.get_connection:3410-3419`
  - `redis/connection.py:ConnectionPoolInterface.get_encoder:3421-3423`
  - `redis/connection.py:ConnectionPoolInterface.release:3425-3427`
  - `redis/connection.py:ConnectionPoolInterface.disconnect:3429-3431`
  - `redis/connection.py:ConnectionPoolInterface.close:3433-3435`
  - `redis/connection.py:ConnectionPoolInterface.set_retry:3437-3439`
  - `redis/connection.py:ConnectionPoolInterface.re_auth_callback:3441-3443`
  - `redis/connection.py:MaintNotificationsAbstractConnectionPool.__init__:3464-3510`

## h13

- project: redis-py; clone `/home/redazzo/Projects/trials/redis-py`; commit `4e683a6776fee9d8bc4fc2ecc4ebfc138b021aec`
- members:
  - `redis/asyncio/cluster.py:RedisCluster._execute_command:2057-2340`
  - `redis/cluster.py:RedisCluster._execute_command:2821-3189`

## h14

- project: redis-py; clone `/home/redazzo/Projects/trials/redis-py`; commit `4e683a6776fee9d8bc4fc2ecc4ebfc138b021aec`
- members:
  - `redis/cluster.py:RedisCluster._internal_execute_command:2518-2780`
  - `redis/cluster.py:RedisCluster._execute_command:2821-3189`
  - `redis/cluster.py:RedisCluster._record_command_metric:3191-3212`
  - `redis/cluster.py:LoadBalancer._get_round_robin_index:3392-3402`
  - `redis/cluster.py:NodesManager.__init__:3406-3536`

## h15

- project: query; clone `/home/redazzo/Projects/trials/query`; commit `e5e5f4d807f3a1c47924ad8fc2afa9c0d8207881`
- members:
  - `packages/preact-query-devtools/src/PreactQueryDevtools.tsx:PreactQueryDevtools:78-147`
  - `packages/preact-query-devtools/src/PreactQueryDevtoolsPanel.tsx:PreactQueryDevtoolsPanel:66-134`
  - `packages/react-query-devtools/src/ReactQueryDevtoolsPanel.tsx:ReactQueryDevtoolsPanel:67-136`
  - `packages/solid-query-devtools/src/devtoolsPanel.tsx:SolidQueryDevtoolsPanel:67-124`

## h16

- project: hono; clone `/home/redazzo/Projects/trials/hono`; commit `f2d18687692ee6300620f80f392f9eaea2c1ab29`
- members:
  - `src/helper/cookie/index.ts:getSignedCookie:50-76`
  - `src/helper/cookie/index.ts:generateSignedCookie:104-128`
  - `src/utils/cookie.ts:_serialize:184-270`

## h17

- project: hono; clone `/home/redazzo/Projects/trials/hono`; commit `f2d18687692ee6300620f80f392f9eaea2c1ab29`
- members:
  - `src/utils/url.ts:splitRoutingPath:16-21`
  - `src/utils/url.ts:extractGroupsFromPath:23-33`
  - `src/utils/url.ts:replaceGroupMarks:35-48`

## h18

- project: redis-py; clone `/home/redazzo/Projects/trials/redis-py`; commit `4e683a6776fee9d8bc4fc2ecc4ebfc138b021aec`
- members:
  - `redis/asyncio/cluster.py:RedisCluster._is_node_flag:1709-1710`
  - `redis/asyncio/cluster.py:RedisCluster._parse_target_nodes:1712-1730`
  - `redis/asyncio/cluster.py:RedisCluster.execute_command:1778-2024`
  - `redis/asyncio/cluster.py:RedisCluster._execute_command:2057-2340`
  - `redis/asyncio/cluster.py:ClusterNode.__init__:2540-2574`
  - `redis/asyncio/cluster.py:ClusterNode.__eq__:2582-2583`
  - `redis/asyncio/cluster.py:ClusterNode.__del__:2590-2604`
  - `redis/asyncio/cluster.py:ClusterNode.acquire_connection:2618-2643`

## h19

- project: redis-py; clone `/home/redazzo/Projects/trials/redis-py`; commit `4e683a6776fee9d8bc4fc2ecc4ebfc138b021aec`
- members:
  - `redis/asyncio/connection.py:parse_ssl_verify_flags:2150-2161`
  - `redis/connection.py:SSLConnection._build_ssl_context:3102-3136`
  - `redis/connection.py:SSLConnection._wrap_socket_with_ssl:3138-3239`
  - `redis/connection.py:UnixDomainSocketConnection.__init__:3245-3248`
  - `redis/connection.py:UnixDomainSocketConnection.repr_pieces:3250-3254`
  - `redis/connection.py:UnixDomainSocketConnection._connect:3256-3271`
  - `redis/connection.py:UnixDomainSocketConnection._host_error:3273-3274`
  - `redis/connection.py:to_bool:3280-3285`
  - `redis/connection.py:parse_ssl_verify_flags:3288-3299`
  - `redis/connection.py:parse_url:3339-3395`
  - `redis/connection.py:ConnectionPoolInterface.get_protocol:3402-3404`
  - `redis/connection.py:ConnectionPoolInterface.reset:3406-3408`
  - `redis/connection.py:ConnectionPoolInterface.get_connection:3410-3419`
  - `redis/connection.py:ConnectionPoolInterface.get_encoder:3421-3423`
  - `redis/connection.py:ConnectionPoolInterface.release:3425-3427`
  - `redis/connection.py:ConnectionPoolInterface.disconnect:3429-3431`
  - `redis/connection.py:ConnectionPoolInterface.close:3433-3435`
  - `redis/connection.py:ConnectionPoolInterface.set_retry:3437-3439`
  - `redis/connection.py:ConnectionPoolInterface.re_auth_callback:3441-3443`
  - `redis/connection.py:MaintNotificationsAbstractConnectionPool.__init__:3464-3510`

## h20

- project: redis-py; clone `/home/redazzo/Projects/trials/redis-py`; commit `4e683a6776fee9d8bc4fc2ecc4ebfc138b021aec`
- members:
  - `redis/asyncio/cluster.py:RedisCluster._is_node_flag:1709-1710`
  - `redis/asyncio/cluster.py:RedisCluster._parse_target_nodes:1712-1730`
  - `redis/asyncio/cluster.py:RedisCluster.execute_command:1778-2024`
  - `redis/asyncio/cluster.py:RedisCluster._execute_command:2057-2340`
  - `redis/asyncio/cluster.py:ClusterNode.__init__:2540-2574`
  - `redis/asyncio/cluster.py:ClusterNode.__eq__:2582-2583`
  - `redis/asyncio/cluster.py:ClusterNode.__del__:2590-2604`
  - `redis/asyncio/cluster.py:ClusterNode.acquire_connection:2618-2643`
  - `redis/cluster.py:RedisCluster._execute_command:2821-3189`

## h21

- project: redis-py; clone `/home/redazzo/Projects/trials/redis-py`; commit `4e683a6776fee9d8bc4fc2ecc4ebfc138b021aec`
- members:
  - `redis/asyncio/cluster.py:RedisCluster._execute_command:2057-2340`
  - `redis/cluster.py:RedisCluster._internal_execute_command:2518-2780`
  - `redis/cluster.py:RedisCluster._execute_command:2821-3189`
  - `redis/cluster.py:RedisCluster._record_command_metric:3191-3212`
  - `redis/cluster.py:LoadBalancer._get_round_robin_index:3392-3402`
  - `redis/cluster.py:NodesManager.__init__:3406-3536`

## h22

- project: toki; clone `/home/redazzo/Projects/trials/toki`; commit `599fad4e24cf46c4bd336c6012d68e919c9b4c4b`
- members:
  - `src/toki/adapters/tree_sitter_common.py:name:342-344`
  - `src/toki/adapters/tree_sitter_common.py:named_spans:347-362`

## h23

- project: query; clone `/home/redazzo/Projects/trials/query`; commit `e5e5f4d807f3a1c47924ad8fc2afa9c0d8207881`
- members:
  - `packages/query-devtools/src/TanstackQueryDevtools.tsx:TanstackQueryDevtools.constructor:56-83`
  - `packages/query-devtools/src/TanstackQueryDevtools.tsx:TanstackQueryDevtools.mount:109-169`
  - `packages/query-devtools/src/TanstackQueryDevtoolsPanel.tsx:TanstackQueryDevtoolsPanel.constructor:61-90`
  - `packages/solid-query-devtools/src/devtools.tsx:SolidQueryDevtools:72-127`
  - `packages/solid-query-devtools/src/devtoolsPanel.tsx:SolidQueryDevtoolsPanel:67-124`

## h24

- project: query; clone `/home/redazzo/Projects/trials/query`; commit `e5e5f4d807f3a1c47924ad8fc2afa9c0d8207881`
- members:
  - `packages/preact-query/src/useMutationState.ts:createSnapshotFactory:69-111`
  - `packages/preact-query/src/useMutationState.ts:useMutationState:182-207`
  - `packages/react-query/src/useMutationState.ts:createSnapshotFactory:69-111`
  - `packages/react-query/src/useMutationState.ts:useMutationState:182-208`
  - `packages/solid-query/src/useMutationState.ts:getResult:40-56`
  - `packages/vue-query/src/useMutationState.ts:getResult:120-136`
