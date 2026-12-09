---
kind: record
date: 2026-12-09
status: current
---

# toki tried on hono: the experiments' repository, at 5.0.0

**Date:** 2026-12-09 · **Status:** done; nothing in toki's code was changed. The findings
below went into the [backlog](../../../backlog.md) with this record.

The fourth trial of the installed toki 0.3.0 under config `v4`, after
[redis-py](../2026-12-09-redis-py-trial/README.md),
[TanStack Query](../2026-12-09-tanstack-query-trial/README.md) and
[toki](../2026-12-09-toki-trial/README.md), ran on [honojs/hono](https://github.com/honojs/hono)
at `f2d18687` (HEAD, 5.0.0). It is public and MIT-licensed, so cleared for the judge
(ADR-0014). The experiments used hono `v4.13.19` (`676c8f80`); HEAD is 89 commits past it,
148 files under `src` have changed, and the runtime adapters have moved from `src/adapter`
into nine workspace packages under `adapters/`. The trial was run by hand and not
pre-registered, so it is not an experiment. Its counts are leads, not measurements.

The [report](./hono-trial-report.html) is the readable account: one self-contained HTML page
in plain English. This file sums it up and lists what the folder keeps.

## What was run

`toki setup --config v4`, run with no terminal, proposed `source_roots = ["src"]`, which
leaves out the `adapters/*` packages that `pnpm-workspace.yaml` lists, and would have created
`CLAUDE.md` with its section. `v4` also indexes 46 benchmark files, 4 runtime-test files, 4
perf-measure scripts and 2 build scripts. So the clone's `.toki/config.toml` was
`extends = "v4"` with `version = "v4-hono-trial"`, `source_roots = ["src", "adapters"]`, and
`v4`'s whole `exclude_globs` list plus `benchmarks/**`, `runtime-tests/**`,
`perf-measures/**` and `build/**`. Under those roots the derived module map
(`module_map = "repository"`) and the fallback give the same 19 modules over 208 files (the
206 parseable files under the two roots, and `vite.config.ts` and `vitest.config.ts` above
them), except that the derived map names the nine packages `@hono/<name>` (5 of their public
surfaces unread, as documented); the root package claims none of `src`. The fallback,
`v4`'s value, was kept.

| Run | Result | Judge calls | Time |
|---|---|---:|---:|
| `toki check` of three planted functions (a renamed copy, a re-write, a new function) | 3 of 3 right; the re-write cleared the cut by 0.0004 | 2 | 18 s |
| `toki check --commits` of seven past commits | 5 findings; the header fix that missed one processor named, but `intentional` | 109 | 9 s to 4 min each |
| `toki sweep` with the default budget of 300 calls | all 61 groups judged; 7 flagged, 29 `intentional`, 25 not similar | 88 | 7 min |
| `toki sweep` with `sweep_judge_budget = 1500` | the same report but for one pair's text, every verdict from the cache | 0 | 3 s |

The one pair: in the second report, `setMetric.if@1` with `endTime.if@1`
(`src/middleware/timing/timing.ts`) carries the reasoning and proposed change of its sibling
pair, `startTime.if@1` with `endTime.if@1`. Pairs whose code is the same share one row of
the verdict cache
([backlog](../../../backlog.md#a-sweep-can-judge-one-pair-twice-or-send-one-verdict-key-twice)).

## What it showed

- **What toki flags is real.** 20 of 20 sweep groups read against the code (all 7 flagged,
  13 `intentional`) were real copies or near-copies.
- **It named a fix a twin lacked, under `intentional`.** hono's `38f756dd` (2025-10-05)
  sanitised non-ASCII header values in aws-lambda's V1 and ALB processors; V2 got the same
  fix on 2026-11-04 (`8b7f9e97`), 395 days later. Replaying the October commit, toki paired
  V1's new loop with V2's, and the judge's reasoning said that V1 sanitised each value and
  V2 did not, with the verdict `intentional`. Also
  late: jwk got jwt's custom header option after 50 days, lambda-edge aws-lambda's
  content-type rule after 1 day. No such fix is open today; whether lambda-edge needs the
  header handling was not checked.
- **Checks spend most calls on nothing:** 92 of 97 judged results were `not_similar` (the
  109 calls gave 97 results: the judged pairs of one hit merge into one finding), 47 of
  them on two router commits (linear-router's and pattern-router's `match` score 0.91 but
  differ); the lowest judged hit on the cosine route was 0.783; the slowest check took 236 s
  of the 1800 s budget.
- **Hash proof found what cosine missed.** The planted renamed copy of `getPattern` scored
  0.629, under `v4`'s cut of 0.70, so only its proof brought it to the judge; the planted
  re-write of `replaceGroupMarks` scored 0.7004, found on the cosine route.
- **Judge and sweep:** jwt and jwk share five identical blocks; the judge flagged two and
  called three `intentional`, one nested inside a flagged one. The sweep paired jwk's
  factory (`jwk.ts:49-174`) with the handler it returns (`78-173`), judged `not_similar`.
- **Coverage:** two of seven replays judged nothing: deno's WebSocket fix changed only
  functions under the statement floor, and lambda-edge's base64 fix had no pair over the cut.

Of the earlier trials' new backlog entries, two recurred and meet their triggers:
[say when a change did not reach an intentional twin](../../../backlog.md#say-when-a-change-did-not-reach-an-intentional-twin)
and [the sweep can pair a function with a function nested in it](../../../backlog.md#the-sweep-can-pair-a-function-with-a-function-nested-in-it).
The sweep budget, jscodeshift fixtures and long runs of `intentional` findings did not
recur. It adds data to five more entries, each linking here:
[source roots below the top directory](../../../backlog.md#source-roots-below-the-top-directory),
[add exclude globs on top of a shipped config](../../../backlog.md#add-exclude-globs-on-top-of-a-shipped-config),
[verbatim copies judged `intentional`](../../../backlog.md#verbatim-copies-judged-intentional),
[v4's cut rests on retrieval](../../../backlog.md#v4s-cut-rests-on-retrieval-for-the-case-that-sets-it)
and [F4 drops short re-implementations](../../../backlog.md#f4-drops-short-re-implementations).

## What this folder keeps

- `hono-trial-report.html`: the report.
- `sweeps/default-budget.json` and `sweeps/full-budget.json`: the two sweep reports as toki
  wrote them ([fields](../../../reference/diff-check-pipeline.md#the-sweep-report)).
- `sweeps/default-budget.txt` and `sweeps/full-budget.txt`: what each sweep printed. The path
  in its "Report written to" line is where the report was first written, a session
  scratchpad, shortened to `<scratchpad>/`. The last line, the exit code and the run's time
  in seconds, was added by the script that ran it.

The checks' saved runs, with the agent's answers recorded in them, are not here. Runs are
kept in the toki home, outside every repository, and their text is not copied into one.
