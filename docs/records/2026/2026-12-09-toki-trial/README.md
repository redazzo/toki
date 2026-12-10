---
kind: record
date: 2026-12-09
status: current
---

# toki tried on toki: its own Python code

**Date:** 2026-12-09 · **Status:** done; nothing in toki's code was changed. The findings
below went into the [backlog](../../../backlog.md) with this record.

The third trial of the installed toki 0.3.0 under config `v4`, after
[redis-py](../2026-12-09-redis-py-trial/README.md) and
[TanStack Query](../2026-12-09-tanstack-query-trial/README.md), ran on a fresh clone of
[redazzo/toki](https://github.com/redazzo/toki) at `599fad4e` (main's HEAD), outside this
working tree. It is public and a Claude agent works on it, so it is cleared for the judge
(ADR-0007, ADR-0020). It keeps one parser per language, one embedder and one judge per
backend, so twins are known to be there. The trial was run by hand and not pre-registered,
so it is not an experiment. Its counts are leads, not measurements.

The [report](./toki-trial-report.html) is the readable account: one self-contained HTML page
in plain English. This file sums it up and lists what the folder keeps.

## What was run

`toki setup --config v4`, run with no terminal, said there was nothing to write: it kept the
repository's own `.toki/config.toml` (`extends = "v4"`, `source_roots = ["src/toki"]`) and
found its section in `CLAUDE.md`; its own guess for source folders was `src`. That config
was replaced in the clone, not used as it is: `v4` excludes `tests/` but indexes the 40
scripts under `experiments/`, and keeping them out needs `exclude_globs`, which a file that
only `extends` a shipped config may not set and which replaces the list. The clone's file
was `extends = "v4"` with `version = "v4-toki-trial"`, `source_roots = ["src/toki"]`, and
`v4`'s whole `exclude_globs` list plus `experiments/**`.

| Run | Result | Judge calls | Time |
|---|---|---:|---:|
| `toki check` of three planted functions (a renamed copy, a re-write, a new function) | 2 of 3 right: the re-write missed | 1 | 13 s |
| `toki check --commits` of six past commits | 7 findings; the copy of `GitRepo._git` caught once it passed the statement floor | 142 | 9 s to 5.4 min each |
| `toki sweep` with the default budget of 300 calls | all 18 groups judged; 2 flagged, 7 `intentional`, 9 not similar | 21 | 116 s |
| `toki sweep` with `sweep_judge_budget = 1500` | the same report, every verdict from the cache | 0 | 4 s |

## What it showed

- **What toki flags is real.** All 9 sweep groups judged as copies (2 flagged, 7
  `intentional`) were real near-copies; the package has no exact copy groups.
- **It found a fix applied to one copy only, in toki itself.** The fix that strips git hook
  variables (`GIT_DIR`, `GIT_INDEX_FILE`, …; `3b90ee5`, 2026-11-27) reached the review
  script, now `adapters/home.py`, and never `GitRepo._git` in `adapters/git_repo.py`. With
  `GIT_DIR` pointing at another repository, `GitRepo` read that repository's HEAD and
  `home._git` read toki's. The sweep grouped the two at a cosine of 0.851, 0.001 over its near
  cut (`sweep_near_cut`, 0.85), and the judge said `extract_shared`. Whether a real hook
  reaches `GitRepo` was not checked.
- **A short copy was invisible at birth.** `48ad4a0` brought `_git_bytes` into the package
  as a 4-statement copy of `GitRepo._git` (cosine 0.817), under the floor of 5, so it was not
  checked; `c6eb9ae` grew both by hand and was flagged with a hash proof.
- **A re-write scored under the cut.** The planted re-write of the sweep's `components`
  (union-find redone as a depth-first search) scored 0.659 and was never judged, the first
  missed planted re-write in any trial. The renamed copy of `batches` scored 0.448 and was
  found by hash proof alone.
- **Checks spend most calls on nothing:** 124 of 131 judged results were `not_similar`; the
  lowest judged hit on the cosine route was 0.748, so 0.75 would drop 64 of the 131 results
  (142 calls made them) and lose that one, an `intentional` pair not counted as a real copy.
  The slowest check took 323 s of the 1800 s budget.

Of the earlier trials' new backlog entries, runs of `intentional` findings recurred (6 from
adding the Python parser); the sweep budget, the nested pair and jscodeshift fixtures did
not. Nor did the untold port, which no replay here could show: the one-sided fix (`3b90ee5`)
was made before `_git_bytes` entered the package (`48ad4a0`), and the pair was judged
`extract_shared`, never `intentional`. Two entries are new:
`GitRepo` follows a git hook's `GIT_DIR` (fixed 2026-12-10 in PR #72: `GitRepo` and `home.py`
run git through `git_repo.run_git`) and [add exclude globs on top of a shipped config](../../../backlog.md#add-exclude-globs-on-top-of-a-shipped-config).
It adds data to four more, each linking here:
[v4's cut rests on retrieval](../../../backlog.md#v4s-cut-rests-on-retrieval-for-the-case-that-sets-it),
[F4 drops short re-implementations](../../../backlog.md#f4-drops-short-re-implementations),
[the sweep's cut under the embedding instruction](../../../backlog.md#the-sweeps-cut-under-the-embedding-instruction)
and [a fix to one side of a mirrored pair](../../../backlog.md#a-fix-to-one-side-of-a-mirrored-pair-prints-many-intentional-findings).

## What this folder keeps

- `toki-trial-report.html`: the report.
- `sweeps/default-budget.json` and `sweeps/full-budget.json`: the two sweep reports as toki
  wrote them ([fields](../../../reference/diff-check-pipeline.md#the-sweep-report)).
- `sweeps/default-budget.txt` and `sweeps/full-budget.txt`: what each sweep printed. The path
  in its "Report written to" line is where the report was first written, a session
  scratchpad, shortened to `<scratchpad>/`. The last line, the exit code and the run's time
  in seconds, was added by the script that ran it.

The checks' saved runs, with the agent's answers recorded in them, are not here. Runs are
kept in the toki home, outside every repository, and their text is not copied into one.
