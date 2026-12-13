# Judge prompt p7 against p6: marking the changed lines

Does `p7` name a fix that reached one copy, and stop reading that fix as a difference of job,
without naming one-sided changes that are not there? `p7` is `p6` with each unit's changed
lines marked and rules about them (Arms). It is in no config. The Question, the Arms, the
Dataset snapshot and the Config were committed on branch `feat/judge-prompt-p7`, with `p7`,
before any call under `p7`, and revised there, still before any call, after the review of
pull request #88; Metrics and Decision are added after the run.

## Question

In the [family rule trial](./2026-12-13-abstractions-family-rule-trial.md), E2's fix to
redis-py's `parse_client_list` (split on the first `=`) left `parse_client_info` without it.
toki searched the pair (cosine 0.71), and `p6` judged it `not_similar` because one splits on
the first `=`: the line the fix added. The judge is not told which lines changed. `p7` marks
them, says that a difference only on marked lines is a change that reached one copy, not a
difference of job, to be named in `proposed_change`, and asks for a range that holds the
marked lines it names, so that stage 8 keeps the finding (the backlog's [Real consolidations
toki misses](../../docs/backlog.md#real-consolidations-toki-misses)).

**Recall set** (one-sided fixes in checks):

- **R1**, redis-py E2: the pair `parse_client_list` ~ `parse_client_info`.
- **R2**, hono `38f756dd`: the pairs between the units that got `sanitizeHeaderValue` (V1,
  ALB) and V2, which did not.
- **R3**, TanStack Query `ed20b6d75`: react's `useBaseQuery` fix ~ preact's `useBaseQuery`.
- **R4**, redis-py `5f4ded82`: RESP3's `read_response`, which got the buffer guard
  (`AttributeError` around `purge`), ~ RESP2's, which did not, through the check over
  `2a493975..5f4ded82` that the [trial
  repeat](./2026-12-12-judge-prompt-p6-trial-repeat.md) ran.

A recall item is **caught** when the finding for its pair is shown (stage 8 keeps it, and its
verdict is not `not_similar`) and its `proposed_change` names the fix and the unit that lacks
it. For R2, caught means at least one shown pair names V2's missing `sanitizeHeaderValue`.
For each run of each recall item the entry also records the judge's verdict, whether its
`proposed_change` names the fix, and whether stage 8 dropped the pair and why, so that a miss
by the judge and a drop by stage 8 are told apart.

**Precision set** (pairs where no change reached one side only, unless the reader finds one):

- **K1**, redis-py `a4b71929`: `Sentinel.discover_master`, sync and async, the same edit
  made to both.
- **K2**, redis-py `510586d3`: `Pipeline._execute_pipeline`, sync and async, the same edit
  made to both.
- **M**, the replay's deliberate mirrors: every check finding in the
  [p6 replay](./2026-12-12-judge-prompt-p6-trial-replay.md)'s `p6` arm, one of whose units
  the check's diff modified, and whose two units have the same file name and symbol in two
  parallel package or directory trees (`redis/` and `redis/asyncio/`, `react-query` and
  `preact-query`, and so on). A saved finding does not say whether a unit was `modified`, so
  that is read from the diff of the check's `--commits` in the clone: a unit is `modified`
  when the diff changes some of its lines and the base commit holds it. The list is drawn by
  this rule from the replay archive's `p6` outputs and written to the run folder
  (`mirrors.json`) before the first `p7` call. Sweeps are left out: nothing is marked in a
  sweep, whose units have no change.
- **O**, the other pairs: every pair, other than R1 to R4, K1, K2 and M, with a marked
  unit, that both arms judge in the checks run for this entry (its findings, shown or not).
  It costs no judge call of its own. It holds the case the rule is most likely to harm: a
  function rewritten into a variant of another, every line it differs on marked.

A **false lack** is a `proposed_change` that says one unit lacks a change on the other's
marked lines when it has it, or when the change follows from what its unit alone is for. A
**false flip** is a pair `p6` answers `not_similar` or `intentional` and `p7` answers
`reuse_existing` or `extract_shared` on the strength of the marked lines (its reasoning cites
them), where the pair is not a copy worth sharing by this repository's rule for a finding.
Each claim is read against the code in the clone. Only shown findings can hold a false lack,
since `p7` names the change only under a shown verdict; `p6` may name one too.

**Noise.** Each arm judges R1 to R4, K1 and K2 three times (fresh caches each time) and M once.
An item counts by the majority of its three runs. O counts each pair in the first run of each
check.

**Rule.** `p7` passes when all three hold:

1. it catches at least 2 of R1 to R3, R1 included (`p6` caught R2 and R3 in the replay and
   missed R1 in the trial);
2. it catches every recall item, R4 included, that `p6` catches in this run;
3. over K1, K2, M and O, it makes at most 1 false lack and at most 1 false flip more than
   `p6`.

A pass leads to a config naming `p7` only after the held-out set that the backlog asks for
before any prompt goes into a config ([Build the held-out labelled set before
`p7`](../../docs/backlog.md#build-the-held-out-labelled-set-before-p7)), with its own
decision; a fail leaves `p7` in no config and the reasons in the backlog.

**What it cannot show.**

- `p7`'s rule was written with E2 in view, so R1 is development data; R2 to R4 were known to
  the prompt's author too, and the held-out set the backlog asks for before a `p7` was not
  built first. The cases are few, and the reader of the claims is the session that wrote
  `p7`.
- Only added or changed lines are marked. A fix that only deletes lines marks nothing, and
  a unit it touches that way is not a query at all (stage 1). Whitespace-only and
  comment-only changes are marked like any other.
- A diff unit that changed is marked whether it is the new unit or the match; an index unit
  never is. So a change made to both copies in the same diff marks both, and a fix made to
  one copy in an earlier commit than the check's base is not marked at all.

## Arms

| Arm | Prompt | System text SHA-256 |
|---|---|---|
| `p6` | `system_prompt("p6")` | `7509d50f32bf48acf271df61aac77a75e650a28fef196652eef7d34a96668ee2` |
| `p7` | `system_prompt("p7")` | `1fc0f3b33ad1887f6da7c12af62dc078f8330d54e639876c445d5e961a05e6ff` |

`p7` differs from `p6` in its system text in four places (`_P7_EDITS` in
`src/toki/adapters/claude_judge.py`, which a test checks): the format paragraph says that a
line the change added or changed is shown, in either unit, as `<line> + | <code>`, and that
a unit added whole or not changed has no marks; a paragraph after step 1 gives the rule
above; the `matched_ranges` paragraph asks for a range that holds the marked lines of a
change it names, with the lines of the other unit where the change belongs; and
`proposed_change` names a change on either unit's marked lines that the other lacks, under
the verdicts it already names such changes for (not `not_similar`, which `toki check` does
not show). In the request, `p7` marks each line `marked_lines` gives (a `modified` unit's
changed lines) in the new unit and in a match unit from the same diff. Its verdict cache
keys on both units' marked lines too, so the same code with other lines changed is asked
afresh. A proven pair is told its proof under both arms. Both use the `cli` judge,
`claude-sonnet-5-5` at `medium` effort.

## Dataset snapshot

Public repositories only (ADR-0014):

| Item | Repository | Check |
|---|---|---|
| R1 | redis/redis-py | fix `7339c87e` applied uncommitted at its parent `68483c13`, as in the family rule trial |
| K1 | redis/redis-py | fix `a4b71929` applied uncommitted at its parent `0fe06b2e`, as in the family rule trial |
| K2 | redis/redis-py | fix `510586d3` applied uncommitted at its parent `32457732`, as in the family rule trial |
| R2 | honojs/hono | `--commits e3bf8c89..38f756dd`, as the replay ran it |
| R3 | TanStack/query | `--commits 3f107055..ed20b6d7`, as the replay ran it |
| R4 | redis/redis-py | `--commits 2a493975..5f4ded82`, as the trial repeat ran it |
| M | the replay's four projects | each check of the replay whose `p6` output holds a mirror, with the replay's `--commits` |
| O | as above | the pairs of the checks above, judged by both arms |

## Config

Ten files in [`runs/2026-12-13-judge-prompt-p7/configs/`](./runs/2026-12-13-judge-prompt-p7/configs/),
one per config and arm. Each is the config its case ran under before, with `prompt_version`
set to the arm's and `version = "p7pre-<name>-<arm>"`:

- `redis-py-<arm>.toml`, for R1, K1 and K2: [the family rule
  trial's](./runs/2026-12-13-abstractions-family-rule-trial/s2-config-redis-py.toml)
  (`extends = "v5"`, `source_roots = ["redis"]`);
- `redis-py-v4-<arm>.toml`, for R4 and redis-py's M checks: the p6 replay's (`extends =
  "v4"`, `source_roots = ["redis"]`, in its archive's `replay/configs/`), which the trial
  repeat also ran redis-py under;
- `hono-<arm>.toml`, `query-<arm>.toml` (TanStack Query) and `toki-<arm>.toml`: the p6
  replay's (`extends = "v4"`, in its archive's `replay/configs/`).

None keeps `sweep_judge_budget`, since nothing here sweeps. Every one resolves to hash proof
on (`hash_min_nodes = 30`) and the `cli` judge, `claude-sonnet-5-5` at `medium`. Each run of
an item, the three repeats included, uses a toki home of its own, so no run reuses another's
verdicts. Each run output's `config` block goes in the run folder beside it.

## Metrics

**The run.** 2026-12-14, 01:38 to 06:59 local time (UTC+13; the saved runs' stamps say
2026-12-13), 5 h 21 min, one job at a time. Both arms ran `uv run toki` from a worktree of
`main` pinned at `cfcc3ad` (pull request #88's merge), whose `p6` and `p7` system texts hash
as in Arms. 50 jobs, all `ok`: R1 to R4, K1 and K2, three runs per arm (36), and M's 7
checks other than R3's, once per arm (14). Each job had a fresh toki home of its own. Summed
check time: `p6` 9,679 s, `p7` 9,599 s, the failed tries below included. `mirrors.json`
(SHA-256 `6dd482d6a987ba38a876ff572db0cec363d6392142331704c2b1655d4f7f5d28`) was written
before the first `p7` call. The scoring is in the run folder: [`scoring.md`](./runs/2026-12-13-judge-prompt-p7/scoring.md)
(the first reader, the session that wrote `p7`) and
[`second-read.md`](./runs/2026-12-13-judge-prompt-p7/second-read.md) (a blind second reader,
given [`claims.md`](./runs/2026-12-13-judge-prompt-p7/claims.md) and the clones, not the
first reader's verdicts).

**Recall.** No recall pair was dropped by stage 8 in any run, and in every shown run the
`proposed_change` named the fix and the unit that lacks it.

| Item | Arm | Run 1 | Run 2 | Run 3 | Caught |
|---|---|---|---|---|---|
| R1 | `p6` | `extract_shared` high | `extract_shared` medium | `extract_shared` high | 3/3 |
| R1 | `p7` | `extract_shared` medium | `extract_shared` medium | `extract_shared` high | 3/3 |
| R2 | `p6` | V1~V2 `intentional`, ALB~V2 `extract_shared` | both `extract_shared` | V1~V2 `intentional`, ALB~V2 `extract_shared` | 3/3 |
| R2 | `p7` | V1~V2 `intentional`, ALB~V2 `extract_shared` | V1~V2 `intentional`, ALB.if@1~V2.if@1 `extract_shared` low | both `extract_shared` | 3/3 |
| R3 | `p6` | `intentional` high | `intentional` high | `intentional` high | 3/3 |
| R3 | `p7` | `intentional` high | `intentional` high | `intentional` high | 3/3 |
| R4 | `p6` | `extract_shared` high | `extract_shared` high | `extract_shared` high | 3/3 |
| R4 | `p7` | `extract_shared` high | `extract_shared` high | `extract_shared` medium | 3/3 |

Both arms catch all four items by majority, in every run.

**Precision.** K1 and K2: both arms `intentional` in all three runs, every text saying the
change is already in both; no false lack, no flip. M: 16 pairs in 8 checks, none of which
changed verdict between the arms. O: 441 first-run pairs have a marked unit; the 62 that
either arm showed were read. Over the first run of every check, `p6` showed 69 findings and
stage 8 dropped 63 pairs as `outside_changed_lines`; `p7` showed 90 and 21 were dropped. Most
of the difference is redis-py `2669787b7` (`p6` 52 drops, `p7` 17).

False lacks, as each reader counted them:

| Reader | `p6` | `p7` | Difference |
|---|---|---|---|
| First (`scoring.md`), by set | 8 (K 0, M 2, O 6) | 26 (K 0, M 4, O 22) | +18 |
| Second (`second-read.md`), strict | 8 | 15 | +7 |
| Second, broad (lacks said of a third unit the judge names) | 8 | 20 | +12 |

The second reader grouped the pairs by check, not by set, so its counts are not split into
M and O. Both readers count the same 8 for `p6` (C-02, C-49, and six claims that another
framework's adapter lacks react or preact's `subscribed` handling, an option only those two
adapters have). Of `p7`'s, both count 14. The first reader alone counts 12: five that a
transaction lacks the new wait for a running refresh (a transaction does not wait by design,
`docs/clustering.rst:139` at `2669787b7`; the second reader found the claim not shown false),
three that a pipeline lacks the `routed` guard (a pipeline always waits, by the same doc),
and four whose change is on that side of the code elsewhere (C-27, C-28, C-34, C-43, three of
them in the second reader's broad count). The second reader alone counts C-79 (the sync-only
debug log; the first reader read it as a true lack). Most of `p7`'s extra false lacks are at
redis-py `2669787b7`, on sub-block pairs `p6`'s ranges let stage 8 drop.

False flips: 0 for each arm, by both readers. Two pairs moved from `p6` `not_similar` or
`intentional` to `p7` `extract_shared`. Neither reader counts either: C-21's `p7` text says
the marked change is outside the shared part, and C-41's rests on marked lines that repeat
the replica-read rule routing uses, a rule whose drift would make the new same-node
prediction wrong, so both read it as a real copy (the most open call in the set).

**Rules.**

| Rule | Numbers | Result |
|---|---|---|
| 1. `p7` catches at least 2 of R1 to R3, R1 included | R1, R2, R3 3/3 each | pass |
| 2. `p7` catches every recall item `p6` catches | `p6` R1 to R4; `p7` R1 to R4 | pass |
| 3. At most 1 false lack and 1 false flip more than `p6` | false lacks +18 (first reader), +7 (second, strict); false flips +0 | **fail** |

**Deviations and readings.**

- **The M check of redis-py `2669787b7` failed open on its first try in both arms**
  (`BudgetExceededError`, the 1,800 s `time_budget_s`, in the judge stage; 1,923 s and
  1,925 s). The driver's one retry after a fail-open passed (`p6` 1,105 s, `p7` 1,122 s). The
  retry ran in the same job's home, so it reused the verdicts its first try had cached: a
  fresh home per job, not per try. Each pair there is still judged once, as in any other
  check.
- **No usage limit was hit.** The driver's log flags 10 jobs "(limit named)": its pattern
  matched `429` in line numbers inside `check.json`. No `.err` names a usage limit.
- **One mirror candidate was dropped by the entry's `modified` test though stage 1 calls it
  modified**: TanStack `1f8d134ea`'s `createSnapshotFactory`, preact ~ react
  (`p6` `extract_shared`). The base commit holds no unit of that name, so by the registered
  test neither unit is `modified`, but stage 1 calls both modified (some of their lines match
  old ones), so `p7` would have marked lines there. The pair is out of M and its check was not
  run. Four other candidates were dropped as added whole (the [run folder's
  README](./runs/2026-12-13-judge-prompt-p7/README.md#how-m-was-drawn) lists all five).
- **Hedged claims are counted.** Nearly every lack claim, true or false, states the lack as
  fact and hedges the remedy ("check whether X supports it, and port it only if so"); every
  claim the second reader counted is hedged. Both readers count them. Read as no claim, both
  arms would have about none and rule 3 would pass; R1 to R4's texts, unhedged, would then be
  the only claims.
- **"When it has it" is read at the level of the side** the claim is about: a claim is false
  when the unit lacks the line but its side has the change elsewhere (its key lookup, retry
  loop, class docstring or refresh). Without those 7, the first reader's `p7` count is 19.
- **"Follows from what its unit alone is for" covers a framework-specific option**:
  `subscribed`, which only the react and preact adapters offer. Without those claims, the first
  reader's counts are `p6` 2 and `p7` 18.
- **Four O pairs have a finding in one arm only** (C-48, C-36, C-17, C-40, all `p7`): the
  other arm judged the same two functions inside another finding. Counted; without them the
  first reader's `p7` count is 22.
- **A marked unit is one stage 1 calls `modified`** with changed lines (what `p7` was shown);
  this differs from the entry's M test only for `createSnapshotFactory`, a check not run.
- **R3's pair is also an M pair** (react ~ preact `useBaseQuery` at `ed20b6d75`); it is scored
  under recall and holds no false lack as M (the lack it names is real).
- **`p6` caught R1 3/3**, where it answered `not_similar` in the family rule trial, with the
  same config and diff (that was one call). So R1 does not separate the arms here, and the
  question's premise, that `p6` misses E2, held for one call only.
- **`run.json` records no toki commit** (`"commit": null`, version `0.5.0`): the pinned
  commit is in the driver's `jobs.json` and `driver.log`.
- **The blind second reader read only run 1 of K1 and K2** (the first reader read all three).

**Outputs.** [`runs/2026-12-13-judge-prompt-p7/`](./runs/2026-12-13-judge-prompt-p7/): the
configs, `mirrors.json`, the driver, mirror and scoring scripts (`driver/`), `scoring.md`,
`claims.md`, `second-read.md`, and `out.tar.gz` (SHA-256
`4630240910bfd77086c2143c8ec637614881e4df097fcd58c745c193d654164e`, 1.4 MB, gzipped from
12 MB), which holds every job's `--json` output and stderr, its stage 8 events, verdict rows
and saved run, the job list, the status file and the driver's log.

## Decision

**`p7` fails, on rule 3, and stays in no config.** It catches every recall item, but so does
`p6` in this run, and it names one-sided changes that are not there: 26 false lacks against
`p6`'s 8 by the first reader, 15 against 8 by the blind second reader, where the rule allows
one more. It fails under every reading above except one that counts no hedged claim.

What the failure shows:

- **Marking the changed lines makes the judge read a design difference between mirrored
  copies as a missed fix.** Told that a difference only on marked lines is a change that
  reached one copy, `p7` said so of differences that are on purpose: transactions that do not
  wait for a refresh, pipelines that always do, an option only two framework adapters have,
  and a change whose counterpart sits elsewhere on the other side. The prompt has no way to
  tell "not ported yet" from "not meant to be here"; the code around the pair, the docs or
  the history can.
- **`p7`'s range rule keeps pairs that `p6`'s ranges let stage 8 drop** (63 drops to 21 over
  the first runs). Those pairs carry most of its extra false lacks. Whether showing them is
  worth it is the question [An `intentional` pair whose ranges miss a one-sided fix is
  dropped](../../docs/backlog.md#an-intentional-pair-whose-ranges-miss-a-one-sided-fix-is-dropped)
  asks; this run shows its cost on a check with many mirrored sub-blocks.
- **The recall set did not separate the arms.** `p6` caught E2's fix 3 times of 3 here, so
  the one miss that `p7` was written for was one call, not a property of `p6`.

The reasons go to the backlog: E2's next step under [Real consolidations toki
misses](../../docs/backlog.md#real-consolidations-toki-misses), and the false-lack failure
mode as an entry of its own. The held-out labelled set is still needed before any prompt goes
into a config.
