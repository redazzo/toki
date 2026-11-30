# Baseline: hono sweep regenerated from the verdict cache, after the left-out rule fix

A `baseline` entry: it decides nothing. It reruns
[step 2's first hono sweep](./2026-11-30-sweep-step2-hono.md) from that run's verdict cache,
with the code as it stands after the effort's review. The review found that the report left
out more groups than
[ADR-0015](../../docs/decisions/0015-report-only-sweep-for-copies-and-near-copies.md)
decisions 2 and 4 allow. The user chose to follow the ADR (2026-11-30): only groups whose pairs
are all `not_similar` are left out. Any other group with a pair judged `intentional` and none
`reuse_existing` or `extract_shared` is listed under `intentional`, near-copy groups included.
The first entry stays as the record of that run.

## Question

With the same build, sweep file, config and cached verdicts, what does the report hold under
the ADR's rule, and does a rerun make no judge call (spec A5)?

## Arms

One arm, `yotadiff sweep` with the code below (SHA-256). It also carries the review's
cleanups, which keep behaviour. The one exception is report order: groups now stay in the
order they were judged.

| File | SHA-256 |
|---|---|
| `src/yotadiff/pipeline.py` | `e8db249fc5ec78c89aff90f22a44d1c5aab756c2cb831116463ec3296d0007b7` |
| `src/yotadiff/stages/group.py` | `690235624a7b48918273593974c28bf9f753a44d53fdc76b35ac0d150402e6a5` |
| `src/yotadiff/stages/deliberate.py` | `e2f7cf4845644a6165388d51344a2b7f63139f16a920301048309e006f06d04c` |
| `src/yotadiff/stages/emit_groups.py` | `41c20f5d48acd58802662396f9c80598ab33ce439a45fa5b344c59a9a5a7478d` |
| `src/yotadiff/model/sweep.py` | `dc2550b69370d40f1c109ed7feb447483b01f10dd2c7ae0bcdb45388c2d13709` |
| `src/yotadiff/adapters/sweep_file.py` | `0210af595cedfcacccd229d1fb492483b85277b6154efdfd3c99b7b340258613` |

## Dataset snapshot

The first entry's: hono `676c8f8` plus the sweep-file commit `92f4a6f`, build
`fc27617d3367442695bd2e92e634b42e`. The sweep ran on a copy of
`.cache/experiments/sweep-step2-hono/`, with a stand-in `claude` on `PATH` that fails every
call, so no real judge call could happen.

Output: [`runs/2026-11-30-sweep-step2-hono-cached/report.json`](./runs/2026-11-30-sweep-step2-hono-cached/report.json)
(128K, SHA-256 `b76323df0ba2d726bd3c0fe16d39855c5ac74d693bf49646d6196460dde3cac0`).

## Config

The first entry's, unchanged: `experiments/configs/v1-sweep-hono.toml`.

## Metrics

**Calls.** 0 judge calls. All 67 queued groups were judged from the cache (`judged_groups` 67),
and none is `unjudged`. The groups are the same as in the first run: had the review's
`group` changes moved a centre, an uncached pair would have reached the failing judge.

| Section | First run | This run |
|---|---|---|
| delivered | 12 (5 copy, 7 near-copy) | 12, the same groups in the same order |
| intentional | 6 (copy groups only) | 29 (6 copy, 23 near-copy) |
| left out (counted, not listed) | 49 | 26 |
| unjudged | 0 | 0 |

**Against step 1's 14 groups worth acting on** (the first entry's table):

- **near_copies-05** (`getHeaders` across the aws-lambda processors): now listed under
  `intentional`, at both the function and the block level.
- **near_copies-15** (`Hono.mount` against `mount`): also listed under `intentional`.
- **near_copies-23** (`appendTrailingSlash`): still not reported as a group, because of the
  same-function rule. Its centre's pairs with `trimTrailingSlash` are listed under
  `intentional`.

So 13 of the 14 now appear in the report: 10 delivered and 3 under `intentional`. Only
near_copies-23 is missing as a group.

## Decision

None (a baseline). Under ADR-0015's rule the report shows every group that `p1` called
`intentional`, which on hono includes two that the user's step 1 audit labelled worth acting
on.
