# Committed judge prompt p6 on the four 2026-12-09 trial projects (trial repeat)

A field check, not a test: the four
[2026-12-09 trials](../../docs/records/2026/2026-12-09-four-trial-comparison/README.md)
repeated with toki 0.5.0 and the committed `p6`, at the same pinned commits. Each project
gets the trials' planted checks, its `--commits` replays (not redis-py's: Dataset
snapshot), one sweep, and one new planted positive for `existing`, the candidate helper
that toki 0.5.0 adds to a finding's JSON. It decides nothing. `p6`'s pre-registered test
against `p5` on held-out sets decides
([backlog](../../docs/backlog.md#verbatim-copies-judged-intentional)). This head (Question,
Arms, Dataset snapshot, Config, Outputs) was written on 2026-12-12, before any judged run,
on branch `chore/p6-trial-repeat`. Metrics and Decision were written after the runs, the
same evening, from the counts and the reviewers' reads. Two facts in the head were corrected
then, each marked "Corrected after the run".

## Question

How does the committed `p6` judge real work, and how does that set against the trials
(toki 0.3.0, `v4`, `p5`) and the [field replay](./2026-12-12-judge-prompt-p6-trial-replay.md)'s
draft-`p6` arm? Does `existing` name the helper a planted re-write inlined? The entry will
report:

- checks: findings by verdict and confidence per project, against the trial and the draft
  arm; runs of `intentional` findings per commit;
- the trials' planted copies (caught, verdict, confidence), and the four `existing` plants:
  is the plant's pair with its match found, its verdict, and is the helper its `existing`;
- the one-sided fixes the trials knew, named or not in `proposed_change`: hono `38f756dd`,
  TanStack Query `ed20b6d75`, and redis-py RESP2 (the `5f4ded82` buffer guard RESP3 has,
  through the one check over that commit, and the sweep if its budget reaches the group);
- `company:` sizes, as printed, per finding;
- `existing` per finding, read by hand: a helper the new code could call, a third
  near-copy, noise, or `null` (none found, or not searched);
- sweeps: groups delivered, `intentional`, not similar, unjudged; the confidence of what is
  delivered;
- `intentional` verdicts with no ranges, and the pairs `outside_changed_lines` drops;
- every finding and sweep group whose verdict differs from the trial or the draft arm, with
  one line on which is right, read against the code;
- jobs that failed or were skipped; judge calls and minutes per project.

**No rule.** No figure here passes or fails anything. The figures are leads for the backlog
and for the pre-registered test.

**What this repeat cannot show.** `p6` was drafted with the trials' records in view, so these
projects are development data for it, not held out. Set against the draft arm, a change
mixes the committed text's edits (PR #79's review changed the boilerplate rule) with what
changed in toki from 0.4.0 to 0.5.0. Sweeps run at the default budget of 300 judge calls,
where the replay's ran at 1,500, so sweep counts compare with the trials' first sweeps, not
with the replay's. The four plants were written by the session that measured them, and each
was kept because its cosines cleared the cut: they show whether `existing` and the judge
handle a re-written helper, not how often one is found. redis-py's six replayed commits
are not re-run (Dataset snapshot). The verdicts will be read by reviewer agents, not by the
user, and each pair is judged once, so verdict noise is not measured.

## Arms

One arm runs. The other two sides are the earlier runs' outputs.

| Side | Run | Prompt | System text SHA-256 |
|---|---|---|---|
| committed `p6` | here, toki 0.5.0 (uv tool, `toki --version` 0.5.0) | `system_prompt("p6")` as committed in `ddebf80` | `7509d50f32bf48acf271df61aac77a75e650a28fef196652eef7d34a96668ee2` |
| draft `p6` | the field replay, toki 0.4.0 | `system_prompt("p6")` of `cd1aed1` | `9717c5525379cf65c8b860361f6e01d41386a603fcd3246d7312520176bbc632` |
| trials | 2026-12-09, toki 0.3.0, `v4` | `p5` | `eba6fc7faaceb31b035392656c4ca3aa5e0312c4fc0440f167da72308a6592f6` |

The judge is the `cli` backend, with the model and effort the runs settle (the working
folder's D5; its recommendation is the backend's default, `claude-sonnet-5-5` at `medium`,
as the replay ran). Corrected after the run: it ran the default, `claude-sonnet-5-5` at
`medium`, as the verdict cache's keys record. Jobs run one at a time through the CLI: `toki check --commits A..B
--json` and `toki sweep --json`. Each config has a version of its own, so no verdict comes
from the trials' or the replay's caches.

## Dataset snapshot

Four public repositories (ADR-0014), in copies of the trials' clones (`cp -a`, so the
trials' snapshot commits, which no ref held, came across; each copy pins them under
`refs/snapshots/`). They are local only, and their push URL is disabled.

| Project | Repository | Swept commit | Checks (head commits) |
|---|---|---|---|
| toki | redazzo/toki | `599fad4e` | 8: `4249a2ae`, `48ad4a07`, `4c922fff`, `a1bfea0b`, `c6eb9ae9`, `f5d81a4c`, `fd99638c`*, `ab09b35a`† |
| hono | honojs/hono | `f2d18687` | 9: `00ee8757`, `0c2c365e`*, `16321afd`, `38f756dd`, `6217f4b7`, `64d4cd22`, `7e0555d1`, `a1946287`, `b9608de7`† |
| TanStack Query | TanStack/query | `e5e5f4d8` | 9: `00dc8de8`, `0992a929`, `1f8d134e`, `2ce51902`, `7ea02785`, `ab57b9a8`*, `c2088616`, `ed20b6d7`, `95d3fb2b`† |
| redis-py | redis/redis-py | `4e683a67` | 4: `06128778`*, `4aae0ef9`*, `02ac2fe2`†, `5f4ded82` |

Each replayed check runs over the same `base..head` as the replay's `driver.log`. A head
marked * is a trial's snapshot of its planted copies, checked against the swept commit. One
marked † is this repeat's `existing` plant, also on the swept commit. redis-py runs none
of its six replayed commits (`0f3a2ebd`, `2669787b`, `30bd3cf6`, `34be893e`, `b30380dd`,
`d6e06691`; 563 calls in the trial; the replay ran them all under the draft). It gets one
check instead, over `2a493975..5f4ded82`, the commit that added the buffer guard to RESP3,
to see whether `p6` names the guard RESP2 lacks: at a budget of 300, the trial's sweep
judged 6 of its 636 near-copy groups, and only the full sweep found RESP2. Each project gets
one sweep of its swept commit at the default budget (300). That is 30 checks and 4 sweeps.

**The `existing` plants.** Each is one commit on the swept commit, marked as planted in its
message, never pushed: a new function N that does the job of an existing function M, with
a helper H that M calls written out inline. Cosines are from the repeat's index of the
swept commit (stages 1 to 4, no judge call), against the cut of 0.70. In each, the N~M pair's
first `existing` candidate is H.

| Project | N (new) | M (match) | H (helper M calls) | N~M | N~H | M~H |
|---|---|---|---|---|---|---|
| toki | `src/toki/adapters/deliberate.py:deliberate_copies_at` | `src/toki/adapters/sweep_file.py:read_deliberate_copies` | `sweep_file.py:parse_sweep_file` | 0.8835, also proven | 0.8333 | 0.7706 |
| hono | `src/middleware/session-cookie/index.ts:readSessionCookie` | `src/helper/cookie/index.ts:getSignedCookie` | `src/utils/cookie.ts:parseSigned` | 0.7785 | 0.7478 | 0.8564 |
| TanStack | `packages/vue-query/src/devtools/devtools.ts:timelineStateText` | `packages/vue-query/src/devtools/utils.ts:getQueryStateLabel` | `utils.ts:getQueryState` | 0.8124 | 0.8049 | 0.8926 |
| redis-py | `redis/_parsers/resp3.py:_legacy_score_reply` | `redis/_parsers/helpers.py:_score_to_resp2_reply` | `helpers.py:_score_to_resp2_bytes` | 0.9034 | 0.8864 | 0.9008 |

Two plants differ from what they copy. hono's N verifies the signature without the `0xff`
prefix that `signedData` (`src/utils/cookie.ts`) puts first, so it rejects every cookie hono
signs. TanStack's N tests stale before inactive, so a stale query with no observers reads
`stale` where `getQueryState` says inactive. The toki and redis-py plants behave as their
M. In all four, the right decision is to reuse M or H.

## Config

Four files, in the archive's `configs/`: each is the replay's `<project>-p6.toml` (the
trial's config, `extends = "v4"` with the trial's `source_roots`, for TanStack its
`module_map = "repository"`, and for hono, TanStack and toki its `exclude_globs`), with
`prompt_version = "p6"`, a new `version` and no `sweep_judge_budget`. The versions are
`v4-toki-trial-p6c`, `v4-hono-trial-p6c`, `v4-tanstack-p6c` and `v4-redis-trial-p6c`. Each
job's output carries the full config it ran. Corrected after the run: the `--json` output
carries only the config's version; each check's saved `run.json` names the config file, and
the four files are in the archive.

## Outputs

`runs/2026-12-12-judge-prompt-p6-trial-repeat/repeat.tar.gz`, with its SHA-256, will hold
the driver and its log, the configs, each job's `--json` output and stderr, each check's
saved run, the plants' sources and their measurements, and the readers' scripts and inputs.

The archive (SHA-256
`6fba468ecb5a336b26fb45b744779ff251a2a17d1573ef48a5fa18b1633c7675`, 1.1 MB, gzipped from
7.5 MB) holds, under `repeat/`:

- `s1/`: the index builds (`build_indexes.sh` and each build's output), `plant.sh`, the
  plants' sources (`plants/`), `measure.py` and its `plant-measures.txt`, and the job list
  `jobs.txt`;
- `configs/`: the four configs;
- `s2/`: the driver `run_repeat.py`, its `driver.log`, `status.json` and `jobs.json`, and
  `out/<project>/`, each job's `--json` output and stderr;
- `saved-runs/<project>/`: each check's saved run (`run.json`, `findings.json`, which lists
  the `not_similar` verdicts too, `answers.json`, and the snapshot patch where there is one);
- `s3/`: `analyze.py`, with what it wrote (`summary.md`, the per-commit tables; `counts.json`;
  `changes.md`, every changed verdict with both judges' text; `existing.md`, every non-null
  `existing`), the reviewers' inputs and their verdicts (`review/`).

The replay's own outputs, which `analyze.py` reads for the other two sides, are in its
archive. Paths in both name the machine that ran them.

## Metrics

**Jobs.** 34 of 34 `ok`, none retried, none failed open, 2026-12-12 19:56 to 21:18 NZDT.

| | toki | hono | TanStack | redis-py |
|---|---|---|---|---|
| Checks (minutes) | 11.4 | 10.3 | 6.8 | 4.6 |
| Sweep (minutes) | 1.5 | 6.8 | 16.9 | 23.2 |
| Judge calls, checks / sweep | 146 / 20 | 118 / 88 | 60 / 226 | 44 / 300 |

**Check findings** a session reads (every verdict but `not_similar`), over the 25 jobs all
three sides ran (each project's replayed checks and the trials' planted checks; redis-py has
only its two planted checks there):

| Project | Trial (`p5`) | Draft `p6` | Committed `p6` |
|---|---|---|---|
| toki | intentional 6, extract 1, reuse 1 | intentional 1, extract 2 (1 low), reuse 1 | intentional 1 (low), extract 2 (1 low), reuse 1 |
| hono | intentional 3, extract 1, reuse 3 | extract 8 (3 low), reuse 4 | extract 7 (4 low), reuse 4 (1 low) |
| TanStack | intentional 28, reuse 2 | intentional 3, extract 5 (2 low), reuse 2 | intentional 6 (3 low), extract 6 (4 low), reuse 2 |
| redis-py | reuse 3 | reuse 3 | reuse 3 |
| **All** | **48: intentional 37 (27 high), extract 2, reuse 9** | **29: intentional 4, extract 15 (6 low), reuse 10** | **32: intentional 7 (4 low), extract 15 (9 low), reuse 10 (1 low)** |

Judge calls on those jobs: 316, 323 and 322. Committed `p6` gave 14 of its 32 findings at
low confidence (the draft 6 of 29, the trial none), and no `intentional` at high. Its five
jobs of its own (the four `existing` plants and redis-py's `5f4ded82`) add 12 findings.

**Ranges and the `outside_changed_lines` drop.** Committed `p6` cached 210 `intentional`
verdicts over all its checks and sweeps, 3 of them with no `matched_ranges` (the draft 29 of
814, as the replay counted). Over the common jobs `outside_changed_lines` dropped 23 pairs
under the trial, 6 under the draft and 1 under committed `p6`; over all its jobs, 4 (toki
`c6eb9ae9` 1, and 3 block pairs of redis-py's `cluster.py` in the `5f4ded82` check).

**The trials' planted copies.** All three sides caught every one, with the same pairs and
cosines, all `reuse_existing` at high: toki 1, hono 2, TanStack 2, redis-py 3
(`06128778`); `4aae0ef9` has no unit to check on any side. toki's planted re-write (cosine
0.659) stays under the cut.

**The four `existing` plants.** Each plant gave two findings that mirror each other: N
paired with M, with H as its `existing`, and N paired with H, with M as its `existing`.

| Project | N ~ M | N ~ H | What the judge's text says |
|---|---|---|---|
| toki | `reuse_existing` medium (proof, renamed); `existing` H, importable `allowed`, `in_company` false | `reuse_existing` high; `existing` M | Names H, and calls M "the whole job" with only the error wording different: right |
| hono | `extract_shared` medium; `existing` H, importable `unknown` | `extract_shared` medium; `existing` M | Proposes calling M or H, under an `extract` verdict. Neither names the drift: N leaves out the `0xff` prefix, so it rejects every cookie hono signs. A third pair, N ~ `generateSignedCookie`, is `not_similar` high, and its `existing` is M, the helper the verdict missed |
| TanStack | `reuse_existing` medium; `existing` H | `extract_shared` medium; `existing` M | On N ~ M it names H but assumes H checks in N's order (wrong). On N ~ H it finds the order difference: a stale query with no observers reads `stale` in N and inactive in H |
| redis-py | `reuse_existing` medium; `existing` H | `reuse_existing` high; `existing` M | Right on both. N also pairs with four `*_resp3_to_resp2_legacy` parsers (2 `reuse_existing` low, 2 `not_similar` low); each change text points at M, which the judge saw only as a call in the parser |

In all four the right decision is reuse. The judge proposed reusing M or H in each, though
under `extract_shared` for hono, and caught one of the two drifts (TanStack's order, not
hono's prefix).

**The one-sided fixes the trials knew:**

- hono `38f756dd` (V1 and ALB got `sanitizeHeaderValue`, V2 did not; `8b7f9e97` fixed V2
  later): 3 `extract_shared` (2 low), none dropped; 2 say V2 lacks the sanitizing. The draft
  gave 4 (3 low), 2 of them naming it. The trial gave 2 `intentional` that cite the
  difference as a reason to keep both, and dropped 11 pairs.
- TanStack Query `ed20b6d75`: shown, `intentional` medium, as under the draft. (The trial
  showed it among 7 `intentional` high findings, and its change text asked whether both
  React-side changes should be ported.) Committed `p6`'s change text names the `query` argument preact's
  `ensurePreventErrorBoundaryRetry` call lacks, one of the two changes preact took later. It
  does not name the `subscribed` rule in `_optimisticResults`, which the draft named, and it
  adds the missing server-snapshot argument, which is by design (preact's two-argument shim,
  `packages/preact-query/src/utils.ts:22`).
- redis-py RESP2: at the default budget the sweep judged 205 of 834 groups and left the RESP2
  group unjudged, as the trial's did. The check over `2a493975..5f4ded82` shows RESP3's
  `read_response` ~ RESP2's, `extract_shared` medium, and says RESP2 lacks the
  `AttributeError` guard around `purge` (and the `is not None` test). Checked against the
  code (`redis/_parsers/resp2.py:12-22`): right.

**Sweeps** (committed `p6` and the trial at budget 300, the draft at 1,500):

| Project | Side | Judged / queue | Delivered | `intentional` | Not similar | Confidence of delivered copy pairs |
|---|---|---|---|---|---|---|
| toki | trial | 18 / 18 | 2 | 7 | 9 | medium 2 |
| toki | draft | 18 / 18 | 6 | 0 | 12 | medium 2, low 4 |
| toki | committed | 18 / 18 | 5 | 0 | 13 | medium 2, low 4 |
| hono | trial | 61 / 61 | 7 | 29 | 25 | medium 7, low 1 |
| hono | draft | 61 / 61 | 29 | 1 | 31 | high 2, medium 18, low 17 |
| hono | committed | 61 / 61 | 27 | 2 | 32 | high 3, medium 12, low 20 |
| TanStack | trial | 104 / 104 | 7 | 83 | 14 | high 5, medium 13 |
| TanStack | draft | 104 / 104 | 45 | 40 | 19 | medium 25, low 44 |
| TanStack | committed | 104 / 104 | 43 | 43 | 18 | medium 23, low 44 |
| redis-py | trial | 204 / 834 | 43 | 160 | 1 | high 14, medium 32, low 1 |
| redis-py | draft | 834 / 834 | 310 | 468 | 54 | high 28, medium 233, low 229 |
| redis-py | committed | 205 / 834 | 97 | 107 | 1 | high 12, medium 53, low 66 |

Each budget reached every group on toki, hono and TanStack, so those rows compare in full.

**`company:`** All 44 of committed `p6`'s findings carry one: 33 from cosine hits, 11 from a
shared run. Sizes as printed: 0 on 2 (hono's `restoreGroups` and redis-py's
`combine_key_args`, the case of no hit but the match that the pipeline reference describes),
1 on 17, 2 on 7, 5 on 4 (the redis-py plant), 9+ on 14. The 9+ sit on the families of
framework and sync/async twins: TanStack's devtools components and `useBaseQuery` (8 files,
2 modules), hono's Lambda header loops, and redis-py's `read_response` and cluster
`_execute_command`.

**`existing`.** 119 findings saved a non-null `existing` (25 on findings shown, 94 on
`not_similar` verdicts), all read against the code by reviewer agents:

| On | Items | Helper the new code could call | Third near-copy | Noise | Judge's text names it |
|---|---|---|---|---|---|
| shown findings | 25 | 10 | 10 | 5 | 4 |
| `not_similar` verdicts | 94 | 4 | 48 | 42 | 3 |
| **All** | **119** | **14** | **58** | **47** | **7** |

Of the 14 helpers, 13 are planted: 11 from the four new plants (hono's through its
`not_similar` pair) and 2 from the trials' plants (TanStack's `matchMutation`, redis-py's
`parse_ssl_verify_flags`). The fourteenth, toki's `pipeline.run_check`, is already called by
the new unit (`commands._check`). So on unplanted work `existing` named no helper the new
code could newly call. The reviewers' other patterns:

- `in_company` is true on 117 of 119, whatever the class, so it does not tell a helper from a
  near-copy or noise (false only on toki's plant H and one noise item).
- importable is `allowed` on 52, `unknown` on 67. `unknown` is wrong on some: a candidate in
  the same file (toki's `hf_embedder.py:111-125`), hono's `getSignedCookie`, which
  `src/middleware/jwt/jwt.ts:7` already imports, and hono's `parseSigned`, whose module the
  plant's new file already imports from.
- Some candidates call the new unit rather than being called by it (toki's `cli_ask`, which
  wraps the new `_ask_once`; `cli._check`, which calls the new `commands._check`), or are the
  dispatch layer above it (redis-py's `_internal_execute_command`).
- Of the near-copies, most are the same twin repeated across one new unit's matches
  (preact's `useBaseQuery` 8 times, the async `_execute_command` 6). Some show drift: the
  third copy of hono's header loop that `38f756dd` missed, and RESP2's missing guard.

**Changed verdicts, read against the code.** 259 check findings and sweep groups differ
between committed `p6` and the trial or the draft (51 check findings, 208 sweep groups;
redis-py's only from its sweep, against the groups both sides judged). Six reviewer agents
read every one under this repository's decision rule, in 274 rows where a group's pairs
needed different answers. "Other" is the trial or the draft, whichever the item is set
against.

| Chunk | Rows | Committed `p6` better | Other better | Both defensible | Both wrong |
|---|---|---|---|---|---|
| hono | 54 | 15 | 11 | 23 | 5 |
| TanStack, parts 1 and 2 | 66 | 13 | 30 | 23 | 0 |
| TanStack, part 3 | 42 | 2 | 15 | 25 | 0 |
| toki, and redis-py's sweep part 1 | 38 | 8 | 15 | 15 | 0 |
| redis-py's sweep, parts 2 and 3 | 74 | 5 | 52 | 17 | 0 |
| **All** | **274** | **43** | **123** | **103** | **5** |

Where committed `p6` gave a copy verdict on a changed row (176 rows), the reviewers classed
43 (24%) real copies worth sharing, 36 (20%) real copies better kept, 97 (55%) boilerplate
and none not a copy. (The replay's 57% boilerplate was of the draft's new flags against
`p5`, a different base.) Five of the reviewers' claims were checked by hand, and all five
held: hono `jwt.ts:102-119` has both cookie branches; TanStack's `createPersister.ts:476`
has the `partialMatchKey` branch; redis-py's `asyncio/client.py:1909-1913` validates
`shard_channels`; `redis/himport.py:103` is `_token_is(value, upper_token: str, ...)`; and
hono's `jwt.ts:7` imports `getSignedCookie`.

What the reviewers found, across chunks:

- **Extract on tiny guards.** Most "other better" rows are committed `p6` offering
  `extract_shared` on three- to five-line guards, early returns, dev-only warnings and
  log-and-raise blocks, often while its own text calls them boilerplate (redis-py's sweep
  parts 2 and 3: 43 of 65 copy verdicts boilerplate).
- **Mirrored trees judged inconsistently.** On redis-py, committed `p6` called 9 sync/async
  groups `intentional` where the trial's extract was better every time: pure synchronous
  logic in mirrored files, changed in lockstep (the recorder's bug fixes `55c4e977` and
  `092ebe39`, the error classification in `547efc33`, `8a8cb8a5` and `f9a7a35b`), where the
  async module already imports from the sync one. It flagged other twins of the same kind
  (`parse_ssl_verify_flags`, `parse_retry_on_error`). On TanStack it kept react's and
  preact's `useBaseQuery` `intentional` over a known drift (`ed20b6d75` to `2ce51902`).
- **Wrong "X lacks Y" claims.** 8 such claims by committed `p6`, on 6 facts, were wrong:
  hono's V2 header loop has its guard (`if (event.headers)`); hono's jwt has both cookie
  branches (`jwt.ts:102-119`, two claims); TanStack's `removeQueries` has the
  `partialMatchKey` branch (`createPersister.ts:476`, two items); preact's missing server
  snapshot is by design; redis-py's async `run` validates `shard_channels`
  (`asyncio/client.py:1909-1913`, two items). Both judges also gave a wrong call to
  `_token_is` (`redis/himport.py:103`).
- **Where history backs committed `p6`.** hono: the V2 sanitizing (`38f756dd`, `8b7f9e97`),
  the bearer check fixed in both middlewares (`5463db27`), the trailing-slash fixes
  (`02377efd`, `034223f1`), `realm` added to both 401s (`30277aee`), the array bug fixed
  twice (`2059584f`, `c4a44071`), and the BOM fix made in all four `createResult` copies
  (`64d4cd22`). TanStack: the lazy `useState` the React devtools lacked until `0992a929`.
  redis-py: async subcommand key detection a year behind sync (`883fca71`, `2c2860dd`), the
  sentinel pool fix made to both (`19b55c62`), and the assert only the async serializer has.

## Decision

No setting changes, and no config names `p6`. Its pre-registered test against `p5` decides.
These leads go to the backlog:

- `existing` named no helper on unplanted work; it names helpers on plants. Before it is
  printed, leave out candidates the new unit already calls and those that call it; and
  `in_company` and importable `unknown` do not yet tell a reader what they should ([Point a
  finding at the abstraction that already
  exists](../../docs/backlog.md#point-a-finding-at-the-abstraction-that-already-exists),
  stage 2 of the [abstractions design](../../docs/backlog/abstractions-design.md#stage-2--built-existing)).
- Committed `p6`'s extract offers on boilerplate, its mirrored-tree verdicts that split twins
  of one kind, and its wrong "X lacks Y" claims carry over from the draft; the test should
  count them ([Verbatim copies judged
  `intentional`](../../docs/backlog.md#verbatim-copies-judged-intentional)).
- Lockstep commits decided rule (1) in many of the reviewers' rows, the co-change signal of
  the family entry's option (e) ([Find the abstraction a family of copies calls
  for](../../docs/backlog.md#find-the-abstraction-a-family-of-copies-calls-for)).
- This repeat stands in for the planned hono coding session; the session in the trial
  repository still stands ([Run the installed `toki check` end to end in the trial
  repository](../../docs/backlog.md#run-the-installed-toki-check-end-to-end-in-the-trial-repository)).
