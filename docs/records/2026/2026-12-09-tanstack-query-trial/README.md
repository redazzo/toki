---
kind: record
date: 2026-12-09
status: current
---

# toki tried on TanStack Query: a TypeScript monorepo

**Date:** 2026-12-09 · **Status:** done; nothing in toki's code was changed. The findings
below went into the [backlog](../../../backlog.md) with this record.

The second trial of the installed toki 0.3.0 under config `v4`, after the
[redis-py trial](../2026-12-09-redis-py-trial/README.md), ran on
[TanStack/query](https://github.com/TanStack/query) at `e5e5f4d8`. It is public and
MIT-licensed, so cleared for the judge (ADR-0014). It was chosen because it keeps one
hand-written adapter per framework in 28 workspace packages, so copies kept on purpose are
known to be there, and because redis-py never used the module map. The trial was run by hand
and not pre-registered, so it is not an experiment. Its counts are leads, not measurements.

The [report](./tanstack-query-trial-report.html) is the readable account: one self-contained
HTML page in plain English. This file sums it up and lists what the folder keeps.

## What was run

`toki setup --config v4`, run with no terminal, proposed `source_roots = ["packages"]` and
its section in `AGENTS.md`. Excluding `examples/` needs `exclude_globs`, which a file that
only `extends` a shipped config may not set, so the clone's `.toki/config.toml` was
`extends = "v4"` with `version = "v4-tanstack"`, `module_map = "repository"`, the 28
`packages/*/src` directories named one by one (`source_roots` takes no wildcard), and `v4`'s
whole `exclude_globs` list plus `examples/**` (the key replaces the list).

| Run | Result | Judge calls | Time |
|---|---|---:|---:|
| `toki check` of three planted functions (a renamed copy, a re-write, a new function) | 3 of 3 right | 4 | 37 s |
| `toki check --commits` of seven past commits | 28 findings, all `intentional`; the one commit that added a function to two packages caught | 53 | 15 to 85 s each |
| `toki sweep` with the default budget of 300 calls | all 104 groups judged; 7 flagged, 83 `intentional`, 14 not similar | 226 | 16 min |
| `toki sweep` with `sweep_judge_budget = 1500` | the same groups and statuses, every verdict from the cache | 0 | 4 s |

The two sweep reports are not the same pair by pair: in the second, 22 of the 211 listed
pairs carry the reasoning and proposed change of a sibling pair in their group, and one of
them its verdict too (`usePrefetchQuery.if@1` with `useBaseQuery.if@1` in vue-query,
`intentional` in the first report and `extract_shared` in the second). Pairs whose code is
the same share one row of the verdict cache
([backlog](../../../backlog.md#a-sweep-can-judge-one-pair-twice-or-send-one-verdict-key-twice)).

## What it showed

- **What toki flags is real.** 20 of 20 sweep groups read against the code (all 7 flagged,
  13 `intentional`) were real copies or near-copies; 5 of the 13 are 3-line idioms.
- **It names fixes a twin lacks, under `intentional`.** Replaying react-query's
  `ed20b6d75` (2026-05-23), the judge's proposed change named the two react changes missing
  from preact-query's `useBaseQuery`. preact got them 89 and 147 days later (`491380289`,
  `2ce51902d`). The verdict was `intentional`, as it was for every finding on a real commit.
  No fix applied to one copy only is still open.
- **Checks are cheap here.** 20 of 48 judged results came back `not_similar` (redis-py: 328
  of 363); the lowest judged hit had a cosine of 0.793 (redis-py: 0.751); the slowest check
  took 85 s of the 1800 s budget.
- **Hash proof found what cosine missed.** The planted renamed copy of `replaceEqualDeep`
  scored 0.668, under `v4`'s cut; only its proof brought it to the judge.
- **Noise and coverage:** 22 of the 83 `intentional` sweep groups are jscodeshift test
  fixtures (`__testfixtures__`), which `v4` keeps; query-codemods' own code is `.cjs`, which
  toki does not parse. In lit-query the judge flagged one group of identical controller
  methods and called eight copy groups in the same controllers `intentional` (six of
  methods, two of blocks inside them).
- **Module map:** the derived map named all 28 packages in 0.61 s (205 modules with examples
  and integrations; one public surface unread and one package with no entry declared, as
  documented). Under the fallback map the 28
  `packages/*/src` roots put 228 files of all 28 packages in one module, `""`.

Of the redis-py trial's three new backlog entries, the sweep budget and the nested pair did
not recur; runs of `intentional` findings did, at 11, 7 and 7 per commit. Two entries are
new: [v4 keeps jscodeshift test fixtures](../../../backlog.md#v4-keeps-jscodeshift-test-fixtures)
and [say when a change did not reach an intentional twin](../../../backlog.md#say-when-a-change-did-not-reach-an-intentional-twin).
The trial meets the trigger of
[source roots below the top directory](../../../backlog.md#source-roots-below-the-top-directory),
and adds data to nine more entries, each linking here, among them
match line numbers in a file the branch also changed
([fixed on 2026-12-18](../../../reference/diff-check-pipeline.md#findings-schema); a pair of two new units has the new tree's lines) and
[languages other than TypeScript and Python](../../../backlog.md#languages-other-than-typescript-and-python)
(`.cjs`, `.vue` and `.svelte` files go unread).

## What this folder keeps

- `tanstack-query-trial-report.html`: the report.
- `sweeps/default-budget.json` and `sweeps/full-budget.json`: the two sweep reports as toki
  wrote them ([fields](../../../reference/diff-check-pipeline.md#the-sweep-report)).
- `sweeps/default-budget.txt` and `sweeps/full-budget.txt`: what each sweep printed. The path
  in its "Report written to" line is where the report was first written, a session
  scratchpad, shortened to `<scratchpad>/`. The last line, the exit code and the run's time
  in seconds, was added by the script that ran it.

The checks' saved runs, with the agent's answers recorded in them, are not here. Runs are
kept in the toki home, outside every repository, and their text is not copied into one.
