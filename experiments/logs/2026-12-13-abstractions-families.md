# Abstractions stage 4: do mirrored paths and co-change find the named families of copies?

Stage 4 of the [abstractions design](../../docs/backlog/abstractions-design.md#stage-4--run-families-as-facts)
([ADR-0025](../../docs/decisions/0025-families-are-facts-for-the-caller.md)): the built
families stage, `toki.stages.families.family_facts`, run from listed units on the four
pinned trial clones at their swept commits, by mirrored paths alone (M), co-change alone (C)
and both (MC), with no judge and no model call. Its pre-registration (B5) was fixed by the
build plan's pushed commit `28fe6a7` (PR #86) and approved on 2026-12-13; it is copied
below, followed by the pinning that applies it, both written before any run. Question,
Arms, Dataset snapshot and Config were written on 2026-12-13 before the run, on branch
`feat/families-build` (session S6a of the families build). Metrics and Decision are written
after the run and the blind hand read (session S6b).

## Question

Do mirrored paths and co-change, as the families stage reads them, find the families of
copies that were named before them, while calling few sibling groups families? The rule,
quoted as approved (the links' targets re-pointed from the design doc's folder to this one):

> **Stage 4's pre-registration (B5).** Fixed here, before any run; the experiment's log copies
> it, under the `abstractions` tag. All four repositories are public.
>
> - *Positives.* Two sets, frozen into the run's folder before any run, each family with its
>   members, the member that appears in a finding or group of the repeat, and how it was
>   named (lockstep commits, or a late commit, which marks a family with a known hole):
>   - *Known:* the four families of [the family
>     entry](../../docs/backlog.md#find-the-abstraction-a-family-of-copies-calls-for), stage 3's
>     positives: redis-py's recorder, its re-auth listeners and its `scan_iter` loops, and
>     lit-query's controllers. A known family not found is a miss. These were named before
>     the signals under test were in view; this also answers [the company
>     entry](../../docs/backlog.md#a-pairs-company-cannot-see-most-families-of-copies), whose trigger
>     this stage fires, by testing whether path or history sees the families a company
>     cannot.
>   - *Named:* the families the trial repeat's reviewers named, from its archive
>     (`repeat/s3/review/`), the known four left out. About 18: hono 5 (`getHeaders` V1, V2
>     and ALB; the BOM fix's four `createResult` copies; jwt and jwk; trailing-slash; the
>     client array loop), TanStack Query 4 (react and preact `useBaseQuery`; the react and
>     preact devtools; `HydrationBoundary`, `suspense`, `useMutationState`; the
>     query-devtools panels), redis-py about 9 (sync and async cluster, connection, client
>     and multidb; one-file families in `_parsers/commands.py`, `asyncio/sentinel.py` and
>     `commands/metadata.py`; the cluster retry step; the serializer `pack`), toki none.
>     These reviewers saw mirrored paths and lockstep commits, the two signals under test,
>     so finding them shows that the code repeats what the reviewers saw, not more.
>   - Both sets are small and lean on redis-py, so, as in stage 3, the result is a lead stated
>     with its counts per project, not a measured rate.
> - *Sibling set.* The units the trial repeat's read of `existing` called `noise (sibling)`:
>   hono's routers, react against solid and svelte `useBaseQuery`, the RESP2 and RESP3
>   parsers; frozen the same way.
> - *Snapshot and config.* Each project's pinned clone at its swept commit (hono `f2d18687`,
>   TanStack Query `e5e5f4d8`, redis-py `4e683a67`, toki `599fad4e`), the stage run from each
>   listed unit, with no judge. Mirror roots, as a person following ADR-0025 would write
>   them:
>   - hono: the adapters, `adapters/{ant,aws-lambda,bun,cloudflare-workers,deno,lambda-edge,
>     netlify,service-worker,vercel}/src`, one group; and the routers,
>     `src/router/{linear,pattern,reg-exp,smart,trie}-router`, another, listed so that the
>     sibling test can fail on the case the ADR names.
>   - TanStack Query: `packages/{angular,preact,react,solid,svelte,vue}-query/src`;
>     `packages/{angular,preact,react,solid,svelte,vue}-query-devtools/src`;
>     `packages/{angular,preact,react,solid,svelte}-query-persist-client/src`; three groups.
>     lit-query is in none: its controllers have no twin by path.
>   - redis-py: `redis` and `redis/asyncio`. The RESP2 and RESP3 parsers are two files in one
>     directory, so only co-change can pair them.
>   - toki: none, so co-change only.
>
>   Co-change at B6's values: 2 shared commits, 30 files, 20 candidates.
> - *Arms.* M, mirrored paths alone; C, co-change alone; M∪C, both.
> - *Found.* A family is found by an arm when, from its listed member, the arm proposes at
>   least one other member of it.
> - *Sibling count.* A sibling-set unit counts against an arm when the arm proposes a family
>   for it that holds another sibling-set unit.
> - *Hand read.* From the repeat's shown findings, 32 units drawn with seed 20261213, 8 a
>   project (toki's, if fewer, made up from redis-py). Every group any arm proposes for them
>   is pooled, duplicates merged, shuffled, and written without its arm; each is read against
>   the code and sorted into *family* (one rule or behaviour kept in step by hand), *sibling*
>   (one role done in different ways) or *unrelated* (no shared job). Only then is the arm
>   map opened. If the arms propose fewer than 12 groups in all, 8 more units a project are
>   drawn, up to 64; if still fewer than 12, the read is *not measurable* and stage 5 does not
>   fire on it.
> - *Decision.* Stage 5 fires for M∪C when all of these hold: it finds at least 3 of the 4
>   known families and at least 60% of the named; it counts against at most a third of the
>   sibling-set units; and of the groups it proposes in the hand read, sibling and unrelated
>   together are at most 25%. If M∪C fails but one arm passes, stage 5 ships that arm alone. If
>   no arm passes, stage 5 does not run, families stay in the JSON only, and the method is
>   revisited in a new ADR, as ADR-0025's consequences say.
> - *Reported, not deciding.* Per family and arm, the share of its members proposed (the
>   recorder found through one twin is not one block for 74 functions). For each family named
>   by a late commit, whether the arm's holes name that commit and the member it missed. The
>   members whose history was not read. Seconds per unit on each clone, the cost N2 turns on.
>   The same counts at 1 shared commit (B6).

**Pinning, written before the run.** The sets were fixed by
`uv run python -m experiments.families_found pin experiments/configs/abstractions-families.toml runs/2026-12-13-abstractions-families/sets.json`
from the repeat's archive, read in place, and the clones read at their swept commits; no arm
was run. Where B5 leaves a choice, the pinning makes it so:

- *Listed member.* Each family's listed member is the first member, by file, start line and
  symbol, of the sweep group or check finding its evidence names (stage 3's rule), read at
  the swept commit by file, symbol and level. Every listed unit is at its swept commit.
- *Copies, and found.* A named family's copies are the units the reviewers' rows name, each
  with the units nested in it; for jwt and jwk, named across four groups (`hono-tg002`,
  `tg004`, `tg009`, `tg026`), the copies are the two middleware functions, `jwt.jwt` and
  `jwk.jwk`. A known family's members are stage 3's (`company_size.in_family`), each
  function one copy. An arm *finds* a family when the family it proposes from the listed
  member holds a unit of another copy: a block of the listed member's own copy does not
  count. "Share of members proposed" is the copies proposed over the copies the swept commit
  holds at the listed member's level, less the listed one.
- *Known set.* Stage 3's four, pinned to the same sweep groups, which the repeat's redis-py
  and TanStack sweeps list under the same ids: recorder `g-copies-722838b69dd34fa4`
  (listed `record_connection_timeout`), lit-query `g-copies-86172c4392fe29c6`
  (`IsFetchingController.subscribe`), re-auth `g-near_copies-9dac6434ecb32c01`
  (`RegisterReAuthForPooledConnections.listen`), `scan_iter`
  `g-near_copies-706417b129658832` (`ScanCommands.sscan_iter.while@1`). How named: the
  family entry, before path or history was tried.
- *Named set.* 18 families, from the review files' rows (`repeat/s3/review/verdicts-*.md`)
  whose evidence names them; each is one constant in `experiments/families_found.py`
  (`NAMED`), and `sets.json` holds its source's members and its listed member:

  | Project | Family | Source (review row) | Listed member | How named |
  |---|---|---|---|---|
  | hono | `getHeaders` V1, V2, ALB | `g-near_copies-da6364fd` (tg025) | `EventV2Processor.getHeaders` | late commit: `38f756dd` missed V2, `8b7f9e97` |
  | hono | BOM fix's `createResult` | `f-a3f04d67` (t006) | `EventProcessor.createResult` | lockstep `64d4cd22` |
  | hono | jwt and jwk | `g-copies-76b0a841` (tg004) | `jwk.jwk.if@2` | lockstep `5463db27`, `30277aee` |
  | hono | trailing-slash | `g-near_copies-0ead6259` (tg008) | `trimTrailingSlash.trimTrailingSlash` | lockstep `02377efd`, `034223f1` |
  | hono | client array loop | `g-copies-28b7592d` (tg001) | `ClientRequestImpl.fetch.if@6` | late commit: `2059584f` missed `utils.ts`, `c4a44071` |
  | TanStack | react and preact `useBaseQuery` | `f-f3d3c9fb` (d007) | preact `useBaseQuery` | late commit: `ed20b6d7` missed preact, `2ce51902` |
  | TanStack | react and preact devtools | `f-86f10d17` (t002) | `PreactQueryDevtools` | late commit: `0992a929` (React got what Preact had) |
  | TanStack | `HydrationBoundary`, `suspense`, `useMutationState` | `g-copies-72cd0970` (dg003) | preact `HydrationBoundary.if@1` | lockstep `a1119e5a`, `1f8d134e`, `c7a77c62` |
  | TanStack | query-devtools panels | `g-near_copies-ea4eb9e7` (tg049) | `TanstackQueryDevtools.mount` | lockstep `7b19d49e`, `0e9d5b56`, `fd62c958` |
  | redis-py | sync and async cluster | `g-copies-6dd60368` (tg026) | async `NodesManager.initialize.if@42` | lockstep `547efc33`, `8a8cb8a5`, `f9a7a35b` |
  | redis-py | sync and async connection | `g-copies-4224fb0f` (dg001) | async `…_update_connections_settings_without_locking.if@3` | reviewer's read; no commit cited |
  | redis-py | sync and async client | `g-copies-ceb182da` (tg057) | async `add_debug_log_for_operation_failure` | lockstep `0ad786ed` |
  | redis-py | sync and async multidb | `g-copies-6d27c47e` (tg025) | async `MultiDBClient._perform_initial_health_check` | lockstep `24974fea` |
  | redis-py | `_parsers/commands.py` `get_keys` | `g-copies-45013c3f` (tg015) | `CommandsParser.get_keys.if@11` | late commit: `883fca71` missed async, `2c2860dd` |
  | redis-py | `asyncio/sentinel.py` | `g-copies-66e21213` (tg021) | `Sentinel.master_for` | lockstep `19b55c62`, `012f7cf7`, `408806c8` |
  | redis-py | `commands/metadata.py` | `g-copies-228546e5` (tg011) | `BaseMetadataResolver.__init__` | lockstep `081923b8`, `5b3c8719`, `d8da3826` |
  | redis-py | cluster retry step | `g-copies-7551da27` (tg029) | `RedisCluster._internal_execute_command.if@7` | lockstep `42b3784b`, `2669787b` |
  | redis-py | serializer `pack` | `g-copies-f0f47373` (tg069) | async `AbstractConnection._pack_command_python.if@4` | drift in the code (an assert only async has); no commit cited |

  "Connection" is the one sync and async connection pair the reviewers read as one rule
  (dg001), not `parse_ssl_verify_flags` (dg005, tg040), which the trials planted. For a
  late commit, the hole the entry looks for is that commit with the copy it missed.
- *Sibling set.* Both units of each row of `verdicts-existing-ns1.md` classed `noise
  (sibling)` (ex-040 to ex-060, ex-082 to ex-085), and the RESP2 and RESP3 parsers that B5
  names, as the repeat's `redis-py-tg009` group (its review row: "sibling parsers"): hono
  `LinearRouter.match`, `Node.search`, `PatternRouter.match`, `PatternRouter.add`,
  `RegExpRouter.add`, `PreparedRegExpRouter.add`; TanStack solid and react `useBaseQuery`,
  svelte `createBaseQuery`; redis-py `_AsyncRESP2Parser.read_response.if@2` and
  `_AsyncRESP3Parser.read_response.if@2`. 11 units, all at the swept commits. A unit counts
  against an arm when the family it proposes holds another of the 11 by file, symbol and
  level.
- *Hand read draw.* The units of the repeat's shown check findings (verdict not
  `not_similar`), once each, that are at their project's swept commit (toki 9, hono 6,
  TanStack 17, redis-py 11; the rest are on deleted paths or plants), shuffled per project
  with seed 20261213 in the order toki, hono, TanStack, redis-py; the first 8 a project are
  drawn and the next 8 kept for the extra draw. hono has 6, so its shortfall of 2 is made up
  from redis-py, as B5 does for toki's, and 32 units are drawn (redis-py 10). A group is the
  whole family an arm proposes from a drawn unit, that unit included; groups with the same
  members are one, its arms merged. They are shuffled with the seed, their members sorted by
  file and line, and written without arm, basis or commits.

## Arms

Each arm is the built stage under one project config, set by the config file's `arms`
tables, each with its own version suffix:

| Arm | Setting | What it proposes |
|---|---|---|
| M | `cochange_max_candidates = 0` | mirrored twins only (no co-change candidate is read) |
| C | `mirror_roots = []` | co-change only |
| MC | neither | both (M∪C) |
| C1 | `mirror_roots = []`, `cochange_min_commits = 1` | reported, not deciding (B6) |
| MC1 | `cochange_min_commits = 1` | reported, not deciding (B6) |

From each listed unit the stage is called as for one shown finding whose two sides are that
unit, with base and head the swept commit, through `GitRepo` and `MultiParser` on the
clone; the module map is the F14 fallback (importability is not measured here). Each unit
gets a fresh call (no history shared between units or arms), one at a time, and its wall
time is its seconds.

## Dataset snapshot

Four public repositories (ADR-0014), the trials' pinned clones in `~/Projects/trials/`
(full history, not shallow), outside this tree, read only at their swept commits: toki
`599fad4e24cf46c4bd336c6012d68e919c9b4c4b` (github.com/redazzo/toki), hono
`f2d18687692ee6300620f80f392f9eaea2c1ab29` (github.com/honojs/hono), TanStack Query
`e5e5f4d807f3a1c47924ad8fc2afa9c0d8207881` (github.com/TanStack/query), redis-py
`4e683a6776fee9d8bc4fc2ecc4ebfc138b021aec` (github.com/redis/redis-py). Sets and units come
from the trial repeat's archive,
`runs/2026-12-12-judge-prompt-p6-trial-repeat/repeat.tar.gz` (SHA-256 `6fba468e…`): its
review files (`s3/review/`), sweeps (`s2/out/<project>/sweep.json`) and saved checks
(`saved-runs/`). The frozen sets: `runs/2026-12-13-abstractions-families/sets.json`.

## Config

`experiments/configs/abstractions-families.toml`: per project, its clone, commit and
config, which is the repeat's config of that project (`repeat/configs/<project>.toml`:
`extends = "v4"` with the trial's `source_roots` and `exclude_globs`) with the mirror
roots B5 lists and a version of its own (`abstractions-families-<project>`, plus the arm:
`-M`, `-C`, `-MC`, `-C1`, `-MC1`); co-change at B6's values, v4's defaults (2 shared
commits, more than 30 files is bulk, 20 candidates); the seed 20261213; and the arms. The
run output repeats the config (`families.json`'s `config`; 5 MB as written, so it is
gzipped: `families.json.gz`). Built from toki at `28fe6a7`
plus the uncommitted families build of `feat/families-build` (sessions S1 to S5).

## Metrics

Written on 2026-12-13 after the run and the blind hand read (session S6b). Outputs in
`runs/2026-12-13-abstractions-families/`: `metrics.json` (found, siblings and the reported
figures), `hand-read-groups.md` (the 24 groups as the reader saw them),
`hand-read-classes.md` (the reader's classes, its rule for mixed groups in its header) and
`hand-read-shares.json`, written by
`uv run python -m experiments.families_found shares runs/2026-12-13-abstractions-families`
from the classes and the arm map (`hand-read-arms.json`), which it checks against a fresh
pooling of the run's families.

**The deciding counts.**

| Arm | Known found (of 4) | Named found (of 18) | Sibling units against (of 11) | Hand read: groups | family | sibling | unrelated | sibling + unrelated |
|---|---|---|---|---|---|---|---|---|
| M | 1 | 4 (22%) | 2 | 4 | 3 | 1 | 0 | 1 (25%) |
| C | 0 | 6 (33%) | 5 | 16 | 7 | 0 | 9 | 9 (56%) |
| MC (M∪C) | 1 | 9 (50%) | 7 | 17 | 8 | 0 | 9 | 9 (53%) |

Per project, found (known; named): M redis-py 1/3, TanStack 0/1; hono 0/5, TanStack 2/4,
redis-py 2/9. C redis-py 0/3, TanStack 0/1; hono 1/5, TanStack 3/4, redis-py 2/9. MC
redis-py 1/3, TanStack 0/1; hono 1/5, TanStack 4/4, redis-py 4/9. The one known family
found is the recorder, through its async twin (M). Sibling units against, per project: M
hono 0/6, TanStack 2/3 (react and solid `useBaseQuery`, each holding the other), redis-py
0/2; C hono 5/6 (the routers, co-changed), TanStack 0/3, redis-py 0/2; MC hono 5/6,
TanStack 2/3, redis-py 0/2. The RESP2 and RESP3 parsers are proposed by no arm.

**The hand read.** The 32 drawn units gave 24 groups over the three arms (at least 12, so
no extra draw), read by a separate reader shown only `hand-read-groups.md` and the code:
family 11, sibling 1, unrelated 12. All 12 unrelated groups come from co-change (C or MC):
six are contiguous spans of one file (redis-py `connection.py`, `cluster.py`,
`asyncio/cluster.py`) whose functions share commits but no job, three of them holding a
true twin pair (`parse_ssl_verify_flags`; async and sync `_execute_command`) that the rest
of the span outnumbers; the other six pair a caller with its callee or the halves of one module (hono's
cookie code, trie router, `splitRoutingPath`; toki's `tree_sitter_common.py`). The one
sibling group is M's react, preact, solid and vue `useBaseQuery`. The reader's note on
h02 (preact and react `useBaseQuery` with preact `useQueries`): the three keep one rule,
and preact's `useQueries` "has already drifted (no `observer.updateResult()` after
subscribe, useQueries.ts:393 vs useBaseQuery.ts:121)".

**Reported, not deciding.**

- *C1 and MC1 (1 shared commit, B6).* Known found 3 of 4 each (recorder 17 and 18 of its
  50 other copies proposed, re-auth 12 of 22, `scan_iter` 5 of 7; lit-query not), named 6
  and 9 of 18, as at 2 commits; sibling units against 6 (hono 6/6) and 8 (hono 6/6,
  TanStack 2/3) of 11. Their groups were not in the hand read (it pooled M, C and MC, as
  B5's arms): of the 25 groups each proposes for the drawn units, one equals a read group
  (C1 h12, MC1 h19, both unrelated) and 24 were not read.
- *Share of members proposed* (copies proposed over the listed member's other copies at
  the swept commit), MC: recorder 1 of 50, lit-query 0 of 138, re-auth 0 of 22,
  `scan_iter` 0 of 7; of the named families found, every two-copy family 1 of 1, the react
  and preact devtools 2 of 3, `HydrationBoundary`, `suspense`, `useMutationState` 1 of 5.
  Families proposed with members outside the named family (MC): trailing-slash 1,
  `useBaseQuery` 3, query-devtools panels 4, metadata resolvers 6, sentinel 1; and for
  unfound families, cluster 18, connection 14, client array loop 5, `get_keys` 5.
- *Late commits.* `useBaseQuery`'s `ed20b6d7`: among the family's commits and a hole
  naming preact, in every arm. The devtools' `0992a929`: the same in C and MC (M proposes
  no family). `get_keys`' `883fca71`: among the commits C and MC read, but no hole names
  the async copy, which they do not propose. The client array loop's `2059584f`: not among
  the commits (C, MC). `getHeaders`' `38f756dd`: no arm proposes a family.
- *History not read.* None in M, C or MC; at 1 commit, two toki members in C1 and MC1
  (`home.py` `_toki_checkout`, `home_for`).
- *Seconds per unit* (mean, median, max), MC: toki 0.05, 0.01, 0.2; hono 2.1, 0.9, 7.5;
  TanStack 3.4, 1.6, 17.1; redis-py 2.0, 0.9, 9.9. M is cheaper (at most 7.3 s), MC1
  dearer (at most 19.7 s). No unit failed.

## Decision

Written on 2026-12-13 by B5's rule, after the blind hand read (session S6b).

**No arm passes; stage 5 does not fire.** M∪C fails all four tests: it finds 1 of the 4
known families (3 needed) and 9 of the 18 named (50%, 60% needed), counts against 7 of the
11 sibling-set units (at most 3 allowed, a third), and 9 of its 17 hand-read groups are
sibling or unrelated (53%, at most 25%). Neither arm alone passes, so none ships by
itself: M finds 1 known and 4 named (22%), though it keeps within the sibling test (2 of
11) and the hand read's (1 of 4, 25%, at the limit); C finds 0 known and 6 named (33%),
counts against 5 sibling units and has 9 of 16 groups unrelated (56%). As B5 says, stage
5 does not run: the families stay in `toki check`'s JSON only (`families`,
`families_not_computed`), the text output and the instruction are unchanged, and the
method is revisited in a new ADR, as ADR-0025's consequences say.

The counts are small and lean on redis-py, so this is a lead, not a rate. What they show:
mirrored paths find twins with one name at one place (the recorder's async twin, the sync
and async client and multidb, preact and react `HydrationBoundary`), but not twins whose classes or
files are named apart, nor one-file families; co-change finds hand-kept groups where
commits touch few files (the TanStack devtools and panels, sentinel, metadata) but, in the
nearest-first candidates of a long file, proposes contiguous spans that share commits and
no job, and pairs a caller with its callee. One shared commit (C1) reaches 3 of 4 known
families, at the cost of every hono router unit. No setting is changed; nothing in the
shipped configs cites this entry.
