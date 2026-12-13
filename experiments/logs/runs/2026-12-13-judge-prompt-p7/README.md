# Run folder: judge prompt p7 against p6

The run of [the p7 entry](../../2026-12-13-judge-prompt-p7.md). Its Question, Arms, Dataset
snapshot and Config are in the entry; this file says what the folder holds and how M was
drawn.

- `configs/`: the ten configs the entry names.
- `mirrors.json`: M, drawn before any `p7` call (below).
- `driver/mirrors.py`: the script that drew it; `driver/run_p7.py`: the driver that runs every
  check of both arms (its docstring has the jobs, retries and outputs).
- `scoring.md`: the first reader's scoring of the run (recall, the false lacks and false
  flips with each claim's reason, the rules' result, and the readings the scoring took);
  `driver/score.py` gathers the outputs it reads.
- `claims.md`: every pair read for a false lack or a false flip, with both arms' texts and
  the definitions but no verdict, for a blind second reader.
- `second-read.md`: the blind second reader's claims, read from `claims.md` and the code
  only, beside the first reader's in the entry's Metrics.
- `out.tar.gz` (SHA-256
  `4630240910bfd77086c2143c8ec637614881e4df097fcd58c745c193d654164e`, 1.4 MB, gzipped from
  12 MB): the run's outputs as `out/`, one folder per job (`out/<item>/<arm>/<run>/`, with
  `check.json`, `check.err`, `events.json`, `verdicts.json` and the saved `run/`), with
  `jobs.json`, `status.json` and `driver.log`. They quote the four public repositories' code
  and the judge's reasons. Unpack it here to run `driver/score.py`.

## How M was drawn

`driver/mirrors.py`, run once on 2026-12-14 from the toki tree at `cfcc3ad`, read the [p6
replay](../../2026-12-12-judge-prompt-p6-trial-replay.md)'s archive (`replay.tar.gz` in its
run folder): every finding of each of the 31 checks of its `p6` arm, shown (`out/`) or
saved (`saved-runs/`, which also holds the `not_similar` findings, D4 of the effort). A
candidate has two units with the same file name and symbol under different paths: 21
candidates in 11 checks. A candidate is kept when one of its units is `modified` by the
check's diff, read in the clone (`~/Projects/trials/<project>`, copies of the replay's) with
toki's own stage 1 (`map_units`): the diff changes some of the unit's lines, and the base
commit holds the unit (the same file, symbol and level). 16 were kept, in 8 checks; 5 were
dropped:

| Check | Pair (new ~ match) | p6 verdict | Why dropped |
|---|---|---|---|
| hono `16321afd4` | `getConnInfo`, aws-lambda ~ bun | `not_similar` | new unit added whole; match not in the diff |
| redis-py `0f3a2ebd6` | `parse_retry_on_error`, asyncio ~ sync | `reuse_existing` | both added whole (the base has no `parse_retry_on_error`) |
| redis-py `2669787b7` | `NodesManager._wait_for_running_refresh` | `intentional` | both added whole (not in the base) |
| redis-py `d6e066912` | `AbstractConnection.on_connect_check_health.if@14` | `not_similar` | the block is added whole (stage 1); match not in the diff |
| TanStack `1f8d134ea` | `createSnapshotFactory`, preact ~ react | `extract_shared` | the base holds no `createSnapshotFactory`, so neither unit is `modified` by the entry's test, though stage 1 calls both `modified` (some of their lines match old lines) |

The last is the one place where the entry's test and stage 1 differ: `p7` would mark lines
in that pair. The entry's test is the one registered, so the pair is out of M, and its check
is not run.

Kept (16, in `mirrors.json` with each unit's test): hono `64d4cd223` (2), redis-py
`2669787b7` (1), `30bd3cf67` (3), `d6e066912` (1), TanStack `2ce51902d` (3), `7ea027855`
(3), `c20886163` (1), `ed20b6d75` (2). `ed20b6d75` is R3's check, so M reads its pairs from
R3's first run of each arm; the other 7 checks run once per arm.

`mirrors.json` SHA-256:
`6dd482d6a987ba38a876ff572db0cec363d6392142331704c2b1655d4f7f5d28`.
