# Judge prompt p6 against p5 on the four 2026-12-09 trial projects (field replay)

A field check, not a test: every check the four
[2026-12-09 trials](../../docs/records/2026/2026-12-09-four-trial-comparison/README.md) saved,
and one sweep for each project, replayed under `p5` and under a draft of `p6`. It decides
nothing. `p6`'s pre-registered test against `p5` on held-out sets decides
([backlog](../../docs/backlog.md#verbatim-copies-judged-intentional)). It ran unattended
overnight, 2026-12-12 02:13 to 10:18 NZDT (2026-12-11 13:13 to 21:18 UTC), on branch
`feat/judge-prompt-p6`, with `p6` not yet committed. The hand reads came the same morning. This
entry was written after the run, on 2026-12-12, at a review's request (PR #79). Before the run,
the working folder said what it would report, but it set no decision rule.

## Question

How do `p5` and `p6` differ on real work: the findings a coding session reads, the sweep
groups delivered, the planted copies, and the one-sided fixes the trials knew? The working
folder asked for these before the run:

- checks: findings by verdict and confidence; runs of `intentional` findings per commit;
  the planted copies (caught, verdict, confidence);
- sweeps: groups delivered, `intentional`, not similar, unjudged; the confidence of what is
  delivered;
- missed fixes named in `proposed_change`: hono `38f756dd`, TanStack Query `ed20b6d75`,
  redis-py's RESP2/RESP3 drift, and any new one;
- every check finding and sweep group whose verdict changed between prompts, with one line
  on which is right, read against the code;
- jobs that failed or were skipped.

**No rule.** No figure here passes or fails anything. The figures are leads for the backlog
and for the pre-registered test.

**What this replay cannot show.** `p6` was drafted with the trials' records in view, their
findings and reasoning included, so these projects are development data for it, not held
out. The text replayed is not the committed one (Arms). The verdicts were read by reviewer
agents, not by the user. Each pair was judged once per prompt, so verdict noise is not
measured.

## Arms

| Arm | Prompt | System text SHA-256 |
|---|---|---|
| `p5` | `system_prompt("p5")` | `eba6fc7faaceb31b035392656c4ca3aa5e0312c4fc0440f167da72308a6592f6` |
| `p6` draft | `system_prompt("p6")` as committed in `cd1aed1` | `9717c5525379cf65c8b860361f6e01d41386a603fcd3246d7312520176bbc632` |

The `p6` draft is the text of `cd1aed1`. Its last edit was at 12:55 UTC, before the run began.
The next edit came after the run ended, in `ddebf80` (PR #79's review), so the committed `p6`
(SHA-256 `7509d50f…`) differs from the text replayed. Its step 1 sends a pair that does the
same job on to step 2 even when all it shares is boilerplate, and its `low` level names
boilerplate. So these figures describe the draft.

Each arm ran every job once through toki 0.4.0's CLI (`toki check --commits` and `toki sweep
--json`), from the working tree at `e96b024` plus the uncommitted `p6`. The judge was the
`cli` backend, `claude-sonnet-5-5` at `medium` effort, as the verdict cache's keys record.
Jobs ran one at a time, the two arms of a job back to back. Each arm had its own config
version, so neither reused the trials' `v4` verdict cache or the other arm's.

## Dataset snapshot

Four public repositories (ADR-0014), in the trials' clones at their trial commits:

| Project | Repository | Swept commit | Checks replayed (head commits) |
|---|---|---|---|
| toki | redazzo/toki | `599fad4e` | 7: `4249a2ae`, `48ad4a07`, `4c922fff`, `a1bfea0b`, `c6eb9ae9`, `f5d81a4c`, `fd99638c`* |
| hono | honojs/hono | `f2d18687` | 8: `00ee8757`, `0c2c365e`*, `16321afd`, `38f756dd`, `6217f4b7`, `64d4cd22`, `7e0555d1`, `a1946287` |
| TanStack Query | TanStack/query | `e5e5f4d8` | 8: `00dc8de8`, `0992a929`, `1f8d134e`, `2ce51902`, `7ea02785`, `ab57b9a8`*, `c2088616`, `ed20b6d7` |
| redis-py | redis/redis-py | `4e683a67` | 8: `06128778`*, `0f3a2ebd`, `2669787b`, `30bd3cf6`, `34be893e`, `4aae0ef9`*, `b30380dd`, `d6e06691` |

The checks are those each trial saved in its toki home before 2026-12-10, each replayed over
the same `base..head` it saved (every pair is in `driver.log`). A head marked * is a
snapshot commit that toki made of a trial's planted copies. It exists only in that clone,
so it cannot be fetched. Each sweep ran on the swept commit with
`sweep_judge_budget = 1500`.

## Config

Eight files, in the archive's `replay/configs/`: each trial's config (the records name it,
`extends = "v4"` with the trial's `source_roots`, and for hono its `exclude_globs`), plus
`version = "<trial>-p5"` or `"-p6"`, `prompt_version` and `sweep_judge_budget = 1500`. The
versions are `v4-toki-trial-*`, `v4-hono-trial-*`, `v4-tanstack-*` and `v4-redis-trial-*`.

## Outputs

`runs/2026-12-12-judge-prompt-p6-trial-replay/replay.tar.gz` (SHA-256
`027bc0109fdc76c48ea05216c6ee9afee500bea3353ef0ed3a88262c324b5ee9`, 1.9 MB, gzipped because
it holds 13 MB) contains:

- `run_trials.py`, the driver as it ran, with `driver.log` and `status.json`;
- `out/<project>/<prompt>/`: each job's `--json` output and stderr;
- `saved-runs/`: each check's saved `findings.json` and `run.json`, which list the
  `not_similar` verdicts too;
- `analyze.py`, with what it wrote: `summary.md` (the per-commit tables) and `changes.md`
  (every changed verdict, with both judges' text);
- `split_changes.py`, the reviewers' inputs and their verdicts (`review/verdicts-A.md` to
  `-D.md`);
- `report.md`, the morning's report, which this entry condenses;
- `count_replay.py` and `counts.json`: the range and drop counts below, recounted on
  2026-12-12 from the four homes' stores, read-only.

Paths in them name the machine that ran the replay.

## Metrics

**Jobs.** 70 of 70 `ok`, none skipped. One retry: `p6`'s first check of redis-py
`2669787b` ran 1,817 s, over the 1,800 s budget, and failed open. The retry, 30 minutes
later, made 24 calls and took its other verdicts from the cache the first try had filled.
`p5` took 1,555 s on that commit.

| | toki | hono | TanStack | redis-py |
|---|---|---|---|---|
| Checks, `p5` / `p6` (minutes) | 13.3 / 13.1 | 12.2 / 11.5 | 7.0 / 6.8 | 50.3 / 56.3 (about 26 without the failed try) |
| Sweep, `p5` / `p6` (minutes) | 1.8 / 1.8 | 6.1 / 7.5 | 18.4 / 20.6 | 109.5 / 119.0 |
| Sweep calls, each prompt | 20 | 88 | 226 | 1,478 |

**Check findings** a session reads (every verdict but `not_similar`), summed over each
project's checks:

| Project | `p5` | `p6` draft |
|---|---|---|
| toki | intentional 5, extract 1 (low), reuse 1 | intentional 1, extract 2 (1 low), reuse 1 |
| hono | intentional 4, extract 1, reuse 3 | extract 8 (3 low), reuse 4 |
| TanStack | intentional 5, extract 1, reuse 2 | intentional 3, extract 5 (2 low), reuse 2 |
| redis-py | intentional 18, extract 6 (3 low), reuse 4 | intentional 12 (1 low), extract 20 (13 low), reuse 4 |
| **All** | **intentional 32, extract 9, reuse 10** | **intentional 16, extract 35 (19 low), reuse 11** |

**Planted copies.** Both arms caught every one the trials planted, with the same pairs and
cosines as the trials, all `reuse_existing` at high, except hono's `resolveSegment` ~
`getPattern` (proof, renamed), where `p5` gave medium. toki's planted re-write (cosine
0.659) is under the cut, so neither arm saw it.

**Ranges and the `outside_changed_lines` drop** (`counts.json`):

| | `p5` | `p6` draft |
|---|---|---|
| `intentional` verdicts cached with no `matched_ranges` | 906 of 1,510 (60%) | 29 of 814 (4%) |
| pairs dropped by `outside_changed_lines`, every check | 152 (toki 3, hono 11, TanStack 18, redis-py 120) | 55 (2, 0, 4, 49) |

**Sweeps:**

| Project | Arm | Delivered | `intentional` | Not similar | Unjudged | Confidence of delivered copy pairs |
|---|---|---|---|---|---|---|
| toki | `p5` | 2 | 7 | 9 | 0 | medium 1, low 1 |
| toki | `p6` | 6 | 0 | 12 | 0 | medium 2, low 4 |
| hono | `p5` | 7 | 28 | 26 | 0 | medium 7, low 1 |
| hono | `p6` | 29 | 1 | 31 | 0 | high 2, medium 18, low 17 |
| TanStack | `p5` | 10 | 75 | 19 | 0 | medium 15, low 4 |
| TanStack | `p6` | 45 | 40 | 19 | 0 | medium 25, low 44 |
| redis-py | `p5` | 103 | 691 | 37 | 3 | high 5, medium 99, low 20 |
| redis-py | `p6` | 310 | 468 | 54 | 2 | high 28, medium 233, low 229 |

**One-sided fixes the trials knew:**

- hono `38f756dd` (V1 and ALB got `sanitizeHeaderValue`, V2 did not): `p5` gave 3
  `intentional` findings that note the difference as a reason to keep both. `p6` gave 4
  `extract_shared` (3 low), 2 of which say V2 lacks it.
- TanStack Query `ed20b6d75` (react's fix that preact got 89 and 147 days later): `p5`
  judged preact's `useBaseQuery` `intentional` with no ranges, and `outside_changed_lines`
  dropped it, so the check showed nothing. `p6` showed it, `intentional` medium, naming both
  missing changes.
- redis-py RESP2 (the `5f4ded82` buffer guard RESP3 has): `p5` kept the group `intentional`,
  citing the divergence. `p6` delivered it, `extract_shared` medium, naming the guard RESP2
  lacks. Checked against the code: right.

**Changed verdicts, read against the code.** 510 check findings and sweep groups changed
between the arms. Four reviewer agents read 246 of them in the clones: every changed item in
toki, hono and TanStack, all 34 changed redis-py check findings, every redis-py sweep group
whose status moved other than `intentional` to delivered, and a seeded sample (seed
20261212) of 40 of the 211 `intentional`-to-delivered groups and 15 of the 47 groups whose
pair verdicts changed under the same status. 203 redis-py sweep groups are unread. Their
rubric was this repository's decision rule for a finding. Five of their claims were checked
by hand, and all five held.

| Chunk | Items | `p5` better | `p6` better | Both defensible | Both wrong |
|---|---|---|---|---|---|
| toki, hono | 56 | 6 | 12 | 34 | 4 |
| TanStack | 55 | 8 | 4 | 43 | 0 |
| redis-py checks and status moves | 80 | 14 | 19 | 47 | 0 |
| redis-py sample | 55 | 8 | 13 | 34 | 0 |
| **All** | **246** | **36** | **48** | **158** | **4** |

Of those, 138 are `p6`'s new flags (a copy verdict where `p5` gave none): 32 (23%) real
copies worth sharing, 25 (18%) real copies better kept, 78 (57%) boilerplate, mostly at low
confidence, and 3 (2%) not copies. About 11 of `p6`'s "X lacks Y" claims were wrong, because
the judge saw only a sub-block and the check sat outside it. `p5` named almost no missing
steps. Where `p5` read better: mirrored per-framework packages (react and preact twins),
hono's deprecated `src/adapter` copies whose `@deprecated` note lies outside the unit, and
per-runtime adapters.

## Decision

No setting changes, and no config names `p6`. The held-out test decides. These leads go to
the backlog:

- The `outside_changed_lines` drop of `intentional` pairs with no ranges holds whatever the
  prompt ([An `intentional` pair with no ranges is dropped on a modified
  unit](../../docs/backlog.md#an-intentional-pair-with-no-ranges-is-dropped-on-a-modified-unit)).
- Families of boilerplate copies that one abstraction would replace ([Find the abstraction a
  family of copies calls for](../../docs/backlog.md#find-the-abstraction-a-family-of-copies-calls-for)).
- The `p6` draft's boilerplate flags, its wrong "X lacks Y" claims and its narrow test for
  mirrored trees, for the pre-registered test to measure
  ([backlog](../../docs/backlog.md#verbatim-copies-judged-intentional)). PR #79's review then
  changed `p6`'s boilerplate rule, so the committed text has not been replayed.
