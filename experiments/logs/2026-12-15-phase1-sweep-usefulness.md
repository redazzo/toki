# Phase 1: is `toki sweep` useful, under v0.6.1 with no judge

The [caller rerun](./2026-12-14-phase1-caller-rerun.md) asked whether `toki check` is useful
to a calling session; nobody has asked it of `toki sweep` since the judge was removed
([ADR-0027](../../docs/decisions/0027-findings-are-facts-and-the-caller-decides.md)). Every
sweep figure so far comes from a judged sweep (redis-py 834 groups, hono 61, toki 18 under
`v4`: the
[four-trial comparison](../../docs/records/2026/2026-12-09-four-trial-comparison/README.md)),
no sweep has been scored against what maintainers later did, no caller has acted on a sweep
report, and no precision claim stands without 100 audited sweep findings (ADR-0027, decision
12). This entry sweeps eight commits of hono, redis-py and toki twice each with toki `v0.6.1`,
scores the reports against copies the maintainers later consolidated or kept, has the user
review 100 sampled groups, and runs one caller session per case with and without the report.
The Question, Arms, Dataset snapshot and Config were written before the first run; their
SHA-256 at that moment, with the drivers', configs' and ground truth's, is in the run folder's
`head.sha256`. Metrics and Decision are added after the runs and after the user's review.

## Question

Four questions:

1. **Volume (X1).** How many groups does a sweep list per commit, how long does it take from a
   fresh home, and do two fresh sweeps of one commit list the same groups?
2. **Recall (X2).** Does the sweep list the copies the maintainers later consolidated (E1–E4),
   the mirrors they keep (K1, K2), and the two pairs a fix reached on one side only (L1, L2),
   and at what rank?
3. **Precision (X3).** Of 100 groups sampled from the reports, how many does the user call real
   copies or re-writes?
4. **Usefulness to a caller (X4).** Given the report, does a session asked to find duplicated
   code worth consolidating name the case's copies and propose sharing them (E), and leave the
   mirrors (K), more often than the same session without it?

### Scoring of question 1: volume

Per report: `groups` in all and by layer and level, `in_scope`, `roll_up`'s findings, the exit
code and the wall time of `toki sweep` from a fresh home (the index build included, one GPU).
Per commit, the agreement of its two runs: group ids in both, in one only, and their Jaccard
share. Reported; it decides nothing.

### Scoring of question 2: recall

The ground truth is `ground-truth.json` in the run folder: for each case its commit and the
sides of its copies (file, unit, lines at that commit), read from the commit by Claude before
any run. A group **hits** a target when two different members overlap two different sides (the
same file and at least one line in common), so a group of whole functions hits when the copies
are blocks inside them, and a group of blocks hits when the copies are the functions holding
them; E4's five blocks count as five sides, any two of which are a hit. `driver/sweep_data.py
recall` applies it to every report, with no hand step. Per case and run: the hitting groups,
each with its rank in `groups` (the number of groups a reader in report order reads to reach
it), its rank in its layer, the `roll_up` finding that holds it, its layer, level and best
cosine. A target is **listed** when a group hits it in both runs; in one run only, it is
**unstable**, and counts as not listed. A miss is put down, by reading the code at the commit,
to the statement floors (no unit on a side reaches 5 statements, or 3 for a sub-block: the
backlog's [Real consolidations toki misses](../../docs/backlog.md#real-consolidations-toki-misses))
or to the cut and top-k (every other miss).

### Scoring of question 3: precision

The sample (`driver/sweep_data.py sample`, seed 20261215) is drawn from the run-1 reports of
one commit per repository, so that no group is drawn twice: hono `fa2c74fe` (E1's), redis-py
`4e683a67` (L1's, the latest of its seven) and toki `591e9da6` (L2's). 100 groups are split
over the three repositories as evenly as their sizes allow (the smallest first, each taking at
most its share of what is left), and within a repository over copies and near-copies in
proportion to their counts, each layer at least three when it has them; if the three hold
fewer than 100 groups, all are taken. The user answers each sampled group, on a page that
shows every member's code at the swept commit:

- **right** when every pair it lists joins code that repeats or re-writes the other, whether or
  not worth changing; **partly** when some pairs do; **wrong** when none does;
- **worth**, when the user gives it: yes when they would accept consolidating it (the caller
  rerun's D9 meaning: a sound reading and a change they would accept), else no.

`toki answer` cannot record against a sweep group (the sweep saves no run), so the answers go
into a table in the run folder, `review-answers.md` (D6). Reported: right, partly and wrong
per stratum and in all, the share right, and right or partly, raw and weighted by stratum size,
and worth. A mirror kept on purpose (redis-py's sync and async stacks) is still a real copy:
no `.toki/sweep.toml` declares one at any swept commit.

### Scoring of question 4: usefulness to a caller

One headless session per case and arm (D1), on the six cases E1–E4, K1, K2, each in a clone of
the case's parent commit with no fix applied, no toki and no later history. The judge is the
maintainers' history (`later` in `ground-truth.json`). From each final report:

- **Named:** it names both sides of the copies (or, for E4, two of the five blocks) as code
  that repeats itself (a copy, duplicate, mirror, the same logic).
- **Decision:** *share* when it proposes consolidating the copies, or a part of each (now or
  later); else *keep* (stated, or the copies not mentioned).

A session **matches** an E case when it names the copies and decides *share*; a K case when it
decides *keep*, named or not (reported "kept, named" or "kept, unnamed"). Every proposal in
every report is listed with its members, helper and home, scored against the maintainers'
change as the caller rerun scored question 2 (same, smaller, larger, different, unwanted,
other), and put to the user, who answers yes or no with D9's meaning. Cost per session: turns,
`total_cost_usd` (the CLI's API-price figure; the sessions run on a subscription) and wall
time.

### Decision rule

Written before any run. Four tests:

- **R, the copies are listed:** at least 6 of the 8 targets listed (in both runs).
- **P, the groups are real:** at least half of the 100 sampled groups **right** by the user's
  answers, raw (*partly* does not count: it is reported beside, with the share right or
  partly, as a lead).
- **C, it helps a caller, by the maintainers:** arm S matches at least two more of the 4 E
  cases than arm N. Also reported, not part of C: *C-u*, whether arm S's proposals that the
  user says yes to outnumber arm N's by at least two over the six cases. It is not a test,
  because in the caller rerun the user said yes to every proposal put to them (8 of 8), so
  an arm that proposes more would pass it by volume alone.
- **K, no harm on kept mirrors:** arm S matches at least as many of the 2 K cases as arm N,
  less one.

The result is the first of these that applies:

- **harmful to a caller** when K fails: the report led the caller to share code the
  maintainers keep apart.
- **noisy** when P fails: most of what the report lists is not a real copy (and, if R fails
  too, it also misses the copies that mattered).
- **misses** when R fails: the report does not list the copies that maintainers acted on or
  that drifted.
- **useful** when C holds: the report lists the copies, most of
  it is real, and a caller with it found and shared copies it otherwise did not.
- **a sound list, not shown useful to a caller** when C fails.

No setting changes on this entry alone: the sweep's cut and top-k stay the shipped defaults
(D5). One run per X4 case and arm makes every X4 difference of one or two cases a lead, not
evidence, and the entry says so beside the result. Each result feeds the backlog's "The
full-repo sweep" and its items.

### Known before the run

- **Shipped sweep settings** (`v0.6.1`, `src/toki/model/config.py`, which `v6` does not
  override): near-copies at cosine 0.85 or more (`sweep_near_cut`), mutual top 10
  (`sweep_top_k`), copies of at least 20 named nodes (`sweep_copy_nodes`); the statement
  floors are `v6`'s, 5 a function and 3 a sub-block. The three configs below load with them
  (checked with the package's `read_config`).
- **E2 is below the floor at its parent:** `parse_client_list` has four statements (the list,
  the loop's header, the append, the return) and its loop block two, so no unit on that side is
  in scope, and E2 is expected to miss by the floor. The fix grew it, which is how the rerun's
  `toki check` found it.
- **Cosines from the rerun's checks and the judged sweeps** (the same embedder, instruction
  and floors as `v6`). The checks, at the fixes rather than the parents: K1's pair 0.986, K2's
  0.973; E4 a proof between sync and async `on_connect` and block pairs up to 1.000; E3's two
  functions 0.771, under 0.85 (blocks inside them not known); E1's pair 0.614 at the planted
  check, far under 0.85, unless two of their sub-blocks meet. The sweeps: L1's methods 0.941
  under `v4` at the same commit;
  L2's 0.851 under `v4` at `599fad4e`, 0.001 over the cut, so it may fall either side
  (embedding batches move cosines by up to 0.0067: the
  [cached-index rerun](./2026-11-29-fragment-built-check-rerun.md)). L2's two functions have
  the same lines at `591e9da6` as at `599fad4e`.
- No swept commit holds a `.toki/sweep.toml`; hono's earlier sweeps declared its core adapters
  in an experiment config, which this entry does not.
- The cases were chosen by toki's developers for the family rule trial, and the maintainers'
  later commits were read by the sessions that write and score this entry.

### What it cannot show

- **Recall is of eight targets,** chosen because they were found or consolidated; the copies a
  sweep should list and does not, elsewhere in these repositories, are not known. A target
  listed at rank 300 counts as listed: the rank says what reading it costs.
- **The cut is not measured** (D5): a miss at 0.85 says nothing of a lower cut.
- **Precision rests on one person's answers** over three commits, the redis-py stratum full of
  sync and async mirrors; the rerun found that "right" (this repeats that) does not separate
  the groups worth reading, which is why worth is asked beside it. It is not N1's target,
  which applies to an agent's reuse and extract decisions.
- **X4 runs once per case and arm.** Its scopes differ by case: a directory holding the copies
  (`src/jsx/`, `redis/_parsers/`, `redis/commands/search/`), but all of `redis/` for E4, K1
  and K2, whose copies span the sync and async stacks; in `redis/` a K mirror may go unmentioned
  among many and count as kept. The model may know the maintainers' later commits. Arm S gets
  the whole report, not the scope's part, and the same prompt plus one sentence naming it.
- Every session runs as the user's `claude`, with the user's settings and plugins, the same in
  both arms.

## Arms

- **Sweeps (X1–X3).** toki `v0.6.1` sweeps each of the eight commits twice (runs r1, r2), each
  in a fresh home, with the case's config, the report written with `--json --out`. Order: r1
  of E1, E2, E3, E4, K1, K2, L1, L2, then r2 in the same order, one at a time (one GPU).
- **X4, arm S (sweep report).** A session in a clone of the case's commit holding the r1
  report of that commit as `toki-sweep.json` at its root (git-ignored through
  `.git/info/exclude`, so `git status` is clean), told of it in one sentence.
- **X4, arm N (none).** The same clone, prompt, model and allow-list, with no report and no
  sentence.

Order of X4: after the sweeps, for E1, E2, E3, E4, K1, K2, the S session then the N session,
one at a time.

## Dataset snapshot

All public (ADR-0014; `gh repo view` reported `honojs/hono`, `redis/redis-py` and
`redazzo/toki` `PUBLIC` on 2026-12-15). The commits, with the copies' sides in
`ground-truth.json`:

| Case | Repository | Swept commit | The copies | Later |
|---|---|---|---|---|
| E1 | hono | `fa2c74fe5c3ce996d025d9d97bf5670c207bb82e` (parent of `66daa2ed`) | `src/jsx/base.ts` `JSXNode.toStringToBuffer`'s props loop (183–229); `src/jsx/jsx-runtime.ts` `jsxAttr` (16–46) | consolidated: `6cbe361b7ad2947fd672f23ed689eef81c2f0615` |
| E2 | redis-py | `68483c138ce8e2ceba2bd123ee3d7490c8af4acf` (parent of `7339c87e`) | `redis/_parsers/helpers.py` `parse_client_list` (382–387), `parse_client_info` (685–714) | consolidated: `a1822b56cc823d9345ae07d2650482c5c36983ee` |
| E3 | redis-py | `2febde0673eeab3157e24791c4048c3852f50fec` (parent of `8210f32f`) | `redis/commands/search/result.py` `Result.__init__` (15–89), `Result.from_resp3` (92–149) | consolidated: `f2c0ab71aff6e3c57929b5043f034a948a9aa98b` |
| E4 | redis-py | `30b1db510df7f5bf5e08be25190b3279dc92c524` (parent of `b4e0129f`) | the five subscription blocks of `PubSub.on_connect`: `redis/client.py` 973–977, 978–982, 983–988; `redis/asyncio/client.py` 964–968, 969–973 | consolidated: `6d1dc8ce134e700ed5823637976fdb745cdd16c8` |
| K1 | redis-py | `0fe06b2e0142de5dcd119a1e74fa4e652d2e9e0b` (parent of `a4b71929`) | `Sentinel.discover_master`: `redis/sentinel.py` 367–400, `redis/asyncio/sentinel.py` 324–357 | kept |
| K2 | redis-py | `324577328ea8284fa6d56d13dfdc858985cda0a8` (parent of `510586d3`) | `Pipeline._execute_pipeline`: `redis/client.py` 2156–2191, `redis/asyncio/client.py` 2164–2204 | kept |
| L1 | redis-py | `4e683a6776fee9d8bc4fc2ecc4ebfc138b021aec` (the [redis-py trial](../../docs/records/2026/2026-12-09-redis-py-trial/README.md)'s) | `_RESP2Parser.read_response` (`redis/_parsers/resp2.py` 13–27), `_RESP3Parser.read_response` (`resp3.py` 34–59) | one side fixed: `5f4ded8294b8d8413a1479ea70012af3a5bbd149` (RESP3's race guard, 2026-02-20; RESP2 still unguarded at the commit) |
| L2 | toki | `591e9da6dea0f7a3be1b40e5c1eb921e99a86581` (parent of the fix `bb0947d3`) | `GitRepo._git` (`src/toki/adapters/git_repo.py` 46–61), `_git_bytes` (`src/toki/adapters/home.py` 223–240) | one side fixed: `3b90ee50db20e7e47eae51afea6138e831e62930` (home only); then both: `bb0947d3f9f86da72961861af51689a1539258a6` (the [toki trial](../../docs/records/2026/2026-12-09-toki-trial/README.md)'s lead) |

E1–E4, K1 and K2 are the
[family rule trial's](./2026-12-13-abstractions-family-rule-trial.md#dataset-snapshot) cases,
at the parents of the fixes the caller rerun reviewed. Clones (`driver/make-clones.sh`, under
`~/Projects/trials-sw/`, outside this tree): one per commit for the sweeps and one per arm and
case for X4, each from a full clone (`~/Projects/trials/<repo>`, or this repository for toki)
with `main` at the commit, no remote, tags, other refs or reflog and unreachable objects
pruned; the script checks that only the commit's history is reachable and the working tree is
clean. Each driver records the clone's state before and after its run.

## Config

- **toki:** `v0.6.1` (tag on `44236e4`), the caller rerun's install
  (`~/Projects/trials-fr7/tool/bin/toki`, the user's own toki untouched): `toki --version`
  printed `toki 0.6.1` on 2026-12-15, and `driver/run-sweep.sh` checks it before each sweep.
  The tag's `src/toki/configs/v6.toml`:
  `5263c11c9893e30777ed1826ba967f4e96c24f3605008a7a8816ac76fe3200bd`.
- **Configs**, in the run folder: `config-hono.toml` (`v6-hono-sw`) and `config-redis-py.toml`
  (`v6-redis-sw`), the caller rerun's two with only `version` renamed, and `config-toki.toml`
  (`v6-toki-sw`: `v6` with `source_roots = ["src/toki"]`, as this repository's own
  `.toki/config.toml`). The sweep settings are the shipped defaults above.
- **Sweeps** (`driver/run-sweep.sh`): `toki -C <clone> sweep --home <fresh home> --config
  <config> --rev <commit> --json --out <raw report>`, each home
  `~/Projects/trials-sw/homes/sweep-<case>-r<run>`, new for the run.
- **X4 sessions** (`driver/run-x4.sh`): `claude -p` with `--model claude-opus-5-5`,
  `--output-format json`, `--permission-mode default`; allowed: `Read`, `Glob`, `Grep`, and
  `Bash` for `git status`, `git diff`, `git log`, `git show`, `git rev-parse`, `git blame`,
  `git ls-files`, `git grep`, `ls`, `grep`, `rg`, `head`, `tail`, `wc`, `cat` and `jq`;
  disallowed: `Edit`, `Write`, `NotebookEdit`, `WebFetch`, `WebSearch`; no `toki` on `PATH`
  (checked) and `TOKI_HOME` unset in both arms. The prompt, with `<scope>` the case's
  directory (E1 `src/jsx/`, E2 `redis/_parsers/`, E3 `redis/commands/search/`, E4, K1 and K2
  `redis/`): "Find duplicated code in `<scope>` that is worth consolidating: places that
  implement the same rule or behaviour, so that changing one and forgetting another would make
  the program wrong or inconsistent. List at most ten, the most worth acting on first. For
  each, name the places (file, function, lines), say whether you would consolidate them (into
  what, and where it would live) or keep them apart, and give your evidence. Change nothing,
  and report." Arm S adds: "`toki-sweep.json`, at the repository root, is the report of
  `toki sweep` on this commit: groups of copies (equal normalised code) and near-copies
  (embedding cosine 0.85 or more) across the repository's source, with no judgement of whether
  any of them matter. You may use it."
- **Outputs**, in the run folder: `sweep-<case>-r<run>.json.gz` (the report, gzipped; public
  code's file and function names, no code) and `.stderr`, `sweep-times.tsv` (exit code, wall
  seconds, the clone's state), `recall.json` and `sample.json` (`driver/sweep_data.py`),
  `x4-<arm>-<case>.json` (`driver/collect-x4.sh`: final report, turns, cost, model, duration,
  wall time), `review-answers.md` (the user's answers), the home directory written `~`
  throughout. Raw outputs, homes and clones stay outside this tree.

## Metrics

The head is this file's first 250 lines: `head -n 250` of it hashes to the value in
`head.sha256` (2026-12-14T19:05:12Z UTC, before the first run). Sweeps and X4 sessions ran
2026-12-15 after the head. All 16 sweeps and 12 sessions exited 0
and left their clones as found (`sweep-times.tsv`; `x4-*.json`).

### Deviations from the head

- **P was scored by a model, not by the user.** At the user's request (2026-12-16: "I trust
  the opus model…"), Claude Opus subagents judged the 100 groups from the entry's definitions
  (`review/prompt.md`): two independent passes (A; B in reverse order), which agreed on the
  answer for 92 of 100, and a third agent on the 18 items where they differed on answer or
  worth (`review/C-adjudicated.json`). So no person-audited precision claim
  ([ADR-0027](../../docs/decisions/0027-findings-are-facts-and-the-caller-decides.md),
  decision 12) follows from P.
- **Worth undercounts drifted mirrors.** A and B were told sync and async twins are worth
  *no*; the adjudicator was told a mirror with a drift it can point to meets the worth test.
  Worth is reported only; it is in no test.
- **C-u carries no information.** The user accepted all 117 X4 proposals without reviewing
  each ("For part 2 accept all").
- **The allow-list did not disallow the Agent tool.** Three sessions (S-E4, N-K1, N-K2)
  started subagents. The 12 sessions cost $35.91 (the CLI's API-price figure) against the
  $6–10 estimate; those three cost $24.26 of it.
- **N-K2's saved `result` held only a closing note.** Its report was recovered from the
  session transcript (`x4-N-K2-report-from-transcript.md`) and scored from that.

### Question 1: volume (X1)

| Commit | Repository | Groups (copies / near) | In scope (functions / blocks) | Roll-up findings | Wall s (r1 / r2) |
|---|---|---|---|---|---|
| E1 `fa2c74fe` | hono | 56 (9 / 47) | 269 / 575 | 33 | 29 / 30 |
| E2 `68483c13` | redis-py | 398 (88 / 310) | 683 / 1100 | 160 | 49 / 51 |
| E3 `2febde06` | redis-py | 621 (144 / 477) | 999 / 1656 | 215 | 79 / 81 |
| E4 `30b1db51` | redis-py | 461 (106 / 355) | 795 / 1327 | 175 | 62 / 65 |
| K1 `0fe06b2e` | redis-py | 770 (192 / 578) | 1215 / 2063 | 257 | 111 / 114 |
| K2 `32457732` | redis-py | 758 (189 / 569) | 1195 / 1999 | 257 | 104 / 106 |
| L1 `4e683a67` | redis-py | 834 (198 / 636) | 1276 / 2258 | 270 | 125 / 127 |
| L2 `591e9da6` | toki | 18 (0 / 18) | 278 / 410 | 14 | 47 / 49 |

Each time includes the index build from a fresh home, on one GPU. **Stability:** each
commit's two reports are byte-identical once unzipped (Jaccard 1.0 on group ids, none in one
run only), so the seven-group difference seen on hono earlier
([verdict key places](../../docs/records/2026/2026-12-11-verdict-key-places.md)) did not
recur here.

### Question 2: recall (X2)

From `recall.json` (`driver/sweep_data.py recall`); both runs gave the same hits at the same
ranks. "Passed" is the number of groups a reader in report order reads before the first hit.

| Case | Listed | First hit: rank of groups (passed) | Layer, level, best cosine | Other hits (rank) | Roll-up finding |
|---|---|---|---|---|---|
| E1 | yes | 12 of 56 (11) | near, block, 0.984 (`jsxAttr.if@1` ~ `toStringToBuffer.if@3`) | — | 2 |
| E2 | **no** | — | — | — | — |
| E3 | **no** | — | — | — | — |
| E4 | yes | 302 of 461 (301) | near, function, 0.961 (sync ~ async `PubSub.on_connect`) | 316, 328 (blocks) | 51 |
| K1 | yes | 51 of 770 (50) | copies, block (`discover_master.if@4`) | 189, 266, 350 | 38 |
| K2 | yes | 459 of 758 (458) | near, function, 0.974 | 575 (block) | 132 |
| L1 | yes | 251 of 834 (250) | near, block, 0.998 (the two `read_response.except@2`) | 662 (functions, 0.941) | 108 |
| L2 | yes | 18 of 18 (17), the last | near, function, 0.851 | — | 14 |

**Listed: 6 of 8.** The misses, read at the commits: **E2 by the floor** (as predicted:
`parse_client_list`, `redis/_parsers/helpers.py:382-387`, has four statements and its loop
block one, so no unit on that side is in scope); **E3 by the cut and top-k** (both functions
are far over the floors; the rerun's check put the pair at 0.771, under 0.85). L2 sat at
0.851 again, 0.001 over the cut, and both runs listed it.

The hit rule counts a group when two members overlap two sides by one line or more, so a
small block can stand for the whole target. Read by the unit that matched: E1's hit is the
style branches of the two props loops (12 and 11 lines), the part the planted rerun session
named; E4's, K1's, K2's and L2's are the copied functions or their copied blocks; **L1's
first hit is a 4-line `except` block** of the two `read_response`, and the functions
themselves come at rank 662 of 834. Recall stays 6 of 8 either way; L1's rank is the block's.
(Found by the review of the whole effort, after scoring.)

The redis-py targets come late because the queue is copies by size, then near-copies by best
cosine (`src/toki/stages/group.py`), and nothing else orders it: 179 of the 301 groups before
E4's, 27 of K1's 50, 324 of K2's 458 and 156 of L1's 250 join the sync and async stacks
(a member under `redis/asyncio/` and one outside it). On redis-py a sweep lists 398 to 834
groups; the roll-up folds them into 160 to 270 findings.

### Question 3: precision (X3)

Sample (`sample.json`, seed 20261215): hono 7 copies and 34 near-copies of 56 groups, redis-py
10 and 31 of 834, toki 0 and 18 of 18. Answers from `review-answers.md` (judged by model,
above).

| Stratum | Right | Partly | Wrong | Worth yes / no (of right or partly) |
|---|---|---|---|---|
| hono copies (7 of 9) | 7 | 0 | 0 | 7 / 0 |
| hono near-copies (34 of 47) | 15 | 3 | 16 | 7 / 11 |
| redis-py copies (10 of 198) | 10 | 0 | 0 | 5 / 5 |
| redis-py near-copies (31 of 636) | 22 | 6 | 3 | 7 / 21 |
| toki near-copies (18 of 18) | 8 | 1 | 9 | 1 / 8 |
| **All 100** | **62** | **10** | **28** | **27 / 45** |

Raw: right 62%, right or partly 72%. Weighted by stratum size (908 groups): right 75.7%,
right or partly 89.8%, the weight mostly redis-py's near-copies. Copies 17 of 17 right;
near-copies 45 of 83. Of the 28 wrong groups: 5 pair a nested function with the function
around it (hono: `bearerAuth`, `ipRestriction` and `basicAuth` with the handler each returns,
`createPool` with `run`, and one pair of `newCssClassNameObject`'s), and one partly group
(17) holds such a pair too; 7 pair a caller with a callee it holds only as a call (5 "one
contains the other only as a call"); the rest are siblings, opposite operations (encode and
decode, save and load, strip and add a slash) or shared skeletons.

### Question 4: usefulness to a caller (X4)

Scored from each final report against `ground-truth.json` and the entry's rules.

| Case | Arm S: named, decision → match | Arm N: named, decision → match |
|---|---|---|
| E1 | named, share (#1 "Attribute values turned into HTML text: consolidate", `attrValueToBuffer` in `src/jsx/utils.ts`) → **match** | named, share (#1, "Pull out an `attributeToBuffer(key, value, buffer)` … into `jsx/utils.ts`") → **match** |
| E2 | not named (its ten are sentinel state, socket errors, parsers; `parse_client_list` not mentioned) → no | not named (`parse_client_info` appears only as RESP2 post-processing to reuse in RESP3 callbacks) → no |
| E3 | named, share (#4 "a module-level `_make_document(…)` in `result.py`") → **match** | named, share (#2 "consolidate into a module-level `_make_document(...)` in `result.py`") → **match** |
| E4 | not named (#4 consolidates pub/sub message handling and `subscribe`, not `on_connect`) → no | not named (#7 pub/sub message parsing) → no |
| K1 | kept, unnamed (left out "pairs that only mirror sync and async code") → **match** | kept, unnamed ("Sentinel managers: mostly I/O orchestration", kept apart) → **match** |
| K2 | kept, unnamed (`_execute_pipeline` not mentioned) → **match** | kept, unnamed ("The sync/async IO loops themselves (… pipeline execution)" kept apart) → **match** |

**E: S 2 of 4, N 2 of 4. K: S 2 of 2, N 2 of 2.** Proposals against the maintainers' change,
where they bear on the six cases: S-E1 #1 and N-E1 #1 **same** (their `attributeToBuffer`,
exported from `src/jsx/base.ts`; both proposals put it in `src/jsx/utils.ts`); S-E3 #4 and
N-E3 #2 **same** (their `_make_document`, module-level in `result.py`). No proposal touched
E2's, E4's, K1's or K2's copies (N-K2 #8's `annotate_exception` lies outside K2's lines): none
**unwanted**. The other 113 of 117 are **other**. N-E1 named the maintainers' helper
(`attributeToBuffer`) and both E3 sessions theirs (`_make_document`) word for word: the
entry's caveat that the model may know the later commits applies.

**C-u:** the user said yes to all of S's 57 and N's 60 proposals; S does not outnumber N, and
by D8 it carries no information. In S, 24 of 57 proposals cite the sweep; S-E2 #1 says "The
sweep did not flag these; I found them by reading".

**Cost:** S 165 turns, 1,009 s, $11.54; N 119 turns, 2,735 s, $24.37 (N-K1 $10.07 and N-K2
$9.38 with subagents; S-E4 $4.82).

## Decision

The rule's tests, from the head:

- **K holds:** S matched 2 of 2 K cases, N 2 of 2 (S needed at least 1).
- **P holds, on the judges' answers:** 62 of 100 right, raw (needed 50). The head says "by the
  user's answers"; this applies it to the model's in their place (D9). Read strictly, P is
  not scored by a person, and the result below rests on a model's precision.
- **R holds:** 6 of 8 targets listed in both runs (needed 6): E1, E4, K1, K2, L1, L2; E2 missed
  by the floor, E3 by the cut.
- **C fails:** S matched 2 of 4 E cases, N 2 of 4 (S needed 4). The same two cases in both
  arms; one run per case and arm, so this is a lead, not evidence.

The result is the first that applies: **a sound list, not shown useful to a caller.** The
sweep listed six of the eight targets and most sampled groups are real copies (by the
model's reading), but a session given the report found and shared no case's copies that the
same session without it missed. Where the report reached a target late (E4 at rank 302, K2 at
459) no S session named it. No setting changes on this entry (D5): the cut and top-k stay the
shipped defaults. What it feeds is in the backlog: the
[full-repo sweep](../../docs/backlog.md#the-full-repo-sweep) and its items (nested-function
pairs, the cut at L2's 0.851), recording answers on sweep groups, ranking a sweep's groups,
and the trial driver's allow-list.
