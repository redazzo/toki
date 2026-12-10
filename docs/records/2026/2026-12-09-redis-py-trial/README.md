---
kind: record
date: 2026-12-09
status: current
---

# toki tried on redis-py: a second Python repository

**Date:** 2026-12-08 to 2026-12-09 · **Status:** done; nothing in toki's code was changed.
The findings below went into the [backlog](../../../backlog.md) with this record.

Until this trial, every Python number came from toki's own code
([Python record](../2026-12-06-python-support.md)). This run put the installed toki 0.3.0,
under config `v4`, on [redis/redis-py](https://github.com/redis/redis-py) at `4e683a67`.
redis-py is public and MIT-licensed, so it is cleared for the judge (ADR-0014). It was chosen
because it keeps hand-written sync and asyncio twins of most of its client, so copies of
real rules are known to be there. The trial was run by hand and not pre-registered, so it is
not an experiment. Its counts are leads, not measurements.

The [report](./redis-py-trial-report.html) is the readable account: one self-contained HTML
page in plain English. This file sums it up and lists what the folder keeps.

## What was run

The clone's `.toki/config.toml` was `extends = "v4"` with `source_roots = ["redis"]`.

| Run | Result | Judge calls | Time |
|---|---|---:|---:|
| `toki check` of three planted functions (a renamed copy, a re-write, a new function) | 3 of 3 right | 5 | 29 s |
| `toki check --commits` of six past commits | 35 findings, 6 of them with a hash proof; both real duplicates added in them caught | 563 | 1 to 24 min each |
| `toki sweep` with the default budget of 300 calls | 43 groups flagged; 630 of the 636 near-copy groups left unjudged | 300 | 25 min |
| `toki sweep` with `sweep_judge_budget = 1500` | all 834 groups judged; 109 flagged, 694 `intentional`, 31 not similar | 1,179 | 86 min |

The first sweep's 43 flagged groups are 42 exact-copy groups and one near-copy group
(`g-near_copies-d9130b4e9ca20850`), which the second sweep calls `intentional`: one of its
pairs came back from the verdict cache with a sibling pair's verdict
([backlog](../../../backlog.md#a-sweep-can-judge-one-pair-twice-or-send-one-verdict-key-twice)).

## What it showed

- **What toki flags is real.** Of 20 flagged sweep groups read against the code, 19 were
  real copies or near-copies. The 20th paired a function with a closure nested inside it.
- **It found a fix applied to one copy only.** redis-py fixed a buffer race in its RESP3
  parser in February 2026 (`5f4ded82`). The RESP2 copy of the same lines still lacks the
  guard. The full sweep grouped the two, and the judge named the drift. Whether RESP2 can hit
  the race was not checked.
- **Checks spend most judge calls on nothing.** Across the six replayed commits, 328 of 363
  judged results came back `not_similar` (563 calls gave 363 results: the judged pairs of
  one hit merge into one finding). Every other result on the cosine route had a cosine of
  0.751 or more; one brought by hash proof had 0.712. One 300-line commit took 24 minutes of
  a 30-minute budget.
- **The default sweep budget barely reaches near-copies** on a repository this size. Exact
  copies took about 240 of the 300 calls, and the rest judged 6 of the 636 near-copy groups.
- **Setup and globs:** `toki setup` proposed no source folder for a top-level package
  (`redis/`). On pypa/build, `v4`'s `**/build/**/*.py` glob drops all 11 source files, and
  `toki status` blames `source_roots` instead of the glob.
- **Noise and consistency:** an asyncio-only fix printed 14 findings, all correctly
  `intentional`. Of 88 exact sync/async twins in the first sweep, the judge flagged 12 and
  called 76 intentional, with no clear difference between them.

Three new backlog entries came from it: the sweep's budget and near-copies, a function
paired with a function nested in it, and runs of `intentional` findings. It also meets the
triggers of three existing entries:
v3's build and migrations globs (done since: [v5's glob check](../../../../experiments/logs/2026-12-10-phase1-v5-globs.md)),
[hash proof's node floor on Python](../../../backlog.md#hash-proofs-node-floor-on-python) and
[the sweep's cut under the embedding instruction](../../../backlog.md#the-sweeps-cut-under-the-embedding-instruction).
The cut lead bears on
[v4's cut rests on retrieval](../../../backlog.md#v4s-cut-rests-on-retrieval-for-the-case-that-sets-it),
and the setup gap on [a module map for Python](../../../backlog.md#a-module-map-for-python).

## What this folder keeps

- `redis-py-trial-report.html`: the report.
- `sweeps/default-budget.json` and `sweeps/full-budget.json`: the two sweep reports as toki
  wrote them ([fields](../../../reference/diff-check-pipeline.md#the-sweep-report)).
- `sweeps/default-budget.txt` and `sweeps/full-budget.txt`: what each sweep printed. The
  path in its "Report written to" line is where the report was first written. The last line,
  the exit code and the run's time in seconds, was added by the script that ran it.

The six checks' saved runs, with the agent's answers recorded in them, are not here. Runs are
kept in the toki home, outside every repository, and their text is not copied into one.
